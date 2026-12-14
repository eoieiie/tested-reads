"""Exercise Cloud9 roster exports using generated fake series only."""

from __future__ import annotations

import copy
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from pipeline.export import export_data
from pipeline.extract import extract_series
from pipeline.history import team_map_history_rounds
from pipeline.roster import attack_lanes, habit_timelines, roster_history, roster_context, deduplicate_habits
from tools.make_fake_series import make_fake_series


_ZONES = {"fakemapa": {"sites": [{"letter": "A", "x": 0, "y": 0}, {"letter": "B", "x": 10000, "y": 10000}]}}
_CALLOUTS = {"fakemapa": {"transform": {"xm": 0.0001, "ym": 0.0001, "xa": 0, "ya": 0}, "callouts": []}}


def test_deduplicate_habits_preserves_distinct_windows_and_zones() -> None:
    base = {"map": "fakemapa", "agent": "jett", "zone": "A", "k": 9, "n": 10}
    habits = [
        {**base, "key": "fake|habit", "label": "Strong"},
        {**base, "key": "fake|t15", "label": "Defence at 0:15"},
        {**base, "key": "fake|t30", "label": "Defence at 0:30"},
        {**base, "key": "other|t15", "zone": "B", "label": "Defence at 0:15"},
    ]
    assert [item["key"] for item in deduplicate_habits(habits)] == ["fake|habit", "fake|t30", "other|t15"]


@pytest.fixture
def fake_rounds(tmp_path: Path) -> list[dict]:
    """Extract a deterministic fake match with distinct defensive zones."""
    source = tmp_path / "fake.zst"
    make_fake_series(source, seed=91, games=1, rounds_per_game=20, maps=("fakemapa",))
    rounds = extract_series(source)
    for index, row in enumerate(rounds):
        row["event"] = "VCT Fake"
        row["scheduled_start"] = "2026-01-01T00:00:00Z"
        for player_id, player in row["players"].items():
            cloud = player["team_id"] == "fake-t1"
            player["team_name"] = "Cloud9" if cloud else "Fake Bravo"
            player["side"] = "defender" if cloud == (index < 10) else "attacker"
            player["agent"] = "jett"
            for window in ("t15", "t30"):
                row["samples"][window][player_id] = [100, 100] if cloud else [9900, 9900]
        row["deaths"] = {}
    return rounds


def test_roster_context_counts_only_sampled_defence_and_latest_player_match(fake_rounds: list[dict]) -> None:
    roster, selected = roster_history(fake_rounds, "fake-t1", "all")
    selected[0]["samples"]["t15"].pop("fake-p01")
    context = roster_context(selected, "fake-t1", roster)
    assert context["fake-p01"] == {"last_match": "2026-01-01", "defence_samples": {"fakemapa": 9}}
    assert context["fake-p02"]["defence_samples"]["fakemapa"] == 10
    for row in selected:
        row["samples"]["t15"].pop("fake-p01", None)
    assert roster_context(selected, "fake-t1", roster)["fake-p01"]["defence_samples"] == {"fakemapa": 0}


def test_roster_history_uses_latest_eligible_match_and_last_ten_series(fake_rounds: list[dict]) -> None:
    rounds = []
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    for index in range(12):
        row = copy.deepcopy(fake_rounds[0])
        row.update(series_id=f"series-{index:02}", scheduled_start=(start + timedelta(days=index)).isoformat())
        for player in row["players"].values():
            if player["team_id"] == "fake-t1":
                player["agent"] = "raze" if index < 2 else ("omen" if index < 6 else "jett")
        if index < 11:
            del row["players"]["fake-p05"]
        rounds.append(row)
        if index == 2:
            rounds.extend(copy.deepcopy(row) for _ in range(4))
    roster, selected = roster_history(rounds, "fake-t1", "all")
    assert len(selected) == 16
    assert len(roster) == 5
    assert roster["fake-p01"]["agents"] == ["omen", "jett"]
    assert roster["fake-p05"]["agents"] == ["jett"]
    gc_rows = copy.deepcopy(rounds)
    for row in gc_rows:
        row["event"] = "Game Changers NA - Fake 2026"
    gc_rows[-1]["event"] = "Game Changers Championship 2026"
    gc_roster, gc_selected = roster_history(gc_rows, "fake-t1", "na2026")
    assert "fake-p05" not in gc_roster
    assert len(gc_selected) == 15
    assert roster_history(rounds, "missing", "all") == ({}, [])


def test_attack_lanes_apply_sample_threshold_alive_and_side(fake_rounds: list[dict]) -> None:
    roster, selected = roster_history(fake_rounds, "fake-t1", "all")
    for row in selected[10:15]:
        row["players"]["fake-p01"]["agent"] = "omen"
    lanes = attack_lanes(selected, "fake-t1", roster, _ZONES)
    assert lanes["fake-p01"]["fakemapa"] == {"site": "A", "n": 10, "share": 1.0}
    for row in selected[10:13]:
        row["deaths"]["fake-p01"] = 30
    assert attack_lanes(selected, "fake-t1", roster, _ZONES)["fake-p01"] == {}
    assert attack_lanes(selected, "fake-t1", roster, {})["fake-p01"] == {}


def test_habit_timelines_match_definitions_history_and_series_threshold(fake_rounds: list[dict]) -> None:
    rows = []
    info = {}
    for index, count in enumerate((4, 2, 4)):
        series = f"series-{index}"
        date = f"2026-01-0{index + 1}T00:00:00Z"
        info[series] = {"event": "Game Changers NA - Fake 2026", "scheduled_start": date}
        for source in fake_rounds[:count]:
            row = copy.deepcopy(source)
            row.update(series_id=series, scheduled_start=date, event=info[series]["event"])
            rows.append(row)
    selected = team_map_history_rounds(rows, "fake-t1", "fakemapa", "2026-01-03T00:00:00Z", "na2026")
    roster = {"fake-p01": {"name": "Player01", "agents": ["jett"]}}
    card = {"player": "Player01", "agent": "jett", "window": "t15", "top_zone": "A", "k": 6, "n": 6, "league_rate": 0.2}
    habit = {"player": "Player01", "agent": "jett", "zone": "A", "feature": "habit", "label": "Strong", "k": 6, "n": 6, "league_rate": 0.4}
    result = habit_timelines([("fakemapa", "fake-t1", selected, [card], [habit])], roster, _ZONES, info)
    assert {item["key"] for item in result["fake-p01"]} == {"fakemapa|Player01|jett|A|t15", "fakemapa|Player01|jett|A|habit"}
    entry = next(item for item in result["fake-p01"] if item["key"].endswith("|habit"))
    assert entry["label"] == "Strong" and entry["league_rate"] == 0.4
    assert (entry["k"], entry["n"]) == (6, 6)
    assert [(point["k"], point["n"]) for point in entry["series"]] == [(4, 4)]
    assert entry["by_event"] == [{"event": "Game Changers NA - Fake 2026", "k": 4, "n": 4}]
    assert sum(point["n"] for point in entry["series"]) == sum(event["n"] for event in entry["by_event"])
    reversed_entry = next(item for item in habit_timelines([("fakemapa", "fake-t1", list(reversed(selected)), [card], [habit])], roster, _ZONES, info)["fake-p01"] if item["key"].endswith("|habit"))
    assert reversed_entry == entry


def test_timeline_event_order_distinct_features_and_source_totals(fake_rounds: list[dict]) -> None:
    rows = []
    info = {}
    for index, (event, count) in enumerate((("Z early", 2), ("A later", 3), ("Z early", 3))):
        series = f"series-{index}"
        date = f"2026-02-0{index + 1}T00:00:00Z"
        info[series] = {"event": event, "scheduled_start": date}
        for number, source in enumerate(fake_rounds[:count]):
            row = copy.deepcopy(source)
            row.update(series_id=series, scheduled_start=date, event=event)
            if number == 0:
                row["samples"]["t15"]["fake-p01"] = [9900, 9900]
            rows.append(row)
    roster = {"fake-p01": {"name": "Player01", "agents": ["jett"]}}
    cards = [
        {"player": "Player01", "agent": "jett", "window": "t15", "top_zone": "A", "k": 5, "n": 8, "league_rate": 0.1},
        {"player": "Player01", "agent": "jett", "window": "t30", "top_zone": "A", "k": 8, "n": 8, "league_rate": 0.3},
    ]
    habits = [{"player": "Player01", "agent": "jett", "zone": "B", "feature": "habit", "label": "Lean", "k": 3, "n": 8, "league_rate": 0.25}]
    entries = habit_timelines([("fakemapa", "fake-t1", list(reversed(rows)), cards, habits)], roster, _ZONES, info)["fake-p01"]
    assert len(entries) == 3
    assert all(set(entry) == {"key", "map", "agent", "zone", "label", "k", "n", "league_rate", "by_event", "series"} for entry in entries)
    habit = next(entry for entry in entries if entry["key"].endswith("|habit"))
    assert habit["key"] == "fakemapa|Player01|jett|B|habit"
    assert (habit["label"], habit["k"], habit["n"], habit["league_rate"]) == ("Lean", 3, 8, 0.25)
    assert habit["by_event"] == [{"event": "A later", "k": 1, "n": 3}, {"event": "Z early", "k": 1, "n": 3}]
    assert [(point["event"], point["k"], point["n"]) for point in habit["series"]] == [("A later", 1, 3), ("Z early", 1, 3)]
    assert sum(point["k"] for point in habit["series"]) == sum(event["k"] for event in habit["by_event"])
    assert sum(point["n"] for point in habit["series"]) == sum(event["n"] for event in habit["by_event"])
    t30 = next(entry for entry in entries if entry["key"].endswith("|t30"))
    assert (t30["k"], t30["n"], t30["league_rate"]) == (8, 8, 0.3)
    assert sum(event["k"] for event in t30["by_event"]) == 6


def test_export_writes_roster_and_matches_exported_cards(fake_rounds: list[dict], tmp_path: Path) -> None:
    series_info = {"fake-series-01": {"event": "VCT Fake", "scheduled_start": "2026-01-01T00:00:00Z"}}
    metrics = {"vct": {"habits": [{"team": "Cloud9", "map": "fakemapa", "player": "Player01", "agent": "jett", "zone": "A", "k": 9, "n": 10, "league_k": 0, "league_n": 50}]}}
    destination = tmp_path / "export"
    export_data(fake_rounds, _ZONES, _CALLOUTS, metrics, {}, {"fake-series-01": "vct"}, series_info, destination)
    index = json.loads((destination / "index.json").read_text())
    document = json.loads((destination / index["players"]["vct"]).read_text())
    team = json.loads((destination / "teams" / "cloud9" / "fakemapa.json").read_text())
    assert set(document) == {"group", "team", "roster", "scope"}
    assert document["scope"] == {"matches": 1, "start": "2026-01-01", "end": "2026-01-01"}
    assert len(document["roster"]) == 5
    player = next(player for player in document["roster"] if player["player"] == "Player01")
    assert set(player) == {"player", "agents", "lanes", "habits", "last_match", "defence_samples"}
    assert player["last_match"] == "2026-01-01"
    assert player["defence_samples"] == {"fakemapa": 10}
    assert player["agents"] == ["jett"]
    assert player["lanes"]["fakemapa"]["n"] == 10
    assert team["players"] and team["habits"]
    for card in team["players"]:
        owner = next(item for item in document["roster"] if item["player"] == card["player"])
        assert any(item["key"] == f"fakemapa|{card['player']}|{card['agent']}|{card['top_zone']}|{card['window']}" and (item["k"], item["n"], item["league_rate"]) == (card["k"], card["n"], card["league_rate"]) for item in owner["habits"])
    for card in (card for card in team["players"] if card["player"] == "Player01"):
        entry = next(entry for entry in player["habits"] if entry["key"] == f"fakemapa|Player01|{card['agent']}|{card['top_zone']}|{card['window']}")
        assert (entry["k"], entry["n"]) == (card["k"], card["n"])
        assert entry["league_rate"] == card["league_rate"]
    habit_entry = next(entry for entry in player["habits"] if entry["key"].endswith("|habit"))
    assert (habit_entry["k"], habit_entry["n"]) == (team["habits"][0]["k"], team["habits"][0]["n"])
    assert habit_entry["label"] == team["habits"][0].get("label", "")
    assert habit_entry["league_rate"] == team["habits"][0]["league_rate"]
    assert "fake-p01" not in json.dumps(document)


def test_gc_export_timelines_use_the_same_pre_latest_history_as_team_cards(fake_rounds: list[dict], tmp_path: Path) -> None:
    rounds = []
    groups = {}
    info = {}
    for index in range(3):
        series = f"gc-series-{index}"
        date = f"2026-01-0{index + 1}T00:00:00Z"
        info[series] = {"event": "Game Changers NA - Fake 2026", "scheduled_start": date}
        groups[series] = "gc"
        for source in fake_rounds:
            row = copy.deepcopy(source)
            row.update(series_id=series, scheduled_start=date, event=info[series]["event"])
            for player in row["players"].values():
                if player["team_id"] == "fake-t1":
                    player["team_name"] = "Cloud9 GC"
            rounds.append(row)
    habit = {"team": "Cloud9 GC", "map": "fakemapa", "player": "Player01", "agent": "jett", "zone": "A", "k": 19, "n": 20, "league_k": 0, "league_n": 100}
    destination = tmp_path / "gc"
    export_data(rounds, _ZONES, _CALLOUTS, {"gc": {"habits": [habit]}}, {}, groups, info, destination)
    index = json.loads((destination / "index.json").read_text())
    player_data = json.loads((destination / index["players"]["gc"]).read_text())
    team = json.loads((destination / "teams" / "cloud9-gc" / "fakemapa.json").read_text())
    player = next(player for player in player_data["roster"] if player["player"] == "Player01")
    assert player["lanes"]["fakemapa"]["n"] == 30
    assert team["players"] and team["habits"]
    for card in (card for card in team["players"] if card["player"] == "Player01"):
        entry = next(entry for entry in player["habits"] if entry["key"] == f"fakemapa|Player01|{card['agent']}|{card['top_zone']}|{card['window']}")
        assert (entry["k"], entry["n"]) == (card["k"], card["n"]) == (20, 20)
        assert len(entry["series"]) == 2
        assert entry["by_event"][0]["n"] == 20
    assert next(entry for entry in player["habits"] if entry["key"].endswith("|habit"))["n"] == team["habits"][0]["n"]


def test_export_prunes_only_stale_known_player_files(fake_rounds: list[dict], tmp_path: Path) -> None:
    destination = tmp_path / "output"
    players = destination / "players"
    players.mkdir(parents=True)
    (players / "cloud9-gc.json").write_text("{}")
    (players / "unrelated.json").write_text("{}")
    info = {"fake-series-01": {"event": "VCT Fake", "scheduled_start": "2026-01-01T00:00:00Z"}}
    export_data(fake_rounds, _ZONES, _CALLOUTS, {}, {}, {"fake-series-01": "vct"}, info, destination)
    assert (players / "cloud9.json").is_file()
    assert json.loads((players / "cloud9-gc.json").read_text()) == {"team": "Cloud9 GC", "group": "gc", "roster": [], "scope": {"matches": 0, "start": None, "end": None}}
    assert (players / "unrelated.json").is_file()