"""Extract private buy-phase and veto context from GRID event streams."""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from compression.zstd import ZstdFile

from pipeline.extract import _SERIES_STATE_KEY, _current_game

TOKENS = tuple(value.encode() for value in (
    "round-ended-freezetime", "game-started-round", "round-started-freezetime",
    "freezetime-started-timeout", "player-completed-beginDefuseBomb",
    "team-banned-map", "team-picked-map", "series-picked-map", "series-!started-game",
))


def ability_slots(paths: list[Path]) -> dict[str, str]:
    """Collect ability-name to slot mappings from compressed supplements."""
    slots: dict[str, str] = {}
    for path in paths:
        with ZstdFile(path, "rb") as stream:
            for line in stream:
                row = json.loads(line)
                name, slot = row.get("ability"), row.get("slot")
                if isinstance(name, str) and isinstance(slot, str):
                    key, value = name.casefold(), slot.upper()
                    if key not in slots or value == "ULTIMATE":
                        slots[key] = value
    return slots


def ready_ultimates(game: dict[str, Any], slots: dict[str, str]) -> dict[str, int]:
    """Count players with a ready ultimate in each team's full state."""
    result: dict[str, int] = {}
    for team in game.get("teams", []):
        if not isinstance(team, dict) or team.get("id") is None:
            continue
        count = 0
        for player in team.get("players", []):
            if not isinstance(player, dict):
                continue
            abilities = player.get("abilities", [])
            if not isinstance(abilities, list):
                continue
            for ability in abilities:
                if not isinstance(ability, dict) or ability.get("ready") is not True:
                    continue
                name = ability.get("name", ability.get("id", ability.get("ability")))
                if isinstance(name, dict):
                    name = name.get("name", name.get("id"))
                if isinstance(name, str) and slots.get(name.casefold(), "").upper() == "ULTIMATE":
                    count += 1
                    break
        result[str(team["id"])] = count
    return result


def extract_context(path: str | Path, slots: dict[str, str]) -> dict[str, Any]:
    """Extract round contexts and ordered veto events with extractor-compatible keys."""
    counts: defaultdict[tuple[str, str], int] = defaultdict(int)
    active: dict[tuple[str, str], dict[str, Any]] = {}
    contexts: list[dict[str, Any]] = []
    veto: list[dict[str, Any]] = []
    rolled_back: set[tuple[str, str]] = set()
    with ZstdFile(Path(path), "rb") as stream:
        for line in stream:
            if not any(token in line for token in TOKENS):
                continue
            envelope = json.loads(line)
            series = str(envelope["seriesId"])
            for event in envelope.get("events", []):
                if not isinstance(event, dict):
                    continue
                kind = event.get("type")
                target = event.get("target", {})
                actor = event.get("actor", {})
                if kind in {"team-banned-map", "team-picked-map", "series-picked-map"}:
                    if isinstance(target, dict):
                        name = target.get("name", target.get("id"))
                        if isinstance(name, str) and name:
                            veto.append({"action": "ban" if kind == "team-banned-map" else
                                         "pick" if kind == "team-picked-map" else "decider",
                                         "team_id": str(actor.get("id")) if kind != "series-picked-map" and isinstance(actor, dict) and actor.get("id") is not None else None,
                                         "map": name.lower()})
                    continue
                if kind == "series-!started-game":
                    if isinstance(target, dict) and target.get("id") is not None:
                        rolled_back.add((series, str(target["id"])))
                    continue
                state = event.get(_SERIES_STATE_KEY, {})
                game = _current_game(state) if isinstance(state, dict) else None
                if game is None or game.get("id") is None:
                    continue
                key = (series, str(game["id"]))
                if kind == "round-started-freezetime":
                    counts[key] += 1
                    row = {"series_id": series, "game_id": key[1], "round_number": counts[key],
                           "ults": {}, "timeout": False, "defuse_begun": False, "buy_end": False}
                    contexts.append(row)
                    active[key] = row
                    continue
                row = active.get(key)
                if row is None:
                    continue
                if kind == "round-ended-freezetime":
                    row["ults"] = ready_ultimates(game, slots)
                    row["buy_end"] = True
                elif kind == "freezetime-started-timeout" and not row["buy_end"]:
                    row["timeout"] = True
                elif kind == "player-completed-beginDefuseBomb" and row["buy_end"]:
                    row["defuse_begun"] = True
    rounds = []
    for row in contexts:
        if (row["series_id"], row["game_id"]) not in rolled_back and row.pop("buy_end"):
            rounds.append(row)
    return {"rounds": rounds, "veto": veto}