"""Check that the demo export includes synthetic player rosters."""

from __future__ import annotations

import json
from pathlib import Path

from pipeline.callouts import load_callouts
from pipeline.export import _distinguish_utility_plans, export_data
from pipeline.extract import extract_series
from pipeline.zones import build_zones
from tools.make_fake_export import _write_callouts, build_fake_export
from tools.make_fake_series import make_fake_series


def test_fake_export_scopes_match_cube_and_operator_denominators(tmp_path: Path) -> None:
    """Export coverage for the selected cube and the full Operator population."""
    build_fake_export(tmp_path)
    index = json.loads((tmp_path / "index.json").read_text(encoding="utf-8"))
    team = next(entry for entry in index["groups"]["vct"] if entry["team"] == "Fake Bravo")
    payload = json.loads((tmp_path / "teams" / team["slug"] / "fakemapa.json").read_text(encoding="utf-8"))
    scope = payload["situations"]["scope"]
    cells = payload["situations"]["cells"]
    assert scope["matches"] == 1
    assert scope["start"] == scope["end"] == "2026-01-01"
    assert scope["defence"] == sum(cell[5] for cell in cells if cell[0] == "defence")
    assert scope["attack"] == sum(cell[5] for cell in cells if cell[0] == "attack")
    assert scope["defence"] > 0 and scope["attack"] > 0
    operator_scope = payload["operator_scope"]
    assert operator_scope["matches"] == 1
    assert operator_scope["start"] == operator_scope["end"] == "2026-01-01"
    assert operator_scope["rounds"] == payload["operator"]["defence_rounds"]["operator_n"]
    assert operator_scope["rounds"] > 0


def test_fake_export_includes_both_cloud9_rosters(tmp_path: Path) -> None:
    build_fake_export(tmp_path)
    index = json.loads((tmp_path / "index.json").read_text(encoding="utf-8"))

    bravo = next(team for team in index["groups"]["vct"] if team["team"] == "Fake Bravo")
    assert bravo["slug"] == "fake-bravo"
    assert all(team["team"] != "Fake Bravo" for team in index["groups"]["gc"])
    original = json.loads((tmp_path / "teams" / bravo["slug"] / "fakemapa.json").read_text(encoding="utf-8"))
    assert original["operator"] and original["players"]

    for group, team in (("vct", "Cloud9"), ("gc", "Cloud9 GC")):
        path = tmp_path / index["players"][group]
        payload = json.loads(path.read_text(encoding="utf-8"))
        assert payload["group"] == group
        assert payload["team"] == team
        assert len(payload["roster"]) == 5
        assert all(player["agents"] for player in payload["roster"])
        assert all(player["lanes"] for player in payload["roster"])


def test_distinguish_utility_plans_handles_repeated_names() -> None:
    """Keep even identical display names and pre-existing plans distinct."""
    plan = "If Agent casts Turret from A Main early, check A Main before you push."
    items = [
        {"player": "Player01", "plan": plan},
        {"player": "Player01", "plan": plan},
        {"player": "Player02", "plan": plan},
        {"player": "Player03", "plan": "If Agent (Player01) casts Turret from A Main early, check A Main before you push."},
    ]
    _distinguish_utility_plans(items)
    assert len({item["plan"] for item in items}) == len(items)
    assert all(item["plan"].count(".") == 1 for item in items)
    assert items[-1]["plan"] == "If Agent (Player01) casts Turret from A Main early, check A Main before you push."
    assert all(item["plan"].startswith("If Agent (") for item in items)


def test_fake_export_utility_plans_are_unique_per_team_map(tmp_path: Path) -> None:
    """Inspect a full export with supported synthetic reads, including duplicate agents."""
    source = tmp_path / "fake.zst"
    make_fake_series(source, games=2, rounds_per_game=90, maps=("fakemapa",))
    rounds = extract_series(source)
    callout_path = tmp_path / "callouts.json"
    _write_callouts(callout_path)
    callouts = load_callouts(callout_path)
    zones = build_zones(rounds, callouts)
    zones.pop("_failed", None)
    for row in rounds:
        row["series_id"] = f"fake-series-0{row['game_index'] + 1}"
        defenders = [(key, player) for key, player in row["players"].items() if player["side"] == "defender"]
        alpha_spot = defenders[0][1]["team_id"] == "fake-t1"
        if row["round_number"] % 10 == 0:
            alpha_spot = not alpha_spot
        x, y = (2_000, 2_800) if alpha_spot else (7_800, 7_200)
        for _, player in defenders[:2]:
            player["agent"] = "killjoy"
        row["casts"] = [
            {"player": defenders[0][0], "ability": "turret", "t": 10, "x": x, "y": y},
            {"player": defenders[1][0], "ability": "turret", "t": 10, "x": x, "y": y},
            {"player": defenders[0][0], "ability": "alarmbot", "t": 10, "x": x, "y": y},
        ]
    output = tmp_path / "export"
    export_data(
        rounds, zones, callouts, {}, {}, {"fake-series-01": "vct", "fake-series-02": "vct"},
        {series: {"event": "VCT Fake", "date": "2026-01-01"} for series in ("fake-series-01", "fake-series-02")}, output,
        validation_data={"vct": {"passed": ["c"], "features": {}}, "gc": {}},
    )
    profiles = sorted((output / "teams").glob("*/profile.json"))
    assert profiles and all("map_pool" in json.loads(path.read_text(encoding="utf-8")) for path in profiles)
    paths = sorted(path for path in (output / "teams").glob("*/*.json") if path.name != "profile.json")
    assert paths
    card_count = 0
    for path in paths:
        payload = json.loads(path.read_text(encoding="utf-8"))
        plans = [card["plan"] for card in payload["utility"]]
        card_count += len(plans)
        assert len(plans) == len(set(plans)), f"duplicate utility plans: {path}"
    assert card_count >= 3