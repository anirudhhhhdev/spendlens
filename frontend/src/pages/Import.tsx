import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, FileSpreadsheet, Loader2, MessageSquareText, ScanLine } from "lucide-react";
import { api, uploadFile } from "../lib/api";
import { CATEGORIES, type Category, type CsvField, type CsvPreview, type ImportRow } from "../lib/types";
import { guessOf, preselect } from "../lib/draft";
import { dateLabel, inr, todayISO } from "../lib/format";
import { useToast } from "../components/Toast";

type Row = {
  id: number; on: boolean; merchant: string; amount: string; date: string; category: Category; payment_mode: string;
  suggested: Category | null; note: string | null;
};
type Source = "sms" | "csv";

const SAMPLE = "Sent Rs.250.00\nFrom HDFC Bank A/C x1234\nTo CHAI POINT\nOn 05/11/26\nRef 612345678901";
const FIELDS: { key: CsvField; label: string }[] = [
  { key: "date", label: "Date" }, { key: "description", label: "Description" }, { key: "debit", label: "Money out" },
  { key: "credit", label: "Money in" }, { key: "amount", label: "Amount (one column)" }, { key: "type", label: "Dr / Cr" },
];

const toRow = (r: ImportRow, id: number): Row => ({
  id, on: !r.duplicate, merchant: r.merchant, amount: r.amount.toFixed(2), date: r.date,
  category: (preselect(r.category) || "Uncategorised") as Category, payment_mode: r.payment_mode ?? "Unknown", suggested: guessOf(r.category),
  note: r.duplicate ? `Probably saved already: ${r.duplicate.merchant}, ${dateLabel(r.duplicate.date)}`
    : r.date_found === false ? "No date in the message, so today is used" : null,
});

const rowError = (r: Row) => (!r.merchant.trim() ? "Add the merchant" : !(Number(r.amount) > 0) ? "Check the amount" : !r.date ? "Pick a date" : null);
const plural = (n: number, one: string) => `${n} ${one}${n === 1 ? "" : "s"}`;

export default function Import() {
  const [tab, setTab] = useState<Source>("sms");
  const [text, setText] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [csv, setCsv] = useState<CsvPreview | null>(null);
  const [rows, setRows] = useState<Row[] | null>(null);
  const [summary, setSummary] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const { notify } = useToast();

  const clear = () => { setRows(null); setCsv(null); setFile(null); setSummary(""); setError(null); };

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try { await action(); } catch (e) { setError(e instanceof Error ? e.message : "Something went wrong"); } finally { setBusy(false); }
  }

  const readSms = () => run(async () => {
    const r = await api<{ drafts: ImportRow[]; ignored: { credits: number; other: number } }>("/api/import/sms", { method: "POST", json: { text } });
    setRows(r.drafts.map(toRow));
    setSummary([r.ignored.credits && `${plural(r.ignored.credits, "message")} about money received`, r.ignored.other && `${plural(r.ignored.other, "message")} that ${r.ignored.other === 1 ? "is" : "are"} not a payment`]
      .filter(Boolean).join(" and "));
  });

  const readCsv = (f: File, mapping?: CsvPreview["mapping"]) => run(async () => {
    let r: CsvPreview;
    if (mapping) {
      const body = new FormData();
      body.append("file", f);
      body.append("mapping", JSON.stringify(mapping));
      r = await api<CsvPreview>("/api/import/csv", { method: "POST", body });
    } else {
      r = await uploadFile<CsvPreview>("/api/import/csv", f, () => undefined);
    }
    setFile(f);
    setCsv(r);
    setRows(r.rows.map(toRow));
    setSummary([r.skipped.credits && `${plural(r.skipped.credits, "row")} of money received`, r.skipped.unreadable && `${plural(r.skipped.unreadable, "row")} without a date or amount`]
      .filter(Boolean).join(" and "));
  });

  const change = (id: number, patch: Partial<Row>) => setRows((all) => all?.map((r) => (r.id === id ? { ...r, ...patch } : r)) ?? null);
  const chosen = rows?.filter((r) => r.on) ?? [];
  const invalid = chosen.some(rowError);

  const save = () => run(async () => {
    const res = await api<{ saved: number }>("/api/expenses/bulk", { method: "POST", json: {
      source: tab,
      expenses: chosen.map((r) => ({ merchant: r.merchant.trim(), amount: Number(r.amount), date: r.date, category: r.category,
        payment_mode: r.payment_mode, suggested_category: r.suggested })),
    } });
    notify(`Saved ${plural(res.saved, "expense")}`);
    clear();
    setText("");
  });

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Import</h1>
          <p className="muted">For payments without a paper bill. You check every row before it is saved.</p>
        </div>
        <Link className="btn" to="/app/scan"><ScanLine aria-hidden />PDF or photo instead</Link>
      </div>

      <div className="segmented" role="tablist" aria-label="Import from">
        {(["sms", "csv"] as const).map((t) => (
          <button key={t} role="tab" aria-selected={tab === t} className={tab === t ? "on" : ""} onClick={() => { setTab(t); clear(); }}>
            {t === "sms" ? "Bank or UPI message" : "Bank statement (CSV)"}
          </button>
        ))}
      </div>

      {error && <div className="notice error" role="alert" style={{ margin: "12px 0" }}><AlertTriangle aria-hidden />{error}</div>}

      {tab === "sms" && !rows && (
        <section className="import-box">
          <label className="field" htmlFor="sms-text">
            <span>Paste one or more messages, with an empty line between them</span>
            <textarea id="sms-text" className="input" rows={8} value={text} maxLength={20000} placeholder={SAMPLE} onChange={(e) => setText(e.target.value)} />
          </label>
          <p className="small muted">Works with HDFC, SBI, ICICI, Axis, Kotak, Google Pay, PhonePe and Paytm messages. The message itself is not stored.</p>
          <button className="btn btn-primary" disabled={busy || !text.trim()} onClick={readSms}>
            {busy ? <Loader2 className="spin" aria-hidden /> : <MessageSquareText aria-hidden />}Read messages
          </button>
        </section>
      )}

      {tab === "csv" && !csv && (
        <section className="import-box">
          <p>In your bank's website, download the account statement as CSV. If you only get Excel, open it and use Save As, then CSV.</p>
          <p className="small muted">Only money you spent is imported. The file itself is not stored.</p>
          <button className="btn btn-primary" disabled={busy} onClick={() => fileRef.current?.click()}>
            {busy ? <Loader2 className="spin" aria-hidden /> : <FileSpreadsheet aria-hidden />}Choose CSV file
          </button>
          <input ref={fileRef} type="file" accept=".csv,text/csv" hidden data-testid="csv-input"
            onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) void readCsv(f); }} />
        </section>
      )}

      {csv && file && (
        <details className="mapping" open={rows?.length === 0}>
          <summary>{rows?.length === 0 ? "Tell us which column is which" : "Wrong columns? Change them"}</summary>
          <div className="mapping-grid">
            {FIELDS.map(({ key, label }) => (
              <label className="field" key={key}>
                <span>{label}</span>
                <select className="select" value={csv.mapping[key] ?? ""} disabled={busy}
                  onChange={(e) => void readCsv(file, { ...csv.mapping, [key]: e.target.value === "" ? null : Number(e.target.value) })}>
                  <option value="">Not in this file</option>
                  {csv.columns.map((c, i) => <option key={i} value={i}>{c}{csv.sample[0]?.[i] ? ` (${csv.sample[0][i].slice(0, 24)})` : ""}</option>)}
                </select>
              </label>
            ))}
          </div>
        </details>
      )}

      {rows && (
        <section data-testid="import-rows">
          {summary && <p className="small muted" style={{ margin: "12px 0" }}>Left out: {summary}.</p>}
          {csv?.truncated && <p className="notice">Only the first 300 rows are shown. Import a shorter period for the rest.</p>}
          {rows.length === 0 ? (
            <div className="empty"><h3>No payments found</h3><p>{tab === "sms" ? "Paste the full message, including the amount." : "Check the columns above."}</p></div>
          ) : (
            <ul className="import-list">
              {rows.map((r) => {
                const problem = r.on ? rowError(r) : null;
                return (
                  <li key={r.id} className={r.on ? "" : "off"} data-testid="import-row">
                    <input type="checkbox" checked={r.on} aria-label={`Import ${r.merchant || "this row"}, ${inr(Number(r.amount) || 0)}`}
                      onChange={(e) => change(r.id, { on: e.target.checked })} />
                    <input className="input" aria-label="Merchant" value={r.merchant} maxLength={80} placeholder="Merchant" onChange={(e) => change(r.id, { merchant: e.target.value })} />
                    <input className="input num" aria-label="Amount" type="number" min={0} step="0.01" value={r.amount} onChange={(e) => change(r.id, { amount: e.target.value })} />
                    <input className="input" aria-label="Date" type="date" max={todayISO()} value={r.date} onChange={(e) => change(r.id, { date: e.target.value })} />
                    <select className="select" aria-label="Category" value={r.category} onChange={(e) => change(r.id, { category: e.target.value as Category })}>
                      {CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
                    </select>
                    {(problem || r.note) && <p className={problem ? "row-note bad" : "row-note"}>{problem ?? r.note}</p>}
                  </li>
                );
              })}
            </ul>
          )}
          <div className="form-actions">
            <button className="btn" onClick={clear}>Start over</button>
            <button className="btn btn-primary" disabled={busy || chosen.length === 0 || invalid} onClick={save}>
              {busy && <Loader2 className="spin" aria-hidden />}Save {plural(chosen.length, "expense")}
            </button>
          </div>
        </section>
      )}
    </>
  );
}
