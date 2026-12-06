"""Infer site clusters and readable zones from extracted rounds."""

from __future__ import annotations

import math
from collections import defaultdict
from typing import Any

THREE_SITE_MAPS = {"haven", "lotus"}


class ZoneError(ValueError):
    """Raised when a map cannot be assigned reliable site labels."""


def site_count(map_name: str) -> int:
    """Return the expected number of bomb sites for a map."""
    return 3 if map_name.lower() in THREE_SITE_MAPS else 2


def kmeans(
    points: list[tuple[int | float, int | float]],
    k: int,
    iters: int = 40,
) -> list[tuple[float, float]]:
    """Cluster sorted points deterministically using farthest-first seeding."""
    if k < 1 or iters < 1 or len(points) < k:
        raise ValueError("k and iterations must be positive and points must cover k")
    ordered = sorted((float(x), float(y)) for x, y in points)
    if len(set(ordered)) < k:
        raise ValueError("not enough distinct points for k centres")
    centres = [ordered[len(ordered) // 2]]
    while len(centres) < k:
        farthest = max(
            (point for point in ordered if point not in centres),
            key=lambda point: min(
                (point[0] - centre[0]) ** 2 + (point[1] - centre[1]) ** 2
                for centre in centres
            ),
        )
        centres.append(farthest)
    for _ in range(iters):
        groups: list[list[tuple[float, float]]] = [[] for _ in centres]
        for point in ordered:
            nearest = min(
                range(len(centres)),
                key=lambda index: (point[0] - centres[index][0]) ** 2
                + (point[1] - centres[index][1]) ** 2,
            )
            groups[nearest].append(point)
        updated = [
            (
                sum(point[0] for point in group) / len(group),
                sum(point[1] for point in group) / len(group),
            )
            if group
            else centres[index]
            for index, group in enumerate(groups)
        ]
        if updated == centres:
            break
        centres = updated
    return centres


def label_sites(
    plants: list[tuple[int | float, int | float]],
    info: dict[str, Any],
    k: int,
) -> list[dict[str, Any]]:
    """Cluster at least thirty plant positions and label their centres."""
    if len(plants) < 30:
        raise ZoneError("at least 30 plants are required")
    try:
        centres = kmeans(plants, k)
    except ValueError as exc:
        raise ZoneError("plants cannot be clustered") from exc
    callouts = [
        callout
        for callout in info.get("callouts", [])
        if str(callout.get("super", "")).upper() in {"A", "B", "C"}
        and "site" in str(callout.get("region", "")).lower()
    ]
    sites: list[dict[str, Any]] = []
    for centre in centres:
        nearest = min(
            callouts,
            key=lambda callout: (centre[0] - callout["x"]) ** 2
            + (centre[1] - callout["y"]) ** 2,
            default=None,
        )
        if nearest is None:
            raise ZoneError("no site callouts are available")
        distance = math.hypot(centre[0] - nearest["x"], centre[1] - nearest["y"])
        if distance > 2500:
            raise ZoneError("site centre is too far from a callout")
        sites.append(
            {
                "letter": str(nearest["super"]).upper(),
                "x": centre[0],
                "y": centre[1],
                "dist_m": round(distance / 100, 2),
            }
        )
    letters = [site["letter"] for site in sites]
    if len(set(letters)) != len(letters):
        raise ZoneError("site labels are repeated")
    return sorted(sites, key=lambda site: site["letter"])


def zone_of(xy: tuple[int | float, int | float], sites: list[dict[str, Any]]) -> str:
    """Name the nearest site, or the boundary band between two sites."""
    nearest = sorted(
        (
            math.hypot(xy[0] - site["x"], xy[1] - site["y"]),
            str(site["letter"]),
        )
        for site in sites
    )
    if not nearest:
        raise ValueError("at least one site is required")
    if len(nearest) == 1:
        return nearest[0][1]
    first_distance, first_letter = nearest[0]
    second_distance, second_letter = nearest[1]
    ratio = math.sqrt(first_distance / second_distance) if second_distance else 1.0
    if ratio > 0.8:
        return f"Mid ({'–'.join(sorted((first_letter, second_letter)))})"
    return first_letter


def spot_of(xy: tuple[int | float, int | float], info: dict[str, Any]) -> str:
    """Return the closest API callout with a readable side prefix."""
    callout = min(
        info.get("callouts", []),
        key=lambda item: (xy[0] - item["x"]) ** 2 + (xy[1] - item["y"]) ** 2,
        default=None,
    )
    if callout is None:
        raise ValueError("at least one callout is required")
    region = str(callout["region"]).strip()
    super_region = str(callout["super"]).strip()
    if region.lower().startswith(super_region.lower()):
        return region
    special_prefixes = {"mid": "Mid", "attacker side": "Attacker", "defender side": "Defender"}
    prefix = special_prefixes.get(super_region.lower())
    if prefix is not None:
        return region if prefix.lower() in region.lower() else f"{prefix} {region}"
    return f"{super_region} {region}"


def build_zones(
    rounds: list[dict[str, Any]],
    callouts: dict[str, dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """Build validated site-centre summaries grouped by lower-case map name."""
    grouped: defaultdict[str, list[tuple[int | float, int | float]]] = defaultdict(list)
    for round_data in rounds:
        map_value = round_data.get("map")
        plant = round_data.get("plant")
        if not isinstance(map_value, str) or not map_value:
            continue
        if (
            isinstance(plant, (list, tuple))
            and len(plant) >= 2
            and isinstance(plant[0], (int, float))
            and isinstance(plant[1], (int, float))
        ):
            grouped[map_value.lower()].append((plant[0], plant[1]))
        else:
            grouped[map_value.lower()]

    result: dict[str, dict[str, Any]] = {}
    failed: list[str] = []
    for map_name, plants in sorted(grouped.items()):
        try:
            info = callouts.get(map_name)
            if info is None:
                raise ZoneError("map has no callout information")
            sites = label_sites(plants, info, site_count(map_name))
            result[map_name] = {
                "k": site_count(map_name),
                "sites": sites,
                "plants": len(plants),
                "callouts": [
                    {
                        "x": callout["x"],
                        "y": callout["y"],
                        "super": callout["super"],
                        "region": callout["region"],
                    }
                    for callout in info.get("callouts", [])
                    if all(key in callout for key in ("x", "y", "super", "region"))
                ],
            }
        except ZoneError:
            failed.append(map_name)
    result["_failed"] = failed
    return result