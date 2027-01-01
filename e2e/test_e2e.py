"""Full user journey through the real UI (headless Chromium) against running backend + frontend.

Run via ./run_e2e.sh (starts both servers), or with servers already up:
    BASE_URL=http://127.0.0.1:5174 python -m pytest e2e/test_e2e.py -v
"""
from __future__ import annotations

import os
import random
import sys
import uuid
from datetime import date
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
from ml.receipts_synth import SHOPS, make_receipt, render  # noqa: E402

BASE = os.environ.get("BASE_URL", "http://127.0.0.1:5174")
SHOTS = ROOT / "docs" / "screenshots"
EXTRA_SHOTS = Path(os.environ["EXTRA_SHOTS"]) if os.environ.get("EXTRA_SHOTS") else None


def inr(v: float) -> str:
    """Indian grouping like the UI: 1,23,456.00"""
    whole, frac = f"{v:.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:]); head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups + [tail])
    return f"₹{whole}.{frac}"


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=os.environ.get("CHROMIUM") or None)
        yield b
        b.close()


@pytest.fixture
def page(browser):
    ctx = browser.new_context(viewport={"width": 1440, "height": 900}, accept_downloads=True, locale="en-IN")
    pg = ctx.new_page()
    pg.set_default_timeout(15_000)
    yield pg
    ctx.close()


@pytest.fixture(scope="module")
def receipt(tmp_path_factory):
    rng = random.Random(2024)
    lines, truth = make_receipt(rng, SHOPS[0], on=date.today())  # DMart, dated today
    path = tmp_path_factory.mktemp("rc") / "dmart_bill.jpg"
    render(lines, rng).save(path, "JPEG", quality=88)
    return path, truth


def shot(page: Page, name: str, full: bool = False):
    SHOTS.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(SHOTS / name), full_page=full)


def test_full_journey(page: Page, receipt):
    path, truth = receipt
    email = f"e2e-{uuid.uuid4().hex[:8]}@example.com"

    # --- register, from the public page
    page.goto(BASE)
    page.get_by_role("link", name="Sign up").click()
    page.get_by_label("Your name").fill("Meera Iyer")
    page.get_by_label("Email").fill(email)
    page.get_by_label("Password").fill("secret123")
    page.get_by_role("button", name="Create account").click()
    expect(page.get_by_role("heading", name="Scan a receipt")).to_be_visible()

    # --- upload a generated receipt, fields are pre-filled
    page.get_by_test_id("file-input").set_input_files(str(path))
    review = page.get_by_test_id("review")
    expect(review).to_be_visible(timeout=60_000)
    expect(page.locator("#scan-merchant")).to_have_value(truth.merchant)
    assert abs(float(page.locator("#scan-amount").input_value()) - truth.total) < 0.01
    expect(page.locator("#scan-date")).to_have_value(truth.date)
    expect(page.locator("#scan-category")).to_have_value(truth.category)
    expect(page.get_by_test_id("suggestion")).to_contain_text(f"Suggested {truth.category}")
    expect(review.locator(".items-table tbody tr")).to_have_count(len(truth.items))
    # validation checks explain the confidence; the receipt adds up
    expect(page.get_by_test_id("checks")).to_contain_text("matches subtotal")
    expect(page.get_by_test_id("suggestion-why")).to_be_visible()
    page.mouse.move(0, 0)
    shot(page, "scan-review.png")
    # what OCR read: cleaned image with word boxes
    page.get_by_role("tab", name="What OCR read").click()
    expect(page.get_by_test_id("ocr-overlay")).to_contain_text("words read")
    assert page.locator("[data-testid=ocr-overlay] rect").count() > 20
    if EXTRA_SHOTS:
        page.screenshot(path=str(EXTRA_SHOTS / "ocr-view.png"))
    # tap a word on the bill to use it, then put the right total back with one tap
    word = page.locator("[data-testid=ocr-overlay] rect", has_text="DMart").or_(
        page.locator("[data-testid=ocr-overlay] rect", has_text="DMART")).first
    word.click()
    page.locator("#scan-merchant").fill("Wrong")
    page.get_by_test_id("pick-bar").get_by_role("button", name="Merchant").click()
    assert page.locator("#scan-merchant").input_value().lower().startswith("dmart")
    page.locator("#scan-merchant").fill(truth.merchant)
    page.locator("#scan-amount").fill("1")
    page.get_by_test_id("other-totals").get_by_role("button", name=inr(truth.total)).click()
    assert abs(float(page.locator("#scan-amount").input_value()) - truth.total) < 0.01
    page.get_by_role("tab", name="Your photo").click()

    # --- correct the category, save
    page.locator("#scan-category").select_option("Shopping")
    expect(page.get_by_test_id("suggestion")).to_contain_text("you changed it")
    page.get_by_role("button", name="Save expense").click()
    expect(page.get_by_text("Saved to your ledger")).to_be_visible()
    expect(page.locator(".saved")).to_contain_text("Shopping")

    # --- manual expense, category suggested by the model while typing
    page.get_by_role("navigation").get_by_role("link", name="Expenses").click()
    page.get_by_role("button", name="Add expense").click()
    page.locator("#exp-merchant").fill("Uber")
    page.locator("#exp-amount").fill("320")
    expect(page.locator("#exp-category")).to_have_value("Transport & Fuel")
    page.get_by_role("button", name="Save expense").click()
    rows = page.get_by_test_id("expense-row")
    expect(rows).to_have_count(2)
    expect(page.get_by_test_id("expense-table")).to_contain_text(truth.merchant)
    expect(page.get_by_test_id("expense-table")).to_contain_text("Uber")

    # --- the model abstains on an ambiguous name: saved as Uncategorised, flagged in the list
    page.get_by_role("button", name="Add expense").click()
    page.locator("#exp-merchant").fill("Sharma & Sons")
    page.locator("#exp-amount").fill("90")
    expect(page.get_by_test_id("suggestion")).to_have_attribute("data-status", "low_confidence")
    expect(page.locator("#exp-category")).to_have_value("Uncategorised")
    page.get_by_role("button", name="Save expense").click()
    expect(rows).to_have_count(3)
    kumar = rows.filter(has_text="Sharma & Sons")
    expect(kumar).to_contain_text("Needs a category")
    # delete asks first, and cancel keeps the row
    kumar.get_by_role("button", name="Delete Sharma & Sons").click()
    dialog = page.get_by_role("dialog", name="Delete this expense?")
    expect(dialog).to_be_visible()
    dialog.get_by_role("button", name="Cancel").click()
    expect(rows).to_have_count(3)
    kumar.get_by_role("button", name="Delete Sharma & Sons").click()
    dialog.get_by_role("button", name="Delete").click()
    expect(page.get_by_text("Deleted Sharma & Sons")).to_be_visible()
    expect(rows).to_have_count(2)

    # --- filter works
    page.get_by_label("Category").select_option("Transport & Fuel")
    expect(rows).to_have_count(1)
    expect(rows.first).to_contain_text("Uber")
    page.get_by_label("Category").select_option("")
    page.get_by_placeholder("Search merchant, item or note").fill("dmart")
    expect(rows).to_have_count(1)
    expect(rows.first).to_contain_text(truth.merchant)
    page.get_by_role("button", name="Clear filters").click()
    expect(rows).to_have_count(2)

    # --- receipt image viewer
    page.get_by_role("button", name=f"View receipt for {truth.merchant}").click()
    expect(page.locator("dialog.viewer img")).to_be_visible()
    page.keyboard.press("Escape")

    # --- CSV export downloads
    with page.expect_download() as dl:
        page.get_by_role("button", name="Export CSV").click()
    csv_text = Path(dl.value.path()).read_text(encoding="utf-8-sig")
    assert dl.value.suggested_filename.startswith("spendlens-")
    assert "Uber" in csv_text and truth.merchant in csv_text and "Shopping" in csv_text

    # --- budget: Shopping limit below what was spent
    page.get_by_role("navigation").get_by_role("link", name="Budgets").click()
    row = page.get_by_test_id("budget-Shopping")
    row.get_by_label("Budget for Shopping").fill("200")
    row.get_by_role("button", name="Set").click()
    expect(row).to_contain_text("Over budget")
    trow = page.get_by_test_id("budget-Transport & Fuel")
    trow.get_by_label("Budget for Transport & Fuel").fill("50000")
    trow.get_by_role("button", name="Set").click()
    expect(trow).to_contain_text("On track")

    # --- overview adds it all up
    page.get_by_role("navigation").get_by_role("link", name="Overview").click()
    expect(page.get_by_test_id("month-total")).to_have_text(inr(truth.total + 320))
    split = page.get_by_test_id("category-split")
    expect(split).to_contain_text("Shopping")
    expect(split).to_contain_text("Transport & Fuel")
    budgets = page.get_by_test_id("overview-budgets")
    expect(budgets).to_contain_text("Over budget")
    expect(budgets).to_contain_text("On track")
    expect(page.locator("svg[role=img]")).to_be_visible()

    # the correction was learned: the same merchant now defaults to Shopping
    page.get_by_role("navigation").get_by_role("link", name="Expenses").click()
    page.get_by_role("button", name="Add expense").click()
    page.locator("#exp-merchant").fill(truth.merchant)
    expect(page.locator("#exp-category")).to_have_value("Shopping")
    expect(page.get_by_test_id("suggestion")).to_contain_text("Using your earlier choice")


def _sign_up(page: Page) -> str:
    email = f"e2e-{uuid.uuid4().hex[:8]}@example.com"
    page.goto(f"{BASE}/login")
    page.get_by_role("button", name="New here? Create an account").click()
    page.get_by_label("Your name").fill("Meera Iyer")
    page.get_by_label("Email").fill(email)
    page.get_by_label("Password").fill("secret123")
    page.get_by_role("button", name="Create account").click()
    expect(page.get_by_role("heading", name="Scan a receipt")).to_be_visible()
    return email


def test_import_and_quick_add(page: Page):
    """B3: bank message, statement CSV (importing it twice adds nothing) and quick add."""
    _sign_up(page)
    today = date.today()
    page.goto(f"{BASE}/app/import")
    page.get_by_label("Paste one or more messages").fill(
        f"Sent Rs.250.00\nFrom HDFC Bank A/C x1234\nTo CHAI POINT\nOn {today:%d/%m/%y}\nRef 612345678901\n\n"
        "123456 is your OTP. Do not share it.")
    page.get_by_role("button", name="Read messages").click()
    expect(page.get_by_test_id("import-row")).to_have_count(1)
    expect(page.get_by_text("Left out: 1 message that is not a payment.")).to_be_visible()
    page.get_by_role("button", name="Save 1 expense").click()
    expect(page.get_by_text("Saved 1 expense")).to_be_visible()

    page.get_by_role("tab", name="Bank statement (CSV)").click()
    csv = (f"Date,Narration,Withdrawal Amt.,Deposit Amt.\n{today:%d/%m/%y},UPI-CHAI POINT-CHAI@HDFC-1-X,250.00,\n"
           f"{today:%d/%m/%y},POS 4321XX DECATHLON SPORTS,1499.00,\n{today:%d/%m/%y},SALARY,,25000.00\n")
    page.get_by_test_id("csv-input").set_input_files({"name": "s.csv", "mimeType": "text/csv", "buffer": csv.encode()})
    rows = page.get_by_test_id("import-row")
    expect(rows).to_have_count(2)
    expect(rows.first).to_contain_text("Probably saved already")
    expect(rows.first.get_by_role("checkbox")).not_to_be_checked()
    page.get_by_role("button", name="Save 1 expense").click()
    expect(rows).to_have_count(0)  # the list empties once it is saved; the first "Saved" message may still be showing

    page.get_by_role("navigation").get_by_role("link", name="Expenses").click()
    expect(page.get_by_test_id("expense-row")).to_have_count(2)
    page.get_by_test_id("quick-add").get_by_role("button", name="Chai Point").click()
    page.get_by_label("Amount at Chai Point").fill("40")
    page.get_by_role("button", name="Add", exact=True).click()
    expect(page.get_by_test_id("expense-row")).to_have_count(3)


def test_settings_and_account_deletion(page: Page):
    """A10: change password, export, and deletion with a typed confirmation."""
    email = _sign_up(page)
    page.get_by_role("link", name="Settings").click()
    expect(page.get_by_test_id("usage")).to_contain_text("0 photos")
    page.get_by_label("Current password").fill("secret123")
    page.get_by_label("New password").fill("another-secret")
    page.get_by_role("button", name="Change password").click()
    expect(page.get_by_text("Password changed")).to_be_visible()
    with page.expect_download() as dl:
        page.get_by_role("button", name="Download my data").click()
    assert email in Path(dl.value.path()).read_text(encoding="utf-8")
    page.get_by_text("Delete my account and everything in it").click()
    delete = page.get_by_role("button", name="Delete my account")
    page.get_by_label("Password", exact=True).fill("another-secret")
    expect(delete).to_be_disabled()
    page.get_by_label("Type DELETE to confirm").fill("DELETE")
    delete.click()
    expect(page.get_by_role("heading", name="Sign in")).to_be_visible()
    page.get_by_label("Email").fill(email)
    page.get_by_label("Password").fill("another-secret")
    page.get_by_role("button", name="Sign in").click()
    expect(page.get_by_role("alert")).to_contain_text("Incorrect email or password")


def test_demo_account_screens(page: Page, browser):
    page.goto(BASE)
    page.get_by_role("button", name="Try the demo").click()
    expect(page.get_by_test_id("month-total")).to_be_visible()
    expect(page.get_by_test_id("anomalies").locator("li").first).to_be_visible()
    expect(page.locator(".topbar")).to_contain_text("Demo account – resets automatically")
    page.wait_for_timeout(300)
    shot(page, "overview.png")
    if EXTRA_SHOTS:
        page.screenshot(path=str(EXTRA_SHOTS / "overview-full.png"), full_page=True)

    page.get_by_role("navigation").get_by_role("link", name="Expenses").click()
    expect(page.get_by_test_id("expense-row").first).to_be_visible()
    page.mouse.move(0, 0)
    shot(page, "expenses.png")

    page.get_by_role("navigation").get_by_role("link", name="Models").click()
    card = page.get_by_test_id("model-card")
    expect(card).to_contain_text("synthetic data")
    expect(card).to_contain_text("in use")
    evals = page.get_by_test_id("receipt-evals")
    expect(evals).to_contain_text("SROIE")
    expect(evals).to_contain_text("real data")
    page.wait_for_timeout(200)
    shot(page, "models.png")

    # one phone-width screenshot for the README
    token = page.evaluate("localStorage.getItem('spendlens.token')")
    mctx = browser.new_context(viewport={"width": 375, "height": 812}, device_scale_factor=2)
    mctx.add_init_script(f"localStorage.setItem('spendlens.token', {token!r})")
    mp = mctx.new_page()
    mp.goto(f"{BASE}/app")
    expect(mp.get_by_test_id("month-total")).to_be_visible()
    mp.wait_for_timeout(600)
    mp.screenshot(path=str(SHOTS / "mobile-overview.png"))
    mctx.close()

    page.get_by_role("navigation").get_by_role("link", name="Budgets").click()
    expect(page.get_by_test_id("budget-table")).to_contain_text("Groceries")
    if EXTRA_SHOTS:
        page.screenshot(path=str(EXTRA_SHOTS / "budgets.png"), full_page=True)
        token = page.evaluate("localStorage.getItem('spendlens.token')")
        ctx = browser.new_context(viewport={"width": 375, "height": 812}, device_scale_factor=2)
        ctx.add_init_script(f"localStorage.setItem('spendlens.token', {token!r})")
        m = ctx.new_page()
        for path, name in [("/app", "m-overview"), ("/app/expenses", "m-expenses"), ("/app/scan", "m-scan"),
                           ("/app/budgets", "m-budgets"),
                           ("/app/models", "m-models"), ("/app/settings", "m-settings"), ("/app/import", "m-import")]:
            m.goto(f"{BASE}{path}")
            m.wait_for_timeout(1200)
            m.screenshot(path=str(EXTRA_SHOTS / f"{name}.png"), full_page=True)
        m.goto(f"{BASE}/login")
        ctx.close()


def test_login_errors(page: Page):
    page.goto(f"{BASE}/login")
    page.get_by_label("Email").fill("nobody@example.com")
    page.get_by_label("Password").fill("wrongpass")
    page.get_by_role("button", name="Sign in").click()
    expect(page.get_by_role("alert")).to_contain_text("Incorrect email or password")
    if EXTRA_SHOTS:
        page.screenshot(path=str(EXTRA_SHOTS / "login.png"))


def _demo(page: Page):
    page.goto(BASE)
    page.get_by_role("button", name="Try the demo").click()
    expect(page.get_by_test_id("month-total")).to_be_visible()


def test_overview_and_analytics(page: Page):
    """Insights show their purchases; a chart column opens exactly the expenses it counts."""
    _demo(page)
    expect(page.get_by_test_id("recent").locator("tbody tr")).to_have_count(6)
    expect(page.get_by_test_id("anomalies")).to_contain_text("Decathlon ₹1,299, 2 times")
    expect(page.get_by_test_id("figures")).to_contain_text("on average")

    page.get_by_role("navigation").get_by_role("link", name="Analytics").click()
    expect(page.get_by_test_id("analytics-figures")).to_be_visible()
    expect(page.get_by_test_id("recurring")).to_contain_text("Netflix")
    shot(page, "analytics.png")
    page.get_by_test_id("analytics-insights").get_by_text("Show the", exact=False).first.click()
    expect(page.get_by_test_id("analytics-insights").locator(".purchases li").first).to_be_visible()

    # keyboard: the last column is this month
    chart = page.get_by_role("group", name="Spending by month")
    chart.focus()
    page.keyboard.press("End")
    total = page.locator(".tooltip b").inner_text()
    page.keyboard.press("Enter")
    expect(page.get_by_role("heading", name="Expenses")).to_be_visible()
    expect(page.locator(".page-head")).to_contain_text(total)
    page.go_back()
    page.get_by_role("button", name="3 months").click()
    page.get_by_role("button", name="Groceries", exact=True).click()
    expect(page.get_by_role("heading", name="Expenses")).to_be_visible()
    expect(page.get_by_label("Category", exact=True)).to_have_value("Groceries")


def test_filters_exports_details_and_duplicates(page: Page):
    page.goto(f"{BASE}/login")
    page.get_by_role("button", name="Create an account").or_(page.get_by_role("link", name="Create an account")).first.click()
    page.get_by_label("Your name").fill("Dev Rao")
    page.get_by_label("Email").fill(f"e2e-{uuid.uuid4().hex[:8]}@example.com")
    page.get_by_label("Password").fill("secret123")
    page.get_by_role("button", name="Create account").click()
    expect(page.get_by_role("heading", name="Scan a receipt")).to_be_visible()
    page.goto(f"{BASE}/app/expenses")

    def add(merchant: str, amount: str, bill: str = ""):
        page.get_by_role("button", name="Add expense").click()
        page.locator("#exp-merchant").fill(merchant)
        page.locator("#exp-amount").fill(amount)
        if bill:
            page.get_by_text("Bill details and tax split").click()
            page.get_by_label("Bill number").fill(bill)
            page.get_by_label("CGST (₹)").fill("7.36")
        page.get_by_role("button", name="Save expense").click()

    rows = page.get_by_test_id("expense-row")
    add("DMart", "512.50", bill="A-77")
    expect(rows).to_have_count(1)
    rows.first.click()  # the details come back when the expense is opened
    expect(page.get_by_test_id("bill-details")).to_contain_text("2 filled in")
    page.get_by_role("button", name="Cancel").click()

    # the same purchase again: asked first
    add("D-Mart", "512.50")
    dialog = page.get_by_role("dialog", name="Is this a second purchase?")
    expect(dialog).to_contain_text("already in your ledger")
    dialog.get_by_role("button", name="Don't save").click()
    page.get_by_role("button", name="Cancel").click()
    expect(rows).to_have_count(1)
    add("D-Mart", "512.50")
    dialog.get_by_role("button", name="Save anyway").click()
    expect(rows).to_have_count(2)
    add("Uber", "150")
    expect(rows).to_have_count(3)

    page.get_by_label("Merchant", exact=True).select_option("Uber")
    expect(rows).to_have_count(1)
    assert "merchant=Uber" in page.url
    with page.expect_download() as d:
        page.get_by_role("button", name="Excel").click()
    assert d.value.path().read_bytes()[:2] == b"PK"
    with page.expect_download() as d:
        page.get_by_role("button", name="Export CSV").click()
    assert len(d.value.path().read_text(encoding="utf-8-sig").strip().splitlines()) == 2
    page.get_by_role("button", name="Clear filters").click()
    page.get_by_label("Month", exact=True).select_option("custom")
    page.get_by_label("To", exact=True).fill("2020-01-02")
    page.get_by_label("From", exact=True).fill("2020-01-01")
    expect(page.get_by_text("No expenses: 01 Jan 2020 to 02 Jan 2020")).to_be_visible()


def test_recurring_expenses(page: Page):
    """Rent typed once: added today, known to the budget, changed, paused and removed without touching the ledger."""
    _sign_up(page)
    page.get_by_role("navigation").get_by_role("link", name="Expenses").click()
    page.get_by_role("link", name="Recurring").click()
    expect(page.get_by_text("Nothing repeats yet")).to_be_visible()
    page.get_by_role("button", name="Add recurring").click()
    page.get_by_label("Merchant or name").fill("House rent")
    page.get_by_label("Amount (₹)").fill("18000")
    page.get_by_label("Category").select_option("Bills & Utilities")
    page.get_by_role("button", name="Save", exact=True).click()
    row = page.get_by_test_id("recurring-row")
    expect(row).to_contain_text("Every month")
    expect(row).to_contain_text("₹18,000.00")

    row.get_by_role("button", name="Edit House rent").click()
    page.get_by_label("Amount (₹)").fill("19000")
    page.get_by_role("button", name="Save", exact=True).click()
    expect(row).to_contain_text("₹19,000.00")
    row.get_by_role("button", name="Pause House rent").click()
    expect(row).to_contain_text("Paused")
    row.get_by_role("button", name="Resume House rent").click()
    expect(row).not_to_contain_text("Paused")

    page.goto(f"{BASE}/app/budgets")
    budget = page.get_by_test_id("budget-Bills & Utilities")
    budget.get_by_role("spinbutton").fill("20000")
    budget.get_by_role("button", name="Set").click()
    expect(budget).to_contain_text("₹18,000")  # projected too: one rent a month, on whatever day this runs
    expect(budget).to_contain_text("On track")

    page.goto(f"{BASE}/app/recurring")
    row.get_by_role("button", name="Delete House rent").click()
    page.get_by_role("dialog", name="Stop repeating this?").get_by_role("button", name="Delete").click()
    expect(page.get_by_text("Nothing repeats yet")).to_be_visible()
    page.get_by_role("link", name="Expenses").first.click()
    expect(page.get_by_test_id("expense-row")).to_have_count(1)
    expect(page.get_by_test_id("expense-row")).to_contain_text("₹18,000.00")
