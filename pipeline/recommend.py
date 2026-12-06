"""Build aggregate, coach-facing recommendations for one opponent and map."""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from typing import Any

from pipeline.candidates import (
    _UTILITY_ABILITIES,
    _resolve_winners,
    _situation_records,
    _site_counts,
    _team_sides,
    site_attack_stats,
)
from pipeline.names import ability_name, agent_name, map_name as display_map, possessive_name
from pipeline.team_names import team_id as team_identity
from pipeline.zones import spot_of, zone_of

_PLACED_UTILITY_ABILITIES = {
    "trapwire",
    "alarmbot",
    "turret",
    "spycam",
    "nanoswarm",
    "razorvine",
    "shear",
    "arc-rose",
    "sonic-sensor",
    "trademark",
    "cyber-cage",
}


def _rate(k: int, n: int) -> float:
    """Return a rate or zero when no observations are available."""
    return k / n if n else 0.0


def wilson(k: int, n: int) -> tuple[float, float]:
    """Return the 95% Wilson score interval for a binomial proportion."""
    if n <= 0:
        return (0.0, 1.0)
    z = 1.96
    rate = k / n
    denominator = 1 + z * z / n
    centre = (rate + z * z / (2 * n)) / denominator
    margin = z * math.sqrt(rate * (1 - rate) / n + z * z / (4 * n * n)) / denominator
    return centre - margin, centre + margin


def _match_support(
    match_counts: dict[str, tuple[int, int]],
    league_rate: float,
    reverse: bool = False,
    relevant_rounds: dict[str, int] | None = None,
) -> tuple[int, int]:
    """Count directional matches among those with at least three observations."""
    relevant = [
        (series_id, k, n)
        for series_id, (k, n) in match_counts.items()
        if (relevant_rounds or {}).get(series_id, n) >= 3
    ]
    seen = sum(
        (_rate(k, n) < league_rate if reverse else _rate(k, n) > league_rate)
        for _series_id, k, n in relevant
    )
    return seen, len(relevant)


def _score(team_rate: float, league_rate: float, n: int, reverse: bool = False) -> float:
    """Return a z-score whose positive direction indicates a Cloud9 edge."""
    gap = league_rate - team_rate if reverse else team_rate - league_rate
    variance = league_rate * (1 - league_rate) / n if n else 0.0
    return gap / math.sqrt(variance) if variance > 0 else 0.0


def _recent_key(round_data: dict[str, Any]) -> tuple[float, str, int, int]:
    """Return a stable newest-first ordering key for extracted rounds."""
    buy_end = round_data.get("buy_end")
    return (
        float(buy_end) if isinstance(buy_end, (int, float)) else 0.0,
        str(round_data.get("started_at", "")),
        int(round_data.get("game_index", 0) or 0),
        int(round_data.get("round_number", 0) or 0),
    )


def _watch_rows(
    rows: list[tuple[dict[str, Any], int, str]],
    series_info: dict[str, dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Convert internal round matches to recent privacy-safe watch references."""
    ordered = sorted(rows, key=lambda match: _recent_key(match[0]), reverse=True)
    result: list[dict[str, Any]] = []
    for round_data, time, note in ordered[:12]:
        metadata = (series_info or {}).get(str(round_data.get("series_id", "")), {})
        result.append(
            {
                "event": str(metadata.get("event", round_data.get("event", ""))),
                "date": str(metadata.get("date", round_data.get("date", ""))),
                "map_number": int(round_data.get("game_index", 0) or 0) + 1,
                "round_number": int(round_data.get("round_number", 0) or 0),
                "t": time,
                "note": note,
            }
        )
    return result


def _item(
    *,
    feature: str,
    title: str,
    line: str,
    k: int,
    n: int,
    league_k: int,
    league_n: int,
    watch: list[dict[str, Any]],
    reverse: bool = False,
    validated: bool = True,
    kind: str = "",
    side: str = "their_defence",
    headline: str | None = None,
    plan: str = "",
    matches_seen: int = 0,
    matches_total: int = 0,
) -> dict[str, Any]:
    """Create the shared recommendation schema with its comparable z-score."""
    rate = _rate(k, n)
    league_rate = _rate(league_k, league_n)
    interval = wilson(k, n)
    direction = league_rate > interval[1] if reverse else league_rate < interval[0]
    minimum_league_n = 15 if feature == "c" else 20
    baseline_sufficient = league_n >= minimum_league_n and league_k > 0
    passes = (
        n >= 8
        and baseline_sufficient
        and (feature != "habit" or rate >= 0.55)
        and direction
        and matches_seen >= 2
        and 3 * matches_seen >= 2 * matches_total
    )
    return {
        "feature": feature,
        "kind": kind,
        "title": title,
        "line": line,
        "detail": line,
        "headline": headline or title,
        "side": side,
        "stat": f"{k}/{n} · league {100 * league_rate:.0f}%",
        "plan": plan,
        "validated": validated,
        "passes": passes,
        "baseline": "available" if baseline_sufficient else "insufficient",
        "matches_seen": matches_seen,
        "matches_total": matches_total,
        "wilson": [round(interval[0], 6), round(interval[1], 6)],
        "k": k,
        "n": n,
        "rate": round(rate, 6),
        "league_k": league_k,
        "league_n": league_n,
        "league_rate": round(league_rate, 6),
        "score": round(_score(rate, league_rate, n, reverse), 6),
        "watch": watch[:12],
    }


def _utility_plan(ability: str, display_ability: str, spot: str) -> str:
    """Describe a placement check or an early cast threat without implying landing data."""
    if ability.lower() in _PLACED_UTILITY_ABILITIES:
        return f"Expect {display_ability} set from {spot} before 0:20: check it before you commit there."
    return (
        f"Expect {display_ability} thrown from {spot} before 0:20 "
        "(cast spot, not where it lands): don't take that fight in the open early."
    )


def attack_plan(
    rounds: list[dict[str, Any]],
    zones: dict[str, dict[str, Any]],
    T: str,
    M: str,
    *,
    series_info: dict[str, dict[str, Any]] | None = None,
    validated: bool = True,
) -> list[dict[str, Any]]:
    """Compare a team's thinnest defensive site at the validated 0:40 sample."""
    map_name = M.lower()
    zone_data = zones.get(map_name, {})
    sites = sorted(
        str(site["letter"])
        for site in zone_data.get("sites", [])
        if isinstance(site, dict) and site.get("letter")
    )
    if not sites:
        return []
    observations: dict[str, list[tuple[dict[str, Any], str]]] = {"team": [], "league": []}
    for row in rounds:
        if str(row.get("map", "")).lower() != map_name:
            continue
        defenders = [team for team, side in _team_sides(row).items() if side == "defender"]
        for defender in defenders:
            observations["team" if defender == T else "league"].append((row, defender))

    plant_stats = site_attack_stats(rounds, zones, T, M)
    recommendations: list[dict[str, Any]] = []
    for label, seconds in (("t40", 40),):
        team_counts: Counter[str] = Counter()
        league_counts: Counter[str] = Counter()
        team_rows: defaultdict[str, list[dict[str, Any]]] = defaultdict(list)
        team_match_counts: defaultdict[str, Counter[str]] = defaultdict(Counter)
        for row, defender in observations["team"]:
            counts, valid_n = _site_counts([(row, defender)], zones, label)
            if valid_n and counts:
                thinnest = min(counts, key=lambda site: (counts[site], site))
                team_counts[thinnest] += 1
                team_rows[thinnest].append(row)
                team_match_counts[str(row.get("series_id", ""))][thinnest] += 1
                team_match_counts[str(row.get("series_id", ""))]["n"] += 1
        for row, defender in observations["league"]:
            counts, valid_n = _site_counts([(row, defender)], zones, label)
            if valid_n and counts:
                league_counts[min(counts, key=lambda site: (counts[site], site))] += 1
        team_n, league_n = sum(team_counts.values()), sum(league_counts.values())
        for site in sites:
            k = team_counts[site]
            if not k or not team_n:
                continue
            league_k = league_counts[site]
            match_counts = {
                series_id: (counts_by_match[site], counts_by_match["n"])
                for series_id, counts_by_match in team_match_counts.items()
            }
            matches_seen, matches_total = _match_support(
                match_counts, _rate(league_k, league_n)
            )
            stats = plant_stats.get(site, {})
            attack_k, attack_n = int(stats.get("team_k", 0)), int(stats.get("team_n", 0))
            league_attack_k = int(stats.get("league_k", 0))
            league_attack_n = int(stats.get("league_n", 0))
            line = (
                f"On {display_map(M)} defence, site {site} had the fewest defenders at 0:{seconds:02d} "
                f"in {k}/{team_n} rounds (league {100 * _rate(league_k, league_n):.0f}%). "
                f"Attackers who planted {site} against them won {attack_k}/{attack_n} "
                f"(league {100 * _rate(league_attack_k, league_attack_n):.0f}%)."
            )
            item = _item(
                feature="a40",
                kind="attack_plan",
                title=f"Thin site at 0:{seconds:02d}: {site}",
                line=line,
                k=k,
                n=team_n,
                league_k=league_k,
                league_n=league_n,
                watch=_watch_rows(
                    [
                        (row, seconds, f"Site {site}")
                        for row in team_rows[site]
                    ],
                    series_info,
                ),
                validated=validated,
                headline=f"Site {site} light at 0:40",
                plan=f"On a late hit, site {site} has been their lighter site at 0:40.",
                matches_seen=matches_seen,
                matches_total=matches_total,
            )
            item["site_attack_stats"] = {
                "team_k": attack_k,
                "team_n": attack_n,
                "team_rate": round(_rate(attack_k, attack_n), 6),
                "league_k": league_attack_k,
                "league_n": league_attack_n,
                "league_rate": round(_rate(league_attack_k, league_attack_n), 6),
            }
            item["site"] = site
            recommendations.append(item)
    return recommendations


def attack_plan_t20_note(
    rounds: list[dict[str, Any]], zones: dict[str, dict[str, Any]], T: str, M: str
) -> str:
    """Return one descriptive 0:20 light-site line without making it an item."""
    map_name = M.lower()
    team_counts: Counter[str] = Counter()
    league_counts: Counter[str] = Counter()
    for row in rounds:
        if str(row.get("map", "")).lower() != map_name:
            continue
        for defender in (team for team, side in _team_sides(row).items() if side == "defender"):
            counts, valid_n = _site_counts([(row, defender)], zones, "t20")
            if valid_n and counts:
                target = team_counts if defender == T else league_counts
                target[min(counts, key=lambda site: (counts[site], site))] += 1
    team_n, league_n = sum(team_counts.values()), sum(league_counts.values())
    if not team_n:
        return ""
    site = min(team_counts, key=lambda item: (-team_counts[item], item))
    return (
        f"Site {site} was their light site at 0:20 in {team_counts[site]}/{team_n} rounds; "
        f"league {100 * _rate(league_counts[site], league_n):.0f}%."
    )


def _utility_casts(
    rounds: list[dict[str, Any]],
    callouts: dict[str, dict[str, Any]],
    map_name: str,
) -> list[tuple[dict[str, Any], str, str, str, str, str, str]]:
    """Return one earliest qualifying cast per defender-player ability and round."""
    result: list[tuple[dict[str, Any], str, str, str, str, str, str]] = []
    for row in rounds:
        players = row.get("players", {})
        casts = row.get("casts", [])
        map_callouts = callouts.get(map_name, {})
        if not isinstance(players, dict) or not isinstance(casts, list):
            continue
        earliest: dict[tuple[str, str], dict[str, Any]] = {}
        for cast in casts:
            if (
                not isinstance(cast, dict)
                or cast.get("ability") not in _UTILITY_ABILITIES
                or not isinstance(cast.get("t"), (int, float))
                or not 0 <= cast["t"] <= 20
            ):
                continue
            player_id, ability = str(cast.get("player", "")), str(cast["ability"])
            player = players.get(player_id)
            if not isinstance(player, dict) or player.get("side") != "defender":
                continue
            key = (player_id, ability)
            if key not in earliest or cast["t"] < earliest[key]["t"]:
                earliest[key] = cast
        if not isinstance(map_callouts, dict) or not map_callouts.get("callouts"):
            continue
        for (player_id, ability), cast in earliest.items():
            player = players[player_id]
            x, y = cast.get("x"), cast.get("y")
            if not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
                continue
            result.append(
                (
                    row,
                    team_identity(player) or "",
                    player_id,
                    str(player.get("name") or "Unknown player"),
                    str(player.get("agent") or "unknown").lower(),
                    ability,
                    spot_of((x, y), map_callouts),
                )
            )
    return result


def utility_to_clear(
    rounds: list[dict[str, Any]],
    zones: dict[str, dict[str, Any]],
    callouts: dict[str, dict[str, Any]],
    T: str,
    M: str,
    *,
    series_info: dict[str, dict[str, Any]] | None = None,
    validated: bool = True,
) -> list[dict[str, Any]]:
    """Find each opponent defender's most common early A3 utility cast spot."""
    del zones
    map_name = M.lower()
    map_rows = [row for row in rounds if str(row.get("map", "")).lower() == map_name]
    casts = _utility_casts(map_rows, callouts, map_name)
    team_counts: defaultdict[tuple[str, str, str, str, str], Counter[str]] = defaultdict(Counter)
    league_counts: defaultdict[tuple[str, str], Counter[str]] = defaultdict(Counter)
    team_cast_rows: defaultdict[tuple[str, str, str, str, str, str], list[dict[str, Any]]] = defaultdict(list)
    team_match_casts: defaultdict[tuple[str, str, str, str, str], defaultdict[str, Counter[str]]] = defaultdict(
        lambda: defaultdict(Counter)
    )
    relevant_rounds: Counter[str] = Counter()
    for row in map_rows:
        if T in _team_sides(row):
            relevant_rounds[str(row.get("series_id", ""))] += 1
    for row, team, player_id, name, agent, ability, spot in casts:
        if team == T:
            key = (player_id, name, agent, ability, team)
            team_counts[key][spot] += 1
            team_cast_rows[(*key, spot)].append(row)
            series_id = str(row.get("series_id", ""))
            team_match_casts[key][series_id]["n"] += 1
            team_match_casts[key][series_id][spot] += 1
        else:
            league_counts[(agent, ability)][spot] += 1

    recommendations: list[dict[str, Any]] = []
    for key, counts in sorted(team_counts.items(), key=lambda entry: (entry[0][1].casefold(), entry[0][2], entry[0][3])):
        player_id, name, agent, ability, _team = key
        spot = min(counts, key=lambda item: (-counts[item], item))
        k, n = counts[spot], sum(counts.values())
        league = league_counts[(agent, ability)]
        league_n, league_k = sum(league.values()), league[spot]
        match_counts = {
            series_id: (counts_by_match[spot], counts_by_match["n"])
            for series_id, counts_by_match in team_match_casts[key].items()
        }
        for series_id in relevant_rounds:
            match_counts.setdefault(series_id, (0, 0))
        matches_seen, matches_total = _match_support(
            match_counts,
            _rate(league_k, league_n),
            relevant_rounds=dict(relevant_rounds),
        )
        display_agent = agent_name(agent)
        display_ability = ability_name(ability)
        line = (
            f"{name} ({display_agent}) used {display_ability} at {spot} by 0:20 "
            f"in {k}/{n} defence rounds (league {display_agent} on {display_map(M)}: "
            f"{100 * _rate(league_k, league_n):.0f}%)."
        )
        item = _item(
                feature="c",
                kind="utility",
                title=f"Clear {possessive_name(name)} {display_ability} at {spot}",
                line=line,
                k=k,
                n=n,
                league_k=league_k,
                league_n=league_n,
                watch=_watch_rows(
                    [
                        (row, 20, spot)
                        for row in team_cast_rows[(*key, spot)]
                    ],
                    series_info,
                ),
                validated=validated,
                headline=f"{spot} · {display_ability} by 0:20",
                plan=_utility_plan(ability, display_ability, spot),
                matches_seen=matches_seen,
                matches_total=matches_total,
            )
        item.update({"player": name, "agent": agent, "ability": ability, "spot": spot})
        recommendations.append(item)
    recommendations.sort(key=lambda item: (-item["score"], -item["n"], item["title"].casefold()))
    return recommendations


def _situation_title(situation: str) -> str:
    """Format a validated A3 situation as a short human-readable phrase."""
    side, kind, value = situation.split(":")
    side_name = "defence" if side == "defender" else "attack"
    if kind == "opening":
        outcome = "winning" if value == "won" else "losing"
        return f"on {side_name} after {outcome} the opening duel"
    own, opponent = value.split("_vs_")
    own_buy = "full-buy" if own == "full" else "eco/force"
    opponent_buy = "full-buy" if opponent == "full" else "eco/force"
    return f"on {side_name} in {own_buy} vs {opponent_buy} rounds"


def _weak_spot_copy(situation: str, k: int, n: int, league_rate: float) -> tuple[str, str]:
    """Describe the opponent's situation and suggest a Cloud9 response."""
    side, kind, value = situation.split(":")
    side_name = "defence" if side == "defender" else "attack"
    league = f"{100 * league_rate:.0f}%"
    if kind == "opening":
        if side == "defender":
            if value == "won":
                return (
                    "Their defence after winning the first duel",
                    f"Down a player on attack? Keep playing the round: they won only {k}/{n} of these (league {league}).",
                )
            return (
                "Their defence after losing the first duel",
                f"After an early pick on attack, push the advantage: they won only {k}/{n} of these (league {league}).",
            )
        if value == "won":
            return (
                "Their attack after winning the first duel",
                f"Down a player on defence? Keep your positions: they won only {k}/{n} of these (league {league}).",
            )
        return (
            "Their attack after losing the first duel",
            f"After an early pick on defence, hold your positions: they won only {k}/{n} of these (league {league}).",
        )

    their_buy, our_buy = value.split("_vs_")
    their_buy_name = "full-buy" if their_buy == "full" else "eco/force"
    our_buy_name = (
        "a full buy"
        if their_buy == "eco_force" and our_buy == "full"
        else "full buy"
        if our_buy == "full"
        else "your eco/force"
    )
    headline = f"Their {their_buy_name} {side_name} vs {our_buy_name}"
    if side == "defender":
        if their_buy == "eco_force" and our_buy == "full":
            plan = f"When they save on defence, take fights with your full buy: they won only {k}/{n} (league {league})."
        elif their_buy == "full" and our_buy == "eco_force":
            plan = f"Force buys can work here: they won only {k}/{n} of these (league {league})."
        elif their_buy == "full" and our_buy == "full":
            plan = f"In full-buy rounds, they won only {k}/{n} on defence (league {league})."
        else:
            plan = f"In eco/force rounds, take fights on your terms: they won only {k}/{n} (league {league})."
    else:
        if their_buy == "eco_force" and our_buy == "full":
            plan = f"When they save on attack, contest space with your full buy: they won only {k}/{n} (league {league})."
        elif their_buy == "full" and our_buy == "eco_force":
            plan = f"On defence against their full buy, keep your setup disciplined: they won only {k}/{n} on attack (league {league})."
        elif their_buy == "full" and our_buy == "full":
            plan = f"In full-buy rounds, they won only {k}/{n} on attack (league {league})."
        else:
            plan = f"Against their eco/force attack, hold defensive positions: they won only {k}/{n} on attack (league {league})."
    return headline, plan


def weak_spots(
    rounds: list[dict[str, Any]],
    T: str,
    M: str,
    *,
    series_info: dict[str, dict[str, Any]] | None = None,
    validated: bool = True,
    team_display_name: str | None = None,
) -> list[dict[str, Any]]:
    """Find A3 opening and buy situations where the opponent trails league."""
    map_name = M.lower()
    map_rounds = _resolve_winners(
        [row for row in rounds if str(row.get("map", "")).lower() == map_name]
    )
    team_counts: defaultdict[str, Counter[str]] = defaultdict(Counter)
    league_counts: defaultdict[str, Counter[str]] = defaultdict(Counter)
    team_rows: defaultdict[str, list[dict[str, Any]]] = defaultdict(list)
    team_match_counts: defaultdict[str, defaultdict[str, Counter[str]]] = defaultdict(
        lambda: defaultdict(Counter)
    )
    for row in map_rounds:
        sides = _team_sides(row)
        if T in sides:
            for situation, won in _situation_records(row, T).items():
                team_counts[situation]["n"] += 1
                team_counts[situation]["k"] += int(won)
                team_rows[situation].append(row)
                series_id = str(row.get("series_id", ""))
                team_match_counts[situation][series_id]["n"] += 1
                team_match_counts[situation][series_id]["k"] += int(won)
        for team in sides:
            if team == T:
                continue
            for situation, won in _situation_records(row, team).items():
                league_counts[situation]["n"] += 1
                league_counts[situation]["k"] += int(won)

    recommendations: list[dict[str, Any]] = []
    for situation in sorted(team_counts):
        counts = team_counts[situation]
        league = league_counts[situation]
        n, league_n = counts["n"], league["n"]
        k, league_k = counts["k"], league["k"]
        if not n or (league_n and _rate(k, n) >= _rate(league_k, league_n)):
            continue
        title = _situation_title(situation).capitalize()
        reverse = True
        match_counts = {
            series_id: (match["k"], match["n"])
            for series_id, match in team_match_counts[situation].items()
        }
        matches_seen, matches_total = _match_support(
            match_counts, _rate(league_k, league_n), reverse=reverse
        )
        side_name, condition, outcome = situation.split(":")
        side = "their_attack" if side_name == "attacker" else "their_defence"
        headline, plan = _weak_spot_copy(situation, k, n, _rate(league_k, league_n))
        line = (
            f"{team_display_name or T} won {k}/{n} rounds {_situation_title(situation)} on {display_map(M)} "
            f"(league {100 * _rate(league_k, league_n):.0f}%)."
        )
        recommendations.append(
            _item(
                feature="f",
                kind="weak_spot",
                title=title,
                line=line,
                k=k,
                n=n,
                league_k=league_k,
                league_n=league_n,
                watch=_watch_rows(
                    [(row, 0, _situation_title(situation)) for row in team_rows[situation]],
                    series_info,
                ),
                reverse=True,
                validated=validated,
                side=side,
                headline=headline,
                plan=plan,
                matches_seen=matches_seen,
                matches_total=matches_total,
            )
        )
    recommendations.sort(key=lambda item: (-item["score"], -item["n"], item["title"].casefold()))
    return recommendations


def weak_spots_all_maps(
    rounds: list[dict[str, Any]],
    T: str,
    maps: list[str],
    *,
    series_info: dict[str, dict[str, Any]] | None = None,
    validated: bool = True,
    team_display_name: str | None = None,
) -> list[dict[str, Any]]:
    """Pool weak situations across maps and weight league rates by team rounds."""
    selected_maps = {map_name.lower() for map_name in maps}
    selected_rounds = _resolve_winners(
        [row for row in rounds if str(row.get("map", "")).lower() in selected_maps]
    )
    team_counts: defaultdict[str, Counter[str]] = defaultdict(Counter)
    team_rows: defaultdict[str, list[dict[str, Any]]] = defaultdict(list)
    team_match_counts: defaultdict[str, defaultdict[str, Counter[str]]] = defaultdict(
        lambda: defaultdict(Counter)
    )
    team_rounds_by_map: Counter[str] = Counter()
    league_counts_by_map: defaultdict[str, defaultdict[str, Counter[str]]] = defaultdict(
        lambda: defaultdict(Counter)
    )
    for row in selected_rounds:
        map_name = str(row.get("map", "")).lower()
        sides = _team_sides(row)
        if T in sides:
            team_rounds_by_map[map_name] += 1
            for situation, won in _situation_records(row, T).items():
                team_counts[situation]["n"] += 1
                team_counts[situation]["k"] += int(won)
                team_rows[situation].append(row)
                series_id = str(row.get("series_id", ""))
                team_match_counts[situation][series_id]["n"] += 1
                team_match_counts[situation][series_id]["k"] += int(won)
        for team in sides:
            if team == T:
                continue
            for situation, won in _situation_records(row, team).items():
                league_counts_by_map[map_name][situation]["n"] += 1
                league_counts_by_map[map_name][situation]["k"] += int(won)

    weighted_league: defaultdict[str, list[float]] = defaultdict(lambda: [0.0, 0.0])
    for map_name, team_round_n in team_rounds_by_map.items():
        for situation, counts in league_counts_by_map[map_name].items():
            if counts["n"]:
                rate = counts["k"] / counts["n"]
                weighted_league[situation][0] += rate * team_round_n
                weighted_league[situation][1] += team_round_n

    recommendations: list[dict[str, Any]] = []
    for situation in sorted(team_counts):
        counts = team_counts[situation]
        weighted = weighted_league[situation]
        n = counts["n"]
        league_n = int(weighted[1])
        league_rate = weighted[0] / weighted[1] if weighted[1] else 0.0
        league_k = league_rate * league_n
        k = counts["k"]
        if not n or not league_n or _rate(k, n) >= league_rate:
            continue
        match_counts = {
            series_id: (match["k"], match["n"])
            for series_id, match in team_match_counts[situation].items()
        }
        matches_seen, matches_total = _match_support(match_counts, league_rate, reverse=True)
        headline, plan = _weak_spot_copy(situation, k, n, league_rate)
        recommendations.append(
            _item(
                feature="f",
                kind="weak_spot",
                title=_situation_title(situation).capitalize(),
                line=(
                    f"{team_display_name or T} won {k}/{n} rounds {_situation_title(situation)} "
                    f"across maps (league {100 * league_rate:.0f}%)."
                ),
                k=k,
                n=n,
                league_k=league_k,
                league_n=league_n,
                watch=_watch_rows(
                    [(row, 0, _situation_title(situation)) for row in team_rows[situation]],
                    series_info,
                ),
                reverse=True,
                validated=validated,
                side="their_attack" if situation.split(":", 1)[0] == "attacker" else "their_defence",
                headline=headline,
                plan=plan,
                matches_seen=matches_seen,
                matches_total=matches_total,
            )
        )
        recommendations[-1]["scope"] = "all_maps"
    recommendations.sort(key=lambda item: (-item["score"], -item["n"], item["title"].casefold()))
    return recommendations


def habit_item(
    habit: dict[str, Any],
    rounds: list[dict[str, Any]],
    zones: dict[str, dict[str, Any]],
    *,
    validated: bool = True,
) -> dict[str, Any]:
    """Build a Wilson-gated position habit card from aggregate card counts."""
    player_name = str(habit.get("player", "Unknown player"))
    zone = str(habit.get("zone", "Unknown zone"))
    map_name = str(habit.get("map", "")).lower()
    team = str(habit.get("team", ""))
    agent = str(habit.get("agent", "unknown")).lower()
    zone_data = zones.get(map_name, {})
    match_counts: defaultdict[str, Counter[str]] = defaultdict(Counter)
    for row in rounds:
        if str(row.get("map", "")).lower() != map_name:
            continue
        series_id = str(row.get("series_id", ""))
        players = row.get("players", {})
        if not isinstance(players, dict):
            continue
        for player_id, player in players.items():
            if (
                not isinstance(player, dict)
                or team_identity(player) != team
                or str(player.get("name", "")) != player_name
                or str(player.get("agent") or "unknown").lower() != agent
            ):
                continue
            position = row.get("samples", {}).get("t15", {}).get(str(player_id))
            if not isinstance(position, (list, tuple)) or len(position) < 2 or not zone_data.get("sites"):
                continue
            # The stored card's aggregate k/n is used for Wilson gating; match support
            # is counted from this player's sampled positions in each series.
            match_counts[series_id]["n"] += 1
            if zone_of(position, zone_data["sites"]) == zone:
                match_counts[series_id]["k"] += 1
    support = {
        series_id: (counts["k"], counts["n"])
        for series_id, counts in match_counts.items()
    }
    league_k = int(habit.get("league_k", 0))
    league_n = int(habit.get("league_n", 0))
    matches_seen, matches_total = _match_support(support, _rate(league_k, league_n))
    k, n = int(habit.get("k", 0)), int(habit.get("n", 0))
    line = (
        f"{player_name} ({agent_name(agent)}) held {zone} at 0:15 in {k}/{n} rounds "
        f"(league {100 * _rate(league_k, league_n):.0f}%)."
    )
    item = _item(
        feature="habit",
        kind="habit",
        title=f"{player_name} holds {zone} at 0:15",
        line=line,
        k=k,
        n=n,
        league_k=league_k,
        league_n=league_n,
        watch=[],
        validated=validated,
        side="their_defence",
        headline=f"Holds {zone} at 0:15",
        plan=f"Check {zone} first for {player_name} around 0:15.",
        matches_seen=matches_seen,
        matches_total=matches_total,
    )
    item.update({"player": player_name, "agent": agent, "zone": zone, "map": map_name})
    return item


def today_top3(
    items: list[dict[str, Any]],
    *,
    all_maps_items: list[dict[str, Any]] | None = None,
    other_map_items: list[dict[str, Any]] | None = None,
    use_today_features: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Fill Use today in map, pooled, other-map, and descriptive priority order."""
    all_sources = items + (all_maps_items or []) + (other_map_items or [])
    for item in all_sources:
        item["use_today"] = False

    result: list[dict[str, Any]] = []
    allowed_features = use_today_features
    if allowed_features is None:
        allowed_features = {
            str(item.get("feature"))
            for item in all_sources
            if item.get("team_specific") is not False
        }
    candidates = [
        item
        for item in items
        if item.get("feature") in {"a40", "c", "f"}
        and item.get("kind") != "habit"
    ]
    ordered = sorted(
        (item for item in candidates if item.get("feature") in allowed_features),
        key=lambda item: (
            -float(item.get("score", 0.0)),
            -int(item.get("n", 0)),
            str(item.get("headline", item.get("title", ""))),
        )
    )
    for item in ordered:
        if (
            item.get("passes") is not True
            or item.get("validated") is not True
            or item.get("baseline") == "insufficient"
            or item.get("descriptive") is True
            or item.get("team_specific") is False
        ):
            continue
        result.append(item)
        item["scope"] = "on_map"
        item["use_today"] = True
        if len(result) == 3:
            return result
    for item in sorted(
        all_maps_items or [],
        key=lambda value: (-float(value.get("score", 0.0)), -int(value.get("n", 0)), str(value.get("title", ""))),
    ):
        if item.get("feature") not in allowed_features or not _is_passing_item(item):
            continue
        item["scope"] = "all_maps"
        item["use_today"] = True
        result.append(item)
        if len(result) == 3:
            return result
    other_candidates = sorted(
        (
            item
            for item in (other_map_items or [])
            if item.get("feature") in allowed_features and _is_passing_item(item)
        ),
        key=lambda value: (-float(value.get("score", 0.0)), -int(value.get("n", 0)), str(value.get("title", ""))),
    )[:2]
    for item in other_candidates:
        item["scope"] = "other_map"
        item["use_today"] = True
        result.append(item)
        if len(result) == 3:
            return result
    descriptive = [
        item
        for item in candidates
        if item.get("feature") in {"a40", "c", "f"}
        and (item.get("passes") is not True or item.get("team_specific") is False)
        and int(item.get("n", 0)) >= 8
        and item.get("baseline") == "available"
        and int(item.get("league_n", 0)) > 0
    ]
    if descriptive:
        item = max(
            descriptive,
            key=lambda value: (
                abs(float(value.get("rate", 0.0)) - float(value.get("league_rate", 0.0))),
                float(value.get("score", 0.0)),
                int(value.get("n", 0)),
            ),
        )
        item["descriptive"] = True
        item["scope"] = "on_map"
        item["use_today"] = True
        if item.get("team_specific") is False:
            item["note"] = "Also common in the league"
        result.append(item)
    return result


def _is_passing_item(item: dict[str, Any]) -> bool:
    """Return whether an item meets every existing validation and baseline gate."""
    return (
        item.get("feature") in {"a40", "c", "f"}
        and item.get("passes") is True
        and item.get("validated") is True
        and item.get("baseline") != "insufficient"
        and item.get("team_specific") is not False
        and item.get("descriptive") is not True
    )