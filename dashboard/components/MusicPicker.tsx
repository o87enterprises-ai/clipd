"use client";

import { useState } from "react";
import { ApiError, Clip, Video, api, fmtDur } from "../lib/api";
import { Embed } from "./Embed";

/** Pick a YouTube track, the portion to use, and how loud it is against the original audio. */
export function MusicPicker({ clip, onChange }: { clip: Clip; onChange: () => void }) {
  const m = clip.music;
  const [query, setQuery] = useState("");
  const [cc, setCc] = useState(true);
  const [tracks, setTracks] = useState<Video[]>([]);
  const [track, setTrack] = useState<Video | null>(null);
  const [start, setStart] = useState(m?.start ?? 0);
  const [end, setEnd] = useState<number | "">(m?.end ?? "");
  const [orig, setOrig] = useState(m?.orig_volume ?? 1);
  const [vol, setVol] = useState(m?.music_volume ?? 0.25);
  const [duck, setDuck] = useState(m?.duck ?? true);
  const [listen, setListen] = useState(false);
  const [err, setErr] = useState("");

  const search = async () => {
    setErr("");
    try { setTracks((await api<{ tracks: Video[] }>("/music/search", "POST", { query, cc_only: cc })).tracks); }
    catch (e) { setErr((e as ApiError).message); }
  };
  const save = async () => {
    const t = track;
    if (!t) return;
    setErr("");
    try {
      await api(`/clips/${clip.id}/music`, "PUT", {
        video_id: t.youtube_id, title: t.title, channel: t.channel, license: t.license ?? "youtube",
        start, end: end === "" ? null : end, orig_volume: orig, music_volume: vol, duck });
      setTrack(null); onChange();
    } catch (e) { setErr((e as Error).message); }
  };
  const clear = async () => { await api(`/clips/${clip.id}/music`, "DELETE"); onChange(); };

  return (
    <div className="panel">
      <strong>Background music</strong>
      {m && !track && (
        <p className="meta">
          &ldquo;{m.title}&rdquo; by {m.channel} · {fmtDur(m.start)}–{m.end ? fmtDur(m.end) : "end"} · original {Math.round(m.orig_volume * 100)}% / music {Math.round(m.music_volume * 100)}%{m.duck ? " · ducking" : ""}
          {m.license === "creativeCommon" ? <span className="badge ok">CC BY</span> : <span className="badge bad">Content ID risk</span>}
          {" "}<button onClick={clear}>Remove</button>
        </p>
      )}
      <div className="row">
        <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search for a track or mood (e.g. lofi, cinematic)" />
        <button onClick={search} disabled={!query.trim()}>Search</button>
      </div>
      <label className="check"><input type="checkbox" checked={cc} onChange={(e) => setCc(e.target.checked)} />
        Creative Commons only (safe to reuse with credit). Other tracks usually get a Content ID claim.</label>
      {err && <p className="err">{err}</p>}
      {tracks.map((t) => (
        <div key={t.youtube_id} className="track">
          <span style={{ flex: 1 }}>{t.title} <span className="meta">· {t.channel} · {fmtDur(t.duration_sec)}</span>
            {t.license === "creativeCommon" ? <span className="badge ok">CC BY</span> : <span className="badge bad">Standard license</span>}</span>
          <button onClick={() => { setTrack(t); setEnd(""); setStart(0); }}>Choose</button>
        </div>
      ))}
      {track && (
        <div className="panel inner">
          <div className="meta">Using: <strong>{track.title}</strong> ({track.channel})</div>
          <div className="row">
            <div><label>Start (sec)</label><input type="number" min={0} value={start} onChange={(e) => setStart(+e.target.value)} /></div>
            <div><label>End (sec, optional)</label><input type="number" min={0} value={end} onChange={(e) => setEnd(e.target.value === "" ? "" : +e.target.value)} /></div>
            <div style={{ alignSelf: "end" }}><button onClick={() => setListen(true)}>Preview portion</button></div>
          </div>
          <div className="row">
            <div><label>Original audio {Math.round(orig * 100)}%</label>
              <input type="range" min={0} max={1.5} step={0.05} value={orig} onChange={(e) => setOrig(+e.target.value)} /></div>
            <div><label>Music {Math.round(vol * 100)}%</label>
              <input type="range" min={0} max={1} step={0.05} value={vol} onChange={(e) => setVol(+e.target.value)} /></div>
          </div>
          <label className="check"><input type="checkbox" checked={duck} onChange={(e) => setDuck(e.target.checked)} />
            Lower the music automatically while someone is speaking</label>
          <div className="actions"><button className="primary" onClick={save}>Use this track</button>
            <button onClick={() => setTrack(null)}>Cancel</button></div>
        </div>
      )}
      {listen && track && (
        <Embed id={track.youtube_id} start={start} end={end === "" ? undefined : end} title={track.title} onClose={() => setListen(false)} />
      )}
    </div>
  );
}
