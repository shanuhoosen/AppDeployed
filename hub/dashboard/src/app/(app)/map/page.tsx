"use client";

import Link from "next/link";
import { Suspense } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { LEVELS, Step, trail } from "@/lib/processMap";

const W = 220, H = 120, GAP = 50, PAD = 20;

function wrap(text: string, max = 30): string[] {
  const words = text.split(" "); const lines: string[] = []; let cur = "";
  for (const w of words) { if ((cur + " " + w).trim().length > max) { lines.push(cur); cur = w; } else cur = (cur + " " + w).trim(); }
  if (cur) lines.push(cur);
  return lines.slice(0, 3);
}

function MapView() {
  const router = useRouter();
  const id = useSearchParams().get("level") || "top";
  const level = LEVELS[id] || LEVELS.top;
  const width = PAD * 2 + level.steps.length * W + (level.steps.length - 1) * GAP;
  const open = (s: Step) => s.drill ? router.push(`/map?level=${s.drill}`) : s.href ? router.push(s.href) : undefined;

  return (
    <>
      <div className="crumbs">
        {trail(level.id).map((l, i, all) => (
          <span key={l.id}>{i < all.length - 1 ? <><Link href={`/map?level=${l.id}`}>{l.title}</Link> ›</> : <b>{l.title}</b>}</span>
        ))}
      </div>
      <h1>{level.title}</h1>
      <p className="muted">{level.intro}</p>
      <div className="map" role="list">
        <svg viewBox={`0 0 ${width} ${H + PAD * 2}`} aria-label={level.title}>
          <defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L10,5 L0,10 z" style={{ fill: "var(--accent2)" }} /></marker></defs>
          {level.steps.slice(1).map((_, i) => {
            const x1 = PAD + (i + 1) * W + i * GAP, x2 = x1 + GAP;
            return <line key={i} x1={x1 + 2} y1={PAD + H / 2} x2={x2 - 4} y2={PAD + H / 2} style={{ stroke: "var(--accent2)" }} strokeWidth="2" markerEnd="url(#arrow)" />;
          })}
          {level.steps.map((s, i) => {
            const x = PAD + i * (W + GAP), go = !!(s.drill || s.href);
            return (
              <g key={s.id} className={`node ${go ? "go" : ""}`} role="listitem" tabIndex={go ? 0 : -1} onClick={() => open(s)}
                onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") open(s); }} aria-label={`${s.title}. ${s.text}`}>
                <rect x={x} y={PAD} width={W} height={H} />
                <text x={x + 14} y={PAD + 26} fontWeight="700">{s.title}</text>
                {wrap(s.text).map((line, j) => <text key={j} className="sub" x={x + 14} y={PAD + 48 + j * 16}>{line}</text>)}
                {go && <text className="hint" x={x + 14} y={PAD + H - 10}>{s.drill ? "Click for more detail ›" : "Open screen ›"}</text>}
              </g>
            );
          })}
        </svg>
      </div>
    </>
  );
}

export default function MapPage() {
  return <Suspense><MapView /></Suspense>;
}
