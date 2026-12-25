"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { Config, setToken } from "../lib/api";
import { useConfig } from "../lib/useConfig";

type Ctx = { config: Config; reload: () => void; notice: string };
const AppCtx = createContext<Ctx | null>(null);
export const useApp = () => useContext(AppCtx)!;

const NAV = [
  { href: "/app/", label: "Overview", icon: "◧", group: "Home" },
  { href: "/app/discover/", label: "Discover", icon: "⌕", group: "Workflow" },
  { href: "/app/videos/", label: "My videos", icon: "▶", group: "Workflow" },
  { href: "/app/segments/", label: "Segments", icon: "✂", group: "Workflow" },
  { href: "/app/reels/", label: "Reels", icon: "▣", group: "Workflow" },
  { href: "/app/review/", label: "Review & post", icon: "✓", group: "Workflow" },
  { href: "/app/published/", label: "Published", icon: "★", group: "Workflow" },
  { href: "/app/settings/", label: "Settings & billing", icon: "⚙", group: "Account" },
];

/** Sidebar + topbar for every /app route. Redirects to sign-in when hosted and signed out. */
export function AppShell({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const path = usePathname();
  const { config, offline, reload } = useConfig();
  const [open, setOpen] = useState(false);
  const [notice, setNotice] = useState("");

  const hosted = config?.mode === "hosted";
  const locked = hosted && !config?.authenticated;
  useEffect(() => { if (config && locked) router.replace("/signin/"); }, [config, locked, router]);
  useEffect(() => setOpen(false), [path]);

  // Stripe returns to /app/?billing=...; the webhook can land a moment later.
  useEffect(() => {
    const b = new URLSearchParams(window.location.search).get("billing");
    if (!b) return;
    setNotice(b === "success" ? "Thanks! Your free trial is starting; your plan updates in a few seconds." : "Checkout cancelled.");
    router.replace("/app/settings/");
  }, [router]);
  useEffect(() => {
    if (!notice.startsWith("Thanks")) return;
    const t = [2000, 5000, 10000].map((ms) => setTimeout(reload, ms));
    return () => t.forEach(clearTimeout);
  }, [notice, reload]);

  const signOut = useCallback(() => { setToken(null); router.push("/"); }, [router]);

  if (!config || locked) return <main>{offline ? <p className="err">Can&apos;t reach the API. Is it running?</p> : <p className="meta">Loading…</p>}</main>;

  const items = [...NAV, ...(hosted && config.account?.is_admin ? [{ href: "/app/admin/", label: "Admin", icon: "☰", group: "Account" }] : [])];
  const groups = ["Home", "Workflow", "Account"];
  const here = items.find((i) => i.href === path || i.href === path + "/");

  return (
    <AppCtx.Provider value={{ config, reload, notice }}>
      <div className="shell">
        <aside className={"side" + (open ? " open" : "")}>
          <Link className="side-logo" href="/">{/* eslint-disable-next-line @next/next/no-img-element */}<img src="/clipd-logo-sm.png" alt="Clip'd" width={283} height={140} /></Link>
          {groups.map((g) => (
            <div key={g}>
              <div className="drawerlbl">{g}</div>
              {items.filter((i) => i.group === g).map((i) => (
                <Link key={i.href} href={i.href} className={"sidelink" + (here?.href === i.href ? " on" : "")}><span>{i.icon}</span>{i.label}</Link>
              ))}
            </div>
          ))}
          <div className="side-foot">
            {config.usage && config.usage.limit !== null && <span className="badge ok">{config.usage.remaining} {config.usage.label ?? "videos"} left</span>}
            <span className="meta">{config.account?.email ?? "Self-hosted"}</span>
            {hosted && <button onClick={signOut}>Sign out</button>}
          </div>
        </aside>
        {open && <div className="scrim" onClick={() => setOpen(false)} />}
        <div className="shell-main">
          <header className="shell-top">
            <button className="navbtn side-toggle" onClick={() => setOpen(true)} aria-label="Open menu">☰</button>
            <button className="navbtn" onClick={() => (window.history.length > 1 ? router.back() : router.push("/app/"))} aria-label="Back">← Back</button>
            <h2>{here?.label ?? "Dashboard"}</h2>
            <span style={{ flex: 1 }} />
            {config.dry_run && <span className="badge bad">dry run: nothing is uploaded</span>}
            <Link className="btn sm" href="/">Home</Link>
          </header>
          <main id="app">
            {offline && <p className="err">Can&apos;t reach the API. Is it running?</p>}
            {notice && <div className="panel ok">{notice}</div>}
            {config.needs_key && here?.href !== "/app/settings/" && (
              <div className="panel warn">Self-hosted mode: add your own YouTube Data API key to search.{" "}
                <Link className="btn primary sm" href="/app/settings/">Add key</Link></div>
            )}
            {children}
          </main>
        </div>
      </div>
    </AppCtx.Provider>
  );
}

