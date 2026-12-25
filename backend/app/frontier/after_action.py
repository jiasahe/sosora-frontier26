"""After-action report. Every sentence is computed from the exercise record."""
from __future__ import annotations

from itertools import combinations

from app.frontier import scenario
from app.frontier.exercise import clock
from app.frontier.hazards import NOT_PREDICTED
from app.frontier.strategies import compare_exercise

LIMITATIONS = [
    "All households, reports, road states and times are synthetic. Road geometry is OpenStreetMap, retrieved 17 October 2026.",
    "Reachable means a path exists in the road graph. It does not mean a road is safe, and it is not a travel time.",
    "Roads nobody has reported are treated as open, as the map shows them.",
    "Unresolved roads are treated as independent of each other. Real damage is often correlated.",
    "Working weights come from report counts. They are not calibrated probabilities.",
    "Field checks are treated as accurate. Real checks can be wrong.",
    "Every household counts equally. Medical need does not change the ranking.",
    NOT_PREDICTED,
    "SOSora does not contact 911, dispatch responders, or guarantee message delivery.",
]


def homes(n: int) -> str:
    return f"{n} household{'' if n == 1 else 's'}"


def build(exercise) -> dict:
    s, view = exercise.state, exercise.view()
    names = {r["id"]: r["name"] for r in view["roads"]}
    places = {h["id"]: h["place"] for h in view["households"]}
    unresolved = [{"road_id": r["id"], "name": r["name"], "value": r["value"], "rank": r["rank"], "households": r["pivotal"],
                   "flags": r["evidence"]["flags"], "awaiting_review": bool(r["held_assessment"])}
                  for r in view["roads"] if r["status"] == "unresolved"]

    kernel = exercise.world.kernel(list(s["roads"]), exercise.households)
    everyone = kernel.access(0)
    lost = {r: everyone & ~kernel.access(kernel.mask([r])) for r in s["roads"]}
    sole = [{"road_id": r, "name": names[r], "households": kernel.households(m)} for r, m in lost.items() if m]
    pairs = []
    for a, b in combinations(s["roads"], 2):
        extra = everyone & ~kernel.access(kernel.mask([a, b])) & ~lost[a] & ~lost[b]
        if extra:
            pairs.append({"road_ids": [a, b], "names": [names[a], names[b]], "households": kernel.households(extra)})
    sole.sort(key=lambda d: -len(d["households"]))

    roads = [r for r in s["reports"] if r["kind"] == "road"]
    held = [r["received_min"] - r["observed_min"] for r in roads if r["held_offline"] and r["simulated"]]
    stale = sum(1 for r in roads if s["minute"] - r["observed_min"] > view["hazard"]["stale_after_min"])
    wrong = sum(1 for r in roads if r["outcome"] == "conflicts" and not r["duplicate_of"])
    waiting = [r["id"] for r in s["reports"] if r["kind"] == "assistance" and r["state"] == "received"]
    improvements = []
    for d in sole[:3]:
        improvements.append(f"Plan a second way to reach the {homes(len(d['households']))} that depend{'s' if len(d['households']) == 1 else ''} on {d['name']} alone.")
    for d in pairs:
        improvements.append(f"Treat {d['names'][0]} and {d['names'][1]} as one dependency. Losing both cuts off {homes(len(d['households']))}; losing either alone does not.")
    zero = [names[c["road_id"]] for c in s["checks"] if c["value_when_chosen"] < 0.005]
    if zero:
        improvements.append(f"Before spending a check, ask whether the answer could change anyone's access. It could not for: {', '.join(zero)}.")
    if len(s["checks"]) < s["budget"]:
        improvements.append(f"{s['budget'] - len(s['checks'])} of {s['budget']} field checks were not used.")
    if held:
        improvements.append(f"Practice collecting reports from offline phones. {len(held)} reports arrived {min(held)} to {max(held)} minutes after they were observed.")
    if stale:
        improvements.append(f"Ask reporters to re-confirm. {stale} road reports were older than the {view['hazard']['stale_after_min']}-minute limit at the end.")
    if wrong:
        improvements.append(f"{wrong} unverified reports disagreed with the confirmed road state. Keep verification separate from intake.")
    if waiting:
        improvements.append(f"{len(waiting)} assistance requests were never acknowledged.")

    return {
        "exercise": {"id": s["id"], "hazard": view["hazard"]["label"]["en"], "seed": s["seed"], "created_at": s["created_at"],
                     "started": clock(scenario.START_MIN), "ended": view["clock"], "finished": s["finished"], "simulated": True},
        "summary": {"counts": view["counts"], "households": len(view["households"]), "bits": view["total_bits"],
                    "start_bits": s["assessments"][0]["bits_before"] if s["assessments"] else view["total_bits"],
                    "checks_used": len(s["checks"]), "budget": s["budget"], "reports": len(s["reports"]),
                    "live_reports": sum(not r["simulated"] for r in s["reports"])},
        "places": places,
        "unresolved": unresolved,
        "confirmed": [{"road_id": r["id"], "name": r["name"], "status": r["status"], "basis": r["basis"]}
                      for r in view["roads"] if r["status"] != "unresolved"],
        "dependencies": {"sole": sole, "pairs": pairs},
        "decisions": [{**{k: a[k] for k in ("id", "road_id", "finding", "source", "basis", "status", "before", "after", "note")},
                       "name": names[a["road_id"]], "clock": clock(a["decided_minute"] or a["minute"]),
                       "evidence": [{"id": r["id"], "condition": r["condition"], "reporter": r["reporter"], "observed": clock(r["observed_min"]),
                                     "outcome": r["outcome"], "duplicate_of": r["duplicate_of"]} for r in roads if r["road_id"] == a["road_id"]],
                       "check": next((c for c in s["checks"] if c["road_id"] == a["road_id"]), None)} for a in s["assessments"]],
        "comparison": compare_exercise(exercise) if s["finished"] else None,
        "improvements": improvements, "limitations": LIMITATIONS, "log": s["log"],
    }


def markdown(r: dict) -> str:
    e, m, c = r["exercise"], r["summary"], r["summary"]["counts"]
    named = lambda ids: ", ".join(r["places"][i] for i in ids)
    out = [f"# SOSora after-action report: {e['hazard']} exercise {e['id']}", "",
           "**SIMULATED PREPAREDNESS EXERCISE. Not a record of a real event.**", "",
           f"Exercise time {e['started']} to {e['ended']}. Seed {e['seed']}. {m['checks_used']} of {m['budget']} field checks used.", "",
           "## Outcome", "", f"- {c['reachable']} of {m['households']} households reachable in every plausible case",
           f"- {c['uncertain']} uncertain", f"- {c['cut_off']} with no calculated route",
           f"- Access uncertainty went from {m['start_bits']:.2f} to {m['bits']:.2f} bits", "", "## Unresolved information", ""]
    out += [f"- {u['name']}: could change access for {homes(len(u['households']))}"
            + (f" ({', '.join(u['flags'])})" if u["flags"] else "") + (" [finding held for review]" if u["awaiting_review"] else "")
            for u in r["unresolved"]] or ["- None"]
    out += ["", "## Infrastructure dependencies", ""]
    out += [f"- {d['name']} is the only modelled route for {homes(len(d['households']))} ({named(d['households'])})" for d in r["dependencies"]["sole"]]
    out += [f"- {d['names'][0]} and {d['names'][1]} back each other up for {homes(len(d['households']))} ({named(d['households'])})" for d in r["dependencies"]["pairs"]]
    out += ["", "## Decisions and evidence", ""]
    for d in r["decisions"]:
        out.append(f"- {d['clock']} {d['name']}: {d['finding']} ({d['basis']}). Decision: {d['status']}. "
                   f"Reports: {', '.join(x['id'] + ' ' + x['condition'] for x in d['evidence'])}")
    out += ["", "## Comparison on this exercise", ""]
    if r["comparison"]:
        s = r["comparison"]["strategies"]
        out += ["| Strategy | Wrong access calls | Settled households | Bits left |", "|---|---:|---:|---:|"]
        for label, row in (("Information value", s["value"]["curve"][-1]), ("First in, first out", s["fifo"]["curve"][-1]),
                           (f"Random (mean of {s['random']['runs']})", s["random"]["curve"][-1]), ("This coordinator", s["coordinator"]["final"])):
            out.append(f"| {label} | {row['errors']:.1f} | {row['settled']:.1f} | {row['bits']:.2f} |")
        out += ["", "One authored exercise is an illustration, not evidence. See the published benchmark."]
    else:
        out.append("Available after the exercise ends, because it uses the hidden road states.")
    out += ["", "## Improvements for the next exercise", "", *(f"- {x}" for x in r["improvements"]),
            "", "## Limitations", "", *(f"- {x}" for x in r["limitations"]), ""]
    return "\n".join(out)
