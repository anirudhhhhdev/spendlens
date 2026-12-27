"""B6: corrections only reach the shared model offline, as votes of distinct people, and never make it worse."""
import json
import shutil

import pytest
from ml import retrain as rt
from ml.evaluate_classifier import CARD, MODEL


def _c(user, merchant, category, at="2026-01-01"):
    return {"user_id": user, "merchant": merchant, "text": merchant, "category": category, "created_at": at}


def test_one_person_cannot_steer_the_model():
    assert rt.aggregate([_c("u1", "Zomato", "Travel", f"2026-01-{d:02d}") for d in range(1, 29)]) == []


def test_two_people_who_agree_count_and_repeats_do_not():
    rows = [_c("u1", "Zorba Yoga", "Health"), _c("u1", "zorba  yoga", "Health"), _c("u2", "Zorba Yoga", "Health")]
    [a] = rt.aggregate(rows)
    assert (a["merchant"], a["category"], a["users"]) == ("zorba yoga", "Health", 2)


def test_disagreement_is_ignored_and_latest_vote_wins():
    split = [_c("a", "Hub", "Travel"), _c("b", "Hub", "Travel"), _c("c", "Hub", "Shopping"), _c("d", "Hub", "Shopping")]
    assert rt.aggregate(split) == []
    changed = [_c("a", "Hub", "Shopping", "2026-01-01"), _c("a", "Hub", "Travel", "2026-02-01"), _c("b", "Hub", "Travel")]
    assert rt.aggregate(changed)[0]["category"] == "Travel"


@pytest.fixture
def model_copy(tmp_path):
    path = tmp_path / "category_model.joblib"
    shutil.copy(MODEL, path)
    shutil.copy(CARD, tmp_path / "category_model.card.json")
    return path


ROWS = [_c("a", "Zorba Yoga Studio", "Health"), _c("b", "Zorba Yoga Studio", "Health")]


def test_ships_a_new_version_when_not_worse(model_copy, tmp_path, monkeypatch):
    monkeypatch.setattr(rt, "compare", lambda *a: {"before": {"macro_f1": 0.7}, "after": {"macro_f1": 0.7}})
    r = rt.retrain(ROWS, model_path=model_copy, results=tmp_path / "res")
    card = json.loads((tmp_path / "category_model.card.json").read_text(encoding="utf-8"))
    assert r["shipped"] and card["version"] == r["new_version"] != r["previous_version"]
    assert list((tmp_path / "res").glob("*/metrics.json"))


def test_refuses_a_worse_model(model_copy, tmp_path, monkeypatch):
    before = model_copy.read_bytes()
    monkeypatch.setattr(rt, "compare", lambda *a: {"before": {"macro_f1": 0.7}, "after": {"macro_f1": 0.69}})
    r = rt.retrain(ROWS, model_path=model_copy, results=tmp_path / "res")
    assert not r["shipped"] and "refused" in r["reason"] and model_copy.read_bytes() == before


def test_real_comparison_runs():
    r = rt.compare(rt.aggregate(ROWS), json.loads(CARD.read_text(encoding="utf-8")))
    assert r["held_out_rows"] > 2000 and 0.5 < r["before"]["macro_f1"] <= 1 and r["corrections_compared"] == 1
