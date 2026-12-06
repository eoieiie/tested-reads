"""Build aggregate map site zones from extracted rounds."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

from pipeline.callouts import fetch_callouts, load_callouts
from pipeline.safe import report, report_error
from pipeline.zones import build_zones


def main() -> int:
    """Read private round files and save validated site summaries."""
    try:
        work_value = os.environ.get("C9_WORK_DIR")
        if not work_value:
            raise ValueError("work directory is required")
        work_directory = Path(work_value).expanduser().resolve()
        rounds_directory = work_directory / "rounds"
        callouts_path = work_directory / "callouts.json"
        if not callouts_path.is_file():
            fetch_callouts(callouts_path)
        callouts = load_callouts(callouts_path)
        rounds: list[dict[str, Any]] = []
        for rounds_path in sorted(rounds_directory.glob("*.json")):
            content = json.loads(rounds_path.read_text(encoding="utf-8"))
            if isinstance(content, list):
                rounds.extend(item for item in content if isinstance(item, dict))
        zones = build_zones(rounds, callouts)
        persisted_zones = {
            map_name: {
                key: value
                for key, value in summary.items()
                if key != "callouts"
            }
            if map_name != "_failed"
            else summary
            for map_name, summary in zones.items()
        }
        output_path = work_directory / "zones.json"
        descriptor = os.open(output_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as output_file:
            os.fchmod(output_file.fileno(), 0o600)
            json.dump(persisted_zones, output_file, separators=(",", ":"), ensure_ascii=False)

        failed = zones.get("_failed", [])
        maps = {name: value for name, value in zones.items() if name != "_failed"}
        report("all.zones.maps_ok", len(maps))
        report("all.zones.maps_failed", len(failed))
        for map_name, summary in maps.items():
            safe_map_name = re.sub(r"[^a-z0-9_]+", "_", map_name.lower()).strip("_")
            max_distance = max((site["dist_m"] for site in summary["sites"]), default=0.0)
            report(f"all.zones.{safe_map_name}.plants", summary["plants"])
            report(f"all.zones.{safe_map_name}.max_dist_m", float(max_distance))
        return 0
    except Exception as exc:
        report_error(exc)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())