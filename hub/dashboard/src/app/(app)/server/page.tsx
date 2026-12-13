"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import LineChart from "@/components/LineChart";
import { bytes, duration, rate } from "@/lib/units";

type Disk = { mount: string; total: number; used: number; free: number; percent: number };
type Proc = { pid: number; name: string; user: string; cpu_percent: number; memory: number };
type Snap = {
  host: string; os: string; uptime_seconds: number;
  cpu: { percent: number; cores: number; load_1m: number | null };
  memory: { total: number; used: number; percent: number }; swap: { total: number; used: number; percent: number };
  disks: Disk[]; network: { in_bps: number; out_bps: number }; processes: Proc[];
  levels: Record<"cpu" | "memory" | "disk", "good" | "warning" | "critical">; thresholds: { warning: number; critical: number };
};
type Sample = { t: string; cpu: number; memory: number; disk: number; net_in: number; net_out: number };

// Validated pairs: #338ced/#e76624 on the dark surface, #257de0/#f47230 on the light one (set per theme in globals.css)
const BLUE = "var(--series1)", ORANGE = "var(--series2)";
const LEVEL = { good: { icon: "●", label: "OK" }, warning: { icon: "▲", label: "High" }, critical: { icon: "■", label: "Critical" } };
const RANGES = [{ h: 1, label: "Last hour" }, { h: 24, label: "24 hours" }, { h: 168, label: "7 days" }];
const pct = (v: number) => `${Math.round(v)}%`;

function Tile({ title, value, sub, lvl }: { title: string; value: string; sub: string; lvl?: keyof typeof LEVEL }) {
  return (
    <div className="stat">
      <div className="small muted">{title}</div>
      <b>{value}</b>
      <div className="small muted">{sub}</div>
      {lvl && <div className={`status ${lvl}`}>{LEVEL[lvl].icon} {LEVEL[lvl].label}</div>}
    </div>
  );
}

export default function ServerPage() {
  const [snap, setSnap] = useState<Snap | null>(null);
  const [hist, setHist] = useState<Sample[]>([]);
  const [hours, setHours] = useState(24);
  const [err, setErr] = useState("");

  useEffect(() => {
    const load = () => api<Snap>("/api/server").then((s) => { setSnap(s); setErr(""); }).catch((e) => setErr(e.message));
    load();
    const t = setInterval(load, 15000);
    return () => clearInterval(t);
  }, []);
  useEffect(() => {
    const load = () => api<{ samples: Sample[] }>(`/api/server/history?hours=${hours}`).then((d) => setHist(d.samples)).catch(() => undefined);
    load();
    const t = setInterval(load, 60000);
    return () => clearInterval(t);
  }, [hours]);

  if (err && !snap) return <p className="err">{err}</p>;
  if (!snap) return <p className="muted">Loading…</p>;
  const main = snap.disks.find((d) => d.mount === "/" || d.mount === "C:\\") || snap.disks[0];
  return (
    <>
      <h1>Server</h1>
      <p className="muted">{snap.host} · {snap.os} · up {duration(snap.uptime_seconds)} · refreshes every 15 seconds.
        Warning above {snap.thresholds.warning}%, critical above {snap.thresholds.critical}% (change in Settings).</p>
      <div className="stats">
        <Tile title="CPU" value={pct(snap.cpu.percent)} lvl={snap.levels.cpu}
          sub={`${snap.cpu.cores} cores${snap.cpu.load_1m !== null ? ` · load ${snap.cpu.load_1m}` : ""}`} />
        <Tile title="Memory" value={pct(snap.memory.percent)} lvl={snap.levels.memory} sub={`${bytes(snap.memory.used)} of ${bytes(snap.memory.total)}`} />
        {main && <Tile title={`Disk ${main.mount}`} value={pct(main.percent)} lvl={snap.levels.disk} sub={`${bytes(main.free)} free of ${bytes(main.total)}`} />}
        <Tile title="Network" value={rate(snap.network.in_bps + snap.network.out_bps)} sub={`in ${rate(snap.network.in_bps)} · out ${rate(snap.network.out_bps)}`} />
        <Tile title="Swap" value={pct(snap.swap.percent)} sub={`${bytes(snap.swap.used)} of ${bytes(snap.swap.total)}`} />
      </div>

      <div className="filters">
        {RANGES.map((r) => <button key={r.h} className={`btn ${hours === r.h ? "" : "secondary"}`} onClick={() => setHours(r.h)}>{r.label}</button>)}
      </div>
      <div className="charts">
        <LineChart title="CPU" rows={hist} series={[{ key: "cpu", label: "CPU", color: BLUE }]} max={100} format={pct} longTime={hours > 24} />
        <LineChart title="Memory" rows={hist} series={[{ key: "memory", label: "Memory", color: BLUE }]} max={100} format={pct} longTime={hours > 24} />
        <LineChart title="Main disk" rows={hist} series={[{ key: "disk", label: "Disk", color: BLUE }]} max={100} format={pct} longTime={hours > 24} />
        <LineChart title="Network" rows={hist} format={rate} longTime={hours > 24}
          series={[{ key: "net_in", label: "In", color: BLUE }, { key: "net_out", label: "Out", color: ORANGE }]} />
      </div>

      <h2>Disks</h2>
      <table>
        <thead><tr><th>Mount</th><th>Used</th><th>Free</th><th>Size</th><th>Use</th></tr></thead>
        <tbody>{snap.disks.map((d) => (
          <tr key={d.mount}><td>{d.mount}</td><td>{bytes(d.used)}</td><td>{bytes(d.free)}</td><td>{bytes(d.total)}</td>
            <td><div className="meter" aria-label={`${pct(d.percent)} used`}><span style={{ width: `${d.percent}%` }} /></div> {pct(d.percent)}</td></tr>
        ))}</tbody>
      </table>

      <h2>Busiest processes</h2>
      <p className="muted">CPU is a share of one core, so a busy program can pass 100%. Processes the hub isn&apos;t allowed to read, such as protected system services, aren&apos;t listed.</p>
      <table>
        <thead><tr><th>Process</th><th>User</th><th>CPU</th><th>Memory</th><th>PID</th></tr></thead>
        <tbody>{snap.processes.map((p) => (
          <tr key={p.pid}><td>{p.name}</td><td>{p.user}</td><td>{p.cpu_percent}%</td><td>{bytes(p.memory)}</td><td className="muted">{p.pid}</td></tr>
        ))}
        {snap.processes.length === 0 && <tr><td colSpan={5} className="muted">Gathering the process list, it appears within a few seconds.</td></tr>}
        </tbody>
      </table>
    </>
  );
}
