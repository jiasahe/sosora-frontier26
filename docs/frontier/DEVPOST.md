# Devpost draft

**Name:** SOSora
**Tagline:** In a disaster, find the unknown that matters most.

## Inspiration

In 2024, Hurricane Helene knocked out phone service and damaged thousands of road and bridge sites in western North Carolina (sources are in our README). When reports are late, missing or contradictory, someone has to choose which road to check first. We asked: if you can only check four, which four?

## What it does

SOSora is an all-hazards exercise platform with three connected parts.

- **Community** is a web page any resident can open, in English or Spanish. It saves reports offline and shows their true status: saved, received, seen by a person, or still unresolved.
- **Command** collects those reports, flags duplicates, old news and contradictions, and shows who is reachable, uncertain or cut off on a real road map.
- **The Intelligence Priority Engine** ranks which unconfirmed road to check next. It works out who could be reached in every combination of open and blocked roads, then finds the answer that would settle the most.

A person approves every finding before it counts. Each exercise ends with an after-action report. Our native iPhone app feeds the same exercise.

In the opening exercise, the most-reported bridge affects 0 households. The top-ranked one decides access for 8.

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

Python, FastAPI, NetworkX, SQLite, TypeScript, Next.js, React, MapLibre, SwiftUI, OpenStreetMap

## Disclosure

SOSora began as an October 2026 hackathon project. The engine, Community, Command, exercise, benchmark and after-action report are new for FRONTIER//26. They were built with AI assistance from Claude Code. The exercise itself makes no AI model calls. The original radio desk uses an AI model and replays labelled, cached output in the demo. Details: `docs/frontier/DISCLOSURE.md`.

---

## Before you submit

- [ ] Read the event rules on work that existed before the event, team size and video length. We could not find them online.
- [ ] Check whether the AI track requires a live AI model. The new exercise does not call one.
- [ ] Confirm how each collaborator wants to be named, and that everyone agrees to this entry.
- [ ] Ask a fluent Spanish speaker to check `frontend/lib/i18n.ts`.
- [ ] Add the live link, repository link and video.

**Suggested images:** `01-start`, `03-what-if-blocked`, `07-ranking-changed`, `05-community-saved-offline`, `ios-3-acknowledged`, `12-evaluation`
