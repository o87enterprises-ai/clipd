import { Logo3D } from "./Logo3D";

const PLANS = [
  { id: "free", label: "Free", price: "$0", quota: "1 video", per: "per month", note: "Try the full flow", popular: false },
  { id: "pro", label: "Pro", price: "$2.99/mo", quota: "2 videos", per: "per week", note: "Steady weekly posting", popular: false },
  { id: "premium", label: "Premium", price: "$7.99/mo", quota: "6 videos", per: "per week", note: "Most popular", popular: true },
  { id: "platinum", label: "Platinum", price: "$14.99/mo", quota: "12 videos", per: "per week", note: "Built for daily posting", popular: false },
];

const FEATURES = [
  ["◎", "Discover", "Search topics, surface channels and videos, preview in-app.", "Explore sources"],
  ["▲", "Viral segments", "Replay heatmap plus AI scoring picks the moments worth clipping.", "See segments"],
  ["◆", "Brand identity", "Your colors, logo and captions on every Short.", "Brand kit"],
  ["♪", "Music and credits", "Blend backing tracks, auto-credit every creator before you post.", "Review and post"],
] as const;

export function Reel({ size = 96 }: { size?: number }) {
  const holes = [0, 60, 120, 180, 240, 300];
  return (
    <svg width={size} height={size} viewBox="0 0 100 100" aria-hidden="true" className="reel">
      <circle cx="50" cy="50" r="46" fill="#ff0033" />
      <circle cx="50" cy="50" r="46" fill="none" stroke="#ff5a73" strokeWidth="2" />
      {holes.map((a) => (
        <circle key={a} cx={(50 + 26 * Math.cos((a * Math.PI) / 180)).toFixed(2)} cy={(50 + 26 * Math.sin((a * Math.PI) / 180)).toFixed(2)} r="9" fill="#0f0f0f" />
      ))}
      <circle cx="50" cy="50" r="9" fill="#0f0f0f" />
      <circle cx="50" cy="50" r="3.5" fill="#ff0033" />
    </svg>
  );
}

export function Hero({ go }: { go: (id: string) => void }) {
  return (
    <>
      <div className="topstrip"><span>TURN LONG VIDEOS INTO SHORTS. CREDIT EVERY CREATOR.</span><span>OPEN SOURCE · BRING YOUR OWN KEY</span></div>
      <nav className="nav">
        <span className="nav-logo"><Reel size={22} /> Clip&apos;d</span>
        <span className="nav-links">
          <a href="#how">How it works</a><a href="#app" onClick={() => go("discover")}>Workspace</a><a href="#plans">Plans</a>
        </span>
      </nav>
      <header className="hero">
        <p className="eyebrow">FIND. CLIP. CREDIT. POST.</p>
        <h1 className="sr-only">Clip&apos;d</h1>
        <Logo3D />
        <div className="hero-foot">
          <div className="cta">
            <a className="btn primary" href="#app" onClick={() => go("discover")}>Start clipping</a>
            <a className="btn" href="#plans">See plans ▸</a>
          </div>
          <p className="tag">Loyalty to the story.<br />Credit to the creator.<br />Reach for the algorithm.</p>
        </div>
      </header>
      <section id="how" className="features">
        {FEATURES.map(([icon, title, body, link]) => (
          <a key={title} className="feat" href="#app">
            <span className="ficon">{icon}</span><b>{title}</b><span>{body}</span><em>{link} →</em>
          </a>
        ))}
      </section>
    </>
  );
}

export function Plans({ onPick, signedIn }: { onPick: (id: string) => void; signedIn: boolean }) {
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
            <a className={"btn" + (p.popular ? " primary" : "")} href="#app" onClick={() => onPick(p.id)}>
              {p.id === "free" ? (signedIn ? "Current free plan" : "Start free") : signedIn ? "Choose " + p.label : "Sign up to start trial"}</a>
          </div>
        ))}
      </div>
    </section>
  );
}
