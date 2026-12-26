import Link from "next/link";
import { Logo3D } from "./Logo3D";
import { SiteNav } from "./SiteNav";

const PLANS = [
  { id: "free", label: "Free", price: "$0", quota: "1 video", per: "per month", note: "Try the full flow", popular: false },
  { id: "pro", label: "Pro", price: "$2.99/mo", quota: "2 videos", per: "per week", note: "Steady weekly posting", popular: false },
  { id: "premium", label: "Premium", price: "$7.99/mo", quota: "6 videos", per: "per week", note: "Most popular", popular: true },
  { id: "platinum", label: "Platinum", price: "$14.99/mo", quota: "12 videos", per: "per week", note: "Built for daily posting", popular: false },
];

const STEPS = [
  ["1", "Discover", "Search a topic, surface channels and videos, preview in-app."],
  ["2", "Pick segments", "Replay heatmap plus AI scoring finds the moments worth clipping."],
  ["3", "Brand & music", "Your colors, logo and captions on every Short, with backing music."],
  ["4", "Credit & post", "Creator credit is added automatically, then post to YouTube Shorts."],
];

export function Hero() {
  return (
    <>
      <div className="topstrip"><span>TURN LONG VIDEOS INTO SHORTS. CREDIT EVERY CREATOR.</span><span>OPEN SOURCE · BRING YOUR OWN KEY</span></div>
      <SiteNav />
      <header className="hero">
        <p className="eyebrow">FIND. CLIP. CREDIT. POST.</p>
        <h1 className="sr-only">Clip&apos;d</h1>
        <Logo3D />
        <p className="lede">Turn long videos into branded YouTube Shorts in minutes. Clip&apos;d finds the most replayed moments, adds captions and music, and credits the creator.</p>
        <div className="hero-foot">
          <div className="cta">
            <Link className="btn primary" href="/signup/">Get started free</Link>
            <Link className="btn" href="/signin/">Sign in</Link>
          </div>
          <p className="tag">Loyalty to the story.<br />Credit to the creator.<br />Reach for the algorithm.</p>
        </div>
        <div className="hero-stats"><span><b>4 steps</b>search to posted</span><span><b>Free</b>to start</span><span><b>Open source</b>self-host anytime</span></div>
      </header>
      <section id="how" className="features">
        {STEPS.map(([n, title, body]) => (
          <div key={title} className="feat">
            <span className="ficon">{n}</span><b>{title}</b><span>{body}</span>
          </div>
        ))}
      </section>
    </>
  );
}

export function Plans() {
  return (
    <section id="plans" className="plans-sec">
      <div className="sec-head"><h2>Choose your plan</h2><span>Every paid plan starts with a 30-day free trial. Self-hosting is always free with your own YouTube key.</span></div>
      <div className="plan-grid">
        {PLANS.map((p) => (
          <div key={p.id} className={"plancard" + (p.popular ? " pop" : "")}>
            {p.popular && <span className="ribbon">MOST POPULAR</span>}
            <h3>{p.label}</h3>
            <div className="price">{p.price}</div>
            <div className="quota">{p.quota}</div>
            <div className="per">{p.per}</div>
            <p>{p.note}</p>
            <Link className={"btn" + (p.popular ? " primary" : "")} href="/signup/">
              {p.id === "free" ? "Start free" : "Start free trial"}</Link>
          </div>
        ))}
      </div>
    </section>
  );
}

const FAQ = [
  ["Do I need a YouTube API key?", "Not on the hosted plans. Self-hosting is free: bring your own YouTube Data API key."],
  ["Do I need an AI key?", "Yes, to analyze videos and use the AI editor. Free options from Groq, Google, OpenRouter and NVIDIA are linked in Settings."],
  ["How does creator credit work?", "Every Short gets the source channel and link added to its description automatically."],
  ["Can I cancel the free trial?", "Yes, anytime from Settings & billing before the 30 days end."],
  ["Who owns the clips?", "Attribution is not a license. Only reuse videos you have the rights to."],
];

export function Faq() {
  return (
    <section id="faq" className="faq">
      <div className="sec-head"><h2>Questions</h2></div>
      {FAQ.map(([q, a]) => <details key={q}><summary>{q}</summary><p>{a}</p></details>)}
    </section>
  );
}

export function CtaBand() {
  return (
    <section className="cta-band">
      <h2>Your next Short is one search away.</h2>
      <p>Create a free account and make your first clip in minutes.</p>
      <div className="cta">
        <Link className="btn primary" href="/signup/">Create free account</Link>
        <Link className="btn" href="/signin/">Sign in</Link>
      </div>
    </section>
  );
}

export function Footer() {
  return <footer className="foot">Clip&apos;d · Attribution is not a license: only reuse what you have rights to.</footer>;
}

