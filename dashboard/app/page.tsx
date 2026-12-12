"use client";

import { useCallback, useEffect, useState } from "react";
import { API, Clip, approveClip, generateClip, listClips, rejectClip } from "../lib/api";

const TABS = ["detected", "generated", "uploaded", "rejected"] as const;

export default function Page() {
  const [tab, setTab] = useState<(typeof TABS)[number]>("generated");
  const [clips, setClips] = useState<Clip[]>([]);
  const [error, setError] = useState("");

  const refresh = useCallback(async () => {
    try {
      setClips(await listClips(tab));
      setError("");
    } catch (e) {
      setError(`Cannot load clips: ${(e as Error).message}`);
    }
  }, [tab]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  return (
    <main>
      <h1>Clip&apos;d review</h1>
      <div className="tabs">
        {TABS.map((t) => (
          <button key={t} className={t === tab ? "active" : ""} onClick={() => setTab(t)}>
            {t}
          </button>
        ))}
      </div>
      {error && <p className="err">{error}</p>}
      {!error && clips.length === 0 && <p className="meta">No {tab} clips.</p>}
      {clips.map((c) => (
        <ClipCard key={c.id} clip={c} onChange={refresh} />
      ))}
    </main>
  );
}

function ClipCard({ clip, onChange }: { clip: Clip; onChange: () => void }) {
  const [title, setTitle] = useState(clip.source_title ? `${clip.source_title}`.slice(0, 100) : "");
  const [description, setDescription] = useState(clip.reason ?? "");
  const [tags, setTags] = useState("");
  const [privacy, setPrivacy] = useState("private");
  const [publishAt, setPublishAt] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ text: string; ok: boolean } | null>(null);

  const run = async (fn: () => Promise<unknown>, okText?: string) => {
    setBusy(true);
    setMsg(null);
    try {
      await fn();
      if (okText) setMsg({ text: okText, ok: true });
      onChange();
    } catch (e) {
      setMsg({ text: (e as Error).message, ok: false });
    } finally {
      setBusy(false);
    }
  };

  const approve = () => {
    if (privacy === "public" && !publishAt && !confirm("Publish PUBLICLY right now? This is hard to undo.")) return;
    run(async () => {
      const r = await approveClip({
        clip_id: clip.id,
        title,
        description,
        tags: tags.split(",").map((t) => t.trim()).filter(Boolean),
        privacy,
        publish_at: publishAt ? new Date(publishAt).toISOString() : null,
      });
      setMsg({ text: `Uploaded: ${r.url}`, ok: true });
    });
  };

  const src = clip.source_url ? `${clip.source_url}&t=${Math.floor(clip.start_sec)}s` : null;

  return (
    <div className="card">
      <div className="preview">
        {clip.status === "generated" || clip.status === "uploaded" ? (
          <video src={`${API}/clips/${clip.id}/video`} controls preload="metadata" />
        ) : (
          "Not generated yet"
        )}
      </div>
      <div>
        <div className="meta">
          Score {clip.score} · {clip.start_sec.toFixed(0)}s–{clip.end_sec.toFixed(0)}s ·{" "}
          {src ? <a href={src} target="_blank" rel="noreferrer">source</a> : "source"} · {clip.channel}
          <br />
          {clip.reason}
        </div>

        {clip.status === "detected" && (
          <div className="actions">
            <button className="primary" disabled={busy} onClick={() => run(() => generateClip(clip.id))}>
              {busy ? "Generating…" : "Generate Short"}
            </button>
            <button className="danger" disabled={busy} onClick={() => run(() => rejectClip(clip.id))}>Reject</button>
          </div>
        )}

        {clip.status === "generated" && (
          <>
            <label>Title ({title.length}/100)</label>
            <input value={title} maxLength={100} onChange={(e) => setTitle(e.target.value)} />
            <label>Description (source link and #Shorts are appended automatically)</label>
            <textarea rows={3} value={description} onChange={(e) => setDescription(e.target.value)} />
            <label>Tags (comma separated)</label>
            <input value={tags} onChange={(e) => setTags(e.target.value)} />
            <div className="row">
              <div>
                <label>Visibility</label>
                <select value={privacy} onChange={(e) => setPrivacy(e.target.value)}>
                  <option value="private">private</option>
                  <option value="unlisted">unlisted</option>
                  <option value="public">public</option>
                </select>
              </div>
              <div>
                <label>Schedule (optional, uploads private until then)</label>
                <input type="datetime-local" value={publishAt} onChange={(e) => setPublishAt(e.target.value)} />
              </div>
            </div>
            <div className="actions">
              <button className="primary" disabled={busy || !title.trim()} onClick={approve}>
                {busy ? "Working…" : "Approve & upload"}
              </button>
              <button disabled={busy} onClick={() => run(() => generateClip(clip.id))}>Regenerate</button>
              <button className="danger" disabled={busy} onClick={() => run(() => rejectClip(clip.id))}>Reject</button>
            </div>
          </>
        )}

        {clip.status === "uploaded" && clip.youtube_short_id && (
          <a href={`https://youtube.com/shorts/${clip.youtube_short_id}`} target="_blank" rel="noreferrer">
            youtube.com/shorts/{clip.youtube_short_id}
          </a>
        )}
        {msg && <p className={msg.ok ? "ok" : "err"}>{msg.text}</p>}
      </div>
    </div>
  );
}
