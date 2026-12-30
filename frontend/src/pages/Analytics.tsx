import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { AlertTriangle, ArrowDownRight, ArrowUpRight } from "lucide-react";
import { api } from "../lib/api";
import type { Analytics as AnalyticsT, Bucket, Category } from "../lib/types";
import { Columns, type Column } from "../components/Columns";
import { Insights, Unusual } from "../components/Purchases";
import { SkeletonBlock } from "../components/Skeleton";
import { dateLabel, dayMonth, inr, inr0, inrShort, monthLabel, monthName, shiftMonth, thisMonth, todayISO } from "../lib/format";

type Grain = "daily" | "weekly" | "monthly";
const GRAINS: { id: Grain; label: string }[] = [{ id: "daily", label: "Days" }, { id: "weekly", label: "Weeks" }, { id: "monthly", label: "Months" }];
const PERIODS = [{ id: "1", label: "This month" }, { id: "3", label: "3 months" }, { id: "6", label: "6 months" }, { id: "12", label: "12 months" }];

const addDays = (iso: string, n: number) => {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d + n)).toISOString().slice(0, 10);
};
const lastDay = (month: string) => addDays(`${shiftMonth(month, 1)}-01`, -1);

export default function Analytics() {
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const period = params.get("period") ?? "6";
  const custom = period === "custom";
  const start = custom ? params.get("start") ?? "" : `${shiftMonth(thisMonth(), 1 - (Number(period) || 6))}-01`;
  const end = custom ? params.get("end") ?? "" : todayISO();
  const [data, setData] = useState<AnalyticsT | null>(null);
  const [loadedKey, setLoadedKey] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [chosen, setChosen] = useState<Grain | null>(null);
  const key = `${start}|${end}`;

  useEffect(() => {
    if (!start || !end) return;
    let live = true;
    api<AnalyticsT>(`/api/insights/analytics?start=${start}&end=${end}`)
      .then((d) => { if (live) { setData(d); setError(null); setLoadedKey(`${start}|${end}`); } })
      .catch((e) => { if (live) { setError(e instanceof Error ? e.message : "Could not load"); setLoadedKey(`${start}|${end}`); } });
    return () => { live = false; };
  }, [start, end]);

  const grain: Grain = chosen ?? (!data || data.monthly.length > 2 ? "monthly" : "daily");
  const open = (patch: Record<string, string>) =>
    navigate(`/app/expenses?${new URLSearchParams({ start: data!.start, end: data!.end, ...patch })}`);

  const column = (b: Bucket): Column => {
    const one = grain === "monthly" ? { tick: monthName(b.key).slice(0, 3), label: monthLabel(b.key) }
      : grain === "weekly" ? { tick: dayMonth(b.key), label: `Week of ${dateLabel(b.key)}` } : { tick: dayMonth(b.key), label: dateLabel(b.key) };
    return { ...b, ...one };
  };
  const pick = (c: Column) => {
    const [from, to] = grain === "monthly" ? [`${c.key}-01`, lastDay(c.key)] : [c.key, grain === "weekly" ? addDays(c.key, 6) : c.key];
    open({ start: from < data!.start ? data!.start : from, end: to > data!.end ? data!.end : to });
  };

  const s = data?.summary;
  const change = data && data.previous.total > 0 ? Math.round((100 * (data.summary.total - data.previous.total)) / data.previous.total) : null;

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Analytics</h1>
          <p className="muted">{start && end ? `${dateLabel(start)} to ${dateLabel(end)}` : "Pick two dates"}</p>
        </div>
      </div>
      <div className="toolbar" role="group" aria-label="Period">
        {PERIODS.map((p) => (
          <button key={p.id} type="button" aria-pressed={period === p.id} className={`chip chip-lg${period === p.id ? " on" : ""}`}
            onClick={() => { setChosen(null); setParams({ period: p.id }, { replace: true }); }}>{p.label}</button>
        ))}
        <button type="button" aria-pressed={custom} className={`chip chip-lg${custom ? " on" : ""}`}
          onClick={() => { setChosen(null); setParams({ period: "custom", start, end }, { replace: true }); }}>Pick dates</button>
        {custom && (
          <span className="date-range">
            <input className="input" type="date" aria-label="From" value={start} max={end || todayISO()}
              onChange={(e) => setParams({ period: "custom", start: e.target.value, end }, { replace: true })} />
            <span aria-hidden>–</span>
            <input className="input" type="date" aria-label="To" value={end} min={start || undefined} max={todayISO()}
              onChange={(e) => setParams({ period: "custom", start, end: e.target.value }, { replace: true })} />
          </span>
        )}
      </div>

      {error && <div className="notice error" role="alert" style={{ marginBottom: 16 }}><AlertTriangle aria-hidden />{error}</div>}
      {!data && !error && <div aria-busy="true" aria-label="Adding it up"><SkeletonBlock height={120} /><div style={{ height: 24 }} /><SkeletonBlock height={280} /></div>}

      {data && s && (
        <div style={{ opacity: loadedKey === key ? 1 : 0.6 }} aria-busy={loadedKey !== key}>
          <div className="figures" data-testid="analytics-figures">
            <div className="figure hero">
              <p className="eyebrow">Spent</p>
              <p className="value">{inr0(s.total)}</p>
              <p className="sub">{s.count} purchase{s.count === 1 ? "" : "s"}, {inr0(s.per_day)} a day</p>
            </div>
            <div className="figure">
              <p className="eyebrow">vs before</p>
              <p className="value">{change === null ? "—" : (
                <span className={change > 0 ? "delta-up" : "delta-down"} style={{ display: "inline-flex", alignItems: "center" }}>
                  {change > 0 ? <ArrowUpRight size={22} aria-hidden /> : <ArrowDownRight size={22} aria-hidden />}{Math.abs(change)}%
                </span>)}</p>
              <p className="sub num">{data.previous.count ? `${inr0(data.previous.total)} in the ${s.days} days before` : data.previous.comparable ? "nothing spent before" : "you started recording later"}</p>
            </div>
            <div className="figure">
              <p className="eyebrow">Average purchase</p>
              <p className="value num">{s.count ? inr0(s.average) : "—"}</p>
              <p className="sub">{s.count ? `half are under ${inr0(s.median)}` : ""}</p>
            </div>
            <div className="figure">
              <p className="eyebrow">Largest</p>
              <p className="value num">{s.highest ? inr0(s.highest.amount) : "—"}</p>
              <p className="sub">{s.highest ? `${s.highest.merchant}, ${dayMonth(s.highest.date)}` : ""}</p>
            </div>
          </div>

          {s.count === 0 ? (
            <div className="empty">
              <h3>Nothing recorded in this period</h3>
              <p>Pick a longer period, <Link to="/app/scan">scan a receipt</Link> or <Link to="/app/import">import from your bank</Link>.</p>
            </div>
          ) : (
            <>
              <section className="section" aria-labelledby="time-h">
                <div className="section-head">
                  <h2 id="time-h">Spending over time</h2>
                  <div className="segmented" role="group" aria-label="Show by">
                    {GRAINS.map((g) => <button key={g.id} type="button" aria-pressed={grain === g.id} className={grain === g.id ? "on" : ""}
                      onClick={() => setChosen(g.id)}>{g.label}</button>)}
                  </div>
                </div>
                <Columns data={data[grain].map(column)} label={`Spending by ${grain === "daily" ? "day" : grain === "weekly" ? "week" : "month"}`} onPick={pick} />
                <details className="evidence">
                  <summary>Show as a table</summary>
                  <div className="table-scroll" style={{ maxHeight: 320, overflowY: "auto" }} tabIndex={0} role="region" aria-label="Spending over time, as a table">
                    <table className="ledger"><thead><tr><th>Period</th><th className="amt">Purchases</th><th className="amt">Spent</th></tr></thead>
                      <tbody>{data[grain].map(column).map((c) => <tr key={c.key}><td>{c.label}</td><td className="num" style={{ textAlign: "right" }}>{c.count}</td><td className="amt">{inr(c.total)}</td></tr>)}</tbody>
                    </table>
                  </div>
                </details>
              </section>

              <div className="grid-2">
                <div>
                  <Bars title="By category" hint={data.previous.count ? `vs the ${s.days} days before` : undefined} rows={data.by_category.map((c) => ({
                    name: c.category, total: c.total, sub: `${Math.round((100 * c.total) / s.total)}% · ${c.count}`,
                    change: !data.previous.count ? undefined : c.previous ? Math.round((100 * (c.total - c.previous)) / c.previous) : null, onOpen: () => open({ category: c.category }) }))} />
                  {data.monthly.length > 1 && <Months data={data} onOpen={(category, month) => open({ category,
                    start: `${month}-01` < data.start ? data.start : `${month}-01`, end: lastDay(month) > data.end ? data.end : lastDay(month) })} />}
                </div>
                <div>
                  <section className="section" aria-labelledby="ins-h" data-testid="analytics-insights">
                    <div className="section-head"><h2 id="ins-h">What stands out</h2></div>
                    <Insights insights={data.insights} />
                  </section>
                  <section className="section" aria-labelledby="unu-h">
                    <div className="section-head"><h2 id="unu-h">Worth a look</h2><span className="muted small">patterns: {monthName(data.alerts_month)}</span></div>
                    <Unusual large={data.large} alerts={data.alerts} history={data.history} quiet="Nothing out of the ordinary." />
                  </section>
                </div>
              </div>

              <div className="grid-2">
                <Bars title={data.by_merchant.length > 10 ? "By merchant (top 10)" : "By merchant"} rows={data.by_merchant.slice(0, 10).map((t) => ({ name: t.merchant, total: t.total,
                  sub: `${t.count} × about ${inr0(t.average)}`, onOpen: () => open({ merchant: t.merchant }) }))} />
                <section className="section" aria-labelledby="rec-h" data-testid="recurring">
                  <div className="section-head"><h2 id="rec-h">Regular payments</h2></div>
                  {data.recurring.length === 0
                    ? <p className="muted">None found yet. A payment counts as regular after three evenly spaced payments of a similar amount.</p>
                    : (
                      <table className="ledger"><tbody>
                        {data.recurring.map((r) => (
                          <tr key={r.merchant + r.amount}>
                            <td><div style={{ fontWeight: 500 }}>{r.merchant}</div>
                              <div className="share">{r.every}, {r.count} so far · next around {dayMonth(r.next)}</div></td>
                            <td className="amt">{r.same_amount ? "" : "~"}{inr0(r.amount)}</td>
                          </tr>
                        ))}
                      </tbody></table>
                    )}
                </section>
              </div>
            </>
          )}
        </div>
      )}
    </>
  );
}

type BarRow = { name: string; total: number; sub: string; change?: number | null; onOpen: () => void };

function Bars({ title, hint, rows }: { title: string; hint?: string; rows: BarRow[] }) {
  const max = Math.max(...rows.map((r) => r.total), 1);
  const id = title.replace(/\W/g, "");
  const changes = rows.some((r) => r.change !== undefined);
  return (
    <section className="section" aria-labelledby={id}>
      <div className="section-head"><h2 id={id}>{title}</h2>{hint && <span className="muted small">{hint}</span>}</div>
      <table className="ledger cat-bars">
        <thead className="visually-hidden"><tr><th>Name</th><th>Share</th><th>Amount</th>{changes && <th>Change</th>}</tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.name} className="clickable" onClick={r.onOpen}>
              <td><button type="button" className="plain" onClick={(e) => { e.stopPropagation(); r.onOpen(); }}>{r.name}</button><div className="share num">{r.sub}</div></td>
              <td className="barcell"><div className="bar-track"><div className="bar-fill" style={{ width: `${(100 * r.total) / max}%` }} /></div></td>
              <td className="amt">{inr0(r.total)}</td>
              {changes && <td className="amt small hide-sm">{r.change === null || r.change === undefined ? <span className="muted">new</span>
                : <span className={r.change > 0 ? "delta-up" : "delta-down"}>{r.change > 0 ? "+" : ""}{r.change}%</span>}</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

/** Category by month: the same green, darker where more was spent. */
function Months({ data, onOpen }: { data: AnalyticsT; onOpen: (category: Category, month: string) => void }) {
  const months = data.monthly.slice(-6);
  const max = Math.max(...months.flatMap((m) => Object.values(m.by_category)), 1);
  return (
    <section className="section" aria-labelledby="cm-h">
      <div className="section-head"><h2 id="cm-h">Month by month</h2><span className="muted small">darker is more</span></div>
      <div className="table-scroll" tabIndex={0} role="region" aria-label="Category by month">
        <table className="heat">
          <thead><tr><th>Category</th>{months.map((m) => <th key={m.key} className="amt">{monthName(m.key).slice(0, 3)}</th>)}</tr></thead>
          <tbody>
            {data.by_category.map((c) => (
              <tr key={c.category}>
                <th scope="row">{c.category}</th>
                {months.map((m) => {
                  const v = m.by_category[c.category] ?? 0;
                  return (
                    <td key={m.key} style={{ background: v ? `rgba(42, 106, 76, ${(0.06 + 0.4 * (v / max)).toFixed(3)})` : undefined }}>
                      {v ? <button type="button" className="plain num" title={`${c.category}, ${monthLabel(m.key)}: ${inr(v)}`}
                        onClick={() => onOpen(c.category, m.key)}>{inrShort(v)}</button> : <span className="muted">–</span>}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
