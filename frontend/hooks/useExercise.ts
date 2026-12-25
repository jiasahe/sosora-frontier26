"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { codeFromUrl, createExercise, post, socketUrl, type ExerciseState } from "@/lib/exercise";

/** Live exercise state for Command: loads by code, listens on its own socket, polls as a fallback. */
export function useExercise() {
  const [state, setState] = useState<ExerciseState | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [live, setLive] = useState(false);
  const revision = useRef(-1);
  const code = state?.id;

  const apply = useCallback((next: ExerciseState) => {
    if (next.revision < revision.current) return;
    revision.current = next.revision;
    setState(next);
  }, []);

  const open = useCallback(async () => {
    setError(null);
    const wanted = codeFromUrl();
    try {
      const next = wanted ? await api<ExerciseState>(`/api/exercise/${wanted}`) : await createExercise("flood");
      revision.current = -1;
      apply(next);
      if (!wanted) window.history.replaceState(null, "", `?x=${next.id}`);
    } catch (problem) {
      setError(String(problem).includes("404") ? "That exercise code was not found." : "Command is not responding.");
    }
  }, [apply]);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const opened = useRef(false);
  useEffect(() => {
    if (opened.current) return;     // StrictMode runs effects twice; one exercise is enough
    opened.current = true;
    void open();
  }, [open]);

  useEffect(() => {
    if (!code) return;
    let stop = false, retry: ReturnType<typeof setTimeout>, socket: WebSocket;
    const refresh = () => api<ExerciseState>(`/api/exercise/${code}`).then((next) => { if (!stop) { apply(next); setError(null); } })
      .catch(() => { if (!stop) setError("Connection to Command lost. Showing the last picture received."); });
    const connect = () => {
      socket = new WebSocket(socketUrl(code));
      socket.onopen = () => setLive(true);
      socket.onmessage = (message) => {
        try { if (JSON.parse(message.data).revision > revision.current) void refresh(); } catch { /* ignore malformed frames */ }
      };
      socket.onclose = () => { setLive(false); if (!stop) retry = setTimeout(connect, 2500); };
    };
    connect();
    const poll = setInterval(refresh, 15000);
    return () => { stop = true; clearInterval(poll); clearTimeout(retry); socket.close(); };
  }, [code, apply]);

  const act = useCallback(async (path: string, body: unknown = {}) => {
    if (!code) return null;
    setBusy(true);
    try {
      const next = await post<ExerciseState>(`/api/exercise/${code}${path}`, body);
      apply(next);
      setError(null);
      return next;
    } catch {
      setError("That action did not go through. The picture below is unchanged.");
      return null;
    } finally {
      setBusy(false);
    }
  }, [apply, code]);

  return { state, error, busy, live, act, retry: open };
}
