"""The numbers on the Models page are the saved results, and they ship with the API."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_published_scores_match_the_saved_results(client, auth_headers):
    sys.path.insert(0, str(ROOT))
    from experiments.publish import OUT, build
    assert json.loads(OUT.read_text(encoding="utf-8")) == build(), "run: python -m experiments.publish"
    assert OUT.is_relative_to(ROOT / "backend")  # the Docker image contains only backend/
    shown = client.get("/api/model", headers=auth_headers).json()["evaluations"]
    assert shown["receipts_real_sroie"]["run_id"] == "sroie_main_parser14-20261227"
    assert shown["receipts_synthetic_test"]["synthetic"] is True


def test_overview_says_when_there_is_too_little_history(client, new_user):
    for i in range(6):
        assert client.get("/api/insights/overview?month=2026-11", headers=new_user).json()["anomalies_ready"] is False
        client.post("/api/expenses", headers=new_user,
                    json={"merchant": "Chai Point", "amount": 40 + i, "date": "2026-11-05", "category": "Food & Dining"})
    assert client.get("/api/insights/overview?month=2026-11", headers=new_user).json()["anomalies_ready"] is True
