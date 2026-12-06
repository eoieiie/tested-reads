"""Load and transform VALORANT map callouts."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any
from urllib.request import urlopen

_MAPS_URL = "https://valorant-api.com/v1/maps"


def load_callouts(path: str | Path) -> dict[str, dict[str, Any]]:
    """Load maps with callouts into a normalized lower-case lookup."""
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    result: dict[str, dict[str, Any]] = {}
    for map_data in payload.get("data", []):
        if not isinstance(map_data, dict) or not isinstance(map_data.get("callouts"), list):
            continue
        display_name = map_data.get("displayName")
        if not isinstance(display_name, str) or not display_name:
            continue
        callouts = []
        for item in map_data["callouts"]:
            if not isinstance(item, dict):
                continue
            location = item.get("location")
            if not isinstance(location, dict):
                continue
            x, y = location.get("x"), location.get("y")
            if not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
                continue
            region = item.get("regionName")
            super_region = item.get("superRegionName")
            if not isinstance(region, str) or not isinstance(super_region, str):
                continue
            callouts.append({"x": x, "y": y, "super": super_region, "region": region})
        if not callouts:
            continue
        result[display_name.lower()] = {
            "callouts": callouts,
            "transform": {
                "xm": map_data["xMultiplier"],
                "ym": map_data["yMultiplier"],
                "xa": map_data["xScalarToAdd"],
                "ya": map_data["yScalarToAdd"],
            },
        }
    return result


def fetch_callouts(cache_path: str | Path) -> Path:
    """Download the public maps response once and cache it with private mode."""
    path = Path(cache_path)
    if path.is_file():
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    with urlopen(_MAPS_URL, timeout=30) as response:
        content = response.read()
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "wb") as output_file:
        os.fchmod(output_file.fileno(), 0o600)
        output_file.write(content)
    return path


def to_minimap(info: dict[str, Any], x: float, y: float) -> tuple[float, float]:
    """Transform in-game coordinates into the map's normalized minimap space."""
    transform = info["transform"]
    return (
        y * transform["xm"] + transform["xa"],
        x * transform["ym"] + transform["ya"],
    )