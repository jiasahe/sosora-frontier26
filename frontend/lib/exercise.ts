import { API_BASE, api } from "@/lib/api";

export type Access = "reachable" | "uncertain" | "cut_off";
export type Counts = Record<Access, number>;
export type LocalText = { en: string; es: string };
export type RoadReport = {
  id: string; kind: "road" | "checkin" | "assistance"; channel: "web" | "ios"; reporter: string;
  road_id?: string | null; household_id?: string | null; condition?: "blocked" | "passable" | "unknown" | null;
  status?: string | null; needs?: string[]; note: string; note_en?: string; lang: string; cause?: string | null;
  observed: string; received: string; state: "received" | "acknowledged"; duplicate_of: string | null;
  held_offline: boolean; outcome: "agrees" | "conflicts" | null; simulated: boolean; stale: boolean;
};
export type RoadMove = { road_id: string; from_rank: number | null; to_rank: number; from_value: number | null; to_value: number; reason: string };
export type Road = {
  id: string; name: string; lon: number; lat: number; lines: [number, number][][];
  status: "unresolved" | "open" | "blocked"; basis: string | null; checked: boolean; held_assessment: string | null;
  evidence: { blocked: number; passable: number; flags: string[]; report_ids: string[]; counts: Record<string, number> };
  rank?: number; value?: number; blocked_weight?: number; pivotal?: string[]; alone?: string[];
  depends_on?: { road_id: string; value_if_open: number; value_if_blocked: number }[];
  if_open?: number[]; if_blocked?: number[]; rank_range?: [number, number]; move?: RoadMove | null;
};
export type Household = { id: string; place: string; lon: number; lat: number; people: number; native: boolean; weight: number; status: Access; request: boolean };
export type Assessment = {
  id: string; road_id: string; finding: "open" | "blocked"; source: string; basis: string; status: "pending" | "approved" | "held";
  before: Counts; after: Counts; bits_before: number; bits_after: number; changed: { household_id: string; from: Access; to: Access }[];
};
export type ExerciseState = {
  id: string; revision: number; hazard: { id: string; label: LocalText; stale_after_min: number }; seed: number; clock: string;
  budget: number; checks_used: number; checks: { road_id: string; rank_when_chosen: number; ranked_roads: number; finding: string }[];
  finished: boolean; base: { lon: number; lat: number }; households: Household[]; household_order: string[]; counts: Counts;
  total_bits: number; method: string; states: number; roads: Road[]; reports: RoadReport[]; assessments: Assessment[];
  log: { id: number; clock: string; kind: string; text: string }[];
  rank_log: { clock: string; cause: string; changes: RoadMove[] }[];
  assumptions: Record<string, string>; native_linked: boolean; hosted: boolean;
};

export type Curve = { errors: number; settled: number; bits: number };
export type StrategyKey = "value" | "fifo" | "random";
export type AfterAction = {
  exercise: { id: string; hazard: string; seed: number; created_at: string; started: string; ended: string; finished: boolean };
  summary: { counts: Counts; households: number; bits: number; start_bits: number; checks_used: number; budget: number; reports: number; live_reports: number };
  places: Record<string, string>;
  unresolved: { road_id: string; name: string; value: number; households: string[]; flags: string[]; awaiting_review: boolean }[];
  confirmed: { road_id: string; name: string; status: string; basis: string }[];
  dependencies: { sole: { road_id: string; name: string; households: string[] }[]; pairs: { names: string[]; households: string[] }[] };
  decisions: { id: string; name: string; clock: string; finding: string; source: string; basis: string; status: string; before: Counts; after: Counts;
    evidence: { id: string; condition: string; reporter: string; observed: string; outcome: string | null; duplicate_of: string | null }[];
    check: { rank_when_chosen: number; ranked_roads: number } | null }[];
  comparison: null | {
    households: number; budget: number; descriptions: Record<StrategyKey, string>; road_states: Record<string, string>;
    strategies: { value: { picks: string[]; curve: Curve[] }; fifo: { picks: string[]; curve: Curve[] }; random: { runs: number; curve: Curve[] }; coordinator: { picks: string[]; final: Curve } };
  };
  improvements: string[]; limitations: string[]; log: { id: number; clock: string; kind: string; text: string }[];
};
export type Versus = { mean_difference: number; ci95: [number, number]; win: number; tie: number; loss: number };
export type Evaluation = {
  generated_at: string; command: string;
  design: { scenarios_per_family: number; households: number; budget: number; random_runs_per_scenario: number; p_blocked: number; report_accuracy: number; uncertain_roads: number; uncertain_roads_concentrated: number };
  strategies: Record<StrategyKey, string>;
  cells: Record<string, { label: string; about: string; added_after_first_run: boolean; scenarios: number; curves: Record<StrategyKey, Curve[]>; versus: Record<"fifo" | "random", Versus>; losses_to_fifo: number[] }>;
};

export const ACCESS: Record<Access, { label: string; long: string }> = {
  reachable: { label: "Reachable", long: "A route exists in every plausible case" },
  uncertain: { label: "Uncertain", long: "Depends on a road nobody has confirmed" },
  cut_off: { label: "No route", long: "No route in any plausible case" },
};
export const FLAG: Record<string, string> = {
  contradictory: "Reports conflict", stale: "Has old reports", duplicate: "Has duplicates", incomplete: "Condition not seen",
};

/** Matches status_of() in backend/app/frontier/priority.py. */
export const statusOf = (weight: number): Access => (weight >= 1 - 1e-9 ? "reachable" : weight <= 1e-9 ? "cut_off" : "uncertain");

export type Preview = "now" | "open" | "blocked";
/** Household status under a what-if answer. All numbers come from the engine. */
export function previewStatuses(state: ExerciseState, road: Road | null, preview: Preview): Record<string, Access> {
  const weights = preview === "open" ? road?.if_open : preview === "blocked" ? road?.if_blocked : null;
  return Object.fromEntries(state.households.map((h, i) => [h.id, weights ? statusOf(weights[i]) : h.status]));
}
export function countStatuses(statuses: Record<string, Access>): Counts {
  const out: Counts = { reachable: 0, uncertain: 0, cut_off: 0 };
  for (const status of Object.values(statuses)) out[status] += 1;
  return out;
}

const homes = (n: number) => `${n} household${n === 1 ? "" : "s"}`;
/** One plain sentence on why a road ranks where it does, from calculated fields only. */
export function whyItMatters(road: Road, name: (id: string) => string): string {
  const affected = road.pivotal?.length ?? 0;
  if (!affected) return "Checking this road cannot change anyone's calculated access. Every household it serves has another way.";
  const partner = road.depends_on?.find((d) => d.value_if_blocked > d.value_if_open + 0.05);
  if (!road.alone?.length && partner) return `Backup for ${name(partner.road_id)}. If both are blocked, ${homes(affected)} lose every route.`;
  const nested = road.depends_on?.find((d) => d.value_if_open > d.value_if_blocked + 0.05);
  const base = `The only modelled route for ${homes(affected)}.`;
  return nested && (nested.value_if_blocked < 0.05) ? `${base} It only matters if ${name(nested.road_id)} is open.` : base;
}

export type Step = { n: number; text: string; tone: "act" | "wait" | "done" };
/** The one thing to do next, so a first-time user never needs instructions. */
export function nextStep(state: ExerciseState): Step {
  const left = state.budget - state.checks_used;
  if (state.finished) return { n: 4, text: "Exercise complete. Open the after-action report to compare your choices.", tone: "done" };
  if (state.assessments.some((a) => a.status === "pending")) return { n: 3, text: "A finding is waiting for you. The map previews it, but nothing is recorded until you approve.", tone: "act" };
  if (!state.checks_used) return { n: 1, text: `You can check only ${left} of ${state.roads.length} reported roads. Which answer would tell you the most?`, tone: "act" };
  if (left) return { n: 2, text: `The ranking was recalculated. ${left} check${left === 1 ? "" : "s"} left.`, tone: "act" };
  return { n: 4, text: "No checks left. End the exercise to see how your choices compare.", tone: "act" };
}

export const post = <T,>(path: string, body: unknown) => api<T>(path, { method: "POST", body: JSON.stringify(body) });
export const createExercise = (hazard: string) => post<ExerciseState>("/api/exercise", { hazard });
export const socketUrl = (code: string) => `${API_BASE.replace(/^http/, "ws")}/ws/exercise/${code}`;

export function codeFromUrl(): string | null {
  const raw = new URLSearchParams(window.location.search).get("x")?.trim().toUpperCase();
  return raw && /^[0-9A-Z]{6}$/.test(raw) ? raw : null;
}
