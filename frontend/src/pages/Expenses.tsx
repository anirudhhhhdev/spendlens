import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { AlertTriangle, ChevronLeft, ChevronRight, Download, FileInput, FileSpreadsheet, Loader2, Plus, ReceiptText, Repeat, Search, Trash2, X } from "lucide-react";
import { api, downloadFile } from "../lib/api";
import { CATEGORIES, type Expense, type ExpensePage } from "../lib/types";
import { ExpenseForm } from "../components/ExpenseForm";
import { QuickAdd } from "../components/QuickAdd";
import { detailsToDraft, emptyDraft, type SubmitBody } from "../lib/draft";
import { ReceiptImage } from "../components/ReceiptImage";
import { useSaveExpense } from "../components/DuplicateGuard";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { SkeletonRows } from "../components/Skeleton";
import { useToast } from "../components/Toast";
import { dateLabel, dayMonth, inr, monthLabel, shiftMonth, thisMonth, todayISO } from "../lib/format";

const LIMIT = 15;
const MONTHS = Array.from({ length: 12 }, (_, i) => shiftMonth(thisMonth(), -i));

export default function Expenses() {
  // the filters live in the address, so charts can link here and Back works
  const [params, setParams] = useSearchParams();
  const get = (k: string) => params.get(k) ?? "";
  const [category, merchant, query, start, end] = [get("category"), get("merchant"), get("q"), get("start"), get("end")];
  const period = params.get("month") ?? (start || end ? "custom" : thisMonth()); // a month, "all" or "custom"
  const month = /^\d{4}-\d{2}$/.test(period) ? period : "";
  const page = Math.max(1, Number(get("page")) || 1);
  const [q, setQ] = useState(query);
  const [merchants, setMerchants] = useState<{ merchant: string; count: number }[]>([]);
  const [version, setVersion] = useState(0); // raised after a change to load again
  const [loaded, setLoaded] = useState<{ key: string; data: ExpensePage | null }>({ key: "", data: null });
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState<Expense | "new" | null>(null);
  const [viewing, setViewing] = useState<Expense | null>(null);
  const [exporting, setExporting] = useState<"csv" | "xlsx" | null>(null);
  const [confirming, setConfirming] = useState<Expense | null>(null);
  const dialogRef = useRef<HTMLDialogElement>(null);
  const { notify } = useToast();
  const { save: saveExpense, dialog } = useSaveExpense();

  /** Change filters; an empty value removes one. Any change goes back to page 1. */
  const change = useCallback((patch: Record<string, string>) => {
    setParams(() => {
      // the router's own copy is old until the page has redrawn: a second quick change would undo the first
      const next = new URLSearchParams(window.location.search);
      for (const [k, v] of Object.entries({ page: "", ...patch })) { if (v) next.set(k, v); else next.delete(k); }
      return next;
    }, { replace: true });
  }, [setParams]);
  const setPage = (n: number) => change({ page: n > 1 ? String(n) : "" });

  useEffect(() => {
    if (q.trim() === query) return;
    const t = window.setTimeout(() => change({ q: q.trim() }), 300);
    return () => window.clearTimeout(t);
  }, [q, query, change]);

  useEffect(() => {
    api<{ merchant: string; count: number }[]>("/api/expenses/merchants").then(setMerchants).catch(() => undefined);
  }, [version]);

  const filters = useMemo(() => {
    const p = new URLSearchParams();
    if (month) p.set("month", month);
    if (!month && start) p.set("start", start);
    if (!month && end) p.set("end", end);
    if (category) p.set("category", category);
    if (merchant) p.set("merchant", merchant);
    if (query) p.set("q", query);
    return p.toString();
  }, [month, start, end, category, merchant, query]);

  const reload = () => setVersion((v) => v + 1);
  const key = `${filters}|${page}|${version}`;
  const { data } = loaded;
  const loading = loaded.key !== key;
  useEffect(() => {
    let live = true;
    api<ExpensePage>(`/api/expenses?page=${page}&limit=${LIMIT}&${filters}`)
      .then((d) => { if (live) { setLoaded({ key, data: d }); setError(null); } })
      .catch((e) => {
        if (!live) return;
        setLoaded((old) => ({ key, data: old.data }));
        setError(e instanceof Error ? e.message : "Could not load expenses");
      });
    return () => { live = false; };
  }, [filters, page, key]);

  useEffect(() => {
    const d = dialogRef.current;
    if (!d) return;
    if (viewing && !d.open) d.showModal();
    if (!viewing && d.open) d.close();
  }, [viewing]);

  async function save(body: SubmitBody) {
    if (editing === "new") {
      if (!await saveExpense(body)) return;
    } else if (editing) {
      const { suggested_category: _s, ...patch } = body;
      void _s;
      await api(`/api/expenses/${editing.id}`, { method: "PATCH", json: patch });
    }
    notify(editing === "new" ? `Added ${body.merchant}` : `Updated ${body.merchant}`);
    setEditing(null);
    reload();
  }

  function remove(e: Expense) {
    setConfirming(e);
  }

  async function reallyRemove(e: Expense) {
    setConfirming(null);
    try {
      await api(`/api/expenses/${e.id}`, { method: "DELETE" });
      if (editing !== "new" && editing?.id === e.id) setEditing(null);
      notify(`Deleted ${e.merchant}${e.receipt_id ? " and its receipt photo" : ""}`);
      reload();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Could not delete", "error");
    }
  }

  async function download(format: "csv" | "xlsx") {
    setExporting(format);
    try {
      await downloadFile(`/api/expenses/export?format=${format}&all_time=${!month && !start && !end}&${filters}`, `spendlens.${format}`);
      notify(`Exported ${data?.total ?? 0} expense${data?.total === 1 ? "" : "s"} as ${format === "csv" ? "CSV" : "Excel"}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Export failed");
    } finally {
      setExporting(null);
    }
  }

  const from = data && data.total ? (data.page - 1) * data.limit + 1 : 0;
  const to = data ? Math.min(data.page * data.limit, data.total) : 0;
  const filtered = Boolean(category || query || merchant);
  const periodLabel = month ? monthLabel(month)
    : start && end ? `${dateLabel(start)} to ${dateLabel(end)}` : start ? `Since ${dateLabel(start)}` : end ? `Until ${dateLabel(end)}` : "All time";
  const months = month && !MONTHS.includes(month) ? [...MONTHS, month] : MONTHS;

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Expenses</h1>
          <p className="muted">{periodLabel}{data ? ` · ${data.total} entr${data.total === 1 ? "y" : "ies"} · ${inr(data.sum)}` : ""}</p>
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <button className="btn" onClick={() => download("csv")} disabled={exporting !== null || !data?.total} title="The expenses listed below">
            {exporting === "csv" ? <Loader2 className="spin" aria-hidden /> : <Download aria-hidden />}Export CSV
          </button>
          <button className="btn" onClick={() => download("xlsx")} disabled={exporting !== null || !data?.total} title="With a summary by category, month and shop">
            {exporting === "xlsx" ? <Loader2 className="spin" aria-hidden /> : <FileSpreadsheet aria-hidden />}Excel
          </button>
          <Link className="btn" to="/app/import"><FileInput aria-hidden />Import</Link>
          <Link className="btn" to="/app/recurring"><Repeat aria-hidden />Recurring</Link>
          <button className="btn btn-primary" onClick={() => setEditing("new")}><Plus aria-hidden />Add expense</button>
        </div>
      </div>

      {!editing && <QuickAdd version={version} onSaved={reload} />}
      {editing && (
        <div className="panel">
          <div className="panel-head">
            <h2>{editing === "new" ? "New expense" : `Edit · ${editing.merchant}`}</h2>
            <button className="btn btn-ghost btn-sm icon-btn" aria-label="Close" onClick={() => setEditing(null)}><X aria-hidden /></button>
          </div>
          <ExpenseForm
            key={editing === "new" ? "new" : editing.id}
            idPrefix="exp"
            initial={editing === "new" ? emptyDraft() : {
              merchant: editing.merchant, amount: String(editing.amount), date: editing.date, category: editing.category,
              tax: String(editing.tax), payment_mode: editing.payment_mode, notes: editing.notes, items: editing.items,
              details: detailsToDraft(editing.details),
            }}
            autoSuggest={editing === "new"}
            submitLabel={editing === "new" ? "Save expense" : "Save changes"}
            onSubmit={save}
            onCancel={() => setEditing(null)}
            extra={editing !== "new" && (
              <button type="button" className="btn btn-ghost btn-danger" onClick={() => remove(editing)}><Trash2 aria-hidden />Delete</button>
            )}
          />
        </div>
      )}

      <div className="toolbar" role="search">
        <label className="search">
          <span className="visually-hidden">Search</span>
          <Search aria-hidden />
          <input className="input" placeholder="Search merchant, item or note" value={q} onChange={(e) => setQ(e.target.value)} />
        </label>
        <label>
          <span className="visually-hidden">Month</span>
          <select className="select" value={period} aria-label="Month" onChange={(e) => change(e.target.value === "custom"
            ? { month: "custom", start: `${month || thisMonth()}-01`, end: todayISO() } : { month: e.target.value, start: "", end: "" })}>
            {months.map((m) => <option key={m} value={m}>{monthLabel(m)}</option>)}
            <option value="all">All time</option>
            <option value="custom">Pick dates…</option>
          </select>
        </label>
        {period === "custom" && (
          <span className="date-range">
            <input className="input" type="date" aria-label="From" value={start} max={end || undefined} onChange={(e) => change({ start: e.target.value })} />
            <span aria-hidden>–</span>
            <input className="input" type="date" aria-label="To" value={end} min={start || undefined} onChange={(e) => change({ end: e.target.value })} />
          </span>
        )}
        <label>
          <span className="visually-hidden">Category</span>
          <select className="select" value={category} onChange={(e) => change({ category: e.target.value })} aria-label="Category">
            <option value="">All categories</option>
            {CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
        </label>
        <label>
          <span className="visually-hidden">Merchant</span>
          <select className="select merchant-filter" value={merchant} onChange={(e) => change({ merchant: e.target.value })} aria-label="Merchant">
            <option value="">All merchants</option>
            {merchant && !merchants.some((m) => m.merchant === merchant) && <option value={merchant}>{merchant}</option>}
            {merchants.map((m) => <option key={m.merchant} value={m.merchant}>{m.merchant} ({m.count})</option>)}
          </select>
        </label>
        {filtered && <button className="btn btn-ghost btn-sm" onClick={() => { setQ(""); change({ q: "", category: "", merchant: "" }); }}>Clear filters</button>}
      </div>

      {error && <div className="notice error" role="alert" style={{ marginBottom: 16 }}><AlertTriangle aria-hidden />{error}</div>}

      {data && data.items.length === 0 && !loading ? (
        <div className="empty">
          <h3>{filtered ? "Nothing matches those filters" : `${month || start || end ? `No expenses: ${periodLabel}` : "No expenses in your ledger yet"}`}</h3>
          <p>{filtered ? "Try another category or search term." : "Scan a bill, add one by hand or import from your bank."}</p>
        </div>
      ) : (
        <div className="table-scroll" aria-busy={loading}>
          <table className="ledger" data-testid="expense-table" style={{ opacity: loading && data ? 0.6 : 1 }}>
            <thead>
              <tr>
                <th className="col-date">Date</th>
                <th>Merchant</th>
                <th className="hide-sm">Category</th>
                <th className="hide-sm">Paid via</th>
                <th className="amt">Amount</th>
                <th className="actions"><span className="visually-hidden">Actions</span></th>
              </tr>
            </thead>
            <tbody>
              {!data && loading && <tr><td colSpan={6}><SkeletonRows rows={8} label="Loading expenses" /></td></tr>}
              {data?.items.map((e) => (
                <tr key={e.id} className="clickable" onClick={() => setEditing(e)} data-testid="expense-row">
                  <td className="num muted col-date">{dayMonth(e.date)}</td>
                  <td>
                    <div className="merchant-cell">
                      <span className="merchant-name">
                        {e.merchant}
                        {e.demo && <span className="pill demo" title="Seeded demo data, not a real purchase">demo</span>}
                        {e.source === "recurring" && <span title="Added by a recurring expense"><Repeat aria-label="Recurring" size={13} /></span>}
                      </span>
                      <span className="small muted show-sm">{e.category}</span>
                      {e.anomaly && (
                        <span className="anomaly-note" title={e.anomaly.detail ?? `Typical: ${inr(e.anomaly.median)}`}>
                          <AlertTriangle aria-hidden />{e.anomaly.reason}
                        </span>
                      )}
                    </div>
                  </td>
                  <td className="hide-sm">
                    {e.category === "Uncategorised"
                      ? <span className="pill warn">Needs a category</span>
                      : <span className="tag">{e.category}</span>}
                  </td>
                  <td className="hide-sm muted small">{e.payment_mode === "Unknown" ? "—" : e.payment_mode}</td>
                  <td className="amt">{inr(e.amount)}</td>
                  <td className="actions" onClick={(ev) => ev.stopPropagation()}>
                    {e.receipt_id && (
                      <button className="btn btn-ghost btn-sm icon-btn" aria-label={`View receipt for ${e.merchant}`} title="View receipt"
                        onClick={() => setViewing(e)}><ReceiptText aria-hidden /></button>
                    )}
                    <button className="btn btn-ghost btn-sm icon-btn btn-danger hide-sm" aria-label={`Delete ${e.merchant}`} title="Delete"
                      onClick={() => remove(e)}><Trash2 aria-hidden /></button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {data && data.total > 0 && (
        <div className="table-foot">
          <span className="num">Showing {from}–{to} of {data.total}</span>
          <div className="pager">
            <button className="btn btn-sm icon-btn" disabled={page <= 1} onClick={() => setPage(page - 1)} aria-label="Previous page"><ChevronLeft aria-hidden /></button>
            <span className="num" style={{ padding: "0 8px" }}>Page {data.page} of {data.pages}</span>
            <button className="btn btn-sm icon-btn" disabled={page >= data.pages} onClick={() => setPage(page + 1)} aria-label="Next page"><ChevronRight aria-hidden /></button>
          </div>
        </div>
      )}

      {dialog}
      <ConfirmDialog
        open={confirming !== null}
        title="Delete this expense?"
        body={confirming ? `${confirming.merchant}, ${inr(confirming.amount)} on ${dateLabel(confirming.date)}${confirming.receipt_id ? ". The receipt photo is deleted too." : "."} This can't be undone.` : ""}
        confirmLabel="Delete"
        onConfirm={() => confirming && reallyRemove(confirming)}
        onCancel={() => setConfirming(null)}
      />

      <dialog ref={dialogRef} className="viewer" onClose={() => setViewing(null)} aria-label="Receipt">
        {viewing?.receipt_id && (
          <>
            <div className="viewer-head">
              <span><b>{viewing.merchant}</b> <span className="muted num">· {dateLabel(viewing.date)} · {inr(viewing.amount)}</span></span>
              <button className="btn btn-ghost btn-sm icon-btn" aria-label="Close" onClick={() => setViewing(null)}><X aria-hidden /></button>
            </div>
            <div className="viewer-body"><ReceiptImage id={viewing.receipt_id} alt={`Receipt from ${viewing.merchant}`} /></div>
          </>
        )}
      </dialog>
    </>
  );
}
