"""Integration test for the private candidate aggregate job."""

from __future__ import annotations

import json
import os
import stat
import subprocess
from pathlib import Path

from tests.test_candidates import _CALLOUTS, _ZONES, _fixture

_ROOT = Path(__file__).resolve().parents[1]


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
    (metadata_directory / "series.csv").write_text(
        "series_id,event,date\n"
        "alpha-series,VCT Fake Event,2026-01-01\n"
        "gamma-series,Game Changers Fake Event,2026-01-02\n",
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
    assert any(line.startswith("SAFE\tgc.cand.e_model_mae\t") for line in lines)
    result_path = work_directory / "insights" / "candidates.json"
    assert stat.S_IMODE(result_path.stat().st_mode) == 0o600
    serialized = result_path.read_text(encoding="utf-8")
    assert "alpha_0" not in serialized
    assert "gamma_0" not in serialized
    assert '"x"' not in serialized
    result = json.loads(serialized)
    assert result["vct"]["candidates"]["a20"]["units"] > 0
    assert result["gc"]["candidates"]["a20"]["units"] > 0