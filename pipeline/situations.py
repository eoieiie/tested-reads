"""Aggregate extracted rounds into compact team-perspective situation cubes."""

from __future__ import annotations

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