"""Compute coach-facing player metrics and save private aggregate summaries."""

from __future__ import annotations

import csv
import json
import os
from pathlib import Path
from statistics import median
from typing import Any

from pipeline.callouts import load_callouts
from pipeline.card_holdout import evaluate as evaluate_public_cards
from pipeline.card_holdout import evaluate_nested
from pipeline.extract import backfill_sampling_gaps, sampling_gap_quality
from pipeline.habits import rank_habits_by_team_map
from pipeline.holdout import evaluate
from pipeline.history import history_for_group, load_history_settings
from pipeline.metrics import operator_preset, player_cards
from pipeline.safe import report, report_error
from pipeline.team_names import display_team_names, load_team_names
from pipeline.watchlist import rounds_to_watch


def main() -> int:
    """Read private rounds and write aggregated VCT and Game Changers metrics."""
    try:
        work_value = os.environ.get("C9_WORK_DIR")
        data_value = os.environ.get("STL_DATA_DIR")
        if not work_value or not data_value:
            raise ValueError("work and data directories are required")
        work_directory = Path(work_value).expanduser().resolve()
        data_directory = Path(data_value).expanduser().resolve()
        rounds_directory = work_directory / "rounds"
        zones_path = work_directory / "zones.json"
        metadata_path = data_directory / "val" / "series.csv"
        teams_path = data_directory / "meta" / "teams.csv"
        if not rounds_directory.is_dir() or not zones_path.is_file() or not metadata_path.is_file() or not teams_path.is_file():
            raise ValueError("rounds, zones, series, and team metadata are required")

        zones = json.loads(zones_path.read_text(encoding="utf-8"))
        callouts_path = work_directory / "callouts.json"
        callouts = {}
        if callouts_path.is_file():
            callouts = load_callouts(callouts_path)
            for map_name, map_info in callouts.items():
                if map_name in zones and isinstance(zones[map_name], dict):
                    zones[map_name]["callouts"] = map_info["callouts"]
        rounds: list[dict[str, Any]] = []
        for rounds_path in sorted(rounds_directory.glob("*.json")):
            content = json.loads(rounds_path.read_text(encoding="utf-8"))
            if isinstance(content, list):
                rounds.extend(item for item in content if isinstance(item, dict))

        series_info: dict[str, dict[str, Any]] = {}
        series_group: dict[str, str] = {}
        series_starts: dict[str, str] = {}
        series_supplements: dict[str, str] = {}
        with metadata_path.open(encoding="utf-8", newline="") as metadata_file:
            for row in csv.DictReader(metadata_file):
                series_id = str(row.get("series_id", ""))
                event = str(row.get("event", ""))
                group = None
                if event.startswith(("VCT", "VALORANT")):
                    group = "vct"
                elif event.startswith("Game Changers"):
                    group = "gc"
                if not series_id or group is None:
                    continue
                series_group[series_id] = group
                series_supplements[series_id] = str(row.get("ability_supplement", "") or "")
                series_info[series_id] = {
                    "event": event,
                    "date": str(row.get("date", "")),
                }
                scheduled_start = str(row.get("scheduled_start", ""))
                if scheduled_start:
                    series_starts[series_id] = scheduled_start

        for row in rounds:
            series_id = str(row.get("series_id", ""))
            if series_id in series_info:
                row["event"] = str(series_info[series_id].get("event", ""))
            scheduled_start = series_starts.get(str(row.get("series_id", "")))
            if scheduled_start:
                row["scheduled_start"] = scheduled_start
        rounds_by_series: dict[str, list[dict[str, Any]]] = {}
        for row in rounds:
            rounds_by_series.setdefault(str(row.get("series_id", "")), []).append(row)
        for series_id, series_rounds in rounds_by_series.items():
            backfill_sampling_gaps(series_rounds, data_directory, series_supplements.get(series_id, ""))
        metadata_names = load_team_names(teams_path)
        history_settings = load_history_settings(work_directory / "insights" / "history.json")

        grouped_rounds = {
            group: [round_data for round_data in rounds if series_group.get(str(round_data.get("series_id", ""))) == group]
            for group in ("vct", "gc")
        }
        output: dict[str, Any] = {}
        validation_path = work_directory / "insights" / "validation.json"
        validation_output = (
            json.loads(validation_path.read_text(encoding="utf-8"))
            if validation_path.is_file()
            else {}
        )
        for group, group_rounds in grouped_rounds.items():
            history = history_for_group(history_settings, group)
            group_history = history if group == "gc" else None
            display_names = display_team_names(group_rounds, metadata_names)
            cards = player_cards(group_rounds, zones, history=group_history)
            situations = {
                situation: player_cards(
                    group_rounds, zones, situation=situation, history=group_history
                )
                for situation in ("full", "eco_force", "won_opening", "lost_opening")
            }
            holdout = evaluate(group_rounds, zones, history=group_history)
            habits, strong_team_maps = rank_habits_by_team_map(cards, holdout["by_card"])
            presets = operator_preset(group_rounds, zones)

            public_cards = [
                {**value, "team_id": str(value.get("team", "")), "team": display_names.get(str(value.get("team", "")), value.get("team"))}
                for value in cards.values()
            ]
            public_situations = {
                situation: [
                    {**value, "team_id": str(value.get("team", "")), "team": display_names.get(str(value.get("team", "")), value.get("team"))}
                    for value in card_values.values()
                ]
                for situation, card_values in situations.items()
            }
            public_presets = [
                {**value, "team_id": str(key[0]), "team": display_names.get(key[0], key[0]), "map": key[1]}
                for key, value in presets.items()
            ]
            public_watchlist = []
            for habit in habits:
                matching_cards = [
                    (key, card)
                    for key, card in cards.items()
                    if card["team"] == habit["team"]
                    and card["map"] == habit["map"]
                    and card["name"] == habit["player"]
                    and card["agent"] == habit["agent"]
                    and card["top_zone"] == habit["zone"]
                ]
                for key, _ in matching_cards:
                    watch_rounds = rounds_to_watch(
                        group_rounds,
                        zones,
                        habit["team"],
                        habit["map"],
                        key[2],
                        habit["zone"],
                        series_info=series_info,
                    )
                    public_watchlist.append(
                        {
                            "player": habit["player"],
                            "team_id": str(habit["team"]),
                            "team": display_names.get(str(habit["team"]), habit["team"]),
                            "map": habit["map"],
                            "agent": habit["agent"],
                            "zone": habit["zone"],
                            "rounds": watch_rounds,
                        }
                    )

            output[group] = {
                "cards": public_cards,
                "situations": public_situations,
                "operator_presets": public_presets,
                "holdout": {
                    key: value
                    for key, value in holdout.items()
                    if key != "by_card"
                },
                "habits": [
                    {**habit, "team_id": str(habit["team"]), "team": display_names.get(str(habit["team"]), habit["team"])}
                    for habit in habits
                ],
                "watchlist": public_watchlist,
                "quality": sampling_gap_quality(group_rounds),
                "card_test_nested": evaluate_nested(
                    group_rounds, callouts, history, zones=zones, validation_history=group_history,
                ),
            }
            strong = holdout["strong"]
            validation_group = validation_output.setdefault(group, {})
            validation_group["public_card_test"] = evaluate_public_cards(
                group_rounds, callouts, history, zones=zones, validation=validation_group
            )
            output[group]["public_card_test"] = validation_group["public_card_test"]
            validation_group["habits_strong"] = {
                "model_rate": strong.get("card"),
                "baseline_rate": strong.get("agent"),
                "difference_interval": [strong.get("diff_lo"), strong.get("diff_hi")],
                "n": int(strong.get("rounds", 0)),
                "passed": strong.get("diff_lo") is not None and strong["diff_lo"] > 0,
            }
            report(f"{group}.holdout.card", holdout["card"] or 0.0)
            report(f"{group}.holdout.baseline_map", holdout["baseline_map"] or 0.0)
            report(f"{group}.holdout.baseline_agent", holdout["baseline_agent"] or 0.0)
            report(f"{group}.holdout.baseline_role", holdout["baseline_role"] or 0.0)
            report(f"{group}.holdout.test_rounds", holdout["test_rounds"])
            report(f"{group}.holdout.strong.card", holdout["strong"]["card"] or 0.0)
            report(f"{group}.holdout.strong.agent", holdout["strong"]["agent"] or 0.0)
            report(f"{group}.holdout.strong.diff_lo", holdout["strong"]["diff_lo"] or 0.0)
            report(f"{group}.holdout.strong.diff_hi", holdout["strong"]["diff_hi"] or 0.0)
            report(f"{group}.holdout.strong.card_lo", holdout["strong"]["card_lo"] or 0.0)
            report(f"{group}.holdout.strong.card_hi", holdout["strong"]["card_hi"] or 0.0)
            report(f"{group}.holdout.strong.rounds", holdout["strong"]["rounds"])
            report(f"{group}.cards.share_median", median([card["share"] for card in public_cards]) if public_cards else 0.0)
            report(f"{group}.cards.n_median", median([card["n"] for card in public_cards]) if public_cards else 0.0)
            report(f"{group}.habits.team_maps_with_strong", strong_team_maps)

        if validation_path.is_file():
            descriptor = os.open(validation_path, os.O_WRONLY | os.O_TRUNC, 0o600)
            with os.fdopen(descriptor, "w", encoding="utf-8") as validation_file:
                os.fchmod(validation_file.fileno(), 0o600)
                json.dump(validation_output, validation_file, separators=(",", ":"), ensure_ascii=False)
        output_path = work_directory / "metrics.json"
        descriptor = os.open(output_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as output_file:
            os.fchmod(output_file.fileno(), 0o600)
            json.dump(output, output_file, separators=(",", ":"), ensure_ascii=False)
        return 0
    except Exception as exc:
        report_error(exc)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())