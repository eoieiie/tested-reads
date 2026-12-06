"""Fake-data tests for seeded alternate-team model evaluations."""

from __future__ import annotations

from typing import Any

from pipeline.candidates import _make_units, evaluate_all
from pipeline.placebo import (
    _before_test_game,
    _eligible_source_teams,
    _feature_summary,
    _paired_interval,
    _score_feature,
    _weakest_situation,
    evaluate_group,
)
from tests.test_candidates import _CALLOUTS, _ZONES, _fixture


def _fixture_with_positions(source_x: int) -> tuple[list[dict[str, Any]], Any, list[dict[str, Any]]]:
    rounds = _fixture()
    for row in rounds:
        series = row["series_id"]
        row["scheduled_start"] = (
            "2026-02-01T00:00:00Z" if series == "alpha-series" else "2026-01-01T00:00:00Z"
        )
        if series == "alpha-series" and row["game_id"] == "old1":
            target_x = 950
        elif series == "gamma-series":
            target_x = source_x
        else:
            continue
        row["samples"]["t40"] = {
            player_id: [target_x, 0]
            if player["side"] == "defender"
            else [950, 0]
            for player_id, player in row["players"].items()
        }
    unit = next(unit for unit in _make_units(rounds) if unit.team == "Alpha")
    return rounds, unit, _eligible_source_teams(rounds, unit)["Gamma"]


def test_placebo_falls_when_the_signal_is_team_specific() -> None:
    rounds, unit, source_train = _fixture_with_positions(50)

    real = _score_feature("a40", unit, "Alpha", unit.train, _ZONES, _CALLOUTS)
    placebo = _score_feature("a40", unit, "Gamma", source_train, _ZONES, _CALLOUTS)

    assert real["model_k"] / real["model_n"] == 1
    assert placebo["model_k"] / placebo["model_n"] == 0
    assert _before_test_game(
        rounds[0],
        unit,
        {"alpha-series": rounds[0]["scheduled_start"]},
        {
            ("alpha-series", "old1"): (0, 1, "old1"),
            ("alpha-series", "new2"): (0, 2, "new2"),
        },
    )


def test_placebo_matches_real_when_the_signal_is_not_team_specific() -> None:
    _rounds, unit, source_train = _fixture_with_positions(950)

    real = _score_feature("a40", unit, "Alpha", unit.train, _ZONES, _CALLOUTS)
    placebo = _score_feature("a40", unit, "Gamma", source_train, _ZONES, _CALLOUTS)

    assert real["model_k"] / real["model_n"] == placebo["model_k"] / placebo["model_n"]


def test_placebo_supports_utility_and_weak_situation_features() -> None:
    _rounds, unit, source_train = _fixture_with_positions(950)

    utility = _score_feature("c", unit, "Gamma", source_train, _ZONES, _CALLOUTS)
    weak_situation = _score_feature("f", unit, "Gamma", source_train, _ZONES, _CALLOUTS)

    assert utility["model_n"] > 0
    assert utility["baseline_n"] > 0
    assert weak_situation["baseline_n"] >= 8
    assert weak_situation["model_n"] > 0


def test_f_placebo_sources_have_the_real_model_situation_support() -> None:
    rounds, unit, _source_train = _fixture_with_positions(950)

    sources = _eligible_source_teams(rounds, unit, feature="f")

    assert sources
    assert all(
        _weakest_situation(train, team, unit.league) is not None
        for team, train in sources.items()
    )


def test_real_minus_placebo_uses_only_paired_evaluable_units() -> None:
    rows = [
        {
            "series_id": "series-a",
            "unit_id": "unit-a",
            "seed": 7,
            "real_k": 8,
            "real_n": 10,
            "real_base_k": 2,
            "real_base_n": 10,
            "placebo_k": 6,
            "placebo_n": 10,
            "placebo_base_k": 4,
            "placebo_base_n": 10,
        },
        {
            "series_id": "series-b",
            "unit_id": "unit-b",
            "seed": 7,
            "real_k": 4,
            "real_n": 10,
            "real_base_k": 2,
            "real_base_n": 10,
            "placebo_k": 4,
            "placebo_n": 10,
            "placebo_base_k": 4,
            "placebo_base_n": 10,
        },
        {
            "series_id": "series-c",
            "unit_id": "unit-c",
            "seed": 7,
            "real_k": 100,
            "real_n": 100,
            "real_base_k": 0,
            "real_base_n": 100,
            "placebo_k": 0,
            "placebo_n": 0,
            "placebo_base_k": 0,
            "placebo_base_n": 0,
        },
    ]
    real_scores = [
        {
            "model_k": row["real_k"],
            "model_n": row["real_n"],
            "base_k": row["real_base_k"],
            "base_n": row["real_base_n"],
        }
        for row in rows
    ]

    summary = _feature_summary(real_scores, [rows], [7], {})
    interval = _paired_interval(rows, seed=7, boot=100)

    assert abs(summary["real_minus_placebo_difference"] - 0.3) < 1e-12
    assert summary["placebo_units"] == 2
    assert summary["paired_units"] == 2
    assert 0.2 <= interval[0] <= interval[1] <= 0.400001


def test_evaluate_group_reports_seeded_rates_and_cluster_intervals() -> None:
    rounds, _unit, _source_train = _fixture_with_positions(50)
    candidates = evaluate_all(rounds, _ZONES, _CALLOUTS)

    result = evaluate_group(rounds, _ZONES, _CALLOUTS, candidates, seeds=[0])

    assert set(result["features"]) == {"a40", "c", "f"}
    for feature in result["features"].values():
        assert feature["real_units"] > 0
        assert feature["placebo_units"] > 0
        assert len(feature["real_minus_placebo_interval"]) == 2