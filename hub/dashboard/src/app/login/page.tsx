"use client";

import Link from "next/link";
import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { api, ApiError } from "@/lib/api";
import { Footer } from "@/components/Shell";
import ThemeSwitch from "@/components/ThemeSwitch";

function LoginForm() {
  const next = useSearchParams().get("next") || "/";
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [emailErr, setEmailErr] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  async function checkEmail() {
    setEmailErr("");
    if (!email.trim()) return;
    try {
      await api("/api/auth/check-email", { method: "POST", json: { email } });
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) setEmailErr("invalid username");
    }
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setErr(""); setBusy(true);
    try {
      await api("/api/auth/login", { method: "POST", json: { email, password } });
      window.location.href = next.startsWith("/") && !next.startsWith("//") ? next : "/";
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Could not sign in.";
      if (msg === "invalid username") setEmailErr(msg); else setErr(msg);
    } finally { setBusy(false); }
  }

  return (
    <form className="auth-box" onSubmit={submit} noValidate>
      <h1>Sign in</h1>
      <p className="muted">Changecubed feedback dashboard</p>
      <label htmlFor="email">Email</label>
      <input id="email" type="email" autoComplete="username" value={email} onChange={(e) => { setEmail(e.target.value); setEmailErr(""); }}
        onBlur={checkEmail} aria-invalid={!!emailErr} aria-describedby="email-err" required />
      {emailErr && <p id="email-err" className="err" role="alert">{emailErr}</p>}
      <label htmlFor="password">Password</label>
      <input id="password" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
      {err && <p className="err" role="alert">{err}</p>}
      <button className="btn" disabled={busy || !email || !password}>{busy ? "Signing in…" : "Sign in"}</button>
      <p className="small"><Link href="/forgot">Forgot password?</Link></p>
    </form>
  );
}

export default function LoginPage() {
  return <div className="auth"><div className="auth-top"><ThemeSwitch /></div><div className="auth-center"><Suspense><LoginForm /></Suspense></div><Footer /></div>;
}
