"""Three ways to spend the same number of checks, scored against the hidden road states."""
from __future__ import annotations

import random

from app.frontier import evidence, scenario
from app.frontier.priority import EPS, analyze, household_access, plausibility

STRATEGIES = {
    "fifo": "First in, first out: check roads in the order they were first reported.",
    "random": "Seeded random: check a random unresolved road.",
    "value": "Information value: check the road whose answer removes the most access uncertainty.",
}


def score(kernel, unresolved, q, blocked, truth_mask):
    """errors: households whose best current answer (weight >= 1/2 means reachable) is wrong."""
    weights, bits = household_access(kernel, unresolved, q, blocked)
    actual = kernel.access(truth_mask)
    errors = sum((w >= 0.5) != bool(actual >> i & 1) for i, w in enumerate(weights))
    return {"errors": errors, "settled": sum(w <= EPS or w >= 1 - EPS for w in weights), "bits": bits}


def run(kernel, arrival, weights_at, truth, budget, strategy, rng=None, official=None, observe=None, memo=None):
    """Play one strategy. Identical information, identical budget, identical checks.

    arrival(k)     roads reported so far, in order, after k checks
    weights_at(k)  working blocked-weight per road after k checks
    official       (after_checks, [roads]) one free confirmed update, like the exercise's road crew
    observe        what a check returns; defaults to the truth (accurate checks)
    """
    truth_mask = kernel.mask(r for r in truth if truth[r])
    observe = observe or truth
    known, picks, curve, memo = {}, [], [], {} if memo is None else memo

    def knowledge(k):
        roads, q = arrival(k), weights_at(k)
        unresolved = [r for r in roads if r not in known]
        blocked = [r for r in known if known[r]]
        key = (tuple(sorted(known.items())), tuple((r, round(q[r], 9)) for r in unresolved))
        return unresolved, q, blocked, key

    def point(k):
        unresolved, q, blocked, key = knowledge(k)
        if key not in memo:
            memo[key] = score(kernel, unresolved, q, blocked, truth_mask)
        curve.append(memo[key])

    point(0)
    for k in range(budget):
        unresolved, q, blocked, key = knowledge(k)
        if unresolved:
            if strategy == "fifo":
                pick = unresolved[0]
            elif strategy == "random":
                pick = rng.choice(unresolved)
            else:
                pick = analyze(kernel, unresolved, q, blocked, detail=False).ranking[0]
            known[pick] = observe[pick]
            picks.append(pick)
        if official and official[0] == k + 1:
            free = next((r for r in official[1] if r in arrival(k + 1) and r not in known), None)
            if free:
                known[free] = truth[free]
        point(k + 1)
    return {"picks": picks, "curve": curve}


def compare_exercise(exercise, random_runs=200):
    """Replay this exercise's own reports and hidden road states under each strategy."""
    s, world = exercise.state, exercise.world
    road_ids = list(s["roads"])
    kernel = world.kernel(road_ids, exercise.households)
    truth = {r: scenario.hidden_truth(r, s["seed"]) == "blocked" for r in road_ids}
    stale, start, step = exercise.hazard["stale_after_min"], scenario.START_MIN, scenario.CHECK_MIN

    def visible(k):
        # Held phones reconnect after the first check, exactly as in the live exercise.
        now = start + k * step
        return [r for r in s["reports"] if r["kind"] == "road" and (r["received_min"] <= now if not r.get("held_offline")
                or not r["simulated"] else k >= 1)], now
    cache = {}

    def at(k):
        if k not in cache:
            rows, now = visible(k)
            grouped = {}
            for row in rows:
                grouped.setdefault(row["road_id"], []).append(row)
            ev = {r: evidence.assess(x, now, stale) for r, x in grouped.items()}
            cache[k] = (list(grouped), {r: plausibility(e["blocked"], e["passable"]) for r, e in ev.items()})
        return cache[k]

    args = dict(kernel=kernel, arrival=lambda k: at(k)[0], weights_at=lambda k: at(k)[1], truth=truth, budget=s["budget"],
                official=(2, scenario.OFFICIAL_ORDER), memo={})
    out = {name: run(strategy=name, **args) for name in ("fifo", "value")}
    runs = [run(strategy="random", rng=random.Random(f"{s['seed']}|{i}"), **args) for i in range(random_runs)]
    out["random"] = {"runs": random_runs, "picks": None, "curve": [
        {m: sum(r["curve"][k][m] for r in runs) / random_runs for m in ("errors", "settled", "bits")} for k in range(s["budget"] + 1)]}

    # The coordinator's own picks. A held finding counts as unused, because it never reached the picture.
    approved = {a["road_id"]: a["finding"] == "blocked" for a in s["assessments"] if a["status"] == "approved"}
    roads, q = at(s["budget"])
    final_q = {r: q.get(r, 0.5) for r in road_ids}
    out["coordinator"] = {"picks": [c["road_id"] for c in s["checks"]], "final": score(
        kernel, [r for r in road_ids if r not in approved], final_q, [r for r in approved if approved[r]],
        kernel.mask(r for r in truth if truth[r]))}
    return {"households": len(exercise.households), "budget": s["budget"], "strategies": out, "descriptions": STRATEGIES,
            "road_states": {r: "blocked" if b else "open" for r, b in truth.items()}}
