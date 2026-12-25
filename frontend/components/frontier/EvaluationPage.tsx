"use client";

import { useEffect, useState } from "react";
import { SERIES, StrategyChart } from "@/components/frontier/StrategyChart";
import { TopBar } from "@/components/frontier/TopBar";
import { api } from "@/lib/api";
import type { Evaluation, Versus } from "@/lib/exercise";

const ORDER = ["concentrated", "concentrated_bad", "chokepoints", "bad_checks", "bad_reports", "bridges", "ordinary"];

export function EvaluationPage() {
  const [data, setData] = useState<Evaluation | null>(null);
  const [failed, setFailed] = useState(false);
  const [cell, setCell] = useState("concentrated");
  useEffect(() => { api<Evaluation>("/api/evaluation").then(setData).catch(() => setFailed(true)); }, []);
  if (!data) return <main className="fx"><TopBar here="/evaluation" /><p className="fx-center">{failed ? "Command is not responding, so the published results cannot be shown." : "Loading results…"}</p></main>;
  const c = data.cells[cell], d = data.design;
  return (
    <main className="fx fx-page">
      <TopBar here="/evaluation" />
      <article className="fx-doc">
        <h1>Does ranking by information value help?</h1>
        <p className="fx-lede">Three strategies get the same reports and the same {d.budget} field checks. We then count wrong access calls: households whose best current answer, reachable or not, disagrees with the hidden road states.</p>
        <div className="fx-eval">
          <div className="fx-cells" role="group" aria-label="Test conditions">{ORDER.filter((k) => data.cells[k]).map((k) => {
            const v = data.cells[k];
            return <button key={k} type="button" aria-pressed={cell === k} onClick={() => setCell(k)}><b>{v.label}</b><span>{v.added_after_first_run ? "Added after the first run" : "Original design"}</span></button>;
          })}</div>
          <div>
            <p>{c.about} {c.scenarios} synthetic scenarios, {d.households} households each.</p>
            <StrategyChart curves={c.curves} label={`Average wrong access calls out of ${d.households} households`} />
            <div className="fx-scroll"><table className="fx-table"><thead><tr><th scope="col">After {d.budget} checks</th><th scope="col">Wrong calls</th><th scope="col">Settled households</th><th scope="col">Bits left</th></tr></thead>
              <tbody>{SERIES.map((s) => { const f = c.curves[s.key][d.budget]; return <tr key={s.key}><th scope="row">{s.label}</th><td>{f.errors.toFixed(2)}</td><td>{f.settled.toFixed(1)}</td><td>{f.bits.toFixed(2)}</td></tr>; })}</tbody></table></div>
            <h2>Scenario by scenario</h2>
            <Tally name="first in, first out" v={c.versus.fifo} />
            <Tally name="random (average of 20 draws)" v={c.versus.random} />
            {c.losses_to_fifo.length ? <p className="fx-small">Seeds where first in, first out made fewer mistakes: {c.losses_to_fifo.join(", ")}.</p> : <p className="fx-small">First in, first out never made fewer mistakes under this condition.</p>}
          </div>
        </div>
        <h2>What this shows, and what it does not</h2>
        <ul className="fx-list">
          <li><b>Most of the time it makes no difference.</b> When few unknown roads matter, any order works. Ties are the most common result in {ORDER.filter((k) => data.cells[k] && data.cells[k].versus.fifo.tie > data.cells[k].scenarios / 2).length} of {Object.keys(data.cells).length} conditions.</li>
          <li><b>It helps when damage is concentrated</b> and there are more important unknowns than checks.</li>
          <li><b>It depends on accurate checks.</b> With 15% of checks wrong, it still wins on average but loses to first in, first out in {data.cells.concentrated_bad.versus.fifo.loss} of {data.cells.concentrated_bad.scenarios} concentrated scenarios.</li>
          <li>Two conditions were added after the first run, because the original ones left almost nothing for any strategy to get wrong. The original results are unchanged and shown here.</li>
          <li>“Bits left” is what our method optimizes, so doing well there is expected and is not evidence of usefulness.</li>
          <li>Everything is synthetic, on one real road map. Nothing here measures performance in a real disaster.</li>
        </ul>
        <h2>Reproduce it</h2>
        <pre><code>cd backend && .venv/bin/{data.command}</code></pre>
        <p className="fx-small">Generated {data.generated_at.slice(0, 10)} UTC. Each road is blocked with probability {d.p_blocked}; each report is right {d.report_accuracy * 100}% of the time unless stated. Seeds 0 to {d.scenarios_per_family - 1}, none discarded. The full method is in docs/frontier/METHODOLOGY.md.</p>
      </article>
    </main>
  );
}

function Tally({ name, v }: { name: string; v: Versus }) {
  const parts = [["win", v.win, "Fewer mistakes"], ["tie", v.tie, "Same"], ["loss", v.loss, "More mistakes"]] as const;
  const clear = v.ci95[0] > 0;
  return (
    <div className="fx-tally"><p>Information value against {name}</p>
      <div className="fx-tally-bar" aria-hidden>{parts.map(([k, n]) => n ? <i key={k} className={k} style={{ flexGrow: n }} /> : null)}</div>
      <ul>{parts.map(([k, n, label]) => <li key={k}><i className={`swatch ${k}`} aria-hidden />{label} <b>{n}</b></li>)}</ul>
      <p className="fx-small">{Math.abs(v.mean_difference).toFixed(2)} {v.mean_difference >= 0 ? "fewer" : "more"} wrong calls on average (95% interval {v.ci95[0].toFixed(2)} to {v.ci95[1].toFixed(2)}{clear ? "" : ", so a zero difference is not ruled out"}).</p></div>
  );
}
