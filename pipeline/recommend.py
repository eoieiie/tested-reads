"""Build aggregate, coach-facing recommendations for one opponent and map."""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any

from pipeline.candidates import (
    _UTILITY_ABILITIES,
    _plant_site,
    _resolve_winners,
    _situation_records,
    _site_counts,
    _top,
    _team_sides,
    site_attack_stats,
    utility_cast_in_window,
)
from pipeline.candidates2 import _MIN_TRAIN, _buy_types, _feature_observations
from pipeline.chronology import parse_scheduled_start
from pipeline.history import team_map_history_rounds, validate_history
from pipeline.names import ability_name, agent_name, map_name as display_map, possessive_name
from pipeline.team_names import team_id as team_identity
from pipeline.zones import spot_of, zone_of

_ABILITY_FAMILIES = {
    **dict.fromkeys(("trapwire", "alarmbot", "turret", "spycam", "nanoswarm", "razorvine", "shear", "arc-rose", "sonic-sensor", "trademark", "cyber-cage", "steel-garden"), "placed"),
    **dict.fromkeys(("recon-bolt", "owl-drone", "haunt", "prowler", "zero-point", "stealth-drone", "seize", "trailblazer"), "recon"),
    **dict.fromkeys(("dark-cover", "sky-smoke", "nebula", "smoke-screen", "toxic-screen", "high-tide", "cascade", "cosmic-divide", "cove", "cloudburst"), "smoke"),
    **dict.fromkeys(("gravnet", "flashpoint", "curveball", "blindside", "guiding-light", "flash-drive", "aftershock", "fault-line", "rolling-thunder", "slow-orb", "incendiary", "hot-hands", "snake-bite", "paint-shells", "molly", "grenade"), "contact"),
}
_ABILITY_VERBS = {
    **dict.fromkeys(("zero-point", "haunt", "seize", "curveball", "blindside", "flash-drive", "gravnet", "slow-orb", "hot-hands", "snake-bite", "paint-shells", "molly", "grenade"), "throws"),
    **dict.fromkeys(("recon-bolt", "flashpoint", "aftershock", "fault-line", "rolling-thunder", "incendiary"), "fires"),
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


def stands_out(item: dict[str, Any]) -> bool:
    """Return whether an item has at least eight rounds and a distinct league rate."""
    try:
        k, n = int(item.get("k", 0)), int(item.get("n", 0))
        league_n = int(item.get("league_n", 0))
        league_rate = float(item.get("league_rate", 0.0))
    except (TypeError, ValueError):
        return False
    if (
        item.get("validated") is False
        or item.get("baseline") == "insufficient"
        or n < 8
        or k < 0
        or k > n
        or league_n <= 0
        or not math.isfinite(league_rate)
    ):
        return False
    lower, upper = wilson(k, n)
    if item.get("kind") == "weak_spot" or item.get("feature") == "f":
        return league_rate > upper
    return league_rate < lower or league_rate > upper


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


def _watch_context(row: dict[str, Any], team: str, names: dict[str, str]) -> dict[str, Any]:
    """Attach the safe public name of the other team to an internal round."""
    players = row.get("players", {})
    opponents = {
        identity
        for player in players.values() if isinstance(player, dict)
        if (identity := team_identity(player)) is not None and identity != team
    } if isinstance(players, dict) else set()
    identifier = next(iter(opponents)) if len(opponents) == 1 else ""
    name = names.get(identifier, "")
    return {**row, "watch_opponent": name if name and name != identifier else "Unknown opponent"}


def _watch_rows(
    rows: list[tuple[dict[str, Any], int | float | None, str]],
    series_info: dict[str, dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Convert internal round matches to recent privacy-safe watch references."""
    ordered = sorted(rows, key=lambda match: _recent_key(match[0]), reverse=True)
    result: list[dict[str, Any]] = []
    groups: dict[str, int] = {}
    for round_data, time, note in ordered[:12]:
        series_id = str(round_data.get("series_id", ""))
        groups.setdefault(series_id, len(groups) + 1)
        metadata = (series_info or {}).get(series_id, {})
        reference = {
            "match_group": groups[series_id],
            "event": str(metadata.get("event", round_data.get("event", ""))),
            "date": str(metadata.get("date", round_data.get("date", ""))),
            "map_number": int(round_data.get("game_index", 0) or 0) + 1,
            "round_number": int(round_data.get("round_number", 0) or 0),
            "note": note,
        }
        if isinstance(time, (int, float)) and math.isfinite(time):
            reference["t"] = time
        if round_data.get("watch_opponent"):
            reference["opponent"] = str(round_data["watch_opponent"])
        if round_data.get("map"):
            reference["map"] = display_map(str(round_data["map"]))
        try:
            started = datetime.fromisoformat(str(round_data.get("started_at", "")).replace("Z", "+00:00"))
            if started.tzinfo is not None and started.utcoffset() is not None:
                reference["round_start_utc"] = started.astimezone(timezone.utc).strftime("%H:%M")
        except ValueError:
            pass
        result.append(reference)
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
    minimum_observations = _MIN_TRAIN.get(feature, 8)
    minimum_league_n = _MIN_TRAIN.get(feature, 15 if feature == "c" else 20)
    baseline_sufficient = league_n >= minimum_league_n and league_k > 0
    passes = (
        n >= minimum_observations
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
        "stat": (f"{k} of {n} won · league {100 * league_rate:.0f}%" if feature == "f"
                 else f"{k}/{n} · league {100 * league_rate:.0f}%"),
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


def _movement_counts(rounds: list[dict[str, Any]], info: dict[str, Any]) -> Counter[tuple[str, str]]:
    """Count attacker-round transitions into callouts at 30 and 40 seconds."""
    counts: Counter[tuple[str, str]] = Counter()
    if not info.get("callouts"):
        return counts
    positions: dict[tuple[int | float, int | float], str] = {}
    for row in rounds:
        players, samples = row.get("players", {}), row.get("samples", {})
        if not isinstance(players, dict) or not isinstance(samples, dict):
            continue
        for player_id, player in players.items():
            if not isinstance(player, dict) or player.get("side") != "attacker":
                continue
            names: dict[str, str] = {}
            for label in ("t20", "t30", "t40"):
                sample = samples.get(label, {})
                position = sample.get(player_id) if isinstance(sample, dict) else None
                if (not isinstance(position, (list, tuple)) or len(position) < 2
                        or not all(isinstance(value, (int, float)) and math.isfinite(value) for value in position[:2])):
                    continue
                xy = (position[0], position[1])
                if xy not in positions:
                    positions[xy] = spot_of(xy, info)
                names[label] = positions[xy]
            for previous, current in (("t20", "t30"), ("t30", "t40")):
                origin, destination = names.get(previous), names.get(current)
                if origin and destination and origin != destination and "spawn" not in origin.casefold():
                    counts[(destination, origin)] += 1
    return counts


def _approach_for_spot(spot: str, counts: Counter[tuple[str, str]]) -> tuple[str, int, int] | None:
    """Return a sufficiently common observed approach and its support."""
    origins = {origin: count for (destination, origin), count in counts.items() if destination == spot and count > 0}
    n = sum(origins.values())
    if n < 10:
        return None
    approach = min(origins, key=lambda origin: (-origins[origin], origin))
    k = origins[approach]
    return (approach, k, n) if 5 * k >= 2 * n else None


def _utility_plan(ability: str, display_ability: str, spot: str, agent: str = "The player", approach: str | None = None) -> str:
    """Suggest an action using only the player's observed cast position."""
    family = _ABILITY_FAMILIES.get(ability.lower(), "other")
    verb = "sets up" if family == "placed" else _ABILITY_VERBS.get(ability.lower(), "uses")
    prefix = f"{agent} {verb} {display_ability} from {spot}"
    if family == "placed":
        action = {
            "turret": (f"clear {spot} with utility or a drone" if approach
                       else f"clear likely angles around {spot} with utility before you walk in"),
            "alarmbot": f"at {spot}, use a fast entry to trip it, or shoot it if you see it",
            "nanoswarm": f"at {spot}, keep moving on entry and consider a different plant position",
        }.get(ability.lower(), f"clear the {spot} approach with utility before you walk in")
    elif family == "recon":
        action = f"hold your first peek until the info utility ends, or break the line from {spot}"
    elif family == "smoke":
        action = f"at {spot}, time your entry for when it fades, or take another lane"
    elif family == "contact":
        action = f"at {spot}, don't stack at the entry"
    else:
        action = f"at {spot}, play around it"
    if approach:
        return f"{prefix}: attackers usually reach {spot} through {approach}; {action}."
    return f"{prefix}: {action}."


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
                f"On {display_map(M)}, site {site} had the fewest defenders {seconds} s after barriers drop "
                f"in {k} of the {team_n} defence rounds with position samples (league {100 * _rate(league_k, league_n):.0f}%). "
                f"Attackers won {attack_k} of {attack_n} rounds where they planted {site} against them "
                f"(league {100 * _rate(league_attack_k, league_attack_n):.0f}%)."
            )
            item = _item(
                feature="a40",
                kind="attack_plan",
                title=f"Thin site {seconds} s after barriers drop: {site}",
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
                headline=f"Site {site} light 40 s after barriers drop",
                plan=f"On a late hit, site {site} has been their lighter site 40 s after barriers drop.",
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
        f"Site {site} was their light site 20 s after barriers drop in {team_counts[site]} of {team_n} defence rounds with position samples; "
        f"league {100 * _rate(league_counts[site], league_n):.0f}%."
    )


def _utility_casts(
    rounds: list[dict[str, Any]],
    callouts: dict[str, dict[str, Any]],
    map_name: str,
) -> list[tuple[dict[str, Any], str, str, str, str, str, str, int | float]]:
    """Return one earliest qualifying cast per defender-player ability and round."""
    result: list[tuple[dict[str, Any], str, str, str, str, str, str, int | float]] = []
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
                or not utility_cast_in_window(cast.get("t"))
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
                    cast["t"],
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
    include_player_id: bool = False,
    movement_counts: Counter[tuple[str, str]] | None = None,
) -> list[dict[str, Any]]:
    """Find each opponent defender's most common early A3 utility cast spot."""
    del zones
    map_name = M.lower()
    map_rows = [row for row in rounds if str(row.get("map", "")).lower() == map_name]
    if movement_counts is None:
        movement_counts = _movement_counts(map_rows, callouts.get(map_name, {}))
    casts = _utility_casts(map_rows, callouts, map_name)
    team_counts: defaultdict[tuple[str, str, str, str, str], Counter[str]] = defaultdict(Counter)
    league_counts: defaultdict[tuple[str, str], Counter[str]] = defaultdict(Counter)
    team_cast_rows: defaultdict[tuple[str, str, str, str, str, str], list[tuple[dict[str, Any], int | float]]] = defaultdict(list)
    team_match_casts: defaultdict[tuple[str, str, str, str, str], defaultdict[str, Counter[str]]] = defaultdict(
        lambda: defaultdict(Counter)
    )
    relevant_rounds: Counter[str] = Counter()
    for row in map_rows:
        if T in _team_sides(row):
            relevant_rounds[str(row.get("series_id", ""))] += 1
    for row, team, player_id, name, agent, ability, spot, time in casts:
        if team == T:
            key = (player_id, name, agent, ability, team)
            team_counts[key][spot] += 1
            team_cast_rows[(*key, spot)].append((row, time))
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
        selected_casts = team_cast_rows[(*key, spot)]
        line = (
            f"{name} ({display_agent}) cast {display_ability} from {spot} in {k} of the {n} "
            f"defence rounds where they used it before or within 20 s after barriers drop "
            f"(league {display_agent} on {display_map(M)}: {100 * _rate(league_k, league_n):.0f}%)."
        )
        approach = _approach_for_spot(spot, movement_counts)
        item = _item(
                feature="c",
                kind="utility",
                title=f"{possessive_name(name)} {display_ability} cast from {spot}",
                line=line,
                k=k,
                n=n,
                league_k=league_k,
                league_n=league_n,
                watch=_watch_rows(
                    [(row, time, spot) for row, time in selected_casts],
                    series_info,
                ),
                validated=validated,
                headline=f"{spot} · {display_ability}, early setup",
                plan=_utility_plan(ability, display_ability, spot, display_agent, approach[0] if approach else None),
                matches_seen=matches_seen,
                matches_total=matches_total,
            )
        item.update({"player": name, "agent": agent, "ability": ability, "spot": spot})
        if approach:
            item["approach"] = {"zone": approach[0], "k": approach[1], "n": approach[2]}
        if include_player_id:
            item["player_id"] = player_id
        item["stat"] = f"{k} of {n} uses · league {100 * _rate(league_k, league_n):.0f}%"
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


def _weak_spot_action(situation: str) -> str:
    """Suggest a specific response to each below-league situation."""
    return {
        "defender:opening:won": "Down a player on attack, regroup and trade together to keep the round alive.",
        "defender:opening:lost": "After an early pick on attack, trade together and press the player advantage.",
        "attacker:opening:won": "Down a player on defence, stay disciplined and play together for the retake.",
        "attacker:opening:lost": "After an early pick on defence, hold your positions and trade the next contact.",
        "defender:buy:eco_force_vs_full": "Against their eco/force defence, use your full buy to clear close angles and trade entries.",
        "defender:buy:full_vs_eco_force": "On your eco/force attack, group for a traded entry and recover their weapons.",
        "defender:buy:full_vs_full": "On full-buy attack rounds, take space together and trade into the site.",
        "defender:buy:eco_force_vs_eco_force": "In eco/force attack rounds, group up and take fights on your terms.",
        "attacker:buy:eco_force_vs_full": "Against their eco/force attack, use your full buy to contest space without giving away weapons.",
        "attacker:buy:full_vs_eco_force": "On eco/force defence against their full buy, hold crossfires and trade together.",
        "attacker:buy:full_vs_full": "On full-buy defence rounds, hold your standard setup and play for retakes: their full-buy attacks convert less often than the league.",
        "attacker:buy:eco_force_vs_eco_force": "Against their eco/force attack with your own eco/force, hold defensive positions and trade contact.",
    }[situation]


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
        headline, _ = _weak_spot_copy(situation, k, n, _rate(league_k, league_n))
        plan = _weak_spot_action(situation)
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
                    [(row, (row.get("first_kill") or {}).get("t") if condition == "opening" else None, _situation_title(situation)) for row in team_rows[situation]],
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
        headline, _ = _weak_spot_copy(situation, k, n, league_rate)
        plan = _weak_spot_action(situation)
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
                    [(row, (row.get("first_kill") or {}).get("t") if ":opening:" in situation else None, _situation_title(situation)) for row in team_rows[situation]],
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
        f"{player_name} ({agent_name(agent)}) held {zone} 15 s after barriers drop in {k} of the {n} defence rounds with their position sampled "
        f"(league {100 * _rate(league_k, league_n):.0f}%)."
    )
    item = _item(
        feature="habit",
        kind="habit",
        title=f"{player_name} holds {zone} 15 s after barriers drop",
        line=line,
        k=k,
        n=n,
        league_k=league_k,
        league_n=league_n,
        watch=[],
        validated=validated,
        side="their_defence",
        headline=f"Holds {zone} 15 s after barriers drop",
        plan=f"Check {zone} first for {player_name} around 15 s after barriers drop.",
        matches_seen=matches_seen,
        matches_total=matches_total,
    )
    item.update({"player": player_name, "agent": agent, "zone": zone, "map": map_name})
    return item


def candidate_signal_items(
    rounds: list[dict[str, Any]],
    zones: dict[str, dict[str, Any]],
    callouts: dict[str, dict[str, Any]],
    T: str,
    M: str,
    *,
    usable_features: set[str],
    usable_classes: set[str] | None = None,
    series_info: dict[str, dict[str, Any]] | None = None,
    history: str | None = None,
    reference_time: Any = None,
    team_names: dict[str, str] | None = None,
    movement_counts: Counter[tuple[str, str]] | None = None,
) -> dict[str, list[dict[str, Any]]]:
    """Build map-level recommendation items for validated candidate signals."""
    result: dict[str, list[dict[str, Any]]] = {"attacks": [], "utility": []}
    features = {"p_att", "p_def", "p_util", "s", "q", "x"} & usable_features
    if not features:
        return result
    if movement_counts is None and "p_util" in features:
        reference = parse_scheduled_start(reference_time) if history is not None else None
        movement_rows = [
            row for row in rounds
            if str(row.get("map", "")).lower() == M.lower()
            and (history is None or (reference is not None
                 and (start := parse_scheduled_start(row.get("scheduled_start"))) is not None
                 and start < reference))
        ]
        movement_counts = _movement_counts(movement_rows, callouts.get(M.lower(), {}))
    if history is not None:
        history = validate_history(history)
        if reference_time is None:
            return result
        rounds = team_map_history_rounds(rounds, T, M, reference_time, history)
    map_rounds = [row for row in rounds if str(row.get("map", "")).lower() == M.lower()]
    buy_types = _buy_types(rounds)
    for feature in sorted(features):
        team_records: list[tuple[Any, Any, Any, dict[str, Any]]] = []
        league_counts: defaultdict[Any, Counter[str]] = defaultdict(Counter)
        for row in map_rounds:
            sides = _team_sides(row)
            if T in sides:
                values = _feature_observations(
                    feature, [(row, T)], zones, callouts, buy_types
                )
                team_records.extend((*value, row) for value in values)
            for other_team in sides:
                if other_team == T:
                    continue
                values = _feature_observations(
                    feature, [(row, other_team)], zones, callouts, buy_types
                )
                for _model_key, league_key, label in values:
                    league_counts[league_key][label] += 1
        grouped: defaultdict[Any, list[tuple[Any, Any, Any, dict[str, Any]]]] = defaultdict(list)
        for record in team_records:
            grouped[record[0]].append(record)
        for model_key, records in grouped.items():
            if (
                feature == "s"
                and usable_classes is not None
                and str(model_key[0]) not in usable_classes
            ):
                continue
            counts = Counter(record[2] for record in records)
            if sum(counts.values()) < _MIN_TRAIN[feature]:
                continue
            selected = _top(counts)[0]
            k, n = counts[selected], sum(counts.values())
            _model_key, league_key, _actual, first_row = records[0]
            baseline = league_counts[league_key]
            league_n = sum(baseline.values())
            league_k = baseline[selected]
            league_rate = _rate(league_k, league_n)
            match_counts: defaultdict[str, list[int]] = defaultdict(lambda: [0, 0])
            watch_matches: list[tuple[dict[str, Any], int | float | None, str]] = []
            for _key, _baseline_key, actual, row in records:
                series_id = str(row.get("series_id", ""))
                match_counts[series_id][1] += 1
                match_counts[series_id][0] += actual == selected
                if actual == selected:
                    time = None
                    if feature == "p_def":
                        time = 20
                    elif feature == "p_util":
                        time = next(
                            (cast_time for _, team, player_id, _, _, ability, spot, cast_time
                             in _utility_casts([row], callouts, M.lower())
                             if team == T and (player_id, ability) == model_key and spot == selected),
                            None,
                        )
                    elif feature in {"p_att", "s"}:
                        sites = zones.get(M.lower(), {}).get("sites", [])
                        if _plant_site(row.get("plant"), sites) is not None:
                            time = row.get("plant_t")
                        elif feature == "s":
                            time = 40
                    elif feature == "q":
                        plant_t = row.get("plant_t")
                        time = plant_t + 10 if isinstance(plant_t, (int, float)) else None
                    watch_matches.append((row, time, f"Observed {selected}"))
            match_summary = {
                series: (values[0], values[1]) for series, values in match_counts.items()
            }
            matches_seen, matches_total = _match_support(match_summary, league_rate)
            if team_names is not None:
                watch_matches = [(_watch_context(row, T, team_names), time, note) for row, time, note in watch_matches]
            watch = _watch_rows(watch_matches, series_info)
            label = str(selected)
            title = headline = ""
            kind = ""
            side = "their_attack"
            plan = ""
            extra: dict[str, Any] = {}
            if feature in {"p_att", "p_def", "s"}:
                extra["site"] = label
            if feature == "p_att":
                title = headline = f"Pistol attack: {label} in {k}/{n} rounds"
                kind = "pistol_attack"
                plan = f"On pistol rounds, check {label} early and keep a defender ready to contest the plant."
            elif feature == "p_def":
                side = "their_defence"
                title = headline = f"Pistol defence: {label} stack in {k}/{n} rounds"
                kind = "pistol_defence"
                plan = f"On pistol, probe the less-stacked site and watch for their rotation from {label}."
            elif feature == "p_util":
                player_id, ability = model_key
                player = first_row.get("players", {}).get(str(player_id), {})
                agent = str(player.get("agent") or "unknown").lower()
                player_name = str(player.get("name") or "Unknown player")
                display_ability = ability_name(str(ability))
                title = headline = (
                    f"Pistol utility: {player_name} ({agent_name(agent)}) at {label} {k}/{n}"
                )
                kind = "pistol_utility"
                side = "their_defence"
                approach = _approach_for_spot(label, movement_counts or Counter())
                plan = f"On pistol, {_utility_plan(ability, display_ability, label, agent_name(agent), approach[0] if approach else None)}"
                extra.update({"player": player_name, "agent": agent, "ability": ability, "spot": label})
                if approach:
                    extra["approach"] = {"zone": approach[0], "k": approach[1], "n": approach[2]}
            elif feature == "s":
                buy_class = str(model_key[0])
                class_name = "bonus" if buy_class == "bonus" else buy_class
                title = headline = f"On {class_name} attacks: {label} in {k}/{n}"
                kind = "buy_site"
                plan = f"On their {class_name} attacks, keep a second defender available to retake {label}."
                extra["buy_class"] = buy_class
            elif feature == "q":
                player_id, agent, site = model_key
                player = first_row.get("players", {}).get(str(player_id), {})
                player_name = str(player.get("name") or "Unknown player")
                title = headline = (
                    f"After planting {site}: {agent_name(agent)} at {label} {k}/{n}"
                )
                kind = "postplant"
                plan = f"If they plant {site}, clear {label} during the post-plant retake."
                extra.update({"player": player_name, "agent": agent, "site": site, "spot": label})
            else:
                class_name = {"fast": "Fast hit by 20 s after barriers drop", "mid": "Mid hit 30 or 40 s after barriers drop", "slow": "No site hit by 40 s after barriers drop"}.get(label, label)
                title = headline = f"{class_name} in {k}/{n} attack rounds"
                kind = "execution"
                plan = "Keep early utility ready across both sites through the first 20 s after barriers drop; avoid over-rotating before the hit forms."
            line = f"{k}/{n} rounds ({100 * _rate(k, n):.0f}%); league {100 * league_rate:.0f}%"
            item = _item(
                feature=feature,
                title=title,
                line=line,
                k=k,
                n=n,
                league_k=league_k,
                league_n=league_n,
                watch=watch,
                validated=True,
                kind=kind,
                side=side,
                headline=headline,
                plan=plan,
                matches_seen=matches_seen,
                matches_total=matches_total,
            )
            item.update(extra)
            target = result["utility"] if feature in {"p_def", "p_util"} else result["attacks"]
            target.append(item)
    result["attacks"].sort(key=lambda item: (-item["score"], item["feature"], item["title"]))
    result["utility"].sort(key=lambda item: (-item["score"], item["feature"], item["title"]))
    return result


def today_top3(
    items: list[dict[str, Any]],
    *,
    all_maps_items: list[dict[str, Any]] | None = None,
    other_map_items: list[dict[str, Any]] | None = None,
    use_today_features: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Select standout on-map, other-map, then attack and weak-spot observations."""
    del all_maps_items
    all_sources = items + (other_map_items or [])
    for item in all_sources:
        item["use_today"] = False

    result: list[dict[str, Any]] = []
    allowed_features = (
        use_today_features
        if use_today_features is not None
        else {str(item.get("feature")) for item in all_sources}
    )
    candidates = [
        item
        for item in items
        if item.get("feature") in {"a40", "c", "f", "p_att", "p_def", "p_util", "s", "q", "x"}
        and item.get("kind") != "habit"
    ]
    ordered = sorted(
        (
            item
            for item in candidates
            if item.get("feature") in allowed_features
            and item.get("kind") not in {"attack_plan", "weak_spot"}
        ),
        key=lambda item: (
            -float(item.get("score", 0.0)),
            -int(item.get("n", 0)),
            str(item.get("headline", item.get("title", ""))),
        )
    )
    for item in ordered:
        if not _is_passing_item(item):
            continue
        item["scope"] = "on_map"
        item["use_today"] = True
        if len(result) < 3:
            result.append(item)
    if len(result) == 3:
        player = result[0].get("player")
        if player and all(item.get("player") == player for item in result):
            alternatives = [
                item for item in candidates + (other_map_items or [])
                if item not in result and _is_passing_item(item)
                and (item.get("kind") in {"attack_plan", "weak_spot"} or item.get("feature") in allowed_features)
                and (item.get("player") != player or item.get("kind") != result[2].get("kind"))
                and (item not in (other_map_items or []) or (item.get("feature") in allowed_features and item.get("map")))
            ]
            alternatives.sort(key=lambda item: (-float(item.get("score", 0.0)), -int(item.get("n", 0)), str(item.get("title", ""))))
            if alternatives and 0.75 * float(result[2].get("score", 0.0)) <= float(alternatives[0].get("score", 0.0)) <= 1.25 * float(result[2].get("score", 0.0)):
                replacement = alternatives[0]
                replacement["scope"] = "other_map" if replacement in (other_map_items or []) else "on_map"
                replacement["use_today"] = True
                result[2] = replacement
        return result
    other_candidates = sorted(
        (
            item
            for item in (other_map_items or [])
            if item.get("feature") in allowed_features
            and isinstance(item.get("map"), str)
            and item["map"].strip()
            and _is_passing_item(item)
        ),
        key=lambda value: (-float(value.get("score", 0.0)), -int(value.get("n", 0)), str(value.get("title", ""))),
    )[:1]
    for item in other_candidates:
        item["scope"] = "other_map"
        item["use_today"] = True
        result.append(item)
        if len(result) == 3:
            return result
    on_map_observations = [
        item
        for item in candidates
        if item.get("kind") in {"attack_plan", "weak_spot"}
        and _is_passing_item(item)
    ]
    for item in sorted(
        on_map_observations,
        key=lambda value: (-float(value.get("score", 0.0)), -int(value.get("n", 0)), str(value.get("title", ""))),
    ):
        item["scope"] = "on_map"
        item["use_today"] = True
        result.append(item)
        if len(result) == 3:
            break
    return result


def _is_passing_item(item: dict[str, Any]) -> bool:
    """Return whether an eligible scouting feature is a statistical standout."""
    return (
        item.get("feature") in {"a40", "c", "f", "p_att", "p_def", "p_util", "s", "q", "x"}
        and stands_out(item)
    )