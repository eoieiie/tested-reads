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
from pipeline.zones import spot_of


def _rate(k: int, n: int) -> float:
    """Return a rate or zero when no observations are available."""
    return k / n if n else 0.0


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
) -> dict[str, Any]:
    """Create the shared recommendation schema with its comparable z-score."""
    rate = _rate(k, n)
    league_rate = _rate(league_k, league_n)
    return {
        "feature": feature,
        "title": title,
        "line": line,
        "validated": validated,
        "k": k,
        "n": n,
        "rate": round(rate, 6),
        "league_k": league_k,
        "league_n": league_n,
        "league_rate": round(league_rate, 6),
        "score": round(_score(rate, league_rate, n, reverse), 6),
        "watch": watch[:12],
    }


def attack_plan(
    rounds: list[dict[str, Any]],
    zones: dict[str, dict[str, Any]],
    T: str,
    M: str,
    *,
    series_info: dict[str, dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Compare a team's thinnest defensive site at 0:40 and 0:20 to league."""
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
    for label, seconds in (("t40", 40), ("t20", 20)):
        team_counts: Counter[str] = Counter()
        league_counts: Counter[str] = Counter()
        team_rows: defaultdict[str, list[dict[str, Any]]] = defaultdict(list)
        for row, defender in observations["team"]:
            counts, valid_n = _site_counts([(row, defender)], zones, label)
            if valid_n and counts:
                thinnest = min(counts, key=lambda site: (counts[site], site))
                team_counts[thinnest] += 1
                team_rows[thinnest].append(row)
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
                feature="a",
                title=f"Thin site at 0:{seconds:02d}: {site}",
                line=line,
                k=k,
                n=team_n,
                league_k=league_k,
                league_n=league_n,
                watch=_watch_rows(
                    [
                        (row, seconds, f"Fewest alive defenders at site {site} by 0:{seconds:02d}.")
                        for row in team_rows[site]
                    ],
                    series_info,
                ),
                validated=seconds == 40,
            )
            item["site_attack_stats"] = {
                "team_k": attack_k,
                "team_n": attack_n,
                "team_rate": round(_rate(attack_k, attack_n), 6),
                "league_k": league_attack_k,
                "league_n": league_attack_n,
                "league_rate": round(_rate(league_attack_k, league_attack_n), 6),
            }
            recommendations.append(item)
    return recommendations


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
                    str(player.get("team_name", "")),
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
) -> list[dict[str, Any]]:
    """Find each opponent defender's most common early A3 utility cast spot."""
    del zones
    map_name = M.lower()
    map_rows = [row for row in rounds if str(row.get("map", "")).lower() == map_name]
    casts = _utility_casts(map_rows, callouts, map_name)
    team_counts: defaultdict[tuple[str, str, str, str, str], Counter[str]] = defaultdict(Counter)
    league_counts: defaultdict[tuple[str, str], Counter[str]] = defaultdict(Counter)
    team_cast_rows: defaultdict[tuple[str, str, str, str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for row, team, player_id, name, agent, ability, spot in casts:
        if team == T:
            key = (player_id, name, agent, ability, team)
            team_counts[key][spot] += 1
            team_cast_rows[(*key, spot)].append(row)
        else:
            league_counts[(agent, ability)][spot] += 1

    recommendations: list[dict[str, Any]] = []
    for key, counts in sorted(team_counts.items(), key=lambda entry: (entry[0][1].casefold(), entry[0][2], entry[0][3])):
        player_id, name, agent, ability, _team = key
        spot = min(counts, key=lambda item: (-counts[item], item))
        k, n = counts[spot], sum(counts.values())
        if n < 6:
            continue
        league = league_counts[(agent, ability)]
        league_n, league_k = sum(league.values()), league[spot]
        display_agent = agent_name(agent)
        display_ability = ability_name(ability)
        line = (
            f"{name} ({display_agent}) used {display_ability} at {spot} by 0:20 "
            f"in {k}/{n} defence rounds (league {display_agent} on {display_map(M)}: "
            f"{100 * _rate(league_k, league_n):.0f}%)."
        )
        recommendations.append(
            _item(
                feature="c",
                title=f"Clear {possessive_name(name)} {display_ability} at {spot}",
                line=line,
                k=k,
                n=n,
                league_k=league_k,
                league_n=league_n,
                watch=_watch_rows(
                    [
                        (row, 20, f"{name} used {display_ability} at {spot} by 0:20.")
                        for row in team_cast_rows[(*key, spot)]
                    ],
                    series_info,
                ),
            )
        )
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


def weak_spots(
    rounds: list[dict[str, Any]],
    T: str,
    M: str,
    *,
    series_info: dict[str, dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Find A3 opening and buy situations where the opponent trails league."""
    map_name = M.lower()
    map_rounds = _resolve_winners(
        [row for row in rounds if str(row.get("map", "")).lower() == map_name]
    )
    team_counts: defaultdict[str, Counter[str]] = defaultdict(Counter)
    league_counts: defaultdict[str, Counter[str]] = defaultdict(Counter)
    team_rows: defaultdict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in map_rounds:
        sides = _team_sides(row)
        if T in sides:
            for situation, won in _situation_records(row, T).items():
                team_counts[situation]["n"] += 1
                team_counts[situation]["k"] += int(won)
                team_rows[situation].append(row)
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
        if n < 8 or not league_n or _rate(k, n) >= _rate(league_k, league_n):
            continue
        title = _situation_title(situation).capitalize()
        line = (
            f"{T} won {k}/{n} rounds {_situation_title(situation)} on {display_map(M)} "
            f"(league {100 * _rate(league_k, league_n):.0f}%)."
        )
        recommendations.append(
            _item(
                feature="f",
                title=title,
                line=line,
                k=k,
                n=n,
                league_k=league_k,
                league_n=league_n,
                watch=_watch_rows(
                    [(row, 0, f"{title} situation for {T}.") for row in team_rows[situation]],
                    series_info,
                ),
                reverse=True,
            )
        )
    recommendations.sort(key=lambda item: (-item["score"], -item["n"], item["title"].casefold()))
    return recommendations


def today_top3(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Select up to three items that offer a usable edge, with feature diversity."""
    for item in items:
        item["use_today"] = False

    attack_leaders: dict[str, dict[str, Any]] = {}
    for item in items:
        if item.get("feature") != "a":
            continue
        title = str(item.get("title", ""))
        window = title.rpartition(":")[0]
        leader = attack_leaders.get(window)
        if leader is None or (-int(item.get("k", 0)), title) < (
            -int(leader.get("k", 0)),
            str(leader.get("title", "")),
        ):
            attack_leaders[window] = item

    eligible: list[dict[str, Any]] = []
    for item in items:
        feature = item.get("feature")
        rate = float(item.get("rate", 0.0))
        league_rate = float(item.get("league_rate", 0.0))
        if item.get("validated") is not True:
            continue
        if feature == "a":
            leader = attack_leaders.get(str(item.get("title", "")).rpartition(":")[0])
            attack_stats = item.get("site_attack_stats")
            attack_rate = float(attack_stats.get("team_rate", 0.0)) if isinstance(attack_stats, dict) else 0.0
            league_attack_rate = float(attack_stats.get("league_rate", 0.0)) if isinstance(attack_stats, dict) else 0.0
            if (
                leader is not item
                or int(item.get("n", 0)) < 8
                or rate < 0.5
                or attack_rate <= league_attack_rate
            ):
                continue
        elif feature == "c":
            if int(item.get("k", 0)) < 5 or rate <= league_rate:
                continue
        elif feature == "f":
            if int(item.get("n", 0)) < 8 or rate >= league_rate:
                continue
        else:
            continue
        eligible.append(item)

    ordered = sorted(
        eligible,
        key=lambda item: (-float(item.get("score", 0.0)), -int(item.get("n", 0)), str(item.get("title", ""))),
    )
    result: list[dict[str, Any]] = []
    feature_count: Counter[str] = Counter()
    for item in ordered:
        feature = str(item.get("feature", ""))
        if feature_count[feature] >= 1:
            continue
        result.append(item)
        item["use_today"] = True
        feature_count[feature] += 1
        if len(result) == 3:
            break
    return result