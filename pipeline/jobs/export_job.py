"""Export validated aggregate scouting data for the static web application."""

from __future__ import annotations

import csv
import json
import os
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from pipeline.callouts import load_callouts
from pipeline.export import export_data
from pipeline.history import load_history_settings
from pipeline.jobs.placebo_job import _apply_team_specific
from pipeline.safe import report, report_error
from pipeline.team_names import load_team_names


def main() -> int:
    """Load private pipeline inputs and write only the approved static aggregates."""
    try:
        work_value = os.environ.get("C9_WORK_DIR")
        data_value = os.environ.get("STL_DATA_DIR")
        if not work_value or not data_value:
            raise ValueError("work and data directories are required")
        work_directory = Path(work_value).expanduser().resolve()
        data_directory = Path(data_value).expanduser().resolve()
        rounds_directory = work_directory / "rounds"
        zones_path = work_directory / "zones.json"
        callouts_path = work_directory / "callouts.json"
        metrics_path = work_directory / "metrics.json"
        candidates_path = work_directory / "insights" / "candidates.json"
        validation_path = work_directory / "insights" / "validation.json"
        context_path = work_directory / "context.json"
        metadata_path = data_directory / "val" / "series.csv"
        teams_path = data_directory / "meta" / "teams.csv"
        required = (
            rounds_directory,
            zones_path,
            callouts_path,
            metrics_path,
            candidates_path,
            validation_path,
            metadata_path,
            teams_path,
            context_path,
        )
        if not rounds_directory.is_dir() or any(not path.is_file() for path in required[1:]):
            raise ValueError("rounds, zones, callouts, metrics, candidates, validation, series, and team metadata are required")

        zones = json.loads(zones_path.read_text(encoding="utf-8"))
        callouts = load_callouts(callouts_path)
        for map_name, map_info in callouts.items():
            if map_name in zones and isinstance(zones[map_name], dict):
                zones[map_name]["callouts"] = map_info["callouts"]
        rounds: list[dict[str, Any]] = []
        for rounds_path in sorted(rounds_directory.glob("*.json")):
            content = json.loads(rounds_path.read_text(encoding="utf-8"))
            if isinstance(content, list):
                rounds.extend(item for item in content if isinstance(item, dict))

        series_group: dict[str, str] = {}
        series_info: dict[str, dict[str, str]] = {}
        series_starts: dict[str, str] = {}
        series_events: dict[str, str] = {}
        with metadata_path.open(encoding="utf-8", newline="") as metadata_file:
            for row in csv.DictReader(metadata_file):
                series_id = str(row.get("series_id", ""))
                event = str(row.get("event", ""))
                if event.startswith(("VCT", "VALORANT")):
                    group = "vct"
                elif event.startswith("Game Changers"):
                    group = "gc"
                else:
                    continue
                if series_id:
                    series_group[series_id] = group
                    series_events[series_id] = event
                    scheduled_start = str(row.get("scheduled_start", ""))
                    if scheduled_start:
                        series_starts[series_id] = scheduled_start
                    series_info[series_id] = {
                        "event": event,
                        "date": scheduled_start or str(row.get("date", "")),
                        "scheduled_start": scheduled_start,
                    }
        for row in rounds:
            event = series_events.get(str(row.get("series_id", "")))
            if event:
                row["event"] = event
            scheduled_start = series_starts.get(str(row.get("series_id", "")))
            if scheduled_start:
                row["scheduled_start"] = scheduled_start

        metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
        candidates = json.loads(candidates_path.read_text(encoding="utf-8"))
        validation = json.loads(validation_path.read_text(encoding="utf-8"))
        context = json.loads(context_path.read_text(encoding="utf-8"))
        placebo_path = work_directory / "insights" / "placebo.json"
        if placebo_path.is_file():
            _apply_team_specific(validation, json.loads(placebo_path.read_text(encoding="utf-8")))
        team_names = load_team_names(teams_path)
        history_settings = load_history_settings(work_directory / "insights" / "history.json")
        output_value = os.environ.get("C9_EXPORT_DIR")
        output_directory = (
            Path(output_value).expanduser().resolve()
            if output_value
            else Path(__file__).resolve().parents[2] / "web" / "public" / "data"
        )
        result = export_data(
            rounds,
            zones,
            callouts,
            metrics,
            candidates,
            series_group,
            series_info,
            output_directory,
            team_metadata_names=team_names,
            validation_data=validation,
            history_settings=history_settings,
            context_data=context,
            preserve_existing=True,
        )
        sizes = [path.stat().st_size for path in output_directory.rglob("*") if path.is_file()]
        oversize = sum(size >= 1_000_000 for size in sizes)
        report("all.export.public_files", len(sizes))
        report("all.export.public_max_bytes", max(sizes, default=0))
        report("all.export.oversize_files", oversize)
        if oversize:
            raise ValueError("public export exceeds file size limit")
        report("all.export.files", int(result["files"]))
        report("all.export.total_kb", float(result["total_kb"]))
        report("all.export.teams", int(result["teams"]))
        report("all.export.maps", int(result["maps"]))
        for metric in ("profiles", "largest_new_file_bytes", "plant_violations", "scope_team_maps", "scope_operator_matches", "scope_defence_matches", "scope_operator_all_maps_matches", "scope_operator_all_maps_team_maps", "name_collisions", "name_fallback_matches", "public_team_id_keys"):
            report(f"all.export.{metric}", int(result[metric]))
        for index in range(1, 4):
            for label in ("rounds", "cells"):
                report(f"all.export.cube_{index}_{label}", int(result.get(f"cube_{index}_{label}", 0)))
        for group in ("vct", "gc"):
            for count in range(4):
                report(f"all.{group}.use_today_{count}", int(result[f"{group}_use_today_{count}"]))
            for subset in ("all", "cloud9_opponents"):
                for metric in ("team_maps", *(f"use_today_{count}" for count in range(4))):
                    value = result[f"{group}_coverage_{subset}_{metric}"]
                    report(f"all.{group}.coverage.{subset}.{metric}", int(value))
                for tab in ("attack_plan", "utility", "weak_spots", "habits"):
                    value = result[f"{group}_coverage_{subset}_hidden_tab_{tab}"]
                    report(f"all.{group}.coverage.{subset}.hidden_tab.{tab}", int(value))
                for feature in ("a40", "c", "f", "p_att", "p_def", "p_util", "s", "q", "x"):
                    value = result[f"{group}_coverage_{subset}_cards_per_feature_{feature}"]
                    report(f"all.{group}.coverage.{subset}.cards_per_feature.{feature}", int(value))
        return 0
    except Exception as exc:
        report_error(exc)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())