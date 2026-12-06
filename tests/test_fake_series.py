"""Tests for deterministic fake event stream generation."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from compression.zstd import ZstdDecompressor

from tools.make_fake_series import make_fake_series, make_fake_supplement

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
        "player-collected-item",
        "player-completed-plantBomb",
        "player-completed-defuseBomb",
        "player-completed-explodeBomb",
        "team-won-round",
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
    partial_counts: dict[str, int] = {}
    for envelope in envelopes:
        partial_counts[envelope["correlationId"]] = partial_counts.get(
            envelope["correlationId"], 0
        ) + sum(not event["includesFullState"] for event in envelope["events"])
    assert all(8 <= count <= 20 for count in partial_counts.values())
    assert all(
        len(event["seriesState"]["games"]) == 1
        and len(
            [
                player
                for team in event["seriesState"]["games"][-1]["teams"]
                for player in team["players"]
            ]
        )
        == 10
        and all(
            "position" in player
            for team in event["seriesState"]["games"][-1]["teams"]
            for player in team["players"]
        )
        for event in partial_events
    )
    freezetime_states = [
        event["seriesState"] for event in events if event["type"] == "round-ended-freezetime"
    ]
    first_teams = freezetime_states[0]["games"][-1]["teams"]
    second_half_teams = freezetime_states[3]["games"][-1]["teams"]
    first_team_sides = {team["id"]: team["side"] for team in first_teams}
    second_half_sides = {team["id"]: team["side"] for team in second_half_teams}
    assert first_team_sides == {"fake-t1": "attacker", "fake-t2": "defender"}
    assert second_half_sides == {"fake-t1": "defender", "fake-t2": "attacker"}
    assert {team["id"]: team["name"] for team in first_teams} == {
        "fake-t1": "Fake Alpha",
        "fake-t2": "Fake Bravo",
    }
    assert all(
        len([player for team in state["games"][-1]["teams"] for player in team["players"]]) == 10
        and {player["id"] for team in state["games"][-1]["teams"] for player in team["players"]}
        == {f"fake-p{index:02d}" for index in range(1, 11)}
        and {player["name"] for team in state["games"][-1]["teams"] for player in team["players"]}
        == {f"Player{index:02d}" for index in range(1, 11)}
        and all(
            "inventory" in player
            and "items" in player["inventory"]
            and "loadoutValue" in player
            and "character" in player
            and "position" in player
            for team in state["games"][-1]["teams"]
            for player in team["players"]
        )
        for state in freezetime_states
    )
    assert any(
        team["side"] == "defender"
        and any(
            any(item["id"] == "operator" for item in player["inventory"]["items"])
            for player in team["players"]
        )
        for state in freezetime_states
        for team in state["games"][-1]["teams"]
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
        assert event_types_in_round.count("player-collected-item") >= 1


def test_fake_series_uses_full_grid_game_schema_and_map_cycle(tmp_path: Path) -> None:
    destination = tmp_path / "schema.zst"
    make_fake_series(destination, seed=13, games=3, rounds_per_game=3, maps=("alpha", "beta"))
    events = [event for envelope in _read_envelopes(destination) for event in envelope["events"]]
    buy_states = [event["seriesState"] for event in events if event["type"] == "round-ended-freezetime"]

    assert len(buy_states) == 9
    first_state = buy_states[0]
    assert set(first_state) == {"id", "games"}
    games = [state["games"][-1] for state in buy_states]
    assert [game["map"]["name"] for game in games[::3]] == ["alpha", "beta", "alpha"]
    for game in games:
        assert {"id", "sequenceNumber", "started", "finished", "map", "teams"} <= game.keys()
        assert {"min", "max"} == set(game["map"]["bounds"])
        assert len(game["teams"]) == 2
        assert all(len(team["players"]) == 5 for team in game["teams"])
        assert all(
            {"id", "name", "character", "inventory", "loadoutValue", "position", "alive"}
            <= player.keys()
            for team in game["teams"]
            for player in team["players"]
        )
    for index in range(0, len(buy_states), 3):
        assert len(buy_states[index]["games"]) == index // 3 + 1
        assert all(game["finished"] for game in buy_states[index]["games"][:-1])
        assert buy_states[index]["games"][-1]["started"] is True
        assert buy_states[index]["games"][-1]["finished"] is False
    assert all(len(envelope["events"]) == 1 for envelope in _read_envelopes(destination))


def test_fake_series_rollback_game_option_emits_rollback_events(tmp_path: Path) -> None:
    destination = tmp_path / "rollback.zst"
    make_fake_series(destination, seed=2, games=1, rounds_per_game=1, rollback_game=True)
    events = [event for envelope in _read_envelopes(destination) for event in envelope["events"]]

    assert [event["type"] for event in events[:2]] == [
        "series-started-game",
        "series-!started-game",
    ]
    assert events[0]["target"]["id"] == events[1]["target"]["id"]
    rollback_game = events[0]["seriesState"]["games"][-1]
    assert len(rollback_game["teams"]) == 2
    assert all(len(team["players"]) == 5 for team in rollback_game["teams"])
    assert any(event["type"] == "round-started-freezetime" for event in events)


def test_fake_series_is_deterministic_for_seed(tmp_path: Path) -> None:
    first = tmp_path / "first.zst"
    second = tmp_path / "second.zst"
    different = tmp_path / "different.zst"
    make_fake_series(first, seed=23, rounds_per_game=2)
    make_fake_series(second, seed=23, rounds_per_game=2)
    make_fake_series(different, seed=24, rounds_per_game=2)

    assert first.read_bytes() == second.read_bytes()
    assert first.read_bytes() != different.read_bytes()


def test_fake_supplement_contains_schema_and_gap_casts(tmp_path: Path) -> None:
    series = tmp_path / "series.zst"
    supplement = tmp_path / "supplement.jsonl.zst"
    make_fake_series(series, games=1, rounds_per_game=2)
    make_fake_supplement(series, supplement, seed=2)
    rows = [
        json.loads(line)
        for line in ZstdDecompressor().decompress(supplement.read_bytes()).decode().splitlines()
    ]

    assert len(rows) == 4
    assert all(
        {
            "series_id", "game_id", "grid_event_id", "in_grid", "occurred_at",
            "player_id", "ability", "slot", "charges_consumed", "frame_before",
            "frame_after", "interpolated", "quality",
        }
        == row.keys()
        for row in rows
    )
    assert {row["quality"] for row in rows} == {"gap_exceeded", "interpolated"}
    assert any(row["occurred_at"] < "2026-01-01T00:00:15" for row in rows)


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