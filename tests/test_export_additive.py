"""Checks for preserving existing exported JSON values."""

import json
from types import SimpleNamespace

from tools.check_export_additive import check_exports, compare_values, count_new_files, main


def test_compare_values_checks_nested_objects_and_arrays():
    assert compare_values({"a": [{"b": 1}]}, {"a": [{"b": 1, "c": 2}], "d": 3}) == (True, 2)
    assert not compare_values({"a": [1]}, {"a": [2]})[0]
    assert not compare_values({"a": 1}, {})[0]
    assert not compare_values([1], [1, 2])[0]
    assert not compare_values(True, 1)[0]


def test_check_exports_against_temporary_json(tmp_path, monkeypatch, capsys):
    path = tmp_path / "web/public/data/example.json"
    path.parent.mkdir(parents=True)
    committed = json.dumps({"items": [{"value": 4}]}).encode()
    def fake_run(args, **kwargs):
        """Return a committed fake document without creating a Git commit."""
        if args[1] == "rev-parse":
            return SimpleNamespace(stdout=str(tmp_path))
        if args[1] == "ls-tree":
            return SimpleNamespace(stdout="web/public/data/example.json\n")
        return SimpleNamespace(stdout=committed)
    monkeypatch.setattr("tools.check_export_additive.subprocess.run", fake_run)
    path.write_text(json.dumps({"items": [{"value": 4, "new": 5}]}))
    assert check_exports(tmp_path) == (1, 1, 0)
    monkeypatch.chdir(tmp_path)
    assert main() == 0
    assert "files compared: 1, new keys: 1, failures: 0" in capsys.readouterr().out
    path.write_text(json.dumps({"items": [{"value": 5}]}))
    assert check_exports(tmp_path) == (1, 0, 1)
    path.unlink()
    assert check_exports(tmp_path) == (1, 0, 1)


def test_count_new_files_counts_profiles_without_listing_names(tmp_path, monkeypatch):
    old = tmp_path / "web/public/data/old.json"
    profile = tmp_path / "web/public/data/teams/example/profile.json"
    extra = tmp_path / "web/public/data/maps/extra.json"
    for path in (old, profile, extra):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{}", encoding="utf-8")
    monkeypatch.setattr("tools.check_export_additive.subprocess.run", lambda *args, **kwargs: SimpleNamespace(stdout="web/public/data/old.json\n"))
    assert count_new_files(tmp_path) == (2, 1)