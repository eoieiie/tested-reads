"""Validate and export aggregated scouting data for the static web app."""

from __future__ import annotations

import json
import re
import shutil
from collections import Counter, defaultdict
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pipeline.callouts import to_minimap
from pipeline.holdout import evaluate
from pipeline.metrics import _position_at, player_cards
from pipeline.recommend import (
    _is_passing_item,
    attack_plan,
    attack_plan_t20_note,
    habit_item,
    today_top3,
    utility_to_clear,
    weak_spots,
    weak_spots_all_maps,
)
from pipeline.chronology import parse_scheduled_start
from pipeline.names import ability_name, map_name as display_map
from pipeline.team_names import display_team_names, team_id as team_identity
from pipeline.zones import spot_of, zone_of

_UUID = re.compile(r"(?i)\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b")
_LONG_NUMBER = re.compile(r"(?<!\d)\d{6,}(?!\d)")
_PUBLIC_TEXT_NUMBER = re.compile(r"(?<![\w])\d{4,}(?![\w])")
_PUBLIC_TEXT_KN = re.compile(r"(?<!\d)\d+/\d+(?!\d)")
_PUBLIC_TEXT_PERCENT = re.compile(r"(?<!\d)\d+(?:\.\d+)?%")
_PUBLIC_TEXT_YEAR = re.compile(r"(?<!\d)(?:1\d{3}|2\d{3})(?!\d)")
_PUBLIC_TEXT_TIME = re.compile(r"(?<!\d)\d{1,2}:\d{2}(?::\d{2})?(?!\d)")
_PUBLIC_TEXT_KEYS = {"headline", "stat", "detail", "plan", "line", "note"}


class ExportError(ValueError):
    """Raised when generated public data violates export safety or size limits."""


def slugify(value: str) -> str:
    """Return a lowercase ASCII slug, replacing non-ASCII and punctuation with dashes."""
    slug = re.sub(r"[^a-z0-9]+", "-", str(value).lower()).strip("-")
    return slug or "team"


def assign_slugs(values: list[tuple[str, str]]) -> dict[tuple[str, str], str]:
    """Assign deterministic collision-safe slugs to group/name pairs."""
    assigned: dict[tuple[str, str], str] = {}
    used: set[str] = set()
    for group, name in sorted(set(values)):
        base = slugify(name)
        slug = base
        suffix = 2
        while slug in used:
            slug = f"{base}-{suffix}"
            suffix += 1
        used.add(slug)
        assigned[(group, name)] = slug
    return assigned


def map_document(
    map_name: str,
    rounds: list[dict[str, Any]],
    zone_data: dict[str, Any],
    callout_data: dict[str, Any],
    grid: int = 160,
) -> dict[str, Any]:
    """Build a map's transformed markers and thresholded aggregate occupancy cells."""
    if grid < 1:
        raise ExportError("grid must be positive")
    transform = callout_data.get("transform")
    if not isinstance(transform, dict):
        raise ExportError("map callout transform is missing")
    counts: Counter[tuple[int, int]] = Counter()
    for row in rounds:
        if str(row.get("map", "")).lower() != map_name.lower():
            continue
        samples = row.get("samples", {})
        if not isinstance(samples, dict):
            continue
        for label in ("t15", "t30"):
            positions = samples.get(label, {})
            if not isinstance(positions, dict):
                continue
            for position in positions.values():
                if (
                    not isinstance(position, (list, tuple))
                    or len(position) < 2
                    or not isinstance(position[0], (int, float))
                    or not isinstance(position[1], (int, float))
                ):
                    continue
                u, v = to_minimap(callout_data, position[0], position[1])
                if not 0 <= u <= 1 or not 0 <= v <= 1:
                    continue
                cell = (min(grid - 1, int(u * grid)), min(grid - 1, int(v * grid)))
                counts[cell] += 1

    def marker(name: str, x: Any, y: Any) -> dict[str, Any] | None:
        """Return one normalized marker when its map coordinates are valid."""
        if not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
            return None
        u, v = to_minimap(callout_data, x, y)
        if not 0 <= u <= 1 or not 0 <= v <= 1:
            return None
        return {"name": name, "u": round(u, 6), "v": round(v, 6)}

    sites: list[dict[str, Any]] = []
    zones: list[dict[str, Any]] = []
    for site in zone_data.get("sites", []):
        if not isinstance(site, dict):
            continue
        item = marker(str(site.get("letter", "")), site.get("x"), site.get("y"))
        if item is not None:
            sites.append({"letter": item["name"], "u": item["u"], "v": item["v"]})
            zones.append({"name": f"Site {item['name']}", "u": item["u"], "v": item["v"]})

    callouts: list[dict[str, Any]] = []
    for callout in callout_data.get("callouts", []):
        if not isinstance(callout, dict):
            continue
        super_region = str(callout.get("super", "")).strip()
        region = str(callout.get("region", "")).strip()
        name = region if region.lower().startswith(super_region.lower()) else f"{super_region} {region}".strip()
        item = marker(name, callout.get("x"), callout.get("y"))
        if item is not None:
            callouts.append(item)
    callouts.sort(key=lambda item: (item["name"].casefold(), item["u"], item["v"]))
    return {
        "map": map_name,
        "grid": grid,
        "cells": [[i, j, count] for (i, j), count in sorted(counts.items()) if count >= 2],
        "sites": sorted(sites, key=lambda item: item["letter"]),
        "zones": sorted(zones, key=lambda item: item["name"]),
        "callouts": callouts,
    }


def validate_files(files: dict[str, bytes]) -> int:
    """Validate export size, identifier privacy, recommendation k/n, and public text."""
    total_size = sum(len(content) for content in files.values())
    if total_size >= 20 * 1024 * 1024:
        raise ExportError("export exceeds 20 MB")
    for filename, content in files.items():
        if len(content) > 300 * 1024:
            raise ExportError(f"export file exceeds 300 KB: {filename}")
        try:
            text = content.decode("utf-8")
            document = json.loads(text)
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ExportError(f"invalid JSON export: {filename}") from error
        if _UUID.search(text):
            raise ExportError(f"export contains a private identifier: {filename}")

        def check_identifiers(value: Any, key: str = "") -> None:
            """Reject long numeric values only when exported in identifier fields."""
            if isinstance(value, dict):
                for child_key, child in value.items():
                    check_identifiers(child, str(child_key).casefold())
            elif isinstance(value, list):
                for child in value:
                    check_identifiers(child, key)
            elif key.endswith("id") and (
                isinstance(value, int)
                and not isinstance(value, bool)
                and value >= 100_000
                or isinstance(value, str)
                and _LONG_NUMBER.fullmatch(value)
            ):
                raise ExportError(f"export contains a private identifier: {filename}")

        def check_lines(value: Any) -> None:
            """Require every recommendation line to include that item's own k/n."""
            if isinstance(value, dict):
                if "line" in value:
                    k, n, line = value.get("k"), value.get("n"), value.get("line")
                    if not isinstance(k, int) or not isinstance(n, int) or not isinstance(line, str):
                        raise ExportError(f"recommendation line is missing k/n: {filename}")
                    if f"{k}/{n}" not in line:
                        raise ExportError(f"recommendation line omits k/n: {filename}")
                for child in value.values():
                    check_lines(child)
            elif isinstance(value, list):
                for child in value:
                    check_lines(child)

        def check_public_text(value: Any, key: str = "") -> None:
            """Reject standalone long numbers from copy shown to users."""
            if isinstance(value, dict):
                for child_key, child in value.items():
                    check_public_text(child, str(child_key).casefold())
            elif isinstance(value, list):
                for child in value:
                    check_public_text(child, key)
            elif isinstance(value, str) and (
                key in _PUBLIC_TEXT_KEYS or "summary" in key or "summaries" in key
            ):
                allowed_spans = [
                    match.span()
                    for pattern in (
                        _PUBLIC_TEXT_KN,
                        _PUBLIC_TEXT_PERCENT,
                        _PUBLIC_TEXT_YEAR,
                        _PUBLIC_TEXT_TIME,
                    )
                    for match in pattern.finditer(value)
                ]
                for number in _PUBLIC_TEXT_NUMBER.finditer(value):
                    if not any(
                        start <= number.start() and number.end() <= end
                        for start, end in allowed_spans
                    ):
                        raise ExportError(f"export contains a long number in public text: {filename}")

        check_identifiers(document)
        check_lines(document)
        check_public_text(document)
    return total_size


def _player_cards(
    rounds: list[dict[str, Any]],
    zones: dict[str, dict[str, Any]],
    holdout: dict[str, Any],
    window: str,
    team_filter: str,
) -> list[dict[str, Any]]:
    """Return player-agent summaries and held k/n for one sample window."""
    cards = player_cards(rounds, zones, window=window)
    total_zones: defaultdict[tuple[str, str], Counter[str]] = defaultdict(Counter)
    team_zones: defaultdict[tuple[str, str, str], Counter[str]] = defaultdict(Counter)
    for row in rounds:
        map_name = str(row.get("map", "")).lower()
        zone_data = zones.get(map_name)
        players = row.get("players", {})
        if not isinstance(zone_data, dict) or not isinstance(players, dict):
            continue
        for player_id, player in players.items():
            if not isinstance(player, dict) or player.get("side") != "defender":
                continue
            team, agent = team_identity(player), str(player.get("agent") or "unknown").lower()
            if team is None:
                continue
            position = _position_at(row, str(player_id), window, int(window[1:]))
            if position is None:
                continue
            zone = zone_of(position, zone_data["sites"])
            total_zones[(map_name, agent)][zone] += 1
            team_zones[(team, map_name, agent)][zone] += 1

    held_cards = holdout.get("by_card", {})
    results: list[dict[str, Any]] = []
    for key, card in sorted(cards.items(), key=lambda entry: (entry[1]["team"], entry[1]["map"], entry[1]["name"], entry[1]["agent"])):
        team, map_name, player_id, agent = key
        if team != team_filter:
            continue
        league_counts = total_zones[(map_name, agent)] - team_zones[(team, map_name, agent)]
        league_n = sum(league_counts.values())
        league_rate = league_counts.get(card["top_zone"], 0) / league_n if league_n else 0.0
        held = held_cards.get(key, {}) if isinstance(held_cards, dict) else {}
        results.append(
            {
                "player": card["name"],
                "agent": agent,
                "window": window,
                "top_zone": card["top_zone"],
                "k": int(card["zones"].get(card["top_zone"], 0)),
                "n": card["n"],
                "share": round(card["share"], 6),
                "vs_league_pp": round((card["share"] - league_rate) * 100, 2),
                "held_k": int(held.get("test_hits", 0)),
                "held_n": int(held.get("test_n", 0)),
            }
        )
    return results


def _spot_marker(callout_data: dict[str, Any], spot_name: str | None) -> dict[str, Any] | None:
    """Return the normalized center of one named callout spot."""
    if not spot_name:
        return None
    callouts = callout_data.get("callouts", [])
    if not isinstance(callouts, list):
        return None
    for callout in callouts:
        if not isinstance(callout, dict):
            continue
        x, y = callout.get("x"), callout.get("y")
        if not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
            continue
        if spot_of((x, y), callout_data) != spot_name:
            continue
        u, v = to_minimap(callout_data, x, y)
        if 0 <= u <= 1 and 0 <= v <= 1:
            return {"u": round(u, 6), "v": round(v, 6), "name": spot_name}
    return None


def _map_layer(
    points: list[tuple[int | float, int | float]],
    callout_data: dict[str, Any],
    *,
    name: str = "",
    spot_name: str | None = None,
    site: str | None = None,
) -> dict[str, Any]:
    """Aggregate coordinates into the public 64-cell minimap layer schema."""
    grid = 64
    counts: Counter[tuple[int, int]] = Counter()
    for x, y in points:
        u, v = to_minimap(callout_data, x, y)
        if not 0 <= u <= 1 or not 0 <= v <= 1:
            continue
        counts[(min(grid - 1, int(u * grid)), min(grid - 1, int(v * grid)))] += 1
    return {
        "name": name,
        "grid": grid,
        "cells": [[i, j, count] for (i, j), count in sorted(counts.items())],
        "spot": _spot_marker(callout_data, spot_name),
        "site": site if site in {"A", "B", "C"} else None,
    }


def _item_layer(
    item: dict[str, Any],
    rounds: list[dict[str, Any]],
    zones: dict[str, dict[str, Any]],
    callout_data: dict[str, Any],
    team: str,
    map_name: str,
) -> dict[str, Any] | None:
    """Build a team-map item's aggregate position layer from its source rounds."""
    kind = item.get("kind")
    if kind == "weak_spot":
        return None
    map_name = map_name.lower()
    points: list[tuple[int | float, int | float]] = []
    for row in rounds:
        if str(row.get("map", "")).lower() != map_name:
            continue
        players = row.get("players", {})
        if not isinstance(players, dict):
            continue
        if kind == "attack_plan":
            positions: list[tuple[str, tuple[int | float, int | float]]] = []
            for player_id, player in players.items():
                if not isinstance(player, dict) or team_identity(player) != team or player.get("side") != "defender":
                    continue
                position = _position_at(row, str(player_id), "t40", 40)
                if position is not None:
                    positions.append((str(player_id), position))
            if not positions:
                continue
            counts = Counter(zone_of(position, zones[map_name]["sites"]) for _player, position in positions)
            light_site = min(counts, key=lambda value: (counts[value], value))
            if light_site == item.get("site"):
                points.extend(position for _player, position in positions)
        elif kind == "utility":
            casts = row.get("casts", [])
            if not isinstance(casts, list):
                continue
            for cast in casts:
                if (
                    not isinstance(cast, dict)
                    or cast.get("ability") != item.get("ability")
                    or not isinstance(cast.get("t"), (int, float))
                    or not 0 <= cast["t"] <= 20
                ):
                    continue
                player = players.get(str(cast.get("player", "")))
                x, y = cast.get("x"), cast.get("y")
                if (
                    isinstance(player, dict)
                    and team_identity(player) == team
                    and player.get("side") == "defender"
                    and str(player.get("name") or "Unknown player") == item.get("player")
                    and str(player.get("agent") or "unknown").lower() == item.get("agent")
                    and isinstance(x, (int, float))
                    and isinstance(y, (int, float))
                ):
                    points.append((x, y))
        elif kind == "habit":
            for player_id, player in players.items():
                if (
                    not isinstance(player, dict)
                    or team_identity(player) != team
                    or str(player.get("name") or "Unknown player") != item.get("player")
                    or str(player.get("agent") or "unknown").lower() != item.get("agent")
                ):
                    continue
                position = _position_at(row, str(player_id), "t15", 15)
                if position is not None:
                    points.append(position)
    spot = item.get("spot") if kind == "utility" else None
    site = item.get("site") if kind == "attack_plan" else None
    if kind == "habit":
        layer_name = str(
            item.get("headline")
            or item.get("title")
            or f"{item.get('player', 'Player')} holds {item.get('zone', 'a zone')} at 0:15"
        )
    elif kind == "attack_plan":
        layer_name = str(
            item.get("headline") or item.get("title") or f"Site {site or 'unknown'} light at 0:40"
        )
    else:
        layer_name = str(spot or item.get("headline") or item.get("title") or "")
    return _map_layer(points, callout_data, name=layer_name, spot_name=spot, site=site)


def _operator_layers(
    rounds: list[dict[str, Any]], team: str, map_name: str, callout_data: dict[str, Any]
) -> dict[str, dict[str, Any]]:
    """Aggregate Operator holder positions into early and late map layers."""
    early: list[tuple[int | float, int | float]] = []
    late: list[tuple[int | float, int | float]] = []
    for row in rounds:
        if str(row.get("map", "")).lower() != map_name.lower():
            continue
        players = row.get("players", {})
        if not isinstance(players, dict):
            continue
        holders = sorted(
            (
                str(player_id)
                for player_id, player in players.items()
                if isinstance(player, dict)
                and player.get("side") == "defender"
                and player.get("has_operator")
                and team_identity(player) == team
            )
        )
        if not holders:
            continue
        player_id = holders[0]
        early_position = _position_at(row, player_id, "t15", 15) or _position_at(
            row, player_id, "t10", 10
        )
        for position, target in (
            (early_position, early),
            (_position_at(row, player_id, "t30", 30), late),
        ):
            if position is not None:
                target.append(position)
    return {
        "0_20": _map_layer(early, callout_data, name="Operator holder positions"),
        "20_40": _map_layer(late, callout_data, name="Operator holder positions"),
    }


def _validation(
    metrics: dict[str, Any],
    candidates: dict[str, Any],
) -> dict[str, Any]:
    """Collect only the validated features and the explicitly unbuilt baselines."""
    candidate_values = candidates.get("candidates", candidates)
    result: dict[str, Any] = {}
    features: dict[str, dict[str, Any]] = {}
    passed: list[str] = []
    for feature in ("a20", "a40", "b", "bop", "c", "d", "e", "f"):
        values = candidate_values.get(feature, {})
        measured = {
            "model_rate": values.get("model_mae") if feature == "e" else values.get("model_rate"),
            "baseline_rate": values.get("base_mae") if feature == "e" else values.get("base_rate"),
            "difference_interval": [values.get("diff_lo"), values.get("diff_hi")],
            "n": int(values.get("n", 0) if feature == "e" else values.get("model_n", 0)),
        }
        features[feature] = measured
        lower, upper = measured["difference_interval"]
        if lower is not None and upper is not None and (upper < 0 if feature in {"e", "f"} else lower > 0):
            passed.append(feature)
        if feature in {"a40", "c", "f"}:
            result[feature] = measured
    strong = metrics.get("holdout", {}).get("strong", {})
    result["habits_strong"] = {
        "model_rate": strong.get("card"),
        "baseline_rate": strong.get("agent"),
        "difference_interval": [strong.get("diff_lo"), strong.get("diff_hi")],
        "n": int(strong.get("rounds", 0)),
        "passed": strong.get("diff_lo") is not None and strong.get("diff_lo", 0) > 0,
    }
    result["not_built"] = ["First-duel location", "Next-round buy", "Retake timing"]
    result["features"] = features
    result["passed"] = passed
    result["use_today_features"] = []
    result["measured"] = 8
    result["not_built_features"] = result["not_built"]
    return result


def _recommendation_summary(team: str, items: list[dict[str, Any]]) -> str:
    """Return the neutral team-map summary when no validated item passes."""
    if not any(
        item.get("passes") is True
        and item.get("validated") is True
        and item.get("descriptive") is not True
        and item.get("team_specific") is not False
        for item in items
    ):
        return f"{team} look like the league here."
    return ""


def _self_scout_copy(item: dict[str, Any]) -> tuple[str, str]:
    """Write second-person, effect-free text for a Cloud9 scouting item."""
    kind = item.get("kind")
    k, n = int(item.get("k", 0)), int(item.get("n", 0))
    league = round(100 * float(item.get("league_rate", 0.0)))
    if item.get("team_specific") is False:
        return (
            f"This pattern appeared in {k}/{n} rounds (league {league}%); it is also common in the league.",
            "Treat this as a league-wide observation, not a team-specific tell.",
        )
    if kind == "utility":
        ability = ability_name(str(item.get("ability", "utility")))
        spot = str(item.get("spot", "the same spot"))
        return (
            f"Your {ability} from {spot} by 0:20 shows up in {k}/{n} rounds "
            f"(league {league}%): opponents can plan for it.",
            "Consider varying this setup.",
        )
    if kind == "attack_plan":
        site = str(item.get("site", "unknown"))
        return (
            f"Your lighter site at 0:40 is {site} in {k}/{n} rounds (league {league}%).",
            "Review these rounds and vary your holds.",
        )
    if kind == "weak_spot":
        situation = str(item.get("title", "this situation")).lower()
        return (
            f"You won {k}/{n} rounds {situation} (league {league}%).",
            "Review these rounds and plan a different setup.",
        )
    if kind == "habit":
        zone = str(item.get("zone", "a zone"))
        return (
            f"You held {zone} in {k}/{n} rounds (league {league}%).",
            "Consider varying your setup.",
        )
    return (
        f"Your {str(item.get('title', 'pattern')).lower()} appears in {k}/{n} rounds (league {league}%).",
        "Review these rounds and consider varying your approach.",
    )


def _cloud9_series_opponents(
    grouped_rounds: dict[str, list[dict[str, Any]]],
    display_names: dict[str, dict[str, str]],
    series_info: dict[str, dict[str, Any]],
    team_slugs: dict[tuple[str, str], str],
) -> tuple[list[str], dict[str, list[tuple[datetime, str, str]]], dict[str, set[str]]]:
    """Return recent opponent slugs and Cloud9 series opponent records."""
    recent: list[tuple[datetime, str, str]] = []
    vct_series: dict[str, list[tuple[datetime, str, str]]] = defaultdict(list)
    cloud9_opponents_by_event: defaultdict[str, set[str]] = defaultdict(set)
    for group, rows in grouped_rounds.items():
        cloud_name = "Cloud9" if group == "vct" else "Cloud9 GC"
        series_teams: defaultdict[str, set[str]] = defaultdict(set)
        for row in rows:
            series_id = str(row.get("series_id", ""))
            series_teams[series_id].update(_defending_teams(row))
        for series_id, teams in series_teams.items():
            metadata = series_info.get(series_id, {})
            event = str(metadata.get("event", ""))
            start = parse_scheduled_start(metadata.get("scheduled_start"))
            if start is None or not any(display_names[group].get(team, team) == cloud_name for team in teams):
                continue
            if group == "vct" and not event.startswith("VCT"):
                continue
            if group == "gc" and not event.startswith("Game Changers"):
                continue
            opponents = sorted(
                team for team in teams if display_names[group].get(team, team) != cloud_name
            )
            for opponent in opponents:
                name = display_names[group].get(opponent, opponent)
                slug = team_slugs.get((f"{group}:{opponent}", name))
                if slug is None:
                    continue
                record = (start, series_id, slug)
                recent.append(record)
                if group == "vct":
                    vct_series[series_id].append((start, series_id, opponent))
                    if event.startswith("VCT Americas"):
                        cloud9_opponents_by_event["vct_americas"].add(opponent)
                elif event.startswith("Game Changers NA"):
                    cloud9_opponents_by_event["gc_na"].add(opponent)
    recent.sort(key=lambda item: (item[0], item[1]), reverse=True)
    opponents: list[str] = []
    for _start, _series, slug in recent:
        if slug not in opponents:
            opponents.append(slug)
    return opponents, vct_series, dict(cloud9_opponents_by_event)


def _coverage_stats(
    scope_by_map: dict[tuple[str, str, str], set[str]],
    team_maps: set[tuple[str, str, str]],
) -> dict[str, int | float]:
    """Count team-map coverage and filler stages for a selected subset."""
    total = len(team_maps)
    on_map = sum("on_map" in scope_by_map.get(key, set()) for key in team_maps)
    all_maps = sum("all_maps" in scope_by_map.get(key, set()) for key in team_maps)
    other_map = sum("other_map" in scope_by_map.get(key, set()) for key in team_maps)
    descriptive = sum("descriptive" in scope_by_map.get(key, set()) for key in team_maps)
    return {
        "team_maps": total,
        "on_map_validated": on_map,
        "on_map_share": on_map / total if total else 0.0,
        "all_maps_needed": all_maps,
        "other_map_needed": other_map,
        "descriptive_needed": descriptive,
    }


def _data_period(
    rows: list[dict[str, Any]], series_info: dict[str, dict[str, Any]]
) -> dict[str, str] | None:
    """Return the UTC date bounds of scheduled series contributing these rounds."""
    starts = sorted(
        start
        for series_id in {str(row.get("series_id", "")) for row in rows}
        if (start := parse_scheduled_start(series_info.get(series_id, {}).get("scheduled_start"))) is not None
    )
    if not starts:
        return None
    return {"start": starts[0].date().isoformat(), "end": starts[-1].date().isoformat()}


def _event_coverage(
    rows: list[dict[str, Any]], series_info: dict[str, dict[str, Any]]
) -> dict[str, Any]:
    """Return chronological distinct event names and scheduled dates for contributing rounds."""
    contributing: list[tuple[float, str, str]] = []
    for series_id in {str(row.get("series_id", "")) for row in rows}:
        metadata = series_info.get(series_id, {})
        event = str(metadata.get("event", "")).strip()
        if not event:
            continue
        start = parse_scheduled_start(metadata.get("scheduled_start"))
        contributing.append((start.timestamp() if start is not None else float("inf"), series_id, event))
    events: list[str] = []
    for _timestamp, _series_id, event in sorted(contributing):
        if event not in events:
            events.append(event)
    return {"events": events, "data_period": _data_period(rows, series_info)}


def _today_scopes(items: list[dict[str, Any]]) -> set[str]:
    """Return validated filler stages, keeping descriptive cards out of on-map coverage."""
    scopes: set[str] = set()
    for item in items:
        if item.get("descriptive") is True:
            scopes.add("descriptive")
        elif item.get("scope") in {"on_map", "all_maps", "other_map"}:
            scopes.add(str(item["scope"]))
    return scopes


def _prune_stale_exports(root: Path, files: dict[str, bytes]) -> None:
    """Remove stale team folders and map JSON files from the export root only."""
    parts = {name: Path(name).parts for name in files}
    team_slugs = {
        path_parts[1]
        for path_parts in parts.values()
        if len(path_parts) >= 3 and path_parts[0] == "teams"
    }
    map_files = {
        path_parts[1]
        for path_parts in parts.values()
        if len(path_parts) == 2 and path_parts[0] == "maps" and path_parts[1].endswith(".json")
    }

    teams_directory = root / "teams"
    if teams_directory.is_symlink():
        teams_directory.unlink()
    if teams_directory.is_dir():
        for team_directory in teams_directory.iterdir():
            if team_directory.name in team_slugs and not team_directory.is_symlink():
                continue
            if team_directory.is_symlink():
                team_directory.unlink()
            elif team_directory.is_dir():
                shutil.rmtree(team_directory)

    maps_directory = root / "maps"
    if maps_directory.is_symlink():
        maps_directory.unlink()
    if maps_directory.is_dir():
        for map_file in maps_directory.iterdir():
            if map_file.name.endswith(".json") and map_file.name not in map_files:
                if map_file.is_symlink() or map_file.is_file():
                    map_file.unlink()


def export_data(
    rounds: list[dict[str, Any]],
    zones: dict[str, dict[str, Any]],
    callouts: dict[str, dict[str, Any]],
    metrics: dict[str, dict[str, Any]],
    candidates: dict[str, dict[str, Any]],
    series_group: dict[str, str],
    series_info: dict[str, dict[str, Any]],
    output_directory: str | Path,
    generated_at: str | None = None,
    team_metadata_names: dict[str, str] | None = None,
    validation_data: dict[str, dict[str, Any]] | None = None,
) -> dict[str, int | float]:
    """Build and validate all static web JSON exports from aggregate inputs."""
    grouped_rounds = {
        group: [row for row in rounds if series_group.get(str(row.get("series_id", ""))) == group]
        for group in ("vct", "gc")
    }
    team_maps: defaultdict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for group, group_rounds in grouped_rounds.items():
        for row in group_rounds:
            map_name = str(row.get("map", "")).lower()
            for team, side in _defending_teams(row).items():
                if side == "defender":
                    team_maps[(group, team, map_name)].append(row)

    display_names = {
        group: display_team_names(group_rounds, team_metadata_names or {})
        for group, group_rounds in grouped_rounds.items()
    }
    slug_entries = [
        (f"{group}:{team}", display_names[group].get(team, team))
        for group, team, _map in team_maps
    ]
    team_slugs = assign_slugs(slug_entries)
    map_names = sorted({map_name for _group, _team, map_name in team_maps})
    map_slugs = assign_slugs([("map", name) for name in map_names])
    index_groups: dict[str, list[dict[str, Any]]] = {"vct": [], "gc": []}
    documents: dict[str, Any] = {}
    use_today_counts: dict[str, Counter[int]] = {"vct": Counter(), "gc": Counter()}
    scope_by_map: dict[tuple[str, str, str], set[str]] = {}
    validation_for_index: dict[str, dict[str, Any]] = {}
    generated = generated_at or datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    period_starts = sorted(
        start
        for series_id in {
            str(row.get("series_id", ""))
            for group_rounds in grouped_rounds.values()
            for row in group_rounds
        }
        if (
            start := parse_scheduled_start(
                series_info.get(series_id, {}).get("scheduled_start")
                or series_info.get(series_id, {}).get("date")
            )
        ) is not None
    )
    data_period = (
        {"start": period_starts[0].date().isoformat(), "end": period_starts[-1].date().isoformat()}
        if period_starts
        else None
    )
    event_coverage = {
        group: _event_coverage(grouped_rounds[group], series_info)
        for group in ("vct", "gc")
    }

    for group in ("vct", "gc"):
        group_metrics = metrics.get(group, {})
        group_candidates = candidates.get(group, {})
        group_rounds = grouped_rounds[group]
        group_validation = dict(
            (validation_data or {}).get(group) or _validation(group_metrics, group_candidates)
        )
        use_today_features = [
            feature
            for feature in ("a40", "c", "f")
            if feature in group_validation.get("use_today_features", [])
        ]
        group_validation["use_today_features"] = use_today_features
        validation_for_index[group] = group_validation
        passed_features = set(group_validation.get("passed", ()))
        habits_strong_passed = bool(
            group_validation.get("habits_strong", {}).get(
                "passed", group_metrics.get("holdout", {}).get("strong", {}).get("diff_lo") is not None
                and group_metrics.get("holdout", {}).get("strong", {}).get("diff_lo", 0) > 0
            )
        )
        holdouts = {
            window: evaluate(group_rounds, zones, window=window)
            for window in ("t15", "t30")
        }
        feature_validation = group_validation.get("features", {})
        recommendation_cache: dict[tuple[str, str], dict[str, list[dict[str, Any]]]] = {}
        all_maps_cache: dict[str, list[dict[str, Any]]] = {}
        group_team_maps = sorted(
            ((team, map_name) for current_group, team, map_name in team_maps if current_group == group),
            key=lambda pair: (pair[0].casefold(), pair[1]),
        )
        for team, map_name in group_team_maps:
            recommendation_rounds = [row for row in group_rounds if str(row.get("map", "")).lower() == map_name]
            callout_data = callouts.get(map_name)
            if callout_data is None:
                raise ExportError(f"missing callouts for map: {map_name}")
            attacks = attack_plan(
                recommendation_rounds,
                zones,
                team,
                map_name,
                series_info=series_info,
                validated="a40" in passed_features,
            )
            utility = utility_to_clear(
                recommendation_rounds,
                zones,
                callouts,
                team,
                map_name,
                series_info=series_info,
                validated="c" in passed_features,
            )
            weak = weak_spots(
                recommendation_rounds,
                team,
                map_name,
                series_info=series_info,
                validated="f" in passed_features,
                team_display_name=display_names[group].get(team, team),
            )
            for item in attacks + utility + weak:
                feature = item.get("feature")
                if feature in passed_features and feature in {"a40", "c", "f"}:
                    specificity = feature_validation.get(feature, {}).get("team_specific")
                    if isinstance(specificity, bool):
                        item["team_specific"] = specificity
                        if specificity is False:
                            item["descriptive"] = True
                            item["note"] = "Also common in the league"
                            item["plan"] = ""
                item["layer"] = _item_layer(item, recommendation_rounds, zones, callout_data, team, map_name)
                if display_names[group].get(team, team) in {"Cloud9", "Cloud9 GC"}:
                    item["self_headline"], item["self_plan"] = _self_scout_copy(item)
            recommendation_cache[(team, map_name)] = {
                "attacks": attacks,
                "utility": utility,
                "weak": weak,
            }
        for team in sorted({team for team, _map in group_team_maps}):
            maps = sorted({map_name for current_team, map_name in group_team_maps if current_team == team})
            all_map_weak = weak_spots_all_maps(
                group_rounds,
                team,
                maps,
                series_info=series_info,
                validated="f" in passed_features,
                team_display_name=display_names[group].get(team, team),
            )
            for item in all_map_weak:
                specificity = feature_validation.get("f", {}).get("team_specific")
                if "f" in passed_features and isinstance(specificity, bool):
                    item["team_specific"] = specificity
                    if specificity is False:
                        item["descriptive"] = True
                        item["note"] = "Also common in the league"
                        item["plan"] = ""
                if display_names[group].get(team, team) in {"Cloud9", "Cloud9 GC"}:
                    item["self_headline"], item["self_plan"] = _self_scout_copy(item)
            all_maps_cache[team] = all_map_weak

        for team, map_name in sorted(
            group_team_maps,
            key=lambda pair: (pair[0].casefold(), pair[1]),
        ):
            rows = team_maps[(group, team, map_name)]
            team_display = display_names[group].get(team, team)
            slug = team_slugs[(f"{group}:{team}", team_display)]
            def_rounds = len(rows)
            team_map_period = _data_period(rows, series_info)
            callout_data = callouts.get(map_name)
            if callout_data is None:
                raise ExportError(f"missing callouts for map: {map_name}")
            recommendation_rounds = [row for row in group_rounds if str(row.get("map", "")).lower() == map_name]
            cached = recommendation_cache[(team, map_name)]
            attacks = cached["attacks"]
            utility = cached["utility"]
            weak = cached["weak"]
            recommendations = attacks + utility + weak
            metric_record = group_metrics
            cards = _player_cards(recommendation_rounds, zones, holdouts["t15"], "t15", team)
            cards.extend(_player_cards(recommendation_rounds, zones, holdouts["t30"], "t30", team))
            habits = [
                item
                for item in metric_record.get("habits", [])
                if item.get("team") in {team, team_display} and str(item.get("map", "")).lower() == map_name
            ]
            habit_items = [
                habit_item({**habit, "team": team}, recommendation_rounds, zones, validated=habits_strong_passed)
                for habit in habits
            ]
            for item in habit_items:
                item["layer"] = _item_layer(item, recommendation_rounds, zones, callout_data, team, map_name)
                if team_display in {"Cloud9", "Cloud9 GC"}:
                    item["self_headline"], item["self_plan"] = _self_scout_copy(item)
            recommendations.extend(habit_items)
            operator = next(
                (
                    item
                    for item in metric_record.get("operator_presets", [])
                    if item.get("team") in {team, team_display} and str(item.get("map", "")).lower() == map_name
                ),
                {},
            )
            if operator:
                operator["layers"] = _operator_layers(recommendation_rounds, team, map_name, callout_data)
            slug_name = slug
            map_slug = map_slugs[("map", map_name)]
            other_map_items = [
                {
                    **deepcopy(item),
                    "scope": "other_map",
                    "map": display_map(other_map),
                    "layer": None,
                }
                for other_map in sorted({candidate_map for current_team, candidate_map in group_team_maps if current_team == team and candidate_map != map_name})
                for item in recommendation_cache[(team, other_map)]["attacks"]
                + recommendation_cache[(team, other_map)]["utility"]
                + recommendation_cache[(team, other_map)]["weak"]
                if _is_passing_item(item)
            ]
            other_map_items.sort(key=lambda item: (-float(item.get("score", 0.0)), -int(item.get("n", 0)), str(item.get("title", ""))))
            today_items = today_top3(
                recommendations,
                all_maps_items=deepcopy(all_maps_cache.get(team, [])),
                other_map_items=other_map_items[:2],
                use_today_features=set(use_today_features),
            )
            use_today_counts[group][len(today_items)] += 1
            if def_rounds and not today_items:
                today_items = [{
                    "feature": "notice",
                    "kind": "notice",
                    "title": "No supported pattern yet",
                    "headline": "No tendency met the current evidence thresholds",
                    "line": "This map has rounds, but no tendency met the current evidence thresholds (0/0).",
                    "detail": "This map has rounds, but no tendency met the current evidence thresholds.",
                    "stat": "Evidence threshold not met",
                    "passes": False,
                    "validated": False,
                    "use_today": True,
                    "k": 0,
                    "n": 0,
                    "rate": 0.0,
                    "league_k": 0,
                    "league_n": 0,
                    "league_rate": 0.0,
                    "score": 0.0,
                    "watch": [],
                }]
                if team_display in {"Cloud9", "Cloud9 GC"}:
                    today_items[0]["self_headline"] = (
                        "Your rounds on this map have not established a supported tendency."
                    )
                    today_items[0]["self_plan"] = (
                        "Keep reviewing rounds as more evidence becomes available."
                    )
            scope_by_map[(group, team, map_name)] = _today_scopes(today_items)
            documents[f"teams/{slug_name}/{map_slug}.json"] = {
                "team": team_display,
                "map": map_name,
                "group": group,
                "def_rounds": def_rounds,
                "data_period": team_map_period,
                "self_scout": team_display in {"Cloud9", "Cloud9 GC"},
                "today": today_items,
                "attack_plan_summary": _recommendation_summary(team_display, attacks),
                "attack_plan_t20_note": attack_plan_t20_note(recommendation_rounds, zones, team, map_name),
                "utility_summary": _recommendation_summary(team_display, utility),
                "weak_spots_summary": _recommendation_summary(team_display, weak),
                "attack_plan": attacks,
                "utility": utility,
                "weak_spots": weak,
                "habits": habits,
                "habit_items": habit_items,
                "players": cards,
                "operator": operator,
            }
            team_entry = next((entry for entry in index_groups[group] if entry["slug"] == slug), None)
            if team_entry is None:
                team_entry = {"team": team_display, "slug": slug, "maps": []}
                index_groups[group].append(team_entry)
            team_entry["maps"].append({"map": map_name, "def_rounds": def_rounds})

        for team in index_groups[group]:
            team["maps"].sort(key=lambda entry: entry["map"])
        index_groups[group].sort(key=lambda entry: entry["team"].casefold())

    cloud9_opponents, cloud9_vct_series, cloud9_opponents_by_event = _cloud9_series_opponents(
        grouped_rounds,
        display_names,
        series_info,
        team_slugs,
    )
    default_entry: dict[str, str] | None = None
    latest_vct_series = max(
        (record for records in cloud9_vct_series.values() for record in records),
        key=lambda record: (record[0], record[1]),
        default=None,
    )
    if latest_vct_series is not None:
        _start, latest_series_id, opponent = latest_vct_series
        map_rounds: list[tuple[str, int, bool]] = []
        for (group, team, map_name), rows in team_maps.items():
            if group != "vct" or team != opponent:
                continue
            rounds_in_latest = sum(str(row.get("series_id", "")) == latest_series_id for row in rows)
            if rounds_in_latest:
                has_on_map = "on_map" in scope_by_map.get((group, team, map_name), set())
                map_rounds.append((map_name, rounds_in_latest, has_on_map))
        if map_rounds:
            map_rounds.sort(key=lambda item: (-item[1], item[0]))
            selected_map = next((name for name, _count, on_map in map_rounds if on_map), map_rounds[0][0])
            display_name = display_names["vct"].get(opponent, opponent)
            default_entry = {
                "team": team_slugs[(f"vct:{opponent}", display_name)],
                "map": selected_map,
            }

    coverage: dict[str, dict[str, dict[str, int | float]]] = {}
    for group in ("vct", "gc"):
        all_team_maps = {key for key in team_maps if key[0] == group}
        opponents = cloud9_opponents_by_event.get("vct_americas" if group == "vct" else "gc_na", set())
        opponent_team_maps = {key for key in all_team_maps if key[1] in opponents}
        coverage[group] = {
            "all": _coverage_stats(scope_by_map, all_team_maps),
            "cloud9_opponents": _coverage_stats(scope_by_map, opponent_team_maps),
        }

    index = {
        "generated_at": generated,
        "data_period": data_period,
        "event_coverage": event_coverage,
        "groups": index_groups,
        "default": default_entry,
        "cloud9_opponents": cloud9_opponents,
        "coverage": coverage,
        "validation": validation_for_index,
        "use_today_features": {
            group: validation_for_index[group]["use_today_features"]
            for group in ("vct", "gc")
        },
        "method": [
            "Held-out latest match per team and map.",
            "League baseline uses only earlier matches.",
            "Intervals use a series-level cluster bootstrap.",
            "A card passes when its Wilson interval excludes the league rate and the pattern appears in at least two matches.",
        ],
    }
    documents["index.json"] = index

    all_rounds = [row for group_rounds in grouped_rounds.values() for row in group_rounds]
    for map_name in map_names:
        map_info = callouts.get(map_name)
        if map_info is None:
            raise ExportError(f"missing callouts for map: {map_name}")
        map_slug = map_slugs[("map", map_name)]
        documents[f"maps/{map_slug}.json"] = map_document(
            map_name,
            all_rounds,
            zones.get(map_name, {}),
            map_info,
        )

    files = {
        name: json.dumps(document, ensure_ascii=False, separators=(",", ":"), sort_keys=True, allow_nan=False).encode("utf-8")
        for name, document in documents.items()
    }
    total_size = validate_files(files)
    root = Path(output_directory).resolve()
    root.mkdir(parents=True, exist_ok=True)
    _prune_stale_exports(root, files)
    for name, content in files.items():
        destination = root / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.is_symlink():
            destination.unlink()
        destination.write_bytes(content)
    map_files = sum(name.startswith("maps/") for name in files)
    team_files = sum(name.startswith("teams/") for name in files)
    return {
        "files": len(files),
        "total_kb": round(total_size / 1024, 3),
        "teams": team_files,
        "maps": map_files,
        **{
            f"{group}_coverage_{subset}_{metric}": value
            for group in ("vct", "gc")
            for subset in ("all", "cloud9_opponents")
            for metric, value in coverage[group][subset].items()
        },
        **{
            f"{group}_use_today_{count}": use_today_counts[group][count]
            for group in ("vct", "gc")
            for count in range(4)
        },
    }


def _defending_teams(round_data: dict[str, Any]) -> dict[str, str]:
    """Return teams and their side from round players without exposing identifiers."""
    players = round_data.get("players", {})
    result: dict[str, str] = {}
    if isinstance(players, dict):
        for player in players.values():
            if isinstance(player, dict):
                identifier = team_identity(player)
                if identifier is not None:
                    result[identifier] = str(player.get("side", ""))
    return result