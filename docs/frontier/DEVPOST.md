# Devpost draft

**Name:** SOSora
**Tagline:** In a disaster, find the unknown that matters most.
**Track:** SHIP
**Website:** https://sosora-frontier26.vercel.app
**Code:** https://github.com/jiasahe/sosora-frontier26
**Video:** _add your link_

**Short description:** After a disaster, reports conflict and there are never enough people to check them all. SOSora works out which unconfirmed road would tell you the most about who can still be reached, and never tells a waiting resident that "saved" means "help is coming."

## The problem

After a flood, one person says a bridge is out and another says it is clear. Coordinators have more uncertain roads than people to check them. Checking the most-reported road first feels sensible, but it can waste a trip. Meanwhile, residents without signal cannot tell whether anyone received their request.

## Inspiration

In 2024, Hurricane Helene knocked out phone service and damaged thousands of road and bridge sites in western North Carolina (sources are in our README). When reports are late, missing or contradictory, someone has to choose which road to check first. We asked: if you can only check four, which four?

## What it does

SOSora is an all-hazards exercise platform with three connected parts.

- **Community** is a web page any resident can open, in English or Spanish. It saves reports offline and shows their true status: saved, received, seen by a person, or still unresolved.
- **Command** collects those reports, flags duplicates, old news and contradictions, and shows who is reachable, uncertain or cut off on a real road map.
- **The Intelligence Priority Engine** ranks which unconfirmed road to check next. It works out who could be reached in every combination of open and blocked roads, then finds the answer that would settle the most.

A person approves every finding before it counts. Each exercise ends with an after-action report. Our native iPhone app feeds the same exercise.

In the opening exercise, the most-reported bridge affects 0 households. The top-ranked one decides access for 8.

## Who it could help

It is built for emergency volunteers, small county teams and schools that run preparedness drills. They can practise choosing under pressure, see what each choice would have changed, and leave with a list of bridges that need a backup plan. It runs in a browser, so there is nothing to install.

It is an exercise tool today. It has not been used in a real emergency.

## What is AI, what is math, and what a person decides

- **AI:** in the original radio desk, a language model turns radio speech into a structured report. The public demo replays saved model responses and labels them as saved.
- **Math:** the priority ranking is calculated from the road map. It makes no AI calls.
- **People:** a person approves or holds every finding.

## How we built it

The backend is Python, FastAPI and NetworkX on an OpenStreetMap graph with 86,254 road edges. The frontend is Next.js and MapLibre. The phone app is SwiftUI.

The ranking uses mutual information, measured in bits. We avoid thousands of map searches by searching once from the base and once from each uncertain road, then reusing the results.

## Results

We compared our ranking with first in, first out and random order under 7 simulated conditions, with 120 scenarios each and 4 checks per scenario.

- With concentrated damage, wrong access calls fell from 6.12 households out of 60 to **0.17**, compared with **3.97** for both alternatives. We added this condition after our first run, because the original ones were too easy.
- **Usually it makes no difference.** Ties were the most common result in 6 of 7 conditions.
- When 15% of field checks were wrong, it lost to first in, first out in 21 of 120 concentrated scenarios.

These are simulations, not evidence from real disasters.

## Challenges

- Our first benchmark was too easy to prove anything. We kept those results and added harder ones, labelled as added later.
- "Sent" is a dangerous word. We separated saved, received, seen and resolved so that no screen suggests help is coming when it is not.
- We found a bug in our own earlier sync: the iPhone never showed that a request had been acknowledged. It does now.

## What we learned

The loudest report is often not the most useful one. A road that matters to nobody today can become critical once its backup fails.

## What's next

Review with emergency managers and fluent Spanish speakers, correlated damage, unreliable checks, and planning several checks together.

## Built with

`python` `fastapi` `networkx` `sqlite` `websockets` `typescript` `next.js` `react` `maplibre` `swift` `swiftui` `openstreetmap` `nemotron` `faster-whisper` `raspberry-pi` `render` `vercel` `claude-code`

Nemotron, faster-whisper and the Raspberry Pi belong to the original October project.

## Tools, data and AI we used

| What | Used for |
|---|---|
| OpenStreetMap (© contributors, retrieved 17 October 2026) | Road map |
| OpenFreeMap / MapLibre | Map display |
| NetworkX | Road graph |
| NVIDIA Nemotron, NeMo Gym, vLLM | Original radio desk and its model tests |
| faster-whisper | Original speech-to-text |
| Claude Code (Anthropic) | Helped write the FRONTIER//26 code, tests, documents and video edit |

## What is new, and what already existed

**October 2026, before this challenge:** road graph and routing, AI radio desk, evidence rules, native iPhone app, Raspberry Pi beacon, and the first public demo.

**New for FRONTIER//26:** the Intelligence Priority Engine, Command, Community (offline, English and Spanish), the shared exercise that links them to the iPhone app, five more incident types, the benchmark, and the after-action report.

Full list: [`DISCLOSURE.md`](DISCLOSURE.md).

## Team

- **Jia Saheta:** _confirm your role, for example: project lead, product and engineering for FRONTIER//26_
- **Ria Saheta:** co-creator of the original October 2026 SOSora. _Confirm whether Ria is also entering FRONTIER//26, and their role._

## Limits

Everything in the exercise is simulated except the road map. SOSora does not contact 911, dispatch anyone, confirm that a road is safe, guarantee delivery, or predict hazards.

---

## Before you submit

- [ ] Add the video link above.
- [ ] Confirm the names and roles under Team.
- [ ] If anyone on the team is under 18, get a parent or guardian's permission. The rules require it.
- [ ] Ask a fluent Spanish speaker to check `frontend/lib/i18n.ts` when you can.

**Images to upload, in order:** see `submission/screenshots/`.
