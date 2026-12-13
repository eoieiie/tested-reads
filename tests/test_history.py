"""Fake-data tests for group history selection and adoption decisions."""

from __future__ import annotations

import json

import pytest

from pipeline.history import (
    choose_adopted_variant,
    history_for_group,
    league_before,
    load_history_settings,
    select_team_history,
    team_map_history_rounds,
    validate_history,
)


def _row(series: str, start: str, event: str, team: str) -> dict[str, object]:
    """Create one synthetic series round for history tests."""
    return {
        "series_id": series,
        "scheduled_start": start,
        "event": event,
        "players": {"p1": {"team_id": team, "side": "defender"}},
    }


def test_validate_history_accepts_supported_variants_and_rejects_bad_values() -> None:
    accepted = ("na2026", "all", "recent:6", "recent:10", "days:180", "days:365")
    assert [validate_history(value) for value in accepted] == list(accepted)
    with pytest.raises(ValueError):
        validate_history("recent:0")


def test_history_settings_force_vct_all_and_load_gc_setting(tmp_path) -> None:
    path = tmp_path / "history.json"
    path.write_text(json.dumps({"vct": "all", "gc": "recent:6"}), encoding="utf-8")

    settings = load_history_settings(path)

    assert settings == {"vct": "all", "gc": "recent:6"}
    assert history_for_group({"vct": "recent:6", "gc": "days:180"}, "vct") == "all"
    assert history_for_group(settings, "gc") == "recent:6"


def test_select_team_history_filters_variant_recent_and_days() -> None:
    rounds = [
        _row("na25", "2025-01-01", "Game Changers NA - Split 1 2025", "T"),
        _row("other25", "2025-04-01", "Game Changers EMEA 2025", "T"),
        _row("eu26", "2026-01-01", "Game Changers EMEA 2026", "T"),
        _row("apac26", "2026-03-01", "Game Changers APAC 2026", "T"),
        _row("na26old", "2026-05-01", "Game Changers NA - Split 1 2026", "T"),
        _row("na26new", "2026-06-01", "Game Changers NA - Split 2 2026", "T"),
        _row("future", "2026-07-01", "Game Changers NA - Split 2 2026", "T"),
    ]

    assert {row["series_id"] for row in select_team_history(rounds, "T", "2026-07-01", "na2026")} == {
        "na26old", "na26new"
    }
    expected_recent = {"na25", "other25", "eu26", "apac26", "na26old", "na26new"}
    assert {row["series_id"] for row in select_team_history(rounds, "T", "2026-07-01", "recent:6")} == expected_recent
    assert {row["series_id"] for row in select_team_history(rounds, "T", "2026-07-01", "recent:10")} == expected_recent
    assert {row["series_id"] for row in select_team_history(rounds, "T", "2026-07-01", "days:180")} == {
        "apac26", "na26old", "na26new"
    }
    assert {row["series_id"] for row in select_team_history(rounds, "T", "2026-07-01", "days:365")} == {
        "eu26", "apac26", "na26old", "na26new"
    }
    assert {row["series_id"] for row in select_team_history(rounds, "T", "2026-07-01", "all")} == {
        *expected_recent
    }


def test_league_before_includes_other_regions_strictly_before_reference() -> None:
    rounds = [
        _row("champ", "2026-06-01", "Game Changers Championship - 2025", "Other"),
        _row("same", "2026-07-01", "Game Changers NA - Split 2 2026", "Other"),
        _row("old_own", "2026-06-01", "Game Changers NA - Split 1 2026", "T"),
    ]

    assert [row["series_id"] for row in league_before(rounds, "T", "2026-07-01")] == ["champ"]


def test_team_map_history_combines_own_selected_rows_and_other_team_league_rows() -> None:
    own = _row("own", "2026-06-01", "Game Changers NA - Split 2 2026", "T")
    own.update({"map": "testmap", "game_id": "g1", "round_number": 1})
    own["players"]["p2"] = {"team_id": "Opponent", "side": "attacker"}
    league = _row("champ", "2026-05-01", "Game Changers Championship - 2025", "Opponent")
    league.update({"map": "testmap", "game_id": "g2", "round_number": 1})
    league["players"]["p2"] = {"team_id": "T", "side": "attacker"}
    future = _row("future", "2026-07-01", "Game Changers NA - Split 2 2026", "Opponent")
    future.update({"map": "testmap", "game_id": "g3", "round_number": 1})

    result = team_map_history_rounds([own, league, future], "T", "testmap", "2026-07-01", "na2026")

    assert [row["series_id"] for row in result] == ["own", "champ"]
    assert {player["team_id"] for player in result[0]["players"].values()} == {"T", "Opponent"}
    assert {player["team_id"] for player in result[1]["players"].values()} == {"Opponent"}


def _comparison(
    coverage_i: float, coverage_ii: float, difference: float, lower: float, specific: bool
) -> dict[str, object]:
    """Build aggregate-only synthetic adoption measurements."""
    return {
        "coverage_i_share": coverage_i,
        "coverage_ii_share": coverage_ii,
        "c_difference": difference,
        "c_difference_interval": [lower, difference + 0.02],
        "c_team_specific": specific,
    }


def test_choose_adopted_variant_selects_coverage_winner_after_all_gates() -> None:
    comparisons = {
        "na2026": _comparison(0.2, 0.3, 0.04, 0.01, True),
        "all": _comparison(0.4, 0.3, 0.035, 0.002, True),
        "recent:6": _comparison(0.5, 0.31, 0.03, 0.001, True),
    }

    variant, reason = choose_adopted_variant(comparisons)

    assert variant == "recent:6"
    assert "team-specific check passed" in reason


def test_choose_adopted_variant_falls_back_when_no_candidate_qualifies() -> None:
    comparisons = {
        "na2026": _comparison(0.2, 0.3, 0.04, 0.01, True),
        "all": _comparison(0.4, 0.2, 0.035, 0.002, True),
        "recent:6": _comparison(0.5, 0.31, 0.03, -0.001, True),
    }

    assert choose_adopted_variant(comparisons) == (
        "na2026",
        "No alternative passed all four adoption gates.",
    )