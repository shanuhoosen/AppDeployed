"use client";

import { useEffect, useState } from "react";
import { api, Me } from "@/lib/api";

type S = { key: string; value: string; label: string };

export default function SettingsPage() {
  const [rows, setRows] = useState<S[]>([]);
  const [values, setValues] = useState<Record<string, string>>({});
  const [me, setMe] = useState<Me | null>(null);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  useEffect(() => {
    api<S[]>("/api/settings").then((r) => { setRows(r); setValues(Object.fromEntries(r.map((s) => [s.key, s.value]))); }).catch((e) => setErr(e.message));
    api<Me>("/api/auth/me").then(setMe).catch(() => undefined);
  }, []);

  async function save(e: React.FormEvent) {
    e.preventDefault(); setErr(""); setMsg("");
    try { await api("/api/settings", { method: "PUT", json: { values } }); setMsg("Saved."); } catch (e) { setErr(e instanceof Error ? e.message : "Could not save."); }
  }

  return (
    <>
      <h1>Settings</h1>
      <p className="muted">Stored in the database, so they change without a redeploy. AI usage is counted in tokens, not rands.</p>
      <form className="card field-full" onSubmit={save} style={{ maxWidth: 560 }}>
        {rows.map((s) => (
          <div key={s.key}>
            <label htmlFor={s.key}>{s.label}</label>
            <input id={s.key} value={values[s.key] ?? ""} disabled={me?.role !== "admin"} onChange={(e) => setValues({ ...values, [s.key]: e.target.value })} />
          </div>
        ))}
        {me?.role === "admin" && <button className="btn" style={{ marginTop: 14 }}>Save</button>}
        {msg && <p className="ok">{msg}</p>}{err && <p className="err">{err}</p>}
      </form>
    </>
  );
}
