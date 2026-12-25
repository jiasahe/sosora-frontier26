"""Reproducible comparison of three ways to spend a verification budget.

    cd backend && .venv/bin/python -m app.frontier.benchmark

Design, written down before the first run:
* PRIMARY metric: wrong access calls after the budget is spent. Every household gets
  its best current answer (reachable if working weight >= 1/2) and is compared with
  the hidden road states. Our engine does not optimise this number directly.
* Secondary: settled households, and bits (which our engine does optimise, so a win
  there is expected and is not presented as evidence of usefulness).
* Hidden road states are drawn independently of the reports' counting rule.
* ADDED AFTER THE FIRST RUN: the two "Concentrated damage" cells. The original cells
  proved easy, because few of the uncertain roads mattered to homes spread over the
  whole map and 4 checks usually covered them all. The added cells put every uncertain
  road and every home where access is at stake, so 4 checks cannot settle everything.
  The original cells are unchanged and still reported.
* Every scenario is kept. No seed is discarded, and losses are listed by seed.
"""
from __future__ import annotations

import argparse
import json
import random
from collections import Counter
from datetime import datetime, timezone
from multiprocessing import Pool
from pathlib import Path

from app.frontier import evidence
from app.frontier.priority import ReachKernel, plausibility
from app.frontier.strategies import STRATEGIES, run
from app.routing import load_anchors, load_graph, nearest_node

OUT = Path(__file__).parent / "data" / "evaluation.json"
SCENARIOS, HOMES, ROADS, BUDGET, RANDOM_RUNS = 120, 60, 8, 4, 20
P_BLOCKED, REPORT_ACCURACY = 0.4, 0.75
METRICS = ("errors", "settled", "bits")

CELLS = {
    "chokepoints": dict(family="chokepoints", label="Critical crossings",
                        about="5 crossings whose loss can isolate an area, 3 drawn from all bridges."),
    "bridges": dict(family="bridges", label="Any bridges", about="8 bridges drawn at random from the whole map."),
    "ordinary": dict(family="ordinary", label="Ordinary roads", about="8 random non-bridge main-road segments."),
    "bad_checks": dict(family="chokepoints", label="Critical crossings, 15% of checks wrong", check_error=0.15,
                       about="Same scenarios, but a field check returns the wrong answer 15% of the time."),
    "bad_reports": dict(family="chokepoints", label="Critical crossings, misleading reports", accuracy=0.4,
                        about="Same roads, but each report is right only 40% of the time."),
    "concentrated": dict(family="concentrated", label="Concentrated damage", added_after_first_run=True,
                         about="10 critical crossings, and homes only where access depends on them. 4 checks cannot settle everything."),
    "concentrated_bad": dict(family="concentrated", label="Concentrated damage, 15% of checks wrong", check_error=0.15,
                             added_after_first_run=True, about="Same scenarios, but a field check returns the wrong answer 15% of the time."),
}
_W = {}


def _setup():
    graph, base = load_graph(), load_anchors()["origin"]
    node = nearest_node(graph, base["lon"], base["lat"])[0]
    bridges, ways, homes = {}, {}, set()
    for u, v, d in graph.edges(data=True):
        if "motorway" in d["highway"]:
            continue
        if d["bridge"]:
            bridges.setdefault(d["way_id"], []).append(d["id"])
        elif d["highway"] in {"primary", "secondary", "tertiary"}:
            ways.setdefault(d["way_id"], []).append(d["id"])
        if d["highway"] == "residential":
            homes.add(u)
    # One kernel over all bridges finds the chokepoints: alone, or as half of a pair.
    pool = sorted(homes)
    everything = ReachKernel(graph, node, {str(i): n for i, n in enumerate(pool)}, {str(w): e for w, e in bridges.items()})
    full = everything.access(0)
    lost = {w: full & ~everything.access(everything.bit[str(w)]) for w in bridges}
    choke = {w for w, m in lost.items() if m.bit_count() >= 25}
    keys = sorted(bridges)
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            both = full & ~everything.access(everything.bit[str(a)] | everything.bit[str(b)])
            if (both & ~lost[a] & ~lost[b]).bit_count() >= 25:
                choke |= {a, b}
    reachable = [n for i, n in enumerate(pool) if full >> i & 1]
    stranded = full & ~everything.access(sum(everything.bit[str(w)] for w in choke))
    _W.update(exposed=[n for i, n in enumerate(pool) if stranded >> i & 1], graph=graph, node=node, bridges=bridges, ways=ways, homes=reachable, choke=sorted(choke))


def _scenario(family, seed):
    rng = random.Random(f"frontier-benchmark|{family}|{seed}")
    bridges = sorted(_W["bridges"])
    if family == "chokepoints":
        first = rng.sample(_W["choke"], 5)
        ids = first + rng.sample([b for b in bridges if b not in first], ROADS - 5)
    elif family == "concentrated":
        ids = rng.sample(_W["choke"], 10)
    elif family == "bridges":
        ids = rng.sample(bridges, ROADS)
    else:
        ids = rng.sample(sorted(_W["ways"]), ROADS)
    rng.shuffle(ids)                      # arrival order carries no information
    edges = _W["ways"] if family == "ordinary" else _W["bridges"]
    homes = {f"h{i}": n for i, n in enumerate(rng.sample(_W["exposed" if family == "concentrated" else "homes"], HOMES))}
    truth = {str(r): rng.random() < P_BLOCKED for r in ids}
    return ReachKernel(_W["graph"], _W["node"], homes, {str(r): edges[r] for r in ids}), truth


def _one(job):
    family, seed = job
    kernel, truth = _scenario(family, seed)
    roads, out = list(truth), []
    for cell, spec in CELLS.items():
        if spec["family"] != family:
            continue
        rng = random.Random(f"frontier-reports|{cell if 'accuracy' in spec else family}|{seed}")
        q = {}
        for r in roads:
            counts = {"blocked": 0, "passable": 0}
            for _ in range(rng.randint(1, 3)):
                right = rng.random() < spec.get("accuracy", REPORT_ACCURACY)
                age = rng.randint(0, 240)
                counts["blocked" if truth[r] == right else "passable"] += evidence.STALE_WEIGHT if age > 120 else 1
            q[r] = plausibility(counts["blocked"], counts["passable"])
        noise = random.Random(f"frontier-checks|{cell}|{seed}")
        observe = {r: truth[r] ^ (noise.random() < spec.get("check_error", 0)) for r in roads}
        args = dict(kernel=kernel, arrival=lambda k: roads, weights_at=lambda k: q, truth=truth, budget=BUDGET, observe=observe, memo={})
        curves = {name: run(strategy=name, **args)["curve"] for name in ("fifo", "value")}
        runs = [run(strategy="random", rng=random.Random(f"frontier-random|{seed}|{i}"), **args)["curve"] for i in range(RANDOM_RUNS)]
        curves["random"] = [{m: sum(c[k][m] for c in runs) / RANDOM_RUNS for m in METRICS} for k in range(BUDGET + 1)]
        out.append({"cell": cell, "seed": seed, "curves": curves})
    return out


def _paired(rows, other, metric="errors"):
    """Mean paired difference (other minus ours; positive means ours made fewer errors) with a bootstrap interval."""
    diffs = [r["curves"][other][-1][metric] - r["curves"]["value"][-1][metric] for r in rows]
    rng = random.Random(0)
    means = sorted(sum(rng.choices(diffs, k=len(diffs))) / len(diffs) for _ in range(2000))
    tally = Counter("win" if d > 1e-9 else "loss" if d < -1e-9 else "tie" for d in diffs)
    return {"mean_difference": sum(diffs) / len(diffs), "ci95": [means[49], means[1949]],
            "win": tally["win"], "tie": tally["tie"], "loss": tally["loss"]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenarios", type=int, default=SCENARIOS)
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--out", type=Path, default=OUT)
    a = parser.parse_args()
    jobs = [(family, seed) for family in ("concentrated", "chokepoints", "bridges", "ordinary") for seed in range(a.scenarios)]
    with Pool(a.workers, initializer=_setup) as pool:
        results = [row for rows in pool.imap(_one, jobs, chunksize=6) for row in rows]
    _setup()
    cells = {}
    for cell, spec in CELLS.items():
        rows = [r for r in results if r["cell"] == cell]
        cells[cell] = {
            "label": spec["label"], "about": spec["about"], "added_after_first_run": spec.get("added_after_first_run", False), "scenarios": len(rows),
            "curves": {s: [{m: round(sum(r["curves"][s][k][m] for r in rows) / len(rows), 4) for m in METRICS}
                           for k in range(BUDGET + 1)] for s in STRATEGIES},
            "versus": {s: {k: (round(v, 4) if isinstance(v, float) else [round(x, 4) for x in v] if isinstance(v, list) else v)
                           for k, v in _paired(rows, s).items()} for s in ("fifo", "random")},
            "losses_to_fifo": [r["seed"] for r in rows if r["curves"]["value"][-1]["errors"] > r["curves"]["fifo"][-1]["errors"]],
            "final_errors": [[r["seed"], *(round(r["curves"][s][-1]["errors"], 2) for s in ("fifo", "random", "value"))] for r in rows],
        }
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "command": "python -m app.frontier.benchmark", "synthetic": True,
        "design": {"scenarios_per_family": a.scenarios, "households": HOMES, "uncertain_roads": ROADS, "uncertain_roads_concentrated": 10, "budget": BUDGET,
                   "random_runs_per_scenario": RANDOM_RUNS, "p_blocked": P_BLOCKED, "report_accuracy": REPORT_ACCURACY,
                   "primary_metric": "errors", "chokepoint_bridges": len(_W["choke"]), "all_bridges": len(_W["bridges"])},
        "strategies": STRATEGIES, "cells": cells}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(payload, separators=(",", ":")) + "\n")
    for cell, c in cells.items():
        print(f"\n{c['label']} (n={c['scenarios']})  start errors {c['curves']['fifo'][0]['errors']:.2f}")
        for s in STRATEGIES:
            f = c["curves"][s][-1]
            print(f"  {s:7} errors {f['errors']:.2f}  settled {f['settled']:.1f}/{HOMES}  bits {f['bits']:.2f}")
        for s, v in c["versus"].items():
            print(f"  vs {s:6} fewer errors {v['mean_difference']:+.2f} CI {v['ci95']}  win/tie/loss {v['win']}/{v['tie']}/{v['loss']}")


if __name__ == "__main__":
    main()
