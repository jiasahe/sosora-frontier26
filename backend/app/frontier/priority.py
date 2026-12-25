"""Intelligence Priority Engine: which unknown road, once checked, tells us most?

The question is not "which road is most important" but "which *answer* would most
reduce our uncertainty about who still has road access".

Method (docs/frontier/METHODOLOGY.md has the full derivation)
------------------------------------------------------------
* Each unresolved road is either open or blocked. With n unresolved roads there are
  2**n joint road states. Up to EXACT_LIMIT roads we enumerate every one of them.
* For each joint state, the road graph decides which households can be reached.
* A household's access uncertainty is the Shannon entropy of "reachable?" across the
  states: 0 bits when every plausible state agrees, 1 bit when it is a coin flip.
* Information value of a road = total household uncertainty now, minus the expected
  total after learning that road's true state. This is the summed mutual information
  between the road and each household's access. Unit: bits.

The 2**n states would need 2**n searches of an 86k-edge graph. ReachKernel instead
searches once from the base and once from the far end of each uncertain edge, then
answers every joint state from those stored results. tests/test_priority_engine.py
checks it against the original routing engine.
"""
from __future__ import annotations

import math
import random
from collections import defaultdict
from dataclasses import dataclass
from typing import Iterable, Mapping, Sequence

EXACT_LIMIT = 12
SAMPLES = 4096
EPS = 1e-9


def adjacency(graph) -> dict:
    """Plain directed adjacency, cached on the graph (road topology never mutates)."""
    cached = graph.graph.get("_frontier_adjacency")
    if cached is None:
        cached = defaultdict(list)
        for u, v, data in graph.edges(data=True):
            cached[u].append((v, data["id"]))
        graph.graph["_frontier_adjacency"] = cached
    return cached


def entropy(p: float) -> float:
    if p <= EPS or p >= 1 - EPS:
        return 0.0
    return -(p * math.log2(p) + (1 - p) * math.log2(1 - p))


class ReachKernel:
    """Household reachability for any combination of blocked roads.

    ``roads`` maps a road id to every directed edge id that road covers, so a bridge
    is always opened or blocked in both directions together.
    """

    def __init__(self, graph, base_node, households: Mapping[str, str], roads: Mapping[str, Iterable[str]]):
        self.road_ids = list(roads)
        self.bit = {road: 1 << i for i, road in enumerate(self.road_ids)}
        self.household_ids = list(households)
        self.all_households = (1 << len(self.household_ids)) - 1
        edge_road = {}
        for road, edge_ids in roads.items():
            for edge_id in edge_ids:
                if edge_id in edge_road:
                    raise ValueError(f"edge {edge_id} belongs to two uncertain roads")
                edge_road[edge_id] = road
        adj = adjacency(graph)
        switches = [(u, v, edge_road[eid]) for u, out in adj.items() for v, eid in out if eid in edge_road] \
            if edge_road else []
        tails = defaultdict(list)
        for index, (u, _, _) in enumerate(switches):
            tails[u].append(index)
        homes = defaultdict(int)
        for index, node in enumerate(households.values()):
            homes[node] |= 1 << index

        def search(source):
            seen, stack, home_mask, exits = {source}, [source], 0, 0
            while stack:
                node = stack.pop()
                home_mask |= homes.get(node, 0)
                for index in tails.get(node, ()):
                    exits |= 1 << index
                for nxt, edge_id in adj.get(node, ()):
                    if nxt not in seen and edge_id not in edge_road:
                        seen.add(nxt)
                        stack.append(nxt)
            return home_mask, exits

        found = {}
        for source in [base_node, *(v for _, v, _ in switches)]:
            if source not in found:
                found[source] = search(source)
        self.searches = len(found)
        self._base = found[base_node]
        self._switch = [(self.bit[road], *found[v]) for _, v, road in switches]
        self._memo: dict[int, int] = {}

    def access(self, blocked_mask: int) -> int:
        """Bitmask of households with a path from the base when these roads are blocked."""
        known = self._memo.get(blocked_mask)
        if known is not None:
            return known
        homes, frontier = self._base
        done = 0
        while frontier & ~done:
            index = (frontier & ~done).bit_length() - 1
            done |= 1 << index
            road_bit, more_homes, more_exits = self._switch[index]
            if not road_bit & blocked_mask:
                homes |= more_homes
                frontier |= more_exits
        self._memo[blocked_mask] = homes
        return homes

    def mask(self, roads: Iterable[str]) -> int:
        return sum(self.bit[r] for r in set(roads))

    def households(self, mask: int) -> list[str]:
        return [h for i, h in enumerate(self.household_ids) if mask >> i & 1]


# --------------------------------------------------------------------------- evidence

ASSUMPTIONS = {
    "evidence": "Report counts. (blocked + 1) / (blocked + passable + 2); stale reports count half.",
    "uniform": "Ignore all reports. Every unresolved road is equally likely open or blocked.",
    "cautious": "Report counts with one extra blocked report assumed for every road.",
}


def plausibility(blocked: float, passable: float, assumption: str = "evidence") -> float:
    """Working weight that a road is blocked. A stated assumption, NOT a calibrated probability.

    Laplace's rule of succession: with no reports it is one half, and no number of
    unverified reports ever pushes it to 0 or 1. Only a check can do that.
    """
    if assumption == "uniform":
        return 0.5
    extra = 1 if assumption == "cautious" else 0
    return (blocked + 1 + extra) / (blocked + passable + 2 + extra)


# --------------------------------------------------------------------------- analysis

@dataclass
class Picture:
    """What the current evidence says about access, and what each check could change."""
    total_bits: float
    access: dict            # household -> weight of states in which it is reachable
    roads: dict             # road -> details
    ranking: list           # road ids, highest information value first
    method: str             # "exact" or "sampled"
    states: int


def _states(kernel: ReachKernel, roads: Sequence[str], q: Mapping[str, float], fixed: int):
    """Yield (blocked_mask, weight). Exhaustive when small enough, otherwise seeded samples."""
    if len(roads) <= EXACT_LIMIT:
        states = [(fixed, 1.0)]
        for road in roads:
            bit = kernel.bit[road]
            states = [(m, w * (1 - q[road])) for m, w in states] + [(m | bit, w * q[road]) for m, w in states]
        return states, "exact"
    rng = random.Random(0)
    states = []
    for _ in range(SAMPLES):
        mask = fixed
        for road in roads:
            if rng.random() < q[road]:
                mask |= kernel.bit[road]
        states.append((mask, 1 / SAMPLES))
    return states, "sampled"


def _weights(kernel: ReachKernel, by_access: Mapping[int, float]) -> list[float]:
    total = sum(by_access.values())
    out = [0.0] * len(kernel.household_ids)
    if not total:
        return out
    for homes, weight in by_access.items():
        while homes:
            low = homes & -homes
            out[low.bit_length() - 1] += weight
            homes ^= low
    return [w / total for w in out]


def _bits(weights: Sequence[float]) -> float:
    return sum(entropy(w) for w in weights)


def household_access(kernel: ReachKernel, unresolved: Sequence[str], q: Mapping[str, float], blocked: Iterable[str]):
    """(weights by household, total bits) without scoring each road. Used by the evaluator."""
    groups = defaultdict(float)
    states, _ = _states(kernel, unresolved, q, kernel.mask(blocked))
    for mask, weight in states:
        groups[kernel.access(mask)] += weight
    weights = _weights(kernel, groups)
    return weights, _bits(weights)


def analyze(kernel: ReachKernel, unresolved: Sequence[str], q: Mapping[str, float],
            blocked: Iterable[str] = (), detail: bool = True) -> Picture:
    """Rank ``unresolved`` roads. Ties keep the given order (arrival order), never a hidden rule."""
    fixed = kernel.mask(blocked)
    states, method = _states(kernel, unresolved, q, fixed)
    rows = [(mask, weight, kernel.access(mask)) for mask, weight in states]
    everything = defaultdict(float)
    for _, weight, homes in rows:
        everything[homes] += weight
    now = _weights(kernel, everything)
    now_bits = _bits(now)

    def split(road, subset):
        bit, sides = kernel.bit[road], (defaultdict(float), defaultdict(float))
        for mask, weight, homes in subset:
            sides[1 if mask & bit else 0][homes] += weight
        return sides

    def value(road, subset, bits_before):
        opened, closed = split(road, subset)
        w_open, w_closed = sum(opened.values()), sum(closed.values())
        total = w_open + w_closed
        if not w_open or not w_closed:
            return 0.0, None, None
        a, b = _weights(kernel, opened), _weights(kernel, closed)
        gain = bits_before - (w_open * _bits(a) + w_closed * _bits(b)) / total
        return max(0.0, gain), a, b

    roads = {}
    for road in unresolved:
        gain, if_open, if_blocked = value(road, rows, now_bits)
        bit = kernel.bit[road]
        pivotal = 0
        for mask, _, homes in rows:
            pivotal |= homes ^ kernel.access(mask ^ bit)
        roads[road] = {
            "value": 0.0 if gain < EPS else gain,
            "if_open": if_open or now, "if_blocked": if_blocked or now,
            "pivotal": kernel.households(pivotal),
            "alone": kernel.households(kernel.access(fixed) & ~kernel.access(fixed | bit)),
            "depends_on": [],
        }
    if detail and len(unresolved) <= 10:
        # Interdependence: does this road's value change with the state of another road?
        for road in unresolved:
            if not roads[road]["pivotal"]:
                continue
            for other in unresolved:
                if other == road:
                    continue
                bit, side = kernel.bit[other], {}
                for name, want in (("open", 0), ("blocked", bit)):
                    subset = [row for row in rows if row[0] & bit == want]
                    groups = defaultdict(float)
                    for _, weight, homes in subset:
                        groups[homes] += weight
                    side[name] = value(road, subset, _bits(_weights(kernel, groups)))[0]
                if abs(side["open"] - side["blocked"]) > 0.05:
                    roads[road]["depends_on"].append({
                        "road_id": other, "value_if_open": side["open"], "value_if_blocked": side["blocked"]})
            roads[road]["depends_on"].sort(key=lambda d: -abs(d["value_if_open"] - d["value_if_blocked"]))
    order = {road: i for i, road in enumerate(unresolved)}
    ranking = sorted(unresolved, key=lambda r: (-round(roads[r]["value"], 9), order[r]))
    return Picture(now_bits, dict(zip(kernel.household_ids, now)), roads, ranking, method, len(states))


def status_of(weight: float) -> str:
    """Three honest categories. 'uncertain' whenever plausible road states disagree."""
    if weight >= 1 - EPS:
        return "reachable"
    if weight <= EPS:
        return "cut_off"
    return "uncertain"
