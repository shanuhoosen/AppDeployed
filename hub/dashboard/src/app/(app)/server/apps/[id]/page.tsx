"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { api, when } from "@/lib/api";
import LineChart from "@/components/LineChart";
import { bytes, duration } from "@/lib/units";

type Proc = { pid: number; name: string; cmd: string; cpu_percent: number; memory: number; threads: number; started_at: string; ports: string[] };
type Detail = {
  app_id: number; slug: string; name: string; folder: string; url: string | null; repo: string | null; version: string | null;
  in_production: boolean; running: boolean; cpu_percent: number; memory: number; memory_percent: number; processes: number;
  disk: number | null; disk_state: "ok" | "missing" | "pending"; apps_dir: string; up_since: string | null; ports: string[]; process_list: Proc[]; last_seen_at: string | null;
  history: { t: string; cpu: number; memory: number; processes: number }[];
};

const BLUE = "var(--series1)";
const RANGES = [{ h: 1, label: "Last hour" }, { h: 24, label: "24 hours" }, { h: 168, label: "7 days" }];
const since = (iso: string | null) => (iso ? Math.max(0, (Date.now() - new Date(iso.endsWith("Z") ? iso : iso + "Z").getTime()) / 1000) : 0);

export default function AppUsagePage() {
  const { id } = useParams<{ id: string }>();
  const [d, setD] = useState<Detail | null>(null);
  const [hours, setHours] = useState(24);
  const [err, setErr] = useState("");

  useEffect(() => {
    const load = () => api<Detail>(`/api/server/apps/${id}?hours=${hours}`).then((x) => { setD(x); setErr(""); }).catch((e) => setErr(e.message));
    load();
    const t = setInterval(load, 10000);
    return () => clearInterval(t);
  }, [id, hours]);

  if (err && !d) return <p className="err">{err}</p>;
  if (!d) return <p className="muted">Loading…</p>;
  return (
    <>
      <p className="small"><Link href="/server">← Server</Link></p>
      <h1>{d.name}</h1>
      <p className="muted">
        Folder <code>{d.apps_dir.replace(/[\\/]$/, "")}/{d.folder}</code>
        {d.url && <> · <a href={d.url} target="_blank" rel="noreferrer">{d.url}</a></>}
        {d.version && <> · version {d.version}</>}
        {" "}· last check-in {d.last_seen_at ? when(d.last_seen_at) : "never"} · updates every 10 seconds.
      </p>
      <div className="stats">
        <div className="stat"><div className="small muted">Status</div><b>{d.running ? "Running" : "Not running"}</b>
          <div className="small muted">{d.up_since ? `up ${duration(since(d.up_since))}` : "no processes in its folder"}</div></div>
        <div className="stat"><div className="small muted">CPU</div><b>{d.cpu_percent}%</b><div className="small muted">share of one core</div></div>
        <div className="stat"><div className="small muted">Memory</div><b>{bytes(d.memory)}</b><div className="small muted">{d.memory_percent}% of the server</div></div>
        <div className="stat"><div className="small muted">Processes</div><b>{d.processes}</b><div className="small muted">{d.ports.length ? `listening on ${d.ports.join(", ")}` : "no listening ports"}</div></div>
        <div className="stat"><div className="small muted">Folder size</div><b>{d.disk_state === "ok" && d.disk !== null ? bytes(d.disk) : d.disk_state === "missing" ? "–" : "…"}</b><div className="small muted">{d.disk_state === "missing" ? "folder not found on the server" : "code, data and logs"}</div></div>
      </div>

      <div className="filters">
        {RANGES.map((r) => <button key={r.h} className={`btn ${hours === r.h ? "" : "secondary"}`} onClick={() => setHours(r.h)}>{r.label}</button>)}
      </div>
      <div className="charts">
        <LineChart title="CPU (share of one core)" rows={d.history} series={[{ key: "cpu", label: "CPU", color: BLUE }]}
          format={(v) => (v < 10 ? `${v.toFixed(1)}%` : `${Math.round(v)}%`)} longTime={hours > 24} />
        <LineChart title="Memory" rows={d.history} series={[{ key: "memory", label: "Memory", color: BLUE }]} format={bytes} longTime={hours > 24} />
      </div>

      <h2>Processes</h2>
      <table>
        <thead><tr><th>Process</th><th>CPU</th><th>Memory</th><th>Threads</th><th>Ports</th><th>Started</th><th>PID</th></tr></thead>
        <tbody>
          {d.process_list.map((p) => (
            <tr key={p.pid}>
              <td>{p.name}<div className="small muted" style={{ wordBreak: "break-all" }}>{p.cmd}</div></td>
              <td>{p.cpu_percent}%</td><td>{bytes(p.memory)}</td><td>{p.threads}</td>
              <td className="small">{p.ports.join(", ")}</td>
              <td className="small">{when(p.started_at)}<div className="muted">up {duration(since(p.started_at))}</div></td>
              <td className="muted">{p.pid}</td>
            </tr>
          ))}
          {!d.process_list.length && <tr><td colSpan={7} className="muted">Nothing is running from this app&apos;s folder. If the app runs from another folder, set it on the Apps screen.</td></tr>}
        </tbody>
      </table>
      <p className="small muted">A restart shows as a later start time and a short uptime. CPU is a share of one core, so a busy app can pass 100%.</p>
    </>
  );
}
