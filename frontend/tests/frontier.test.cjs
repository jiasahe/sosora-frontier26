const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const ts = require("typescript");
const load = (file) => {
  const source = fs.readFileSync(path.join(__dirname, "..", file), "utf8").replace(/^import .*@\/lib\/api";$/m, 'const API_BASE="http://x", api=()=>{};');
  const js = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } }).outputText;
  return import("data:text/javascript;base64," + Buffer.from(js).toString("base64"));
};
const outbox = load("lib/outbox.ts"), exercise = load("lib/exercise.ts");
const road = { kind: "road", road_id: "beverly", condition: "blocked", lang: "en" };

test("a saved report is never shown as received until Command returns an id", async () => {
  const { newItem, applySent, applyMine, stage } = await outbox;
  const items = [newItem(road, 0, "a"), newItem(road, 0, "b"), newItem(road, 0, "c")];
  assert.deepEqual(items.map(stage), ["saved", "saved", "saved"]);
  const sent = applySent(items, [{ client_id: "web-a", ok: true, id: "R9" }, { client_id: "web-b", ok: true }, { client_id: "web-c", ok: false, error: "ended" }]);
  assert.deepEqual(sent.map(stage), ["received", "saved", "refused"]);
  assert.deepEqual(applyMine(items, []).map(stage), ["saved", "saved", "saved"]);
});

test("retries keep the same id and report how long the device held them", async () => {
  const { newItem, batch } = await outbox;
  const item = newItem(road, 1000, "a");
  assert.deepEqual(batch([item], 61000), batch([item], 61000));
  assert.equal(batch([item], 61000)[0].waited_s, 60);
  assert.equal(batch([{ ...item, state: "received" }], 61000).length, 0);
});

test("acknowledged is not resolved", async () => {
  const { newItem, applyMine, stage } = await outbox;
  const mine = (over) => [{ client_id: "web-a", id: "R1", state: "acknowledged", received: "08:00", road_status: "unresolved", outcome: null, ...over }];
  assert.equal(stage(applyMine([newItem(road, 0, "a")], mine())[0]), "unresolved");
  assert.equal(stage(applyMine([newItem(road, 0, "a")], mine({ road_status: "blocked" }))[0]), "resolved");
  assert.equal(stage(applyMine([newItem({ kind: "assistance", lang: "en" }, 0, "a")], mine({ road_status: null }))[0]), "unresolved");
  assert.equal(stage(applyMine([newItem({ kind: "checkin", lang: "en" }, 0, "a")], mine({ road_status: null }))[0]), "acknowledged");
});

test("damaged local storage cannot crash the page or invent reports", async () => {
  const { parseItems } = await outbox;
  assert.deepEqual(parseItems("{oops"), []);
  assert.deepEqual(parseItems('[{"client_id":1},null]'), []);
});

test("map preview uses engine weights and three honest categories", async () => {
  const { previewStatuses, countStatuses } = await exercise;
  const state = { households: [{ id: "a", status: "uncertain" }, { id: "b", status: "reachable" }] };
  const r = { if_open: [1, 1], if_blocked: [0, 0.4] };
  assert.deepEqual(previewStatuses(state, r, "blocked"), { a: "cut_off", b: "uncertain" });
  assert.deepEqual(countStatuses(previewStatuses(state, r, "open")), { reachable: 2, uncertain: 0, cut_off: 0 });
  assert.deepEqual(previewStatuses(state, null, "now"), { a: "uncertain", b: "reachable" });
});

test("explanations state redundancy, nesting and irrelevance", async () => {
  const { whyItMatters } = await exercise;
  const name = (id) => id.toUpperCase();
  assert.match(whyItMatters({ pivotal: [] }, name), /cannot change/);
  assert.match(whyItMatters({ pivotal: ["a"], alone: [], depends_on: [{ road_id: "x", value_if_open: 0, value_if_blocked: 1 }] }, name), /Backup for X. If both are blocked, 1 household /);
  assert.match(whyItMatters({ pivotal: ["a", "b"], alone: ["a", "b"], depends_on: [{ road_id: "x", value_if_open: 1, value_if_blocked: 0 }] }, name), /only matters if X is open/);
});

test("next step always follows the exercise state", async () => {
  const { nextStep } = await exercise;
  const base = { budget: 4, checks_used: 0, roads: Array(9), assessments: [], finished: false };
  assert.equal(nextStep(base).n, 1);
  assert.equal(nextStep({ ...base, checks_used: 1, assessments: [{ status: "pending" }] }).n, 3);
  assert.match(nextStep({ ...base, checks_used: 3 }).text, /1 check left/);
  assert.match(nextStep({ ...base, checks_used: 4 }).text, /No checks left/);
  assert.equal(nextStep({ ...base, finished: true }).tone, "done");
});

test("every resident phrase exists in English and Spanish", async () => {
  const { COPY } = await load("lib/i18n.ts");
  assert.deepEqual(Object.keys(COPY.en).sort(), Object.keys(COPY.es).sort());
  for (const key of Object.keys(COPY.en)) assert.ok(COPY.es[key].trim() && COPY.en[key].trim(), key);
  assert.match(COPY.en.savedNote, /not/i);
  assert.match(COPY.es.savedNote, /no/i);
});
