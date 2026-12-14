export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export async function api<T = unknown>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const { json, ...rest } = init;
  const r = await fetch(path, {
    ...rest,
    credentials: "same-origin",
    headers: { ...(json !== undefined ? { "Content-Type": "application/json" } : {}), ...(rest.headers || {}) },
    body: json !== undefined ? JSON.stringify(json) : rest.body,
  });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) {
    const detail = typeof data?.detail === "string" ? data.detail : "Something went wrong. Please try again.";
    if (r.status === 401 && typeof window !== "undefined" && !path.startsWith("/api/auth/")) {
      window.location.href = "/login?next=" + encodeURIComponent(window.location.pathname);
    }
    throw new ApiError(r.status, detail);
  }
  return data as T;
}

export type Me = { email: string; full_name: string; role: "admin" | "staff" };

export type Item = {
  id: number; app_id: number; app_slug: string | null; app_name: string | null; kind: string; message: string;
  page: string | null; device: string | null; user_email: string; user_name: string | null; status: string;
  reply: string | null; closed_at: string | null; notified_at: string | null; created_at: string; updated_at: string;
};

export type AppRow = {
  id: number; slug: string; name: string; url: string | null; repo: string | null; owner: string | null;
  version: string | null; allowed_origins: string; help_guide: string; suggested_questions: string;
  map_url: string | null; install_dir: string | null; ask_enabled: boolean; active: boolean; in_production: boolean; production_at: string | null; last_seen_at: string | null; signing_secret?: string;
};

export const KIND_LABELS: Record<string, string> = {
  bug: "Bug", broken: "Doesn't work", slow: "Slow", confusing: "Confusing", idea: "Idea", feedback: "Feedback",
  unanswered_ask: "Unanswered Ask",
};

export const STATUS_LABELS: Record<string, string> = {
  new: "New", in_progress: "In progress", planned: "Planned", closed: "Closed",
};

export function when(iso: string | null): string {
  if (!iso) return "never";
  const d = new Date(iso.endsWith("Z") ? iso : iso + "Z");
  return d.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

export function fmt(n: number): string {
  return n.toLocaleString();
}
