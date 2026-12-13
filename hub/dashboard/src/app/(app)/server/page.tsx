"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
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
type AppUse = { app_id: number; slug: string; name: string; folder: string; in_production: boolean; running: boolean;
  cpu_percent: number; memory: number; memory_percent: number; processes: number; disk: number | null; disk_state: "ok" | "missing" | "pending" };
type Apps = { apps_dir: string; interval_seconds: number; apps: AppUse[];
  unregistered: { folder: string; cpu_percent: number; memory: number; processes: number; disk: number | null }[] };
type Sample = { t: string; cpu: number; memory: number; disk: number; net_in: number; net_out: number };

// Validated pairs: #338ced/#e76624 on the dark surface, #257de0/#f47230 on the light one (set per theme in globals.css)
const BLUE = "var(--series1)", ORANGE = "var(--series2)";
const LEVEL = { good: { icon: "●", label: "OK" }, warning: { icon: "▲", label: "High" }, critical: { icon: "■", label: "Critical" } };
const RANGES = [{ h: 0, label: "Live" }, { h: 1, label: "Last hour" }, { h: 24, label: "24 hours" }, { h: 168, label: "7 days" }];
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
  const [hours, setHours] = useState(0);
  const [live, setLive] = useState<Sample[]>([]);
  const [liveLevels, setLiveLevels] = useState<Snap["levels"] | null>(null);
  const [err, setErr] = useState("");
  const [apps, setApps] = useState<Apps | null>(null);

  useEffect(() => {
    const load = () => api<Apps>("/api/server/apps").then(setApps).catch(() => undefined);
    load();
    const t = setInterval(load, 10000);
    return () => clearInterval(t);
  }, []);
  useEffect(() => {
    const load = () => api<Snap>("/api/server").then((s) => { setSnap(s); setErr(""); }).catch((e) => setErr(e.message));
    load();
    const t = setInterval(load, 10000);   // disks, processes, uptime
    return () => clearInterval(t);
  }, []);
  useEffect(() => {
    // live readings every 2 seconds; only the new ones are fetched, and the last five minutes are kept
    let last: string | null = null;
    let stopped = false;
    const load = () => api<{ samples: Sample[]; levels: Snap["levels"] | null }>(
      `/api/server/live${last ? `?since=${encodeURIComponent(last)}` : ""}`).then((d) => {
      if (stopped || !d.samples.length) return;
      last = d.samples[d.samples.length - 1].t;
      setLive((prev) => [...prev, ...d.samples].slice(-150));
      if (d.levels) setLiveLevels(d.levels);
    }).catch(() => undefined);
    load();
    const t = setInterval(load, 2000);
    return () => { stopped = true; clearInterval(t); };
  }, []);
  useEffect(() => {
    if (hours === 0) return;
    const load = () => api<{ samples: Sample[] }>(`/api/server/history?hours=${hours}`).then((d) => setHist(d.samples)).catch(() => undefined);
    load();
    const t = setInterval(load, 60000);
    return () => clearInterval(t);
  }, [hours]);

  if (err && !snap) return <p className="err">{err}</p>;
  if (!snap) return <p className="muted">Loading…</p>;
  const main = snap.disks.find((d) => d.mount === "/" || d.mount === "C:\\") || snap.disks[0];
  const now = live[live.length - 1];
  const levels = liveLevels ?? snap.levels;
  const cpu = now ? now.cpu : snap.cpu.percent, mem = now ? now.memory : snap.memory.percent;
  const net = now ? { in_bps: now.net_in, out_bps: now.net_out } : snap.network;
  const rows = hours === 0 ? live : hist, long = hours > 24, secs = hours === 0;
  return (
    <>
      <h1>Server</h1>
      <p className="muted">{snap.host} · {snap.os} · up {duration(snap.uptime_seconds)} · live, updating every 2 seconds.
        Warning above {snap.thresholds.warning}%, critical above {snap.thresholds.critical}% (change in Settings).</p>
      <div className="stats">
        <Tile title="CPU" value={pct(cpu)} lvl={levels.cpu}
          sub={`${snap.cpu.cores} cores${snap.cpu.load_1m !== null ? ` · load ${snap.cpu.load_1m}` : ""}`} />
        <Tile title="Memory" value={pct(mem)} lvl={levels.memory} sub={`${bytes(snap.memory.total * mem / 100)} of ${bytes(snap.memory.total)}`} />
        {main && <Tile title={`Disk ${main.mount}`} value={pct(now ? now.disk : main.percent)} lvl={levels.disk} sub={`${bytes(main.free)} free of ${bytes(main.total)}`} />}
        <Tile title="Network" value={rate(net.in_bps + net.out_bps)} sub={`in ${rate(net.in_bps)} · out ${rate(net.out_bps)}`} />
        <Tile title="Swap" value={pct(snap.swap.percent)} sub={`${bytes(snap.swap.used)} of ${bytes(snap.swap.total)}`} />
      </div>

      <div className="filters">
        {RANGES.map((r) => <button key={r.h} className={`btn ${hours === r.h ? "" : "secondary"}`} onClick={() => setHours(r.h)}>{r.label}</button>)}
      </div>
      {hours === 0 && live.length < 2 && <p className="muted small">Live readings are starting, the charts fill in over the next few seconds.</p>}
      <div className="charts">
        <LineChart title="CPU" rows={rows} series={[{ key: "cpu", label: "CPU", color: BLUE }]} max={100} format={pct} longTime={long} seconds={secs} />
        <LineChart title="Memory" rows={rows} series={[{ key: "memory", label: "Memory", color: BLUE }]} max={100} format={pct} longTime={long} seconds={secs} />
        <LineChart title="Main disk" rows={rows} series={[{ key: "disk", label: "Disk", color: BLUE }]} max={100} format={pct} longTime={long} seconds={secs} />
        <LineChart title="Network" rows={rows} format={rate} longTime={long} seconds={secs}
          series={[{ key: "net_in", label: "In", color: BLUE }, { key: "net_out", label: "Out", color: ORANGE }]} />
      </div>

      <h2>Apps on this server</h2>
      <p className="muted">What each app uses right now, counted from the processes running in its folder under <code>{apps?.apps_dir || "~/apps"}</code>. Updates every 10 seconds. Click an app for its details.</p>
      <table>
        <thead><tr><th>App</th><th>Status</th><th>CPU</th><th>Memory</th><th>Processes</th><th>Folder size</th></tr></thead>
        <tbody>
          {apps?.apps.map((a) => (
            <tr key={a.app_id} className="clickable" onClick={() => { window.location.href = `/server/apps/${a.app_id}`; }}>
              <td><Link href={`/server/apps/${a.app_id}`}>{a.name}</Link><div className="small muted">{a.folder}</div></td>
              <td>{a.running ? <span className="status good">● Running</span> : <span className="status muted">○ Not running</span>}</td>
              <td>{a.cpu_percent}%</td>
              <td>{bytes(a.memory)}<div className="small muted">{a.memory_percent}% of memory</div></td>
              <td>{a.processes}</td>
              <td>{a.disk_state === "ok" && a.disk !== null ? bytes(a.disk) : <span className="muted">{a.disk_state === "missing" ? "folder not found" : "…"}</span>}</td>
            </tr>
          ))}
          {apps && !apps.apps.length && <tr><td colSpan={6} className="muted">No apps registered yet.</td></tr>}
          {!apps && <tr><td colSpan={6} className="muted">Loading…</td></tr>}
        </tbody>
      </table>
      {!!apps?.unregistered.length && (
        <p className="small muted">Also running from folders no app is registered for: {apps.unregistered.map((u) => `${u.folder} (${u.cpu_percent}% CPU, ${bytes(u.memory)})`).join(", ")}. Register the app, or set its folder on the Apps screen.</p>
      )}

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
