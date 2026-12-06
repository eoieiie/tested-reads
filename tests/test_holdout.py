"""Tests for latest-game holdout evaluation with synthetic rounds."""

from __future__ import annotations

from pipeline.holdout import evaluate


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


def test_evaluate_excludes_every_teams_latest_game_from_league_baselines() -> None:
    rounds = _fixture()
    rounds.extend(
        _round("Bravo", "b3", "jett", (50, 0), "bravo-latest", 1, index, 300 + index)
        for index in range(1, 22)
    )

    result = evaluate(rounds, _ZONES, boot=20)

    assert result["baseline_map"] == 5 / 36
    assert result["by_card"][("Alpha", "testmap", "p1", "jett")]["league_zones"] == {"B": 10}
    assert result["baseline_agent"] == 26 / 36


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