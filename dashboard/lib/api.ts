export const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type Video = {
  youtube_id: string; title: string; channel: string; channel_id: string;
  duration_sec: number; view_count: number; thumbnail: string | null;
  license?: string; url: string; embeddable?: boolean;
};
export type Channel = { channel_id: string; title: string; description: string; subscribers: number; thumbnail: string | null };
export type Source = {
  id: string; youtube_id: string; title: string; channel: string; channel_id: string;
  duration_sec: number; view_count: number; thumbnail: string | null; url: string;
  status: "selected" | "queued" | "analyzing" | "analyzed" | "error"; error: string | null;
  has_heatmap: boolean; clip_count: number;
};
export type Music = {
  video_id: string; title: string; channel: string; license: string;
  start: number; end: number | null; orig_volume: number; music_volume: number; duck: boolean;
};
export type Clip = {
  id: string; youtube_id: string; start_sec: number; end_sec: number; score: number; reason: string;
  status: "detected" | "approved" | "generated" | "uploaded" | "rejected";
  title: string | null; source_title: string; source_url: string; channel: string; channel_id: string;
  youtube_short_id: string | null; music: Music | null;
};
export type Brand = {
  channel_id: string; name: string; primary: string; secondary: string; accent: string; font: string;
  avatar_path: string | null; logo_path: string | null; use_avatar_logo: boolean; palette: string[] | null;
};
export type Job = { id: string; kind: "analyze" | "generate" | "reel"; ref: string; status: "queued" | "running" | "done" | "error"; error: string | null; position: number | null; eta_seconds: number | null };
export const fmtEta = (s: number | null) => (s === null ? "" : s < 90 ? "about a minute" : `about ${Math.round(s / 60)} min`);
export type Usage = { plan: string; label?: string; limit: number | null; per?: string; used: number; remaining: number | null; resets: string | null };
export type PlanInfo = { label: string; limit: number; per: string; price: number; window_days: number; searches_per_day: number };
export type Account = { email: string; plan: string; is_admin: boolean; comped: boolean; status: string | null; trial_end: string | null; has_billing: boolean };
export type Config = {
  mode: "selfhost" | "hosted"; needs_key: boolean; can_publish: boolean; dry_run: boolean;
  authenticated: boolean; account: Account | null; usage: Usage | null;
  plans: Record<string, PlanInfo>; trial_days: number; billing: boolean; signup: boolean;
};

const TOKEN = "clipd_token";
export const getToken = () => (typeof window === "undefined" ? null : window.localStorage.getItem(TOKEN));
export const setToken = (t: string | null) => { if (t) window.localStorage.setItem(TOKEN, t); else window.localStorage.removeItem(TOKEN); };
export const authHeaders = (): Record<string, string> => { const t = getToken(); return t ? { Authorization: `Bearer ${t}` } : {}; };
/** <video>/<img> tags can't send headers; the video endpoint accepts ?token= instead. */
export const mediaUrl = (path: string) => { const t = getToken(); return `${API}${path}${t ? `?token=${encodeURIComponent(t)}` : ""}`; };

export class ApiError extends Error {
  code?: string;
  constructor(message: string, code?: string) { super(message); this.code = code; }
}

export async function api<T = unknown>(path: string, method = "GET", body?: unknown): Promise<T> {
  const res = await fetch(`${API}${path}`, {
    method,
    headers: { ...authHeaders(), ...(body !== undefined ? { "Content-Type": "application/json" } : {}) },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) {
    const j = await res.json().catch(() => ({}));
    const d = j.detail;
    if (res.status === 401 && getToken()) { setToken(null); window.dispatchEvent(new Event("clipd:logout")); }
    if (d && typeof d === "object" && !Array.isArray(d)) throw new ApiError(d.message ?? res.statusText, d.code);
    throw new ApiError(typeof d === "string" ? d : Array.isArray(d) ? d.map((x: { msg: string }) => x.msg).join("; ") : `${res.status} ${res.statusText}`);
  }
  return res.json();
}

export const fmtDur = (s: number) => {
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = Math.floor(s % 60);
  return h ? `${h}:${String(m).padStart(2, "0")}:${String(sec).padStart(2, "0")}` : `${m}:${String(sec).padStart(2, "0")}`;
};
export const fmtNum = (n: number) => (n >= 1e6 ? `${(n / 1e6).toFixed(1)}M` : n >= 1e3 ? `${(n / 1e3).toFixed(1)}K` : String(n));
