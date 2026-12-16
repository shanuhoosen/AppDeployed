"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { bytes, duration } from "@/lib/units";

type Db = { engine: "sqlserver" | "postgres" | "sqlite"; server: string; name: string; bytes: number; ok: boolean;
  app_folder: string | null; restore_ok: boolean | null; restore_detail: string | null };
type Row = { app_id: number; slug: string; name: string; folder: string; in_production: boolean; in_backup: boolean;
  files: number; bytes: number; databases: Db[]; state: "ok" | "warning" | "missing" };
type Folder = { folder: string; in_backup: boolean; files: number; bytes: number };
type Restore = { at: string; ok: boolean; restored: number; failed: number;
  results: { kind: string; server: string; name: string; ok: boolean; detail: string }[] };
type Data = { available: false; status_file: string } | {
  available: true; status_file: string; stale: boolean;
  backup: { at: string; snapshot: string; seconds: number; ok: boolean; warnings: string[]; repository: string;
    apps_dir: string; stored_bytes: number; snapshots: number };
  restore_test: Restore | null; apps: Row[]; other_folders: Folder[]; other_databases: Db[] };

const STATE = {
  ok: { cls: "good", icon: "●", label: "Backed up" },
  warning: { cls: "warning", icon: "▲", label: "Check" },
  missing: { cls: "critical", icon: "■", label: "Not backed up" },
};
const ENGINE = { sqlserver: "SQL Server", postgres: "PostgreSQL", sqlite: "SQLite file" };
const when = (iso: string) => new Date(iso).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
const took = (s: number) => (s < 60 ? `${s}s` : duration(s));
const where = (d: Db) => `${ENGINE[d.engine] ?? d.engine}${d.server.startsWith("docker:") ? ` in Docker (${d.server.slice(7)})` : ""}`;

function DbLine({ d }: { d: Db }) {
  return (
    <div>
      <b>{d.name}</b> <span className="small muted">{where(d)} · {d.ok ? bytes(d.bytes) : "dump failed"}</span>
      <div className="small">
        {d.restore_ok === true && <span className="status good">● Restore tested: {d.restore_detail}</span>}
        {d.restore_ok === false && <span className="status critical">■ Restore test failed: {d.restore_detail}</span>}
        {d.restore_ok === null && <span className="muted">Not restore-tested yet (runs Sundays)</span>}
      </div>
    </div>
  );
}

export default function BackupsPage() {
  const [d, setD] = useState<Data | null>(null);
  const [err, setErr] = useState("");
  useEffect(() => {
    const load = () => api<Data>("/api/backups").then((x) => { setD(x); setErr(""); }).catch((e) => setErr(e.message));
    load();
    const t = setInterval(load, 60000);
    return () => clearInterval(t);
  }, []);

  if (err && !d) return <p className="err">{err}</p>;
  if (!d) return <p className="muted">Loading…</p>;
  if (!d.available) return (
    <>
      <h1>Backups</h1>
      <p className="muted">No backup has reported yet. The nightly backup to CipherVault writes <code>{d.status_file}</code> after each run;
        set it up with <code>hub/deploy/vm/backup/setup_backup.sh</code>, or run <code>sudo cv-backup run</code> once.</p>
    </>
  );
  const b = d.backup, rt = d.restore_test;
  const missing = d.apps.filter((a) => a.state === "missing").length;
  return (
    <>
      <h1>Backups</h1>
      <p className="muted">Every night at 03:30 the server&apos;s databases, app folders, settings and Docker volumes are copied, encrypted,
        to CipherVault (data stays in South Africa). Kept: 14 daily, 8 weekly, 12 monthly. Every Sunday the latest copy is restored
        into throwaway databases to prove it works.</p>
      <div className="stats">
        <div className="stat">
          <div className="small muted">Last backup</div><b>{when(b.at)}</b>
          <div className="small muted">snapshot {b.snapshot} · took {took(b.seconds)}</div>
          {d.stale ? <div className="status critical">■ Older than a day</div>
            : b.ok ? <div className="status good">● OK</div> : <div className="status warning">▲ {b.warnings.length} warning(s)</div>}
        </div>
        <div className="stat">
          <div className="small muted">Restore test</div><b>{rt ? (rt.ok ? "Passed" : "Failed") : "Not run yet"}</b>
          <div className="small muted">{rt ? `${when(rt.at)} · ${rt.restored} restored${rt.failed ? `, ${rt.failed} failed` : ""}` : "runs Sundays at 05:30"}</div>
          {rt && <div className={`status ${rt.ok ? "good" : "critical"}`}>{rt.ok ? "● OK" : "■ See below"}</div>}
        </div>
        <div className="stat">
          <div className="small muted">Stored in CipherVault</div><b>{bytes(b.stored_bytes)}</b>
          <div className="small muted">{b.snapshots} snapshot{b.snapshots === 1 ? "" : "s"} kept, of 1 TB</div>
        </div>
        <div className="stat">
          <div className="small muted">Apps</div><b>{d.apps.length - missing} of {d.apps.length}</b>
          <div className="small muted">backed up</div>
          {missing > 0 && <div className="status critical">■ {missing} not backed up</div>}
        </div>
      </div>
      {b.warnings.length > 0 && <div className="err small">{b.warnings.map((w) => <div key={w}>{w}</div>)}</div>}

      <h2>Apps</h2>
      <p className="muted">Each registered app: its folder under <code>{b.apps_dir}</code> in the latest backup, and the databases it uses
        (from its .env files, its Docker Compose folder, and any SQLite files in its folder).</p>
      <table>
        <thead><tr><th>App</th><th>Status</th><th>Folder in backup</th><th>Databases</th></tr></thead>
        <tbody>
          {d.apps.map((a) => (
            <tr key={a.app_id}>
              <td>{a.name}<div className="small muted">{a.folder}</div></td>
              <td><span className={`status ${STATE[a.state].cls}`}>{STATE[a.state].icon} {STATE[a.state].label}</span></td>
              <td>{a.in_backup ? <>{bytes(a.bytes)}<div className="small muted">{a.files.toLocaleString()} files</div></>
                : <span className="muted">folder not found in the backup</span>}</td>
              <td>{a.databases.length ? a.databases.map((x) => <DbLine key={`${x.server}/${x.name}`} d={x} />)
                : <span className="muted">none found</span>}</td>
            </tr>
          ))}
          {!d.apps.length && <tr><td colSpan={4} className="muted">No apps registered yet.</td></tr>}
        </tbody>
      </table>

      {(d.other_folders.length > 0 || d.other_databases.length > 0) && <>
        <h2>Also backed up</h2>
        <p className="muted">Folders and databases on the server that no registered app claims, such as the Docker stack.</p>
        <table>
          <thead><tr><th>What</th><th>Size</th><th>Restore test</th></tr></thead>
          <tbody>
            {d.other_folders.map((f) => (
              <tr key={`f-${f.folder}`}><td>Folder <b>{f.folder}</b></td><td>{bytes(f.bytes)} · {f.files.toLocaleString()} files</td><td className="muted">files are checked by the weekly repository check</td></tr>
            ))}
            {d.other_databases.map((x) => (
              <tr key={`d-${x.server}/${x.name}`}><td>Database <b>{x.name}</b><div className="small muted">{where(x)}</div></td>
                <td>{x.ok ? bytes(x.bytes) : <span className="status critical">■ dump failed</span>}</td>
                <td>{x.restore_ok === true ? <span className="status good">● {x.restore_detail}</span>
                  : x.restore_ok === false ? <span className="status critical">■ {x.restore_detail}</span> : <span className="muted">not yet</span>}</td></tr>
            ))}
          </tbody>
        </table>
      </>}
      <p className="small muted">Stored at {b.repository}. Run <code>sudo cv-backup status</code> on the server for the full snapshot list.</p>
    </>
  );
}
