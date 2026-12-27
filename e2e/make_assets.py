"""Builds the public images from the running app: demo.gif (landing page, README), og.png and the app icons.

    ./e2e/run_e2e.sh            # or start both servers yourself
    python e2e/make_assets.py   # with the servers running on BASE_URL

Everything shown is the real app; the bill is computer-generated (labelled so where it is used).
"""
from __future__ import annotations

import base64
import io
import os
import random
import sys
import tempfile
import uuid
from datetime import date
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
from ml.receipts_synth import SHOPS, make_receipt, render  # noqa: E402

BASE = os.environ.get("BASE_URL", "http://127.0.0.1:5174")
PUBLIC = ROOT / "frontend" / "public"


def icons(browser) -> None:
    svg = (PUBLIC / "favicon.svg").read_text(encoding="utf-8")
    for name, size, pad in (("icon-192", 192, 0), ("icon-512", 512, 0), ("icon-maskable-512", 512, 0.14)):
        page = browser.new_page(viewport={"width": size, "height": size})
        bg = "#1f4d3a" if pad else "transparent"
        inner = round(size * (1 - 2 * pad))
        page.set_content(f"<style>body{{margin:0;background:{bg};display:grid;place-items:center;height:100vh}}"
                         f"svg{{width:{inner}px;height:{inner}px}}</style>{svg}")
        page.screenshot(path=str(PUBLIC / f"{name}.png"), omit_background=True)
        page.close()


def og(browser, bill: Path) -> None:
    img = base64.b64encode(bill.read_bytes()).decode()
    page = browser.new_page(viewport={"width": 1200, "height": 630})
    page.goto(BASE)  # for the app's own fonts and colours
    page.evaluate("""img => { document.body.innerHTML = `
      <div style="height:630px;display:grid;grid-template-columns:1fr 400px;overflow:hidden;background:var(--paper)">
        <div style="padding:64px 40px 56px 72px;display:flex;flex-direction:column;justify-content:space-between">
          <div style="font:600 34px var(--serif)">SpendLens</div>
          <div style="font:500 66px/1.05 var(--serif);letter-spacing:-.02em;text-wrap:balance">
            Photograph the bill. Know where the month went.</div>
          <div style="font-size:26px;color:var(--ink-2)">Reads printed Indian bills. Free, in rupees.</div>
        </div>
        <div style="background:var(--green);position:relative"><img src="data:image/jpeg;base64,${img}"
          style="position:absolute;left:35px;top:50%;width:330px;transform:translateY(-50%) rotate(2deg)"></div>
      </div>`; }""", img)
    page.wait_for_timeout(400)
    page.screenshot(path=str(PUBLIC / "og.png"))
    page.close()


def gif(browser, bill: Path) -> None:
    ctx = browser.new_context(viewport={"width": 1100, "height": 688}, locale="en-IN")
    page = ctx.new_page()
    frames: list[tuple[Image.Image, int]] = []

    def snap(ms: int) -> None:
        im = Image.open(io.BytesIO(page.screenshot())).convert("RGB").resize((880, 550), Image.LANCZOS)
        frames.append((im, ms))

    page.goto(f"{BASE}/login")
    page.get_by_role("button", name="New here? Create an account").click()
    page.get_by_label("Your name").fill("Asha")
    page.get_by_label("Email").fill(f"gif-{uuid.uuid4().hex[:8]}@example.com")
    page.get_by_label("Password").fill(uuid.uuid4().hex)
    page.get_by_role("button", name="Create account").click()
    page.get_by_test_id("dropzone").wait_for()
    token = page.evaluate("localStorage.getItem('spendlens.token')")
    for merchant, amount, cat, days in (("Indian Oil", 1500, "Transport & Fuel", 9), ("Swiggy", 412, "Food & Dining", 6),
                                        ("BESCOM", 1860, "Bills & Utilities", 4), ("Chai Point", 95, "Food & Dining", 2)):
        day = date.today().replace(day=max(1, date.today().day - days)).isoformat()
        ctx.request.post(f"{BASE}/api/expenses", headers={"Authorization": f"Bearer {token}"},
                         data={"merchant": merchant, "amount": amount, "category": cat, "date": day, "payment_mode": "UPI"})
    page.wait_for_timeout(300)
    snap(1500)
    page.get_by_test_id("file-input").set_input_files(str(bill))
    page.get_by_text("Reading your receipt").wait_for()
    page.wait_for_timeout(250)
    snap(900)
    page.get_by_test_id("review").wait_for(timeout=60_000)
    page.wait_for_timeout(300)
    snap(2600)
    page.get_by_role("tab", name="What OCR read").click()
    page.wait_for_timeout(300)
    snap(2200)
    page.get_by_role("button", name="Save expense").click()
    page.get_by_text("Saved to your ledger").wait_for()
    page.wait_for_timeout(200)
    snap(1500)
    page.get_by_role("link", name="Back to overview").click()
    page.get_by_test_id("month-total").wait_for()
    page.wait_for_timeout(4000)  # let the toast go
    snap(3200)
    ctx.close()
    # one shared palette keeps the file small and the colours steady
    sheet = Image.new("RGB", (880, 550 * len(frames)))
    for i, (im, _) in enumerate(frames):
        sheet.paste(im, (0, 550 * i))
    palette = sheet.quantize(160, method=Image.Quantize.MEDIANCUT)
    out = [im.quantize(palette=palette, dither=Image.Dither.NONE) for im, _ in frames]
    out[0].save(PUBLIC / "demo.gif", save_all=True, append_images=out[1:],
                duration=[ms for _, ms in frames], loop=0, optimize=True)


def main() -> None:
    rng = random.Random(2024)
    lines, _ = make_receipt(rng, SHOPS[0], on=date.today())
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
        bill = Path(tmp) / "bill.jpg"
        render(lines, rng).save(bill, "JPEG", quality=88)
        browser = p.chromium.launch(executable_path=os.environ.get("CHROMIUM") or None)
        icons(browser)
        og(browser, bill)
        gif(browser, bill)
        browser.close()
    for f in ("icon-192.png", "icon-512.png", "icon-maskable-512.png", "og.png", "demo.gif"):
        print(f, (PUBLIC / f).stat().st_size // 1024, "kB")


if __name__ == "__main__":
    main()
