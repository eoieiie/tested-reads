"""Tests for deterministic fake event stream generation."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from compression.zstd import ZstdDecompressor

from tools.make_fake_series import make_fake_series

_ROOT = Path(__file__).resolve().parents[1]


def _read_envelopes(path: Path) -> list[dict[str, object]]:
    data = ZstdDecompressor().decompress(path.read_bytes()).decode("utf-8")
    return [json.loads(line) for line in data.splitlines()]


def test_fake_series_contains_required_events_and_state(tmp_path: Path) -> None:
    destination = tmp_path / "sample.zst"
    make_fake_series(destination, seed=4, rounds_per_game=6)
    envelopes = _read_envelopes(destination)

    assert envelopes
    assert all(envelope["_fake"] == "fake-grid-v1" for envelope in envelopes)
    assert all(
        {"id", "correlationId", "occurredAt", "seriesId", "sequenceNumber", "events"}
        <= envelope.keys()
        for envelope in envelopes
    )
    assert [envelope["sequenceNumber"] for envelope in envelopes] == list(range(1, len(envelopes) + 1))
    assert all(
        left["occurredAt"] < right["occurredAt"]
        for left, right in zip(envelopes, envelopes[1:])
    )
    events = [event for envelope in envelopes for event in envelope["events"]]
    event_types = {event["type"] for event in events}
    assert event_types == {
        "round-started-freezetime",
        "round-ended-freezetime",
        "player-used-ability",
        "player-damaged-player",
        "player-killed-player",
        "player-completed-plantBomb",
        "game-ended-round",
    }
    assert all(
        event["type"] == f"{event['actor']['type']}-{event['action']}-{event['target']['type']}"
        for event in events
    )
    assert all(
        {"id", "type", "actor", "action", "target", "seriesState", "seriesStateDelta", "includesFullState"}
        <= event.keys()
        for event in events
    )

    partial_events = [event for event in events if not event["includesFullState"]]
    assert partial_events
    assert all(
        len(event["seriesState"]["players"]) == 10
        and all("position" in player for player in event["seriesState"]["players"])
        for event in partial_events
    )
    freezetime_states = [
        event["seriesState"] for event in events if event["type"] == "round-ended-freezetime"
    ]
    first_team_sides = {team["id"]: team["side"] for team in freezetime_states[0]["teams"]}
    second_half_sides = {team["id"]: team["side"] for team in freezetime_states[3]["teams"]}
    assert first_team_sides == {"fake-t1": "attacker", "fake-t2": "defender"}
    assert second_half_sides == {"fake-t1": "defender", "fake-t2": "attacker"}
    assert {team["id"]: team["name"] for team in freezetime_states[0]["teams"]} == {
        "fake-t1": "Fake Alpha",
        "fake-t2": "Fake Bravo",
    }
    assert all(
        len(state["players"]) == 10
        and {player["id"] for player in state["players"]}
        == {f"fake-p{index:02d}" for index in range(1, 11)}
        and {player["name"] for player in state["players"]}
        == {f"Player{index:02d}" for index in range(1, 11)}
        and all(
            "inventory" in player
            and "items" in player["inventory"]
            and "loadoutValue" in player
            and "character" in player
            and "position" in player
            for player in state["players"]
        )
        for state in freezetime_states
    )
    assert any(
        player["side"] == "defender"
        and any(item["id"] == "operator" for item in player["inventory"]["items"])
        for state in freezetime_states
        for player in state["players"]
    )
    assert all(envelope["occurredAt"].endswith("Z") for envelope in envelopes)

    per_round: dict[str, list[str]] = {}
    for envelope in envelopes:
        per_round.setdefault(envelope["correlationId"], []).append(envelope["events"][0]["type"])
    for event_types_in_round in per_round.values():
        assert event_types_in_round[:2] == ["round-started-freezetime", "round-ended-freezetime"]
        assert event_types_in_round[-1] == "game-ended-round"
        assert event_types_in_round.count("player-used-ability") == 3
        assert event_types_in_round.count("player-damaged-player") == 3
        assert event_types_in_round.count("player-killed-player") == 1


def test_fake_series_is_deterministic_for_seed(tmp_path: Path) -> None:
    first = tmp_path / "first.zst"
    second = tmp_path / "second.zst"
    different = tmp_path / "different.zst"
    make_fake_series(first, seed=23, rounds_per_game=2)
    make_fake_series(second, seed=23, rounds_per_game=2)
    make_fake_series(different, seed=24, rounds_per_game=2)

    assert first.read_bytes() == second.read_bytes()
    assert first.read_bytes() != different.read_bytes()


def test_fake_series_cli_and_invalid_dimensions(tmp_path: Path) -> None:
    destination = tmp_path / "cli.zst"
    result = subprocess.run(
        [
            str(_ROOT / ".venv/bin/python"),
            str(_ROOT / "tools/make_fake_series.py"),
            str(destination),
            "--seed",
            "7",
            "--games",
            "2",
            "--rounds-per-game",
            "1",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert len(_read_envelopes(destination)) >= 2 * 6
    with pytest.raises(ValueError):
        make_fake_series(tmp_path / "invalid.zst", games=0)