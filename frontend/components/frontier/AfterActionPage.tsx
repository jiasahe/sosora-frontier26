"use client";

import { Download, Printer } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { TopBar } from "@/components/frontier/TopBar";
import { API_BASE, api } from "@/lib/api";
import { ACCESS, FLAG, codeFromUrl, type AfterAction, type Curve } from "@/lib/exercise";

export function AfterActionPage() {
  const [data, setData] = useState<AfterAction | null>(null);
  const [message, setMessage] = useState("Loading the exercise record…");
  const [code, setCode] = useState<string | null>(null);
  useEffect(() => {
    const x = codeFromUrl();
    setCode(x);
    if (!x) { setMessage("No exercise selected."); return; }
    api<AfterAction>(`/api/exercise/${x}/after-action`).then(setData).catch((e) => setMessage(String(e).includes("404") ? "That exercise code was not found." : "Command is not responding."));
  }, []);
  if (!data) return <main className="fx"><TopBar here="/after-action" /><div className="fx-center"><p>{message}</p>{!code ? <Link className="fx-btn is-main" href="/">Start an exercise</Link> : null}</div></main>;
  const { exercise: e, summary: s, comparison } = data;
  const names = Object.fromEntries([...data.unresolved, ...data.confirmed].map((r) => [r.road_id, r.name]));
  const places = (ids: string[]) => `${ids.length} household${ids.length === 1 ? "" : "s"} (${ids.map((i) => data.places[i] ?? i).join(", ")})`;
  const list = (picks: string[]) => picks.length ? picks.map((p) => names[p] ?? p).join(", ") : "none";
  return (
    <main className="fx fx-page">
      <TopBar here="/after-action" code={e.id} />
      <article className="fx-doc fx-report">
        <p className="fx-print-only"><b>SOSora. SIMULATED PREPAREDNESS EXERCISE. Not a record of a real event.</b></p>
        <h1>After-action report</h1>
        <p className="fx-lede">{e.hazard} exercise {e.id}, {e.started} to {e.ended} exercise time. {s.checks_used} of {s.budget} field checks used. {s.live_reports ? `${s.live_reports} of ${s.reports} reports were entered live.` : "All reports were pre-written."}</p>
        <div className="fx-actions fx-no-print">
          <button type="button" className="fx-btn is-main" onClick={() => window.print()}><Printer size={16} aria-hidden />Print or save as PDF</button>
          <a className="fx-btn" href={`${API_BASE}/api/exercise/${e.id}/after-action.md`}><Download size={16} aria-hidden />Download text</a>
          {!e.finished ? <Link className="fx-btn" href={`/command?x=${e.id}`}>Back to the exercise</Link> : null}
        </div>
        {!e.finished ? <p className="fx-note">The exercise is still running. The comparison appears when it ends, because it uses the hidden road states.</p> : null}

        <h2>Where it ended</h2>
        <p>{s.counts.reachable} of {s.households} simulated households are reachable in every plausible case, {s.counts.uncertain} are uncertain and {s.counts.cut_off} have no modelled route. Access uncertainty went from {s.start_bits.toFixed(1)} to {s.bits.toFixed(1)} bits.</p>

        <h2>Unresolved information</h2>
        {data.unresolved.length ? <div className="fx-scroll"><table className="fx-table"><thead><tr><th scope="col">Road</th><th scope="col">Could change access for</th><th scope="col">Evidence</th></tr></thead>
          <tbody>{data.unresolved.map((u) => <tr key={u.road_id}><th scope="row">{u.name}</th><td>{u.households.length ? places(u.households) : "Nobody"}</td><td>{[...u.flags.map((f) => FLAG[f]), u.awaiting_review ? "Finding held for review" : ""].filter(Boolean).join(". ") || "Unverified reports"}</td></tr>)}</tbody></table></div> : <p>Every reported road was confirmed.</p>}

        <h2>Decisions and evidence</h2>
        {data.decisions.length ? <ol className="fx-decisions">{data.decisions.map((d) => (
          <li key={d.id}><p><time>{d.clock}</time> <b>{d.name}: {d.finding}</b> <span>{d.status === "approved" ? "Approved" : d.status === "held" ? "Held, not applied" : "Waiting"}</span></p>
            <p>{d.basis}{d.check ? `. It was ranked ${d.check.rank_when_chosen} of ${d.check.ranked_roads} when chosen` : ""}. Uncertain households {d.before.uncertain} → {d.after.uncertain}, {ACCESS.cut_off.label.toLowerCase()} {d.before.cut_off} → {d.after.cut_off}.</p>
            <p className="fx-small">{d.evidence.map((r) => `${r.id} ${r.observed} ${r.condition}${r.duplicate_of ? " (duplicate)" : r.outcome === "conflicts" ? " (conflicted)" : ""}`).join(" · ")}</p></li>))}</ol> : <p>No findings were decided.</p>}

        <h2>How the choices compare</h2>
        {comparison ? <>
          <p>The same reports, hidden road states and {comparison.budget} checks, replayed under each strategy.</p>
          <div className="fx-scroll"><table className="fx-table"><thead><tr><th scope="col">Strategy</th><th scope="col">Wrong access calls</th><th scope="col">Settled households</th><th scope="col">Bits left</th><th scope="col">Checked</th></tr></thead><tbody>
            <Row label="Your choices" c={comparison.strategies.coordinator.final} picks={list(comparison.strategies.coordinator.picks)} you />
            <Row label="Information value" c={comparison.strategies.value.curve.at(-1)!} picks={list(comparison.strategies.value.picks)} />
            <Row label="First in, first out" c={comparison.strategies.fifo.curve.at(-1)!} picks={list(comparison.strategies.fifo.picks)} />
            <Row label={`Random, average of ${comparison.strategies.random.runs}`} c={comparison.strategies.random.curve.at(-1)!} picks="varies" /></tbody></table></div>
          <p className="fx-note">This exercise was written to teach, so it is an illustration and not evidence. <Link href={`/evaluation?x=${e.id}`}>See the benchmark</Link>, including where this approach does not help.</p>
        </> : <p>Available after the exercise ends.</p>}

        <h2>Infrastructure dependencies</h2>
        <ul className="fx-list">{data.dependencies.sole.map((d) => <li key={d.road_id}><b>{d.name}</b> is the only modelled route for {places(d.households)}.</li>)}
          {data.dependencies.pairs.map((d) => <li key={d.names.join()}><b>{d.names[0]}</b> and <b>{d.names[1]}</b> back each other up for {places(d.households)}.</li>)}</ul>

        <h2>For the next exercise</h2>
        <ul className="fx-list">{data.improvements.map((x) => <li key={x}>{x}</li>)}</ul>
        <h2>Limitations</h2>
        <ul className="fx-list is-small">{data.limitations.map((x) => <li key={x}>{x}</li>)}</ul>
      </article>
    </main>
  );
}

function Row({ label, c, picks, you }: { label: string; c: Curve; picks: string; you?: boolean }) {
  return <tr className={you ? "is-you" : ""}><th scope="row">{label}</th><td>{c.errors.toFixed(you || Number.isInteger(c.errors) ? 0 : 1)}</td><td>{c.settled.toFixed(Number.isInteger(c.settled) ? 0 : 1)}</td><td>{c.bits.toFixed(1)}</td><td>{picks}</td></tr>;
}
