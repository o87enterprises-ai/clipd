"use client";

import { useCallback, useEffect, useState } from "react";
import { Source, api, fmtDur, fmtNum } from "../lib/api";
import { Embed } from "./Embed";

export function Sources({ onAnalyzed }: { onAnalyzed: () => void }) {
  const [sources, setSources] = useState<Source[]>([]);
  const [watch, setWatch] = useState<Source | null>(null);
  const [err, setErr] = useState("");

  const load = useCallback(async () => {
    try { setSources(await api<Source[]>("/sources")); } catch (e) { setErr((e as Error).message); }
  }, []);
  useEffect(() => { load(); }, [load]);
  useEffect(() => {  // poll while any analysis runs
    if (!sources.some((s) => s.status === "analyzing")) return;
    const t = setInterval(load, 3000);
    return () => clearInterval(t);
  }, [sources, load]);

  const act = async (fn: () => Promise<unknown>) => {
    setErr("");
    try { await fn(); await load(); } catch (e) { setErr((e as Error).message); }
  };

  return (
    <>
      <p className="meta">Pick videos in Discover, then analyze them to find the most viral segments (YouTube &quot;most replayed&quot; data when available, plus transcript scoring).</p>
      {err && <p className="err">{err}</p>}
      {sources.length === 0 && <p className="meta">Nothing selected yet.</p>}
      {sources.map((s) => (
        <div key={s.id} className="card slim">
          {s.thumbnail ? <img className="thumb" src={s.thumbnail} alt="" /> : <div className="thumb" />}
          <div>
            <div className="vtitle">{s.title}</div>
            <div className="meta">{s.channel} · {fmtNum(s.view_count ?? 0)} views · {fmtDur(s.duration_sec)} ·{" "}
              <span className={"badge " + (s.status === "error" ? "bad" : s.status === "analyzed" ? "ok" : "")}>{s.status}</span>
              {s.has_heatmap && <span className="badge ok">replay data</span>}
              {s.clip_count > 0 && <span> · {s.clip_count} segment(s)</span>}</div>
            {s.error && <p className="err">{s.error}</p>}
            <div className="actions">
              <button onClick={() => setWatch(s)}>Watch</button>
              <button className="primary" disabled={s.status === "analyzing"}
                onClick={() => act(async () => { await api(`/sources/${s.id}/analyze`, "POST"); })}>
                {s.status === "analyzing" ? "Analyzing…" : s.status === "analyzed" ? "Re-analyze" : "Find viral segments"}</button>
              {s.status === "analyzed" && <button onClick={onAnalyzed}>View segments →</button>}
              <button className="danger" onClick={() => act(() => api(`/sources/${s.id}`, "DELETE"))}>Remove</button>
            </div>
          </div>
        </div>
      ))}
      {watch && <Embed id={watch.youtube_id} title={watch.title} onClose={() => setWatch(null)} />}
    </>
  );
}
