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
  const [sel, setSel] = useState("");          // slug of the app picked in the dropdown; "" = all apps
  const admin = me?.role === "admin";

  const load = () => api<Data>("/api/checklist?production_only=false").then(setData).catch((e) => setErr(e.message));
  useEffect(() => {
    const q = new URLSearchParams(window.location.search);
    setAll(q.has("all")); setSel(q.get("app") || "");
  }, []);
  function choose(slug: string) {
    setSel(slug); setOpen(null);
    const q = new URLSearchParams(window.location.search);
    if (slug) q.set("app", slug); else q.delete("app");
    window.history.replaceState(null, "", `/checklist${q.toString() ? "?" + q : ""}`);
  }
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
  const one = sel ? data.apps.find((a) => a.slug === sel) : undefined;
  const apps = one ? [one] : all ? data.apps : data.apps.filter((a) => a.in_production);
  const editor = (a: AppCol, g: Guideline) => (
    <div className="card field-full">
      <h3>{a.name} · {g.number}. {g.title}</h3>
      <label htmlFor="cstatus">Result</label>
      <select id="cstatus" value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value })}>
        {Object.entries(MARK).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
      </select>
      <label htmlFor="cnote">Note (what was checked, or what is missing)</label>
      <textarea id="cnote" value={form.note} onChange={(e) => setForm({ ...form, note: e.target.value })} style={{ minHeight: 60 }} />
      <div className="actions">
        <button className="btn" onClick={save}>Save</button>
        <button className="btn secondary" onClick={() => setOpen(null)}>Cancel</button>
      </div>
    </div>
  );
  return (
    <>
      <h1>Deployment checklist</h1>
      <p className="muted">Pick an app to see it against every deployment guideline, or see all apps side by side. {admin ? "Click a result to record the check." : ""}</p>
      <div className="filters">
        <label htmlFor="appsel" style={{ margin: 0 }}>App</label>
        <select id="appsel" value={sel} onChange={(e) => choose(e.target.value)} style={{ width: "auto", minWidth: 260 }}>
          <option value="">All apps</option>
          {data.apps.map((a) => <option key={a.id} value={a.slug}>{a.name} · {a.passed}/{a.total} passed{a.in_production ? "" : " (not in production)"}</option>)}
        </select>
        {!one && <label className="check" style={{ margin: 0 }}><input type="checkbox" checked={!!all} onChange={(e) => setAll(e.target.checked)} /> Also show apps not yet in production</label>}
        {!one && <span className="small muted">Mark an app as in production on the Apps screen.</span>}
      </div>
      {err && <p className="err">{err}</p>}
      {one ? (
        <>
          <div className="stats">
            <div className="stat"><b>{one.passed}/{one.total}</b><div className="small muted">guidelines passed</div></div>
            <div className="stat"><b>{one.failed}</b><div className="small muted">failed</div></div>
            <div className="stat"><b>{one.total - one.passed - one.failed - Object.values(one.checks).filter((c) => c.status === "na").length}</b><div className="small muted">not checked yet</div></div>
            <div className="stat"><b>{one.in_production ? "Live" : "Not live"}</b><div className="small muted">{one.in_production ? `since ${when(one.production_at).split(",")[0]}` : "not in production yet"}</div></div>
          </div>
          <table className="checklist single">
            <thead><tr><th>Guideline</th><th>Result</th><th>Note</th><th>Checked</th></tr></thead>
            <tbody>
              {data.items.map((g) => {
                const c = one.checks[String(g.id)];
                const m = MARK[c?.status || "pending"];
                return (
                  <Fragment key={g.id}>
                    <tr className={admin ? "clickable" : ""} onClick={() => admin && pick(one, g)}>
                      <td><b>{g.number}. {g.title}</b><div className="small muted">{g.description}</div></td>
                      <td className={`cell ${m.cls}`}><span className="sym" aria-hidden="true">{m.sym}</span> {m.label}</td>
                      <td className="small">{c?.note || ""}</td>
                      <td className="small muted">{c?.checked_by ? `${c.checked_by}, ${when(c.checked_at)}` : ""}</td>
                    </tr>
                    {open && open.item.id === g.id && <tr><td colSpan={4}>{editor(one, g)}</td></tr>}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
        </>
      ) : !apps.length ? <p className="muted">No apps are marked as in production yet. Tick “In production” for an app on the Apps screen, or show all apps above.</p> : (
        <div style={{ overflowX: "auto" }}>
          <table className="checklist">
            <thead>
              <tr>
                <th>Guideline</th>
                {apps.map((a) => (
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
                    {apps.map((a) => {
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
                  {open && open.item.id === g.id && <tr><td colSpan={apps.length + 1}>{editor(open.app, g)}</td></tr>}
                </Fragment>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {admin && (
        <form className="card field-full form-narrow" onSubmit={addGuideline} style={{ marginTop: 24 }}>
          <h3>Add a guideline</h3>
          <p className="small muted">The list grows here: a new guideline appears for every app as “Not checked”.</p>
          <label htmlFor="gtitle">Title</label>
          <input id="gtitle" value={newItem.title} onChange={(e) => setNewItem({ ...newItem, title: e.target.value })} required minLength={2} />
          <label htmlFor="gdesc">What to check</label>
          <textarea id="gdesc" value={newItem.description} onChange={(e) => setNewItem({ ...newItem, description: e.target.value })} style={{ minHeight: 60 }} />
          <div className="actions"><button className="btn">Add guideline</button></div>
        </form>
      )}
    </>
  );
}
