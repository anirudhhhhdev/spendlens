import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, ArrowLeft, Loader2, Pause, Pencil, Play, Plus, Trash2, X } from "lucide-react";
import { api } from "../lib/api";
import { CATEGORIES, PAYMENT_MODES, type RecurringRule as Rule } from "../lib/types";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { SkeletonRows } from "../components/Skeleton";
import { useToast } from "../components/Toast";
import { dateLabel, inr, todayISO } from "../lib/format";

const EVERY = { week: "Every week", month: "Every month", year: "Every year" } as const;
const message = (e: unknown) => (e instanceof Error ? e.message : "Something went wrong");

export default function Recurring() {
  const [rules, setRules] = useState<Rule[] | null>(null);
  const [version, setVersion] = useState(0); // raised after a change to load again
  const [editing, setEditing] = useState<Rule | "new" | null>(null);
  const [confirming, setConfirming] = useState<Rule | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { notify } = useToast();
  const reload = () => setVersion((v) => v + 1);

  useEffect(() => {
    let live = true;
    api<Rule[]>("/api/recurring").then((r) => { if (live) { setRules(r); setError(null); } }).catch((e) => { if (live) setError(message(e)); });
    return () => { live = false; };
  }, [version]);

  async function pause(r: Rule) {
    try {
      const now = await api<Rule>(`/api/recurring/${r.id}`, { method: "PATCH", json: { active: !r.active } });
      notify(now.active ? `${r.merchant} is added again from ${dateLabel(now.next_date)}` : `${r.merchant} is paused`);
      reload();
    } catch (e) { notify(message(e), "error"); }
  }

  async function remove(r: Rule) {
    setConfirming(null);
    try {
      await api(`/api/recurring/${r.id}`, { method: "DELETE" });
      if (editing !== "new" && editing?.id === r.id) setEditing(null);
      notify(`${r.merchant} no longer repeats`);
      reload();
    } catch (e) { notify(message(e), "error"); }
  }

  return (
    <>
      <div className="page-head">
        <div>
          <Link to="/app/expenses" className="small"><ArrowLeft aria-hidden size={14} /> Expenses</Link>
          <h1>Recurring expenses</h1>
          <p className="muted">Rent, subscriptions, school fees: each is added to your expenses on its date.</p>
        </div>
        <button className="btn btn-primary" onClick={() => setEditing("new")}><Plus aria-hidden />Add recurring</button>
      </div>

      {editing && (
        <div className="panel">
          <div className="panel-head">
            <h2>{editing === "new" ? "New recurring expense" : `Edit · ${editing.merchant}`}</h2>
            <button className="btn btn-ghost btn-sm icon-btn" aria-label="Close" onClick={() => setEditing(null)}><X aria-hidden /></button>
          </div>
          <RuleForm key={editing === "new" ? "new" : editing.id} rule={editing === "new" ? null : editing}
            onCancel={() => setEditing(null)} onSaved={(text) => { notify(text); setEditing(null); reload(); }} />
        </div>
      )}

      {error && <div className="notice error" role="alert" style={{ marginBottom: 16 }}><AlertTriangle aria-hidden />{error}</div>}

      {!rules ? (!error && <SkeletonRows rows={4} label="Loading recurring expenses" />) : rules.length === 0 ? (
        <div className="empty">
          <h3>Nothing repeats yet</h3>
          <p>Add your rent or a subscription once, and you don't have to type it again.</p>
        </div>
      ) : (
        <div className="table-scroll">
          <table className="ledger" data-testid="recurring-table">
            <thead>
              <tr>
                <th>Expense</th>
                <th className="hide-sm">Repeats</th>
                <th className="hide-sm">Next</th>
                <th className="amt">Amount</th>
                <th className="actions"><span className="visually-hidden">Actions</span></th>
              </tr>
            </thead>
            <tbody>
              {rules.map((r) => {
                const next = r.active ? dateLabel(r.next_date) : <span className="pill warn">Paused</span>;
                return (
                  <tr key={r.id} data-testid="recurring-row">
                    <td>
                      <div className="merchant-cell">
                        <span className="merchant-name">{r.merchant}</span>
                        <span className="small muted">{r.category}</span>
                        <span className="small muted show-sm">{EVERY[r.every]}, {r.active ? `next ${dateLabel(r.next_date)}` : "paused"}</span>
                      </div>
                    </td>
                    <td className="hide-sm">{EVERY[r.every]}</td>
                    <td className="hide-sm num">{next}</td>
                    <td className="amt">{inr(r.amount)}</td>
                    <td className="actions">
                      <button className="btn btn-ghost btn-sm icon-btn" aria-label={`Edit ${r.merchant}`} title="Edit" onClick={() => setEditing(r)}><Pencil aria-hidden /></button>
                      <button className="btn btn-ghost btn-sm icon-btn" aria-label={`${r.active ? "Pause" : "Resume"} ${r.merchant}`} title={r.active ? "Pause" : "Resume"}
                        onClick={() => void pause(r)}>{r.active ? <Pause aria-hidden /> : <Play aria-hidden />}</button>
                      <button className="btn btn-ghost btn-sm icon-btn btn-danger" aria-label={`Delete ${r.merchant}`} title="Delete" onClick={() => setConfirming(r)}><Trash2 aria-hidden /></button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      <ConfirmDialog open={confirming !== null} title="Stop repeating this?" confirmLabel="Delete"
        body={confirming ? `${confirming.merchant}, ${inr(confirming.amount)}, won't be added any more. What is already in your expenses stays.` : ""}
        onConfirm={() => confirming && void remove(confirming)} onCancel={() => setConfirming(null)} />
    </>
  );
}

function RuleForm({ rule, onSaved, onCancel }: { rule: Rule | null; onSaved: (text: string) => void; onCancel: () => void }) {
  const [d, setD] = useState({
    merchant: rule?.merchant ?? "", amount: rule ? String(rule.amount) : "", category: rule?.category ?? "", every: rule?.every ?? "month",
    next_date: rule?.next_date ?? todayISO(), payment_mode: rule?.payment_mode ?? "Unknown", notes: rule?.notes ?? "",
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const set = (k: keyof typeof d) => (e: { target: { value: string } }) => setD((p) => ({ ...p, [k]: e.target.value }));
  // a paused one can have its date in the past; it gets a new one when it is resumed
  const dateKept = rule !== null && d.next_date === rule.next_date;

  async function submit(e: FormEvent) {
    e.preventDefault();
    const { next_date, ...rest } = d;
    const json = { ...rest, amount: Number(d.amount), ...(dateKept ? {} : { next_date }) };
    setBusy(true);
    setError(null);
    try {
      const saved = await api<Rule>(rule ? `/api/recurring/${rule.id}` : "/api/recurring", { method: rule ? "PATCH" : "POST", json });
      onSaved(saved.active ? `${saved.merchant} saved. Next on ${dateLabel(saved.next_date)}` : `${saved.merchant} saved, still paused`);
    } catch (err) {
      setError(message(err));
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit}>
      <div className="form-grid">
        <label className="field wide"><span>Merchant or name</span>
          <input className="input" required maxLength={80} autoComplete="off" placeholder="e.g. House rent, Netflix" value={d.merchant} onChange={set("merchant")} /></label>
        <label className="field"><span>Amount (₹)</span>
          <input className="input num" type="number" inputMode="decimal" required min={0.01} step="0.01" placeholder="0.00" value={d.amount} onChange={set("amount")} /></label>
        <label className="field"><span>Category</span>
          <select className="select" required value={d.category} onChange={set("category")}>
            {!d.category && <option value="">Choose…</option>}
            {CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
          </select></label>
        <label className="field"><span>Repeats</span>
          <select className="select" value={d.every} onChange={set("every")}>
            {Object.entries(EVERY).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select></label>
        <label className="field"><span>Next date</span>
          <input className="input" type="date" required min={dateKept ? undefined : todayISO()} value={d.next_date} onChange={set("next_date")} /></label>
        <label className="field"><span>Paid via</span>
          <select className="select" value={d.payment_mode} onChange={set("payment_mode")}>
            {PAYMENT_MODES.map((m) => <option key={m} value={m}>{m === "Unknown" ? "Not sure" : m}</option>)}
          </select></label>
        <label className="field"><span>Note</span>
          <input className="input" maxLength={300} placeholder="Optional" value={d.notes} onChange={set("notes")} /></label>
      </div>
      <p className="small muted" style={{ marginTop: 12 }}>
        {rule ? "Changes count from the next date. Expenses already added stay as they are." : "With today's date, the first one is added right away."}
      </p>
      {error && <div className="notice error" role="alert" style={{ marginTop: 16 }}><AlertTriangle aria-hidden />{error}</div>}
      <div className="form-actions">
        <button type="button" className="btn" onClick={onCancel}>Cancel</button>
        <button className="btn btn-primary" disabled={busy}>{busy && <Loader2 className="spin" aria-hidden />}Save</button>
      </div>
    </form>
  );
}
