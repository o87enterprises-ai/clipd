"use client";

import { useEffect, useRef } from "react";

// Pointer-driven 3D tilt: swap /clipd-logo.jpg for a transparent PNG later and drop the .plate styles.
export function Logo3D() {
  const stage = useRef<HTMLDivElement>(null);
  const card = useRef<HTMLDivElement>(null);
  const raf = useRef(0);

  useEffect(() => {
    const el = stage.current, c = card.current;
    if (!el || !c) return;
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let tx = 0, ty = 0, cx = 0, cy = 0, hover = false, t0 = performance.now();

    const move = (e: PointerEvent) => {
      const r = el.getBoundingClientRect();
      tx = ((e.clientX - r.left) / r.width - 0.5) * 2;
      ty = ((e.clientY - r.top) / r.height - 0.5) * 2;
      hover = true;
    };
    const leave = () => { hover = false; tx = 0; ty = 0; };
    const tick = (now: number) => {
      const idle = hover || still ? 0 : 1;
      const t = (now - t0) / 1000;
      const gx = hover ? tx : Math.sin(t * 0.6) * 0.45 * idle;
      const gy = hover ? ty : Math.cos(t * 0.5) * 0.3 * idle;
      cx += (gx - cx) * 0.08; cy += (gy - cy) * 0.08;
      c.style.setProperty("--ry", `${(cx * 16).toFixed(2)}deg`);
      c.style.setProperty("--rx", `${(-cy * 12).toFixed(2)}deg`);
      c.style.setProperty("--gx", `${((cx + 1) * 50).toFixed(1)}%`);
      c.style.setProperty("--gy", `${((cy + 1) * 50).toFixed(1)}%`);
      c.style.setProperty("--px", `${(cx * 14).toFixed(1)}px`);
      c.style.setProperty("--py", `${(cy * 10).toFixed(1)}px`);
      raf.current = requestAnimationFrame(tick);
    };
    el.addEventListener("pointermove", move);
    el.addEventListener("pointerleave", leave);
    raf.current = requestAnimationFrame(tick);
    return () => { cancelAnimationFrame(raf.current); el.removeEventListener("pointermove", move); el.removeEventListener("pointerleave", leave); };
  }, []);

  return (
    <div ref={stage} className="logo3d" role="img" aria-label="Clip'd logo">
      <div ref={card} className="l3-card">
        <div className="plate" />
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img className="l3-img" src="/clipd-logo.jpg" alt="" draggable={false} width={1000} height={667} />
        <div className="l3-glare" />
      </div>
    </div>
  );
}
