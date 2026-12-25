# What existed before, what is new, and who did it

## Before FRONTIER (17–26 October 2026)

SOSora was built at a hackathon on 17–18 October 2026 and prepared for the Congressional App Challenge on 26 October. It is credited to Jia Saheta and Ria Saheta. The git history shows three accounts: `peanutz28`, `jiasahe` and `ksaheta`. That work includes:

- the road graph and routing engine (OpenStreetMap, Swannanoa, North Carolina)
- the radio desk: radio reports parsed by a tool-calling AI model, checked by code
- evidence rules, trust rules and operator review
- the native iPhone app, with offline storage and sync
- the Raspberry Pi Beacon, model benchmarks and fine-tuning experiments
- the original public demo, which this work did not touch

## New for FRONTIER//26 (24 December 2026, branch `frontier26`)

- Intelligence Priority Engine
- SOSora Command, the exercise dashboard with human approval
- SOSora Community, a resident web page in English and Spanish that works offline
- the exercise linking Community, Command and the iPhone app
- six incident types that share one engine
- the benchmark, Evaluation page and after-action report
- 37 new backend tests, 8 new frontend tests, and a full browser test

**Changes to original files.** The original dashboard moved from `/` to `/radio`. The server now copies iPhone reports into a linked exercise. It also returns the phone's own request ID: before this, the phone never showed "Acknowledged" and could list a request twice. It also prepares the road map at startup, so the first visitor does not wait. The iPhone app's source code is unchanged.

## AI assistance

- **Building:** the FRONTIER additions, including code, tests, interface text and these documents, were written with Claude Code (Anthropic), directed by the entrant. The October work also used AI coding tools; see the original documents in `docs/`.
- **Demo video:** Claude Code recorded the screens, edited the video and drafted the voiceover script. The narration is the entrant's own. The opening news clip, the phone-in-hand clip and the Beacon photo come from the October video. The news clip is a dramatization and is labelled that way.
- **In the product:** the FRONTIER exercise makes no AI model calls. Its rankings are calculated from the graph. The original radio desk uses an AI model to parse radio text. In the demo it replays **cached** model output and labels it so.
- **Translation:** the Spanish text has not been reviewed by a fluent speaker as part of this work.

## What we do not claim

- no real dispatch, 911 or emergency-service connection
- no validated road safety or guaranteed delivery
- no real-world impact, users or field trials
- no hazard prediction

Every household, report, road state and time in the exercise is synthetic. The road map is real: © OpenStreetMap contributors, retrieved 17 October 2026.
