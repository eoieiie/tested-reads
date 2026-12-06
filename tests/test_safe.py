"""Tests for safe pipeline reporting and job execution."""

from __future__ import annotations

import os
import stat
import subprocess
from pathlib import Path

import pytest

from pipeline.safe import report, report_error

_ROOT = Path(__file__).resolve().parents[1]
_PYTHON = _ROOT / ".venv/bin/python"


def test_report_formats_all_value_types(capsys: pytest.CaptureFixture[str]) -> None:
    report("all.games", 12)
    report("vct.rate", 1.234567)
    report("gc.ready", True)
    report("gc.disabled", False)

    assert capsys.readouterr().out.splitlines() == [
        "SAFE\tall.games\tint\t12",
        "SAFE\tvct.rate\tfloat\t1.2346",
        "SAFE\tgc.ready\tflag\t1",
        "SAFE\tgc.disabled\tflag\t0",
    ]


def test_report_rejects_bad_names(capsys: pytest.CaptureFixture[str]) -> None:
    for name in ("", "Upper.name", "a..b", "_private", "bad-name"):
        with pytest.raises(ValueError):
            report(name, 1)
    assert capsys.readouterr().out == ""


def test_report_error_omits_exception_message(capsys: pytest.CaptureFixture[str]) -> None:
    try:
        raise ValueError("Player01 and fake-p01 must stay private")
    except ValueError as exc:
        report_error(exc)
    output = capsys.readouterr().out.strip()
    assert output.startswith("ERR\tValueError\t")
    assert "Player01" not in output
    assert "fake-p01" not in output
    assert "," not in output.split("\t", maxsplit=2)[2] or len(output.split("\t", maxsplit=2)[2].split(",")) <= 3


def _run_safe_runner(*arguments: str, log_directory: Path | None) -> subprocess.CompletedProcess[str]:
    environment = os.environ.copy()
    if log_directory is None:
        environment.pop("C9_LOG_DIR", None)
    else:
        environment["C9_LOG_DIR"] = str(log_directory)
    return subprocess.run(
        [str(_PYTHON), str(_ROOT / "tools/safe_run.py"), *arguments],
        cwd=_ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )


def test_safe_run_filters_output_logs_privately_and_passes_exit_code(tmp_path: Path) -> None:
    log_directory = tmp_path / "private-logs"
    result = _run_safe_runner("pipeline._safe_test_job", log_directory=log_directory)

    assert result.returncode == 1
    assert result.stdout.splitlines()[0] == "SAFE\tall.valid\tint\t17"
    assert result.stdout.splitlines()[1].startswith("ERR\tValueError\t")
    assert "ordinary output" not in result.stdout
    assert "private.metric" not in result.stdout
    assert "Player01" not in result.stdout
    logs = list(log_directory.iterdir())
    assert len(logs) == 1
    assert logs[0].name.startswith("pipeline._safe_test_job_") and logs[0].suffix == ".log"
    assert "Player01" in logs[0].read_text(encoding="utf-8")
    assert stat.S_IMODE(logs[0].stat().st_mode) == 0o600
    assert stat.S_IMODE(log_directory.stat().st_mode) == 0o700


def test_safe_run_rejects_unstructured_error_frames(tmp_path: Path) -> None:
    result = _run_safe_runner("pipeline._safe_test_job", log_directory=tmp_path / "private-logs")

    error_lines = [line for line in result.stdout.splitlines() if line.startswith("ERR\t")]
    assert result.returncode == 1
    assert len(error_lines) == 1
    assert error_lines[0].startswith("ERR\tValueError\t_safe_test_job:")
    assert "Player01 at 1234,5678" not in result.stdout


def test_safe_run_refuses_invalid_module_and_missing_log_dir(tmp_path: Path) -> None:
    invalid = _run_safe_runner("pipeline.BadModule", log_directory=tmp_path / "logs")
    missing_logs = _run_safe_runner("pipeline.job", log_directory=None)

    assert invalid.returncode == 2
    assert missing_logs.returncode == 2


def test_safe_run_refuses_log_dir_inside_repository(tmp_path: Path) -> None:
    inside = _ROOT / "tests" / "must-not-be-created"
    result = _run_safe_runner("pipeline.job", log_directory=inside)

    assert result.returncode == 2
    assert not inside.exists()