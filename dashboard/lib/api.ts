export const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type Clip = {
  id: string;
  youtube_id: string | null;
  start_sec: number;
  end_sec: number;
  score: number;
  reason: string;
  file_path: string | null;
  status: "detected" | "generated" | "uploaded" | "rejected";
  title: string | null;
  source_title: string | null;
  source_url: string | null;
  channel: string | null;
  youtube_short_id: string | null;
};

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json" },
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail ?? `${res.status} ${res.statusText}`);
  }
  return res.json();
}

export const listClips = (status: string) => call<Clip[]>(`/clips/?status=${status}`);
export const generateClip = (id: string) => call(`/clips/${id}/generate`, { method: "POST" });
export const rejectClip = (id: string) => call(`/clips/${id}/reject`, { method: "POST" });
export const approveClip = (body: {
  clip_id: string;
  title: string;
  description: string;
  tags: string[];
  privacy: string;
  publish_at: string | null;
}) => call<{ url: string }>("/publish/approve", { method: "POST", body: JSON.stringify(body) });
