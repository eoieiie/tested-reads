"""Build private context for the extracted series and validate its round joins."""

from __future__ import annotations

import csv
import json
import os
from pathlib import Path

from pipeline.context import ability_slots, extract_context
from pipeline.jobs.extract_job import EXPORT_EVENT_PREFIXES, _selected_series
from pipeline.safe import report, report_error


def main() -> int:
    """Extract context and report only aggregate coverage and readiness."""
    try:
        data = Path(os.environ["STL_DATA_DIR"]).expanduser().resolve()
        work = Path(os.environ["C9_WORK_DIR"]).expanduser().resolve()
        if work.is_relative_to(Path(__file__).resolve().parents[2]):
            raise ValueError("work directory must be outside the repository")
        rounds_dir = work / "rounds"
        if not rounds_dir.is_dir():
            raise ValueError("rounds directory is required")
        selected = _selected_series(data, EXPORT_EVENT_PREFIXES)
        groups = {}
        with (data / "val" / "series.csv").open(encoding="utf-8", newline="") as stream:
            for row in csv.DictReader(stream):
                event = row.get("event", "")
                groups[str(row.get("series_id", ""))] = "gc" if event.startswith("Game Changers") else "vct"
        slots = ability_slots(sorted((data / "val-ability-supplements").glob("*.jsonl.zst")))
        result = {}
        for series, source, _ in selected:
            if not series or Path(series).name != series:
                raise ValueError("invalid series identifier")
            result[series] = extract_context(source, slots)
        keys = {
            (str(row.get("series_id")), str(row.get("game_id")), row.get("round_number"))
            for value in result.values() for row in value["rounds"]
        }
        total = joined = 0
        for path in rounds_dir.glob("*.json"):
            rows = json.loads(path.read_text(encoding="utf-8"))
            for row in rows:
                total += 1
                joined += (str(row.get("series_id")), str(row.get("game_id")), row.get("round_number")) in keys
        rate = joined / total if total else 0.0
        ready = [count for value in result.values() for row in value["rounds"] for count in row["ults"].values()]
        report("all.context_series", len(result))
        report("all.context_rounds", sum(len(value["rounds"]) for value in result.values()))
        report("all.context_join_rate", rate)
        for group in ("vct", "gc"):
            report(f"all.veto_series_{group}", sum(bool(value["veto"]) and groups.get(series) == group for series, value in result.items()))
        report("all.ult_ready_mean", sum(ready) / len(ready) if ready else 0.0)
        if rate < 0.95:
            raise ValueError("context join rate below threshold")
        for name, value in (("ability_slots.json", slots), ("context.json", result)):
            descriptor = os.open(work / name, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
                os.fchmod(stream.fileno(), 0o600)
                json.dump(value, stream, separators=(",", ":"), ensure_ascii=False)
        return 0
    except Exception as exc:
        report_error(exc)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())