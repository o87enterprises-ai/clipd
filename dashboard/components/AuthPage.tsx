"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { useConfig } from "../lib/useConfig";
import { AuthPanel } from "./Account";

/** Full-page sign in / sign up. Sends the user to the dashboard once signed in. */
export function AuthPage({ mode }: { mode: "login" | "register" }) {
  const router = useRouter();
  const { config, offline, reload } = useConfig();
  // Self-host mode has no accounts, so skip straight to the dashboard.
  useEffect(() => {
    if (config && (config.authenticated || config.mode !== "hosted")) router.replace("/app/");
  }, [config, router]);

  return (
    <main className="authpage">
      <Link className="nav-logo" href="/" aria-label="Clip'd home">{/* eslint-disable-next-line @next/next/no-img-element */}<img className="brand-img" src="/clipd-logo-sm.png" alt="Clip'd" width={283} height={140} /></Link>
      {offline && <p className="err">Can&apos;t reach the server. Try again in a moment.</p>}
      <AuthPanel key={mode} mode={mode} config={config} onAuthed={reload} />
      <p className="meta"><Link href="/">← Back to home</Link></p>
    </main>
  );
}
