"use client";

import { useEffect, useState } from "react";

export type NavItem = { id: string; label: string };

/** Sticky top bar: Back button, brand, and an account hamburger drawer (navigation, settings, sign out). */
export function NavBar({ email, isAdmin, items, current, canBack, onBack, onGo, onSignOut }: {
  email?: string; isAdmin?: boolean; items: NavItem[]; current: string;
  canBack: boolean; onBack: () => void; onGo: (id: string) => void; onSignOut: () => void;
}) {
  const [open, setOpen] = useState(false);
  useEffect(() => {
    if (!open) return;
    const k = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [open]);

  const jump = (hash: string) => { setOpen(false); window.location.hash = hash; };
  const pick = (id: string) => { setOpen(false); onGo(id); window.location.hash = "app"; };

  return (
    <>
      <header className="topbar">
        <button className="navbtn" onClick={onBack} disabled={!canBack} aria-label="Back">← Back</button>
        <a className="navbrand" href="#top" aria-label="Clip'd home">{/* eslint-disable-next-line @next/next/no-img-element */}<img src="/clipd-logo-sm.png" alt="Clip'd" width={283} height={140} /></a>
        <span style={{ flex: 1 }} />
        {email && <span className="navwho">{email}</span>}
        <button className="navbtn burger" onClick={() => setOpen(true)} aria-label="Open account menu" aria-expanded={open}>☰</button>
      </header>
      {open && <div className="scrim" onClick={() => setOpen(false)} />}
      <aside className={`drawer${open ? " open" : ""}`} aria-hidden={!open}>
        <div className="drawerhead">
          <div>
            <strong>{email || "Not signed in"}</strong>
            {isAdmin && <span className="badge ok">admin</span>}
          </div>
          <button onClick={() => setOpen(false)} aria-label="Close menu">✕</button>
        </div>
        {email ? <>
          <div className="drawerlbl">Workspace</div>
          {items.map((i) => <button key={i.id} className={`drawerlink${i.id === current ? " on" : ""}`} onClick={() => pick(i.id)}>{i.label}</button>)}
          <div className="drawerlbl">Account</div>
          <button className="drawerlink" onClick={() => pick("settings")}>Settings &amp; billing</button>
          <button className="drawerlink" onClick={() => jump("plans")}>Plans &amp; pricing</button>
        </> : <>
          <button className="drawerlink" onClick={() => pick("discover")}>Sign in</button>
          <button className="drawerlink" onClick={() => jump("plans")}>Plans &amp; pricing</button>
        </>}
        <button className="drawerlink" onClick={() => jump("how")}>How it works</button>
        {email && <button className="drawerlink out" onClick={() => { setOpen(false); onSignOut(); }}>Sign out</button>}
      </aside>
    </>
  );
}
