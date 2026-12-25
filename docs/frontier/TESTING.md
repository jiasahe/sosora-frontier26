# Tests and results

Run on 24 December 2026 on one Mac. Files are in [`evidence/`](evidence/).

| Check | Result | Evidence |
|---|---|---|
| Backend tests | **79 passed**, 0 failed (42 original, 37 new) | `backend_*.xml` |
| Frontend unit tests | **26 passed**, 0 failed (18 original, 8 new) | `frontend_tests.txt` |
| Full demo in Chrome | **16 of 16** | `browser_check.json` |
| Hosted entry point, full exercise over HTTP and WebSocket | **15 of 15** | `smoke_hosted_entrypoint.json` |
| iPhone app build, source unchanged | Succeeded, 0 errors | below |
| iPhone app with Command, by hand in the simulator | Worked | `screenshots/ios-1` to `ios-3` |

## Run them

```bash
cd backend && .venv/bin/python -m pytest -q
```

```bash
cd frontend && node --test tests/*.cjs && npx tsc --noEmit
```

With the API and site running:

```bash
node scripts/frontier/browser_check.mjs
```

## What the browser test covers

It plays the whole exercise. It cuts the resident page's network, reloads it, saves a report, confirms Command does not have it, reconnects, and watches it arrive. It also checks for sideways scrolling at 375, 768 and 1024 px, a name on every control, and page errors.

## iPhone check

iPhone 17 simulator, iOS 26.5:

1. Saved a request while the server was unreachable. The app showed **Queued**.
2. Set the server address. The request reached Command and appeared as a point on the map. The app showed **Received**.
3. Acknowledged it in Command. The app showed **Acknowledged**, once.
4. Reported Warren Wilson Road blocked. Command listed it as a separate stretch, because the app's road is not the bridge.

## Not tested

- a physical iPhone, Safari, Firefox, or a screen reader used by a person
- the Docker image, or any deployed copy
- many people using one server at once
- the exercise with emergency managers or residents
