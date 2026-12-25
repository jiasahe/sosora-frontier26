"use client";

import { ArrowLeft, Check, CheckCheck, CircleDashed, Clock3, HeartHandshake, House, Route, Smartphone, TriangleAlert, Wifi, WifiOff, X } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useCommunity, type Info } from "@/hooks/useCommunity";
import { COPY, type Copy, type Lang } from "@/lib/i18n";
import { stage, waiting, type Item, type Payload, type Stage } from "@/lib/outbox";

type View = "home" | "help" | "road";
const NEEDS = ["medical", "oxygen", "water", "transport", "power", "other"] as const;
const STAGE_ICON: Record<Stage, typeof Check> = { saved: Smartphone, received: Check, acknowledged: CheckCheck, unresolved: CircleDashed, resolved: CheckCheck, refused: X };

export function Community() {
  const c = useCommunity();
  const [lang, setLang] = useState<Lang>("en");
  const [view, setView] = useState<View>("home");
  const [homeId, setHomeId] = useState("H23");
  const t = COPY[lang];
  useEffect(() => {
    let kept: string | null = null;
    try { kept = localStorage.getItem("sosora-lang"); setHomeId(localStorage.getItem("sosora-home") || "H23"); } catch { /* private mode */ }
    setLang(kept === "es" || kept === "en" ? kept : navigator.language.startsWith("es") ? "es" : "en");
  }, []);
  useEffect(() => { document.documentElement.lang = lang; }, [lang]);
  const keep = (key: string, value: string) => { try { localStorage.setItem(key, value); } catch { /* private mode */ } };
  const home = c.info?.households.find((h) => h.id === homeId) ?? c.info?.households[0];
  const save = (payload: Omit<Payload, "lang">) => { c.save({ ...payload, lang }); setView("home"); window.scrollTo(0, 0); };

  if (c.code === undefined) return <main className="cm" />;
  return (
    <main className="cm">
      <header className="cm-top">
        <div className="cm-brand"><b>SOSora</b> <span>Community</span></div>
        <div className="cm-lang" role="group" aria-label="Language / Idioma">
          {(["en", "es"] as const).map((l) => (
            <button key={l} type="button" aria-pressed={lang === l} onClick={() => { setLang(l); keep("sosora-lang", l); }}>{l === "en" ? "English" : "Español"}</button>
          ))}
        </div>
      </header>
      <p className="cm-sim"><b>{t.exercise}{c.info ? ` · ${c.info.hazard.label[lang]}` : ""}</b> {t.exerciseNote}</p>

      {!c.code || c.missing ? <Join t={t} missing={c.missing} onJoin={c.join} /> : (
        <>
          <div className={`cm-link ${c.connected ? "" : "is-off"}`} role="status">
            {c.connected ? <Wifi size={18} aria-hidden /> : <WifiOff size={18} aria-hidden />}
            <span><b>{c.practiceOffline ? t.practiceOffline : c.connected ? t.online : t.offline}</b>{c.connected ? "" : ` ${t.offlineNote}`}</span>
            {c.practiceOffline ? <button type="button" onClick={() => c.setPracticeOffline(false)}>{t.restore}</button> : null}
          </div>
          {c.info?.finished ? <p className="cm-ended">{t.ended}</p> : null}
          {!c.info || !home ? <p className="cm-wait">{c.connected ? t.loading : t.noServer}</p>
            : view === "help" ? <HelpForm t={t} connected={c.connected} onBack={() => setView("home")} onSave={(p) => save({ kind: "assistance", status: "need_help", household_id: home.id, ...p })} />
            : view === "road" ? <RoadForm t={t} lang={lang} info={c.info} home={home} connected={c.connected} onBack={() => setView("home")} onSave={(p) => save({ kind: "road", household_id: home.id, ...p })} />
            : (
              <>
                <label className="cm-home">
                  <span>{t.playing}</span>
                  <select value={home.id} aria-label={t.chooseHome} onChange={(e) => { setHomeId(e.target.value); keep("sosora-home", e.target.value); }}>
                    {c.info.households.map((h) => <option key={h.id} value={h.id}>{h.place}</option>)}
                  </select>
                </label>
                <div className="cm-actions">
                  <button type="button" className="is-safe" disabled={c.info.finished} onClick={() => save({ kind: "checkin", status: "safe", household_id: home.id })}>
                    <House aria-hidden /><b>{t.safe}</b><span>{t.safeNote}</span>
                  </button>
                  <button type="button" className="is-help" disabled={c.info.finished} onClick={() => setView("help")}>
                    <HeartHandshake aria-hidden /><b>{t.help}</b><span>{t.helpNote}</span>
                  </button>
                  <button type="button" className="is-road" disabled={c.info.finished} onClick={() => setView("road")}>
                    <Route aria-hidden /><b>{t.road}</b><span>{t.roadNote}</span>
                  </button>
                </div>
                <Reports t={t} lang={lang} info={c.info} items={c.items} sending={c.sending} connected={c.connected} stored={c.stored} onRetry={() => void c.sync()} />
                <p className="cm-other"><b>{t.otherSide}</b> <a href={`/command?x=${c.code}`} target="_blank" rel="noreferrer">{t.openCommand}</a></p>
                <Practice key={c.code} code={c.code} t={t} lang={lang} info={c.info} items={c.items} offline={c.practiceOffline} setOffline={c.setPracticeOffline} />
              </>
            )}
        </>
      )}
    </main>
  );
}

function Join({ t, missing, onJoin }: { t: Copy; missing: boolean; onJoin: (code: string) => void }) {
  const [value, setValue] = useState("");
  return (
    <form className="cm-form" onSubmit={(e) => { e.preventDefault(); if (/^[0-9A-Z]{6}$/.test(value)) onJoin(value); }}>
      <label className="cm-field"><b>{t.code}</b><span>{missing ? t.notFound : t.codeNote}</span>
        <input value={value} autoCapitalize="characters" autoComplete="off" maxLength={6} onChange={(e) => setValue(e.target.value.toUpperCase().replace(/[^0-9A-Z]/g, ""))} /></label>
      <button className="cm-send" type="submit" disabled={value.length !== 6}>{t.join}</button>
    </form>
  );
}

function Shell({ t, title, children, onBack }: { t: Copy; title: string; children: React.ReactNode; onBack: () => void }) {
  return <section className="cm-form"><button type="button" className="cm-back" onClick={onBack}><ArrowLeft size={18} aria-hidden />{t.back}</button><h1>{title}</h1>{children}</section>;
}

function HelpForm({ t, connected, onBack, onSave }: { t: Copy; connected: boolean; onBack: () => void; onSave: (p: { needs: string[]; note: string }) => void }) {
  const [needs, setNeeds] = useState<string[]>([]);
  const [note, setNote] = useState("");
  return (
    <Shell t={t} title={t.help} onBack={onBack}>
      <fieldset><legend>{t.whatNeed}</legend>
        <div className="cm-chips">{NEEDS.map((n) => (
          <button key={n} type="button" aria-pressed={needs.includes(n)} onClick={() => setNeeds((v) => v.includes(n) ? v.filter((x) => x !== n) : [...v, n])}>{t[n]}</button>))}</div>
      </fieldset>
      <Note t={t} value={note} onChange={setNote} />
      <button type="button" className="cm-send" disabled={!needs.length} onClick={() => onSave({ needs, note })}>{connected ? t.send : t.saveOnly}</button>
      {!needs.length ? <p className="cm-hint">{t.required}</p> : null}
    </Shell>
  );
}

function RoadForm({ t, lang, info, home, connected, onBack, onSave }: { t: Copy; lang: Lang; info: Info; home: Info["households"][number]; connected: boolean; onBack: () => void;
  onSave: (p: { road_id: string; condition: string; cause?: string; note: string }) => void }) {
  const roads = useMemo(() => [...info.roads].sort((a, b) => Math.hypot(a.lon - home.lon, a.lat - home.lat) - Math.hypot(b.lon - home.lon, b.lat - home.lat)), [info.roads, home]);
  const [road, setRoad] = useState(roads[0]?.id ?? "");
  const [condition, setCondition] = useState<string | null>(null);
  const [cause, setCause] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const submit = () => {
    const chosen = info.hazard.causes.find((c) => c.id === cause);
    onSave({ road_id: road, condition: condition!, cause: cause ?? undefined, note: [chosen && `${chosen[lang]}.`, note.trim()].filter(Boolean).join(" ") });
  };
  return (
    <Shell t={t} title={t.road} onBack={onBack}>
      <label className="cm-field"><b>{t.whichRoad}</b>
        <select value={road} onChange={(e) => setRoad(e.target.value)}>{roads.map((r, i) => <option key={r.id} value={r.id}>{r.name}{i === 0 ? ` (${t.nearest})` : ""}</option>)}</select></label>
      <fieldset><legend>{t.whatSee}</legend>
        <div className="cm-conditions">{(["blocked", "passable", "unknown"] as const).map((c) => (
          <button key={c} type="button" data-condition={c} aria-pressed={condition === c} onClick={() => { setCondition(c); if (c !== "blocked") setCause(null); }}>
            {c === "blocked" ? <X aria-hidden /> : c === "passable" ? <Check aria-hidden /> : <CircleDashed aria-hidden />}{t[c]}</button>))}</div>
        {condition === "unknown" ? <p className="cm-hint">{t.unknownNote}</p> : null}
      </fieldset>
      {condition === "blocked" ? (
        <fieldset><legend>{t.why}</legend><div className="cm-chips">{info.hazard.causes.map((c) => (
          <button key={c.id} type="button" aria-pressed={cause === c.id} onClick={() => setCause(cause === c.id ? null : c.id)}>{c[lang]}</button>))}</div></fieldset>
      ) : null}
      <Note t={t} value={note} onChange={setNote} />
      <button type="button" className="cm-send" disabled={!condition || !road} onClick={submit}>{connected ? t.send : t.saveOnly}</button>
      {!condition ? <p className="cm-hint">{t.required}</p> : null}
    </Shell>
  );
}

function Note({ t, value, onChange }: { t: Copy; value: string; onChange: (v: string) => void }) {
  return <label className="cm-field"><b>{t.details}</b><textarea rows={2} maxLength={200} value={value} onChange={(e) => onChange(e.target.value)} /><span>{t.privacy}</span></label>;
}

function Reports({ t, lang, info, items, sending, connected, stored, onRetry }: { t: Copy; lang: Lang; info: Info; items: Item[]; sending: boolean; connected: boolean; stored: boolean; onRetry: () => void }) {
  const title = (i: Item) => i.payload.kind === "checkin" ? t.safeLabel : i.payload.kind === "assistance" ? `${t.helpLabel}${i.payload.needs?.length ? `: ${i.payload.needs.map((n) => t[n as "medical"]).join(", ")}` : ""}`
    : `${info.roads.find((r) => r.id === i.payload.road_id)?.name ?? ""}: ${t[(i.payload.condition ?? "unknown") as "blocked"].toLowerCase()}`;
  const note: Record<Stage, string> = { saved: t.savedNote, received: t.receivedNote, acknowledged: t.acknowledgedNote, unresolved: t.unresolvedNote, resolved: "", refused: "" };
  return (
    <section className="cm-reports" aria-live="polite">
      <h2>{t.yours}</h2>
      {!stored ? <p className="cm-ended"><TriangleAlert size={16} aria-hidden /> Storage is off in this browser. Reports are lost if you close this page.</p> : null}
      {!items.length ? <p className="cm-empty">{t.none}</p> : (
        <ul>{items.map((item) => {
          const s = stage(item), Icon = STAGE_ICON[s];
          const step = s === "saved" || s === "refused" ? 1 : s === "received" ? 2 : s === "resolved" ? 4 : 3;
          return (
            <li key={item.client_id} data-stage={s}>
              <Icon aria-hidden />
              <div>
                <b>{title(item)}</b>
                <strong>{t[s]}{s === "received" && item.received ? ` · ${item.received}` : ""}</strong>
                <span>{s === "resolved" ? (item.road_status === "blocked" ? t.blockedNow : t.openNow) : s === "refused" ? item.refused : note[s]}</span>
                <i className="cm-steps" aria-hidden>{[1, 2, 3, 4].map((n) => <u key={n} className={n <= step ? "on" : ""} />)}</i>
              </div>
            </li>
          );
        })}</ul>
      )}
      {connected && waiting(items).length ? <button type="button" className="cm-retry" onClick={onRetry} disabled={sending}><Clock3 size={16} aria-hidden />{sending ? t.sending : t.retry}</button> : null}
    </section>
  );
}

function Practice({ code, t, lang, info, items, offline, setOffline }: { code: string; t: Copy; lang: Lang; info: Info; items: Item[]; offline: boolean; setOffline: (v: boolean) => void }) {
  const [went, setWent] = useState(false);
  const [savedId, setSavedId] = useState<string | null>(null);
  const [answer, setAnswer] = useState<number | null>(null);
  useEffect(() => {       // the drill survives a reload, like the reports do
    try { const kept = localStorage.getItem(`sosora-drill-${code}`); if (kept) { setWent(true); if (kept !== "started") setSavedId(kept); } } catch { /* private mode */ }
  }, [code]);
  useEffect(() => { if (went) try { localStorage.setItem(`sosora-drill-${code}`, savedId ?? "started"); } catch { /* private mode */ } }, [code, went, savedId]);
  useEffect(() => { if (offline) setWent(true); }, [offline]);
  useEffect(() => { if (offline && !savedId) { const held = items.find((i) => i.state === "saved"); if (held) setSavedId(held.client_id); } }, [items, offline, savedId]);
  const arrived = !!savedId && !offline && items.some((i) => i.client_id === savedId && !!i.server_id);
  const q = info.hazard.question, right = answer === q.answer;
  const steps = [went, !!savedId, arrived, right];
  const current = steps.findIndex((done) => !done);
  return (
    <section className="cm-practice">
      <h2>{t.practice}</h2><p>{t.practiceNote}</p>
      <ol>
        <li data-done={steps[0]}><span>{t.p1}</span>{current === 0 ? <button type="button" onClick={() => setOffline(true)}>{t.p1b}</button> : null}</li>
        <li data-done={steps[1]}><span>{t.p2}</span></li>
        <li data-done={steps[2]}><span>{t.p3}</span>{current === 2 && offline ? <button type="button" onClick={() => setOffline(false)}>{t.p3b}</button> : null}</li>
        <li data-done={steps[3]}><span>{t.p4}</span>
          <div className="cm-quiz"><p>{q[lang]}</p>{q.options.map((o, i) => (
            <button key={o.en} type="button" aria-pressed={answer === i} data-right={answer === i ? right : undefined} onClick={() => setAnswer(i)}>{o[lang]}</button>))}
            {answer !== null ? <p role="status"><b>{right ? t.correct : t.wrong}</b> {q.why[lang]}</p> : null}</div>
        </li>
      </ol>
      {current === -1 ? <p className="cm-done"><CheckCheck size={18} aria-hidden />{t.drillDone}</p> : null}
    </section>
  );
}
