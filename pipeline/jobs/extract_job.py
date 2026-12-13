"""Extract selected series into a private work directory."""

from __future__ import annotations

import argparse
import csv
import json
import multiprocessing
import os
from pathlib import Path

from pipeline.extract import extract_casts, extract_series
from pipeline.safe import report, report_error

EXPORT_EVENT_PREFIXES = (
    "VCT Americas",
    "VALORANT Masters",
    "Game Changers NA - ",
    "Game Changers Championship",
)


def _extract_and_write(
    work: tuple[str, str, str, str],
) -> tuple[bool, int, int, int]:
    """Extract one series and save its rounds with private file permissions."""
    series_id, source_name, supplement_name, output_directory_name = work
    try:
        if not series_id or Path(series_id).name != series_id:
            raise ValueError("invalid series identifier")
        rounds = extract_series(source_name)
        extract_casts(supplement_name or None, rounds)
        output_directory = Path(output_directory_name)
        output_path = output_directory / f"{series_id}.json"
        if not output_path.resolve().is_relative_to(output_directory.resolve()):
            raise ValueError("unsafe output path")
        descriptor = os.open(
            output_path,
            os.O_WRONLY | os.O_CREAT | os.O_TRUNC,
            0o600,
        )
        with os.fdopen(descriptor, "w", encoding="utf-8") as output_file:
            os.fchmod(output_file.fileno(), 0o600)
            json.dump(rounds, output_file, separators=(",", ":"), ensure_ascii=False)
        rounds_with_t15 = sum("t15" in round_data["samples"] for round_data in rounds)
        cast_count = sum(len(round_data["casts"]) for round_data in rounds)
        return True, len(rounds), rounds_with_t15, cast_count
    except Exception as exc:
        report_error(exc)
        return False, 0, 0, 0


def _selected_series(
    data_directory: Path,
    prefixes: tuple[str, ...],
) -> list[tuple[str, str, str]]:
    """Read series metadata and return existing files matching event prefixes."""
    metadata_path = data_directory / "val" / "series.csv"
    selected: list[tuple[str, str, str]] = []
    with metadata_path.open(encoding="utf-8", newline="") as metadata_file:
        for row in csv.DictReader(metadata_file):
            event = row.get("event", "")
            if not isinstance(event, str) or not event.startswith(prefixes):
                continue
            file_name = row.get("file", "")
            if not file_name:
                continue
            series_path = Path(file_name)
            if not series_path.is_absolute():
                series_path = data_directory / series_path
                if not series_path.is_file():
                    series_path = metadata_path.parent / file_name
            if series_path.is_file():
                selected.append(
                    (
                        str(row.get("series_id", "")),
                        str(series_path),
                        str(row.get("ability_supplement", "") or ""),
                    )
                )
    return selected


def _prepare_work_directory(value: str, repository: Path) -> tuple[Path, Path]:
    """Create and validate an external private work and rounds directory."""
    work_directory = Path(value).expanduser().resolve()
    if work_directory.is_relative_to(repository):
        raise ValueError("work directory must be outside the repository")
    work_directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(work_directory, 0o700)
    rounds_directory = work_directory / "rounds"
    rounds_directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(rounds_directory, 0o700)
    return work_directory, rounds_directory


def main(argv: list[str] | None = None) -> int:
    """Run extraction for matching event prefixes and report aggregate counts."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events", required=True)
    parser.add_argument("--workers", type=int, default=4)
    arguments = parser.parse_args(argv)
    try:
        if arguments.workers < 1:
            raise ValueError("workers must be positive")
        prefixes = tuple(prefix.strip() for prefix in arguments.events.split(",") if prefix.strip())
        if not prefixes:
            raise ValueError("at least one event prefix is required")
        data_value = os.environ.get("STL_DATA_DIR")
        work_value = os.environ.get("C9_WORK_DIR")
        if not data_value or not work_value:
            raise ValueError("data and work directories are required")
        repository = Path(__file__).resolve().parents[2]
        _, rounds_directory = _prepare_work_directory(work_value, repository)
        data_directory = Path(data_value).expanduser().resolve()
        selected = _selected_series(data_directory, prefixes)
        work_items = []
        for series_id, source_path, supplement_name in selected:
            supplement_path = ""
            if supplement_name:
                candidate = Path(supplement_name)
                if not candidate.is_absolute():
                    candidate = data_directory / candidate
                    if not candidate.is_file():
                        candidate = data_directory / "val-ability-supplements" / supplement_name
                        if not candidate.is_file():
                            candidate = data_directory / "val" / supplement_name
                supplement_path = str(candidate)
            work_items.append((series_id, source_path, supplement_path, str(rounds_directory)))
        with multiprocessing.Pool(arguments.workers) as pool:
            results = pool.map(_extract_and_write, work_items)
        series_ok = sum(success for success, _, _, _ in results)
        series_failed = len(results) - series_ok
        round_count = sum(count for _, count, _, _ in results)
        rounds_with_t15 = sum(count for _, _, count, _ in results)
        cast_count = sum(count for _, _, _, count in results)
        report("all.extract.series_planned", len(work_items))
        report("all.extract.series_ok", series_ok)
        report("all.extract.series_failed", series_failed)
        report("all.extract.rounds", round_count)
        report("all.extract.rounds_with_t15", rounds_with_t15)
        report("all.extract.casts", cast_count)
        return 0
    except Exception as exc:
        report_error(exc)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())