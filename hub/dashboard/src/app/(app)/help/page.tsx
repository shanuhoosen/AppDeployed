"use client";

import { useEffect, useState } from "react";
import { api, AppRow } from "@/lib/api";
import { Block, Inline, parse } from "@/lib/markdown";

function Text({ parts }: { parts: Inline[] }) {
  return <>{parts.map((p, i) => p.bold ? <b key={i}>{p.text}</b> : p.code ? <code key={i}>{p.text}</code> : <span key={i}>{p.text}</span>)}</>;
}

function Render({ b }: { b: Block }) {
  if (b.type === "h") { const H = (`h${Math.min(b.level + 1, 4)}`) as "h2"; return <H><Text parts={b.inline} /></H>; }
  if (b.type === "p") return <p><Text parts={b.inline} /></p>;
  if (b.type === "pre") return <pre className="code">{b.text}</pre>;
  const L = b.type;
  return <L>{b.items.map((it, i) => <li key={i}><Text parts={it} /></li>)}</L>;
}

// The help file is the dashboard's own help guide in the app registry: the same text its Ask bot answers from.
export default function HelpPage() {
  const [guide, setGuide] = useState<string | null>(null);
  useEffect(() => {
    api<AppRow[]>("/api/apps").then((apps) => setGuide(apps.find((a) => a.slug === "feedback-hub")?.help_guide || "")).catch(() => setGuide(""));
  }, []);
  if (guide === null) return <p className="muted">Loading…</p>;
  if (!guide) return <p className="muted">No help file yet. Run <code>scripts.init_db</code> on the server to load HELP.md.</p>;
  return <div className="help">{parse(guide).map((b, i) => <Render key={i} b={b} />)}</div>;
}
