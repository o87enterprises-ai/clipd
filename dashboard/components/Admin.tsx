"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "../lib/api";

type Metrics = {
  generated_at: string; accounts: number;
  by_plan: Record<string, { accounts: number; paying: number; trialing: number; comped: number }>;
  income: { mrr_gross: number; stripe_fees_est: number; mrr_net: number; pending_after_trials: number; openai_cost_month: number; left_after_openai: number };
  compute: { used_seconds: number; budget_seconds: number; reserved_seconds: number; queued: number; running: number;
    queued_by_tier: Record<string, number>; jobs_this_month: number; failed_this_month: number; top_accounts: { email: string | null; seconds: number }[] };
  youtube: { units_24h: number; budget: number; searches_24h: number };
};

const usd = (n: number) => `$${n.toFixed(2)}`;

function Meter({ label, value, max, note }: { label: string; value: number; max: number; note: string }) {
  const pct = Math.min(100, max ? (value / max) * 100 : 0);
  const tone = pct >= 90 ? "bad" : pct >= 70 ? "warn" : "ok";
  return (
    <div className="panel inner">
      <div className="row" style={{ alignItems: "center" }}>
        <b style={{ flex: 1 }}>{label}</b><span className={`badge ${tone === "bad" ? "bad" : "ok"}`}>{pct.toFixed(0)}%</span>
      </div>
      <div className="meter"><div className={`fill ${tone}`} style={{ width: `${pct}%` }} /></div>
      <div className="meta">{note}</div>
    </div>
  );
}

export function Admin() {
  const [m, setM] = useState<Metrics | null>(null);
  const [err, setErr] = useState("");
  const load = useCallback(async () => {
    try { setM(await api<Metrics>("/admin/metrics")); setErr(""); } catch (e) { setErr((e as Error).message); }
  }, []);
  useEffect(() => { load(); const t = setInterval(load, 15000); return () => clearInterval(t); }, [load]);

  if (err) return <p className="err">{err}</p>;
  if (!m) return <p className="meta">Loading…</p>;
  const c = m.compute, i = m.income;
  const hrs = (s: number) => `${(s / 3600).toFixed(1)} h`;
  return (
    <>
      <p className="meta">Live usage against your free-tier limits, and estimated income. Refreshes every 15 seconds.</p>
      <div className="grid3">
        <Meter label="Server time this month" value={c.used_seconds} max={c.budget_seconds}
          note={`${hrs(c.used_seconds)} of ${hrs(c.budget_seconds)} allowed (Cloud Run free tier, with a safety margin). New jobs stop at 100%.`} />
        <Meter label="YouTube quota, last 24 h" value={m.youtube.units_24h} max={m.youtube.budget}
          note={`${m.youtube.units_24h} of ${m.youtube.budget} units · ${m.youtube.searches_24h} fresh searches (cached repeats cost 0).`} />
        <Meter label="Queue" value={c.queued + c.running} max={Math.max(10, c.queued + c.running)}
          note={`${c.running} running · ${c.queued} waiting (free ${c.queued_by_tier.free ?? 0}, pro ${c.queued_by_tier.pro ?? 0}, premium ${c.queued_by_tier.premium ?? 0}, platinum ${c.queued_by_tier.platinum ?? 0})`} />
      </div>

      <h3>Income (estimate)</h3>
      <div className="panel">
        <table className="tbl"><tbody>
          <tr><td>Monthly recurring (paying subscribers)</td><td>{usd(i.mrr_gross)}</td></tr>
          <tr><td>Stripe fees (2.9% + $0.30 each)</td><td>−{usd(i.stripe_fees_est)}</td></tr>
          <tr><td>OpenAI transcription this month</td><td>−{usd(i.openai_cost_month)}</td></tr>
          <tr><td><b>Left to run the project</b></td><td><b>{usd(i.left_after_openai)}</b></td></tr>
          <tr><td className="meta">Coming after free trials end</td><td className="meta">+{usd(i.pending_after_trials)}</td></tr>
        </tbody></table>
        <p className="meta">Hosting is $0 inside the free tiers. Keep a small reserve for the YouTube API audit, domain and the OpenAI bill.</p>
      </div>

      <h3>Accounts ({m.accounts})</h3>
      <div className="panel">
        <table className="tbl"><thead><tr><th>Plan</th><th>Accounts</th><th>Paying</th><th>Trialing</th><th>Comped</th></tr></thead><tbody>
          {Object.entries(m.by_plan).map(([p, r]) => <tr key={p}><td>{p}</td><td>{r.accounts}</td><td>{r.paying}</td><td>{r.trialing}</td><td>{r.comped}</td></tr>)}
        </tbody></table>
      </div>

      <h3>Heaviest users this month</h3>
      <div className="panel">
        {c.top_accounts.length === 0 ? <p className="meta">No jobs yet.</p> : (
          <table className="tbl"><tbody>
            {c.top_accounts.map((a, k) => <tr key={k}><td>{a.email ?? "unknown"}</td><td>{hrs(a.seconds)}</td></tr>)}
          </tbody></table>
        )}
        <p className="meta">{c.jobs_this_month} jobs this month, {c.failed_this_month} failed.</p>
      </div>
    </>
  );
}
