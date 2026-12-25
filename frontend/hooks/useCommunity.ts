"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { codeFromUrl, post, socketUrl, type LocalText } from "@/lib/exercise";
import { applyMine, applySent, batch, newItem, parseItems, waiting, type Item, type Mine, type Payload, type Sent } from "@/lib/outbox";

export type Info = {
  id: string; clock: string; finished: boolean;
  hazard: { id: string; label: LocalText; causes: ({ id: string } & LocalText)[]; question: LocalText & { options: LocalText[]; answer: number; why: LocalText } };
  households: { id: string; place: string; lon: number; lat: number; people: number }[];
  roads: { id: string; name: string; lon: number; lat: number }[];
};
const read = (key: string) => { try { return localStorage.getItem(key); } catch { return null; } };
const write = (key: string, value: string) => { try { localStorage.setItem(key, value); return true; } catch { return false; } };

export function useCommunity() {
  const [code, setCode] = useState<string | null | undefined>(undefined);
  const [info, setInfo] = useState<Info | null>(null);
  const [missing, setMissing] = useState(false);
  const [items, setItems] = useState<Item[]>([]);
  const [reachable, setReachable] = useState(true);
  const [practiceOffline, setPracticeOffline] = useState(false);
  const [sending, setSending] = useState(false);
  const [stored, setStored] = useState(true);
  const ref = useRef<Item[]>([]);
  const busy = useRef(false);
  const again = useRef(false);
  const offline = useRef(false);
  offline.current = practiceOffline;

  const commit = useCallback((next: Item[]) => {
    ref.current = next;
    setItems(next);
    if (code) setStored(write(`sosora-outbox-${code}`, JSON.stringify(next)));
  }, [code]);

  const load = useCallback((wanted: string) => {
    api<Info>(`/api/community/${wanted}`).then((next) => { setInfo(next); setReachable(true); write(`sosora-info-${wanted}`, JSON.stringify(next)); })
      .catch((problem) => {
        if (String(problem).includes("404")) { setMissing(true); return; }
        setReachable(false);
        const kept = read(`sosora-info-${wanted}`);      // reopen offline with the last known road list
        if (kept) setInfo(JSON.parse(kept) as Info);
      });
  }, []);
  const join = useCallback((wanted: string) => {
    setMissing(false);
    setCode(wanted);
    setPracticeOffline(read(`sosora-signal-${wanted}`) === "off");      // a reload must not quietly end the practice outage
    write("sosora-last-code", wanted);
    ref.current = parseItems(read(`sosora-outbox-${wanted}`));
    setItems(ref.current);
    const url = new URL(window.location.href);
    url.searchParams.set("x", wanted);
    window.history.replaceState(null, "", url);
    load(wanted);
  }, [load]);
  useEffect(() => {
    const wanted = codeFromUrl() ?? read("sosora-last-code");
    if (wanted) join(wanted); else setCode(null);
    if (process.env.NODE_ENV === "production" && "serviceWorker" in navigator) void navigator.serviceWorker.register("/community-sw.js").catch(() => {});
  }, [join]);

  /** Send what is waiting, then ask Command what it really holds for this device. */
  const sync = useCallback(async () => {
    if (!code || offline.current) return;
    if (busy.current) { again.current = true; return; }
    busy.current = true;
    try {
      while (waiting(ref.current).length) {
        setSending(true);
        const out = await post<{ results: Sent[]; mine: Mine[] }>(`/api/community/${code}/reports`, { reports: batch(ref.current, Date.now()) });
        const before = waiting(ref.current).length;
        commit(applyMine(applySent(ref.current, out.results), out.mine));
        if (waiting(ref.current).length === before) break;
      }
      const ids = ref.current.filter((i) => i.server_id).map((i) => i.client_id).slice(0, 100);
      const out = await post<{ reports: Mine[]; clock: string; finished: boolean }>(`/api/community/${code}/mine`, { client_ids: ids });
      if (ids.length) commit(applyMine(ref.current, out.reports));
      setInfo((prev) => prev && (prev.clock !== out.clock || prev.finished !== out.finished) ? { ...prev, clock: out.clock, finished: out.finished } : prev);
      setReachable(true);
    } catch (problem) {
      if (String(problem).includes("404")) setMissing(true);
      else setReachable(false);
    } finally {
      busy.current = false;
      setSending(false);
      if (again.current) { again.current = false; void sync(); }
    }
  }, [code, commit]);

  useEffect(() => {
    if (!code || practiceOffline) return;
    void sync();
    let stop = false, retry: ReturnType<typeof setTimeout>, socket: WebSocket;
    const connect = () => {
      socket = new WebSocket(socketUrl(code));
      socket.onmessage = () => void sync();
      socket.onclose = () => { if (!stop) retry = setTimeout(connect, 4000); };
    };
    connect();
    const poll = setInterval(() => void sync(), 8000);
    const down = () => setReachable(false), up = () => { load(code); void sync(); };
    window.addEventListener("online", up);
    window.addEventListener("offline", down);
    return () => { stop = true; clearInterval(poll); clearTimeout(retry); socket.close(); window.removeEventListener("online", up); window.removeEventListener("offline", down); };
  }, [code, practiceOffline, sync, load]);

  const save = useCallback((payload: Payload) => {
    commit([newItem(payload, Date.now(), crypto.randomUUID?.().slice(0, 13) ?? Math.random().toString(36).slice(2, 15)), ...ref.current]);
    void sync();
  }, [commit, sync]);

  const practice = useCallback((off: boolean) => { setPracticeOffline(off); if (code) write(`sosora-signal-${code}`, off ? "off" : "on"); }, [code]);

  return { code, info, missing, items, stored, sending, practiceOffline, setPracticeOffline: practice, connected: reachable && !practiceOffline, join, save, sync };
}
