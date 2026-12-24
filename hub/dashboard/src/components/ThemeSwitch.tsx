"use client";

import { useEffect, useState } from "react";

// Sun / moon switch. The choice is kept in localStorage under "cc-theme" and set as data-theme on <html>, the same key
// and attribute the shared widget follows, so the Ask/Feedback panel and footer switch with the page.
export const THEME_KEY = "cc-theme";
type Theme = "light" | "dark";

export function applyTheme(t: Theme) {
  document.documentElement.dataset.theme = t;
  try { localStorage.setItem(THEME_KEY, t); } catch { /* private mode: still switches for this page */ }
  window.dispatchEvent(new CustomEvent("cc-theme", { detail: t }));
}

const Sun = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
    <circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
  </svg>
);
const Moon = () => (
  <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M20.5 14.5A8.5 8.5 0 0 1 9.5 3.5a8.5 8.5 0 1 0 11 11z" /></svg>
);

export default function ThemeSwitch() {
  const [theme, setTheme] = useState<Theme>("dark");
  useEffect(() => { setTheme((document.documentElement.dataset.theme as Theme) || "dark"); }, []);
  const pick = (t: Theme) => { setTheme(t); applyTheme(t); };
  return (
    <div className="theme-switch" role="group" aria-label="Colour theme">
      <button type="button" aria-pressed={theme === "light"} aria-label="Light mode" title="Light mode" onClick={() => pick("light")}><Sun /></button>
      <button type="button" aria-pressed={theme === "dark"} aria-label="Dark mode" title="Dark mode" onClick={() => pick("dark")}><Moon /></button>
    </div>
  );
}
