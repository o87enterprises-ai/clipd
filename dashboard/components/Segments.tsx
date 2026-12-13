"use client";

import { useCallback, useEffect, useState } from "react";
import { Clip, Job, api, fmtDur, fmtEta } from "../lib/api";
import { Embed } from "./Embed";
import { MusicPicker } from "./MusicPicker";

export function Segments({ onGenerated }: { onGenerated: () => void }) {
  const [clips, setClips] = useState<Clip[]>([]);
  const [err, setErr] = useState("");
  const load = useCallback(async () => {
    try {
      const [d, a] = await Promise.all([api<Clip[]>("/clips/?status=detected"), api<Clip[]>("/clips/?status=approved")]);
      setClips([...a, ...d]);
    } catch (e) { setErr((e as Error).message); }
  }, []);
  useEffect(() => { load(); }, [load]);

  return (
    <>
      <p className="meta">Proposed viral segments, best first. Watch, trim if you like, approve, then add music and generate.</p>
      {err && <p className="err">{err}</p>}
      {clips.length === 0 && !err && <p className="meta">No segments yet. Analyze a selected video first.</p>}
      {clips.map((c) => <SegmentCard key={c.id} clip={c} reload={load} onGenerated={onGenerated} />)}
    </>
  );
}

function SegmentCard({ clip, reload, onGenerated }: { clip: Clip; reload: () => void; onGenerated: () => void }) {
  const [start, setStart] = useState(clip.start_sec);
  const [end, setEnd] = useState(clip.end_sec);
  const [watch, setWatch] = useState(false);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");

  const run = async (fn: () => Promise<unknown>, then?: () => void) => {
    setBusy(true); setMsg("");
    try { await fn(); then ? then() : reload(); } catch (e) { setMsg((e as Error).message); }
    finally { setBusy(false); }
  };
  const approved = clip.status === "approved";
  const [job, setJob] = useState<Job | null>(null);

  // Hosted mode queues the render; poll until it finishes, then move on to Review.
  const generate = async () => {
    setBusy(true); setMsg("");
    try {
      const r = await api<{ queued?: boolean; job?: Job }>(`/clips/${clip.id}/generate`, "POST");
      if (!r.queued || !r.job) { onGenerated(); return; }
      let j: Job = r.job;
      setJob(j);
      while (j.status === "queued" || j.status === "running") {
        await new Promise((res) => setTimeout(res, 4000));
        j = await api<Job>(`/jobs/${j.id}`);
        setJob(j);
      }
      if (j.status === "error") throw new Error(j.error ?? "Generation failed");
      onGenerated();
    } catch (e) { setMsg((e as Error).message); setJob(null); }
    finally { setBusy(false); }
  };

  return (
    <div className="card slim" style={{ display: "block" }}>
      <div className="row" style={{ alignItems: "center" }}>
        <div style={{ flex: 1 }}>
          <div className="vtitle">{clip.source_title}</div>
          <div className="meta">Score {clip.score} · {fmtDur(clip.start_sec)}–{fmtDur(clip.end_sec)} ({Math.round(clip.end_sec - clip.start_sec)}s) · {clip.channel}
            {approved && <span className="badge ok">approved</span>}</div>
          <div className="meta">{clip.reason}</div>
        </div>
        <button onClick={() => setWatch(true)}>Watch segment</button>
      </div>
      {!approved && (
        <div className="row" style={{ alignItems: "end" }}>
          <div><label>Start (sec)</label><input type="number" value={Math.round(start)} onChange={(e) => setStart(+e.target.value)} /></div>
          <div><label>End (sec)</label><input type="number" value={Math.round(end)} onChange={(e) => setEnd(+e.target.value)} /></div>
          <button className="primary" disabled={busy} onClick={() => run(() => api(`/clips/${clip.id}/approve-segment`, "POST", { start_sec: start, end_sec: end }))}>Approve segment</button>
          <button className="danger" disabled={busy} onClick={() => run(() => api(`/clips/${clip.id}/reject`, "POST"))}>Reject</button>
        </div>
      )}
      {approved && (
        <>
          <MusicPicker clip={clip} onChange={reload} />
          <div className="actions">
            <button className="primary" disabled={busy} onClick={generate}>
              {busy ? (job?.status === "queued" ? `Queued #${job.position}…` : "Generating (reads video, channel brand, music)…") : "Generate Short"}</button>
            <button className="danger" disabled={busy} onClick={() => run(() => api(`/clips/${clip.id}/reject`, "POST"))}>Reject</button>
          </div>
        </>
      )}
      {job?.status === "queued" && <p className="meta">Waiting in the queue: #{job.position}, {fmtEta(job.eta_seconds)}. Higher plans are served first.</p>}
      {msg && <p className="err">{msg}</p>}
      {watch && <Embed id={clip.youtube_id} start={clip.start_sec} end={clip.end_sec} title={clip.source_title} onClose={() => setWatch(false)} />}
    </div>
  );
}
