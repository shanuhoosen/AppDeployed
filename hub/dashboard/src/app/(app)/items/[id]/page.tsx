"use client";

import Link from "next/link";
import { use, useEffect, useState } from "react";
import { api, Item, KIND_LABELS, STATUS_LABELS, when } from "@/lib/api";

export default function ItemPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const [item, setItem] = useState<Item | null>(null);
  const [reply, setReply] = useState("");
  const [status, setStatus] = useState("new");
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api<Item>(`/api/items/${id}`).then((i) => { setItem(i); setReply(i.reply || ""); setStatus(i.status); }).catch((e) => setErr(e.message));
  }, [id]);

  async function save(nextStatus?: string) {
    setBusy(true); setErr(""); setMsg("");
    try {
      const s = nextStatus || status;
      const i = await api<Item>(`/api/items/${id}`, { method: "PATCH", json: { status: s, reply } });
      setItem(i); setStatus(i.status);
      setMsg(s === "closed" && item?.status !== "closed" ? `Closed. ${i.user_email} is being emailed.` : "Saved.");
    } catch (e) { setErr(e instanceof Error ? e.message : "Could not save."); } finally { setBusy(false); }
  }

  if (err && !item) return <p className="err">{err}</p>;
  if (!item) return <p className="muted">Loading…</p>;
  return (
    <>
      <p className="small"><Link href="/items?status=open">← Items</Link></p>
      <h1>#{item.id} · {item.app_name}</h1>
      <p><span className={`badge ${item.kind}`}>{KIND_LABELS[item.kind] || item.kind}</span>{" "}
        <span className={`badge ${item.status}`}>{STATUS_LABELS[item.status]}</span></p>
      <div className="grid2">
        <div className="card">
          <h3>What they sent</h3>
          <p style={{ whiteSpace: "pre-wrap" }}>{item.message}</p>
          <p className="small muted">From <b>{item.user_name || item.user_email}</b> ({item.user_email}) · {when(item.created_at)}</p>
          {item.page && <p className="small muted">Screen: {item.page}</p>}
          {item.device && <p className="small muted">Device: {item.device}</p>}
          {item.closed_at && <p className="small muted">Closed {when(item.closed_at)} · {item.notified_at ? `emailed ${when(item.notified_at)}` : "email not sent yet"}</p>}
        </div>
        <div className="card field-full">
          <h3>Reply and status</h3>
          <label htmlFor="reply">Reply (shown to them in the app and in the closing email)</label>
          <textarea id="reply" value={reply} onChange={(e) => setReply(e.target.value)} maxLength={4000} />
          <label htmlFor="status">Status</label>
          <select id="status" value={status} onChange={(e) => setStatus(e.target.value)}>
            {Object.entries(STATUS_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
          <div style={{ display: "flex", gap: 8, marginTop: 12 }}>
            <button className="btn secondary" disabled={busy} onClick={() => save()}>Save</button>
            {item.status !== "closed" && <button className="btn" disabled={busy} onClick={() => save("closed")}>Close and email {item.user_name || "them"}</button>}
          </div>
          {msg && <p className="ok">{msg}</p>}
          {err && <p className="err">{err}</p>}
        </div>
      </div>
    </>
  );
}
