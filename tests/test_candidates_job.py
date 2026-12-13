"""Integration test for the private candidate aggregate job."""

from __future__ import annotations

import json
import os
import stat
import subprocess
from pathlib import Path

from tests.test_candidates import _CALLOUTS, _ZONES, _fixture
from pipeline.jobs.candidates_job import _baseline_audit, _validation_group

_ROOT = Path(__file__).resolve().parents[1]


def test_candidate_validation_group_uses_feature_specific_pass_directions() -> None:
    results = {
        feature: {
            "model_rate": 0.7,
            "base_rate": 0.5,
            "diff_lo": -0.1,
            "diff_hi": 0.1,
            "model_n": 20,
            "base_n": 20,
        }
        for feature in ("a20", "a40", "b", "bop", "c", "d", "f", "s")
    }
    results["a20"]["diff_lo"] = 0.1
    results["e"] = {
        "model_mae": 5.0,
        "base_mae": 7.0,
        "diff_lo": -3.0,
        "diff_hi": -1.0,
        "n": 20,
        "base_n": 20,
    }
    results["f"]["diff_lo"] = -0.2
    results["f"]["diff_hi"] = -0.1
    results["s"]["classes"] = {
        "eco": {"diff_lo": 0.01, "diff_hi": 0.2, "model_rate": 0.7, "base_rate": 0.5, "model_n": 9, "base_n": 9}
    }

    validation = _validation_group(results)

    assert validation["passed"] == ["a20", "e", "f", "s"]
    assert validation["features"]["s"]["classes"]["eco"]["difference_interval"] == [0.01, 0.2]
    assert validation["features"]["e"]["model_rate"] == 5.0
    assert validation["features"]["f"]["difference_interval"] == [-0.2, -0.1]
    assert validation["not_built"] == ["First-duel location", "Next-round buy", "Retake timing"]
    assert validation["use_today_features"] == []


def test_baseline_audit_uses_only_units_with_a_league_baseline() -> None:
    results = {
        feature: {
            "by_unit": [
                {"baseline_n": 4},
                {"baseline_n": 8},
                {"baseline_n": 0},
            ]
        }
        for feature in ("a40", "c", "f")
    }

    audit = _baseline_audit(results)

    assert audit["a40"] == {
        "unit_count": 2,
        "mean": 6.0,
        "median": 6.0,
        "units_total": 3,
        "unit": "rounds",
    }
    assert audit["c"]["unit"] == "casts"
    assert audit["f"]["unit"] == "rounds"


def test_candidates_job_writes_private_aggregates_and_safe_numbers(tmp_path: Path) -> None:
    work_directory = tmp_path / "work"
    rounds_directory = work_directory / "rounds"
    rounds_directory.mkdir(parents=True)
    (rounds_directory / "fake.json").write_text(json.dumps(_fixture()), encoding="utf-8")
    (work_directory / "zones.json").write_text(
        json.dumps({"testmap": {"sites": _ZONES["testmap"]["sites"]}}),
        encoding="utf-8",
    )
    callout_path = work_directory / "callouts.json"
    callout_path.write_text(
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
    metadata_directory = data_directory / "val"
    metadata_directory.mkdir(parents=True)
    teams_directory = data_directory / "meta"
    teams_directory.mkdir(parents=True)
    (teams_directory / "teams.csv").write_text(
        "title,team_id,name,other_names\nAlpha,Alpha,Alpha,\nGamma,Gamma,Gamma,\n",
        encoding="utf-8",
    )
    (metadata_directory / "series.csv").write_text(
        "series_id,event,date\n"
        "alpha-series,VCT Fake Event,2026-01-01\n"
        "gamma-series,Game Changers NA - Split 1 2026,2026-01-02\n",
        encoding="utf-8",
    )
    environment = os.environ.copy()
    environment["C9_WORK_DIR"] = str(work_directory)
    environment["STL_DATA_DIR"] = str(data_directory)
    environment["C9_LOG_DIR"] = str(tmp_path / "logs")

    completed = subprocess.run(
        [
            str(_ROOT / ".venv" / "bin" / "python"),
            str(_ROOT / "pipeline" / "jobs" / "candidates_job.py"),
        ],
        cwd=_ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )

    assert completed.returncode == 0, completed.stderr
    lines = completed.stdout.splitlines()
    assert lines and all(line.startswith("SAFE\t") for line in lines)
    assert any(line.startswith("SAFE\tvct.cand.a20.model\t") for line in lines)
    assert any(line.startswith("SAFE\tvct.cand.s.eco.model\t") for line in lines)
    assert any(line.startswith("SAFE\tgc.cand.e_model_mae\t") for line in lines)
    result_path = work_directory / "insights" / "candidates.json"
    validation_path = work_directory / "insights" / "validation.json"
    assert stat.S_IMODE(result_path.stat().st_mode) == 0o600
    serialized = result_path.read_text(encoding="utf-8")
    assert "alpha_0" not in serialized
    assert "gamma_0" not in serialized
    assert '"plant"' not in serialized
    assert "[950,0]" not in serialized
    result = json.loads(serialized)
    assert result["vct"]["candidates"]["a20"]["units"] > 0
    assert result["gc"]["candidates"]["a20"]["units"] > 0
    validation = json.loads(validation_path.read_text(encoding="utf-8"))
    baseline_sizes = json.loads(
        (work_directory / "insights" / "baseline_sizes.json").read_text(encoding="utf-8")
    )
    assert validation["vct"]["measured"] == 14
    assert set(validation["vct"]["features"]) == {
        "a20", "a40", "b", "bop", "c", "d", "e", "f",
        "p_att", "p_def", "p_util", "s", "q", "x",
    }
    assert "passed" in validation["vct"]
    assert baseline_sizes["cut"] == "scheduled_start"
    assert baseline_sizes["groups"]["vct"]["c"]["unit"] == "casts"