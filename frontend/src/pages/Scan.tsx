import { useCallback, useEffect, useRef, useState, type DragEvent } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, Camera, Check, CheckCircle2, FileImage, FileInput, FileText, Loader2, PenLine, RotateCcw, ScanLine } from "lucide-react";
import { api, ApiError, uploadFile } from "../lib/api";
import type { Expense, ScanResult, ServerStatus } from "../lib/types";
import { ExpenseForm, type FormHandle } from "../components/ExpenseForm";
import { detailsToDraft, emptyDraft, preselect, type DetailKey, type Draft, type SubmitBody } from "../lib/draft";
import { shrinkPhoto } from "../lib/image";
import { pickValue, type PickField } from "../lib/pick";
import { ReceiptImage } from "../components/ReceiptImage";
import { describe, useSaveExpense } from "../components/DuplicateGuard";
import { Checks } from "../components/Checks";
import { OcrOverlay } from "../components/OcrOverlay";
import { useToast } from "../components/Toast";
import { dateLabel, inr, todayISO } from "../lib/format";

const STEPS = ["Uploading", "Cleaning the photo", "Reading the text", "Checking the totals"];
const MAX_MB = 8;
const PICKS: { field: PickField; label: string }[] = [
  { field: "merchant", label: "Merchant" }, { field: "amount", label: "Total" }, { field: "date", label: "Date" }, { field: "tax", label: "GST" },
];

type Stage =
  | { kind: "idle" }
  | { kind: "reading"; preview: string | null; uploaded: boolean }
  | { kind: "review"; preview: string | null; result: ScanResult }
  | { kind: "manual" }
  | { kind: "saved"; expense: Expense };

export default function Scan() {
  const [stage, setStage] = useState<Stage>({ kind: "idle" });
  const [server, setServer] = useState<ServerStatus | null>(null);
  const [error, setError] = useState<{ text: string; busy?: boolean } | null>(null);
  const [drag, setDrag] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const camRef = useRef<HTMLInputElement>(null);
  const { notify } = useToast();
  const { save: saveExpense, dialog } = useSaveExpense();

  useEffect(() => { api<ServerStatus>("/api/status").then(setServer).catch(() => undefined); }, []);

  const ocrOff = server && !server.ocr_available;

  async function handleFile(original: File | undefined) {
    if (!original) return;
    setError(null);
    const pdf = original.type === "application/pdf";
    if (!pdf && !/^image\/(jpeg|png|webp)$/.test(original.type)) return setError({ text: "Choose a photo (JPG, PNG or WebP) or a PDF." });
    const preview = pdf ? null : URL.createObjectURL(original);
    setStage({ kind: "reading", preview, uploaded: false });
    try {
      const file = pdf ? original : await shrinkPhoto(original);
      if (file.size > MAX_MB * 1024 * 1024) throw new Error(`That file is over ${MAX_MB} MB. Try a smaller one.`);
      const result = await uploadFile<ScanResult>("/api/receipts/scan", file,
        () => setStage((s) => (s.kind === "reading" ? { ...s, uploaded: true } : s)));
      setStage({ kind: "review", preview, result });
    } catch (e) {
      if (preview) URL.revokeObjectURL(preview);
      setStage({ kind: "idle" });
      setError({ text: e instanceof Error ? e.message : "Upload failed", busy: e instanceof ApiError && e.status === 429 });
    }
  }

  function onDrop(e: DragEvent) {
    e.preventDefault();
    setDrag(false);
    handleFile(e.dataTransfer.files?.[0]);
  }

  function reset() {
    if (stage.kind === "review" && stage.result.receipt_id) {
      // unsaved scan: delete the stored photo now instead of waiting for the cleanup job
      api(`/api/receipts/${stage.result.receipt_id}`, { method: "DELETE" }).catch(() => undefined);
    }
    if ((stage.kind === "review" || stage.kind === "reading") && stage.preview) URL.revokeObjectURL(stage.preview);
    setStage({ kind: "idle" });
    setError(null);
    if (fileRef.current) fileRef.current.value = "";
    if (camRef.current) camRef.current.value = "";
  }

  async function save(body: SubmitBody, receiptId?: string | null) {
    const expense = await saveExpense({ ...body, receipt_id: receiptId ?? null });
    if (!expense) return;
    if (stage.kind === "review" && stage.preview) URL.revokeObjectURL(stage.preview);
    setStage({ kind: "saved", expense });
    notify(`Saved ${expense.merchant} to your ledger`);
  }

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Scan a receipt</h1>
          <p className="muted">Printed bills work best — supermarket, restaurant, pharmacy, fuel.</p>
        </div>
        {stage.kind !== "idle" && stage.kind !== "reading" && (
          <button className="btn" onClick={reset}>
            <RotateCcw aria-hidden />{stage.kind === "review" ? "Remove or replace photo" : "Start over"}
          </button>
        )}
      </div>

      {dialog}
      {ocrOff && stage.kind !== "saved" && (
        <div className="notice" role="status" style={{ marginBottom: 20 }}>
          <AlertTriangle aria-hidden />
          <div>
            <b>Text reading is off on this server.</b> Tesseract OCR isn't installed or can't be found, so the fields won't fill in
            by themselves. You can still attach the photo and type the details — install Tesseract and set <code>TESSERACT_CMD</code> in
            <code>backend/.env</code> to turn it on (see README).
          </div>
        </div>
      )}
      {error && (
        <div className={error.busy ? "notice" : "notice error"} role="alert" style={{ marginBottom: 20 }}>
          <AlertTriangle aria-hidden />
          <span>{error.text}{error.busy && <> <button className="linklike" onClick={() => { setError(null); setStage({ kind: "manual" }); }}>Type it in instead</button></>}</span>
        </div>
      )}

      {stage.kind === "idle" && (
        <>
          <div className={`dropzone${drag ? " drag" : ""}`} onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
            onDragLeave={() => setDrag(false)} onDrop={onDrop} data-testid="dropzone">
            <ScanLine className="big-icon" aria-hidden />
            <h2>Drop a photo or PDF of the bill here</h2>
            <p className="muted">JPG, PNG, WebP or PDF, up to {MAX_MB} MB.</p>
            <div className="row">
              <button className="btn btn-primary" onClick={() => fileRef.current?.click()}><FileImage aria-hidden />Choose file</button>
              <button className="btn" onClick={() => camRef.current?.click()}><Camera aria-hidden />Use camera</button>
              <button className="btn btn-ghost" onClick={() => setStage({ kind: "manual" })}><PenLine aria-hidden />Type it in instead</button>
              <Link className="btn btn-ghost" to="/app/import"><FileInput aria-hidden />From SMS or statement</Link>
            </div>
            <input ref={fileRef} type="file" accept="image/jpeg,image/png,image/webp,application/pdf" hidden data-testid="file-input"
              onChange={(e) => handleFile(e.target.files?.[0])} />
            <input ref={camRef} type="file" accept="image/*" capture="environment" hidden
              onChange={(e) => handleFile(e.target.files?.[0])} />
          </div>
          <div className="scan-tips">
            <p><strong>Lay it flat</strong>A dark table behind the paper helps us find its edges and straighten it.</p>
            <p><strong>Fill the frame</strong>Get the whole bill in, top to the total. Tilted is fine, blurry isn't.</p>
            <p><strong>Check the orange fields</strong>Those are the ones we weren't sure about. Fix them before saving.</p>
          </div>
        </>
      )}

      {stage.kind === "reading" && <Reading preview={stage.preview} uploaded={stage.uploaded} />}

      {stage.kind === "review" && <Review stage={stage} onSave={save} onCancel={reset} />}

      {stage.kind === "manual" && (
        <div className="panel" style={{ maxWidth: 720 }}>
          <div className="panel-head"><h2>New expense</h2></div>
          <ExpenseForm initial={emptyDraft()} autoSuggest submitLabel="Save expense" onSubmit={(b) => save(b)} onCancel={reset} idPrefix="manual" />
        </div>
      )}

      {stage.kind === "saved" && (
        <div className="saved" role="status">
          <p className="eyebrow" style={{ display: "flex", alignItems: "center", gap: 6, color: "var(--green-ink)" }}>
            <CheckCircle2 size={14} aria-hidden />Saved to your ledger
          </p>
          <p className="value num">{inr(stage.expense.amount)}</p>
          <p>{stage.expense.merchant} · {stage.expense.category} · {dateLabel(stage.expense.date)}</p>
          <div className="row" style={{ display: "flex", gap: 8, marginTop: 20, flexWrap: "wrap" }}>
            <button className="btn btn-primary" onClick={reset}><ScanLine aria-hidden />Scan another</button>
            <Link className="btn" to="/app/expenses">View expenses</Link>
            <Link className="btn btn-ghost" to="/app">Back to overview</Link>
          </div>
        </div>
      )}
    </>
  );
}

/** The upload step is real; the server does the rest in one request, so those steps follow the usual timing. */
function Reading({ preview, uploaded }: { preview: string | null; uploaded: boolean }) {
  const [ticks, setTicks] = useState(0);
  useEffect(() => {
    if (!uploaded) return;
    const t = window.setInterval(() => setTicks((n) => n + 1), 1200);
    return () => window.clearInterval(t);
  }, [uploaded]);
  const step = uploaded ? Math.min(1 + ticks, STEPS.length - 1) : 0;
  return (
    <div className="review">
      <div className="receipt-pane">
        <div className="receipt-frame">
          {preview ? <img src={preview} alt="Receipt being read" /> : <FileText className="pdf-icon" aria-label="PDF bill" />}
        </div>
      </div>
      <div aria-live="polite">
        <h2 style={{ display: "flex", alignItems: "center", gap: 8 }}><Loader2 className="spin" size={18} aria-hidden />Reading your receipt…</h2>
        <ul className="progress-steps">
          {STEPS.map((s, i) => (
            <li key={s} className={i < step ? "done" : ""}>
              {i < step ? <Check aria-hidden /> : i === step ? <Loader2 className="spin" aria-hidden /> : <span style={{ width: 14 }} />}{s}
            </li>
          ))}
        </ul>
        {ticks > 8 && <p className="small muted" style={{ marginTop: 12 }}>Still working. The free server is slow with large or busy bills.</p>}
      </div>
    </div>
  );
}

function Review({ stage, onSave, onCancel }: {
  stage: { preview: string | null; result: ScanResult };
  onSave: (b: SubmitBody, receiptId: string | null) => Promise<void>;
  onCancel: () => void;
}) {
  const { result: r, preview: photo } = stage;
  const f = r.fields;
  const initial: Draft = {
    merchant: f.merchant.value ?? "",
    amount: f.total.value != null ? f.total.value.toFixed(2) : "",
    date: f.date.value ?? todayISO(),
    category: preselect(r.category),
    tax: (f.tax.value ?? 0).toFixed(2),
    payment_mode: f.payment_mode.value ?? "Unknown",
    notes: "",
    items: r.items.map((i) => ({ name: i.name, qty: i.qty, price: i.price })),
    details: detailsToDraft(Object.fromEntries(Object.entries(r.details ?? {}).map(([k, v]) => [k, v?.value]))),
  };
  const detailConfidence = Object.fromEntries(Object.entries(r.details ?? {})
    .map(([k, v]) => [k, v?.confidence ?? 0])) as Partial<Record<DetailKey, number>>;
  const confidence = r.ocr_available ? {
    merchant: f.merchant.confidence, amount: f.total.confidence, date: f.date.confidence,
    tax: f.tax.confidence, payment_mode: f.payment_mode.confidence,
  } : undefined;
  const threshold = r.review_threshold ?? 0.6;
  const flagged = confidence ? Object.values(confidence).filter((c) => c < threshold).length : 0;
  const [view, setView] = useState<"photo" | "ocr">("photo");
  const preview = r.ocr?.preview;
  const form = useRef<FormHandle>(null);
  const [picked, setPicked] = useState<number[]>([]);
  const toggle = useCallback((i: number) => setPicked((p) => (p.includes(i) ? p.filter((x) => x !== i) : [...p, i])), []);
  // words in the order they are printed, however they were tapped
  const pickedText = [...picked].sort((a, b) => a - b).map((i) => preview?.boxes[i]?.text).join(" ");

  function use(field: PickField) {
    const value = pickValue(field, pickedText);
    if (value === null) return;
    form.current?.fill({ [field]: value });
    setPicked([]);
  }

  return (
    <div className="review" data-testid="review">
      <div className="receipt-pane">
        {preview && (
          <div className="segmented" role="tablist" aria-label="Receipt view">
            <button role="tab" aria-selected={view === "photo"} className={view === "photo" ? "on" : ""}
              onClick={() => setView("photo")}>Your photo</button>
            <button role="tab" aria-selected={view === "ocr"} title="Tap words to use them" className={view === "ocr" ? "on" : ""}
              onClick={() => setView("ocr")}>What OCR read</button>
          </div>
        )}
        {view === "ocr" && preview
          ? (
            <>
              <OcrOverlay preview={preview} picked={picked} onToggle={toggle} />
              <div className="pick-bar" data-testid="pick-bar" aria-live="polite">
                {picked.length === 0 ? <span className="small muted">Something wrong or missing? Tap the right words on the bill to use them.</span> : (
                  <>
                    <span className="small">Use <q>{pickedText}</q> as</span>
                    {PICKS.map(({ field, label }) => (
                      <button key={field} type="button" className="chip chip-lg" disabled={pickValue(field, pickedText) === null}
                        onClick={() => use(field)}>{label}</button>
                    ))}
                    <button type="button" className="linklike small" onClick={() => setPicked([])}>Clear</button>
                  </>
                )}
              </div>
            </>
          )
          : (
            <div className="receipt-frame">
              {photo ? <img src={photo} alt="Uploaded receipt" />
                : r.receipt_id ? <ReceiptImage id={r.receipt_id} alt="First page of the PDF" /> : <FileText className="pdf-icon" aria-label="PDF bill" />}
            </div>
          )}
        {r.ocr && (
          <>
            <div className="ocr-meta num">
              <span>{r.ocr.variant === "pdf text" ? "Text taken from the PDF, no OCR needed" : `OCR confidence ${Math.round(r.ocr.mean_conf)}%`}</span>
              {Boolean(r.ocr.turned) && <span>turned the right way up</span>}
              {r.ocr.cropped && <span>edges found and flattened</span>}
              {Math.abs(r.ocr.skew) > 0.3 && <span>straightened {Math.abs(r.ocr.skew).toFixed(1)}°</span>}
              {r.ocr.ms > 0 && <span>{(r.ocr.ms / 1000).toFixed(1)} s</span>}
              {r.ocr.quality && <span title="Variance of the Laplacian; below 60 the photo is treated as blurred">
                sharpness {Math.round(r.ocr.quality.sharpness)}</span>}
            </div>
            <details className="ocr-text">
              <summary>Show the text we read</summary>
              <pre>{r.ocr.lines.map((l, i) => (
                <span key={i} className={l.conf < 60 ? "low-line" : ""}>{l.text}{"\n"}</span>
              ))}</pre>
            </details>
          </>
        )}
      </div>
      <div>
        <h2>Check the details</h2>
        <p className="muted small" style={{ margin: "4px 0 12px" }}>
          {!r.ocr_available ? "Fill these in from the photo."
            : flagged ? `${flagged} field${flagged > 1 ? "s" : ""} marked in orange — we weren't sure about ${flagged > 1 ? "them" : "it"}.`
            : "Everything read cleanly. Give it a glance and save."}
          {" "}Nothing is saved until you press Save; an unsaved photo is deleted after about {r.expires_hours ?? 24} hours.
        </p>
        {r.duplicates && r.duplicates.length > 0 && (
          <div className="notice" role="status" data-testid="scan-duplicate" style={{ marginBottom: 12 }}>
            <AlertTriangle aria-hidden /><span><b>You may have saved this bill already.</b> {describe(r.duplicates[0])}</span>
          </div>
        )}
        <Checks checks={r.checks ?? []} />
        <ExpenseForm ref={form} initial={initial} confidence={confidence} detailConfidence={detailConfidence}
          otherTotals={(f.total.candidates ?? []).map((c) => c.value)} suggestion={r.category}
          autoSuggest={!r.ocr_available} submitLabel="Save expense" idPrefix="scan"
          onSubmit={(b) => onSave(b, r.receipt_id)} onCancel={onCancel} />
      </div>
    </div>
  );
}
