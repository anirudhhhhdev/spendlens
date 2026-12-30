"""Receipt scanning. A scan stores the (shrunk) photo in GridFS with metadata.status = "pending";
saving an expense with that receipt_id marks it "attached". Pending scans are discarded by the user
(DELETE) or by the periodic cleanup after ORPHAN_RECEIPT_HOURS."""
from __future__ import annotations

import hashlib
import logging
from datetime import UTC, date, datetime, timedelta

from bson import ObjectId
from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response

from .. import ratelimit
from ..categories import UNCATEGORISED
from ..config import get_settings
from ..db import get_bucket, get_db
from ..money import to_paise
from ..pipeline.ocr import ocr_status, run_ocr
from ..pipeline.preprocess import decode, quality_issues
from ..pipeline.receipt import parse_lines
from ..security import current_user
from ..services import classifier, demo, duplicates
from ..services.images import shrink_jpeg
from ..services.pdf import read_pdf
from ..services.uploads import read_upload
from ..utils import oid

router = APIRouter(prefix="/api/receipts", tags=["receipts"])
log = logging.getLogger(__name__)


STORAGE_FULL = {"id": "storage_full", "status": "warn", "field": "image",
                "message": "Your photo storage is full, so this photo will not be kept. The details are saved as usual. "
                           "Delete old receipts to make room."}


def _empty_fields() -> dict:
    return {k: {"value": v, "confidence": 0.0, "source": "none"} for k, v in
            {"merchant": "", "date": None, "total": None, "tax": 0.0, "payment_mode": "Unknown"}.items()}


def quality_checks(quality: dict, corrections: list[dict], mean_conf: float | None = None) -> list[dict]:
    """Photo problems and low OCR confidence (retake hints) and OCR misreads that were repaired, in the same
    shape as the parser's validation checks so the review screen lists them together."""
    out = [{"id": f"photo_{i['code']}", "status": "warn", "field": "image", "message": i["message"]}
           for i in quality_issues(quality, mean_conf)]
    fixes = [c for c in corrections if c["kind"] != "spacing"]
    if fixes:
        shown = ", ".join(f"{c['from']} → {c['to']}" for c in fixes[:4])
        more = f" and {len(fixes) - 4} more" if len(fixes) > 4 else ""
        out.append({"id": "ocr_corrections", "status": "info", "field": "ocr",
                    "message": f"Fixed {len(fixes)} likely OCR misread{'s' if len(fixes) > 1 else ''}: {shown}{more}. "
                               "Check these values against the photo."})
    return out


def _process(data: bytes, kind: str, ocr_on: bool, saved_merchants: list[str]) -> tuple[bytes, dict | None]:
    """(photo to store, parsed receipt or None when nothing can be read). ValueError: not a usable file."""
    text_lines = None
    if kind == "application/pdf":
        text_lines, data = read_pdf(data)  # from here on `data` is the first page as an image
    else:
        decode(data)  # validates the image (format, pixel limit) before any work
    stored = shrink_jpeg(data)
    if text_lines is not None:
        parsed = parse_lines(text_lines, saved_merchants=saved_merchants)
        parsed["ocr"] = {"mean_conf": 100.0, "skew": 0.0, "turned": 0, "cropped": False,
                         "variant": "pdf text", "reads": 0, "ms": 0, "preview": None,
                         "lines": [{"text": ln.text, "conf": ln.conf} for ln in text_lines]}
        return stored, parsed
    if not ocr_on:
        return stored, None
    ocr = run_ocr(data, want_preview=True)
    parsed = parse_lines(ocr["lines"], saved_merchants=saved_merchants)
    parsed["checks"] = quality_checks(ocr["quality"], parsed["corrections"], ocr["mean_conf"]) + parsed["checks"]
    shown = ("mean_conf", "skew", "turned", "cropped", "variant", "reads", "ms", "timing_ms", "quality")
    parsed["ocr"] = {k: ocr[k] for k in shown} | {
        "corrections": parsed["corrections"], "lines": [{"text": ln.text, "conf": ln.conf} for ln in ocr["lines"]],
        "preview": ocr.get("preview")}
    return stored, parsed


@router.post("/scan", status_code=201)
async def scan(request: Request, file: UploadFile = File(...), user: dict = Depends(current_user)):
    s = get_settings()
    ratelimit.count_demo_write(user)
    # OCR is the heaviest thing this API does; limit it per account and per address (A8)
    ratelimit.enforce(ratelimit.scan_per_user, str(user["_id"]),
                      "You have scanned a lot of receipts in the last hour. Try again later, or add this one by hand.")
    ratelimit.enforce(ratelimit.scan_per_ip, ratelimit.client_ip(request),
                      "Too many scans from this network in the last hour. Try again later.")
    data, kind = await read_upload(file, s.max_upload_mb * 1024 * 1024)
    status = ocr_status()
    # shops this user has saved before are the best guess for a new receipt (B1)
    saved = (await get_db().expenses.distinct("merchant", {"user_id": user["_id"]}))[:500]
    try:
        stored, parsed = await run_in_threadpool(_process, data, kind, status["available"], saved)
    except ValueError as e:
        raise HTTPException(422, str(e))
    except RuntimeError as e:  # tesseract timeout / crash
        log.warning("OCR failed: %s", e)
        raise HTTPException(503, "Reading the receipt took too long. Try a smaller or sharper photo.")

    now, sha = datetime.now(UTC), hashlib.sha256(data).hexdigest()
    receipt_id, full = None, (await photo_usage(user["_id"]))["bytes"] + len(stored) > s.photo_quota_mb * 1024 * 1024
    if not full:
        receipt_id = await get_bucket().upload_from_stream(
            "receipt.jpg", stored,  # never the client's file name
            metadata={"user_id": user["_id"], "content_type": "image/jpeg", "original_type": kind,
                      "original_bytes": len(data), "uploaded_at": now, "status": "pending", "sha256": sha},
        )
    if user.get("is_demo"):
        await demo.trim_photos(get_db(), user)
    fields = parsed["fields"] if parsed else _empty_fields()
    items = parsed["items"] if parsed else []
    suggestion = await classifier.suggest(get_db(), user["_id"], fields["merchant"]["value"] or "",
                                          [i["name"] for i in items])
    if parsed is None:
        suggestion.update(confidence=0.0, status="unavailable", abstained=True, category=UNCATEGORISED,
                          detail="OCR is off, so there is no text to classify yet.")
    day = fields["date"]["value"]
    same = await duplicates.find(get_db(), user["_id"], merchant=fields["merchant"]["value"] or "",
                                 paise=to_paise(fields["total"]["value"]) or None, day=date.fromisoformat(day) if day else None,
                                 bill_no=parsed["details"]["bill_no"]["value"] if parsed else None, sha=sha)
    # confidences only: never what the bill says
    log.info("scan stored=%dB ocr=%s fields=%s", len(stored), status["available"],
             {k: v["confidence"] for k, v in fields.items()})
    return {
        "receipt_id": str(receipt_id) if receipt_id else None,
        "source_type": "pdf" if kind == "application/pdf" else "photo",
        "ocr_available": parsed is not None,
        "fields": fields,
        "details": parsed["details"] if parsed else None,
        "duplicates": same,
        "items": items,
        "category": suggestion,
        "checks": ([STORAGE_FULL] if full else []) + (parsed["checks"] if parsed else []),
        "review_threshold": parsed["review_threshold"] if parsed else 0.6,
        "parser_version": parsed["parser_version"] if parsed else None,
        "ocr": parsed["ocr"] if parsed else None,
        "stored_bytes": 0 if full else len(stored),
        "expires_hours": s.orphan_receipt_hours,
    }


async def photo_usage(user_id) -> dict:
    rows = await get_db()["receipts.files"].aggregate([
        {"$match": {"metadata.user_id": user_id}},
        {"$group": {"_id": None, "bytes": {"$sum": "$length"}, "photos": {"$sum": 1}}}]).to_list(1)
    return {"bytes": rows[0]["bytes"], "photos": rows[0]["photos"]} if rows else {"bytes": 0, "photos": 0}


@router.get("/usage")
async def usage(user: dict = Depends(current_user)):
    """How much photo storage this account uses, for the meter in the UI."""
    return await photo_usage(user["_id"]) | {"quota_bytes": get_settings().photo_quota_mb * 1024 * 1024}


async def _owned(receipt_id: str, user) -> dict:
    doc = await get_db()["receipts.files"].find_one({"_id": oid(receipt_id), "metadata.user_id": user["_id"]})
    if not doc:
        raise HTTPException(404, "Receipt not found")
    return doc


@router.get("/{receipt_id}/image")
async def image(receipt_id: str, user: dict = Depends(current_user)):
    doc = await _owned(receipt_id, user)
    stream = await get_bucket().open_download_stream(ObjectId(doc["_id"]))
    data = await stream.read()
    return Response(data, media_type="image/jpeg",
                    headers={"Cache-Control": "private, max-age=86400", "X-Content-Type-Options": "nosniff"})


@router.delete("/{receipt_id}", status_code=204)
async def discard(receipt_id: str, user: dict = Depends(current_user)):
    """Throw away a scan that was not saved. Attached receipts are deleted with their expense instead."""
    doc = await _owned(receipt_id, user)
    if (doc.get("metadata") or {}).get("status") != "pending":
        raise HTTPException(409, "This receipt belongs to a saved expense; delete the expense instead")
    await get_bucket().delete(doc["_id"])


async def mark_attached(receipt_oid) -> None:
    await get_db()["receipts.files"].update_one({"_id": receipt_oid}, {"$set": {"metadata.status": "attached"}})


async def cleanup_orphans(hours: int | None = None) -> int:
    """Delete pending scans older than `hours`. Returns how many were removed."""
    hours = get_settings().orphan_receipt_hours if hours is None else hours
    cutoff = datetime.now(UTC) - timedelta(hours=hours)
    bucket = get_bucket()
    removed = 0
    async for doc in get_db()["receipts.files"].find(
            {"metadata.status": "pending", "metadata.uploaded_at": {"$lt": cutoff}}, {"_id": 1}):
        try:
            await bucket.delete(doc["_id"])
            removed += 1
        except Exception:  # already gone
            pass
    if removed:
        log.info("removed %d orphan receipt image(s)", removed)
    return removed
