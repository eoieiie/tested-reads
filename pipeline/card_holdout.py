"""Evaluate the actual public utility-card selection on future matches."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from pipeline.chronology import game_order, parse_scheduled_start
from pipeline.history import team_map_history_rounds, validate_history
from pipeline.holdout import _cluster_bootstrap_intervals
from pipeline.recommend import _utility_casts, utility_to_clear
from pipeline.team_names import team_id


def evaluate_game(
    rounds: list[dict[str, Any]],
    callouts: dict[str, dict[str, Any]],
    team: str,
    map_name: str,
    game: tuple[str, str],
    history: str,
) -> list[dict[str, Any]]:
    """Select public cards before a specified game and score its eligible casts."""
    validate_history(history)
    test_rows = [row for row in rounds if (
        str(row.get("series_id", "")), str(row.get("game_id", row.get("game_index", "")))
    ) == game and str(row.get("map", "")).lower() == map_name]
    starts = [parse_scheduled_start(row.get("scheduled_start")) for row in test_rows]
    starts = [start for start in starts if start is not None]
    if not starts:
        return []
    training = team_map_history_rounds(rounds, team, map_name, min(starts).isoformat(), history)
    cards = utility_to_clear(training, {}, callouts, team, map_name, include_player_id=True)
    casts = _utility_casts(test_rows, callouts, map_name)
    results = []
    for card in cards:
        if card["passes"] is not True:
            continue
        spots = [spot for _, cast_team, player_id, _, agent, ability, spot, _ in casts
                 if cast_team == team and player_id == card["player_id"]
                 and agent == card["agent"] and ability == card["ability"]]
        results.append({"hits": spots.count(card["spot"]), "rounds": len(spots),
                        "league_rate": card["league_k"] / card["league_n"]})
    return results


def evaluate(
    rounds: list[dict[str, Any]],
    callouts: dict[str, dict[str, Any]],
    history: str,
    boot: int = 1_000,
    seed: int = 7,
) -> dict[str, Any]:
    """Pool held-out card-round outcomes and bootstrap series-level differences."""
    validate_history(history)
    if boot < 1:
        raise ValueError("boot must be positive")
    games: dict[tuple[str, str], tuple[Any, tuple[int, int, str], tuple[str, str]]] = {}
    map_rounds: defaultdict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rounds:
        map_name = str(row.get("map", "")).lower()
        map_rounds[map_name].append(row)
        start = parse_scheduled_start(row.get("scheduled_start"))
        players = row.get("players", {})
        if start is None or not isinstance(players, dict):
            continue
        game = (str(row.get("series_id", "")), str(row.get("game_id", row.get("game_index", ""))))
        if not all(game):
            continue
        for team in {team_id(player) for player in players.values() if isinstance(player, dict)} - {None}:
            key = (team, map_name)
            candidate = (start, game_order(row), game)
            if key not in games or candidate > games[key]:
                games[key] = candidate
    scores: defaultdict[str, dict[str, Any]] = defaultdict(
        lambda: {"card_hits": 0, "card_n": 0, "agent_hits": 0.0, "agent_n": 0}
    )
    cards = 0
    selected_cards = 0
    for (team, map_name), (_, _, game) in sorted(games.items()):
        for result in evaluate_game(map_rounds[map_name], callouts, team, map_name, game, history):
            selected_cards += 1
            if not result["rounds"]:
                continue
            cards += 1
            score = scores[game[0]]
            score["card_hits"] += result["hits"]
            score["card_n"] += result["rounds"]
            score["agent_hits"] += result["league_rate"] * result["rounds"]
            score["agent_n"] += result["rounds"]
    n = sum(score["card_n"] for score in scores.values())
    hit_rate = sum(score["card_hits"] for score in scores.values()) / n if n else None
    baseline_rate = sum(score["agent_hits"] for score in scores.values()) / n if n else None
    intervals = _cluster_bootstrap_intervals(dict(scores), boot, seed)
    return {"cards": cards, "selected_cards": selected_cards, "rounds": n,
            "hit_rate": hit_rate, "baseline_rate": baseline_rate,
            "difference": hit_rate - baseline_rate if n else None,
            "difference_interval": [intervals["diff_lo"], intervals["diff_hi"]]}