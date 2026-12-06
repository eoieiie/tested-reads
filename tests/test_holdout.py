"""Tests for latest-game holdout evaluation with synthetic rounds."""

from __future__ import annotations

from pipeline.habits import rank_habits
from pipeline.holdout import _cluster_bootstrap_intervals, evaluate


_ZONES = {
    "testmap": {
        "sites": [
            {"letter": "A", "x": 0, "y": 0},
            {"letter": "B", "x": 1_000, "y": 0},
        ]
    }
}


def _round(
    team: str,
    player_id: str,
    agent: str,
    position: tuple[int, int],
    game: str,
    game_index: int,
    number: int,
    buy_end: float,
) -> dict[str, object]:
    """Return one fake defender observation."""
    return {
        "series_id": "series-" + team,
        "game_id": game,
        "game_index": game_index,
        "map": "testmap",
        "round_number": number,
        "buy_end": buy_end,
        "players": {
            player_id: {
                "name": player_id,
                "team_name": team,
                "side": "defender",
                "agent": agent,
                "has_operator": False,
                "loadout_value": 4_000,
            }
        },
        "samples": {
            "t15": {player_id: list(position)},
            "t30": {player_id: list(position)},
        },
        "deaths": {},
    }


def _fixture() -> list[dict[str, object]]:
    """Create two Alpha games and a non-held-out opponent baseline."""
    rounds = [
        _round("Alpha", "p1", "jett", (50, 0), "early", 0, index, 100 + index)
        for index in range(1, 9)
    ]
    rounds.extend(
        _round("Alpha", "p2", "reyna", (50, 0), "early", 0, index, 100 + index)
        for index in range(1, 5)
    )
    rounds.extend(
        _round(
            "Alpha",
            "p3",
            "jett",
            (50, 0) if index <= 7 else (950, 0),
            "early",
            0,
            index + 20,
            100 + index,
        )
        for index in range(1, 11)
    )
    rounds.extend(
        _round("Alpha", "p1", "jett", (50, 0), "latest", 1, index, 200 + index)
        for index in range(1, 6)
    )
    rounds.extend(
        _round("Alpha", "p2", "reyna", (950, 0), "latest", 1, index + 5, 200 + index)
        for index in range(1, 6)
    )
    rounds.extend(
        _round("Alpha", "p3", "jett", (50, 0), "latest", 1, index + 10, 200 + index)
        for index in range(1, 6)
    )
    rounds.extend(
        _round("Bravo", "b1", "jett", (950, 0), "only", 0, index, 50 + index)
        for index in range(1, 11)
    )
    rounds.extend(
        _round("Bravo", "b2", "reyna", (950, 0), "only", 0, index + 10, 50 + index)
        for index in range(1, 11)
    )
    for row in rounds:
        game = row["game_id"]
        row["scheduled_start"] = {
            "early": "2026-01-03T00:00:00Z",
            "only": "2026-01-02T00:00:00Z",
            "latest": "2026-01-03T00:00:00Z",
        }[game]
    return rounds


def test_evaluate_splits_latest_game_and_uses_league_fallback_and_baselines() -> None:
    result = evaluate(_fixture(), _ZONES, boot=100)

    assert result["test_rounds"] == 15
    assert result["test_players"] == 3
    assert result["card"] == 1.0
    assert result["baseline_map"] == 1 / 3
    assert result["baseline_agent"] == 1 / 3
    assert result["baseline_role"] == 1 / 3
    assert result["all"]["rounds"] == 15
    assert result["all"]["players"] == 3
    assert result["strong"]["players"] == 2
    assert result["strong"]["baseline_map"] == 0.0
    assert result["strong"]["baseline_role"] == 0.0
    assert result["by_card"][("Alpha", "testmap", "p1", "jett")] == {
        "train_n": 8,
        "train_share": 1.0,
        "test_n": 5,
        "test_hits": 5,
        "league_share": 0.0,
        "league_zones": {"B": 10},
        "habit_league_zones": {"B": 10},
    }
    assert result["by_card"][("Alpha", "testmap", "p2", "reyna")]["train_n"] == 4
    assert result["by_card"][("Alpha", "testmap", "p2", "reyna")]["test_hits"] == 5
    assert result["by_card"][("Alpha", "testmap", "p3", "jett")]["train_share"] == 0.7


def test_evaluate_strong_thresholds_and_bootstrap_are_reproducible() -> None:
    rounds = _fixture()
    first = evaluate(rounds, _ZONES, seed=19, boot=80)
    second = evaluate(rounds, _ZONES, seed=19, boot=80)

    assert first["strong"]["rounds"] == 10
    assert first["strong"]["card"] == 1.0
    assert first["strong"]["agent"] == 0.0
    assert first["strong"]["diff"] == 1.0
    assert first["strong"] == second["strong"]
    assert first["strong"]["card_lo"] <= first["strong"]["card"] <= first["strong"]["card_hi"]
    assert first["strong"]["agent_lo"] <= first["strong"]["agent"] <= first["strong"]["agent_hi"]
    assert first["strong"]["diff_lo"] <= first["strong"]["diff"] <= first["strong"]["diff_hi"]
    assert first["all"]["card_lo"] <= first["all"]["card"] <= first["all"]["card_hi"]
    assert first["all"]["agent_lo"] <= first["all"]["agent"] <= first["all"]["agent_hi"]
    assert first["all"]["diff_lo"] <= first["all"]["diff"] <= first["all"]["diff_hi"]


def test_evaluate_skips_dead_sample_and_games_without_training_history() -> None:
    rounds = _fixture()
    rounds.append(
        {
            **_round("Alpha", "p1", "jett", (50, 0), "latest", 1, 6, 206),
            "deaths": {"p1": 15},
        }
    )
    result = evaluate(rounds, _ZONES, boot=10)

    assert result["by_card"][("Alpha", "testmap", "p1", "jett")]["test_n"] == 5
    assert result["test_rounds"] == 15


def test_evaluate_uses_per_team_league_baseline_and_excludes_heldout_games() -> None:
    rounds = _fixture()
    rounds.extend(
        {
            **_round("Bravo", "b3", "jett", (50, 0), "bravo-latest", 1, index, 300 + index),
            "series_id": "bravo-latest-series",
            "scheduled_start": "2026-01-04T00:00:00Z",
        }
        for index in range(1, 22)
    )

    result = evaluate(rounds, _ZONES, boot=20)

    assert result["baseline_map"] == 26 / 36
    assert result["by_card"][("Alpha", "testmap", "p1", "jett")]["league_zones"] == {"B": 10}
    assert result["baseline_agent"] == 26 / 36


def test_future_series_does_not_change_holdout_league_reference() -> None:
    rounds = _fixture()
    for row in rounds:
        player = next(iter(row["players"].values()))
        team = player["team_name"]
        game = row["game_id"]
        if team == "Alpha":
            row["series_id"] = "alpha-early" if game == "early" else "alpha-test"
            row["scheduled_start"] = "2026-01-01" if game == "early" else "2026-01-03"
        else:
            row["series_id"] = "bravo-old"
            row["scheduled_start"] = "2026-01-02"
    before = evaluate(rounds, _ZONES, boot=20)["by_card"][("Alpha", "testmap", "p1", "jett")]
    for game, start, offset in (("future-early", 300, 0), ("future-latest", 400, 10)):
        rounds.extend(
            {
                **_round("Bravo", "b3", "jett", (50, 0), game, 2, index + offset, start + index),
                "series_id": "bravo-future",
                "scheduled_start": "2026-01-04",
            }
            for index in range(1, 11)
        )
    after = evaluate(rounds, _ZONES, boot=20)["by_card"][("Alpha", "testmap", "p1", "jett")]

    assert after["league_zones"] == before["league_zones"] == {"B": 10}
    assert after["league_share"] == before["league_share"]


def test_undated_cross_series_is_not_used_for_holdout_league_baseline() -> None:
    rounds = _fixture()
    for row in rounds:
        if next(iter(row["players"].values()))["team_name"] == "Bravo":
            row.pop("scheduled_start")

    result = evaluate(rounds, _ZONES, boot=20)

    assert result["by_card"][("Alpha", "testmap", "p1", "jett")]["league_zones"] == {}


def test_habit_league_baseline_uses_other_teams_even_when_their_series_is_later() -> None:
    rounds = _fixture()
    for row in rounds:
        player = next(iter(row["players"].values()))
        team = player["team_name"]
        game = row["game_id"]
        row["series_id"] = f"{team.lower()}-{game}"
        row["scheduled_start"] = {
            "early": "2026-01-01",
            "latest": "2026-01-02",
            "only": "2026-01-03",
        }[game]

    result = evaluate(rounds, _ZONES, boot=20)
    key = ("Alpha", "testmap", "p1", "jett")
    held = result["by_card"][key]
    habit = rank_habits(
        {
            key: {
                "team": "Alpha",
                "map": "testmap",
                "name": "p1",
                "agent": "jett",
                "top_zone": "A",
                "n": 10,
                "share": 0.7,
                "zones": {"A": 7, "B": 3},
            }
        },
        {key: held},
    )[0]

    assert held["league_zones"] == {}
    assert held["habit_league_zones"] == {"B": 10}
    assert habit["league_k"] == 0
    assert habit["league_n"] == 10


def test_strong_holdout_cluster_bootstrap_is_reproducible_and_wider_than_unit_bootstrap() -> None:
    clustered = {
        "dominant": {"card_hits": 10, "card_n": 10, "agent_hits": 0, "agent_n": 10},
        "small": {"card_hits": 0, "card_n": 1, "agent_hits": 1, "agent_n": 1},
    }
    unit_scores = {
        str(index): {
            "card_hits": int(index < 10),
            "card_n": 1,
            "agent_hits": int(index == 10),
            "agent_n": 1,
        }
        for index in range(11)
    }

    clustered_interval = _cluster_bootstrap_intervals(clustered, boot=1_000, seed=7)
    assert clustered_interval == _cluster_bootstrap_intervals(clustered, boot=1_000, seed=7)
    unit_interval = _cluster_bootstrap_intervals(unit_scores, boot=1_000, seed=7)
    assert clustered_interval["diff_hi"] - clustered_interval["diff_lo"] > unit_interval["diff_hi"] - unit_interval["diff_lo"]


def test_evaluate_supports_t30_holdout_cards_and_rejects_other_windows() -> None:
    result = evaluate(_fixture(), _ZONES, boot=20, window="t30")

    assert result["test_rounds"] == 15
    assert result["by_card"][("Alpha", "testmap", "p1", "jett")]["test_n"] == 5
    try:
        evaluate(_fixture(), _ZONES, boot=1, window="t10")
    except ValueError as error:
        assert "window must be t15 or t30" in str(error)
    else:
        raise AssertionError("unsupported holdout window was accepted")