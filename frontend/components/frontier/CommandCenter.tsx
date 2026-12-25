"use client";

import { Check, CheckCheck, ChevronDown, Flag, Link2, RotateCcw, Search, Smartphone, Undo2 } from "lucide-react";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { AccessMap } from "@/components/frontier/AccessMap";
import { TopBar } from "@/components/frontier/TopBar";
import { useExercise } from "@/hooks/useExercise";
import { API_BASE } from "@/lib/api";
import { ACCESS, FLAG, countStatuses, createExercise, nextStep, previewStatuses, whyItMatters, type Access, type Assessment, type Counts, type ExerciseState, type Preview, type Road, type RoadReport } from "@/lib/exercise";

const ORDER: Access[] = ["reachable", "uncertain", "cut_off"];
type Side = "reports" | "phone" | "log";

export function CommandCenter() {
  const { state, error, busy, live, act, retry } = useExercise();
  const [restarting, setRestarting] = useState(false);
  const [roadId, setRoadId] = useState<string | null>(null);
  const [preview, setPreview] = useState<Preview>("now");
  const [home, setHome] = useState<string | null>(null);
  const [side, setSide] = useState<Side>("reports");

  const pending = state?.assessments.find((a) => a.status === "pending") ?? null;
  const pendingId = pending?.id;
  // A waiting finding takes over the map: show exactly what approving it would change.
  useEffect(() => {
    if (pending) { setRoadId(pending.road_id); setPreview(pending.finding); setHome(null); }
    else { setRoadId(null); setPreview("now"); }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pendingId]);

  const road = state?.roads.find((r) => r.id === roadId) ?? null;
  const statuses = useMemo(() => state ? previewStatuses(state, road, road?.status === "unresolved" ? preview : "now") : {}, [state, road, preview]);
  if (!state) {
    return <main className="fx fx-center"><p>{error ?? "Loading the road network…"}</p>{error ? <button type="button" className="fx-btn" onClick={() => void retry()}>Try again</button> : null}</main>;
  }
  const name = (id: string) => state.roads.find((r) => r.id === id)?.name ?? id;
  const select = (id: string | null) => { setHome(null); setPreview("now"); setRoadId(id); };
  const step = nextStep(state);
  const restart = async () => {
    if (!state.finished && state.checks_used && !window.confirm("Start over with a new exercise? This one stays open at its own link.")) return;
    setRestarting(true);
    try { window.location.assign(`/command?x=${(await createExercise(state.hazard.id)).id}`); } catch { setRestarting(false); }
  };
  const done = state.checks_used >= state.budget || state.finished;

  return (
    <main className="fx fx-command">
      <TopBar here="/command" code={state.id}><span className="fx-clock" title="Exercise clock"><b>{state.clock}</b> {state.hazard.label.en} exercise</span></TopBar>
      <div className="fx-step" data-tone={step.tone} role="status">
        <p>{step.text}</p>
        <span className="fx-checks" aria-label={`${state.budget - state.checks_used} of ${state.budget} field checks left`}>
          {Array.from({ length: state.budget }, (_, i) => <i key={i} className={i < state.checks_used ? "used" : ""} />)}<b>{state.budget - state.checks_used}</b> field checks left
        </span>
        <button type="button" className="fx-btn" disabled={restarting} onClick={() => void restart()}><RotateCcw size={15} aria-hidden />{restarting ? "Starting…" : "Restart"}</button>
        {state.finished ? <Link className="fx-btn is-main" href={`/after-action?x=${state.id}`}>Open report</Link>
          : done && !pending ? <button type="button" className="fx-btn is-main" disabled={busy} onClick={() => void act("/finish")}>End exercise</button>
          : <button type="button" className="fx-btn" disabled={busy || !!pending} onClick={() => { if (window.confirm("End the exercise now? Unused field checks are lost.")) void act("/finish"); }}>End early</button>}
      </div>
      {error ? <p className="fx-error" role="alert">{error}</p> : null}

      <div className="fx-grid">
        <section className="fx-left" aria-label="Priorities">
          {pending ? <Decision item={pending} name={name(pending.road_id)} busy={busy} onDecide={(d) => void act(`/assessments/${pending.id}`, { decision: d })} />
            : <Priorities state={state} selected={road} preview={preview} busy={busy} name={name} onSelect={select} onPreview={setPreview}
                onCheck={(id) => void act("/checks", { road_id: id })} onApproveHeld={(id) => void act(`/assessments/${id}`, { decision: "approve" })} />}
        </section>

        <section className="fx-middle" aria-label="Road access map">
          <AccessMap state={state} statuses={statuses} selected={road} preview={preview} focus={home} onRoad={select} onHousehold={(id) => { setRoadId(pending?.road_id ?? null); setHome(id === home ? null : id); }} />
          <AccessBar counts={countStatuses(statuses)} total={state.households.length} title={road?.status === "unresolved" && preview !== "now" ? `If ${road.name} is ${preview}` : "Road access now"} />
          {home ? <HouseholdNote state={state} id={home} onClose={() => setHome(null)} /> : null}
        </section>

        <section className="fx-right" aria-label="Incoming information">
          <div className="fx-tabs" role="tablist">
            {([["reports", "Reports"], ["phone", "Resident phone"], ["log", "Decisions"]] as const).map(([id, label]) => (
              <button key={id} type="button" role="tab" aria-selected={side === id} onClick={() => setSide(id)}>{label}</button>))}
          </div>
          {side === "reports" ? <Feed state={state} road={road} name={name} busy={busy} onAck={(id) => void act(`/reports/${id}/acknowledge`)} onRoad={select} />
            : side === "phone" ? <Phone state={state} busy={busy} onNative={(linked) => void act("/native", { linked })} />
            : <Log state={state} />}
          <p className="fx-foot">{live ? "Live" : "Reconnecting"} · Decision support only. Nobody is dispatched.</p>
        </section>
      </div>
    </main>
  );
}

function AccessBar({ counts, total, title }: { counts: Counts; total: number; title: string }) {
  return (
    <div className="fx-access">
      <p>{title} <span>{total} simulated households</span></p>
      <div className="fx-bar" aria-hidden>{ORDER.map((k) => counts[k] ? <i key={k} className={`is-${k}`} style={{ flexGrow: counts[k] }} /> : null)}</div>
      <ul>{ORDER.map((k) => <li key={k} title={ACCESS[k].long}><i className={`key is-${k}`} aria-hidden>{k === "cut_off" ? "×" : k === "uncertain" ? "?" : ""}</i><b>{counts[k]}</b> {ACCESS[k].label}</li>)}</ul>
    </div>
  );
}

function Priorities({ state, selected, preview, busy, name, onSelect, onPreview, onCheck, onApproveHeld }: {
  state: ExerciseState; selected: Road | null; preview: Preview; busy: boolean; name: (id: string) => string;
  onSelect: (id: string | null) => void; onPreview: (p: Preview) => void; onCheck: (id: string) => void; onApproveHeld: (id: string) => void;
}) {
  const open = state.roads.filter((r) => r.status === "unresolved"), known = state.roads.filter((r) => r.status !== "unresolved");
  const top = Math.max(...open.map((r) => r.value ?? 0), 0.001);
  const updates = state.rank_log.filter((e) => e.clock === state.clock && e.changes.length).slice(-3);
  const left = state.budget - state.checks_used;
  return (
    <>
      <div className="fx-head"><h1>What should we find out next?</h1>
        <details className="fx-how"><summary>How this ranking works</summary>
          <p>Each unconfirmed road could be open or blocked. SOSora works out who can be reached in all {state.states.toLocaleString("en-US")} combinations, then ranks each road by how much its answer would settle.</p>
          <p>The score is in bits. One bit settles one household whose access was a coin flip. {state.method === "sampled" ? "There are too many roads to try every combination, so this uses 4,096 random samples." : "Every combination is calculated, none are sampled."}</p>
          <p>Report counts set how likely “blocked” is. That is a working assumption, not a calibrated probability. Roads are treated as independent, every household counts equally, and roads nobody has reported count as open.</p>
        </details>
      </div>
      {updates.length ? (
        <details className="fx-why" open key={state.checks_used}><summary>Why the ranking changed <ChevronDown size={15} aria-hidden /></summary>
          {updates.map((u, i) => <div key={i}><p>{u.cause}</p><ul>{u.changes.map((c) => <li key={c.road_id} title={c.reason}><b>{name(c.road_id)}</b> <span>{c.from_value === null ? "new" : c.from_value.toFixed(1)} → {c.to_value.toFixed(1)} bits</span></li>)}</ul></div>)}</details>
      ) : null}
      <ol className="fx-roads">
        {open.map((r) => {
          const active = selected?.id === r.id, zero = !((r.value ?? 0) > 0.005), n = r.pivotal?.length ?? 0;
          const moved = r.move && r.move.from_rank && r.move.from_rank !== r.move.to_rank ? r.move.from_rank - r.move.to_rank : 0;
          return (
            <li key={r.id} className={`${active ? "is-open" : ""} ${zero ? "is-zero" : ""}`}>
              <button type="button" className="fx-road" aria-expanded={active} onClick={() => onSelect(active ? null : r.id)}>
                <span className="fx-rank">{r.rank}</span>
                <span className="fx-road-main"><b>{r.name}</b>
                  <span>{zero ? "Changes nobody's access" : `${r.alone?.length ? "Decides access for" : "Backup route for"} ${n} household${n === 1 ? "" : "s"}`}</span>
                  <i className="fx-meter" aria-hidden><u style={{ width: `${Math.max(zero ? 0 : 2, ((r.value ?? 0) / top) * 100)}%` }} /></i></span>
                <span className="fx-value"><b>{(r.value ?? 0).toFixed(1)}</b> bits{moved ? <em>{moved > 0 ? `▲ up ${moved}` : `▼ down ${-moved}`}</em> : null}</span>
              </button>
              {active ? (
                <div className="fx-detail">
                  <p>{whyItMatters(r, name)}</p>
                  {r.move ? <p className="fx-move">Last change: {r.move.reason}</p> : null}
                  <p className="fx-evidence"><span>{r.evidence.counts.blocked} say blocked</span><span>{r.evidence.counts.passable} say passable</span>{r.evidence.flags.map((f) => <mark key={f}>{FLAG[f]}</mark>)}</p>
                  {n ? <div className="fx-seg" role="group" aria-label="Preview on the map">{(["now", "open", "blocked"] as const).map((p) => <button key={p} type="button" aria-pressed={preview === p} onClick={() => onPreview(p)}>{p === "now" ? "Now" : `If ${p}`}</button>)}</div> : null}
                  <p className="fx-small">{r.rank_range![0] === r.rank_range![1] ? `Ranks ${r.rank_range![0]} under all three evidence assumptions tested.` : `Ranks between ${r.rank_range![0]} and ${r.rank_range![1]}, depending on the evidence assumption.`}</p>
                  {r.held_assessment ? <button type="button" className="fx-btn is-main" disabled={busy || state.finished} onClick={() => onApproveHeld(r.held_assessment!)}>Approve held finding: {state.assessments.find((a) => a.id === r.held_assessment)?.finding}</button>
                    : <button type="button" className="fx-btn is-main" disabled={busy || !left || state.finished} onClick={() => onCheck(r.id)}><Search size={16} aria-hidden />{left ? "Send a field check" : "No checks left"}</button>}
                </div>
              ) : null}
            </li>
          );
        })}
      </ol>
      {known.length ? <div className="fx-known"><h2>Confirmed</h2><ul>{known.map((r) => <li key={r.id}><i className={`key is-${r.status === "blocked" ? "cut_off" : "reachable"}`} aria-hidden>{r.status === "blocked" ? "×" : ""}</i>{r.name}<span>{r.status}</span></li>)}</ul></div> : null}
    </>
  );
}

function Decision({ item, name, busy, onDecide }: { item: Assessment; name: string; busy: boolean; onDecide: (d: "approve" | "hold") => void }) {
  return (
    <div className="fx-decision">
      <p className="fx-kicker"><Flag size={15} aria-hidden />{item.source === "official_update" ? "Road crew update" : "Field check result"}</p>
      <h1>{name} is <em className={item.finding === "blocked" ? "bad" : "good"}>{item.finding}</em>.</h1>
      <p>{item.basis}. The map shows what approving it would change.</p>
      <table><thead><tr><th scope="col">Households</th><th scope="col">Now</th><th scope="col">If approved</th></tr></thead>
        <tbody>{ORDER.map((k) => <tr key={k}><th scope="row"><i className={`key is-${k}`} aria-hidden>{k === "cut_off" ? "×" : k === "uncertain" ? "?" : ""}</i>{ACCESS[k].label}</th><td>{item.before[k]}</td><td className={item.before[k] !== item.after[k] ? "changed" : ""}>{item.after[k]}</td></tr>)}</tbody></table>
      {!item.changed.length ? <p>This answer settles no household by itself, but it can change which road matters next.</p> : null}
      <div className="fx-actions"><button type="button" className="fx-btn is-main" disabled={busy} onClick={() => onDecide("approve")}><Check size={16} aria-hidden />Approve</button>
        <button type="button" className="fx-btn" disabled={busy} onClick={() => onDecide("hold")}><Undo2 size={16} aria-hidden />Hold for review</button></div>
      <p className="fx-small">Holding keeps the road unresolved. You can approve it later.</p>
    </div>
  );
}

const NEED: Record<string, string> = { medical: "medical help", oxygen: "oxygen", water: "water or food", transport: "transport", power: "power", other: "other" };
function reportTitle(r: RoadReport, state: ExerciseState, name: (id: string) => string) {
  const place = state.households.find((h) => h.id === r.household_id)?.place ?? "Unknown location";
  if (r.kind === "road") return `${name(r.road_id!)}: ${r.condition === "unknown" ? "condition not seen" : r.condition}`;
  return r.kind === "checkin" ? `${place}: household is safe` : `${place}: needs ${r.needs?.length ? r.needs.map((n) => NEED[n]).join(", ") : "help"}`;
}

function Feed({ state, road, name, busy, onAck, onRoad }: { state: ExerciseState; road: Road | null; name: (id: string) => string; busy: boolean; onAck: (id: string) => void; onRoad: (id: string) => void }) {
  const rows = road ? state.reports.filter((r) => r.road_id === road.id) : state.reports;
  const asks = road ? [] : rows.filter((r) => r.kind === "assistance" && r.state === "received");
  const rest = rows.filter((r) => !asks.includes(r));
  const row = (r: RoadReport) => (
    <li key={r.id} data-kind={r.kind} className={r.duplicate_of ? "is-duplicate" : ""}>
      {r.kind === "road" ? <button type="button" className="fx-report-title" onClick={() => onRoad(r.road_id!)}>{reportTitle(r, state, name)}</button> : <b className="fx-report-title">{reportTitle(r, state, name)}</b>}
      {r.note ? <p lang={r.note_en ? r.lang : undefined}>{r.note}{r.note_en ? <span lang="en"> ({r.note_en})</span> : null}</p> : null}
      <p className="fx-meta">{r.channel === "ios" ? <><Smartphone size={13} aria-hidden /> iPhone app</> : r.reporter} · seen {r.observed}{r.received !== r.observed ? `, received ${r.received}` : ""}</p>
      <p className="fx-flags">
        {!r.simulated ? <mark className="live">Entered live</mark> : null}
        {r.duplicate_of ? <mark>Duplicate of {r.duplicate_of}, not counted</mark> : null}
        {r.held_offline ? <mark>Held while offline</mark> : null}
        {r.stale ? <mark>Old, counts half</mark> : null}
        {r.outcome === "agrees" ? <mark className="good">Matches confirmed state</mark> : r.outcome === "conflicts" ? <mark className="bad">Conflicts with confirmed state</mark> : r.kind === "road" && !r.duplicate_of ? <mark>Unverified</mark> : null}
        {r.state === "acknowledged" ? <mark className="good"><CheckCheck size={12} aria-hidden /> Acknowledged</mark> : null}
      </p>
      {r.state === "received" && (r.kind === "assistance" || !r.simulated) ? <button type="button" className="fx-btn is-small" disabled={busy} onClick={() => onAck(r.id)}>Acknowledge</button> : null}
    </li>
  );
  return (
    <div className="fx-feed">
      {road ? <p className="fx-filter">Reports about {road.name}</p> : null}
      {asks.length ? <><h2>Waiting for a person</h2><ul>{asks.map(row)}</ul></> : null}
      {asks.length ? <h2>All reports</h2> : null}
      {rest.length ? <ul>{rest.map(row)}</ul> : <p className="fx-empty">No reports.</p>}
    </div>
  );
}

function Phone({ state, busy, onNative }: { state: ExerciseState; busy: boolean; onNative: (linked: boolean) => void }) {
  const [copied, setCopied] = useState(false);
  const path = `/community?x=${state.id}`;
  return (
    <div className="fx-phone">
      <p>This is the real resident page, connected to this exercise. Try reporting a road.</p>
      <div className="fx-device"><iframe src={path} title="SOSora Community on a resident's phone" /></div>
      <div className="fx-actions">
        <a className="fx-btn is-small" href={path} target="_blank" rel="noreferrer">Open in a new tab</a>
        <button type="button" className="fx-btn is-small" onClick={() => { void navigator.clipboard?.writeText(window.location.origin + path).then(() => setCopied(true)).catch(() => {}); }}><Link2 size={14} aria-hidden />{copied ? "Copied" : "Copy link"}</button>
      </div>
      <label className="fx-native"><input type="checkbox" checked={state.native_linked} disabled={busy} onChange={(e) => onNative(e.target.checked)} />
        <span><b>Receive reports from the iPhone app</b>In the app&rsquo;s Sync tab, use {API_BASE}. {state.hosted ? "On this public server, anyone using the app could reach this exercise." : "A physical phone needs this computer's network address."}</span></label>
    </div>
  );
}

function Log({ state }: { state: ExerciseState }) {
  return <ol className="fx-log">{[...state.log].reverse().map((e) => <li key={e.id} data-kind={e.kind}><time>{e.clock}</time><span>{e.text}</span></li>)}</ol>;
}

function HouseholdNote({ state, id, onClose }: { state: ExerciseState; id: string; onClose: () => void }) {
  const h = state.households.find((x) => x.id === id);
  if (!h) return null;
  return (
    <div className="fx-house"><button type="button" aria-label="Close" onClick={onClose}>×</button>
      <b>{h.place}</b><p>{h.people} {h.people === 1 ? "person" : "people"} · {h.native ? "iPhone app request" : "simulated household"}</p>
      <p><i className={`key is-${h.status}`} aria-hidden>{h.status === "cut_off" ? "×" : h.status === "uncertain" ? "?" : ""}</i>{ACCESS[h.status].long}.</p>
      {h.status !== "cut_off" ? <p className="fx-small">The line is the shortest graph path. It is not a safe-route recommendation.</p> : null}</div>
  );
}
