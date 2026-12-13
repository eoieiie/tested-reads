"""Check that the demo export includes synthetic player rosters."""

from __future__ import annotations

import json
from pathlib import Path

from tools.make_fake_export import build_fake_export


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