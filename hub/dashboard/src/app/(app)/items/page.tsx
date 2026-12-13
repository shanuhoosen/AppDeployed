"use client";

import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { api, AppRow, Item, KIND_LABELS, STATUS_LABELS, when } from "@/lib/api";

function ItemsList() {
  const params = useSearchParams();
  const router = useRouter();
  const [items, setItems] = useState<Item[] | null>(null);
  const [apps, setApps] = useState<AppRow[]>([]);
  const [q, setQ] = useState(params.get("q") || "");
  const [err, setErr] = useState("");
  const filters = { app: params.get("app") || "", status: params.get("status") || "", kind: params.get("kind") || "" };

  useEffect(() => { api<AppRow[]>("/api/apps").then(setApps).catch(() => undefined); }, []);
  useEffect(() => {
    const qs = new URLSearchParams();
    Object.entries({ ...filters, q: params.get("q") || "" }).forEach(([k, v]) => v && qs.set(k, v));
    setItems(null);
    api<Item[]>("/api/items?" + qs.toString()).then(setItems).catch((e) => setErr(e.message));
  }, [params]); // eslint-disable-line react-hooks/exhaustive-deps

  function set(key: string, value: string) {
    const qs = new URLSearchParams(params.toString());
    if (value) qs.set(key, value); else qs.delete(key);
    router.push("/items?" + qs.toString());
  }

  return (
    <>
      <h1>Items</h1>
      <p className="muted">Feedback, bugs and unanswered Ask questions from every app. Open one to reply or close it.</p>
      <div className="filters">
        <select aria-label="App" value={filters.app} onChange={(e) => set("app", e.target.value)}>
          <option value="">All apps</option>
          {apps.map((a) => <option key={a.id} value={a.slug}>{a.name}</option>)}
        </select>
        <select aria-label="Status" value={filters.status} onChange={(e) => set("status", e.target.value)}>
          <option value="">Any status</option><option value="open">Open (not closed)</option>
          {Object.entries(STATUS_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <select aria-label="Type" value={filters.kind} onChange={(e) => set("kind", e.target.value)}>
          <option value="">Any type</option>
          {Object.entries(KIND_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <form onSubmit={(e) => { e.preventDefault(); set("q", q.trim()); }}>
          <input aria-label="Search" placeholder="Search message or person" value={q} onChange={(e) => setQ(e.target.value)} />
        </form>
      </div>
      {err && <p className="err">{err}</p>}
      {!items ? <p className="muted">Loading…</p> : (
        <table>
          <thead><tr><th>#</th><th>App</th><th>Type</th><th>Message</th><th>From</th><th>Status</th><th>Sent</th></tr></thead>
          <tbody>
            {items.map((i) => (
              <tr key={i.id} className="clickable" onClick={() => router.push(`/items/${i.id}`)}>
                <td>{i.id}</td><td>{i.app_name}</td>
                <td><span className={`badge ${i.kind}`}>{KIND_LABELS[i.kind] || i.kind}</span></td>
                <td>{i.message.length > 140 ? i.message.slice(0, 140) + "…" : i.message}</td>
                <td>{i.user_name || ""}<div className="small muted">{i.user_email}</div></td>
                <td><span className={`badge ${i.status}`}>{STATUS_LABELS[i.status] || i.status}</span></td>
                <td className="small">{when(i.created_at)}</td>
              </tr>
            ))}
            {!items.length && <tr><td colSpan={7} className="muted">Nothing matches these filters.</td></tr>}
          </tbody>
        </table>
      )}
    </>
  );
}

export default function ItemsPage() {
  return <Suspense><ItemsList /></Suspense>;
}
