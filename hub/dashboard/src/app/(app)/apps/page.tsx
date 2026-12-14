"use client";

import { useEffect, useState } from "react";
import { api, AppRow, Me, when } from "@/lib/api";

const EMPTY = { slug: "", name: "", url: "", repo: "", owner: "", allowed_origins: "", help_guide: "",
  suggested_questions: "", map_url: "", install_dir: "", ask_enabled: true };
type Form = typeof EMPTY & { active?: boolean; in_production?: boolean };

function snippet(slug: string) {
  const hub = typeof window !== "undefined" ? window.location.origin : "https://feedback.changecubed.co.za";
  return `<script src="${hub}/widget.js" data-app="${slug}" data-hub="${hub}" data-token-url="/api/feedback-token" defer></script>`;
}

export default function AppsPage() {
  const [apps, setApps] = useState<AppRow[]>([]);
  const [me, setMe] = useState<Me | null>(null);
  const [editing, setEditing] = useState<number | "new" | null>(null);
  const [form, setForm] = useState<Form>(EMPTY);
  const [secret, setSecret] = useState<{ slug: string; value: string } | null>(null);
  const [err, setErr] = useState("");
  const admin = me?.role === "admin";

  const load = () => api<AppRow[]>("/api/apps").then(setApps).catch((e) => setErr(e.message));
  useEffect(() => { load(); api<Me>("/api/auth/me").then(setMe).catch(() => undefined); }, []);

  function edit(a: AppRow | null) {
    setErr(""); setSecret(null);
    if (!a) { setEditing("new"); setForm(EMPTY); return; }
    setEditing(a.id);
    setForm({ slug: a.slug, name: a.name, url: a.url || "", repo: a.repo || "", owner: a.owner || "",
      allowed_origins: a.allowed_origins, help_guide: a.help_guide, suggested_questions: a.suggested_questions,
      map_url: a.map_url || "", install_dir: a.install_dir || "", ask_enabled: a.ask_enabled, active: a.active, in_production: a.in_production });
  }

  async function save(e: React.FormEvent) {
    e.preventDefault(); setErr("");
    const body = { ...form, url: form.url || null, repo: form.repo || null, owner: form.owner || null, map_url: form.map_url || null, install_dir: form.install_dir || null };
    try {
      if (editing === "new") {
        const a = await api<AppRow>("/api/apps", { method: "POST", json: body });
        setSecret({ slug: a.slug, value: a.signing_secret || "" });
        setEditing(a.id);
      } else {
        const { slug: _slug, ...rest } = body; void _slug;
        await api(`/api/apps/${editing}`, { method: "PATCH", json: rest });
        setEditing(null);
      }
      load();
    } catch (e) { setErr(e instanceof Error ? e.message : "Could not save."); }
  }

  async function rotate(id: number) {
    if (!window.confirm("Make a new secret? The app stops sending feedback until its .env has the new one.")) return;
    const a = await api<AppRow>(`/api/apps/${id}/rotate-secret`, { method: "POST" });
    setSecret({ slug: a.slug, value: a.signing_secret || "" });
  }

  const f = (k: keyof Form) => ({
    value: String(form[k] ?? ""),
    onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => setForm({ ...form, [k]: e.target.value }),
  });

  return (
    <>
      <h1>Apps</h1>
      <p className="muted">The registry of every deployed app. Each app's help guide is what its Ask bot answers from.</p>
      {admin && <p><button className="btn" onClick={() => edit(null)}>Add an app</button></p>}
      {secret && (
        <div className="secret">
          <b>Signing secret for {secret.slug}.</b> Copy it now: it is not shown again. Put it in the app's .env as FEEDBACK_SECRET.
          <pre className="code">{secret.value}</pre>
          Add the panel to the app's pages:
          <pre className="code">{snippet(secret.slug)}</pre>
        </div>
      )}
      {editing !== null && admin && (
        <form className="card field-full" onSubmit={save} style={{ marginBottom: 16 }}>
          <h3>{editing === "new" ? "New app" : `Edit ${form.name}`}</h3>
          <div className="grid2">
            <div>
              <label>Short name (used in links, cannot change later)</label>
              <input {...f("slug")} disabled={editing !== "new"} placeholder="partner-network" required pattern="[a-z0-9][a-z0-9-]{1,58}[a-z0-9]" />
              <label>Name</label><input {...f("name")} required />
              <label>Address</label><input {...f("url")} placeholder="https://partners.changecubed.co.za" />
              <label>Repo</label><input {...f("repo")} placeholder="shanuhoosen/PartnerNetwork" />
              <label>Owner</label><input {...f("owner")} />
              <label>Folder on the server (under ~/apps; the short name if empty)</label>
              <input {...f("install_dir")} placeholder="partners" pattern="[A-Za-z0-9][A-Za-z0-9._\-]{0,119}" />
              <label>"How it works (map)" page in the app</label><input {...f("map_url")} placeholder="https://partners.changecubed.co.za/how-it-works" />
              <label>Sites allowed to show the panel (one per line)</label>
              <textarea {...f("allowed_origins")} placeholder="https://partners.changecubed.co.za" style={{ minHeight: 70 }} />
              <label className="check"><input type="checkbox" checked={form.ask_enabled} onChange={(e) => setForm({ ...form, ask_enabled: e.target.checked })} /> Ask bot on</label>
              {editing !== "new" && <label className="check"><input type="checkbox" checked={!!form.in_production} onChange={(e) => setForm({ ...form, in_production: e.target.checked })} /> In production (shows on the Checklist)</label>}
              {editing !== "new" && <label className="check"><input type="checkbox" checked={form.active !== false} onChange={(e) => setForm({ ...form, active: e.target.checked })} /> Active</label>}
            </div>
            <div>
              <label>Suggested questions (one per line, up to 8)</label>
              <textarea {...f("suggested_questions")} style={{ minHeight: 110 }} placeholder={"How does it all work?\nHow do I approve a new sign-up?"} />
              <label>Help guide (what the Ask bot answers from)</label>
              <textarea {...f("help_guide")} style={{ minHeight: 300 }} />
            </div>
          </div>
          {err && <p className="err">{err}</p>}
          <div className="actions">
            <button className="btn">Save</button>
            <button type="button" className="btn secondary" onClick={() => setEditing(null)}>Cancel</button>
          </div>
        </form>
      )}
      <table>
        <thead><tr><th>App</th><th>Repo</th><th>Version</th><th>Last check-in</th><th>Ask</th><th></th></tr></thead>
        <tbody>
          {apps.map((a) => (
            <tr key={a.id}>
              <td><b>{a.name}</b> {!a.active && <span className="badge">inactive</span>}{a.in_production && <span className="badge closed">in production</span>}<div className="small muted">{a.slug}{a.url ? ` · ${a.url}` : ""}</div></td>
              <td className="small">{a.repo}</td><td>{a.version || ""}</td><td className="small">{when(a.last_seen_at)}</td>
              <td>{a.ask_enabled ? "On" : "Off"}</td>
              <td style={{ whiteSpace: "nowrap" }}>
                {admin && <><button className="link" onClick={() => edit(a)}>Edit</button> · <button className="link" onClick={() => rotate(a.id)}>New secret</button></>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
