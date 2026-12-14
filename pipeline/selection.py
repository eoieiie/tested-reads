"""Build and select the public team-map reads shared by export and evaluation."""

from __future__ import annotations

from collections import Counter
from copy import deepcopy
from typing import Any

from pipeline.names import map_name as display_map
from pipeline.recommend import (
    _is_passing_item, attack_plan, candidate_signal_items, stands_out, today_top3,
    utility_to_clear, weak_spots,
)


def _distinguish_utility_plans(items: list[dict[str, Any]]) -> None:
    """Identify players when otherwise identical utility reads share a team-map."""
    counts = Counter(str(item["plan"]) for item in items)
    reserved = {plan for plan, count in counts.items() if count == 1}
    for item in items:
        plan = str(item["plan"])
        if counts[plan] == 1:
            continue
        opening, separator, action = plan.partition(" casts ")
        player = str(item.get("player") or "Unknown player")
        label = player
        number = 2
        candidate = f"{opening} ({label}){separator}{action}"
        while candidate in reserved:
            label = f"{player}, read {number}"
            candidate = f"{opening} ({label}){separator}{action}"
            number += 1
        item["plan"] = candidate
        reserved.add(candidate)


def build_reads(
    rounds: list[dict[str, Any]], zones: dict[str, dict[str, Any]],
    callouts: dict[str, dict[str, Any]], team: str, map_name: str,
    validation: dict[str, Any], *, signal_rounds: list[dict[str, Any]] | None = None,
    signal_classes: set[str] | None = None, series_info: dict[str, dict[str, Any]] | None = None,
    history: str | None = None, reference_time: str | None = None,
    team_names: dict[str, str] | None = None, movement_counts: Counter[tuple[str, str]] | None = None,
    include_player_id: bool = False,
) -> dict[str, list[dict[str, Any]]]:
    """Build all reads and retain raw utility cards for held-out scoring."""
    passed = set(validation.get("passed", []))
    features = set(validation.get("use_today_features", []))
    display = (team_names or {}).get(team, team)
    attacks = attack_plan(rounds, zones, team, map_name, series_info=series_info, validated="a40" in passed)
    cards = utility_to_clear(
        rounds, zones, callouts, team, map_name, series_info=series_info, validated="c" in passed,
        movement_counts=movement_counts, team_display_name=display, include_player_id=include_player_id,
    )
    weak = weak_spots(rounds, team, map_name, series_info=series_info, validated="f" in passed, team_display_name=display)
    signals = candidate_signal_items(
        rounds if signal_rounds is None else signal_rounds, zones, callouts, team, map_name,
        usable_features=features & {"p_att", "p_def", "p_util", "s", "q", "x"},
        usable_classes=signal_classes if signal_classes is not None else set(validation.get("features", {}).get("s", {}).get("use_today_classes", [])),
        series_info=series_info, history=history, reference_time=reference_time,
        team_names=team_names, movement_counts=movement_counts,
    )
    attacks.extend(signals["attacks"])
    utility = cards + signals["utility"]
    attacks = [item for item in attacks if item.get("passes") is True and stands_out(item)]
    utility = [item for item in utility if item.get("passes") is True and stands_out(item)]
    _distinguish_utility_plans(utility)
    weak = [item for item in weak if item.get("passes") is True and stands_out(item)]
    return {"attacks": attacks, "utility": utility, "weak": weak, "utility_cards": cards}


def select_today(
    cache: dict[tuple[str, str], dict[str, list[dict[str, Any]]]],
    team: str, map_name: str, features: set[str], *, extra_items: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Select public reads using this team's ordered other-map pool."""
    reads = cache[(team, map_name)]
    items = reads["attacks"] + reads["utility"] + reads["weak"] + (extra_items or [])
    other = [
        {**deepcopy(item), "scope": "other_map", "map": display_map(other_map), "layer": None}
        for current_team, other_map in sorted(cache)
        if current_team == team and other_map != map_name
        for item in cache[(team, other_map)]["attacks"] + cache[(team, other_map)]["utility"] + cache[(team, other_map)]["weak"]
        if _is_passing_item(item)
    ]
    other.sort(key=lambda item: (-float(item.get("score", 0.0)), -int(item.get("n", 0)), str(item.get("title", ""))))
    return today_top3(items, other_map_items=other, use_today_features=features)