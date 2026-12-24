"use client";

import Link from "next/link";
import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { api } from "@/lib/api";
import { Footer } from "@/components/Shell";
import ThemeSwitch from "@/components/ThemeSwitch";

function ResetForm() {
  const token = useSearchParams().get("token") || "";
  const [pw, setPw] = useState("");
  const [pw2, setPw2] = useState("");
  const [done, setDone] = useState(false);
  const [err, setErr] = useState("");

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setErr("");
    if (pw.length < 12) return setErr("Use at least 12 characters.");
    if (pw !== pw2) return setErr("The two passwords are not the same.");
    try {
      await api("/api/auth/reset", { method: "POST", json: { token, password: pw } });
      setDone(true);
    } catch (e) { setErr(e instanceof Error ? e.message : "Something went wrong."); }
  }

  return (
    <form className="auth-box" onSubmit={submit}>
      <h1>Choose a password</h1>
      {done ? <p className="ok">Your password is set. <Link href="/login">Sign in</Link></p> : <>
        <label htmlFor="pw">New password (at least 12 characters)</label>
        <input id="pw" type="password" autoComplete="new-password" value={pw} onChange={(e) => setPw(e.target.value)} />
        <label htmlFor="pw2">Type it again</label>
        <input id="pw2" type="password" autoComplete="new-password" value={pw2} onChange={(e) => setPw2(e.target.value)} />
        {err && <p className="err" role="alert">{err}</p>}
        <button className="btn" disabled={!token}>Save password</button>
        {!token && <p className="err">This link is incomplete. Ask for a new one on <Link href="/forgot">Forgot password</Link>.</p>}
      </>}
    </form>
  );
}

export default function ResetPage() {
  return <div className="auth"><div className="auth-top"><ThemeSwitch /></div><div className="auth-center"><Suspense><ResetForm /></Suspense></div><Footer /></div>;
}
