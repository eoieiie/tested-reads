"""Validate and export aggregated scouting data for the static web app."""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pipeline.callouts import to_minimap
from pipeline.holdout import evaluate
from pipeline.metrics import _position_at, player_cards
from pipeline.recommend import attack_plan, today_top3, utility_to_clear, weak_spots
from pipeline.zones import zone_of

_UUID = re.compile(r"(?i)\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b")
_LONG_NUMBER = re.compile(r"(?<!\d)\d{6,}(?!\d)")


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
    """Validate serialized file size, identifier privacy, and recommendation k/n lines."""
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

        check_identifiers(document)
        check_lines(document)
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
            team, agent = player.get("team_name"), str(player.get("agent") or "unknown").lower()
            if not isinstance(team, str) or not team:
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


def _validation(
    metrics: dict[str, Any],
    candidates: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    """Collect only the validated features and the explicitly unbuilt baselines."""
    candidate_values = candidates.get("candidates", candidates)
    result: dict[str, dict[str, Any]] = {}
    for feature in ("a40", "c", "f"):
        values = candidate_values.get(feature, {})
        result[feature] = {
            "model_rate": values.get("model_rate"),
            "baseline_rate": values.get("base_rate"),
            "difference_interval": [values.get("diff_lo"), values.get("diff_hi")],
            "n": int(values.get("model_n", 0)),
        }
    strong = metrics.get("holdout", {}).get("strong", {})
    result["habits_strong"] = {
        "model_rate": strong.get("card"),
        "baseline_rate": strong.get("agent"),
        "difference_interval": [strong.get("diff_lo"), strong.get("diff_hi")],
        "n": int(strong.get("rounds", 0)),
    }
    result["not_built"] = ["first_duel_spot", "next_buy", "retake_timing"]
    return result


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

    team_names = sorted({(group, team) for group, team, _map in team_maps})
    team_slugs = assign_slugs(team_names)
    map_names = sorted({map_name for _group, _team, map_name in team_maps})
    map_slugs = assign_slugs([("map", name) for name in map_names])
    index_groups: dict[str, list[dict[str, Any]]] = {"vct": [], "gc": []}
    documents: dict[str, Any] = {}
    generated = generated_at or datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")

    for group in ("vct", "gc"):
        group_metrics = metrics.get(group, {})
        group_candidates = candidates.get(group, {})
        group_rounds = grouped_rounds[group]
        holdouts = {
            window: evaluate(group_rounds, zones, window=window)
            for window in ("t15", "t30")
        }
        for team, map_name in sorted(
            ((team, map_name) for current_group, team, map_name in team_maps if current_group == group),
            key=lambda pair: (pair[0].casefold(), pair[1]),
        ):
            rows = team_maps[(group, team, map_name)]
            slug = team_slugs[(group, team)]
            def_rounds = len(rows)
            recommendation_rounds = [row for row in group_rounds if str(row.get("map", "")).lower() == map_name]
            attacks = attack_plan(recommendation_rounds, zones, team, map_name, series_info=series_info)
            utility = utility_to_clear(
                recommendation_rounds,
                zones,
                callouts,
                team,
                map_name,
                series_info=series_info,
            )
            weak = weak_spots(recommendation_rounds, team, map_name, series_info=series_info)
            recommendations = attacks + utility + weak
            metric_record = group_metrics
            cards = _player_cards(recommendation_rounds, zones, holdouts["t15"], "t15", team)
            cards.extend(_player_cards(recommendation_rounds, zones, holdouts["t30"], "t30", team))
            habits = [
                item
                for item in metric_record.get("habits", [])
                if item.get("team") == team and str(item.get("map", "")).lower() == map_name
            ]
            operator = next(
                (
                    item
                    for item in metric_record.get("operator_presets", [])
                    if item.get("team") == team and str(item.get("map", "")).lower() == map_name
                ),
                {},
            )
            slug_name = team_slugs[(group, team)]
            map_slug = map_slugs[("map", map_name)]
            documents[f"teams/{slug_name}/{map_slug}.json"] = {
                "team": team,
                "map": map_name,
                "group": group,
                "def_rounds": def_rounds,
                "today": today_top3(recommendations),
                "attack_plan": attacks,
                "utility": utility,
                "weak_spots": weak,
                "habits": habits,
                "players": cards,
                "operator": operator,
            }
            team_entry = next((entry for entry in index_groups[group] if entry["team"] == team), None)
            if team_entry is None:
                team_entry = {"team": team, "slug": slug, "maps": []}
                index_groups[group].append(team_entry)
            team_entry["maps"].append({"map": map_name, "def_rounds": def_rounds})

        for team in index_groups[group]:
            team["maps"].sort(key=lambda entry: entry["map"])
        index_groups[group].sort(key=lambda entry: entry["team"].casefold())

    index = {
        "generated_at": generated,
        "groups": index_groups,
        "validation": {
            group: _validation(metrics.get(group, {}), candidates.get(group, {}))
            for group in ("vct", "gc")
        },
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
    root = Path(output_directory)
    for name, content in files.items():
        destination = root / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(content)
    map_files = sum(name.startswith("maps/") for name in files)
    team_files = sum(name.startswith("teams/") for name in files)
    return {
        "files": len(files),
        "total_kb": round(total_size / 1024, 3),
        "teams": team_files,
        "maps": map_files,
    }


def _defending_teams(round_data: dict[str, Any]) -> dict[str, str]:
    """Return teams and their side from round players without exposing identifiers."""
    players = round_data.get("players", {})
    result: dict[str, str] = {}
    if isinstance(players, dict):
        for player in players.values():
            if isinstance(player, dict) and isinstance(player.get("team_name"), str):
                result[player["team_name"]] = str(player.get("side", ""))
    return result