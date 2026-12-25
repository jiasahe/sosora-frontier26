/**
 * Reports are written to this device first and only then sent.
 * A report is "received" only when Command returned an id for it. Nothing else counts.
 */
export type Payload = {
  kind: "checkin" | "assistance" | "road"; household_id?: string; road_id?: string; condition?: string; cause?: string;
  status?: string; needs?: string[]; note?: string; lang: "en" | "es";
};
export type Item = {
  client_id: string; payload: Payload; saved_at: number; server_id?: string; refused?: string;
  state: "saved" | "received" | "acknowledged" | "refused"; received?: string; road_status?: string | null; outcome?: string | null;
};
export type Sent = { client_id: string; ok: boolean; id?: string; error?: string };
export type Mine = { client_id: string; id: string; state: "received" | "acknowledged"; received: string; road_status: string | null; outcome: string | null };
export type Stage = "saved" | "received" | "acknowledged" | "unresolved" | "resolved" | "refused";

export const newItem = (payload: Payload, now: number, id: string): Item => ({ client_id: `web-${id}`, payload, saved_at: now, state: "saved" });
export const waiting = (items: Item[]) => items.filter((i) => i.state === "saved");

/** Batch body for POST /api/community/{code}/reports. The id makes every retry safe. */
export const batch = (items: Item[], now: number) =>
  waiting(items).slice(0, 25).map((i) => ({ ...i.payload, client_id: i.client_id, waited_s: Math.max(0, Math.round((now - i.saved_at) / 1000)) }));

export function applySent(items: Item[], results: Sent[]): Item[] {
  const by = new Map(results.map((r) => [r.client_id, r]));
  return items.map((i) => {
    const r = by.get(i.client_id);
    if (!r || i.state !== "saved") return i;
    if (r.ok && r.id) return { ...i, state: "received", server_id: r.id };
    return r.ok ? i : { ...i, state: "refused", refused: r.error || "Command refused this report" };
  });
}

/** Server truth for reports it already holds. It never upgrades a report the server did not return. */
export function applyMine(items: Item[], mine: Mine[]): Item[] {
  const by = new Map(mine.map((m) => [m.client_id, m]));
  return items.map((i) => {
    const m = by.get(i.client_id);
    return m ? { ...i, state: m.state, server_id: m.id, received: m.received, road_status: m.road_status, outcome: m.outcome } : i;
  });
}

/** Acknowledged only means a person saw it. The road or need stays unresolved until something settles it. */
export function stage(item: Item): Stage {
  if (item.state !== "received" && item.state !== "acknowledged") return item.state;
  if (item.payload.kind === "road" && item.road_status && item.road_status !== "unresolved") return "resolved";
  if (item.state === "received") return "received";
  return item.payload.kind === "checkin" ? "acknowledged" : "unresolved";
}

export function parseItems(raw: string | null): Item[] {
  try {
    const value = JSON.parse(raw || "[]");
    return Array.isArray(value) ? value.filter((i) => i && typeof i.client_id === "string" && i.payload && typeof i.saved_at === "number") : [];
  } catch {
    return [];
  }
}
