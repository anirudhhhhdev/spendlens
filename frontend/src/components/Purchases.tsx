import type { ReactNode } from "react";
import { AlertTriangle } from "lucide-react";
import { Link } from "react-router-dom";
import type { Anomaly, History, Insight, Purchase, SpendAlert } from "../lib/types";
import { dayMonth, inr, inr0 } from "../lib/format";

/** The purchases behind a statement, so it can be checked. */
export function PurchaseList({ rows, count }: { rows: Purchase[]; count: number }) {
  return (
    <ul className="purchases">
      {rows.map((p) => (
        <li key={p.id}>
          <span className="muted num">{dayMonth(p.date)}</span><span>{p.merchant}</span><span className="num">{inr(p.amount)}</span>
        </li>
      ))}
      {count > rows.length && <li className="muted">and {count - rows.length} more</li>}
    </ul>
  );
}

function Evidence({ rows, count, children }: { rows: Purchase[]; count: number; children?: ReactNode }) {
  return (
    <details className="evidence">
      <summary>{children ?? (count === 1 ? "Show the purchase" : `Show the ${count} purchases`)}</summary>
      <PurchaseList rows={rows} count={count} />
    </details>
  );
}

export function Insights({ insights }: { insights: Insight[] }) {
  if (insights.length === 0) return <p className="muted">Not enough expenses in this period to say something useful.</p>;
  return (
    <ul className="insights">
      {insights.map((i) => (
        <li key={i.kind + i.text}><p>{i.text}</p><Evidence rows={i.transactions} count={i.count} /></li>
      ))}
    </ul>
  );
}

type Large = Purchase & { anomaly?: Anomaly | null };

/** Large purchases and unusual patterns. Never called fraud: they are things to look at. */
export function Unusual({ large, alerts, history, quiet }: { large: Large[]; alerts: SpendAlert[]; history: History; quiet: string }) {
  return (
    <>
      {large.length + alerts.length === 0 && !history.message && <p className="muted">{quiet}</p>}
      {large.length + alerts.length > 0 && (
        <ul className="anomalies">
          {alerts.map((a) => (
            <li key={a.type + a.title}>
              <div>
                <div style={{ fontWeight: 500 }}><AlertTriangle className="alert-icon" aria-hidden />{a.title}</div>
                <div className="small muted">{a.detail}</div>
                <Evidence rows={a.transactions} count={a.count} />
              </div>
            </li>
          ))}
          {large.map((a) => (
            <li key={a.id}>
              <div>
                <div style={{ fontWeight: 500 }}>{a.merchant} <span className="muted small num">· {dayMonth(a.date)}</span></div>
                <div className="small" style={{ color: "var(--terra-ink)" }}>{a.anomaly?.reason}</div>
                {a.anomaly && <div className="small muted" title={a.anomaly.detail}>Usually about {inr0(a.anomaly.median)}.</div>}
              </div>
              <span className="amt">{inr(a.amount)}</span>
            </li>
          ))}
        </ul>
      )}
      {large.length + alerts.length > 0 && <p className="small muted" style={{ marginTop: 8 }}>Unusual for you, not necessarily wrong.</p>}
      {history.message && <p className="small muted" style={{ marginTop: 8 }} data-testid="history-note">{history.message}</p>}
    </>
  );
}

export function Recent({ rows }: { rows: Purchase[] }) {
  return (
    <table className="ledger">
      <tbody>
        {rows.map((p) => (
          <tr key={p.id}>
            <td className="num muted col-date">{dayMonth(p.date)}</td>
            <td><Link className="plain" to={`/app/expenses?month=${p.date.slice(0, 7)}&merchant=${encodeURIComponent(p.merchant)}`}>{p.merchant}</Link>
              <div className="share">{p.category}</div></td>
            <td className="amt">{inr(p.amount)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
