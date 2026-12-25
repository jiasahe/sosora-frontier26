/**
 * Drives real Chrome through the full demo, with no test framework to install.
 *   node scripts/frontier/browser_check.mjs [--site http://localhost:3000] [--shots docs/frontier/screenshots] [--output result.json]
 * Needs the frontend and backend running, Node 22+ and Google Chrome (or CHROME=/path/to/chrome).
 */
import { spawn } from "node:child_process";
import { mkdtempSync, mkdirSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const arg = (name, fallback) => { const i = process.argv.indexOf(`--${name}`); return i > 0 ? process.argv[i + 1] : fallback; };
const site = arg("site", "http://localhost:3000"), shots = arg("shots", null), output = arg("output", null);
const profile = mkdtempSync(join(tmpdir(), "sosora-check-"));
if (shots) mkdirSync(shots, { recursive: true });
const chrome = spawn(process.env.CHROME ?? "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
  ["--headless=new", "--remote-debugging-port=0", `--user-data-dir=${profile}`, "--no-first-run", "--hide-scrollbars", "--enable-unsafe-swiftshader", "--lang=en-US", "about:blank"], { stdio: ["ignore", "ignore", "pipe"] });
const endpoint = await new Promise((resolve, reject) => {
  let text = "";
  chrome.stderr.on("data", (d) => { text += d; const hit = text.match(/ws:\/\/\S+/); if (hit) resolve(hit[0]); });
  setTimeout(() => reject(new Error("Chrome did not start")), 20000);
});
const socket = new WebSocket(endpoint);
await new Promise((r) => { socket.onopen = r; });
let id = 0;
const pending = new Map(), errors = [];
const send = (method, params = {}, sessionId) => new Promise((resolve, reject) => { pending.set(++id, { resolve, reject, method }); socket.send(JSON.stringify({ id, method, params, sessionId })); });
socket.onmessage = ({ data }) => {
  const m = JSON.parse(data);
  if (m.id) { const p = pending.get(m.id); pending.delete(m.id); m.error ? p.reject(new Error(`${p.method}: ${m.error.message}`)) : p.resolve(m.result); }
  else if (m.method === "Runtime.exceptionThrown") errors.push(m.params.exceptionDetails.exception?.description ?? m.params.exceptionDetails.text);
};
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function open(url, width, height, mobile = false) {
  const { targetId } = await send("Target.createTarget", { url: "about:blank" });
  const { sessionId } = await send("Target.attachToTarget", { targetId, flatten: true });
  const cdp = (method, params) => send(method, params, sessionId);
  await Promise.all([cdp("Page.enable"), cdp("Runtime.enable"), cdp("Network.enable")]);
  const page = {
    cdp,
    size: (w, h, m) => cdp("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 2, mobile: m }),
    goto: async (to) => { await cdp("Page.navigate", { url: to }); await sleep(500); },
    eval: async (expression) => { const r = await cdp("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true }); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description); return r.result.value; },
    until: async (expression, what, ms = 20000) => { const end = Date.now() + ms; while (Date.now() < end) { try { if (await page.eval(expression)) return true; } catch { /* page is loading */ } await sleep(150); } throw new Error(`Timed out waiting for ${what}`); },
    has: (text, ms) => page.until(`document.body.innerText.includes(${JSON.stringify(text)})`, `"${text}"`, ms),
    click: async (text, scope = "body") => {
      const find = `[...document.querySelector(${JSON.stringify(scope)}).querySelectorAll('button,a')].find((b) => b.innerText.trim().startsWith(${JSON.stringify(text)}) && !b.disabled)`;
      await page.until(`!!${find}`, `button "${text}"`);
      await page.eval(`${find}.click()`);
    },
    shot: async (name) => { if (!shots) return; const { data } = await cdp("Page.captureScreenshot", { format: "png" }); writeFileSync(join(shots, `${name}.png`), Buffer.from(data, "base64")); },
    text: () => page.eval("document.body.innerText"),
    offline: (off) => cdp("Network.emulateNetworkConditions", { offline: off, latency: 0, downloadThroughput: -1, uploadThroughput: -1 }),
  };
  await page.size(width, height, mobile);
  await page.goto(url);
  return page;
}

const checks = [];
const check = (name, passed, detail = "") => { checks.push({ check: name, passed: !!passed, detail: String(detail) }); console.log(`${passed ? "PASS" : "FAIL"} ${name}${detail === "" ? "" : `  (${detail})`}`); };
let failure = null;
try {
  const command = await open(site, 1440, 900);
  await command.has("Calculated from the real road map");
  await command.shot("01-start");
  await command.click("Start the exercise");
  await command.has("What should we find out next?");
  await command.until("document.querySelector('.fx-map-canvas')?.dataset.ready === 'true' && document.querySelectorAll('.mk-home').length === 24", "map markers");
  await sleep(4000);
  const code = await command.eval("new URL(location.href).searchParams.get('x')");
  check("Command opens with a map, 24 households and 9 roads", (await command.eval("document.querySelectorAll('.fx-roads > li').length")) === 9, code);
  await command.shot("02-command-opening");

  await command.click("1\nWarren Wilson", ".fx-roads");
  await command.click("If blocked");
  await command.has("If Warren Wilson Road bridge is blocked");
  await sleep(2500);
  check("blocked preview shows households losing every route", /8\s*No route/.test(await command.text()));
  await command.shot("03-what-if-blocked");

  const phone = await open(`${site}/community?x=${code}`, 390, 844, true);
  await phone.has("I'm safe");
  await phone.eval("navigator.serviceWorker.ready.then(() => true)");
  await phone.goto(`${site}/community?x=${code}`);
  await phone.has("I'm safe");
  await sleep(1000);
  await phone.shot("04-community-home");
  await phone.offline(true);
  await phone.goto(`${site}/community?x=${code}`);
  await phone.has("No connection");
  check("Community reopens with the network cut", (await phone.text()).includes("Reports stay on this phone"));
  await phone.click("Report a road");
  await phone.click("Blocked");
  await phone.click("Save on this phone");
  await phone.has("Saved on this phone");
  check("offline report says Command does not have it", (await phone.text()).includes("Command does not have this yet."));
  check("Command has not received it", !(await command.text()).includes("Shope Creek"));
  await phone.eval("document.querySelector('.cm-reports').scrollIntoView({block:'center'})");
  await phone.shot("05-community-saved-offline");
  await phone.offline(false);
  await phone.has("Received by Command", 30000);
  check("reconnecting delivers it without another tap", true);
  await command.click("Now");
  await command.has("Shope Creek Road bridge");
  check("it appears in Command live and becomes an open question", true);

  await command.click("Send a field check");
  await command.has("If approved");
  await sleep(2000);
  check("a finding waits for a person", (await command.text()).includes("nothing is recorded until you approve"));
  await command.shot("06-approve-finding");
  await command.click("Approve");
  await command.has("Why the ranking changed");
  await sleep(2500);
  check("approval recalculates the ranking and delayed reports arrive", (await command.text()).includes("delayed reports arrived"));
  await command.shot("07-ranking-changed");
  await command.eval("[...document.querySelectorAll('.fx-feed li')].find((l) => l.innerText.includes('Shope Creek')).querySelector('.fx-btn').click()");
  await phone.has("Still unresolved", 15000);
  check("resident sees seen-but-unresolved after acknowledgement", (await phone.text()).includes("It has not been settled."));
  await phone.click("Español");
  await sleep(500);
  await phone.eval("document.querySelector('.cm-reports').scrollIntoView({block:'center'})");
  await phone.shot("08-community-spanish-unresolved");

  for (let left = 3; left > 0; left--) {
    await command.eval("document.querySelector('.fx-roads > li:first-child button').click()");
    await command.click("Send a field check");
    await command.has("If approved");
    while ((await command.text()).includes("If approved")) {
      if ((await command.text()).includes("Road crew update")) { await sleep(1500); await command.shot("09-road-crew-update"); }
      const heading = await command.eval("document.querySelector('.fx-decision h1').innerText");
      await command.click("Approve");
      await command.until(`document.querySelector('.fx-decision h1')?.innerText !== ${JSON.stringify(heading)}`, "the decision to be recorded");
      await sleep(700);
    }
  }
  await command.has("No checks left");
  await sleep(2500);
  await command.shot("10-command-final");
  await command.click("End exercise");
  await command.click("Open report");
  await command.has("How the choices compare");
  check("after-action compares strategies", (await command.text()).includes("First in, first out"));
  await sleep(500);
  await command.shot("11-after-action");
  if (shots) { const { data } = await command.cdp("Page.printToPDF", { printBackground: true }); writeFileSync(join(shots, "after-action-example.pdf"), Buffer.from(data, "base64")); }
  await command.goto(`${site}/evaluation`);
  await command.has("Does ranking by information value help?");
  await sleep(700);
  check("evaluation shows failures", (await command.text()).includes("made fewer mistakes:"));
  await command.shot("12-evaluation");

  const overflow = [];
  for (const [w, h] of [[375, 812], [768, 1024], [1024, 768]]) for (const path of ["/", `/command?x=${code}`, `/community?x=${code}`, `/after-action?x=${code}`, "/evaluation"]) {
    await command.size(w, h, w < 700);
    await command.goto(site + path);
    await sleep(900);
    const wide = await command.eval("document.documentElement.scrollWidth - innerWidth");
    if (wide > 1) overflow.push(`${path.split("?")[0]} at ${w}: ${wide}px`);
  }
  check("no page scrolls sideways at 375, 768 or 1024 px", !overflow.length, overflow.join("; "));
  const unnamed = [];
  for (const path of ["/", `/command?x=${code}`, `/community?x=${code}`, "/evaluation"]) {
    await command.goto(site + path);
    await sleep(1200);
    const { nodes } = await command.cdp("Accessibility.getFullAXTree");
    unnamed.push(...nodes.filter((n) => !n.ignored && ["button", "link", "textbox", "combobox", "checkbox"].includes(n.role?.value) && !n.name?.value).map((n) => `${path}:${n.role.value}`));
  }
  check("every control has an accessible name", !unnamed.length, unnamed.join(", "));
  await command.size(1440, 900, false);
  await command.goto(`${site}/radio`);
  await command.until("document.body.innerText.includes('Incident log')", "the original radio desk", 40000);
  check("the original radio desk still opens", true);
  check("no uncaught page errors", !errors.length, errors.slice(0, 3).join(" | "));
} catch (error) {
  failure = String(error);
  check("run completed", false, failure);
}
const failed = checks.filter((c) => !c.passed).length;
if (output) writeFileSync(output, JSON.stringify({ run_at_utc: new Date().toISOString(), site, passed: checks.length - failed, failed, checks }, null, 2) + "\n");
console.log(`${checks.length - failed} passed, ${failed} failed`);
chrome.kill();
await sleep(500);
rmSync(profile, { recursive: true, force: true, maxRetries: 5, retryDelay: 300 });
process.exit(failed ? 1 : 0);
