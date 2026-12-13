"use client";

import { useCallback, useEffect, useState } from "react";
import { AuthPanel } from "../components/Account";
import { Admin } from "../components/Admin";
import { Discover } from "../components/Discover";
import { Hero, Plans } from "../components/Landing";
import { Review } from "../components/Review";
import { Segments } from "../components/Segments";
import { Settings } from "../components/Settings";
import { Sources } from "../components/Sources";
import { Config, api, setToken } from "../lib/api";

const TABS = [
  ["discover", "1 · Discover"], ["sources", "2 · My videos"], ["segments", "3 · Segments"],
  ["review", "4 · Review & post"], ["published", "Published"], ["settings", "Settings"], ["admin", "Admin"],
] as const;
type Tab = (typeof TABS)[number][0];

export default function Page() {
  const [tab, setTab] = useState<Tab>("discover");
  const [config, setConfig] = useState<Config | null>(null);
  const [offline, setOffline] = useState(false);
  const [notice, setNotice] = useState("");

  const loadConfig = useCallback(async () => {
    try { setConfig(await api<Config>("/config")); setOffline(false); } catch { setOffline(true); }
  }, []);
  useEffect(() => {
    loadConfig();
    const out = () => loadConfig();
    window.addEventListener("clipd:logout", out);
    const b = new URLSearchParams(window.location.search).get("billing");
    if (b) { setNotice(b === "success" ? "Thanks! Your free trial is starting; your plan updates in a few seconds." : "Checkout cancelled."); setTab("settings"); window.history.replaceState(null, "", "/"); }
    return () => window.removeEventListener("clipd:logout", out);
  }, [loadConfig]);
  // Stripe's webhook can land a moment after the redirect back.
  useEffect(() => {
    if (!notice.startsWith("Thanks")) return;
    const t = [2000, 5000, 10000].map((ms) => setTimeout(loadConfig, ms));
    return () => t.forEach(clearTimeout);
  }, [notice, loadConfig]);

  const hosted = config?.mode === "hosted";
  const locked = hosted && !config?.authenticated;
  const signOut = () => { setToken(null); loadConfig(); };

  return (
    <>
    <Hero go={(id) => setTab(id as Tab)} />
    <main id="app">
      <div className="row" style={{ alignItems: "center" }}>
        <h2 style={{ flex: 1 }}>Workspace</h2>
        {config?.usage && config.usage.limit !== null && <span className="badge ok">{config.usage.label}: {config.usage.remaining} left</span>}
        {config?.dry_run && <span className="badge bad">dry run: nothing is uploaded</span>}
        {config?.account && <span className="meta">{config.account.email}{config.account.is_admin ? " · admin" : ""}{" "}
          <button onClick={signOut}>Sign out</button></span>}
      </div>
      {offline && <p className="err">Can&apos;t reach the API. Is it running?</p>}
      {notice && <div className="panel ok">{notice}</div>}
      {locked ? <AuthPanel config={config} onAuthed={loadConfig} /> : (
        <>
          <div className="tabs">
            {TABS.filter(([id]) => id !== "admin" || (hosted && config?.account?.is_admin)).map(([id, label]) => <button key={id} className={id === tab ? "active" : ""} onClick={() => setTab(id)}>{label}</button>)}
          </div>
          {config?.needs_key && tab !== "settings" && (
            <div className="panel warn">Self-hosted mode: add your own YouTube Data API key to search.{" "}
              <button className="primary" onClick={() => setTab("settings")}>Add key</button></div>
          )}
          {tab === "discover" && <Discover onSelected={() => setTab("sources")} onNeedKey={() => loadConfig()} />}
          {tab === "sources" && <Sources onAnalyzed={() => setTab("segments")} />}
          {tab === "segments" && <Segments onGenerated={() => { loadConfig(); setTab("review"); }} />}
          {tab === "review" && <Review status="generated" />}
          {tab === "published" && <Review status="uploaded" />}
          {tab === "settings" && <Settings config={config} reloadConfig={loadConfig} />}
          {tab === "admin" && config?.account?.is_admin && <Admin />}
        </>
      )}
    </main>
    <Plans />
    <footer className="foot">Clip&apos;d · Attribution is not a license: only reuse what you have rights to.</footer>
    </>
  );
}
