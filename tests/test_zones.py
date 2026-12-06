"""Tests for deterministic plant clustering and zone naming."""

from __future__ import annotations

import pytest

from pipeline.zones import (
    ZoneError,
    build_zones,
    kmeans,
    label_sites,
    site_count,
    spot_of,
    zone_of,
)


def _plants() -> list[tuple[int, int]]:
    return [(1_000, 1_000)] * 15 + [(9_000, 9_000)] * 15


def _site_info() -> dict[str, list[dict[str, int | str]]]:
    return {
        "callouts": [
            {"x": 1_000, "y": 1_000, "super": "A", "region": "A Site"},
            {"x": 9_000, "y": 9_000, "super": "B", "region": "B Site"},
        ]
    }


def test_site_count_and_kmeans_are_deterministic() -> None:
    assert site_count("haven") == 3
    assert site_count("Lotus") == 3
    assert site_count("ascent") == 2
    assert set(kmeans(_plants(), 2)) == {(1_000.0, 1_000.0), (9_000.0, 9_000.0)}
    assert kmeans(_plants(), 2) == kmeans(list(reversed(_plants())), 2)


def test_label_sites_returns_unique_sorted_letters() -> None:
    sites = label_sites(_plants(), _site_info(), 2)

    assert [site["letter"] for site in sites] == ["A", "B"]
    assert [(site["x"], site["y"], site["dist_m"]) for site in sites] == [
        (1_000.0, 1_000.0, 0.0),
        (9_000.0, 9_000.0, 0.0),
    ]


def test_label_sites_rejects_too_few_plants_far_centres_and_repeated_letters() -> None:
    with pytest.raises(ZoneError):
        label_sites(_plants()[:29], _site_info(), 2)

    far_info = {
        "callouts": [
            {"x": 1_000, "y": 1_000, "super": "A", "region": "A Site"},
            {"x": 12_000, "y": 12_000, "super": "B", "region": "B Site"},
        ]
    }
    with pytest.raises(ZoneError):
        label_sites(_plants(), far_info, 2)

    repeated_info = {
        "callouts": [
            {"x": 1_000, "y": 1_000, "super": "A", "region": "A Site"},
            {"x": 9_000, "y": 9_000, "super": "A", "region": "A Site"},
        ]
    }
    with pytest.raises(ZoneError):
        label_sites(_plants(), repeated_info, 2)


def test_zone_of_returns_midpoint_band_and_nearest_letter() -> None:
    sites = [
        {"letter": "A", "x": 0, "y": 0},
        {"letter": "B", "x": 1_000, "y": 0},
    ]

    assert zone_of((500, 0), sites) == "Mid (A–B)"
    assert zone_of((100, 0), sites) == "A"


def test_spot_of_formats_super_region_names() -> None:
    assert spot_of((0, 0), {"callouts": [{"x": 0, "y": 0, "super": "A", "region": "A Site"}]}) == "A Site"
    assert spot_of((0, 0), {"callouts": [{"x": 0, "y": 0, "super": "B", "region": "Main"}]}) == "B Main"
    assert spot_of((0, 0), {"callouts": [{"x": 0, "y": 0, "super": "Mid", "region": "Hall"}]}) == "Mid Hall"
    assert spot_of((0, 0), {"callouts": [{"x": 0, "y": 0, "super": "Attacker Side", "region": "Spawn"}]}) == "Attacker Spawn"
    assert spot_of((0, 0), {"callouts": [{"x": 0, "y": 0, "super": "Defender Side", "region": "Defender Spawn"}]}) == "Defender Spawn"


def test_build_zones_keeps_successes_and_lists_failed_maps() -> None:
    rounds = [
        {"map": "fakemapa", "plant": list(point)} for point in _plants()
    ] + [{"map": "fakemapb", "plant": None}]

    result = build_zones(rounds, {"fakemapa": _site_info()})

    assert result["fakemapa"]["k"] == 2
    assert result["fakemapa"]["plants"] == 30
    assert [site["letter"] for site in result["fakemapa"]["sites"]] == ["A", "B"]
    assert result["fakemapa"]["callouts"] == _site_info()["callouts"]
    assert result["_failed"] == ["fakemapb"]