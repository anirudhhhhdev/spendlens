import { todayISO } from "./format";
import { UNCATEGORISED, type BillDetails, type Category, type LineItem, type Suggestion } from "./types";

export type Draft = {
  merchant: string;
  amount: string;
  date: string;
  category: Category | "";
  tax: string;
  payment_mode: string;
  notes: string;
  items: LineItem[];
  details: DetailsDraft;
};

export const DETAIL_TEXT = ["bill_no", "time", "gstin", "phone", "address"] as const;
export const DETAIL_AMOUNTS = ["subtotal", "discount", "service_charge", "cgst", "sgst", "igst", "other_tax", "round_off"] as const;
export type DetailKey = (typeof DETAIL_TEXT)[number] | (typeof DETAIL_AMOUNTS)[number] | "currency";
export type DetailsDraft = Partial<Record<DetailKey, string>>;

const isAmount = (k: string) => (DETAIL_AMOUNTS as readonly string[]).includes(k);

export function detailsToDraft(d: BillDetails | null | undefined): DetailsDraft {
  const out: DetailsDraft = {};
  for (const [k, v] of Object.entries(d ?? {})) {
    if (v !== null && v !== undefined && v !== "") out[k as DetailKey] = isAmount(k) ? Number(v).toFixed(2) : String(v);
  }
  return out;
}

export function detailsToBody(d: DetailsDraft): BillDetails {
  const out: Record<string, string | number> = {};
  for (const [k, v] of Object.entries(d)) {
    const text = v?.trim();
    if (!text) continue;
    if (!isAmount(k)) out[k] = text;
    else if (Number.isFinite(Number(text))) out[k] = Number(text);
  }
  return out as BillDetails;
}

export type SubmitBody = {
  merchant: string; amount: number; date: string; category: Category; tax: number;
  payment_mode: string; notes: string; items: LineItem[]; suggested_category: Category | null;
  details: BillDetails;
};

export const emptyDraft = (): Draft => ({
  merchant: "", amount: "", date: todayISO(), category: "", tax: "0", payment_mode: "UPI", notes: "", items: [], details: {},
});

/** What the form should pre-select for a suggestion: nothing is guessed when the model abstains. */
export function preselect(s: Suggestion | null | undefined): Category | "" {
  if (!s) return "";
  if (s.abstained || s.status === "low_confidence" || s.status === "unavailable") return UNCATEGORISED;
  return s.category;
}

/** The model's best guess (even when it abstained): a different choice is learned as a correction. */
export const guessOf = (s: Suggestion | null | undefined): Category | null =>
  s && s.status !== "unavailable" && s.category !== UNCATEGORISED ? s.category : null;
