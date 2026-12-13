"use client";

import { useCallback, useEffect, useState } from "react";
import { ApiError, Clip, api, mediaUrl } from "../lib/api";

export function Review({ status }: { status: "generated" | "uploaded" | "rejected" }) {
  const [clips, setClips] = useState<Clip[]>([]);
  const [err, setErr] = useState("");
  const load = useCallback(async () => {
    try { setClips(await api<Clip[]>(`/clips/?status=${status}`)); } catch (e) { setErr((e as Error).message); }
  }, [status]);
  useEffect(() => { load(); }, [load]);
  return (
    <>
      {err && <p className="err">{err}</p>}
      {clips.length === 0 && !err && <p className="meta">No {status} clips.</p>}
      {clips.map((c) => <ReviewCard key={c.id} clip={c} reload={load} />)}
    </>
  );
}

type Credits = { credits: string; needs_ack: boolean; warning: string | null };

function ReviewCard({ clip, reload }: { clip: Clip; reload: () => void }) {
  const [title, setTitle] = useState((clip.source_title ?? "").slice(0, 100));
  const [description, setDescription] = useState(clip.reason ?? "");
  const [tags, setTags] = useState("");
  const [privacy, setPrivacy] = useState("private");
  const [publishAt, setPublishAt] = useState("");
  const [credits, setCredits] = useState<Credits | null>(null);
  const [ack, setAck] = useState(false);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ text: string; ok: boolean } | null>(null);

  useEffect(() => {
    if (clip.status === "generated") api<Credits>(`/publish/${clip.id}/credits`).then(setCredits).catch(() => {});
  }, [clip.id, clip.status]);

  const approve = async () => {
    if (privacy === "public" && !publishAt && !confirm("Publish PUBLICLY right now? This is hard to undo.")) return;
    setBusy(true); setMsg(null);
    try {
      const r = await api<{ url: string }>("/publish/approve", "POST", {
        clip_id: clip.id, title, description, privacy, ack_copyright: ack,
        tags: tags.split(",").map((t) => t.trim()).filter(Boolean),
        publish_at: publishAt ? new Date(publishAt).toISOString() : null });
      setMsg({ text: `Uploaded: ${r.url}`, ok: true }); reload();
    } catch (e) { setMsg({ text: (e as ApiError).message, ok: false }); }
    finally { setBusy(false); }
  };

  return (
    <div className="card">
      <div className="preview">
        {clip.status !== "rejected" ? <video src={mediaUrl(`/clips/${clip.id}/video`)} controls preload="metadata" /> : "Rejected"}
      </div>
      <div>
        <div className="meta">{clip.source_title} · {clip.channel}</div>
        {clip.status === "generated" && (
          <>
            <label>Title ({title.length}/100)</label>
            <input value={title} maxLength={100} onChange={(e) => setTitle(e.target.value)} />
            <label>Description</label>
            <textarea rows={2} value={description} onChange={(e) => setDescription(e.target.value)} />
            <label>Tags (comma separated)</label>
            <input value={tags} onChange={(e) => setTags(e.target.value)} />
            <div className="row">
              <div><label>Visibility</label>
                <select value={privacy} onChange={(e) => setPrivacy(e.target.value)}>
                  <option value="private">private</option><option value="unlisted">unlisted</option><option value="public">public</option>
                </select></div>
              <div><label>Schedule (optional)</label>
                <input type="datetime-local" value={publishAt} onChange={(e) => setPublishAt(e.target.value)} /></div>
            </div>
            {credits && (
              <div className="panel">
                <strong>Credits added to the description</strong>
                <pre>{credits.credits}</pre>
                {credits.warning && (
                  <>
                    <p className="err">{credits.warning}</p>
                    <label className="check"><input type="checkbox" checked={ack} onChange={(e) => setAck(e.target.checked)} />
                      I understand and want to upload anyway</label>
                  </>
                )}
              </div>
            )}
            <div className="actions">
              <button className="primary" disabled={busy || !title.trim() || (!!credits?.needs_ack && !ack)} onClick={approve}>
                {busy ? "Uploading…" : "Approve & upload"}</button>
              <button className="danger" disabled={busy} onClick={async () => { await api(`/clips/${clip.id}/reject`, "POST"); reload(); }}>Reject</button>
            </div>
          </>
        )}
        {clip.status === "uploaded" && clip.youtube_short_id && (
          <a href={`https://youtube.com/shorts/${clip.youtube_short_id}`} target="_blank" rel="noreferrer">youtube.com/shorts/{clip.youtube_short_id}</a>
        )}
        {msg && <p className={msg.ok ? "ok" : "err"}>{msg.text}</p>}
      </div>
    </div>
  );
}
