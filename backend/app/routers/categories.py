import json
from pathlib import Path

from fastapi import APIRouter, Depends, Request

from .. import ratelimit
from ..categories import CATEGORIES, MODEL_CATEGORIES, PAYMENT_MODES, UNCATEGORISED
from ..db import get_db
from ..pipeline.confidence import REVIEW_THRESHOLD
from ..pipeline.ocr import ocr_status
from ..pipeline.preprocess import PREPROCESS_VERSION
from ..pipeline.receipt import PARSER_VERSION
from ..schemas import SuggestIn
from ..security import current_user
from ..services import anomaly, classifier

router = APIRouter(prefix="/api/categories", tags=["categories"])
model_router = APIRouter(prefix="/api", tags=["model"])
EVALUATIONS = Path(__file__).resolve().parent.parent / "evaluations.json"  # written by experiments/publish.py


@router.get("")
async def list_categories():
    return {"categories": CATEGORIES, "model_categories": MODEL_CATEGORIES, "uncategorised": UNCATEGORISED,
            "payment_modes": PAYMENT_MODES}


@router.post("/suggest")
async def suggest(body: SuggestIn, request: Request, user: dict = Depends(current_user)):
    ratelimit.enforce(ratelimit.suggest_per_user, str(user["_id"]),
                      "Too many category suggestions in the last hour. Pick the category yourself for now.")
    ratelimit.enforce(ratelimit.suggest_per_ip, ratelimit.client_ip(request),
                      "Too many category suggestions from this network. Try again later.")
    return await classifier.suggest(get_db(), user["_id"], body.merchant, body.items)


@router.get("/overrides")
async def overrides(user: dict = Depends(current_user)):
    rows = await get_db().merchant_overrides.find({"user_id": user["_id"]}).sort("updated_at", -1).to_list(200)
    return [{"merchant": r["merchant"], "category": r["category"]} for r in rows]


@model_router.get("/model")
async def model_info():
    """Model card for the category model + metadata of the receipt pipeline + latest evaluation runs."""
    m = classifier.get_model()
    return {
        "category_model": m.info(),
        "receipt_pipeline": {
            "ocr": {k: v for k, v in ocr_status().items() if k != "cmd"},
            "preprocess_version": PREPROCESS_VERSION, "parser_version": PARSER_VERSION,
            "review_threshold": REVIEW_THRESHOLD, "method": "OpenCV preprocessing + Tesseract 5 + rule-based extraction",
        },
        "anomaly_rule": anomaly.RULE.__dict__,
        "evaluations": json.loads(EVALUATIONS.read_text(encoding="utf-8")),
        "notes": [
            "The category model is trained and evaluated on SYNTHETIC data only.",
            "Receipt extraction is evaluated on real Malaysian (SROIE) and Indonesian (CORD) receipts and on "
            "synthetic Indian receipts; no labelled Indian receipt set was available.",
        ],
    }
