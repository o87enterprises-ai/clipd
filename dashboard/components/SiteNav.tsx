"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { getToken } from "../lib/api";

/** Public-site nav: Sign in / Sign up, or Open dashboard when a session exists. */
export function SiteNav() {
  const [authed, setAuthed] = useState(false);
  useEffect(() => { setAuthed(!!getToken()); }, []);
  return (
    <nav className="nav">
      <Link className="nav-logo" href="/" aria-label="Clip'd home">{/* eslint-disable-next-line @next/next/no-img-element */}<img className="brand-img" src="/clipd-logo-sm.png" alt="Clip'd" width={283} height={140} /></Link>
      <span className="nav-links">
        <a href="/#how">How it works</a><a href="/#plans">Plans</a>
        {authed ? <Link className="btn primary sm" href="/app/">Open dashboard</Link> : <>
          <Link href="/signin/">Sign in</Link>
          <Link className="btn primary sm" href="/signup/">Sign up</Link>
        </>}
      </span>
    </nav>
  );
}
