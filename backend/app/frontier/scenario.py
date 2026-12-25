"""The preparedness exercise. Roads are real OpenStreetMap crossings near Swannanoa,
NC. Every household, report, time and road condition is SYNTHETIC.

Authoring disclosure: the crossings were chosen to teach, so they deliberately mix a
sole crossing, a crossing nested behind it, a pair that back each other up, and busy
crossings whose loss changes nobody's access. That makes this exercise illustrative,
not evidence. The unbiased comparison is app/frontier/benchmark.py.
"""
from __future__ import annotations

import random

from app.radio_api import SEED as ORIGINAL_SOS

START_MIN = 8 * 60          # exercise clock 08:00
CHECK_MIN = 20              # simulated minutes one field check takes
BUDGET = 4
DEFAULT_SEED = 26           # fixed before any result was looked at

# way_id is the OSM bridge. All its directed edges open and close together.
ROADS = [
    dict(id="patton-cove", name="Patton Cove Road bridge", way_id=43035146),
    dict(id="state-street", name="West State Street bridge", way_id=388972118),
    dict(id="riverwood", name="Riverwood Road bridge", way_id=300953585),
    dict(id="warren-wilson", name="Warren Wilson Road bridge", way_id=549633356),
    dict(id="beverly", name="Beverly Road bridge", way_id=1462917763),
    dict(id="christian-creek", name="Christian Creek Road bridge", way_id=1434916166),
    dict(id="buckeye-cove", name="Buckeye Cove Road bridge", way_id=1464178330),
    dict(id="long-branch", name="Long Branch Road bridge", way_id=697744756),
    dict(id="bull-creek", name="Bull Creek Road bridge", way_id=1473389972),
    # Nobody has reported this one when the exercise starts. A resident can.
    dict(id="shope-creek", name="Shope Creek Road bridge", way_id=1473141798),
]

_MORE = [
    ("Harrison Hill Road", -82.40986, 35.61806, 3), ("Oneida Road", -82.41720, 35.63756, 2),
    ("Summer Haven Road", -82.39491, 35.63734, 4),
    ("Old Haw Creek Road", -82.50498, 35.60440, 5), ("Keasler Road", -82.51172, 35.60976, 2),
    ("Maple Drive", -82.49763, 35.61379, 3), ("Willowbrook Road", -82.50660, 35.60227, 1),
    ("Jones Cove Road", -82.46665, 35.65052, 4), ("Shope Road", -82.47957, 35.64313, 2),
    ("Cottontail Road", -82.47786, 35.65564, 3),
    ("Bryant Road", -82.42370, 35.56579, 6), ("Ponderosa Drive", -82.42862, 35.57296, 2),
    ("Swain Road", -82.42608, 35.56341, 3),
    ("Unicorn Farm Road", -82.44539, 35.64948, 2), ("Swannanoa Heights Drive", -82.38127, 35.59166, 4),
]
# The nine simulated SOS households of the original SOSora drill, then fifteen more.
HOUSEHOLDS = [dict(id=f"H{i:02d}", place=place, lon=lon, lat=lat, people=people) for i, (place, lon, lat, people) in enumerate(
    [(message.split(".")[0], lon, lat, people) for _, lon, lat, message, people, _ in ORIGINAL_SOS] + _MORE, 1)]


def road_edges(graph) -> dict:
    """Every directed edge id of each catalog crossing."""
    wanted = {r["way_id"]: r["id"] for r in ROADS}
    out = {r["id"]: [] for r in ROADS}
    for _, _, data in graph.edges(data=True):
        if data["way_id"] in wanted and data["bridge"]:
            out[wanted[data["way_id"]]].append(data["id"])
    return out


# (arrival, observed, road, condition, reporter, wording index, original Spanish text)
_R = [
    (350, 345, "patton-cove", "blocked", "Resident 11", 0, None),
    (358, 345, "patton-cove", "blocked", "Resident 11", 0, None),     # the same phone retried
    (365, 250, "state-street", "blocked", "Resident 07", 1, None),    # old news
    (380, 372, "riverwood", "passable", "Resident 19", 1, None),
    (392, 390, "patton-cove", "blocked", "Resident 23", 2, None),
    (410, 401, "warren-wilson", "blocked", "Resident 02", 1, None),
    (425, 420, "beverly", "unknown", "Resident 13", 0, None),
    (430, 424, "riverwood", "blocked", "Resident 08", 0, None),
    (435, 429, "christian-creek", "blocked", "Resident 20", 0,
     {"flood": "El agua está cubriendo la vía."}),
    (440, 280, "buckeye-cove", "passable", "Resident 21", 0, None),   # observed before conditions changed
    (445, 441, "warren-wilson", "passable", "Resident 05", 1, None),  # contradicts Resident 02
    (450, 447, "long-branch", "blocked", "Resident 03", 2, None),
    (455, 452, "bull-creek", "blocked", "Resident 17", 0, None),
]
_PEOPLE = [
    (400, 398, "checkin", "Resident 06", "H06", "safe", None),
    (415, 412, "assistance", "Resident 02", "H02", None, "oxygen"),
    (428, 426, "checkin", "Resident 13", "H13", "safe", None),
    (438, 433, "assistance", "Resident 20", "H20", None, "water"),
]
# Phones that were offline: observed long before they arrive. Released after check 1.
_HELD = [
    (None, 395, "bull-creek", "passable", "Resident 18", 0, None),
    (None, 455, "buckeye-cove", "blocked", "Resident 22", 0, None),
    (None, 403, "warren-wilson", "blocked", "Resident 04", 0, None),
]
OFFICIAL_ORDER = ["christian-creek", "buckeye-cove", "bull-creek", "beverly", "long-branch"]
NEED_TEXT = {"oxygen": "Oxygen supply is running low.", "water": "No drinking water left."}


def _road(row, hazard, held=False):
    arrival, observed, road, condition, reporter, index, spanish = row
    wording = hazard["blocked" if condition == "blocked" else condition]
    note = wording[index % len(wording)]
    out = dict(kind="road", channel="web", reporter=reporter, road_id=road, condition=condition, note=note,
               observed_min=observed, received_min=arrival, held_offline=held)
    if spanish:
        out["lang"] = "es"
        if hazard["key"] in spanish:
            out.update(note=spanish[hazard["key"]], note_en=note)   # authored translation, not machine output
        else:
            out["lang"] = "en"
    return out


def opening_reports(hazard: dict) -> list:
    rows = [_road(row, hazard) for row in _R]
    for arrival, observed, kind, reporter, home, status, need in _PEOPLE:
        rows.append(dict(kind=kind, channel="web", reporter=reporter, household_id=home, status=status,
                         needs=[need] if need else [], note=NEED_TEXT.get(need, ""),
                         observed_min=observed, received_min=arrival, held_offline=False))
    return sorted(rows, key=lambda r: r["received_min"])


def held_reports(hazard: dict) -> list:
    return [_road(row, hazard, held=True) for row in _HELD]


def opening_counts() -> dict:
    """Unverified (blocked, passable) report counts behind the hidden-truth draw."""
    seen, counts = set(), {}
    for row in [*_R, *_HELD]:
        key = (row[2], row[3], row[4])
        if key in seen or row[3] == "unknown":
            continue
        seen.add(key)
        b, p = counts.get(row[2], (0, 0))
        counts[row[2]] = (b + 1, p) if row[3] == "blocked" else (b, p + 1)
    return counts


def hidden_truth(road_id: str, seed: int) -> str:
    """Each road's true state is a seeded draw, so no outcome is written into the exercise.

    The draw uses the report counts as weights. That matches the engine's own working
    assumption, which flatters it here; the benchmark draws truth independently.
    """
    from app.frontier.priority import plausibility
    blocked, passable = opening_counts().get(road_id, (0, 0))
    draw = random.Random(f"sosora-frontier|{seed}|{road_id}").random()
    return "blocked" if draw < plausibility(blocked, passable) else "passable"
