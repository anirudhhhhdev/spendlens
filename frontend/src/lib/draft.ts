import { todayISO } from "./format";
import { UNCATEGORISED, type Category, type LineItem, type Suggestion } from "./types";

export type Draft = {
  merchant: string;
  amount: string;
  date: string;
  category: Category | "";
  tax: string;
  payment_mode: string;
  notes: string;
  items: LineItem[];
};

export type SubmitBody = {
  merchant: string; amount: number; date: string; category: Category; tax: number;
  payment_mode: string; notes: string; items: LineItem[]; suggested_category: Category | null;
};

export const emptyDraft = (): Draft => ({
  merchant: "", amount: "", date: todayISO(), category: "", tax: "0", payment_mode: "UPI", notes: "", items: [],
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
