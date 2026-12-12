"use client";

import { useEffect, useState } from "react";
import { API, Brand, Config, Source, api } from "../lib/api";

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
      {config?.mode === "hosted" ? (
        <div className="panel">
          <p><strong>{config.usage.label}</strong> · {config.usage.used} of {config.usage.limit} used this {config.usage.per}
            {config.usage.resets && <span className="meta"> · next slot {new Date(config.usage.resets).toLocaleString()}</span>}</p>
          <div className="plans">
            {Object.entries(config.plans).map(([id, p]) => (
              <div key={id} className={"plan" + (id === config.usage.plan ? " cur" : "")}>
                <strong>{p.label}</strong><br />{p.limit} video{p.limit > 1 ? "s" : ""} / {p.per}
              </div>
            ))}
          </div>
          <p className="meta">Subscriptions and billing are not wired up yet.</p>
        </div>
      ) : <p className="meta">Self-hosted: no plan limits. You use your own YouTube keys.</p>}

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
    const r = await fetch(`${API}/brand/${b.channel_id}/logo`, { method: "POST", body: fd });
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
