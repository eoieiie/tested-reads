"""Integration test for the private metrics safe-run job."""

from __future__ import annotations

import json
import os
import stat
import subprocess
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]


def _round(series_id: str, game_id: str, game_index: int, number: int, buy_end: float) -> dict[str, object]:
    """Return a fabricated extracted round with no raw event payload."""
    player_id = "private-fake-player-id"
    return {
        "series_id": series_id,
        "game_id": game_id,
        "game_index": game_index,
        "map": "testmap",
        "round_number": number,
        "buy_end": buy_end,
        "started_at": f"2026-01-01T00:{number:02d}:00Z",
        "players": {
            player_id: {
                "name": "Fake Player",
                "team_name": "Fake Alpha",
                "side": "defender",
                "agent": "jett",
                "has_operator": False,
                "loadout_value": 4_000,
            }
        },
        "samples": {"t15": {player_id: [50, 0]}, "t30": {player_id: [50, 0]}},
        "deaths": {},
        "first_kill": None,
        "kills": [],
    }


def test_metrics_job_writes_private_aggregates_and_reports_safe_numbers(tmp_path: Path) -> None:
    work_directory = tmp_path / "work"
    rounds_directory = work_directory / "rounds"
    rounds_directory.mkdir(parents=True)
    vct_rounds = [
        _round("fake-vct", "early", 0, number, 100 + number)
        for number in range(1, 11)
    ] + [
        _round("fake-vct", "latest", 1, number, 200 + number)
        for number in range(1, 6)
    ]
    gc_rounds = [
        _round("fake-gc-early", "early", 0, 1, 50),
        _round("fake-gc-latest", "latest", 1, 1, 60),
    ]
    (rounds_directory / "fake.json").write_text(json.dumps(vct_rounds + gc_rounds), encoding="utf-8")
    zones = {
        "testmap": {
            "sites": [
                {"letter": "A", "x": 0, "y": 0},
                {"letter": "B", "x": 1_000, "y": 0},
            ]
        }
    }
    (work_directory / "zones.json").write_text(json.dumps(zones), encoding="utf-8")
    (work_directory / "callouts.json").write_text(
        json.dumps(
            {
                "data": [
                    {
                        "displayName": "Testmap",
                        "callouts": [
                            {
                                "regionName": "A Site",
                                "superRegionName": "A",
                                "location": {"x": 0, "y": 0},
                            },
                            {
                                "regionName": "B Site",
                                "superRegionName": "B",
                                "location": {"x": 1_000, "y": 0},
                            },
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
        "title,team_id,name,other_names\nFake Alpha,Fake Alpha,Fake Alpha,\n",
        encoding="utf-8",
    )
    (metadata_directory / "series.csv").write_text(
        "series_id,event,date,scheduled_start\n"
        "fake-vct,VCT Fake Event,2026-01-01,2026-01-01T00:00:00Z\n"
        "fake-gc-early,Game Changers NA - Split 1 2026,2026-01-01,2026-01-01T00:00:00Z\n"
        "fake-gc-latest,Game Changers NA - Split 1 2026,2026-01-02,2026-01-02T00:00:00Z\n",
        encoding="utf-8",
    )
    environment = os.environ.copy()
    environment["C9_WORK_DIR"] = str(work_directory)
    environment["STL_DATA_DIR"] = str(data_directory)
    environment["C9_LOG_DIR"] = str(tmp_path / "logs")

    completed = subprocess.run(
        [str(_ROOT / ".venv" / "bin" / "python"), str(_ROOT / "tools" / "safe_run.py"), "pipeline.jobs.metrics_job"],
        cwd=_ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )

    assert completed.returncode == 0, completed.stderr
    lines = completed.stdout.splitlines()
    assert lines and all(line.startswith("SAFE\t") for line in lines)
    assert "SAFE\tvct.holdout.test_rounds\tint\t5" in lines
    assert any(line.startswith("SAFE\tgc.cards.share_median\t") for line in lines)
    metrics_path = work_directory / "metrics.json"
    assert stat.S_IMODE(metrics_path.stat().st_mode) == 0o600
    serialized = metrics_path.read_text(encoding="utf-8")
    assert "private-fake-player-id" not in serialized
    assert '"x"' not in serialized
    metrics = json.loads(serialized)
    assert metrics["vct"]["habits"][0]["player"] == "Fake Player"
    assert metrics["vct"]["watchlist"][0]["rounds"][0]["event"] == "VCT Fake Event"
    assert metrics["gc"]["cards"][0]["team"] == "Fake Alpha"
    for group in metrics.values():
        for key in ("cards", "operator_presets", "habits", "watchlist"):
            assert all(record["team_id"] == "Fake Alpha" for record in group[key])
        assert all(record["team_id"] == "Fake Alpha" for records in group["situations"].values() for record in records)