"""Expenses without a paper bill (B3). Both endpoints only return drafts; saving goes through /api/expenses."""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field

from .. import ratelimit
from ..db import get_db
from ..security import current_user
from ..services import classifier
from ..services.sms import parse_sms, split_messages
from ..services.statements import StatementError, mark_duplicates, parse_statement
from ..utils import today

router = APIRouter(prefix="/api/import", tags=["import"])
MAX_CSV_BYTES = 1024 * 1024


class SmsIn(BaseModel):
    text: str = Field(min_length=1, max_length=20_000)


def _limit(user: dict) -> None:
    ratelimit.enforce(ratelimit.suggest_per_user, str(user["_id"]), "Too many imports in the last hour. Try again later.")


async def _with_category(db, user_id, rows: list[dict]) -> None:
    learned = {o["merchant_key"]: o["category"] async for o in db.merchant_overrides.find({"user_id": user_id})}
    for r in rows:
        r["category"] = await classifier.suggest(db, user_id, r["merchant"], learned=learned)


@router.post("/sms")
async def import_sms(body: SmsIn, user: dict = Depends(current_user)):
    """Paste one or more bank / UPI messages (empty line between them). Money received and other texts are ignored."""
    _limit(user)
    drafts, ignored = [], {"credits": 0, "other": 0}
    for message in split_messages(body.text)[:50]:
        p = parse_sms(message)
        if p is None:
            ignored["other"] += 1
        elif p["direction"] == "credit":
            ignored["credits"] += 1
        else:
            drafts.append({"merchant": p["merchant"], "amount": p["amount"], "date": p["date"] or today().isoformat(),
                           "date_found": p["date"] is not None, "payment_mode": p["payment_mode"]})
    db = get_db()
    await mark_duplicates(db, user["_id"], drafts)
    await _with_category(db, user["_id"], drafts)
    return {"drafts": drafts, "ignored": ignored}


@router.post("/csv")
async def import_csv(file: UploadFile = File(...), mapping: str | None = Form(None, max_length=500),
                     user: dict = Depends(current_user)):
    """Preview of a bank statement. Send `mapping` ({"date": 0, "description": 1, "debit": 4, ...}) to correct the columns."""
    _limit(user)
    data = await file.read(MAX_CSV_BYTES + 1)
    if len(data) > MAX_CSV_BYTES:
        raise HTTPException(413, "The file is larger than 1 MB. Export a shorter period.")
    try:
        chosen = json.loads(mapping) if mapping else None
        if chosen is not None and not isinstance(chosen, dict):
            raise ValueError
    except ValueError:
        raise HTTPException(422, "mapping must be a JSON object")
    try:
        out = parse_statement(data, chosen)
    except StatementError as e:
        raise HTTPException(422, str(e))
    db = get_db()
    await mark_duplicates(db, user["_id"], out["rows"])
    await _with_category(db, user["_id"], out["rows"])
    return out
