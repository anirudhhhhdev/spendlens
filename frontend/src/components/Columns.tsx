import { useEffect, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import { inr, inrShort } from "../lib/format";
import { niceScale } from "../lib/scale";

export type Column = { key: string; tick: string; label: string; total: number; count: number };

/** Column chart of one measure. Point, tap or use the arrow keys to read a column; click or Enter opens its expenses. */
export function Columns({ data, label, onPick }: { data: Column[]; label: string; onPick: (c: Column) => void }) {
  const wrap = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(640);
  const [active, setActive] = useState<number | null>(null);

  useEffect(() => {
    const el = wrap.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setWidth(Math.max(260, Math.round(e.contentRect.width))));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const n = data.length;
  const height = width < 500 ? 210 : 250;
  const m = { top: 22, right: 4, bottom: 26, left: 48 };
  const [iw, ih] = [width - m.left - m.right, height - m.top - m.bottom];
  const { max, ticks } = niceScale(Math.max(...data.map((d) => d.total), 1));
  const band = iw / Math.max(n, 1);
  const bar = Math.max(1.5, Math.min(24, band - 2, band * 0.7));
  const x = (i: number) => m.left + band * (i + 0.5);
  const y = (v: number) => m.top + ih - (v / max) * ih;
  const every = Math.ceil(n / Math.max(1, Math.floor(iw / 58))); // room for the labels below
  const top = data.reduce((best, d, i) => (d.total > data[best].total ? i : best), 0);
  const current = active !== null && active < n ? active : null;
  const shown = current === null ? null : data[current];

  function column(i: number) {
    const h = m.top + ih - y(data[i].total);
    const r = Math.min(4, bar / 2, h);
    const [l, t, b] = [x(i) - bar / 2, y(data[i].total), m.top + ih];
    return `M${l},${b}V${t + r}Q${l},${t} ${l + r},${t}H${l + bar - r}Q${l + bar},${t} ${l + bar},${t + r}V${b}Z`;
  }
  const at = (e: PointerEvent<SVGRectElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    return Math.min(n - 1, Math.max(0, Math.floor(((e.clientX - r.left) / r.width) * n)));
  };
  function onKey(e: KeyboardEvent) {
    const from = current ?? (e.key === "ArrowLeft" ? n : -1);
    const to = { ArrowRight: from + 1, ArrowLeft: from - 1, Home: 0, End: n - 1 }[e.key];
    if (to !== undefined) { e.preventDefault(); setActive(Math.min(n - 1, Math.max(0, to))); }
    else if (e.key === "Enter" && shown && shown.count > 0) onPick(shown);
    else if (e.key === "Escape") setActive(null);
  }

  return (
    <div className="chart-wrap" ref={wrap}>
      <div className="chart-focus" role="group" tabIndex={0} aria-label={`${label}. Use the arrow keys to read each column and Enter to open its expenses.`}
        onKeyDown={onKey} onBlur={() => setActive(null)}>
        <svg width={width} height={height} aria-hidden>
          {ticks.map((t) => (
            <g key={t}>
              <line x1={m.left} x2={m.left + iw} y1={y(t)} y2={y(t)} stroke={t === 0 ? "#4a4f49" : "#e4dccb"} strokeWidth={1} />
              <text x={m.left - 8} y={y(t)} dy="0.32em" textAnchor="end" fontSize={11} fill="#6f6a5d" className="num">{inrShort(t)}</text>
            </g>
          ))}
          {data.map((d, i) => d.total > 0 && (
            <path key={d.key} d={column(i)} fill="#2a6a4c" opacity={current === null || current === i ? 1 : 0.45} />
          ))}
          {data.map((d, i) => i % every === 0 && (
            <text key={d.key} x={x(i)} y={height - 8} textAnchor="middle" fontSize={11} fill="#6f6a5d">{d.tick}</text>
          ))}
          {data[top]?.total > 0 && current === null && (
            <text x={Math.min(Math.max(x(top), m.left + 24), width - 28)} y={y(data[top].total) - 7} textAnchor="middle" fontSize={12} fontWeight={600} fill="#1d2420">
              {inrShort(data[top].total)}
            </text>
          )}
          <rect x={m.left} y={0} width={iw} height={height} fill="transparent" style={{ cursor: "pointer" }}
            onPointerMove={(e) => setActive(at(e))} onPointerLeave={() => setActive(null)}
            onClick={(e) => { const c = data[at(e as unknown as PointerEvent<SVGRectElement>)]; if (c.count > 0) onPick(c); }} />
        </svg>
      </div>
      {shown && current !== null && (
        <div className="tooltip" style={{ left: Math.min(Math.max(x(current), 80), width - 80), top: Math.max(y(shown.total), 56) }}>
          <b>{inr(shown.total)}</b><br />{shown.label}, {shown.count} purchase{shown.count === 1 ? "" : "s"}
        </div>
      )}
      <p className="visually-hidden" aria-live="polite">{shown ? `${shown.label}: ${inr(shown.total)}, ${shown.count} purchases` : ""}</p>
    </div>
  );
}
