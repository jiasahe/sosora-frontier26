"use client";

import { useRef, useState } from "react";
import type { Curve, StrategyKey } from "@/lib/exercise";

export const SERIES: { key: StrategyKey; label: string; color: string; dash?: string }[] = [
  { key: "value", label: "Information value", color: "var(--s-value)" },
  { key: "fifo", label: "First in, first out", color: "var(--s-fifo)", dash: "7 4" },
  { key: "random", label: "Random", color: "var(--s-random)", dash: "2 4" },
];
const W = 640, H = 270, L = 40, R = 16, T = 14, B = 40;

/** Wrong access calls after each check. One axis, zero baseline, crosshair with all three values. */
export function StrategyChart({ curves, label }: { curves: Record<StrategyKey, Curve[]>; label: string }) {
  const [at, setAt] = useState<number | null>(null);
  const svg = useRef<SVGSVGElement>(null);
  const n = curves.value.length;
  const peak = Math.max(...SERIES.flatMap((s) => curves[s.key].map((c) => c.errors)), 0.1);
  const step = [0.1, 0.2, 0.25, 0.5, 1, 2, 5, 10].find((s) => peak / s <= 5) ?? 20;
  const max = Math.ceil(peak / step) * step;
  const x = (i: number) => L + (i * (W - L - R)) / (n - 1), y = (v: number) => T + (1 - v / max) * (H - T - B);
  const ticks = Array.from({ length: Math.round(max / step) + 1 }, (_, i) => i * step);
  const move = (clientX: number) => { const box = svg.current!.getBoundingClientRect(); setAt(Math.max(0, Math.min(n - 1, Math.round((((clientX - box.left) / box.width) * W - L) / ((W - L - R) / (n - 1)))))); };
  return (
    <figure className="fx-chart">
      <figcaption>{label}</figcaption>
      <ul className="fx-legend">{SERIES.map((s) => <li key={s.key}><svg width="26" height="8" aria-hidden><line x1="1" x2="25" y1="4" y2="4" stroke={s.color} strokeWidth="2.5" strokeDasharray={s.dash} /></svg>{s.label}{at !== null ? <b>{curves[s.key][at].errors.toFixed(2)}</b> : null}</li>)}
        {at !== null ? <li className="when">after {at} check{at === 1 ? "" : "s"}</li> : null}</ul>
      <svg ref={svg} viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${label}. ${SERIES.map((s) => `${s.label}: ${curves[s.key].map((c) => c.errors.toFixed(2)).join(", ")}`).join(". ")}`}
        onPointerMove={(e) => move(e.clientX)} onPointerLeave={() => setAt(null)}>
        {ticks.map((t) => <g key={t}><line x1={L} x2={W - R} y1={y(t)} y2={y(t)} className="grid" /><text x={L - 8} y={y(t) + 4} textAnchor="end">{step < 1 ? t.toFixed(step === 0.25 ? 2 : 1) : t}</text></g>)}
        {curves.value.map((_, i) => <text key={i} x={x(i)} y={H - 20} textAnchor="middle">{i}</text>)}
        <text x={(L + W - R) / 2} y={H - 3} textAnchor="middle">Field checks used</text>
        {at !== null ? <line x1={x(at)} x2={x(at)} y1={T} y2={H - B} className="cross" /> : null}
        {[...SERIES].reverse().map((s) => <g key={s.key}><polyline fill="none" stroke={s.color} strokeWidth="2.5" strokeLinejoin="round" strokeDasharray={s.dash} points={curves[s.key].map((c, i) => `${x(i)},${y(c.errors)}`).join(" ")} />
          {curves[s.key].map((c, i) => i === n - 1 || i === at ? <circle key={i} cx={x(i)} cy={y(c.errors)} r="4.5" fill={s.color} className="dot" /> : null)}</g>)}
      </svg>
    </figure>
  );
}
