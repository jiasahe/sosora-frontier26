import random
from itertools import product

import pytest

from app.frontier.priority import ReachKernel, analyze, entropy, household_access, plausibility, status_of
from app.routing import build_graph, incident_routes, load_anchors, load_graph, nearest_node
from tests.support import A, B, C, E, edge, graph, nid

ROADS = {"main": ["ab"], "bridge": ["bc"], "ridge": ["ae", "ec"]}


def kernel(homes=None, roads=None):
    return ReachKernel(graph(), nid(*A), homes or {"h": nid(*C)}, roads or ROADS)


def test_kernel_matches_every_hand_checked_state():
    k = kernel()
    for main, bridge, ridge in product([0, 1], repeat=3):
        blocked = [r for r, b in zip(ROADS, (main, bridge, ridge)) if b]
        expected = (not main and not bridge) or not ridge
        assert bool(k.access(k.mask(blocked))) is bool(expected)


def test_series_road_value_matches_hand_calculation():
    # One road, one household: learning a coin flip settles exactly one bit.
    line = build_graph([edge("ab", A, B, 900)])
    k = ReachKernel(line, nid(*A), {"h": nid(*B)}, {"r": ["ab"]})
    picture = analyze(k, ["r"], {"r": 0.5})
    assert picture.total_bits == pytest.approx(1)
    assert picture.roads["r"]["value"] == pytest.approx(1)
    assert picture.roads["r"]["alone"] == ["h"]


def test_redundant_pair_has_value_only_jointly():
    k = kernel(roads={"bridge": ["bc"], "ridge": ["ae", "ec"]})
    both = analyze(k, ["bridge", "ridge"], {"bridge": .5, "ridge": .5})
    # P(access)=.75. After learning one: half the time settled, half a coin flip.
    assert both.roads["bridge"]["value"] == pytest.approx(entropy(.75) - .5)
    assert both.roads["bridge"]["alone"] == []
    assert both.roads["bridge"]["depends_on"][0]["road_id"] == "ridge"
    # The alternative is confirmed open: the bridge no longer matters at all.
    assert analyze(k, ["bridge"], {"bridge": .5}).roads["bridge"]["value"] == 0
    # The alternative is confirmed blocked: the bridge now decides everything.
    assert analyze(k, ["bridge"], {"bridge": .5}, ["ridge"]).roads["bridge"]["value"] == pytest.approx(1)


def test_irrelevant_road_is_zero_and_ties_keep_arrival_order():
    k = kernel(homes={"h": nid(*B)}, roads={"x": ["ec"], "y": ["bc"]})
    picture = analyze(k, ["x", "y"], {"x": .5, "y": .5})
    assert [picture.roads[r]["value"] for r in ("x", "y")] == [0, 0]
    assert picture.ranking == ["x", "y"]
    assert analyze(k, ["y", "x"], {"x": .5, "y": .5}).ranking == ["y", "x"]


def test_information_value_is_never_negative_or_more_than_total():
    rng = random.Random(4)
    k = kernel(homes={"b": nid(*B), "c": nid(*C), "e": nid(*E)})
    for _ in range(50):
        q = {r: rng.random() for r in ROADS}
        p = analyze(k, list(ROADS), q)
        assert all(0 <= v["value"] <= p.total_bits + 1e-9 for v in p.roads.values())
        weights, bits = household_access(k, list(ROADS), q, [])
        assert bits == pytest.approx(p.total_bits)
        assert weights == pytest.approx(list(p.access.values()))


def test_unverified_reports_never_reach_certainty():
    assert plausibility(0, 0) == .5
    assert plausibility(1, 1) == .5
    assert plausibility(1, 0) == pytest.approx(2 / 3)
    assert 0 < plausibility(0, 500) < plausibility(500, 0) < 1
    assert plausibility(9, 0, "uniform") == .5
    assert plausibility(1, 1, "cautious") > .5
    assert [status_of(w) for w in (0, .5, 1)] == ["cut_off", "uncertain", "reachable"]


def test_sampled_mode_is_labelled_and_reproducible():
    # A chain of 14 uncertain edges exceeds the exact limit.
    pts = [(-82.4 + i * .001, 35.6) for i in range(15)]
    chain = build_graph([edge(f"e{i}", pts[i], pts[i + 1], 90) for i in range(14)])
    roads = {f"r{i}": [f"e{i}"] for i in range(14)}
    k = ReachKernel(chain, nid(*pts[0]), {"near": nid(*pts[1]), "far": nid(*pts[14])}, roads)
    q = {r: .1 for r in roads}
    first, again = analyze(k, list(roads), q), analyze(k, list(roads), q)
    assert first.method == "sampled" and first.ranking == again.ranking
    assert first.access["near"] == pytest.approx(.9, abs=.03)
    assert first.access["far"] == pytest.approx(.9 ** 14, abs=.04)


def test_edge_cannot_belong_to_two_roads():
    with pytest.raises(ValueError):
        kernel(roads={"a": ["ab"], "b": ["ab"]})


def test_kernel_agrees_with_original_routing_engine_on_real_roads():
    """The fast kernel and SOSora's original Dijkstra engine must give the same answer."""
    from app.frontier.scenario import HOUSEHOLDS, ROADS as CATALOG, road_edges
    network, anchors = load_graph(), load_anchors()
    base = anchors["origin"]
    homes = {h["id"]: nearest_node(network, h["lon"], h["lat"])[0] for h in HOUSEHOLDS}
    roads = road_edges(network)
    assert set(roads) == {r["id"] for r in CATALOG} and all(roads.values())
    k = ReachKernel(network, nearest_node(network, base["lon"], base["lat"])[0], homes, roads)
    rng, snaps = random.Random(26), {}
    for trial in range(8):
        blocked = [r for r in roads if rng.random() < .5]
        closed = [e for r in blocked for e in roads[r]]
        routes = incident_routes(network, [base], HOUSEHOLDS, closed, snaps)
        expected = {h for h, route in routes.items() if route["status"] == "ok"}
        assert set(k.households(k.access(k.mask(blocked)))) == expected, blocked
