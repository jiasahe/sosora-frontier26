"""Play one full FRONTIER exercise against a running server and record what happened.

    backend/.venv/bin/python scripts/frontier/smoke.py --base http://127.0.0.1:8000 [--origin https://site] [--output result.json]
"""
import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx
from websockets.sync.client import connect


def main(base: str, origin: str | None, output: str | None) -> int:
    base, checks, timings = base.rstrip("/"), [], {}
    client = httpx.Client(base_url=base, timeout=90, headers={"Origin": origin} if origin else {})

    def check(name: str, passed: bool, detail=""):
        checks.append({"check": name, "passed": bool(passed), "detail": str(detail)})
        print(("PASS " if passed else "FAIL ") + name + (f"  ({detail})" if detail != "" else ""))

    def call(method: str, path: str, body=None):
        start = time.perf_counter()
        response = client.request(method, path, json=body)
        key = f"{method} {path.replace(code, '{code}') if code else path}"
        timings[key] = max(timings.get(key, 0), round(time.perf_counter() - start, 3))
        return response

    code = ""
    health = call("GET", "/health")
    check("original health endpoint", health.status_code == 200)
    first = call("POST", "/api/exercise", {})
    ex = first.json()
    code = ex["id"]
    if origin:
        check("CORS allows the site", first.headers.get("access-control-allow-origin") in (origin, "*"))
    check("exercise opens with every road unresolved", all(r["status"] == "unresolved" for r in ex["roads"]), f"{len(ex['roads'])} roads")
    check("hidden road states are not sent", "truth" not in json.dumps(ex))

    with connect(base.replace("http", "ws", 1) + f"/ws/exercise/{code}", open_timeout=30) as socket:
        body = {"reports": [{"client_id": "web-smoke-0001", "kind": "road", "household_id": "H23", "road_id": "shope-creek",
                             "condition": "blocked", "note": "Smoke test, call 828-555-0100", "lang": "en", "waited_s": 1500}]}
        sent = call("POST", f"/api/community/{code}/reports", body).json()
        check("resident report is received", sent["results"][0]["ok"])
        check("live update is pushed", bool(socket.recv(timeout=30)))
    again = call("POST", f"/api/community/{code}/reports", body).json()
    check("resending does not duplicate it", again["results"][0]["id"] == sent["results"][0]["id"])
    ex = call("GET", f"/api/exercise/{code}").json()
    mine = next(r for r in ex["reports"] if r["id"] == sent["results"][0]["id"])
    check("phone number removed from the note", "0100" not in mine["note"], mine["note"])
    check("status stays received until a person acknowledges", mine["state"] == "received")
    call("POST", f"/api/exercise/{code}/reports/{mine['id']}/acknowledge")
    seen = call("POST", f"/api/community/{code}/mine", {"client_ids": ["web-smoke-0001"]}).json()["reports"][0]
    check("acknowledgement returns to the resident", seen["state"] == "acknowledged" and seen["road_status"] == "unresolved")

    waiting = lambda: next((a for a in ex["assessments"] if a["status"] == "pending"), None)
    before = ex["counts"]
    while ex["checks_used"] < ex["budget"]:
        top = next(r for r in ex["roads"] if r["status"] == "unresolved")
        ex = call("POST", f"/api/exercise/{code}/checks", {"road_id": top["id"]}).json()
        while item := waiting():
            ex = call("POST", f"/api/exercise/{code}/assessments/{item['id']}", {"decision": "approve"}).json()
    ex = call("POST", f"/api/exercise/{code}/finish").json()
    check("exercise finishes within its budget", ex["finished"] and ex["checks_used"] == ex["budget"], f"{before} -> {ex['counts']}")
    report = call("GET", f"/api/exercise/{code}/after-action").json()
    check("after-action compares every strategy", set(report["comparison"]["strategies"]) >= {"coordinator", "value", "fifo", "random"})
    check("after-action text downloads", "SIMULATED" in call("GET", f"/api/exercise/{code}/after-action.md").text)
    check("published benchmark is served", len(call("GET", "/api/evaluation").json()["cells"]) >= 5)
    check("original radio desk state still works", call("GET", "/api/state").status_code == 200)

    failed = [c for c in checks if not c["passed"]]
    result = {"run_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "base": base, "passed": len(checks) - len(failed),
              "failed": len(failed), "checks": checks, "slowest_seconds": timings}
    if output:
        Path(output).write_text(json.dumps(result, indent=2) + "\n")
    print(f"{result['passed']} passed, {result['failed']} failed. Slowest: {max(timings, key=timings.get)} {max(timings.values())}s")
    return bool(failed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", required=True)
    parser.add_argument("--origin")
    parser.add_argument("--output")
    args = parser.parse_args()
    sys.exit(main(args.base, args.origin, args.output))
