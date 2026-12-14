"""Exercise context extraction using only generated fake streams."""

import json

from pipeline.context import ability_slots, extract_context, ready_ultimates
from pipeline.extract import extract_series
from pipeline.jobs.context_job import main as context_job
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


def test_context_job_checks_join_and_writes_private_outputs(tmp_path, monkeypatch, capsys):
    data = tmp_path / "data"
    work = tmp_path / "work"
    (data / "val").mkdir(parents=True)
    (data / "val-ability-supplements").mkdir()
    (work / "rounds").mkdir(parents=True)
    series = data / "val" / "fake.zst"
    supplement = data / "val-ability-supplements" / "fake.jsonl.zst"
    make_fake_series(series, games=1, rounds_per_game=4, include_context=True)
    make_fake_supplement(series, supplement, include_context=True)
    (data / "val" / "series.csv").write_text(
        "series_id,event,file\nfake-series-01,VCT Americas,fake.zst\n", encoding="utf-8"
    )
    rounds = extract_series(series)
    rounds_path = work / "rounds" / "fake-series-01.json"
    rounds_path.write_text(json.dumps(rounds), encoding="utf-8")
    monkeypatch.setenv("STL_DATA_DIR", str(data))
    monkeypatch.setenv("C9_WORK_DIR", str(work))
    assert context_job() == 0
    output = capsys.readouterr().out
    assert "all.context_join_rate\tfloat\t1.0000" in output
    assert "all.veto_series_vct\tint\t1" in output
    assert json.loads((work / "ability_slots.json").read_text())["fake-ultimate"] == "ULTIMATE"
    assert len(json.loads((work / "context.json").read_text())["fake-series-01"]["rounds"]) == 4
    second = data / "val" / "second.zst"
    make_fake_series(second, games=1, rounds_per_game=1, include_context=True)
    (data / "val" / "series.csv").write_text(
        "series_id,event,file\nfake-series-01,VCT Americas,fake.zst\n"
        "fake-series-02,VCT Americas,second.zst\n", encoding="utf-8"
    )
    assert context_job() == 0
    assert "all.context_series\tint\t2" in capsys.readouterr().out
    rounds[0]["round_number"] = 999
    rounds_path.write_text(json.dumps(rounds), encoding="utf-8")
    assert context_job() == 2
    assert "all.context_join_rate\tfloat\t0.7500" in capsys.readouterr().out