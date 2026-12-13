"use client";

import { Fragment, useEffect, useState } from "react";
import { api, Me, when } from "@/lib/api";

type Guideline = { id: number; number: number; title: string; description: string; active: boolean };
type Check = { status: "pending" | "pass" | "fail" | "na"; note: string | null; checked_at: string | null; checked_by: string | null };
type AppCol = { id: number; slug: string; name: string; url: string | null; in_production: boolean; production_at: string | null;
  checks: Record<string, Check>; passed: number; failed: number; total: number; complete: boolean };
type Data = { items: Guideline[]; apps: AppCol[] };

const MARK: Record<string, { sym: string; label: string; cls: string }> = {
  pass: { sym: "✓", label: "Passed", cls: "pass" }, fail: { sym: "✗", label: "Failed", cls: "fail" },
  na: { sym: "–", label: "Not applicable", cls: "na" }, pending: { sym: "?", label: "Not checked", cls: "pending" },
};

export default function ChecklistPage() {
  const [data, setData] = useState<Data | null>(null);
  const [me, setMe] = useState<Me | null>(null);
  const [all, setAll] = useState<boolean | null>(null);
  const [open, setOpen] = useState<{ app: AppCol; item: Guideline } | null>(null);
  const [form, setForm] = useState<{ status: string; note: string }>({ status: "pending", note: "" });
  const [newItem, setNewItem] = useState({ title: "", description: "" });
  const [err, setErr] = useState("");
  const admin = me?.role === "admin";

  const load = () => api<Data>(`/api/checklist?production_only=${!all}`).then(setData).catch((e) => setErr(e.message));
  useEffect(() => { setAll(new URLSearchParams(window.location.search).has("all")); }, []);
  useEffect(() => { if (all !== null) load(); }, [all]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { api<Me>("/api/auth/me").then(setMe).catch(() => undefined); }, []);

  function pick(app: AppCol, item: Guideline) {
    const c = app.checks[String(item.id)];
    setOpen({ app, item });
    setForm({ status: c?.status || "pending", note: c?.note || "" });
  }

  async function save() {
    if (!open) return;
    setErr("");
    try {
      await api(`/api/checklist/apps/${open.app.id}/items/${open.item.id}`, { method: "PUT", json: form });
      setOpen(null);
      load();
    } catch (e) { setErr(e instanceof Error ? e.message : "Could not save."); }
  }

  async function addGuideline(e: React.FormEvent) {
    e.preventDefault(); setErr("");
    try { await api("/api/checklist/items", { method: "POST", json: newItem }); setNewItem({ title: "", description: "" }); load(); }
    catch (e) { setErr(e instanceof Error ? e.message : "Could not add."); }
  }

  if (!data) return err ? <p className="err">{err}</p> : <p className="muted">Loading…</p>;
  return (
    <>
      <h1>Deployment checklist</h1>
      <p className="muted">Every app in production against every deployment guideline. {admin ? "Click a cell to record the check." : ""}</p>
      <div className="filters">
        <label style={{ margin: 0 }}><input type="checkbox" checked={!!all} onChange={(e) => setAll(e.target.checked)} /> Also show apps not yet in production</label>
        <span className="small muted">Mark an app as in production on the Apps screen.</span>
      </div>
      {err && <p className="err">{err}</p>}
      {!data.apps.length ? <p className="muted">No apps are marked as in production yet. Tick “In production” for an app on the Apps screen, or show all apps above.</p> : (
        <div style={{ overflowX: "auto" }}>
          <table className="checklist">
            <thead>
              <tr>
                <th>Guideline</th>
                {data.apps.map((a) => (
                  <th key={a.id} className="appcol">
                    {a.name}
                    <div className="small">{a.in_production ? `Live since ${when(a.production_at).split(",")[0]}` : "Not in production"}</div>
                    <div className={`progress ${a.complete ? "done" : a.failed ? "bad" : ""}`}>{a.passed}/{a.total}{a.failed ? ` · ${a.failed} failed` : ""}</div>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {data.items.map((g) => (
                <Fragment key={g.id}>
                  <tr>
                    <td><b>{g.number}. {g.title}</b><div className="small muted">{g.description}</div></td>
                    {data.apps.map((a) => {
                      const c = a.checks[String(g.id)];
                      const m = MARK[c?.status || "pending"];
                      return (
                        <td key={a.id} className={`cell ${m.cls} ${admin ? "clickable" : ""}`} onClick={() => admin && pick(a, g)}
                          title={`${m.label}${c?.note ? ": " + c.note : ""}${c?.checked_by ? ` (${c.checked_by}, ${when(c.checked_at)})` : ""}`}>
                          <span className="sym" aria-label={m.label}>{m.sym}</span>
                          {c?.note && <div className="small">{c.note.length > 60 ? c.note.slice(0, 60) + "…" : c.note}</div>}
                        </td>
                      );
                    })}
                  </tr>
                  {open && open.item.id === g.id && (
                    <tr><td colSpan={data.apps.length + 1}>
                      <div className="card field-full">
                        <h3>{open.app.name} · {g.number}. {g.title}</h3>
                        <label htmlFor="cstatus">Result</label>
                        <select id="cstatus" value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value })}>
                          {Object.entries(MARK).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
                        </select>
                        <label htmlFor="cnote">Note (what was checked, or what is missing)</label>
                        <textarea id="cnote" value={form.note} onChange={(e) => setForm({ ...form, note: e.target.value })} style={{ minHeight: 60 }} />
                        <div style={{ display: "flex", gap: 8, marginTop: 10 }}>
                          <button className="btn" onClick={save}>Save</button>
                          <button className="btn secondary" onClick={() => setOpen(null)}>Cancel</button>
                        </div>
                      </div>
                    </td></tr>
                  )}
                </Fragment>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {admin && (
        <form className="card field-full" onSubmit={addGuideline} style={{ marginTop: 20, maxWidth: 640 }}>
          <h3>Add a guideline</h3>
          <p className="small muted">The list grows here: a new guideline appears for every app as “Not checked”.</p>
          <label htmlFor="gtitle">Title</label>
          <input id="gtitle" value={newItem.title} onChange={(e) => setNewItem({ ...newItem, title: e.target.value })} required minLength={2} />
          <label htmlFor="gdesc">What to check</label>
          <textarea id="gdesc" value={newItem.description} onChange={(e) => setNewItem({ ...newItem, description: e.target.value })} style={{ minHeight: 60 }} />
          <button className="btn" style={{ marginTop: 10 }}>Add guideline</button>
        </form>
      )}
    </>
  );
}
