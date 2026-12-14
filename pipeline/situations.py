"""Aggregate extracted rounds into compact team-perspective situation cubes."""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any

from pipeline.candidates import _plant_site, _resolve_winners, _team_sides
from pipeline.metrics import economy_class
from pipeline.team_names import team_id

DIMS = ["side", "round", "buy", "score", "ults"]
FIELDS = DIMS + ["n", "won", "op", "fk", "fk_won", "plants", "plant_won", "defuse_begun", "defused"]


def round_cells(
    rounds: list[dict[str, Any]], team: str, context: list[dict[str, Any]],
    sites: list[dict[str, Any]],
) -> dict[str, Any]:
    """Aggregate a team's already history-selected rounds for one map."""
    contexts = {
        (str(row.get("series_id")), str(row.get("game_id")), row.get("round_number")): row
        for row in context
    }
    letters = sorted(str(site["letter"]) for site in sites if isinstance(site, dict) and site.get("letter"))
    cells: dict[tuple[str, ...], list[Any]] = {}
    for row in _resolve_winners(rounds):
        side = _team_sides(row).get(team)
        if side not in {"attacker", "defender"}:
            continue
        number = row.get("round_number")
        if not isinstance(number, int) or isinstance(number, bool) or number < 1:
            continue
        round_type = "pistol" if number in (1, 13) else "second" if number in (2, 14) else "gun"
        buy = "pistol" if round_type == "pistol" else economy_class(row, side)
        if buy is None:
            continue
        scores = row.get("score_before", {})
        other_side = "defender" if side == "attacker" else "attacker"
        if not isinstance(scores, dict) or not all(isinstance(scores.get(key), (int, float)) for key in (side, other_side)):
            continue
        score = "ahead" if scores[side] > scores[other_side] else "behind" if scores[side] < scores[other_side] else "tied"
        detail = contexts.get((str(row.get("series_id")), str(row.get("game_id")), number), {})
        ults = detail.get("ults", {}).get(team) if isinstance(detail.get("ults"), dict) else None
        ult_class = "?" if not isinstance(ults, int) or isinstance(ults, bool) or ults < 0 else str(ults) if ults < 2 else "2+"
        key = ("attack" if side == "attacker" else "defence", round_type, buy, score, ult_class)
        if key not in cells:
            cells[key] = [*key, 0, 0, 0, 0, 0, *([0] * len(letters) for _ in range(4))]
        cell = cells[key]
        won = row.get("winner_side") == side
        players = row.get("players", {})
        team_players = [player for player in players.values() if isinstance(player, dict) and team_id(player) == team] if isinstance(players, dict) else []
        first = row.get("first_kill")
        fk = isinstance(first, dict) and first.get("killer_side") == side
        cell[5] += 1
        cell[6] += won
        cell[7] += any(player.get("has_operator") is True for player in team_players)
        cell[8] += fk
        cell[9] += fk and won
        site = _plant_site(row.get("plant"), sites)
        if site in letters:
            index = letters.index(site)
            cell[10][index] += 1
            cell[11][index] += won
            cell[12][index] += detail.get("defuse_begun") is True
            cell[13][index] += row.get("defuse_t") is not None
    return {"dims": list(DIMS), "fields": list(FIELDS), "sites": letters,
            "cells": [cells[key] for key in sorted(cells)]}


def league_cells(
    team_rounds: list[tuple[list[dict[str, Any]], str]],
    context: list[dict[str, Any]], sites: list[dict[str, Any]],
) -> dict[str, Any]:
    """Sum team-perspective cubes without counting either perspective twice."""
    combined = round_cells([], "", context, sites)
    cells: dict[tuple[str, ...], list[Any]] = {}
    for rounds, team in team_rounds:
        cube = round_cells(rounds, team, context, sites)
        for cell in cube["cells"]:
            key = tuple(cell[:5])
            if key not in cells:
                cells[key] = [*key, 0, 0, 0, 0, 0, *([0] * len(combined["sites"]) for _ in range(4))]
            for index in range(5, 10):
                cells[key][index] += cell[index]
            for index in range(10, 14):
                for site, count in enumerate(cell[index]):
                    cells[key][index][site] += count
    combined["cells"] = [cells[key] for key in sorted(cells)]
    return combined


def after_timeout(
    team_rounds: list[tuple[list[dict[str, Any]], str]], context: list[dict[str, Any]],
) -> dict[str, int]:
    """Count team-perspective outcomes in rounds with a buy-phase timeout."""
    timeout_keys = {
        (str(row.get("series_id")), str(row.get("game_id")), row.get("round_number"))
        for row in context if row.get("timeout") is True
    }
    result = {"n": 0, "won": 0}
    for rounds, team in team_rounds:
        for row in _resolve_winners(rounds):
            side = _team_sides(row).get(team)
            key = (str(row.get("series_id")), str(row.get("game_id")), row.get("round_number"))
            if side and key in timeout_keys:
                result["n"] += 1
                result["won"] += row.get("winner_side") == side
    return result


def game_results(rounds: list[dict[str, Any]], team: str) -> list[dict[str, Any]]:
    """Collect team games with their final scores and complete agent sets."""
    games: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in _resolve_winners(rounds):
        if team in _team_sides(row):
            key = (str(row.get("series_id", "")), str(row.get("game_id", row.get("game_index", ""))))
            games[key].append(row)
    result = []
    for rows in games.values():
        rows.sort(key=lambda row: row.get("round_number", 0))
        last = rows[-1]
        side = _team_sides(last)[team]
        other = "defender" if side == "attacker" else "attacker"
        scores = last.get("score_before", {})
        won = False
        if isinstance(scores, dict) and all(isinstance(scores.get(key), (int, float)) for key in (side, other)):
            own = scores[side] + (last.get("winner_side") == side)
            opponent = scores[other] + (last.get("winner_side") == other)
            won = own > opponent
        agents: list[str] = []
        for row in rows:
            players = row.get("players", {})
            if not isinstance(players, dict):
                continue
            names = sorted({str(player["agent"]) for player in players.values()
                            if isinstance(player, dict) and team_id(player) == team and player.get("agent")})
            if len(names) == 5:
                agents = names
                break
        result.append({"map": str(last.get("map", "")).lower(), "won": won, "agents": agents})
    return result


def map_pool(rounds: list[dict[str, Any]], team: str) -> dict[str, dict[str, int]]:
    """Count played and won games by map for a team's selected history."""
    result: dict[str, dict[str, int]] = {}
    for game in game_results(rounds, team):
        if game["map"]:
            counts = result.setdefault(game["map"], {"played": 0, "won": 0})
            counts["played"] += 1
            counts["won"] += game["won"]
    return dict(sorted(result.items()))


def veto_counts(
    rounds: list[dict[str, Any]], team: str, context: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Count the team's bans, picks and series with available veto events."""
    series = {str(row.get("series_id")) for row in rounds if team in _team_sides(row)}
    bans: Counter[str] = Counter()
    picks: Counter[str] = Counter()
    count = 0
    for series_id in series:
        veto = context.get(series_id, {}).get("veto", [])
        if veto:
            count += 1
        for entry in veto:
            if entry.get("team_id") == team and entry.get("map"):
                if entry.get("action") == "ban":
                    bans[str(entry["map"])] += 1
                elif entry.get("action") == "pick":
                    picks[str(entry["map"])] += 1
    return {"bans": dict(sorted(bans.items())), "picks": dict(sorted(picks.items())), "veto_series": count}


def compositions(rounds: list[dict[str, Any]], team: str, map_name: str) -> list[dict[str, Any]]:
    """Return the three most-played complete five-agent sets on a map."""
    counts: dict[tuple[str, ...], dict[str, Any]] = {}
    for game in game_results(rounds, team):
        if game["map"] != map_name.lower() or len(game["agents"]) != 5:
            continue
        agents = tuple(game["agents"])
        record = counts.setdefault(agents, {"agents": list(agents), "played": 0, "won": 0})
        record["played"] += 1
        record["won"] += game["won"]
    return sorted(counts.values(), key=lambda record: (-record["played"], record["agents"]))[:3]