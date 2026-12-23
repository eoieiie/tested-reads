"""Check that the committed fake demo has every file its index points to."""

from __future__ import annotations

import json
from pathlib import Path

_FAKE = Path(__file__).resolve().parents[1] / "web" / "public" / "data-fake"


def test_fake_demo_has_every_file_the_index_uses() -> None:
    """A fresh clone opens ?data=fake without generating anything."""
    index = json.loads((_FAKE / "index.json").read_text(encoding="utf-8"))
    paths = [f"players/{Path(path).name}" for path in index["players"].values()]
    for group in index["groups"].values():
        for team in group:
            for entry in team["maps"]:
                paths += [f"teams/{team['slug']}/{entry['map']}.json", f"maps/{entry['map']}.json"]
    missing = sorted({path for path in paths if not (_FAKE / path).is_file()})
    assert missing == []
    profiles = [json.loads(path.read_text(encoding="utf-8")) for path in _FAKE.glob("teams/*/profile.json")]
    assert all(profile["scope"]["matches"] for profile in profiles), "a fake team opens with no match"
