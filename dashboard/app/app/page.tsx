"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useApp } from "../../components/AppShell";
import { Clip, Source, api } from "../../lib/api";

export default function Overview() {
  const { config } = useApp();
  const [sources, setSources] = useState<Source[]>([]);
  const [ready, setReady] = useState<Clip[]>([]);
  const [done, setDone] = useState<Clip[]>([]);
  useEffect(() => {
    api<Source[]>("/sources").then(setSources).catch(() => {});
    api<Clip[]>("/clips/?status=generated").then(setReady).catch(() => {});
    api<Clip[]>("/clips/?status=uploaded").then(setDone).catch(() => {});
  }, []);
  const analyzed = sources.filter((s) => s.status === "analyzed").length;
  const steps = [
    { href: "/app/discover/", n: "1", t: "Discover", d: "Search a topic and pick videos.", c: `${sources.length} picked` },
    { href: "/app/videos/", n: "2", t: "My videos", d: "Analyze picks for replay peaks.", c: `${analyzed} analyzed` },
    { href: "/app/segments/", n: "3", t: "Segments", d: "Choose moments, generate Shorts.", c: `${sources.reduce((a, s) => a + s.clip_count, 0)} clips` },
    { href: "/app/review/", n: "4", t: "Review & post", d: "Approve, credit, publish.", c: `${ready.length} ready` },
  ];
  return (
    <>
      <div className="stats">
        <div className="panel"><div className="meta">Plan</div><b className="big">{config.account ? config.plans[config.account.plan]?.label ?? config.account.plan : "Self-hosted"}</b></div>
        <div className="panel"><div className="meta">{config.usage?.label ?? "Usage"}</div><b className="big">{config.usage && config.usage.limit !== null ? `${config.usage.used} / ${config.usage.limit}` : "Unlimited"}</b></div>
        <div className="panel"><div className="meta">Ready to post</div><b className="big">{ready.length}</b></div>
        <div className="panel"><div className="meta">Published</div><b className="big">{done.length}</b></div>
      </div>
      <h3>Your workflow</h3>
      <div className="plan-grid">
        {steps.map((s) => (
          <Link key={s.href} href={s.href} className="plancard steplink">
            <span className="ficon">{s.n}</span><h3>{s.t}</h3><p>{s.d}</p><div className="meta" style={{ marginTop: 10 }}>{s.c}</div>
          </Link>
        ))}
      </div>
      <div className="actions"><Link className="btn primary" href="/app/discover/">Start a new Short</Link></div>
    </>
  );
}
