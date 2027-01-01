from datetime import date as Date
from datetime import timedelta
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from .categories import CATEGORIES, MODEL_CATEGORIES, PAYMENT_MODES
from .utils import today


def check_category(v: str | None) -> str | None:
    if v is not None and v not in CATEGORIES:
        raise ValueError(f"category must be one of: {', '.join(CATEGORIES)}")
    return v


def check_payment(v: str | None) -> str | None:
    if v is not None and v not in PAYMENT_MODES:
        raise ValueError(f"payment_mode must be one of: {', '.join(PAYMENT_MODES)}")
    return v


EARLIEST_DATE = Date(2000, 1, 1)


def check_date(v: Date | None) -> Date | None:
    """An expense date between 2000-01-01 and tomorrow in India (B8). Tomorrow, not today, so an expense
    entered just after midnight IST from a device whose clock is a little ahead still saves."""
    if v is None:
        return v
    latest = today() + timedelta(days=1)
    if not EARLIEST_DATE <= v <= latest:
        raise ValueError(f"date must be between 2000-01-01 and {latest.isoformat()}")
    return v


class LineItem(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    qty: float = Field(default=1, ge=0, le=100000)
    price: float = Field(default=0, ge=0, le=10_000_000)


class BillDetails(BaseModel):
    """What else is printed on the bill. Everything is optional."""
    address: str | None = Field(default=None, max_length=200)
    gstin: str | None = Field(default=None, max_length=15, pattern=r"^\s*[0-9A-Za-z]*\s*$")
    phone: str | None = Field(default=None, max_length=20)
    bill_no: str | None = Field(default=None, max_length=30)
    time: str | None = Field(default=None, pattern=r"^(([01]\d|2[0-3]):[0-5]\d)?$")
    currency: str | None = Field(default=None, max_length=3)
    subtotal: float | None = Field(default=None, ge=0, le=10_000_000)
    cgst: float | None = Field(default=None, ge=0, le=10_000_000)
    sgst: float | None = Field(default=None, ge=0, le=10_000_000)
    igst: float | None = Field(default=None, ge=0, le=10_000_000)
    other_tax: float | None = Field(default=None, ge=0, le=10_000_000)
    service_charge: float | None = Field(default=None, ge=0, le=10_000_000)
    discount: float | None = Field(default=None, ge=0, le=10_000_000)
    round_off: float | None = Field(default=None, ge=-100, le=100)

    @field_validator("address", "gstin", "phone", "bill_no", "currency")
    @classmethod
    def _tidy(cls, v: str | None):
        return " ".join(v.split()) or None if v else None


class ExpenseIn(BaseModel):
    merchant: str = Field(min_length=1, max_length=80)
    amount: float = Field(gt=0, le=10_000_000)
    date: Date
    category: str | None = None
    tax: float = Field(default=0, ge=0, le=10_000_000)
    payment_mode: str = "Unknown"
    items: list[LineItem] = Field(default_factory=list, max_length=60)
    notes: str = Field(default="", max_length=300)
    receipt_id: str | None = None
    details: BillDetails | None = None
    check_duplicates: bool = False  # True: answer 409 with the matches instead of saving a probable duplicate
    suggested_category: str | None = None
    source: Literal["manual", "quick", "sms", "csv"] = "manual"  # a receipt_id makes it "scan"

    _cat = field_validator("category", "suggested_category")(lambda v: check_category(v))
    _pm = field_validator("payment_mode")(lambda v: check_payment(v))
    _date = field_validator("date")(lambda v: check_date(v))

    @field_validator("merchant", "notes")
    @classmethod
    def _strip(cls, v: str):
        return v.strip()


class DuplicateIn(BaseModel):
    merchant: str = Field(default="", max_length=80)
    amount: float = Field(gt=0, le=10_000_000)
    date: Date
    bill_no: str | None = Field(default=None, max_length=30)


class BulkIn(BaseModel):
    expenses: list[ExpenseIn] = Field(min_length=1, max_length=300)
    source: Literal["sms", "csv"]


class ExpensePatch(BaseModel):
    merchant: str | None = Field(default=None, min_length=1, max_length=80)
    amount: float | None = Field(default=None, gt=0, le=10_000_000)
    date: Date | None = None
    category: str | None = None
    tax: float | None = Field(default=None, ge=0, le=10_000_000)
    payment_mode: str | None = None
    items: list[LineItem] | None = Field(default=None, max_length=60)
    notes: str | None = Field(default=None, max_length=300)
    details: BillDetails | None = None

    _cat = field_validator("category")(lambda v: check_category(v))
    _pm = field_validator("payment_mode")(lambda v: check_payment(v))
    _date = field_validator("date")(lambda v: check_date(v))


def check_next_date(v: Date | None) -> Date | None:
    """From today (yesterday, for a device whose clock is behind) to a year and a bit ahead. Not further back: the
    missing months would be added at once, next to the same payments the user may have entered by hand."""
    if v is not None and not today() - timedelta(days=1) <= v <= today() + timedelta(days=400):
        raise ValueError("the next date must be between today and a year from now")
    return v


class RecurringIn(BaseModel):
    merchant: str = Field(min_length=1, max_length=80)
    amount: float = Field(ge=0.01, le=10_000_000)
    category: str
    every: Literal["week", "month", "year"] = "month"
    next_date: Date
    payment_mode: str = "Unknown"
    notes: str = Field(default="", max_length=300)

    _cat = field_validator("category")(lambda v: check_category(v))
    _pm = field_validator("payment_mode")(lambda v: check_payment(v))
    _next = field_validator("next_date")(lambda v: check_next_date(v))
    _strip = field_validator("merchant", "notes", mode="before")(lambda v: v.strip() if isinstance(v, str) else v)


class RecurringPatch(BaseModel):
    merchant: str | None = Field(default=None, min_length=1, max_length=80)
    amount: float | None = Field(default=None, ge=0.01, le=10_000_000)
    category: str | None = None
    every: Literal["week", "month", "year"] | None = None
    next_date: Date | None = None
    payment_mode: str | None = None
    notes: str | None = Field(default=None, max_length=300)
    active: bool | None = None

    _cat = field_validator("category")(lambda v: check_category(v))
    _pm = field_validator("payment_mode")(lambda v: check_payment(v))
    _next = field_validator("next_date")(lambda v: check_next_date(v))
    _strip = field_validator("merchant", "notes", mode="before")(lambda v: v.strip() if isinstance(v, str) else v)


class BudgetIn(BaseModel):
    category: str
    amount: float = Field(gt=0, le=10_000_000)

    @field_validator("category")
    @classmethod
    def _cat(cls, v):
        if v not in MODEL_CATEGORIES:
            raise ValueError("unknown category")
        return v


class SuggestIn(BaseModel):
    merchant: str = Field(default="", max_length=80)
    items: list[str] = Field(default_factory=list, max_length=60)
