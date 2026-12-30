"""OCR on generated receipt photos. Needs Tesseract; skipped (with a reason) when it is missing."""
import cv2
import numpy as np
import pytest
from app.pipeline.ocr import run_ocr as ocr_image
from app.pipeline.ocr import tesseract_version
from app.pipeline.preprocess import decode, estimate_skew, find_document, rotate
from app.pipeline.receipt import parse_lines as parse_receipt
from app.utils import merchant_key
from ml.receipts_synth import SHOPS, generate, make_receipt, render

needs_tesseract = pytest.mark.skipif(tesseract_version() is None, reason="Tesseract not installed")


def _clean_receipt_gray(seed=1):
    import random
    rng = random.Random(seed)
    lines, _ = make_receipt(rng, SHOPS[0])
    return cv2.cvtColor(np.asarray(render(lines, rng, clean=True)), cv2.COLOR_RGB2GRAY)


@pytest.mark.parametrize("angle", [-6.0, -2.5, 0.0, 3.0, 7.0])
def test_deskew_recovers_rotation(angle):
    gray = _clean_receipt_gray()
    tilted = rotate(gray, angle)
    est = estimate_skew(tilted)
    assert abs(est + angle) < 0.5, est          # estimate is the correction to apply
    assert abs(estimate_skew(rotate(tilted, est))) < 0.5


def test_find_document_on_photo():
    img_bytes, _ = generate(1, seed=5)[0]
    img = decode(img_bytes)
    corners = find_document(img)
    assert corners is not None
    h, w = img.shape[:2]
    area = cv2.contourArea(corners.astype(np.float32))
    assert 0.3 * h * w < area < 0.95 * h * w


def test_decode_rejects_garbage():
    with pytest.raises(ValueError):
        decode(b"not an image")


@needs_tesseract
def test_parse_accuracy_on_generated_receipts():
    data = generate(6, seed=7)
    hits = {"merchant": 0, "date": 0, "total": 0}
    for img, truth in data:
        out = parse_receipt(ocr_image(img)["lines"])["fields"]
        hits["merchant"] += merchant_key(out["merchant"]["value"]) == merchant_key(truth.merchant)
        hits["date"] += out["date"]["value"] == truth.date
        hits["total"] += out["total"]["value"] is not None and abs(out["total"]["value"] - truth.total) < 0.01
    # tolerance: allow one miss per field out of six
    assert all(v >= 5 for v in hits.values()), hits


def test_ocr_timeout_can_be_set_in_the_env_file(tmp_path):
    """It used to be read with os.getenv, so OCR_TIMEOUT_S in backend/.env did nothing."""
    from app.config import Settings
    env = tmp_path / ".env"
    env.write_text("OCR_TIMEOUT_S=120\n", encoding="utf-8")
    assert Settings(_env_file=env).ocr_timeout_s == 120
    assert Settings(_env_file=None).ocr_timeout_s == 30


@needs_tesseract
@pytest.mark.parametrize("angle", [90, 180, 270])
def test_a_turned_photo_is_read(angle):
    import io

    from app.pipeline.ocr import run_ocr
    from app.pipeline.receipt import parse_lines
    from ml.receipts_synth import generate
    from PIL import Image
    image, truth = generate(1, seed=55)[0][:2]
    buf = io.BytesIO()
    Image.open(io.BytesIO(image)).convert("RGB").rotate(angle, expand=True).save(buf, "JPEG", quality=92)
    r = run_ocr(buf.getvalue())
    assert r["turned"] in (90, 180, 270) and parse_lines(r["lines"])["fields"]["total"]["value"] == truth.total
    assert run_ocr(image)["turned"] == 0


@needs_tesseract
def test_a_photo_without_text_is_left_as_it_is():
    from app.pipeline.ocr import run_ocr
    blank = cv2.imencode(".jpg", np.full((900, 700, 3), 235, np.uint8))[1].tobytes()
    r = run_ocr(blank)
    assert r["turned"] == 0 and r["mean_conf"] < 55
