"""Tests for fake-grid-v1 series generated for extraction checks."""

from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path

from compression.zstd import ZstdDecompressor

from pipeline.extract import backfill_sampling_gaps, extract_casts, extract_series, sampling_gap_quality
from tools.make_fake_series import make_fake_series, make_fake_supplement


def _read_events(path: Path) -> list[tuple[dict[str, object], dict[str, object]]]:
    """Return fake envelopes and events for extractor cross-checks."""
    text = ZstdDecompressor().decompress(path.read_bytes()).decode("utf-8")
    return [
        (envelope, event)
        for line in text.splitlines()
        for envelope in [json.loads(line)]
        for event in envelope["events"]
    ]


def test_extract_returns_rounds_samples_and_combat_fields(tmp_path: Path) -> None:
    source = tmp_path / "series.zst"
    make_fake_series(source, seed=41, games=2, rounds_per_game=4)

    rounds = extract_series(source)

    assert len(rounds) == 8
    assert [(item["game_index"], item["round_number"]) for item in rounds] == [
        (0, 1),
        (0, 2),
        (0, 3),
        (0, 4),
        (1, 1),
        (1, 2),
        (1, 3),
        (1, 4),
    ]
    assert [item["map"] for item in rounds[::4]] == ["fakemapa", "fakemapb"]

    first = rounds[0]
    assert first["series_id"] == "fake-series-01"
    assert isinstance(datetime.fromisoformat(first["started_at"].replace("Z", "+00:00")), datetime)
    assert isinstance(first["buy_end"], float)
    assert len(first["players"]) == 10
    assert all(
        {"name", "team_id", "team_name", "side", "agent", "has_operator", "loadout_value", "spawn", "money"}
        <= player.keys()
        for player in first["players"].values()
    )
    assert all(player["spawn"] is not None for player in first["players"].values())
    assert any(player["has_operator"] for player in rounds[2]["players"].values())

    source_events = _read_events(source)
    buy_end_event = next(
        event
        for envelope, event in source_events
        if envelope["correlationId"] == "fake-correlation-01-01"
        and event["type"] == "round-ended-freezetime"
    )
    buy_game = buy_end_event["seriesState"]["games"][-1]
    for team in buy_game["teams"]:
        for player in team["players"]:
            extracted_player = first["players"][player["id"]]
            assert extracted_player["name"] == player["name"]
            assert extracted_player["team_id"] == team["id"]
            assert extracted_player["team_name"] == team["name"]
            assert extracted_player["side"] == team["side"]
            assert extracted_player["agent"] == player["character"]["name"]
            assert extracted_player["has_operator"] == any(
                item["id"] == "operator" for item in player["inventory"]["items"]
            )
            assert extracted_player["loadout_value"] == player["loadoutValue"]

    first_kill_event = next(
        (envelope, event)
        for envelope, event in source_events
        if envelope["correlationId"] == "fake-correlation-01-01"
        and event["type"] == "player-killed-player"
    )
    buy_end_epoch = first["buy_end"]
    kill_epoch = datetime.fromisoformat(
        first_kill_event[0]["occurredAt"].replace("Z", "+00:00")
    ).timestamp()
    expected_offsets = {
        "t10": buy_end_epoch + 10,
        "t15": buy_end_epoch + 15,
        "t30": buy_end_epoch + 30,
        "t20": buy_end_epoch + 20,
        "t40": buy_end_epoch + 40,
        "fk5": kill_epoch + 5,
        "fk10": kill_epoch + 10,
        "p5": buy_end_epoch + first["plant_t"] + 5,
        "p10": buy_end_epoch + first["plant_t"] + 10,
        "p15": buy_end_epoch + first["plant_t"] + 15,
        "p20": buy_end_epoch + first["plant_t"] + 20,
    }
    for label, target_epoch in expected_offsets.items():
        assert label in first["samples"]
        assert first["samples"][label], label
        nearby_events = []
        for envelope, event in source_events:
            if envelope["correlationId"] != "fake-correlation-01-01":
                continue
            event_epoch = datetime.fromisoformat(
                envelope["occurredAt"].replace("Z", "+00:00")
            ).timestamp()
            positions = {
                player["id"]: [player["position"]["x"], player["position"]["y"]]
                for team in event["seriesState"]["games"][-1]["teams"]
                for player in team["players"]
                if "position" in player
            }
            distance = abs(event_epoch - target_epoch)
            if positions and distance <= 1:
                nearby_events.append((distance, positions))
        assert nearby_events
        closest_distance = min(distance for distance, _ in nearby_events)
        expected_positions = next(
            positions for distance, positions in nearby_events if distance == closest_distance
        )
        assert first["samples"][label] == expected_positions
    assert {"p5", "p10", "p15", "p20"} <= first["samples"].keys()
    assert first["first_kill"]["killer_side"] == "attacker"
    assert first["first_kill"]["t"] == first["kills"][0]["t"]
    assert first["deaths"][first["kills"][0]["victim"]] == first["kills"][0]["t"]
    assert first["kills"][0]["killer_xy"] is not None
    assert first["kills"][0]["victim_xy"] is not None
    assert first["plant"] is not None
    assert first["plant_t"] == 30.1
    assert first["planter"] in first["players"]
    assert first["defuse_t"] == 61.0
    assert first["explode_t"] is None
    assert rounds[3]["explode_t"] == 61.0
    assert rounds[1]["plant"] is None
    assert rounds[1]["plant_t"] is None
    assert rounds[1]["planter"] is None
    assert all(sum(round_data["score_before"].values()) == round_data["round_number"] - 1
               for round_data in rounds[:3])
    plant_centres = ((2200, 2400), (7600, 7600))
    assert min(
        ((first["plant"][0] - x) ** 2 + (first["plant"][1] - y) ** 2) ** 0.5
        for x, y in plant_centres
    ) <= 400
    assert first["kills"][0]["killer"] == first_kill_event[1]["actor"]["id"]
    assert first["kills"][0]["victim"] == first_kill_event[1]["target"]["id"]
    expected_buy_end = next(
        datetime.fromisoformat(envelope["occurredAt"].replace("Z", "+00:00")).timestamp()
        for envelope, event in source_events
        if envelope["correlationId"] == "fake-correlation-01-01"
        and event["type"] == "round-ended-freezetime"
    )
    assert buy_end_epoch == expected_buy_end
    start_state = next(
        event["seriesState"]["games"][-1]
        for envelope, event in source_events
        if envelope["correlationId"] == "fake-correlation-01-01"
        and event["type"] == "round-started-freezetime"
    )
    assert first["score_before"] == {
        team["side"]: team["score"] for team in start_state["teams"]
    }
    assert first["winner_side"] in {"attacker", "defender"}
    assert first["defuse_t"] is None or isinstance(first["defuse_t"], float)
    assert first["explode_t"] is None or isinstance(first["explode_t"], float)
    for team in start_state["teams"]:
        for player in team["players"]:
            assert first["players"][player["id"]]["money"] == player["money"]
    assert any(
        start_player["money"] != buy_player["money"]
        for start_team, buy_team in zip(start_state["teams"], buy_game["teams"])
        for start_player, buy_player in zip(start_team["players"], buy_team["players"])
    )
    winner = next(
        event
        for envelope, event in source_events
        if envelope["correlationId"] == "fake-correlation-01-01"
        and event["type"] == "team-won-round"
    )
    assert first["winner_side"] == next(
        team["side"] for team in start_state["teams"] if team["id"] == winner["actor"]["id"]
    )


def test_extract_casts_matches_rounds_and_uses_gap_fallback(tmp_path: Path) -> None:
    source = tmp_path / "series.zst"
    supplement = tmp_path / "supplement.jsonl.zst"
    make_fake_series(source, seed=3, games=1, rounds_per_game=3)
    make_fake_supplement(source, supplement, seed=5)

    rounds = extract_series(source)
    extract_casts(supplement, rounds)

    assert all("casts" in round_data for round_data in rounds)
    casts = [cast for round_data in rounds for cast in round_data["casts"]]
    assert casts
    assert all(set(cast) == {"t", "player", "ability", "slot", "x", "y"} for cast in casts)
    assert any(cast["t"] < 0 for cast in casts)
    assert all(-30 <= cast["t"] <= 60 for cast in casts)
    assert all(
        isinstance(cast["x"], (int, float)) and isinstance(cast["y"], (int, float))
        for cast in casts
    )
    assert rounds[0]["casts"][0]["t"] == -5.0
    supplement_rows = [
        json.loads(line)
        for line in ZstdDecompressor().decompress(supplement.read_bytes()).decode().splitlines()
    ]
    first_gap_cast = supplement_rows[0]
    first_regular_cast = supplement_rows[1]
    assert all(round_data["gap_exceeded"] is True for round_data in rounds)
    quality = sampling_gap_quality(rounds + [{}, {"gap_exceeded": False}])
    assert quality == {"gap_exceeded_rounds": 3, "gap_status_unknown_rounds": 1}
    assert rounds[0]["casts"][0]["x"] == first_gap_cast["frame_before"]["position"]["x"]
    assert rounds[0]["casts"][0]["y"] == first_gap_cast["frame_before"]["position"]["y"]
    assert rounds[0]["casts"][1]["x"] == first_regular_cast["interpolated"]["position"]["x"]
    assert rounds[0]["casts"][1]["y"] == first_regular_cast["interpolated"]["position"]["y"]
    assert all([cast["t"] for cast in round_data["casts"]] == [-5.0, 20.0] for round_data in rounds)
    saved_casts = [row["casts"] for row in rounds]
    for row in rounds:
        del row["gap_exceeded"]
    backfill_sampling_gaps(rounds, tmp_path, "missing.zst")
    assert sampling_gap_quality(rounds)["gap_status_unknown_rounds"] == 3
    backfill_sampling_gaps(rounds, tmp_path, supplement.name)
    assert sampling_gap_quality(rounds)["gap_exceeded_rounds"] == 3
    assert [row["casts"] for row in rounds] == saved_casts
    extract_casts(None, rounds)
    assert sampling_gap_quality(rounds)["gap_status_unknown_rounds"] == 3


def test_extract_excludes_rolled_back_game(tmp_path: Path) -> None:
    source = tmp_path / "rolled-back.zst"
    make_fake_series(source, seed=7, games=2, rounds_per_game=2, rollback_game=True)

    rounds = extract_series(source)

    assert len(rounds) == 4
    assert {round_data["game_id"] for round_data in rounds} == {"fake-game-01", "fake-game-02"}
    assert {round_data["game_index"] for round_data in rounds} == {0, 1}
