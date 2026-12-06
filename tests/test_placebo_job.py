"""Tests for placebo validation flags and its private aggregate job."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any

from pipeline.candidates import evaluate_all
from pipeline.jobs.candidates_job import _validation_group
from pipeline.jobs.placebo_job import _apply_team_specific, _is_team_specific, _load_rounds
from tests.test_candidates import _CALLOUTS, _ZONES, _fixture

_ROOT = Path(__file__).resolve().parents[1]


def test_team_specific_requires_pass_and_directional_interval() -> None:
    assert _is_team_specific("a40", [0.01, 0.2], True)
    assert _is_team_specific("c", [0.0, 0.2], True) is False
    assert _is_team_specific("f", [-0.2, -0.01], True)
    assert _is_team_specific("f", [-0.2, 0.0], True) is False
    assert _is_team_specific("a40", [0.01, 0.2], False) is False


def test_apply_team_specific_sets_every_validation_feature() -> None:
    validation = {
        "vct": {
            "passed": ["a40", "c", "f"],
            "features": {feature: {} for feature in ("a40", "c", "f", "a20")},
        }
    }
    placebo = {
        "vct": {
            "features": {
                "a40": {"real_minus_placebo_interval": [0.1, 0.3]},
                "c": {
                    "real_difference": 0.12,
                    "placebo_mean_difference": -0.02,
                    "placebo_mean_rate": 0.31,
                    "baseline_rate": 0.33,
                    "real_minus_placebo_difference": 0.14,
                    "real_minus_placebo_interval": [-0.1, 0.2],
                },
                "f": {"real_minus_placebo_interval": [-0.3, -0.1]},
            }
        }
    }

    _apply_team_specific(validation, placebo)

    assert validation["vct"]["features"]["a40"]["team_specific"] is True
    assert validation["vct"]["features"]["c"]["team_specific"] is False
    assert validation["vct"]["features"]["f"]["team_specific"] is True
    assert validation["vct"]["features"]["a20"]["team_specific"] is False
    assert validation["vct"]["features"]["c"]["team_specific_check"] == {
        "real_edge": 0.12,
        "other_team_edge": -0.02,
        "difference": 0.14,
        "difference_interval": [-0.1, 0.2],
        "placebo_rate": 0.31,
        "league_rate": 0.33,
    }
    assert validation["vct"]["features"]["a20"]["team_specific_check"] == {
        "real_edge": None,
        "other_team_edge": None,
        "difference": None,
        "difference_interval": [None, None],
        "placebo_rate": None,
        "league_rate": None,
    }
    assert validation["vct"]["use_today_features"] == ["a40", "f"]


def test_load_rounds_attaches_series_csv_scheduled_start(tmp_path: Path) -> None:
    rounds_directory = tmp_path / "rounds"
    rounds_directory.mkdir()
    (rounds_directory / "fake.json").write_text(
        json.dumps([{"series_id": "series-a", "round_number": 1}]), encoding="utf-8"
    )
    series_path = tmp_path / "series.csv"
    series_path.write_text(
        "series_id,event,scheduled_start\nseries-a,VCT Fake,2026-01-01T00:00:00Z\n",
        encoding="utf-8",
    )

    rounds, groups = _load_rounds(rounds_directory, series_path)

    assert rounds[0]["scheduled_start"] == "2026-01-01T00:00:00Z"
    assert groups == {"series-a": "vct"}


def test_placebo_job_writes_aggregates_and_updates_validation(tmp_path: Path) -> None:
    work_directory = tmp_path / "work"
    rounds_directory = work_directory / "rounds"
    rounds_directory.mkdir(parents=True)
    rounds = _fixture()
    for row in rounds:
        row["scheduled_start"] = (
            "2026-01-02T00:00:00Z"
            if row["series_id"] == "alpha-series"
            else "2026-01-01T00:00:00Z"
        )
    (rounds_directory / "fake.json").write_text(json.dumps(rounds), encoding="utf-8")
    (work_directory / "zones.json").write_text(json.dumps(_ZONES), encoding="utf-8")
    (work_directory / "callouts.json").write_text(
        json.dumps(
            {
                "data": [
                    {
                        "displayName": "Testmap",
                        "callouts": [
                            {
                                "regionName": item["region"],
                                "superRegionName": item["super"],
                                "location": {"x": item["x"], "y": item["y"]},
                            }
                            for item in _CALLOUTS["testmap"]["callouts"]
                        ],
                        "xMultiplier": 0.0001,
                        "yMultiplier": 0.0001,
                        "xScalarToAdd": 0.5,
                        "yScalarToAdd": 0.5,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    data_directory = tmp_path / "grid"
    (data_directory / "val").mkdir(parents=True)
    (data_directory / "meta").mkdir(parents=True)
    (data_directory / "meta" / "teams.csv").write_text(
        "title,team_id,name,other_names\nAlpha,Alpha,Alpha,\nGamma,Gamma,Gamma,\n",
        encoding="utf-8",
    )
    series_path = data_directory / "val" / "series.csv"
    series_path.write_text(
        "series_id,event,scheduled_start\n"
        "alpha-series,VCT Fake,2026-01-02T00:00:00Z\n"
        "gamma-series,Game Changers Fake,2026-01-01T00:00:00Z\n",
        encoding="utf-8",
    )
    insights = work_directory / "insights"
    insights.mkdir()
    candidates: dict[str, Any] = {}
    validation: dict[str, Any] = {}
    for group, series_id in (("vct", "alpha-series"), ("gc", "gamma-series")):
        group_rounds = [row for row in rounds if row["series_id"] == series_id]
        results = evaluate_all(group_rounds, _ZONES, _CALLOUTS)
        candidates[group] = {"candidates": results}
        validation[group] = _validation_group(results)
    (insights / "candidates.json").write_text(json.dumps(candidates), encoding="utf-8")
    (insights / "validation.json").write_text(json.dumps(validation), encoding="utf-8")
    environment = os.environ.copy()
    environment["C9_WORK_DIR"] = str(work_directory)
    environment["STL_DATA_DIR"] = str(data_directory)
    environment["C9_LOG_DIR"] = str(tmp_path / "logs")

    completed = subprocess.run(
        [str(_ROOT / ".venv" / "bin" / "python"), str(_ROOT / "pipeline" / "jobs" / "placebo_job.py")],
        cwd=_ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )

    assert completed.returncode == 0, completed.stdout
    placebo = json.loads((insights / "placebo.json").read_text(encoding="utf-8"))
    assert set(placebo) == {"vct", "gc"}
    assert placebo["vct"]["features"]["a40"]["seeds"] == list(range(20))
    assert placebo["vct"]["features"]["f"]["seeds"] == list(range(20))
    assert len(placebo["vct"]["features"]["a40"]["real_minus_placebo_interval"]) == 2
    updated = json.loads((insights / "validation.json").read_text(encoding="utf-8"))
    assert all("team_specific" in feature for feature in updated["vct"]["features"].values())