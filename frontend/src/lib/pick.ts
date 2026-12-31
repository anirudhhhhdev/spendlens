/** Turning words tapped on the receipt into form values. */
export type PickField = "merchant" | "amount" | "date" | "tax";

const MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"];
const pad = (n: number) => String(n).padStart(2, "0");

export function pickAmount(text: string): string | null {
  const m = text.replace(/\s/g, "").match(/\d[\d,]*(?:\.\d{1,2})?/);
  const v = m ? Number(m[0].replace(/,/g, "")) : NaN;
  return v > 0 && v <= 10_000_000 ? v.toFixed(2) : null;
}

/** Day first, as printed in India: 05/11/26, 5-11-2026, 05 Nov 2026, and 2026-11-05. */
export function pickDate(text: string): string | null {
  let y = 0, m = 0, d = 0;
  const iso = text.match(/(20\d\d)[-/.](\d{1,2})[-/.](\d{1,2})/);
  const dmy = text.match(/(\d{1,2})\s*[-/.]\s*(\d{1,2})\s*[-/.]\s*(\d{4}|\d{2})/);
  const named = text.match(/(\d{1,2})\s*[-/. ]?\s*([A-Za-z]{3})[A-Za-z]*\s*[-/., ]*\s*(\d{4}|\d{2})/);
  if (iso) [y, m, d] = iso.slice(1).map(Number);
  else if (dmy) [d, m, y] = dmy.slice(1).map(Number);
  else if (named) { d = Number(named[1]); m = MONTHS.indexOf(named[2].toLowerCase()) + 1; y = Number(named[3]); }
  if (y && y < 100) y += 2000;
  const date = new Date(y, m - 1, d);
  return y >= 2000 && m && date.getMonth() === m - 1 && date.getDate() === d ? `${y}-${pad(m)}-${pad(d)}` : null;
}

export function pickMerchant(text: string): string | null {
  const t = text.replace(/\s+/g, " ").replace(/^[\W_]+|[\s,:;|*_-]+$/g, "").slice(0, 80);
  if (!/[A-Za-z]{2}/.test(t)) return null;
  return t === t.toUpperCase() ? t.replace(/[A-Z][A-Z']+/g, (w) => w[0] + w.slice(1).toLowerCase()) : t;
}

export function pickValue(field: PickField, text: string): string | null {
  return field === "merchant" ? pickMerchant(text) : field === "date" ? pickDate(text) : pickAmount(text);
}
