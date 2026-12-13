"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { api, Me } from "@/lib/api";

declare global {
  interface Window { ChangecubedWidget?: { init: (o: Record<string, unknown>) => unknown } }
}

const NAV = [
  { href: "/", label: "Overview" },
  { href: "/items", label: "Items" },
  { href: "/apps", label: "Apps" },
  { href: "/checklist", label: "Checklist" },
  { href: "/users", label: "Users", admin: true },
  { href: "/server", label: "Server", admin: true },
  { href: "/settings", label: "Settings" },
  { href: "/map", label: "How it works" },
  { href: "/help", label: "Help" },
];

export function Footer() {
  return (
    <footer className="footer">
      © {new Date().getFullYear()} Changecubed · <a href="mailto:info@changecubed.co.za">info@changecubed.co.za</a>
    </footer>
  );
}

// The dashboard's own Ask / Feedback panel: the same widget every app uses, registered as "feedback-hub".
function useOwnWidget(signedIn: boolean) {
  useEffect(() => {
    if (!signedIn || document.getElementById("cc-widget-script")) return;
    const s = document.createElement("script");
    s.id = "cc-widget-script";
    s.src = "/widget.js";
    s.async = true;
    s.onload = () => window.ChangecubedWidget?.init({ app: "feedback-hub", hub: window.location.origin, tokenUrl: "/api/auth/widget-token" });
    document.body.appendChild(s);
  }, [signedIn]);
}

export default function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const [me, setMe] = useState<Me | null>(null);
  useEffect(() => { api<Me>("/api/auth/me").then(setMe).catch(() => { window.location.href = "/login?next=" + encodeURIComponent(path); }); }, [path]);
  useOwnWidget(!!me);

  async function logout() {
    await api("/api/auth/logout", { method: "POST" }).catch(() => undefined);
    window.location.href = "/login";
  }

  return (
    <div className="page">
      <header className="top">
        <div className="brand">Changecubed <span>Feedback</span></div>
        <nav>
          {NAV.filter((n) => !n.admin || me?.role === "admin").map((n) => (
            <Link key={n.href} href={n.href} className={(n.href === "/" ? path === "/" : path.startsWith(n.href)) ? "active" : ""}>{n.label}</Link>
          ))}
        </nav>
        <div className="who">{me ? <>{me.full_name} · <button className="link" onClick={logout}>Sign out</button></> : null}</div>
      </header>
      <main className="main">{me ? children : <p className="muted">Loading…</p>}</main>
      <Footer />
    </div>
  );
}
