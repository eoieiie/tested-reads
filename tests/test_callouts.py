"""Tests for fake public-map callout responses."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from pipeline.callouts import load_callouts, to_minimap


def _write_fake_maps(path: Path) -> None:
    payload = {
        "data": [
            {
                "displayName": "Fake Map",
                "callouts": [
                    {
                        "regionName": "A Site",
                        "superRegionName": "A",
                        "location": {"x": 1_000, "y": 2_000},
                    }
                ],
                "xMultiplier": 0.1,
                "yMultiplier": 0.2,
                "xScalarToAdd": 0.3,
                "yScalarToAdd": 0.4,
            },
            {
                "displayName": "No Calls",
                "callouts": None,
                "xMultiplier": 1,
                "yMultiplier": 1,
                "xScalarToAdd": 0,
                "yScalarToAdd": 0,
            },
        ]
    }
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_load_callouts_normalizes_maps_and_skips_missing_callouts(tmp_path: Path) -> None:
    source = tmp_path / "fake-maps.json"
    _write_fake_maps(source)

    result = load_callouts(source)

    assert set(result) == {"fake map"}
    assert result["fake map"]["callouts"] == [
        {"x": 1_000, "y": 2_000, "super": "A", "region": "A Site"}
    ]
    assert result["fake map"]["transform"] == {
        "xm": 0.1,
        "ym": 0.2,
        "xa": 0.3,
        "ya": 0.4,
    }


def test_to_minimap_applies_api_axis_transform() -> None:
    info = {"transform": {"xm": 0.5, "ym": 0.25, "xa": 0.1, "ya": 0.2}}

    assert to_minimap(info, 0.4, 0.6) == pytest.approx((0.4, 0.3))