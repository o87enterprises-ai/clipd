"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { API, api, authHeaders, mediaUrl } from "../lib/api";

type Reel = { id: string; title: string; status: "queued" | "rendering" | "done" | "error"; error: string | null; note: string | null; youtube_id: string | null };

export function Reels() {
  const [reels, setReels] = useState<Reel[]>([]);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const load = useCallback(async () => {
    try { setReels(await api<Reel[]>("/reels")); } catch (e) { setErr((e as Error).message); }
  }, []);
  useEffect(() => { load(); }, [load]);
  const pending = reels.some((r) => r.status === "queued" || r.status === "rendering");
  useEffect(() => {
    if (!pending) return;
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, [pending, load]);

  const submit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const form = e.currentTarget;
    const data = new FormData(form);
    // an empty file input still posts a nameless file
    for (const k of ["voice", "reference"]) if (!(data.get(k) as File).size) data.delete(k);
    const clips = data.getAll("clips") as File[];
    if (!clips.some((f) => f.size)) data.delete("clips");
    setBusy(true); setErr("");
    try {
      const res = await fetch(`${API}/reels`, { method: "POST", headers: authHeaders(), body: data });
      if (!res.ok) {
        const d = (await res.json().catch(() => ({}))).detail;
        throw new Error(typeof d === "string" ? d : d?.message ?? `${res.status} ${res.statusText}`);
      }
      form.reset();
      await load();
    } catch (e) { setErr((e as Error).message); }
    finally { setBusy(false); }
  };

  return (
    <>
      <form className="panel" onSubmit={submit}>
        <p className="meta">Turn your own footage or voice into a captioned 9:16 reel.</p>
        <label>Clips or pictures (up to 10)</label>
        <input type="file" name="clips" accept="video/*,image/png,image/jpeg,image/webp" multiple />
        <label>Voice recording (optional)</label>
        <input type="file" name="voice" accept="audio/*" />
        <label>Or a script to be read aloud (used when there is no recording)</label>
        <textarea name="script" rows={4} maxLength={1200} />
        <label>Direction for the AI editor (optional; needs your scoring key in <Link href="/app/settings/">Settings</Link>)</label>
        <textarea name="direction" rows={2} maxLength={600} />
        <label>Title shown at the start (optional)</label>
        <input name="title" maxLength={80} />
        <label>Example reel (optional): its cutting pace is copied, and the AI editor matches its look</label>
        <input type="file" name="reference" accept="video/*" />
        <div className="actions">
          <button className="primary" disabled={busy}>{busy ? "Working…" : "Make reel"}</button>
        </div>
        {err && <p className="err">{err}</p>}
      </form>
      {reels.map((r) => (
        <div className="card" key={r.id}>
          <div className="preview">
            {r.status === "done" ? <video src={mediaUrl(`/reels/${r.id}/video`)} controls preload="metadata" /> : r.status}
          </div>
          <div>
            <div className="vtitle">{r.title}</div>
            {r.error && <p className="err">{r.error}</p>}
            {r.note && <p className="meta">{r.note}</p>}
            {r.status === "done" && <a className="btn sm" href={mediaUrl(`/reels/${r.id}/video`)} download="reel.mp4" target="_blank" rel="noreferrer">Download</a>}
            {r.status === "done" && <Post reel={r} reload={load} />}
          </div>
        </div>
      ))}
    </>
  );
}

function Post({ reel, reload }: { reel: Reel; reload: () => void }) {
  const [privacy, setPrivacy] = useState("private");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  if (reel.youtube_id) {
    return <p><a href={`https://youtube.com/shorts/${reel.youtube_id}`} target="_blank" rel="noreferrer">On YouTube</a></p>;
  }
  const post = async () => {
    if (privacy === "public" && !confirm("Publish PUBLICLY right now? This is hard to undo.")) return;
    setBusy(true); setErr("");
    try { await api(`/reels/${reel.id}/publish`, "POST", { privacy }); reload(); }
    catch (e) { setErr((e as Error).message); }
    finally { setBusy(false); }
  };
  return (
    <div className="actions">
      <select aria-label="Visibility" value={privacy} onChange={(e) => setPrivacy(e.target.value)}>
        <option value="private">private</option><option value="unlisted">unlisted</option><option value="public">public</option>
      </select>
      <button className="primary" disabled={busy} onClick={post}>{busy ? "Posting…" : "Post to YouTube"}</button>
      {err && <span className="err">{err}</span>}
    </div>
  );
}
