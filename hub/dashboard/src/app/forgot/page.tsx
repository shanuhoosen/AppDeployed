"use client";

import Link from "next/link";
import { useState } from "react";
import { api } from "@/lib/api";
import { Footer } from "@/components/Shell";
import ThemeSwitch from "@/components/ThemeSwitch";

export default function ForgotPage() {
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const [err, setErr] = useState("");

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setErr("");
    try {
      await api("/api/auth/forgot", { method: "POST", json: { email } });
      setSent(true);
    } catch (e) { setErr(e instanceof Error ? e.message : "Something went wrong."); }
  }

  return (
    <div className="auth"><div className="auth-top"><ThemeSwitch /></div>
      <div className="auth-center"><form className="auth-box" onSubmit={submit} noValidate>
        <h1>Forgot password</h1>
        {sent ? <p className="ok">We have emailed you a link to choose a new password. It works for 30 minutes.</p> : <>
          <p className="muted">Enter your email and we will send you a link to choose a new password.</p>
          <label htmlFor="email">Email</label>
          <input id="email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
          {err && <p className="err" role="alert">{err}</p>}
          <button className="btn" disabled={!email}>Send link</button>
        </>}
        <p className="small"><Link href="/login">Back to sign in</Link></p>
      </form></div>
      <Footer />
    </div>
  );
}
