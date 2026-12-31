"""Shrink receipt photos before they go into GridFS: at most 1200 px on the long side and 250 kB (B4).

Atlas' free tier holds 512 MB in total. At about 1 MB per photo some 500 receipts filled it; at 250 kB or
less a printed bill is still easy to read. OCR never uses this copy: it reads the original upload.
"""
import io

from PIL import Image, ImageOps

MAX_BYTES = 250_000
LONG_SIDE = 1200


def shrink_jpeg(data: bytes, long_side: int = LONG_SIDE, max_bytes: int = MAX_BYTES) -> bytes:
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    out = b""
    for side, quality in ((long_side, 70), (long_side, 55), (long_side, 40), (900, 45), (700, 40), (500, 35)):
        copy = img.copy()
        copy.thumbnail((side, side), Image.LANCZOS)
        buf = io.BytesIO()
        copy.save(buf, "JPEG", quality=quality, optimize=True, progressive=True)
        out = buf.getvalue()
        if len(out) <= max_bytes:
            break
    return out
