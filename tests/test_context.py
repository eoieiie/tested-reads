"""Exercise context extraction using only generated fake streams."""

from pipeline.context import ability_slots, extract_context, ready_ultimates
from pipeline.extract import extract_series
from tools.make_fake_series import make_fake_series, make_fake_supplement


def test_ability_slots_from_fake_supplement(tmp_path):
    series = tmp_path / "series.zst"
    supplement = tmp_path / "supplement.zst"
    make_fake_series(series, games=1, rounds_per_game=1, include_context=True)
    make_fake_supplement(series, supplement, include_context=True)
    assert ability_slots([supplement])["fake-ultimate"] == "ULTIMATE"
    assert ability_slots([]) == {}


def test_ready_ultimates_counts_players_once():
    game = {"teams": [{"id": "fake-team", "players": [
        {"abilities": [{"name": "fake-ultimate", "ready": True},
                       {"name": "fake-ultimate", "ready": True}]},
        {"abilities": [{"name": "fake-ultimate", "ready": False}]},
        {"abilities": [{"name": "fake-other", "ready": True}]},
    ]}]}
    assert ready_ultimates(game, {"fake-ultimate": "ULTIMATE"}) == {"fake-team": 1}
    assert ready_ultimates(game, {}) == {"fake-team": 0}


def test_context_joins_extracted_rounds_and_events(tmp_path):
    series = tmp_path / "series.zst"
    make_fake_series(series, games=2, rounds_per_game=4, rollback_game=True, include_context=True)
    context = extract_context(series, {"fake-ultimate": "ULTIMATE"})
    extracted = extract_series(series)
    keys = lambda rows: {(r["series_id"], r["game_id"], r["round_number"]) for r in rows}
    assert keys(context["rounds"]) == keys(extracted)
    assert len(context["rounds"]) == 8
    assert [row["timeout"] for row in context["rounds"][:4]] == [True, False, True, False]
    assert [row["defuse_begun"] for row in context["rounds"][:4]] == [True, False, False, True]
    assert sorted(context["rounds"][0]["ults"].values()) == [2, 3]
    assert [entry["action"] for entry in context["veto"]] == ["ban", "pick", "decider"] * 2
    assert context["veto"][2]["team_id"] is None