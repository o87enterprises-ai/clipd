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

      <h3>AI model (your own key)</h3>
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

type LLM = { providers: string[]; saved: { provider: string; model: string; base_url: string; has_key: boolean } | null };

function ModelSettings() {
  const [data, setData] = useState<LLM | null>(null);
  const [f, setF] = useState({ provider: "anthropic", model: "", api_key: "", base_url: "" });
  const [msg, setMsg] = useState<{ text: string; ok: boolean } | null>(null);
  const show = (d: LLM) => {
    setData(d);
    if (d.saved) setF({ provider: d.saved.provider, model: d.saved.model, base_url: d.saved.base_url, api_key: "" });
  };
  useEffect(() => { api<LLM>("/account/llm").then(show).catch(() => {}); }, []);
  const set = (k: keyof typeof f, v: string) => setF({ ...f, [k]: v });
  const run = async (method: "PUT" | "DELETE", ok: string) => {
    try { show(await api<LLM>("/account/llm", method, method === "PUT" ? f : undefined)); setMsg({ text: ok, ok: true }); }
    catch (e) { setMsg({ text: (e as Error).message, ok: false }); }
  };
  return (
    <div className="panel">
      <p className="meta">Used by the reel editor. It receives frames from your footage and what is said in it; your provider bills you.</p>
      <div className="row">
        <div><label>Provider</label>
          <select value={f.provider} onChange={(e) => set("provider", e.target.value)}>
            {(data?.providers ?? [f.provider]).map((p) => <option key={p}>{p}</option>)}
          </select></div>
        <div><label>Model ID (one that reads images works best)</label>
          <input value={f.model} onChange={(e) => set("model", e.target.value)} placeholder={f.provider === "anthropic" ? "claude-sonnet-5-6" : "as your provider names it"} /></div>
      </div>
      {f.provider === "custom" && <><label>Base URL (OpenAI-compatible)</label><input value={f.base_url} onChange={(e) => set("base_url", e.target.value)} placeholder="https://host/v1" /></>}
      <label>API key</label>
      <input type="password" autoComplete="off" value={f.api_key} onChange={(e) => set("api_key", e.target.value)} placeholder={data?.saved?.has_key ? "saved (leave blank to keep it)" : ""} />
      <div className="actions">
        <button className="primary" disabled={!f.model.trim()} onClick={() => run("PUT", "Saved.")}>Save</button>
        {data?.saved && <button className="danger" onClick={() => run("DELETE", "Removed.")}>Remove</button>}
        {msg && <span className={msg.ok ? "ok" : "err"}>{msg.text}</span>}
      </div>
    </div>
  );
}
