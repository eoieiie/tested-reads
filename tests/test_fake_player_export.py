"""Check that the demo export includes synthetic player rosters."""

from __future__ import annotations

import json
from pathlib import Path

from tools.make_fake_export import build_fake_export


def test_fake_export_includes_both_cloud9_rosters(tmp_path: Path) -> None:
    build_fake_export(tmp_path)
    index = json.loads((tmp_path / "index.json").read_text(encoding="utf-8"))

    for group, team in (("vct", "Cloud9"), ("gc", "Cloud9 GC")):
        path = tmp_path / index["players"][group]
        payload = json.loads(path.read_text(encoding="utf-8"))
        assert payload["group"] == group
        assert payload["team"] == team
        assert len(payload["roster"]) == 5
        assert all(player["agents"] for player in payload["roster"])
        assert all(player["lanes"] for player in payload["roster"])