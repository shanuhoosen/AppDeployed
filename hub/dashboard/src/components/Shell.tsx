"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { api, Me } from "@/lib/api";
import ThemeSwitch from "@/components/ThemeSwitch";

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
  { href: "/backups", label: "Backups", admin: true },
  { href: "/settings", label: "Settings" },
  { href: "/map", label: "How it works" },
  { href: "/help", label: "Help" },
];

type Brand = { copyright: string; email: string; site_url: string; store_url: string };
const BRAND_DEFAULT: Brand = { copyright: `© ${new Date().getFullYear()} Change³. All rights reserved.`, email: "info@changecubed.co.za",
  site_url: "https://www.changecubed.co.za", store_url: "https://apps.changecubed.co.za" };

// The standard Changecubed footer. Same text and links as the shared widget's footer: both come from /v1/brand.
export function Footer() {
  const [b, setB] = useState<Brand>(BRAND_DEFAULT);
  useEffect(() => {
    fetch("/v1/brand").then((r) => (r.ok ? r.json() : null)).then((d) => d && setB({ ...BRAND_DEFAULT, ...d })).catch(() => undefined);
  }, []);
  return (
    <footer className="footer">
      <div className="footer-inner">
      <div className="foot-brand">
        <img className="logo-dark" src="/brand/logo-on-dark.svg" alt="Change³" width={27} height={28} />
        <img className="logo-light" src="/brand/logo-on-light.svg" alt="Change³" width={27} height={28} />
        <span>{b.copyright}</span>
      </div>
      <nav aria-label="Changecubed">
        <a href={`mailto:${b.email}`}>{b.email}</a>
        <a href={b.site_url} target="_blank" rel="noopener noreferrer">changecubed.co.za</a>
        <a href={b.store_url} target="_blank" rel="noopener noreferrer">Apps store</a>
      </nav>
      </div>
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
        <div className="top-inner">
        <div className="brand">Changecubed <span>Feedback</span></div>
        <nav>
          {NAV.filter((n) => !n.admin || me?.role === "admin").map((n) => (
            <Link key={n.href} href={n.href} className={(n.href === "/" ? path === "/" : path.startsWith(n.href)) ? "active" : ""}>{n.label}</Link>
          ))}
        </nav>
        <ThemeSwitch />
        <div className="who">{me ? <>{me.full_name} · <button className="link" onClick={logout}>Sign out</button></> : null}</div>
        </div>
      </header>
      <main className="main">{me ? children : <p className="muted">Loading…</p>}</main>
      <Footer />
    </div>
  );
}
