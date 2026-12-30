import { AlertTriangle } from "lucide-react";
import { DETAIL_AMOUNTS, DETAIL_TEXT, type DetailKey, type DetailsDraft } from "../lib/draft";

const LABELS: Record<DetailKey, string> = {
  bill_no: "Bill number", time: "Time", gstin: "Shop GSTIN", phone: "Shop phone", address: "Shop address", currency: "Currency",
  subtotal: "Subtotal", discount: "Discount", service_charge: "Service charge", cgst: "CGST", sgst: "SGST", igst: "IGST",
  other_tax: "Other tax", round_off: "Round off",
};
const MAX = { bill_no: 30, time: 5, gstin: 15, phone: 20, address: 200 };

/** Bill number, shop details and the tax split. Folded away unless the scan found something. */
export function BillDetailsFields({ value, confidence, onChange, idPrefix }: {
  value: DetailsDraft; confidence?: Partial<Record<DetailKey, number>>; onChange: (d: DetailsDraft) => void; idPrefix: string;
}) {
  const filled = Object.values(value).filter(Boolean).length;
  const field = (k: DetailKey, amount: boolean) => {
    const unsure = Boolean(value[k]) && (confidence?.[k] ?? 1) < 0.6;
    return (
      <label key={k} className={`field${k === "address" ? " wide" : ""}${unsure ? " flag" : ""}`} htmlFor={`${idPrefix}-d-${k}`}>
        <span>{LABELS[k]}{amount && " (₹)"} {unsure && <span className="flag-note"><AlertTriangle aria-hidden />Check this</span>}</span>
        <input id={`${idPrefix}-d-${k}`} className={`input${amount ? " num" : ""}`} value={value[k] ?? ""}
          {...(amount ? { type: "number", step: "0.01", inputMode: "decimal" as const, min: k === "round_off" ? undefined : 0 }
            : { type: k === "time" ? "time" : "text", maxLength: MAX[k as keyof typeof MAX], autoComplete: "off" })}
          onChange={(e) => onChange({ ...value, [k]: e.target.value })} />
      </label>
    );
  };
  return (
    <details className="bill-details" open={Boolean(confidence) && filled > 0} data-testid="bill-details">
      <summary>Bill details and tax split{filled > 0 && <span className="muted"> · {filled} filled in</span>}</summary>
      <div className="details-grid">{DETAIL_TEXT.map((k) => field(k, false))}</div>
      <div className="details-grid amounts">{DETAIL_AMOUNTS.map((k) => field(k, true))}</div>
      {value.currency && value.currency !== "INR" && <p className="small muted">The bill looks like it is in {value.currency}. Amounts are saved as rupees.</p>}
    </details>
  );
}
