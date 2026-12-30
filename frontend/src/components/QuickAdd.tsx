import { useEffect, useRef, useState, type FormEvent } from "react";
import { Loader2 } from "lucide-react";
import { api } from "../lib/api";
import type { RecentMerchant } from "../lib/types";
import { inr, inr0, todayISO } from "../lib/format";
import { useSaveExpense } from "./DuplicateGuard";
import { useToast } from "./Toast";

/** Two taps for a repeat purchase (B3): the shop, then the amount. The category is the one used last time. */
export function QuickAdd({ version, onSaved }: { version: number; onSaved: () => void }) {
  const [shops, setShops] = useState<RecentMerchant[]>([]);
  const [picked, setPicked] = useState<RecentMerchant | null>(null);
  const [amount, setAmount] = useState("");
  const [busy, setBusy] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const { notify } = useToast();
  const { save: saveExpense, dialog } = useSaveExpense();

  useEffect(() => {
    let live = true;
    api<RecentMerchant[]>("/api/expenses/recent-merchants").then((r) => live && setShops(r)).catch(() => undefined);
    return () => { live = false; };
  }, [version]);
  useEffect(() => { if (picked) input.current?.focus(); }, [picked]);

  if (shops.length === 0) return null;

  async function save(e: FormEvent) {
    e.preventDefault();
    const value = Number(amount);
    if (!picked || !(value > 0)) return;
    setBusy(true);
    try {
      const saved = await saveExpense({
        merchant: picked.merchant, amount: value, date: todayISO(), category: picked.category,
        payment_mode: picked.payment_mode, source: "quick" });
      if (!saved) return;
      notify(`Added ${inr(value)} at ${picked.merchant}`);
      setPicked(null);
      setAmount("");
      onSaved();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Could not save", "error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="quick" aria-labelledby="quick-h" data-testid="quick-add">
      <h2 id="quick-h" className="eyebrow">Quick add for today</h2>
      <div className="quick-shops">
        {shops.map((s) => (
          <button key={s.merchant} type="button" aria-pressed={picked?.merchant === s.merchant}
            className={`chip chip-lg${picked?.merchant === s.merchant ? " on" : ""}`}
            onClick={() => setPicked(picked?.merchant === s.merchant ? null : s)}>{s.merchant}</button>
        ))}
      </div>
      {picked && (
        <form className="quick-form" onSubmit={save}>
          <label className="visually-hidden" htmlFor="quick-amount">Amount at {picked.merchant}</label>
          <input id="quick-amount" ref={input} className="input num" type="number" inputMode="decimal" min={0} step="0.01"
            placeholder={`Last time ${inr0(picked.last_amount)}`} value={amount} onChange={(e) => setAmount(e.target.value)} />
          <button className="btn btn-primary" disabled={busy || !(Number(amount) > 0)}>
            {busy && <Loader2 className="spin" aria-hidden />}Add
          </button>
          <span className="small muted">{picked.category}{picked.payment_mode !== "Unknown" ? `, ${picked.payment_mode}` : ""}</span>
        </form>
      )}
      {dialog}
    </section>
  );
}
