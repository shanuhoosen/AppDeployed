"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, fmt, when } from "@/lib/api";

type Row = { id: number; slug: string; name: string; url: string | null; version: string | null; active: boolean;
  last_seen_at: string | null; live: boolean; in_production: boolean;
  checklist: { passed: number; failed: number; total: number; complete: boolean }; open: number; closed: number; unanswered_asks: number;
  tokens_30d: number; billable_tokens_30d: number };
type Overview = { apps: Row[]; token_markup: number; totals: { apps: number; open: number; unanswered_asks: number; tokens_30d: number } };

export default function OverviewPage() {
  const [data, setData] = useState<Overview | null>(null);
  const [err, setErr] = useState("");
  useEffect(() => { api<Overview>("/api/overview").then(setData).catch((e) => setErr(e.message)); }, []);
  if (err) return <p className="err">{err}</p>;
  if (!data) return <p className="muted">Loading…</p>;
  return (
    <>
      <h1>All apps</h1>
      <p className="muted">Every deployed app and what its users have sent. Click an app to work through its items.</p>
      <div className="stats">
        <div className="stat"><b>{data.totals.apps}</b>apps</div>
        <div className="stat"><b>{fmt(data.totals.open)}</b><Link href="/items?status=open">open items</Link></div>
        <div className="stat"><b>{fmt(data.totals.unanswered_asks)}</b><Link href="/items?status=open&kind=unanswered_ask">unanswered Ask questions</Link></div>
        <div className="stat"><b>{fmt(data.totals.tokens_30d)}</b>AI tokens used, 30 days</div>
      </div>
      <div className="cards">
        {data.apps.map((a) => (
          <div className="card" key={a.id}>
            <h3><Link href={`/items?app=${a.slug}&status=open`}>{a.name}</Link>{!a.active ? <span className="badge">inactive</span> : a.in_production ? <span className="badge closed">in production</span> : null}</h3>
            <div className="small muted"><span className={`dot ${a.live ? "live" : ""}`} />{a.live ? "Live" : "Not seen recently"} · last check-in {when(a.last_seen_at)}{a.version ? ` · v${a.version}` : ""}</div>
            <div className="stats" style={{ margin: "10px 0 0" }}>
              <div><b>{a.open}</b> <span className="muted">open</span></div>
              <div><b>{a.unanswered_asks}</b> <span className="muted">unanswered</span></div>
              <div><b>{a.closed}</b> <span className="muted">closed</span></div>
            </div>
            <div className="small muted" style={{ marginTop: 8 }}>
              Tokens (30 days): {fmt(a.tokens_30d)} used · {fmt(a.billable_tokens_30d)} billable at {data.token_markup}×
            </div>
            <div className="small" style={{ marginTop: 4 }}>
              <Link href="/checklist?all=1">Checklist</Link>: <span className={`progress ${a.checklist.complete ? "done" : a.checklist.failed ? "bad" : ""}`}>{a.checklist.passed}/{a.checklist.total} passed{a.checklist.failed ? `, ${a.checklist.failed} failed` : ""}</span>
            </div>
            {a.url && <div className="small"><a href={a.url} target="_blank" rel="noreferrer">{a.url}</a></div>}
          </div>
        ))}
        {!data.apps.length && <p className="muted">No apps yet. Add one on the <Link href="/apps">Apps</Link> screen.</p>}
      </div>
    </>
  );
}
