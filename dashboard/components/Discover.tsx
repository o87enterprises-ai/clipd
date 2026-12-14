"use client";

import { useState } from "react";
import { ApiError, Channel, Video, api, fmtDur, fmtNum } from "../lib/api";
import { Embed } from "./Embed";

export function Discover({ onSelected, onNeedKey }: { onSelected: () => void; onNeedKey: () => void }) {
  const [query, setQuery] = useState("");
  const [order, setOrder] = useState("viewCount");
  const [duration, setDuration] = useState("long");
  const [ccOnly, setCcOnly] = useState(false);
  const [channelId, setChannelId] = useState<string | null>(null);
  const [videos, setVideos] = useState<Video[]>([]);
  const [channels, setChannels] = useState<Channel[]>([]);
  const [picked, setPicked] = useState<Record<string, Video>>({});
  const [watch, setWatch] = useState<Video | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  const search = async (cid: string | null = null) => {
    if (!query.trim()) return;
    setBusy(true); setErr(""); setChannelId(cid);
    try {
      const r = await api<{ videos: Video[]; channels: Channel[] }>("/discover/search", "POST",
        { query, order, duration, cc_only: ccOnly, channel_id: cid });
      setVideos(r.videos); setChannels(r.channels);
    } catch (e) {
      if ((e as ApiError).code === "missing_key") onNeedKey();
      setErr((e as Error).message);
    } finally { setBusy(false); }
  };

  const toggle = (v: Video) =>
    setPicked((p) => { const n = { ...p }; if (n[v.youtube_id]) delete n[v.youtube_id]; else n[v.youtube_id] = v; return n; });

  const add = async () => {
    await api("/sources/select", "POST", Object.values(picked));
    setPicked({}); onSelected();
  };

  return (
    <>
      <form className="row" onSubmit={(e) => { e.preventDefault(); search(); }}>
        <div style={{ flex: 3 }}>
          <label>Topics or keywords</label>
          <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="e.g. startup founders interview, sourdough baking" />
        </div>
        <div>
          <label>Sort by</label>
          <select value={order} onChange={(e) => setOrder(e.target.value)}>
            <option value="viewCount">Most viewed</option><option value="relevance">Relevance</option>
            <option value="date">Newest</option><option value="rating">Top rated</option>
          </select>
        </div>
        <div>
          <label>Length</label>
          <select value={duration} onChange={(e) => setDuration(e.target.value)}>
            <option value="long">Long (20 min+)</option><option value="medium">Medium (4-20 min)</option><option value="any">Any</option>
          </select>
        </div>
        <div style={{ alignSelf: "end" }}>
          <button className="primary" disabled={busy || !query.trim()}>{busy ? "Searching…" : "Search"}</button>
        </div>
      </form>
      <label className="check"><input type="checkbox" checked={ccOnly} onChange={(e) => setCcOnly(e.target.checked)} />
        Creative Commons only (videos you are licensed to reuse with credit)</label>
      <p className="meta">Fresh searches use YouTube API quota and are limited per plan. Repeat searches are free (results are saved for 24 hours).</p>
      {err && <p className="err">{err}</p>}

      {channels.length > 0 && !channelId && (
        <>
          <h3>Channels</h3>
          <div className="chips">
            {channels.map((c) => (
              <button key={c.channel_id} className="chip" onClick={() => search(c.channel_id)} title={c.description}>
                {c.thumbnail && <img src={c.thumbnail} alt="" width={24} height={24} />}
                {c.title} · {fmtNum(c.subscribers)} subs
              </button>
            ))}
          </div>
        </>
      )}
      {channelId && <p className="meta">Showing videos from one channel. <button onClick={() => search(null)}>Back to all results</button></p>}

      <div className="grid">
        {videos.map((v) => (
          <div key={v.youtube_id} className={"vcard" + (picked[v.youtube_id] ? " picked" : "")}>
            {v.thumbnail && <img src={v.thumbnail} alt="" />}
            <div className="vbody">
              <div className="vtitle">{v.title}</div>
              <div className="meta">{v.channel} · {fmtNum(v.view_count)} views · {fmtDur(v.duration_sec)}
                {v.license === "creativeCommon" && <span className="badge ok">CC BY</span>}</div>
              <div className="actions">
                <button onClick={() => setWatch(v)}>Watch</button>
                <button className={picked[v.youtube_id] ? "primary" : ""} onClick={() => toggle(v)}>
                  {picked[v.youtube_id] ? "Selected ✓" : "Select"}</button>
              </div>
            </div>
          </div>
        ))}
      </div>
      {Object.keys(picked).length > 0 && (
        <div className="bar">{err && <p className="err">{err}</p>}<button className="primary" disabled={busy} onClick={add}>{busy ? "Adding…" : `Add ${Object.keys(picked).length} video(s) to my selection`}</button></div>
      )}
      {watch && <Embed id={watch.youtube_id} title={watch.title} onClose={() => setWatch(null)} />}
    </>
  );
}

