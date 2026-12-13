"""Tests for extraction job safety and aggregate reporting."""

from __future__ import annotations

import csv
import json
import os
import stat
import subprocess
from pathlib import Path

from pipeline.jobs.extract_job import EXPORT_EVENT_PREFIXES
from tools.make_fake_series import make_fake_series, make_fake_supplement

_ROOT = Path(__file__).resolve().parents[1]
_PYTHON = _ROOT / ".venv/bin/python"


def _run_extraction_job(
    data_directory: Path,
    work_directory: Path,
    log_directory: Path,
) -> subprocess.CompletedProcess[str]:
    """Run the job through the output-filtering safe runner."""
    environment = os.environ.copy()
    environment.update(
        {
            "STL_DATA_DIR": str(data_directory),
            "C9_WORK_DIR": str(work_directory),
            "C9_LOG_DIR": str(log_directory),
        }
    )
    return subprocess.run(
        [
            str(_PYTHON),
            str(_ROOT / "tools/safe_run.py"),
            "pipeline.jobs.extract_job",
            "--events",
            ",".join(EXPORT_EVENT_PREFIXES),
            "--workers",
            "1",
        ],
        cwd=_ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )


def _create_fake_data(
    directory: Path, event: str = "VCT Americas fake event"
) -> Path:
    """Create a minimal fake GRID repo containing one generated series."""
    series_path = directory / "val/fake-series.zst"
    make_fake_series(series_path, seed=19, games=1, rounds_per_game=2)
    supplement_path = directory / "val-ability-supplements/fake-supplement.jsonl.zst"
    make_fake_supplement(series_path, supplement_path, seed=5)
    metadata_path = directory / "val/series.csv"
    metadata_path.parent.mkdir(parents=True, exist_ok=True)
    with metadata_path.open("w", encoding="utf-8", newline="") as metadata_file:
        writer = csv.DictWriter(
            metadata_file,
            fieldnames=[
                "series_id",
                "event",
                "stage",
                "scheduled_start",
                "teams",
                "file",
                "ability_supplement",
            ],
        )
        writer.writeheader()
        writer.writerow(
            {
                "series_id": "fake-series-01",
                "event": event,
                "stage": "fake stage",
                "scheduled_start": "2026-01-01",
                "teams": "fake teams",
                "file": "val/fake-series.zst",
                "ability_supplement": "val-ability-supplements/fake-supplement.jsonl.zst",
            }
        )
    return series_path


def test_extract_job_writes_private_rounds_and_only_safe_output(tmp_path: Path) -> None:
    data_directory = tmp_path / "fake-grid"
    _create_fake_data(data_directory)
    work_directory = tmp_path / "private-work"
    log_directory = tmp_path / "private-logs"

    result = _run_extraction_job(data_directory, work_directory, log_directory)

    assert result.returncode == 0
    output_lines = result.stdout.splitlines()
    assert len(output_lines) == 6
    assert all(line.startswith("SAFE\tall.extract.") for line in output_lines)
    assert {line.split("\t")[1] for line in output_lines} == {
        "all.extract.series_planned",
        "all.extract.series_ok",
        "all.extract.series_failed",
        "all.extract.rounds",
        "all.extract.rounds_with_t15",
        "all.extract.casts",
    }
    assert work_directory.is_relative_to(tmp_path)
    assert stat.S_IMODE(work_directory.stat().st_mode) == 0o700
    output_path = work_directory / "rounds/fake-series-01.json"
    assert stat.S_IMODE(output_path.stat().st_mode) == 0o600
    assert output_path.stat().st_size > 0
    metric_values = {
        line.split("\t")[1]: int(line.split("\t")[3])
        for line in output_lines
    }
    assert metric_values["all.extract.rounds"] == 2
    assert metric_values["all.extract.rounds_with_t15"] == 2
    assert metric_values["all.extract.casts"] == 4
    rounds = json.loads(output_path.read_text(encoding="utf-8"))
    assert sum(len(round_data["casts"]) for round_data in rounds) == 4


def test_extract_job_includes_game_changers_championship(tmp_path: Path) -> None:
    data_directory = tmp_path / "fake-grid"
    _create_fake_data(data_directory, "Game Changers Championship - 2025")
    work_directory = tmp_path / "private-work"
    log_directory = tmp_path / "private-logs"

    result = _run_extraction_job(data_directory, work_directory, log_directory)

    assert result.returncode == 0
    assert "SAFE\tall.extract.series_ok\tint\t1" in result.stdout
    assert (work_directory / "rounds/fake-series-01.json").is_file()


def test_extract_job_refuses_work_directory_inside_repository(tmp_path: Path) -> None:
    data_directory = tmp_path / "unused-fake-grid"
    inside_repository = _ROOT / "tests"
    log_directory = tmp_path / "private-logs"

    result = _run_extraction_job(data_directory, inside_repository, log_directory)

    assert result.returncode != 0
    assert all(
        line.startswith("SAFE\t") or line.startswith("ERR\t")
        for line in result.stdout.splitlines()
    )
    assert not list(inside_repository.glob("rounds"))
