"use client";

import { useEffect, useState } from "react";
import { API, Brand, Config, Source, api, authHeaders } from "../lib/api";
import { Billing } from "./Account";

export function Settings({ config, reloadConfig }: { config: Config | null; reloadConfig: () => void }) {
  const [key, setKey] = useState("");
  const [msg, setMsg] = useState("");
  const [brands, setBrands] = useState<Brand[]>([]);

  const loadBrands = async () => {
    const sources = await api<Source[]>("/sources");
    const ids = [...new Set(sources.map((s) => s.channel_id).filter(Boolean))];
    setBrands(await Promise.all(ids.map((id) => api<Brand>(`/brand/${id}`))));
  };
  useEffect(() => { loadBrands().catch(() => {}); }, []);

  const saveKey = async () => {
    try { await api("/config/api-key", "POST", { api_key: key }); setKey(""); setMsg("Saved."); reloadConfig(); }
    catch (e) { setMsg((e as Error).message); }
  };

  return (
    <>
      <h3>Plan</h3>
      {config?.mode === "hosted" ? <Billing config={config} account={config.account} reloadConfig={reloadConfig} />
        : <p className="meta">Self-hosted: no plan limits. You use your own YouTube keys.</p>}

      {config?.mode !== "hosted" && (
        <>
          <h3>YouTube keys</h3>
          <div className="panel">
            <p className="meta">Search needs a YouTube Data API key; publishing also needs your own OAuth client. They count against <em>your</em> Google Cloud quota.
              Setup steps are in the README.</p>
            <div className="row"><input type="password" value={key} onChange={(e) => setKey(e.target.value)} placeholder="Paste YouTube Data API key" />
              <button className="primary" disabled={!key} onClick={saveKey}>Save</button></div>
            <p className="meta">API key: {config?.needs_key ? "not set" : "configured"} · Publishing: {config?.can_publish ? "authorized" : "not authorized (run python -m scripts.youtube_auth)"}</p>
            {msg && <p className="ok">{msg}</p>}
          </div>
        </>
      )}

      <h3>YouTube channel</h3>
      <YouTubeConnect reloadConfig={reloadConfig} />

      <h3>AI keys (your own)</h3>
      <ModelSettings />

      <h3>Brand kits</h3>
      <p className="meta">Colors come from each source channel&apos;s avatar. Fonts can&apos;t be read from YouTube, so pick one. A logo overlay appears only if you upload one or turn on the channel avatar.</p>
      {brands.length === 0 && <p className="meta">Select a video to see its channel&apos;s brand kit.</p>}
      {brands.map((b) => <BrandEditor key={b.channel_id} brand={b} onSaved={loadBrands} />)}
    </>
  );
}

function BrandEditor({ brand, onSaved }: { brand: Brand; onSaved: () => void }) {
  const [b, setB] = useState(brand);
  const [msg, setMsg] = useState("");
  const set = (k: keyof Brand, v: string | boolean) => setB({ ...b, [k]: v });
  const save = async () => {
    try {
      await api(`/brand/${b.channel_id}`, "PUT", { primary: b.primary, secondary: b.secondary, accent: b.accent, font: b.font, use_avatar_logo: b.use_avatar_logo });
      setMsg("Saved."); onSaved();
    } catch (e) { setMsg((e as Error).message); }
  };
  const logo = async (f: File | undefined) => {
    if (!f) return;
    const fd = new FormData(); fd.append("file", f);
    const r = await fetch(`${API}/brand/${b.channel_id}/logo`, { method: "POST", body: fd, headers: authHeaders() });
    setMsg(r.ok ? "Logo uploaded." : "Upload failed (PNG/JPEG under 2 MB)."); if (r.ok) onSaved();
  };
  return (
    <div className="panel">
      <strong>{b.name}</strong>
      <div className="row" style={{ alignItems: "end" }}>
        {(["primary", "secondary", "accent"] as const).map((k) => (
          <div key={k}><label>{k === "primary" ? "Caption highlight" : k === "secondary" ? "Caption text" : "Outline"}</label>
            <input type="color" value={b[k]} onChange={(e) => set(k, e.target.value)} /></div>
        ))}
        <div><label>Font</label>
          <select value={b.font} onChange={(e) => set("font", e.target.value)}>
            {["Arial", "Impact", "Verdana", "Georgia", "Trebuchet MS", "Montserrat"].map((f) => <option key={f}>{f}</option>)}
          </select></div>
        <div><label>Logo (PNG/JPEG)</label><input type="file" accept="image/png,image/jpeg" onChange={(e) => logo(e.target.files?.[0])} /></div>
      </div>
      <label className="check"><input type="checkbox" checked={b.use_avatar_logo} onChange={(e) => set("use_avatar_logo", e.target.checked)} />
        Overlay this channel&apos;s avatar as a logo (only do this if you have the right to)</label>
      <div className="actions"><button className="primary" onClick={save}>Save brand kit</button>{msg && <span className="ok">{msg}</span>}</div>
    </div>
  );
}

function YouTubeConnect({ reloadConfig }: { reloadConfig: () => void }) {
  const [yt, setYt] = useState<{ available: boolean; channel: string | null } | null>(null);
  const [err, setErr] = useState("");
  useEffect(() => {
    const q = new URLSearchParams(window.location.search);
    const code = q.get("code"), state = q.get("state");
    // drop the one-time code from the address bar before using it
    if (code || q.get("error")) window.history.replaceState(null, "", window.location.pathname);
    if (q.get("error")) setErr("Google sign-in was cancelled.");
    const load = () => api<NonNullable<typeof yt>>("/youtube").then(setYt);
    if (code && state) {
      api<NonNullable<typeof yt>>("/youtube/finish", "POST", { code, state }).then((d) => { setYt(d); reloadConfig(); })
        .catch((e) => { setErr((e as Error).message); load().catch(() => {}); });
    } else load().catch(() => {});
  }, [reloadConfig]);
  const connect = async () => {
    try { window.location.href = (await api<{ url: string }>("/youtube/connect")).url; }
    catch (e) { setErr((e as Error).message); }
  };
  const disconnect = async () => {
    try { setYt(await api("/youtube", "DELETE")); setErr(""); reloadConfig(); }
    catch (e) { setErr((e as Error).message); }
  };
  return (
    <div className="panel">
      <p className="meta">Connect your channel to post Shorts and reels straight to it. Nothing is posted until you press the button.</p>
      {yt?.channel ? <p>Connected: <b>{yt.channel}</b></p> : null}
      <div className="actions">
        {yt?.channel ? <button className="danger" onClick={disconnect}>Disconnect</button>
          : <button className="primary" disabled={!yt?.available} onClick={connect}>Connect YouTube</button>}
        {yt && !yt.available && <span className="meta">Not set up on this server yet.</span>}
        {err && <span className="err">{err}</span>}
      </div>
    </div>
  );
}

type Saved = { id: number; purpose: "llm" | "speech"; provider: string; model: string; base_url: string; has_key: boolean };
type AI = { providers: { llm: string[]; speech: string[] }; saved: Saved[] };

const FREE_KEYS = [
  { name: "Groq", url: "https://console.groq.com/keys", note: "speech and scoring, no card needed" },
  { name: "Google AI Studio", url: "https://aistudio.google.com/app/apikey", note: "scoring; free-tier content may be used to train Google's models" },
  { name: "OpenRouter", url: "https://openrouter.ai/settings/keys", note: "scoring; pick a model ending in :free (daily cap)" },
  { name: "NVIDIA", url: "https://build.nvidia.com/settings/api-keys", note: "scoring (use the custom provider with https://integrate.api.nvidia.com/v1); free for prototyping" },
];
const MODEL_HINT: Record<string, string> = { groq: "openai/gpt-oss-120b", anthropic: "claude-sonnet-5-6" };

function ModelSettings() {
  const [data, setData] = useState<AI | null>(null);
  const [msg, setMsg] = useState<{ text: string; ok: boolean } | null>(null);
  useEffect(() => { api<AI>("/account/ai").then(setData).catch((e) => setMsg({ text: (e as Error).message, ok: false })); }, []);
  const run = async (path: string, method: "PUT" | "DELETE", body: unknown, ok: string) => {
    try { setData(await api<AI>(path, method, body)); setMsg({ text: ok, ok: true }); return true; }
    catch (e) { setMsg({ text: (e as Error).message, ok: false }); return false; }
  };
  return (
    <div className="panel">
      <p className="meta">Clip&apos;d has no AI key of its own. It uses yours, and your provider counts it against your limits.
        Analyzing a video needs a speech key and a scoring key. Your providers receive the audio, the transcript and, for reels, frames from your footage.</p>
      <p className="meta">Free keys:</p>
      <ul className="meta">
        {FREE_KEYS.map((k) => <li key={k.name}><a href={k.url} target="_blank" rel="noreferrer">{k.name}</a>: {k.note}</li>)}
      </ul>
      {data?.saved.map((s) => (
        <div className="row" key={s.id} style={{ alignItems: "center" }}>
          <span>{s.purpose === "speech" ? "Speech" : "Scoring"}: <b>{s.provider}</b> · {s.model}</span>
          <button className="danger" onClick={() => run(`/account/ai/${s.id}`, "DELETE", undefined, "Removed.")}>Remove</button>
        </div>
      ))}
      <KeyForm purpose="speech" title="Speech key (turns audio into captions)" providers={data?.providers.speech ?? ["groq"]} run={run} />
      <KeyForm purpose="llm" title="Scoring key (picks clips and edits reels). Add several providers: if one hits its limit, the next is used."
        providers={data?.providers.llm ?? ["groq"]} run={run} />
      {msg && <p className={msg.ok ? "ok" : "err"}>{msg.text}</p>}
    </div>
  );
}

function KeyForm({ purpose, title, providers, run }: {
  purpose: Saved["purpose"]; title: string; providers: string[];
  run: (path: string, method: "PUT", body: unknown, ok: string) => Promise<boolean>;
}) {
  const [f, setF] = useState({ provider: "groq", model: "", api_key: "", base_url: "" });
  const set = (k: keyof typeof f, v: string) => setF({ ...f, [k]: v });
  const askModel = purpose === "llm" || f.provider === "custom";
  const save = async () => {
    const model = f.model.trim() || (purpose === "llm" ? MODEL_HINT[f.provider] ?? "" : "");
    if (await run("/account/ai", "PUT", { ...f, model, purpose }, "Saved.")) setF({ ...f, api_key: "" });
  };
  return (
    <>
      <p><strong>{title}</strong></p>
      <div className="row">
        <div><label>Provider</label>
          <select value={f.provider} onChange={(e) => setF({ provider: e.target.value, model: "", api_key: "", base_url: "" })}>
            {providers.map((p) => <option key={p}>{p}</option>)}
          </select></div>
        {askModel && <div><label>Model ID</label>
          <input value={f.model} onChange={(e) => set("model", e.target.value)} placeholder={purpose === "llm" ? MODEL_HINT[f.provider] ?? "as your provider names it" : "as your provider names it"} /></div>}
        <div><label>API key</label>
          <input type="password" autoComplete="off" value={f.api_key} onChange={(e) => set("api_key", e.target.value)} /></div>
      </div>
      {f.provider === "custom" && <><label>Base URL (OpenAI-compatible)</label><input value={f.base_url} onChange={(e) => set("base_url", e.target.value)} placeholder="https://host/v1" /></>}
      <div className="actions"><button className="primary" onClick={save}>Save {purpose === "speech" ? "speech key" : "scoring key"}</button></div>
    </>
  );
}
