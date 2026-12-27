import { AlertTriangle, Info, Sparkles } from "lucide-react";
import type { Category, Suggestion } from "../lib/types";
import { pct } from "../lib/format";

// A calibrated probability is never truly certain; don't round 0.996 up to "100%".
const sure = (p: number) => (p >= 0.995 ? ">99%" : pct(p));

type Props = {
  suggestion: Suggestion;
  chosen: Category | "";
  onPick: (c: Category) => void;
};

/** Explains the category suggestion: how sure, why, and what to do when the model abstains. */
export function SuggestionNote({ suggestion: s, chosen, onPick }: Props) {
  const status = s.status ?? (s.source === "your correction" ? "override" : "confident");
  const corrected = status !== "unavailable" && chosen && chosen !== "Uncategorised" && chosen !== s.category;
  const why = (s.explanation ?? []).map((e) => e.token).filter(Boolean).slice(0, 4);
  // unsure: always offer the two best guesses (B2); sure: only alternatives with a real chance
  const alts = (status === "low_confidence" ? s.alternatives.slice(0, 2) : s.alternatives.filter((a) => a.p >= 0.08))
    .filter((a) => a.category !== chosen);

  if (status === "override") {
    return (
      <div className="suggest-line" data-testid="suggestion" data-status="override">
        <Sparkles size={12} aria-hidden />
        Using your earlier choice for this merchant: <b>{s.category}</b>
      </div>
    );
  }
  if (status === "unavailable") {
    return (
      <div className="suggest-line warn" data-testid="suggestion" data-status="unavailable">
        <Info size={12} aria-hidden />
        No automatic category right now{s.detail ? ` (${s.detail})` : ""}. Pick one.
      </div>
    );
  }
  return (
    <div className={`suggest-line${status === "low_confidence" ? " warn" : ""}`} data-testid="suggestion" data-status={status}>
      {status === "low_confidence" ? (
        <>
          <AlertTriangle size={12} aria-hidden />
          <span>
            <b>Not sure.</b> {chosen === "Uncategorised" ? "Is it one of these? You can also leave it Uncategorised." : "Check the category."}
          </span>
        </>
      ) : (
        <>
          <Sparkles size={12} aria-hidden />
          <span>Suggested <b>{s.category}</b> ({sure(s.confidence)} sure)</span>
        </>
      )}
      {why.length > 0 && (
        <span className="why" data-testid="suggestion-why">because of: {why.map((w) => <q key={w}>{w}</q>)}</span>
      )}
      {corrected && <span>· you changed it — we'll remember this merchant</span>}
      {!corrected && alts.map((a) => (
        <button type="button" key={a.category} className={status === "low_confidence" ? "chip chip-lg" : "chip"} onClick={() => onPick(a.category)}>
          {a.category} {pct(a.p)}
        </button>
      ))}
    </div>
  );
}
