"use client";

import { useRef, useState } from "react";

// A small line chart: one y-axis, 2px lines, recessive grid, crosshair + tooltip on hover, a legend when there is
// more than one series, and a table view for anyone who can't read the lines.

export type Series = { key: string; label: string; color: string };
type Row = Record<string, number | string>;

const W = 640, H = 200, L = 66, R = 12, T = 12, B = 26;

function timeLabel(iso: string, long: boolean, seconds = false) {
  const d = new Date(iso.endsWith("Z") ? iso : iso + "Z");
  if (seconds) return d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit", second: "2-digit" });
  return long ? d.toLocaleString(undefined, { weekday: "short", hour: "2-digit", minute: "2-digit" })
    : d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });
}

export default function LineChart({ title, rows, series, max, format, longTime, seconds }: {
  title: string; rows: Row[]; series: Series[]; max?: number; format: (v: number) => string; longTime?: boolean; seconds?: boolean;
}) {
  const ref = useRef<SVGSVGElement>(null);
  const [hover, setHover] = useState<number | null>(null);
  const top = max ?? Math.max(1, ...rows.flatMap((r) => series.map((s) => Number(r[s.key]) || 0))) * 1.1;
  const x = (i: number) => L + (rows.length <= 1 ? 0 : (i / (rows.length - 1)) * (W - L - R));
  const y = (v: number) => T + (1 - Math.min(v, top) / top) * (H - T - B);
  const ticks = [0, top / 2, top];

  function move(e: React.MouseEvent) {
    const box = ref.current?.getBoundingClientRect();
    if (!box || !rows.length) return;
    const px = ((e.clientX - box.left) / box.width) * W;
    const i = Math.round(((px - L) / (W - L - R)) * (rows.length - 1));
    setHover(Math.max(0, Math.min(rows.length - 1, i)));
  }

  const h = hover !== null ? rows[hover] : null;
  return (
    <figure className="chart card">
      <figcaption>
        <b>{title}</b>
        {series.length > 1 && (
          <span className="legend">{series.map((s) => <span key={s.key}><i style={{ background: s.color }} />{s.label}</span>)}</span>
        )}
      </figcaption>
      {!rows.length ? <p className="muted small">{seconds ? "Waiting for the first live reading…" : "No readings yet. The first arrives a minute after the API starts."}</p> : (
        <div style={{ position: "relative" }}>
          <svg ref={ref} viewBox={`0 0 ${W} ${H}`} onMouseMove={move} onMouseLeave={() => setHover(null)} role="img" aria-label={title}>
            {ticks.map((t, i) => (
              <g key={i}>
                <line x1={L} x2={W - R} y1={y(t)} y2={y(t)} style={{ stroke: i === 0 ? "var(--axis)" : "var(--grid)" }} strokeWidth="1" />
                <text x={L - 6} y={y(t) + 4} textAnchor="end" className="axis">{format(t)}</text>
              </g>
            ))}
            <text x={L} y={H - 6} className="axis">{timeLabel(String(rows[0].t), !!longTime, seconds)}</text>
            <text x={W - R} y={H - 6} textAnchor="end" className="axis">{timeLabel(String(rows[rows.length - 1].t), !!longTime, seconds)}</text>
            {series.map((s) => (
              <polyline key={s.key} fill="none" style={{ stroke: s.color }} strokeWidth="2" strokeLinejoin="round" strokeLinecap="round"
                points={rows.map((r, i) => `${x(i)},${y(Number(r[s.key]) || 0)}`).join(" ")} />
            ))}
            {h && hover !== null && (
              <g>
                <line x1={x(hover)} x2={x(hover)} y1={T} y2={H - B} style={{ stroke: "var(--muted)" }} strokeWidth="1" />
                {series.map((s) => <circle key={s.key} cx={x(hover)} cy={y(Number(h[s.key]) || 0)} r="4" style={{ fill: s.color, stroke: "var(--panel)" }} strokeWidth="2" />)}
              </g>
            )}
          </svg>
          {h && hover !== null && (
            <div className="tip" style={{ left: `${(x(hover) / W) * 100}%` }}>
              <div className="small muted">{timeLabel(String(h.t), true, seconds)}</div>
              {series.map((s) => <div key={s.key}><i style={{ background: s.color }} />{s.label}: <b>{format(Number(h[s.key]) || 0)}</b></div>)}
            </div>
          )}
        </div>
      )}
      {rows.length > 0 && (
        <details className="small">
          <summary>Show as table</summary>
          <table>
            <thead><tr><th>Time</th>{series.map((s) => <th key={s.key}>{s.label}</th>)}</tr></thead>
            <tbody>{rows.slice(-48).reverse().map((r, i) => (
              <tr key={i}><td>{timeLabel(String(r.t), true, seconds)}</td>{series.map((s) => <td key={s.key}>{format(Number(r[s.key]) || 0)}</td>)}</tr>
            ))}</tbody>
          </table>
        </details>
      )}
    </figure>
  );
}
