"""Integration checks for the zones safe-run pipeline job."""

from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
from pathlib import Path

from pipeline.extract import extract_series
from tools.make_fake_series import make_fake_series

_ROOT = Path(__file__).resolve().parents[1]


def _write_fake_callouts(path: Path) -> None:
    payload = {
        "data": [
            {
                "displayName": "Fakemapa",
                "callouts": [
                    {
                        "regionName": "A Site",
                        "superRegionName": "A",
                        "location": {"x": 2_200, "y": 2_400},
                    },
                    {
                        "regionName": "B Site",
                        "superRegionName": "B",
                        "location": {"x": 7_600, "y": 7_600},
                    },
                ],
                "xMultiplier": 0.0001,
                "yMultiplier": 0.0001,
                "xScalarToAdd": 0.5,
                "yScalarToAdd": 0.5,
            }
        ]
    }
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_zones_job_writes_private_aggregate_and_only_safe_metrics(tmp_path: Path) -> None:
    work_directory = tmp_path / "work"
    rounds_directory = work_directory / "rounds"
    rounds_directory.mkdir(parents=True)
    series_path = tmp_path / "fake-series.zst"
    make_fake_series(series_path, seed=19, games=1, rounds_per_game=90, maps=("fakemapa",))
    rounds = extract_series(series_path)
    (rounds_directory / "fake-series-01.json").write_text(json.dumps(rounds), encoding="utf-8")
    _write_fake_callouts(work_directory / "callouts.json")
    log_directory = tmp_path / "logs"
    environment = os.environ.copy()
    environment["C9_WORK_DIR"] = str(work_directory)
    environment["C9_LOG_DIR"] = str(log_directory)

    completed = subprocess.run(
        [sys.executable, str(_ROOT / "tools" / "safe_run.py"), "pipeline.jobs.zones_job"],
        cwd=_ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )

    assert completed.returncode == 0, completed.stderr
    lines = completed.stdout.splitlines()
    assert all(line.startswith("SAFE\t") for line in lines)
    assert {line.split("\t")[1] for line in lines} == {
        "all.zones.maps_ok",
        "all.zones.maps_failed",
        "all.zones.fakemapa.plants",
        "all.zones.fakemapa.max_dist_m",
    }
    assert "SAFE\tall.zones.maps_ok\tint\t1" in lines
    assert "SAFE\tall.zones.maps_failed\tint\t0" in lines
    assert "SAFE\tall.zones.fakemapa.plants\tint\t30" in lines
    zones_path = work_directory / "zones.json"
    assert stat.S_IMODE(zones_path.stat().st_mode) == 0o600
    zones = json.loads(zones_path.read_text(encoding="utf-8"))
    assert zones["_failed"] == []
    assert zones["fakemapa"]["k"] == 2
    assert [site["letter"] for site in zones["fakemapa"]["sites"]] == ["A", "B"]
    assert "callouts" not in zones["fakemapa"]