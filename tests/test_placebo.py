"""Fake-data tests for seeded alternate-team model evaluations."""

from __future__ import annotations

from typing import Any

from pipeline.candidates import _Unit, _make_units, _situation_records, evaluate_all
from pipeline.placebo import (
    _before_test_game,
    _eligible_source_teams,
    _feature_summary,
    _paired_interval,
    _score_feature,
    _weakest_situation,
    evaluate_group,
)
from pipeline.jobs.placebo_job import _apply_team_specific, _is_team_specific
from tests.test_candidates import _CALLOUTS, _ZONES, _fixture, _round as candidate_round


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
    assert all(
        any(
            _weakest_situation(train, team, unit.league)
            in _situation_records(row, unit.team)
            for row in unit.test
        )
        for team, train in sources.items()
    )


def test_f_placebo_distinguishes_team_specific_and_common_weaknesses() -> None:
    def fake_round(
        game: str,
        number: int,
        team: str,
        *,
        opening_winner: str,
        winner: str,
    ) -> dict[str, Any]:
        row = candidate_round(
            series="fake-series",
            game=game,
            number=number,
            buy_end=float(number),
            defender=team,
            attacker=f"{team}-opponent",
            winner=winner,
            opening_winner=opening_winner,
        )
        for player in row["players"].values():
            player.pop("loadout_value")
        return row

    alpha_train = [
        fake_round("alpha-train", index, "Alpha", opening_winner="opponent", winner="attacker")
        for index in range(8)
    ]
    alpha_test = [
        fake_round("alpha-test", index, "Alpha", opening_winner="opponent", winner="attacker")
        for index in range(8)
    ] + [
        fake_round(
            "alpha-test",
            index + 8,
            "Alpha",
            opening_winner="team",
            winner="defender" if index < 4 else "attacker",
        )
        for index in range(8)
    ]
    league = [
        (fake_round("league-lost", index, "LeagueLost", opening_winner="opponent", winner="defender"), "LeagueLost")
        for index in range(8)
    ] + [
        (
            fake_round(
                "league-won",
                index,
                "LeagueWon",
                opening_winner="team",
                winner="defender" if index < 4 else "attacker",
            ),
            "LeagueWon",
        )
        for index in range(8)
    ]
    unit = _Unit(
        "Alpha",
        "testmap",
        ("fake-series", "alpha-test"),
        alpha_train,
        alpha_test,
        league,
    )

    for source_lost_wins, source_won_wins, expected_placebo_gap in (
        (8, 0, 0.0),
        (0, 8, -1.0),
    ):
        source_train = [
            fake_round(
                "gamma-lost",
                index,
                "Gamma",
                opening_winner="opponent",
                winner="defender" if index < source_lost_wins else "attacker",
            )
            for index in range(8)
        ] + [
            fake_round(
                "gamma-won",
                index,
                "Gamma",
                opening_winner="team",
                winner="defender" if index < source_won_wins else "attacker",
            )
            for index in range(8)
        ]
        real = _score_feature("f", unit, "Alpha", alpha_train, _ZONES, _CALLOUTS)
        placebo = _score_feature("f", unit, "Gamma", source_train, _ZONES, _CALLOUTS)
        real_gap = real["model_k"] / real["model_n"] - real["base_k"] / real["base_n"]
        placebo_gap = (
            placebo["model_k"] / placebo["model_n"]
            - placebo["base_k"] / placebo["base_n"]
        )

        assert real_gap == -1.0
        assert placebo_gap == expected_placebo_gap

    assert _weakest_situation(source_train, "Gamma", league) == "defender:opening:lost"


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

    assert abs(summary["real_difference"] - 0.9) < 1e-12
    assert abs(summary["real_minus_placebo_difference"] - 0.3) < 1e-12
    assert summary["placebo_units"] == 2
    assert summary["paired_units"] == 2
    assert 0.2 <= interval[0] <= interval[1] <= 0.400001


def test_evaluate_group_reports_seeded_rates_and_cluster_intervals() -> None:
    rounds, _unit, _source_train = _fixture_with_positions(50)
    for row in rounds:
        if row["series_id"] != "gamma-series":
            continue
        winner = row["winner_side"]
        row["winner_side"] = None
        row["defuse_t"] = 50 if winner == "defender" else None
        row["explode_t"] = 50 if winner == "attacker" else None
    candidates = evaluate_all(rounds, _ZONES, _CALLOUTS)

    result = evaluate_group(rounds, _ZONES, _CALLOUTS, candidates, seeds=[0])

    assert set(result["features"]) == {
        "a40", "c", "f", "p_att", "p_def", "p_util", "s", "q", "x",
    }
    for name, feature in result["features"].items():
        if name in {"a40", "c", "f"}:
            assert feature["real_units"] > 0
            assert feature["placebo_units"] > 0
        assert len(feature["real_minus_placebo_interval"]) == 2


def test_new_candidate_placebo_gate_requires_positive_interval_for_each_signal() -> None:
    for feature in ("p_att", "p_def", "p_util", "s", "q", "x"):
        assert _is_team_specific(feature, [0.01, 0.2], True)
        assert not _is_team_specific(feature, [-0.2, -0.01], True)
        assert not _is_team_specific(feature, [0.01, 0.2], False)


def test_buy_class_placebo_gate_only_enables_individually_usable_classes() -> None:
    validation = {
        "vct": {
            "passed": ["s"],
            "features": {
                "s": {
                    "difference_interval": [-0.1, 0.2],
                    "classes": {
                        "eco": {"difference_interval": [0.1, 0.2]},
                        "force": {"difference_interval": [-0.2, 0.2]},
                    },
                }
            },
        }
    }
    placebo = {
        "vct": {
            "features": {
                "s": {
                    "real_minus_placebo_interval": [-0.2, 0.2],
                    "classes": {
                        "eco": {"real_minus_placebo_interval": [0.05, 0.2]},
                        "force": {"real_minus_placebo_interval": [0.1, 0.2]},
                    },
                }
            }
        }
    }

    _apply_team_specific(validation, placebo)

    assert validation["vct"]["features"]["s"]["use_today_classes"] == ["eco"]
    assert validation["vct"]["features"]["s"]["team_specific"] is True
    assert validation["vct"]["use_today_features"] == ["s"]