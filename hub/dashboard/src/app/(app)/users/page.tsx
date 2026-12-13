"use client";

import { useEffect, useState } from "react";
import { api, when } from "@/lib/api";

type U = { id: number; email: string; full_name: string; role: string; active: boolean; created_at: string };

export default function UsersPage() {
  const [users, setUsers] = useState<U[]>([]);
  const [form, setForm] = useState({ email: "", full_name: "", role: "staff" });
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const load = () => api<U[]>("/api/users").then(setUsers).catch((e) => setErr(e.message));
  useEffect(() => { load(); }, []);

  async function add(e: React.FormEvent) {
    e.preventDefault(); setErr(""); setMsg("");
    try {
      await api("/api/users", { method: "POST", json: form });
      setMsg(`${form.email} has been emailed a link to choose a password.`);
      setForm({ email: "", full_name: "", role: "staff" });
      load();
    } catch (e) { setErr(e instanceof Error ? e.message : "Could not add."); }
  }

  async function change(u: U, body: Partial<U>) {
    setErr("");
    try { await api(`/api/users/${u.id}`, { method: "PATCH", json: body }); load(); } catch (e) { setErr(e instanceof Error ? e.message : "Could not save."); }
  }

  return (
    <>
      <h1>Users</h1>
      <p className="muted">People who can sign in to this dashboard. Staff work on items; admins also manage apps, users and settings.</p>
      <form className="filters" onSubmit={add}>
        <input placeholder="Email" type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} required />
        <input placeholder="Full name" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} required />
        <select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}><option value="staff">Staff</option><option value="admin">Admin</option></select>
        <button className="btn">Add and email them</button>
      </form>
      {msg && <p className="ok">{msg}</p>}{err && <p className="err">{err}</p>}
      <table>
        <thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Added</th><th></th></tr></thead>
        <tbody>{users.map((u) => (
          <tr key={u.id}>
            <td>{u.full_name}{!u.active && <> <span className="badge">disabled</span></>}</td><td>{u.email}</td>
            <td><select value={u.role} onChange={(e) => change(u, { role: e.target.value })}><option value="staff">Staff</option><option value="admin">Admin</option></select></td>
            <td className="small">{when(u.created_at)}</td>
            <td><button className="link" onClick={() => change(u, { active: !u.active })}>{u.active ? "Disable" : "Enable"}</button></td>
          </tr>
        ))}</tbody>
      </table>
    </>
  );
}
