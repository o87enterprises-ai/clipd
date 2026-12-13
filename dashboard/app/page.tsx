"use client";

import { useCallback, useEffect, useState } from "react";
import { Discover } from "../components/Discover";
import { Hero, Plans } from "../components/Landing";
import { Review } from "../components/Review";
import { Segments } from "../components/Segments";
import { Settings } from "../components/Settings";
import { Sources } from "../components/Sources";
import { Config, api } from "../lib/api";

const TABS = [
  ["discover", "1 · Discover"], ["sources", "2 · My videos"], ["segments", "3 · Segments"],
  ["review", "4 · Review & post"], ["published", "Published"], ["settings", "Settings"],
] as const;
type Tab = (typeof TABS)[number][0];

export default function Page() {
  const [tab, setTab] = useState<Tab>("discover");
  const [config, setConfig] = useState<Config | null>(null);
  const [offline, setOffline] = useState(false);

  const loadConfig = useCallback(async () => {
    try { setConfig(await api<Config>("/config")); setOffline(false); } catch { setOffline(true); }
  }, []);
  useEffect(() => { loadConfig(); }, [loadConfig]);

  return (
    <>
    <Hero go={(id) => setTab(id as Tab)} />
    <main id="app">
      <div className="row" style={{ alignItems: "center" }}>
        <h2 style={{ flex: 1 }}>Workspace</h2>
        {config?.mode === "hosted" && <span className="badge ok">{config.usage.label}: {config.usage.remaining} left</span>}
        {config?.dry_run && <span className="badge bad">dry run: nothing is uploaded</span>}
      </div>
      <div className="tabs">
        {TABS.map(([id, label]) => <button key={id} className={id === tab ? "active" : ""} onClick={() => setTab(id)}>{label}</button>)}
      </div>
      {offline && <p className="err">Can&apos;t reach the API. Is it running?</p>}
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
    </main>
    <Plans />
    <footer className="foot">Clip&apos;d · Attribution is not a license: only reuse what you have rights to.</footer>
    </>
  );
}
