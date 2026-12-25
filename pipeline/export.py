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
from pipeline.candidates import _plant_site, _team_sides, utility_cast_in_window
from pipeline.candidates2 import _buy_types
from pipeline.holdout import evaluate
from pipeline.history import DEFAULT_HISTORY, history_for_group, team_map_history_rounds
from pipeline.metrics import _position_at, player_cards
from pipeline.recommend import (
    _ABILITY_FAMILIES,
    _movement_counts,
    _watch_context,
    habit_item,
    stands_out,
)
from pipeline.selection import _distinguish_utility_plans, build_reads, select_today
from pipeline.situations import after_timeout, compositions, league_cells, map_pool, round_cells, veto_counts
from pipeline.roster import attack_lanes, deduplicate_habits, habit_timelines, roster_context, roster_history
from pipeline.chronology import parse_scheduled_start
from pipeline.names import ability_name, agent_name, map_name as display_map
from pipeline.team_names import display_team_names, team_id as team_identity
from pipeline.zones import spot_of, zone_of

_UUID = re.compile(r"(?i)\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b")
_LONG_NUMBER = re.compile(r"(?<!\d)\d{6,}(?!\d)")
_PUBLIC_TEXT_NUMBER = re.compile(r"(?<![\w])\d{4,}(?![\w])")
_PUBLIC_TEXT_KN = re.compile(r"(?<!\d)\d+/\d+(?!\d)")
_PUBLIC_TEXT_PERCENT = re.compile(r"(?<!\d)\d+(?:\.\d+)?%")
_PUBLIC_TEXT_YEAR = re.compile(r"(?<!\d)(?:1\d{3}|2\d{3})(?!\d)")
_PUBLIC_TEXT_TIME = re.compile(r"(?<!\d)\d{1,2}:\d{2}(?::\d{2})?(?!\d)")
_PUBLIC_TEXT_KEYS = {"headline", "stat", "detail", "plan", "action", "line", "note"}


class ExportError(ValueError):
    """Raised when generated public data violates export safety or size limits."""


def _movement_at_reference(
    buckets: dict[datetime | None, Counter[tuple[str, str]]],
    reference: datetime | None,
    historical: bool,
) -> Counter[tuple[str, str]]:
    """Combine league movement counts, strictly before a historical reference."""
    result: Counter[tuple[str, str]] = Counter()
    for start, counts in buckets.items():
        if not historical or (reference is not None and start is not None and start < reference):
            result.update(counts)
    return result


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
                    if not re.search(rf"(?<!\d)(?:{k}/{n}|{k} of the {n})(?!\d)", line):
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
                "league_rate": round(league_rate, 6),
                "league_n": league_n,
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
    if kind in {"weak_spot", "execution"}:
        return None
    map_name = map_name.lower()
    buy_types = _buy_types(rounds) if kind == "buy_site" else {}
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
        elif kind in {"utility", "pistol_utility"}:
            casts = row.get("casts", [])
            if not isinstance(casts, list):
                continue
            for cast in casts:
                if (
                    not isinstance(cast, dict)
                    or cast.get("ability") != item.get("ability")
                    or not utility_cast_in_window(cast.get("t"))
                    or (kind == "pistol_utility" and row.get("round_number") not in {1, 13})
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
                    or player.get("side") != "defender"
                    or str(player.get("name") or "Unknown player") != item.get("player")
                    or str(player.get("agent") or "unknown").lower() != item.get("agent")
                ):
                    continue
                position = _position_at(row, str(player_id), "t15", 15)
                if position is not None:
                    points.append(position)
        elif kind in {"pistol_attack", "pistol_defence", "buy_site"}:
            site = str(item.get("site", ""))
            if kind.startswith("pistol_") and row.get("round_number") not in {1, 13}:
                continue
            sides = {
                team_identity(player): player.get("side")
                for player in players.values()
                if isinstance(player, dict)
            }
            if kind in {"pistol_attack", "buy_site"} and sides.get(team) != "attacker":
                continue
            if kind == "buy_site":
                number = row.get("round_number")
                game = (
                    str(row.get("series_id", "")),
                    str(row.get("game_id", row.get("game_index", ""))),
                )
                if buy_types.get(team, {}).get((*game, number)) != item.get("buy_class"):
                    continue
            if kind == "pistol_defence":
                for player_id, player in players.items():
                    if (
                        not isinstance(player, dict)
                        or team_identity(player) != team
                        or player.get("side") != "defender"
                    ):
                        continue
                    position = _position_at(row, str(player_id), "t20", 20)
                    if position is not None and zone_of(position, zones[map_name]["sites"]) == site:
                        points.append(position)
            else:
                if _plant_site(row.get("plant"), zones[map_name]["sites"]) == site:
                    plant = row.get("plant")
                    if isinstance(plant, (list, tuple)) and len(plant) >= 2:
                        points.append((plant[0], plant[1]))
        elif kind == "postplant":
            plant_site = _plant_site(row.get("plant"), zones[map_name]["sites"])
            if plant_site != item.get("site"):
                continue
            plant_t = row.get("plant_t", 0)
            if not isinstance(plant_t, (int, float)):
                continue
            for player_id, player in players.items():
                if (
                    not isinstance(player, dict)
                    or team_identity(player) != team
                    or player.get("side") != "attacker"
                    or str(player.get("name") or "Unknown player") != item.get("player")
                    or str(player.get("agent") or "unknown").lower() != item.get("agent")
                ):
                    continue
                position = _position_at(row, str(player_id), "p10", plant_t + 10)
                if position is not None and spot_of(position, callout_data) == item.get("spot"):
                    points.append(position)
    spot = item.get("spot") if kind in {"utility", "pistol_utility", "postplant"} else None
    site = item.get("site") if kind in {"attack_plan", "pistol_attack", "pistol_defence", "buy_site", "postplant"} else None
    if kind == "habit":
        layer_name = str(
            item.get("headline")
            or item.get("title")
            or f"{item.get('player', 'Player')} holds {item.get('zone', 'a zone')} 15 s after barriers drop"
        )
    elif kind == "attack_plan":
        layer_name = str(
            item.get("headline") or item.get("title") or f"Site {site or 'unknown'} light 40 s after barriers drop"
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
    for feature in (
        "a20", "a40", "b", "bop", "c", "d", "e", "f",
        "p_att", "p_def", "p_util", "s", "q", "x",
    ):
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
    result["measured"] = 14
    result["not_built_features"] = result["not_built"]
    return result


def _self_scout_copy(item: dict[str, Any]) -> tuple[str, str]:
    """Write second-person, effect-free text for a Cloud9 scouting item."""
    kind = item.get("kind")
    k, n = int(item.get("k", 0)), int(item.get("n", 0))
    league = round(100 * float(item.get("league_rate", 0.0)))
    if kind == "utility":
        ability_key = str(item.get("ability", "utility"))
        ability = ability_name(ability_key)
        agent = agent_name(str(item.get("agent", "unknown")))
        map_label = display_map(str(item.get("map", "unknown")))
        spot = str(item.get("spot", "the same spot"))
        family = _ABILITY_FAMILIES.get(ability_key.lower(), "other")
        action = {
            "placed": "vary where you cast it from and protect the approach",
            "recon": "vary your scan timing and the line you use",
            "smoke": "vary your smoke timing and the lane you cover",
            "contact": "vary your timing instead of repeating it on contact",
            "other": "vary your timing and position",
        }[family]
        if ability_key.lower() in _EFFECT_RESPONSES:
            action = "vary your timing and the line you use"
        return (
            f"Your {ability} was cast from {spot} in {k} of the {n} defence rounds where you used it before or within 20 s after barriers drop "
            f"(league {agent} on {map_label}: {league}%).",
            f"When you cast {ability} from {spot}, {action}.",
        )
    if kind == "attack_plan":
        site = str(item.get("site", "unknown"))
        return (
            f"Your lighter site 40 s after barriers drop was {site} in {k} of {n} defence rounds with position samples (league {league}%).",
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
            f"You held {zone} 15 s after barriers drop in {k} of {n} defence rounds with your position sampled (league {league}%).",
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
        cloud_ids = sorted(team for team, name in display_names[group].items() if name == cloud_name)
        cloud_team = cloud_ids[0] if cloud_ids else None
        series_teams: defaultdict[str, set[str]] = defaultdict(set)
        for row in rows:
            series_id = str(row.get("series_id", ""))
            series_teams[series_id].update(_defending_teams(row))
        for series_id, teams in series_teams.items():
            metadata = series_info.get(series_id, {})
            event = str(metadata.get("event", ""))
            start = parse_scheduled_start(metadata.get("scheduled_start"))
            if start is None or cloud_team not in teams:
                continue
            if group == "vct" and not event.startswith("VCT"):
                continue
            if group == "gc" and not event.startswith("Game Changers"):
                continue
            opponents = sorted(
                team for team in teams if team != cloud_team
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
    today_counts_by_map: dict[tuple[str, str, str], int],
    hidden_tabs_by_map: dict[tuple[str, str, str], set[str]],
    feature_counts_by_map: dict[tuple[str, str, str], Counter[str]],
    team_maps: set[tuple[str, str, str]],
) -> dict[str, int]:
    """Count Use today cards, visible tabs, and card features for a team-map subset."""
    result = {f"use_today_{count}": 0 for count in range(4)}
    result.update({f"hidden_tab_{tab}": 0 for tab in ("attack_plan", "utility", "weak_spots", "habits")})
    result.update({
        f"cards_per_feature_{feature}": 0
        for feature in ("a40", "c", "f", "p_att", "p_def", "p_util", "s", "q", "x")
    })
    result["team_maps"] = len(team_maps)
    for key in team_maps:
        result[f"use_today_{min(3, max(0, today_counts_by_map.get(key, 0)))}"] += 1
        for tab in hidden_tabs_by_map.get(key, set()):
            result[f"hidden_tab_{tab}"] += 1
        for feature, count in feature_counts_by_map.get(key, Counter()).items():
            metric = f"cards_per_feature_{feature}"
            result[metric] = result.get(metric, 0) + count
    return result


def _data_period(
    rows: list[dict[str, Any]], series_info: dict[str, dict[str, Any]]
) -> dict[str, str] | None:
    """Return the UTC date bounds of scheduled series contributing these rounds."""
    starts = sorted(
        start
        for series_id in {str(row.get("series_id", "")) for row in rows}
        if (
            start := parse_scheduled_start(
                series_info.get(series_id, {}).get("scheduled_start")
                or series_info.get(series_id, {}).get("date")
            )
        ) is not None
    )
    if not starts:
        return None
    return {"start": starts[0].date().isoformat(), "end": starts[-1].date().isoformat()}


def _event_coverage(
    rows: list[dict[str, Any]], series_info: dict[str, dict[str, Any]]
) -> dict[str, Any]:
    """Return event names and aggregate series, round, and date coverage."""
    series_ids = {str(row.get("series_id", "")) for row in rows if row.get("series_id")}
    contributing: list[tuple[float, str, str]] = []
    dates: list[datetime] = []
    for series_id in series_ids:
        metadata = series_info.get(series_id, {})
        event = str(metadata.get("event", "")).strip()
        start = parse_scheduled_start(metadata.get("scheduled_start") or metadata.get("date"))
        if start is not None:
            dates.append(start)
        if event:
            contributing.append((start.timestamp() if start is not None else float("inf"), series_id, event))
    events: list[str] = []
    for _timestamp, _series_id, event in sorted(contributing):
        if event not in events:
            events.append(event)
    return {
        "events": events,
        "series": len(series_ids),
        "rounds": len(rows),
        "first_match_date": min(dates).date().isoformat() if dates else None,
        "last_match_date": max(dates).date().isoformat() if dates else None,
    }


# The card rules write one response for every scouting ability. These two do not reveal anyone, so the card names their effect.
_REVEAL_RESPONSE = "hold the first peek until the reveal ends."
_EFFECT_RESPONSES = {
    "zero-point": "shoot the blade or back out of its range, then push once the suppression ends.",
    "prowler": "shoot the Prowler before it reaches you, or hold the first peek until the nearsight ends.",
}


def name_ability_effect(item: dict[str, Any]) -> dict[str, Any]:
    """Word the response to ZERO/POINT and Prowler by what the ability does; counts and rounds stay as they are."""
    response = _EFFECT_RESPONSES.get(str(item.get("ability", "")).lower())
    if response is None:
        return item
    changed = dict(item)
    if isinstance(item.get("plan"), str):
        changed["plan"] = item["plan"].replace(_REVEAL_RESPONSE, response)
    if item.get("action") == _REVEAL_RESPONSE[0].upper() + _REVEAL_RESPONSE[1:]:
        changed["action"] = response[0].upper() + response[1:]
    return changed


# A round with equal counts goes to the earlier letter, so only the last site on a map is always strictly the lightest.
_TIE_LINE = re.compile(r"^(On (?:.+?, site A|(?:Haven|Lotus), site B) had the fewest defenders) ")


def describe_light_site(item: dict[str, Any]) -> dict[str, Any]:
    """Word a light-site card as it was counted: name ties, and call a site their lighter one only above half the rounds."""
    if item.get("kind") != "attack_plan":
        return item
    changed = {
        key: _TIE_LINE.sub(r"\1, alone or tied, ", value) if key in {"line", "detail"} and isinstance(value, str) else value
        for key, value in item.items()
    }
    if 2 * int(item.get("k", 0)) <= int(item.get("n", 0)):
        changed["plan"] = (
            f"On a late hit, look at site {item.get('site')}: 40 s after barriers drop they left it lightest more often than the league does."
        )
    return changed


def _public_recommendation(item: dict[str, Any]) -> dict[str, Any] | None:
    """Return a sanitized public item only when it is a measured standout."""
    if not stands_out(item):
        return None

    removed_keys = {
        "descriptive",
        "team_specific",
        "note",
        "passes",
        "validated",
        "baseline",
        "wilson",
        "attack_plan_t20_note",
        "validation",
        "placebo",
        "team_specific_check",
        "measured",
        "not_built",
        "passed",
        "matches_total",
    }

    def sanitize(value: Any) -> Any:
        """Remove internal validation metadata recursively from public items."""
        if isinstance(value, dict):
            return {
                key: sanitize(child)
                for key, child in value.items()
                if key.casefold() not in removed_keys
                and key.casefold() not in {"summary", "summaries"}
                and not key.casefold().endswith("_summary")
            }
        if isinstance(value, list):
            return [sanitize(child) for child in value]
        return value

    public_item = describe_light_site(name_ability_effect(sanitize(deepcopy(item))))
    window = _recommendation_window(item)
    if window is not None:
        public_item["window"] = window
    return public_item


def _eligible_public_recommendation(item: dict[str, Any]) -> dict[str, Any] | None:
    """Export only recommendations that passed their full selection procedure."""
    if item.get("passes") is not True:
        return None
    return _public_recommendation(item)


def _recommendation_window(item: dict[str, Any]) -> str | None:
    """Return the supported time window named in a recommendation headline or title."""
    for text in (item.get("headline"), item.get("title")):
        match = re.search(r"(?<![\d:])0:(\d{2})(?!\d)", str(text or ""))
        if match is None:
            match = re.search(r"\b(\d{1,2})\s+s\b", str(text or ""))
        if match is None:
            continue
        seconds = int(match.group(1))
        if seconds <= 20:
            return "0-20"
        if seconds <= 40:
            return "20-40"
    return None


def _without_match_totals(value: Any) -> Any:
    """Remove internal match denominators and team identifiers recursively."""
    if isinstance(value, dict):
        return {
            key: _without_match_totals(child)
            for key, child in value.items()
            if str(key).casefold() not in {"matches_total", "team_id"}
        }
    if isinstance(value, list):
        return [_without_match_totals(child) for child in value]
    return value


def _utility_headline(validation: dict[str, Any]) -> dict[str, Any]:
    """Copy the utility held-out rate, league rate, difference, interval, and n."""
    utility = validation.get("features", {}).get("c", {})
    model_rate = utility.get("model_rate")
    league_rate = utility.get("baseline_rate")
    difference = (
        round(model_rate - league_rate, 6)
        if isinstance(model_rate, (int, float)) and isinstance(league_rate, (int, float))
        else None
    )
    return {
        "model_rate": model_rate,
        "league_rate": league_rate,
        "difference": difference,
        "difference_interval": utility.get("difference_interval", [None, None]),
        "n": int(utility.get("n", 0) or 0),
    }


def _today_scopes(items: list[dict[str, Any]]) -> set[str]:
    """Return the scopes represented by the selected Use today items."""
    scopes: set[str] = set()
    for item in items:
        if item.get("scope") in {"on_map", "other_map"}:
            scopes.add(str(item["scope"]))
    return scopes


def _choose_default_team_map(
    candidates: list[tuple[str, str, str, int, list[dict[str, Any]]]],
) -> dict[str, str] | None:
    """Choose by on-map card count, counted uses, distinct players, and names."""
    if not candidates:
        return None
    _, slug, map_name, _, _ = min(
        candidates,
        key=lambda item: (
            -sum(card.get("scope") != "other_map" for card in item[4]),
            -sum(int(card.get("n", 0) or 0) for card in item[4] if card.get("scope") != "other_map"),
            -len({str(card["player"]).strip().casefold() for card in item[4]
                  if card.get("scope") != "other_map" and card.get("player")
                  and str(card["player"]).strip().casefold() not in {"", "unknown player"}}),
            item[0].casefold(), item[2].casefold(), item[1],
        ),
    )
    return {"team": slug, "map": map_name}


def _prune_stale_exports(root: Path, files: dict[str, bytes]) -> None:
    """Remove stale team folders and map JSON files from the export root only."""
    parts = {name: Path(name).parts for name in files}
    team_slugs = {
        path_parts[1]
        for path_parts in parts.values()
        if len(path_parts) >= 3 and path_parts[0] == "teams"
    }
    team_map_files: defaultdict[str, set[str]] = defaultdict(set)
    for path_parts in parts.values():
        if len(path_parts) >= 3 and path_parts[0] == "teams":
            team_map_files[path_parts[1]].add(path_parts[2])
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
                if team_directory.is_dir():
                    for map_file in team_directory.iterdir():
                        if map_file.name in team_map_files[team_directory.name] and not map_file.is_symlink():
                            continue
                        if map_file.suffix == ".json" and (map_file.is_symlink() or map_file.is_file()):
                            map_file.unlink()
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

    players_directory = root / "players"
    if players_directory.is_symlink():
        players_directory.unlink()
    if players_directory.is_dir():
        for filename in ("cloud9.json", "cloud9-gc.json"):
            player_file = players_directory / filename
            if f"players/{filename}" not in files and (player_file.is_symlink() or player_file.is_file()):
                player_file.unlink()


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
    history_settings: dict[str, str] | None = None,
    context_data: dict[str, dict[str, Any]] | None = None,
    preserve_existing: bool = False,
) -> dict[str, int | float]:
    """Build and validate all static web JSON exports from aggregate inputs."""
    history_settings = history_settings or dict(DEFAULT_HISTORY)
    grouped_rounds = {
        group: [row for row in rounds if series_group.get(str(row.get("series_id", ""))) == group]
        for group in ("vct", "gc")
    }
    team_maps: defaultdict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    operator_team_maps: defaultdict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    operator_all_maps: defaultdict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for group, group_rounds in grouped_rounds.items():
        history = history_for_group(history_settings, group)
        for row in group_rounds:
            map_name = str(row.get("map", "")).lower()
            defenders = [team for team, side in _defending_teams(row).items() if side == "defender"]
            for team in defenders:
                operator_team_maps[(group, team, map_name)].append(row)
                if isinstance(zones.get(map_name), dict) and zones[map_name].get("sites"):
                    operator_all_maps[(group, team)].append(row)
            if group == "gc" and history == "na2026":
                event = str(row.get("event", ""))
                if not (event.startswith("Game Changers NA - ") and "2026" in event):
                    continue
            for team in defenders:
                team_maps[(group, team, map_name)].append(row)

    display_names = {
        group: display_team_names(group_rounds, team_metadata_names or {})
        for group, group_rounds in grouped_rounds.items()
    }
    name_collisions = sum(
        sum(count > 1 for count in Counter(names.values()).values())
        for names in display_names.values()
    )
    name_fallback_matches = 0
    slug_entries = [
        (f"{group}:{team}", display_names[group].get(team, team))
        for group, team, _map in team_maps
    ]
    team_slugs = assign_slugs(slug_entries)
    map_names = sorted({map_name for _group, _team, map_name in team_maps})
    map_slugs = assign_slugs([("map", name) for name in map_names])
    index_groups: dict[str, list[dict[str, Any]]] = {"vct": [], "gc": []}
    documents: dict[str, Any] = {}
    context_data = context_data or {}
    context_rounds = [row for value in context_data.values() for row in value.get("rounds", [])]
    league_cubes: dict[tuple[str, str], dict[str, Any]] = {}
    cube_checks: list[tuple[int, int]] = []
    plant_violations = 0
    player_paths: dict[str, str] = {}
    use_today_counts: dict[str, Counter[int]] = {"vct": Counter(), "gc": Counter()}
    today_by_map: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
    today_counts_by_map: dict[tuple[str, str, str], int] = {}
    hidden_tabs_by_map: dict[tuple[str, str, str], set[str]] = {}
    feature_counts_by_map: dict[tuple[str, str, str], Counter[str]] = {}
    validation_for_index: dict[str, dict[str, Any]] = {}
    generated = generated_at or datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    group_coverage = {
        group: _event_coverage(grouped_rounds[group], series_info)
        for group in ("vct", "gc")
    }

    for group in ("vct", "gc"):
        history = history_for_group(history_settings, group)
        group_metrics = metrics.get(group, {})
        group_candidates = candidates.get(group, {})
        group_rounds = grouped_rounds[group]
        cloud_name = "Cloud9" if group == "vct" else "Cloud9 GC"
        cloud_teams = sorted(team for team, name in display_names[group].items() if name == cloud_name)
        cloud_team = cloud_teams[0] if cloud_teams else None
        roster_rows = [
            {
                **row,
                "event": row.get("event") or series_info.get(str(row.get("series_id", "")), {}).get("event", ""),
                "scheduled_start": row.get("scheduled_start") or series_info.get(str(row.get("series_id", "")), {}).get("scheduled_start", ""),
            }
            for row in group_rounds
        ] if cloud_team is not None else []
        roster, roster_rounds = roster_history(roster_rows, cloud_team, history) if cloud_team else ({}, [])
        player_map_inputs = []
        group_validation = dict(
            (validation_data or {}).get(group) or _validation(group_metrics, group_candidates)
        )
        use_today_features = [
            feature
            for feature in ("a40", "c", "f", "p_att", "p_def", "p_util", "s", "q", "x")
            if feature in group_validation.get("use_today_features", [])
        ]
        group_validation["use_today_features"] = use_today_features
        validation_for_index[group] = group_validation
        habits_strong_passed = bool(
            group_validation.get("habits_strong", {}).get(
                "passed", group_metrics.get("holdout", {}).get("strong", {}).get("diff_lo") is not None
                and group_metrics.get("holdout", {}).get("strong", {}).get("diff_lo", 0) > 0
            )
        )
        holdouts = {
            window: evaluate(
                group_rounds,
                zones,
                window=window,
                history=history if group == "gc" else None,
            )
            for window in ("t15", "t30")
        }
        recommendation_cache: dict[tuple[str, str], dict[str, list[dict[str, Any]]]] = {}
        recommendation_round_cache: dict[tuple[str, str], list[dict[str, Any]]] = {}
        group_team_maps = sorted(
            ((team, map_name) for current_group, team, map_name in team_maps if current_group == group),
            key=lambda pair: (pair[0].casefold(), pair[1]),
        )
        movement_rows: defaultdict[tuple[str, datetime | None], list[dict[str, Any]]] = defaultdict(list)
        group_maps = {map_name for _team, map_name in group_team_maps}
        for row in group_rounds:
            movement_map = str(row.get("map", "")).lower()
            if movement_map in group_maps:
                start = parse_scheduled_start(row.get("scheduled_start")) if group == "gc" else None
                movement_rows[(movement_map, start)].append(row)
        movement_buckets: defaultdict[str, dict[datetime | None, Counter[tuple[str, str]]]] = defaultdict(dict)
        for (movement_map, start), rows in movement_rows.items():
            movement_buckets[movement_map][start] = _movement_counts(rows, callouts.get(movement_map, {}))
        movement_cache: dict[tuple[str, str | None], Counter[tuple[str, str]]] = {}
        league_teams: defaultdict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
        for row in group_rounds:
            map_name = str(row.get("map", "")).lower()
            for team in _team_sides(row):
                league_teams[(map_name, team)].append(row)
        league_timeout = after_timeout([(rows, team) for (_, team), rows in league_teams.items()], context_rounds)
        for map_name in sorted({map_name for map_name, _ in league_teams}):
            perspectives = [(rows, team) for (current_map, team), rows in league_teams.items() if current_map == map_name]
            if perspectives:
                league_cubes[(group, map_name)] = league_cells(
                    perspectives, context_rounds, zones.get(map_name, {}).get("sites", [])
                )
        for team, map_name in group_team_maps:
            reference_time = None
            if group == "gc":
                team_starts = [
                    start
                    for row in group_rounds
                    if str(row.get("map", "")).lower() == map_name
                    and (
                        history != "na2026"
                        or (
                            str(row.get("event", "")).startswith("Game Changers NA - ")
                            and "2026" in str(row.get("event", ""))
                        )
                    )
                    and any(
                        isinstance(player, dict) and team_identity(player) == team
                        for player in row.get("players", {}).values()
                    )
                    and (start := parse_scheduled_start(row.get("scheduled_start"))) is not None
                ]
                recommendation_rounds = (
                    team_map_history_rounds(
                        group_rounds,
                        team,
                        map_name,
                        max(team_starts).isoformat(),
                        history,
                    )
                    if team_starts
                    else []
                )
                reference_time = max(team_starts).isoformat() if team_starts else None
            else:
                recommendation_rounds = [
                    row for row in group_rounds if str(row.get("map", "")).lower() == map_name
                ]
            recommendation_rounds = [_watch_context(row, team, display_names[group]) for row in recommendation_rounds]
            recommendation_round_cache[(team, map_name)] = recommendation_rounds
            callout_data = callouts.get(map_name)
            if callout_data is None:
                raise ExportError(f"missing callouts for map: {map_name}")
            movement_key = (map_name, reference_time)
            if movement_key not in movement_cache:
                movement_cache[movement_key] = _movement_at_reference(
                    movement_buckets[map_name], parse_scheduled_start(reference_time), group == "gc"
                )
            movement_counts = movement_cache[movement_key]
            reads = build_reads(
                recommendation_rounds, zones, callouts, team, map_name, group_validation,
                signal_rounds=group_rounds if group == "gc" else recommendation_rounds,
                signal_classes=set(
                    (validation_data or {}).get(group, {})
                    .get("features", {})
                    .get("s", {})
                    .get("use_today_classes", [])
                ),
                series_info=series_info,
                history=history if group == "gc" else None,
                reference_time=reference_time,
                team_names=display_names[group],
                movement_counts=movement_counts,
            )
            attacks, utility, weak = reads["attacks"], reads["utility"], reads["weak"]
            for item in attacks + utility + weak:
                item["layer"] = _item_layer(item, recommendation_rounds, zones, callout_data, team, map_name)
                if team == cloud_team:
                    item["self_headline"], item["self_plan"] = _self_scout_copy(
                        {**item, "map": display_map(map_name)}
                    )
            recommendation_cache[(team, map_name)] = reads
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
            recommendation_rounds = recommendation_round_cache[(team, map_name)]
            own_rounds = [row for row in recommendation_rounds if team in _team_sides(row)]
            situation = round_cells(own_rounds, team, context_rounds, zones.get(map_name, {}).get("sites", []))
            situation["scope"] = {
                "matches": len({str(row["series_id"]) for row in own_rounds if row.get("series_id")}),
                **(_data_period(own_rounds, series_info) or {"start": None, "end": None}),
                "defence": sum(cell[5] for cell in situation["cells"] if cell[0] == "defence"),
                "attack": sum(cell[5] for cell in situation["cells"] if cell[0] == "attack"),
            }
            operator_rows = operator_team_maps[(group, team, map_name)]
            operator_scope = {
                "matches": len({str(row["series_id"]) for row in operator_rows if row.get("series_id")}),
                **(_data_period(operator_rows, series_info) or {"start": None, "end": None}),
                "rounds": len(operator_rows),
            }
            if len(cube_checks) < 3 and own_rounds:
                cube_checks.append((len(own_rounds), sum(cell[5] for cell in situation["cells"])))
            plant_violations += sum(sum(cell[10]) > cell[5] for cell in situation["cells"])
            cached = recommendation_cache[(team, map_name)]
            attacks = cached["attacks"]
            utility = cached["utility"]
            weak = cached["weak"]
            metric_record = group_metrics
            cards = _player_cards(recommendation_rounds, zones, holdouts["t15"], "t15", team)
            cards.extend(_player_cards(recommendation_rounds, zones, holdouts["t30"], "t30", team))
            cards = [
                card for card in cards
                if stands_out({**card, "kind": "habit"})
            ]
            habits: list[dict[str, Any]] = []
            for item in metric_record.get("habits", []):
                if str(item.get("map", "")).lower() != map_name or (
                    item.get("team_id") != team if "team_id" in item else item.get("team") not in {team, team_display}
                ):
                    continue
                name_fallback_matches += "team_id" not in item
                habit = {
                    **{key: value for key, value in item.items() if key != "team_id"},
                    "feature": "habit",
                    "kind": "habit",
                    "league_rate": (
                        int(item.get("league_k", 0)) / int(item.get("league_n", 0))
                        if int(item.get("league_n", 0)) > 0 else 0.0
                    ),
                }
                public_habit = _public_recommendation(habit)
                if public_habit is not None:
                    habits.append(public_habit)
            habit_items = [
                habit_item({**habit, "team": team}, recommendation_rounds, zones, validated=habits_strong_passed)
                for habit in habits
            ]
            habit_items = [item for item in habit_items if item.get("passes") is True and stands_out(item)]
            for item in habit_items:
                item["layer"] = _item_layer(item, recommendation_rounds, zones, callout_data, team, map_name)
                if team == cloud_team:
                    item["self_headline"], item["self_plan"] = _self_scout_copy(item)
            operator = deepcopy(next(
                (
                    item
                    for item in metric_record.get("operator_presets", [])
                    if str(item.get("map", "")).lower() == map_name
                    and (item.get("team_id") == team if "team_id" in item else item.get("team") in {team, team_display})
                ),
                {},
            ))
            if operator:
                name_fallback_matches += "team_id" not in operator
                operator.pop("team_id", None)
                operator["note"] = "Holder: player with an Operator at the end of the buy phase."
                operator["layers"] = _operator_layers(recommendation_rounds, team, map_name, callout_data)
            slug_name = slug
            map_slug = map_slugs[("map", map_name)]
            today_items = select_today(
                recommendation_cache, team, map_name, set(use_today_features), extra_items=habit_items,
            )
            public_today = [
                public_item
                for item in today_items
                if (public_item := _eligible_public_recommendation(item)) is not None
            ]
            public_habit_items = [
                public_item
                for item in habit_items
                if (public_item := _eligible_public_recommendation(item)) is not None
            ]
            public_attacks = [item for entry in attacks if (item := _eligible_public_recommendation(entry)) is not None]
            public_utility = [item for entry in utility if (item := _eligible_public_recommendation(entry)) is not None]
            public_weak = [item for entry in weak if (item := _eligible_public_recommendation(entry)) is not None]
            operator_has_items = bool(
                operator
                and (
                    int(operator.get("defence_rounds", {}).get("operator_k", 0)) > 0
                    or operator.get("holders")
                    or any(value.get("spots") for value in operator.get("position_windows", {}).values())
                    or any(int(value.get("k", 0)) > 0 for value in operator.get("forward", {}).values())
                )
            )
            key = (group, team, map_name)
            today_counts_by_map[key] = len(public_today)
            use_today_counts[group][len(public_today)] += 1
            feature_counts_by_map[key] = Counter(str(item.get("feature", "")) for item in public_today)
            today_by_map[key] = public_today
            hidden_tabs_by_map[key] = {
                tab
                for tab, has_items in (
                    ("attack_plan", bool(public_attacks)),
                    ("utility", bool(public_utility)),
                    ("weak_spots", bool(public_weak)),
                    ("habits", bool(habits or cards or operator_has_items)),
                )
                if not has_items
            }
            documents[f"teams/{slug_name}/{map_slug}.json"] = {
                "team": team_display,
                "map": map_name,
                "group": group,
                "def_rounds": def_rounds,
                "data_period": team_map_period,
                "self_scout": team == cloud_team,
                "today": public_today,
                "attack_plan": public_attacks,
                "utility": public_utility,
                "weak_spots": public_weak,
                "habits": habits,
                "habit_items": public_habit_items,
                "players": cards,
                "operator": operator,
                "operator_scope": operator_scope,
                "situations": situation,
                "comps": compositions(own_rounds, team, map_name),
            }
            if operator.get("all_maps"):
                all_rows = operator_all_maps[(group, team)]
                documents[f"teams/{slug_name}/{map_slug}.json"]["operator_all_maps_scope"] = {
                    "matches": len({str(row["series_id"]) for row in all_rows if row.get("series_id")}),
                    **(_data_period(all_rows, series_info) or {"start": None, "end": None}),
                    "rounds": len(all_rows),
                }
            if team == cloud_team:
                player_map_inputs.append((map_name, team, recommendation_rounds, cards, habits))
            team_entry = next((entry for entry in index_groups[group] if entry["slug"] == slug), None)
            if team_entry is None:
                team_entry = {"team": team_display, "slug": slug, "maps": []}
                index_groups[group].append(team_entry)
            team_entry["maps"].append({"map": map_name, "def_rounds": def_rounds})

        for team in sorted({team for team, _ in group_team_maps}):
            team_display = display_names[group].get(team, team)
            slug = team_slugs[(f"{group}:{team}", team_display)]
            own_history = [row for (member, _), rows in recommendation_round_cache.items() if member == team
                           for row in rows if team in _team_sides(row)]
            profile = {
                "map_pool": map_pool(own_history, team),
                "scope": {
                    "matches": len({str(row["series_id"]) for row in own_history if row.get("series_id")}),
                    **(_data_period(own_history, series_info) or {"start": None, "end": None}),
                },
                "after_timeout": after_timeout([(own_history, team)], context_rounds),
                "league_after_timeout": league_timeout,
            }
            if group == "vct":
                profile["veto"] = veto_counts(own_history, team, context_data)
            documents[f"teams/{slug}/profile.json"] = profile

        for team in index_groups[group]:
            team["maps"].sort(key=lambda entry: entry["map"])
        index_groups[group].sort(key=lambda entry: entry["team"].casefold())
        lanes = attack_lanes(roster_rounds, cloud_team, roster, zones) if cloud_team else {}
        timelines = habit_timelines(player_map_inputs, roster, zones, series_info)
        contexts = roster_context(roster_rounds, cloud_team, roster) if cloud_team else {}
        path = f"players/{'cloud9' if group == 'vct' else 'cloud9-gc'}.json"
        player_paths[group] = path
        documents[path] = {
            "team": cloud_name,
            "group": group,
            "scope": {
                "matches": len({str(row["series_id"]) for row in roster_rounds if row.get("series_id") and cloud_team in _team_sides(row)}),
                **(_data_period([row for row in roster_rounds if cloud_team in _team_sides(row)], series_info) or {"start": None, "end": None}),
            },
            "roster": [
                {"player": player["name"], "agents": player["agents"], "lanes": lanes[player_id],
                 "habits": deduplicate_habits(timelines[player_id]), **contexts[player_id]}
                for player_id, player in sorted(roster.items(), key=lambda item: (item[1]["name"].casefold(), item[0]))
            ],
        }

    cloud9_opponents, _, cloud9_opponents_by_event = _cloud9_series_opponents(
        grouped_rounds,
        display_names,
        series_info,
        team_slugs,
    )
    coverage: dict[str, dict[str, dict[str, int]]] = {}
    for group in ("vct", "gc"):
        opponents = cloud9_opponents_by_event.get("vct_americas" if group == "vct" else "gc_na", set())
        all_team_maps = {key for key in team_maps if key[0] == group}
        opponent_team_maps = {key for key in all_team_maps if key[1] in opponents}
        coverage[group] = {
            "all": _coverage_stats(today_counts_by_map, hidden_tabs_by_map, feature_counts_by_map, all_team_maps),
            "cloud9_opponents": _coverage_stats(
                today_counts_by_map, hidden_tabs_by_map, feature_counts_by_map, opponent_team_maps,
            ),
        }
    default_entry = _choose_default_team_map([
        (name, slug, map_name, len(rows), today_by_map[(group, team, map_name)])
        for (group, team, map_name), rows in team_maps.items()
        for name in [display_names[group].get(team, team)]
        for slug in [team_slugs[(f"{group}:{team}", name)]]
        if slug in cloud9_opponents
    ])

    headline = {
        group: _utility_headline(validation_for_index[group])
        for group in ("vct", "gc")
    }
    team_specific_headline = {
        group: (
            "c" in set(validation_for_index[group].get("passed", []))
            and validation_for_index[group].get("features", {}).get("c", {}).get("team_specific") is True
        )
        for group in ("vct", "gc")
    }
    team_specific_placebo_mean_rate = {
        group: validation_for_index[group].get("features", {}).get("c", {})
        .get("team_specific_check", {}).get("placebo_rate")
        for group in ("vct", "gc")
    }

    index = {
        "generated_at": generated,
        "groups": index_groups,
        "players": player_paths,
        "default": default_entry,
        "cloud9_opponents": cloud9_opponents,
        "coverage": group_coverage,
        "headline": headline,
        "public_card_test": {
            group: validation_for_index[group].get("public_card_test", {})
            for group in ("vct", "gc")
        },
        "team_specific_headline": team_specific_headline,
        "team_specific_other_history_mean_rate": team_specific_placebo_mean_rate,
        "method": "Each utility read is built from earlier matches and tested on the team's latest match against a league baseline from matches before it.",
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
        documents[f"maps/{map_slug}.json"]["league_situations"] = {
            group: league_cubes.get((group, map_name)) for group in ("vct", "gc")
        }

    root = Path(output_directory).resolve()
    if preserve_existing and root.is_dir():
        for path in root.rglob("*.json"):
            name = path.relative_to(root).as_posix()
            if name.endswith("/profile.json"):
                continue
            old = json.loads(path.read_text(encoding="utf-8"))
            if name not in documents:
                documents[name] = old
            elif isinstance(old, dict) and isinstance(documents[name], dict):
                additions = {key: value for key, value in documents[name].items()
                             if key in {"situations", "operator_scope", "operator_all_maps_scope", "comps", "league_situations", "scope"}}
                if name.startswith("teams/") and not name.endswith("/profile.json"):
                    additions.update({key: documents[name][key] for key in ("operator", "habits", "habit_items", "today")})
                    if not documents[name]["operator"].get("all_maps"):
                        old.pop("operator_all_maps_scope", None)
                documents[name] = {**old, **additions}

    files = {
        name: json.dumps(
            _without_match_totals(document),
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
            allow_nan=False,
        ).encode("utf-8")
        for name, document in documents.items()
    }
    total_size = validate_files(files)
    root.mkdir(parents=True, exist_ok=True)
    _prune_stale_exports(root, files)
    for name, content in files.items():
        destination = root / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.is_symlink():
            destination.unlink()
        destination.write_bytes(content)
    map_files = sum(name.startswith("maps/") for name in files)
    team_files = sum(name.startswith("teams/") and not name.endswith("/profile.json") for name in files)
    profile_sizes = [len(content) for name, content in files.items() if name.endswith("/profile.json")]
    plant_violations += sum(
        sum(cell[10]) > cell[5] for cube in league_cubes.values() for cell in cube["cells"]
    )
    scoped_maps = [document for name, document in documents.items()
                   if name.startswith("teams/") and not name.endswith("/profile.json")]
    return {
        "files": len(files),
        "total_kb": round(total_size / 1024, 3),
        "teams": team_files,
        "maps": map_files,
        "profiles": len(profile_sizes),
        "largest_new_file_bytes": max(profile_sizes, default=0),
        "plant_violations": plant_violations,
        "scope_team_maps": len(scoped_maps),
        "name_collisions": name_collisions,
        "name_fallback_matches": name_fallback_matches,
        "public_team_id_keys": sum(content.count(b'"team_id":') for content in files.values()),
        "scope_operator_all_maps_team_maps": sum(bool(document.get("operator", {}).get("all_maps")) for document in scoped_maps),
        "scope_operator_all_maps_matches": sum(
            document.get("operator_all_maps_scope", {}).get("rounds") is not None
            and document["operator_all_maps_scope"]["rounds"] == document.get("operator", {}).get("all_maps", {}).get("defence_rounds", {}).get("operator_n")
            for document in scoped_maps
        ),
        "scope_operator_matches": sum(
            document.get("operator_scope", {}).get("rounds") is not None
            and document["operator_scope"]["rounds"] == document.get("operator", {}).get("defence_rounds", {}).get("operator_n")
            for document in scoped_maps
        ),
        "scope_defence_matches": sum(
            "scope" in document.get("situations", {})
            and document["situations"]["scope"]["defence"] == sum(
                cell[5] for cell in document["situations"]["cells"] if cell[0] == "defence"
            )
            for document in scoped_maps
        ),
        **{f"cube_{index}_{label}": value
           for index, pair in enumerate(cube_checks, 1)
           for label, value in zip(("rounds", "cells"), pair)},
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