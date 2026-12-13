"""Build Cloud9 roster, attack-lane and position-timeline aggregates."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

from pipeline.chronology import parse_scheduled_start
from pipeline.history import select_team_history
from pipeline.metrics import _position_at
from pipeline.team_names import team_id
from pipeline.zones import zone_of


def roster_history(
    rounds: list[dict[str, Any]], team: str, history: str
) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """Select the latest eligible roster and its configured team history."""
    starts: dict[str, Any] = {}
    for row in rounds:
        if history == "na2026" and not (
            str(row.get("event", "")).startswith("Game Changers NA - ")
            and "2026" in str(row.get("event", ""))
        ):
            continue
        players = row.get("players", {})
        start = parse_scheduled_start(row.get("scheduled_start"))
        series = str(row.get("series_id", ""))
        if series and start is not None and isinstance(players, dict) and any(
            isinstance(player, dict) and team_id(player) == team for player in players.values()
        ):
            starts[series] = start
    if not starts:
        return {}, []
    latest = max(starts, key=lambda series: (starts[series], series))
    reference = (starts[latest] + timedelta(microseconds=1)).isoformat()
    selected = select_team_history(rounds, team, reference, history)
    selected_series = {str(row.get("series_id", "")) for row in selected}
    recent = set(sorted(selected_series, key=lambda series: (starts[series], series))[-10:])
    roster: dict[str, dict[str, Any]] = {}
    agents: defaultdict[str, Counter[str]] = defaultdict(Counter)
    for row in selected:
        series = str(row.get("series_id", ""))
        players = row.get("players", {})
        if not isinstance(players, dict):
            continue
        for player_id, player in players.items():
            if not isinstance(player, dict) or team_id(player) != team:
                continue
            player_id = str(player_id)
            if series == latest:
                roster[player_id] = {"name": str(player.get("name") or "Unknown player")}
            agent = str(player.get("agent") or "unknown").lower()
            if series in recent:
                agents[player_id][agent] += 1
    for player_id, player in roster.items():
        player["agents"] = [agent for agent, _count in sorted(
            agents[player_id].items(), key=lambda item: (-item[1], item[0])
        )[:2]]
    return roster, selected


def roster_context(
    rounds: list[dict[str, Any]], team: str, roster: dict[str, dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """Count sampled defence rounds and record each roster player's last match."""
    result: dict[str, dict[str, Any]] = {
        player_id: {"last_match": None, "defence_samples": {}} for player_id in roster
    }
    for row in rounds:
        players = row.get("players", {})
        if not isinstance(players, dict):
            continue
        start = parse_scheduled_start(row.get("scheduled_start"))
        for player_id, player in players.items():
            player_id = str(player_id)
            if player_id not in result or not isinstance(player, dict) or team_id(player) != team:
                continue
            context = result[player_id]
            if start is not None:
                date = start.date().isoformat()
                context["last_match"] = max(context["last_match"] or date, date)
            if player.get("side") == "defender":
                map_name = str(row.get("map", "")).lower()
                counts = context["defence_samples"]
                counts.setdefault(map_name, 0)
                if _position_at(row, player_id, "t15", 15) is not None:
                    counts[map_name] += 1
    return result


def deduplicate_habits(habits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Combine duplicate 15-second card and habit definitions, retaining distinct measurements."""
    seen: set[tuple[Any, ...]] = set()
    result = []
    for habit in habits:
        feature = str(habit["key"]).rsplit("|", 1)[-1]
        window = "t15" if feature in {"habit", "t15"} else feature
        key = (habit["map"], habit["agent"], habit["zone"], window, habit["k"], habit["n"])
        if key not in seen:
            seen.add(key)
            result.append(habit)
    return result


def attack_lanes(
    rounds: list[dict[str, Any]], team: str, roster: dict[str, dict[str, Any]],
    zones: dict[str, dict[str, Any]],
) -> dict[str, dict[str, dict[str, Any]]]:
    """Summarize alive attacker positions at 0:30 using defensive card rules."""
    counts: defaultdict[tuple[str, str], Counter[str]] = defaultdict(Counter)
    for row in rounds:
        map_name = str(row.get("map", "")).lower()
        sites = zones.get(map_name, {}).get("sites")
        players = row.get("players", {})
        if not sites or not isinstance(players, dict):
            continue
        for player_id, player in players.items():
            player_id = str(player_id)
            if player_id not in roster or not isinstance(player, dict) or team_id(player) != team or player.get("side") != "attacker":
                continue
            position = _position_at(row, player_id, "t30", 30)
            if position is not None:
                counts[(player_id, map_name)][zone_of(position, sites)] += 1
    result: dict[str, dict[str, dict[str, Any]]] = {player_id: {} for player_id in roster}
    for (player_id, map_name), zone_counts in sorted(counts.items()):
        n = sum(zone_counts.values())
        if n < 8:
            continue
        zone = min(zone_counts, key=lambda name: (-zone_counts[name], name))
        result[player_id][map_name] = {
            "site": zone, "n": n, "share": round(zone_counts[zone] / n, 6),
        }
    return result


def habit_timelines(
    map_inputs: list[tuple[str, str, list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]],
    roster: dict[str, dict[str, Any]], zones: dict[str, dict[str, Any]],
    series_info: dict[str, dict[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    """Index source-card positions once per map and aggregate dated series and events."""
    result: dict[str, list[dict[str, Any]]] = {player_id: [] for player_id in roster}
    names: defaultdict[str, list[str]] = defaultdict(list)
    for player_id, player in roster.items():
        names[player["name"]].append(player_id)
    for map_name, team, rows, cards, habits in map_inputs:
        sites = zones.get(map_name, {}).get("sites")
        if not sites:
            continue
        definitions: list[tuple[str, str, str, str, str, str, dict[str, Any]]] = []
        for source, entries in (("players", cards), ("habits", habits)):
            for entry in entries:
                name = str(entry.get("player", ""))
                agent = str(entry.get("agent") or "unknown").lower()
                window = str(entry.get("window", "t15")) if source == "players" else "t15"
                zone = str(entry.get("top_zone", "")) if source == "players" else str(entry.get("zone", ""))
                feature = str(entry.get("feature") or (window if source == "players" else "habit"))
                if window not in {"t15", "t30"} or not zone:
                    continue
                for player_id in names.get(name, []):
                    definitions.append((player_id, name, agent, window, zone, feature, entry))
        if not definitions:
            continue
        counts: defaultdict[tuple[str, str, str, str], Counter[str]] = defaultdict(Counter)
        row_info: dict[str, dict[str, Any]] = {}
        for row in rows:
            if str(row.get("map", "")).lower() != map_name:
                continue
            players = row.get("players", {})
            if not isinstance(players, dict):
                continue
            series = str(row.get("series_id", ""))
            row_info[series] = row
            for player_id, player in players.items():
                player_id = str(player_id)
                if player_id not in roster or not isinstance(player, dict) or team_id(player) != team or player.get("side") != "defender":
                    continue
                agent = str(player.get("agent") or "unknown").lower()
                for window in ("t15", "t30"):
                    position = _position_at(row, player_id, window, int(window[1:]))
                    if position is not None:
                        counts[(player_id, agent, window, series)][zone_of(position, sites)] += 1
        indexed: defaultdict[tuple[str, str, str], list[tuple[str, Counter[str]]]] = defaultdict(list)
        for (player_id, agent, window, series), zone_counts in counts.items():
            indexed[(player_id, agent, window)].append((series, zone_counts))
        for player_id, name, agent, window, zone, feature, entry in sorted(definitions, key=lambda item: item[:6]):
            points: list[dict[str, Any]] = []
            events: defaultdict[str, Counter[str]] = defaultdict(Counter)
            event_order: dict[str, tuple[datetime, str]] = {}
            ordered_counts = sorted(
                indexed[(player_id, agent, window)],
                key=lambda item: (
                    parse_scheduled_start(series_info.get(item[0], {}).get("scheduled_start") or row_info[item[0]].get("scheduled_start"))
                    or datetime.max.replace(tzinfo=timezone.utc), item[0],
                ),
            )
            for series, zone_counts in ordered_counts:
                k, n = zone_counts[zone], sum(zone_counts.values())
                if n < 3:
                    continue
                info = series_info.get(series, {})
                event = str(info.get("event") or row_info[series].get("event") or "")
                date = str(info.get("scheduled_start") or info.get("date") or row_info[series].get("scheduled_start") or "")
                event_order.setdefault(event, (parse_scheduled_start(date) or datetime.max.replace(tzinfo=timezone.utc), event))
                events[event].update({"k": k, "n": n})
                points.append({"date": date, "event": event, "k": k, "n": n})
            result[player_id].append({
                "key": f"{map_name}|{name}|{agent}|{zone}|{feature}",
                "map": map_name, "agent": agent, "zone": zone,
                "label": str(entry.get("label") or (f"Defence at 0:{window[1:]}" if feature == window else "")),
                "k": int(entry.get("k", 0)), "n": int(entry.get("n", 0)),
                "league_rate": float(entry.get("league_rate", 0.0)),
                "series": points,
                "by_event": [{"event": event, "k": events[event]["k"], "n": events[event]["n"]} for event in sorted(events, key=event_order.get)],
            })
    return result