"use client";

import { useState } from "react";
import { Account, Config, api, setToken } from "../lib/api";

export function AuthPanel({ config, onAuthed }: { config: Config | null; onAuthed: () => void }) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [promo, setPromo] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); setBusy(true); setErr("");
    try {
      const r = await api<{ token: string }>(`/auth/${mode}`, "POST", mode === "register" ? { email, password, promo } : { email, password });
      setToken(r.token); onAuthed();
    } catch (x) { setErr((x as Error).message); } finally { setBusy(false); }
  };

  return (
    <form className="panel auth" onSubmit={submit}>
      <h3 style={{ marginTop: 0 }}>{mode === "login" ? "Sign in" : "Create your account"}</h3>
      <label>Email</label>
      <input type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
      <label>Password{mode === "register" && " (10+ characters)"}</label>
      <input type="password" autoComplete={mode === "login" ? "current-password" : "new-password"} value={password}
        onChange={(e) => setPassword(e.target.value)} minLength={mode === "register" ? 10 : undefined} required />
      {mode === "register" && <>
        <label>Promo code (optional)</label>
        <input type="text" autoComplete="off" value={promo} onChange={(e) => setPromo(e.target.value)} placeholder="Have a code? Enter it here" />
      </>}
      {err && <p className="err">{err}</p>}
      <div className="actions">
        <button className="primary" disabled={busy}>{busy ? "…" : mode === "login" ? "Sign in" : "Sign up free"}</button>
        {(mode === "register" || config?.signup) && (
          <button type="button" onClick={() => { setMode(mode === "login" ? "register" : "login"); setErr(""); }}>
            {mode === "login" ? "New here? Create an account" : "I have an account"}</button>
        )}
      </div>
      {mode === "register" && <p className="meta">Every paid plan starts with a {config?.trial_days ?? 30}-day free trial.</p>}
    </form>
  );
}

const price = (p: number) => (p === 0 ? "$0" : `$${p.toFixed(2)}/mo`);

export function Billing({ config, account, reloadConfig }: { config: Config; account: Account | null; reloadConfig: () => void }) {
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState("");
  const [code, setCode] = useState("");
  const [promoMsg, setPromoMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const redeem = async (e: React.FormEvent) => {
    e.preventDefault(); setBusy("promo"); setPromoMsg(null);
    try {
      const r = await api<{ label: string }>("/account/promo", "POST", { code });
      setPromoMsg({ ok: true, text: `Done! You now have the complimentary ${r.label} plan.` }); setCode(""); reloadConfig();
    } catch (x) { setPromoMsg({ ok: false, text: (x as Error).message }); } finally { setBusy(""); }
  };
  const go = async (path: string, body?: unknown, key = path) => {
    setBusy(key); setMsg("");
    try { window.location.href = (await api<{ url: string }>(path, "POST", body)).url; }
    catch (e) { setMsg((e as Error).message); setBusy(""); }
  };
  const u = config.usage;
  const sub = account?.status && ["trialing", "active", "past_due"].includes(account.status);

  return (
    <div className="panel">
      {u && <p><strong>{u.label}</strong> · {u.used} of {u.limit} used this {u.per}
        {u.resets && <span className="meta"> · next slot {new Date(u.resets).toLocaleString()}</span>}</p>}
      {account?.comped && <p className="ok">Complimentary plan: no payment needed.</p>}
      {account?.status === "trialing" && account.trial_end &&
        <p className="meta">Free trial ends {new Date(account.trial_end).toLocaleDateString()}, then your card is charged monthly.</p>}
      {account?.status === "past_due" && <p className="err">Your last payment failed. Update your card in Manage billing.</p>}
      <div className="plans">
        {Object.entries(config.plans).map(([id, p]) => (
          <div key={id} className={"plan" + (id === u?.plan ? " cur" : "")}>
            <strong>{p.label}</strong> · {price(p.price)}<br />{p.limit} video{p.limit > 1 ? "s" : ""} / {p.per}
            {id !== "free" && !account?.comped && !sub && (
              <div className="actions">
                <button className="primary" disabled={!config.billing || !!busy} onClick={() => go("/billing/checkout", { plan: id }, id)}>
                  {busy === id ? "…" : `Start ${config.trial_days}-day free trial`}</button>
              </div>
            )}
          </div>
        ))}
      </div>
      {!account?.comped && (
        <form className="actions" onSubmit={redeem} style={{ marginTop: 12 }}>
          <input type="text" autoComplete="off" placeholder="Promo code" value={code} onChange={(e) => setCode(e.target.value)} style={{ maxWidth: 220 }} />
          <button disabled={!!busy || !code.trim()}>{busy === "promo" ? "…" : "Redeem"}</button>
          {promoMsg && <span className={promoMsg.ok ? "ok" : "err"}>{promoMsg.text}</span>}
        </form>
      )}
      <div className="actions">
        {account?.has_billing && !account.comped && <button disabled={!!busy} onClick={() => go("/billing/portal")}>Manage billing</button>}
        {!config.billing && !account?.comped && <span className="meta">Billing isn&apos;t switched on for this server yet.</span>}
        {msg && <span className="err">{msg}</span>}
        <button onClick={reloadConfig}>Refresh</button>
      </div>
    </div>
  );
}
