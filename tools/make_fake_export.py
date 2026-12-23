"""Run the complete aggregate export pipeline on deterministic fake match data."""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from copy import deepcopy
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
if __package__ in {None, ""}:
    sys.path.insert(0, str(_ROOT))

from pipeline.callouts import load_callouts
from pipeline.candidates import evaluate_all
from pipeline.candidates2 import evaluate_candidates2
from pipeline.export import export_data
from pipeline.extract import extract_casts, extract_series
from pipeline.habits import rank_habits_by_team_map
from pipeline.holdout import evaluate
from pipeline.jobs.candidates_job import _validation_group
from pipeline.metrics import operator_preset, player_cards
from pipeline.zones import build_zones
from tools.make_fake_series import make_fake_series, make_fake_supplement


def _write_callouts(path: Path) -> None:
    """Write fake site and region callouts with a deterministic minimap transform."""
    entries = []
    for region, super_region, x, y in (
        ("A Site", "A", 2_200, 2_400),
        ("A Main", "A", 2_000, 2_800),
        ("B Site", "B", 7_600, 7_600),
        ("B Main", "B", 7_800, 7_200),
    ):
        entries.append(
            {
                "regionName": region,
                "superRegionName": super_region,
                "location": {"x": x, "y": y},
            }
        )
    payload = {
        "data": [
            {
                "displayName": "Fakemapa",
                "callouts": entries,
                "xMultiplier": 0.0001,
                "yMultiplier": 0.0001,
                "xScalarToAdd": 0,
                "yScalarToAdd": 0,
            }
        ]
    }
    path.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")


def build_fake_export(output_directory: str | Path, seed: int = 17) -> dict[str, int | float]:
    """Generate fake GRID-shaped inputs, derive aggregates, and export deterministic JSON."""
    destination = Path(output_directory)
    with tempfile.TemporaryDirectory(prefix=".fake-export-", dir=_ROOT) as temporary:
        temporary_directory = Path(temporary)
        series_path = temporary_directory / "fake-series.zst"
        supplement_path = temporary_directory / "fake-supplement.zst"
        callouts_path = temporary_directory / "fake-callouts.json"
        make_fake_series(
            series_path,
            seed=seed,
            games=2,
            rounds_per_game=90,
            maps=("fakemapa",),
            player_card_bias=True,
        )
        make_fake_supplement(series_path, supplement_path, seed=seed + 1)
        rounds = extract_series(series_path)
        extract_casts(supplement_path, rounds)
        _write_callouts(callouts_path)
        callouts = load_callouts(callouts_path)
        zones = build_zones(rounds, callouts)
        zones = {name: info for name, info in zones.items() if name != "_failed"}
        if not zones:
            raise RuntimeError("fake zones could not be built")
        for map_name, map_info in callouts.items():
            if map_name in zones:
                zones[map_name]["callouts"] = map_info["callouts"]

        series_group = {str(rounds[0]["series_id"]): "vct"} if rounds else {}
        series_info = {
            str(rounds[0]["series_id"]): {
                "event": "VCT Fake Event",
                "date": "2026-01-01",
                "scheduled_start": "2026-01-01T00:00:00Z",
            }
        } if rounds else {}
        group_rounds = rounds
        cards = player_cards(group_rounds, zones)
        holdout = evaluate(group_rounds, zones, boot=100)
        habits, _strong_maps = rank_habits_by_team_map(cards, holdout["by_card"])
        metrics: dict[str, dict[str, Any]] = {
            "vct": {
                "holdout": {"strong": holdout["strong"]},
                "habits": habits,
                "operator_presets": [
                    {"team": team, "map": map_name, **summary}
                    for (team, map_name), summary in operator_preset(group_rounds, zones).items()
                ],
            },
            "gc": {},
        }
        candidate_results = evaluate_all(group_rounds, zones, callouts)
        candidate_results.update(evaluate_candidates2(group_rounds, zones, callouts))
        candidates: dict[str, dict[str, Any]] = {
            "vct": {"candidates": candidate_results},
            "gc": {"candidates": {}},
        }
        validation = {
            group: _validation_group(candidates[group]["candidates"])
            for group in ("vct", "gc")
        }
        validation["vct"]["habits_strong"] = {
            "model_rate": holdout["strong"].get("card"),
            "baseline_rate": holdout["strong"].get("agent"),
            "difference_interval": [holdout["strong"].get("diff_lo"), holdout["strong"].get("diff_hi")],
            "n": int(holdout["strong"].get("rounds", 0)),
            "passed": holdout["strong"].get("diff_lo") is not None and holdout["strong"]["diff_lo"] > 0,
        }
        validation["gc"]["habits_strong"] = {
            "model_rate": None,
            "baseline_rate": None,
            "difference_interval": [None, None],
            "n": 0,
            "passed": False,
        }
        # A Game Changers team is read from its matches before the latest one, so that group gets two.
        for group, team, series_id, date in (
            ("vct", "Cloud9", "fake-cloud9-vct", "2026-01-02"),
            ("gc", "Cloud9 GC", "fake-cloud9-gc-earlier", "2026-01-01"),
            ("gc", "Cloud9 GC", "fake-cloud9-gc", "2026-01-02"),
        ):
            series_group[series_id] = group
            series_info[series_id] = {
                "event": "VCT Fake Event" if group == "vct" else "Game Changers NA - Fake 2026",
                "date": date,
                "scheduled_start": f"{date}T00:00:00Z",
            }
            for record in group_rounds[:]:
                if str(record["series_id"]) != "fake-series-01":
                    continue
                copy = deepcopy(record)
                copy["series_id"] = series_id
                copy["event"] = series_info[series_id]["event"]
                copy["scheduled_start"] = series_info[series_id]["scheduled_start"]
                for player in copy["players"].values():
                    if player.get("team_name") == "Fake Alpha":
                        player["team_name"] = team
                        player["team_id"] = f"fake-c9-{group}"
                    elif player.get("team_name") == "Fake Bravo":
                        player["team_name"] = f"Fake Opponent {group.upper()}"
                        player["team_id"] = f"fake-opponent-{group}"
                rounds.append(copy)
        return export_data(
            rounds,
            zones,
            callouts,
            metrics,
            candidates,
            series_group,
            series_info,
            destination,
            generated_at="2026-01-01T00:00:00Z",
            validation_data=validation,
        )


def main() -> int:
    """Parse options and run fake export generation."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=_ROOT / "web" / "public" / "data-fake")
    parser.add_argument("--seed", type=int, default=17)
    args = parser.parse_args()
    result = build_fake_export(args.output, args.seed)
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())