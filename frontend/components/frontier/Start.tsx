"use client";

import { ArrowRight } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { createExercise, type LocalText } from "@/lib/exercise";

type Sample = { name: string; reports: number; households: number };
type Hazards = { hazards: { id: string; label: LocalText; exercise: string }[]; not_predicted: string; example: { loudest: Sample; most_informative: Sample } };

export function Start() {
  const router = useRouter();
  const [data, setData] = useState<Hazards | null>(null);
  const [hazard, setHazard] = useState("flood");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [code, setCode] = useState("");
  const [waking, setWaking] = useState(false);
  useEffect(() => {       // a free server sleeps when idle, so keep asking until it answers
    let stop = false, timer: ReturnType<typeof setTimeout>;
    const slow = setTimeout(() => setWaking(true), 2500);
    const load = () => api<Hazards>("/api/hazards").then((d) => { if (!stop) { clearTimeout(slow); setWaking(false); setData(d); } })
      .catch(() => { if (!stop) { setWaking(true); timer = setTimeout(load, 4000); } });
    void load();
    return () => { stop = true; clearTimeout(slow); clearTimeout(timer); };
  }, []);
  const start = async (page: "command" | "community") => {
    setBusy(true);
    setError(null);
    try { router.push(`/${page}?x=${(await createExercise(hazard)).id}`); }
    catch { setError("The exercise could not start. Command may be waking up; try again in a minute."); setBusy(false); }
  };
  const chosen = data?.hazards.find((h) => h.id === hazard);
  const rows = data ? [data.example.loudest, data.example.most_informative] : [];
  return (
    <main className="fx fx-start">
      <header className="fx-top"><span className="fx-brand">SOS<span>ora</span></span><nav aria-label="SOSora"><Link href="/evaluation">Evaluation</Link><Link href="/radio">Radio desk</Link></nav><div className="fx-top-end"><span className="fx-tag">Simulated exercise</span></div></header>
      <div className="fx-hero">
        <section>
          <h1>In a disaster, the most reported road is not always the one to check.</h1>
          <p className="fx-lede">SOSora finds the unknown that matters most: the one road whose answer would settle who can still be reached. Try it. You have four field checks and nine uncertain roads.</p>
          <fieldset className="fx-hazards"><legend>Incident type</legend><div>{(data?.hazards ?? [{ id: "flood", label: { en: "Flood", es: "" }, exercise: "full" }]).map((h) => <button key={h.id} type="button" aria-pressed={hazard === h.id} onClick={() => setHazard(h.id)}>{h.label.en}</button>)}</div>
            <p>{chosen && chosen.exercise !== "full" ? `${chosen.label.en} preset: same roads and engine as the flood exercise, with its own wording and staleness limit.` : "The complete, primary exercise."}</p></fieldset>
          <button type="button" className="fx-btn is-main is-big" disabled={busy || !data} onClick={() => void start("command")}>{busy ? "Preparing the road network…" : data || !waking ? "Start the exercise" : "Waking the server…"}<ArrowRight size={19} aria-hidden /></button>
          <button type="button" className="fx-btn is-big fx-second" disabled={busy || !data} onClick={() => void start("community")}>Try it as a resident</button>
          {waking && !data ? <p className="fx-wake" role="status">The free demo server sleeps when nobody is using it. Waking it can take about a minute. This page will continue by itself.</p> : null}
          {error ? <p className="fx-error" role="alert">{error}</p> : null}
          <form className="fx-join" onSubmit={(e) => { e.preventDefault(); if (code.length === 6) router.push(`/community?x=${code}`); }}>
            <label htmlFor="code">Have an exercise code?</label><input id="code" value={code} maxLength={6} placeholder="Code" autoComplete="off" onChange={(e) => setCode(e.target.value.toUpperCase().replace(/[^0-9A-Z]/g, ""))} /><button className="fx-btn" type="submit" disabled={code.length !== 6}>Join</button></form>
        </section>
        <section className="fx-example" aria-label="Example from the opening exercise">
          {rows.length ? <><table><thead><tr><th scope="col">At 08:00</th><th scope="col">Reports</th><th scope="col">Households the answer could affect</th></tr></thead>
            <tbody>{rows.map((r, i) => <tr key={r.name} className={i ? "is-pick" : ""}><th scope="row">{r.name}</th><td><Dots n={r.reports} /><b>{r.reports}</b></td><td><Dots n={r.households} home /><b>{r.households}</b></td></tr>)}</tbody></table>
            <p>Calculated from the real road map around Swannanoa, North Carolina. Households and reports are simulated.</p></> : null}
        </section>
      </div>
      <footer className="fx-start-foot"><p>Decision support for practice. SOSora does not contact 911, dispatch anyone, or say a road is safe. {data?.not_predicted}</p></footer>
    </main>
  );
}
const Dots = ({ n, home }: { n: number; home?: boolean }) => <span className={`fx-dots ${home ? "is-home" : ""}`} aria-hidden>{Array.from({ length: n }, (_, i) => <i key={i} />)}</span>;
