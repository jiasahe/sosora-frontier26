"""Turn raw road reports into evidence: duplicates, staleness, contradictions."""
from __future__ import annotations

import re
from difflib import SequenceMatcher

STALE_WEIGHT = 0.5
DUPLICATE_WINDOW_MIN = 30


def _norm(text):
    return " ".join(re.findall(r"\w+", (text or "").casefold()))


def redact(text: str) -> str:
    """Remove obvious phone numbers and email addresses before anything is stored."""
    text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "[removed]", text or "")
    return re.sub(r"(?<!\w)\+?\d[\d\s().-]{6,}\d(?!\w)", "[removed]", text).strip()


def find_duplicate(report: dict, earlier: list) -> str | None:
    """Same reporter repeating the same condition, or near-identical wording close in time.

    Two people independently saying "blocked" in their own words is corroboration,
    not duplication, so that is never merged.
    """
    for other in earlier:
        if other["kind"] != "road" or other["road_id"] != report["road_id"] or other.get("duplicate_of") \
                or other["condition"] != report["condition"]:
            continue
        close = abs(other["observed_min"] - report["observed_min"]) <= DUPLICATE_WINDOW_MIN
        if not close:
            continue
        a, b = _norm(other["note"]), _norm(report["note"])
        if other["reporter"] == report["reporter"]:
            return other["id"]
        if len(a) > 25 and SequenceMatcher(None, a, b).ratio() >= 0.95:
            return other["id"]
    return None


def assess(reports: list, now_min: int, stale_after: int) -> dict:
    """Evidence for one road from its reports. Counts only; no credibility is invented."""
    blocked = passable = 0.0
    counts = {"blocked": 0, "passable": 0, "unknown": 0, "duplicate": 0, "stale": 0}
    for r in reports:
        if r.get("duplicate_of"):
            counts["duplicate"] += 1
            continue
        stale = now_min - r["observed_min"] > stale_after
        counts["stale"] += stale
        counts[r["condition"]] += 1
        weight = STALE_WEIGHT if stale else 1.0
        if r["condition"] == "blocked":
            blocked += weight
        elif r["condition"] == "passable":
            passable += weight
    flags = []
    if counts["blocked"] and counts["passable"]:
        flags.append("contradictory")
    if counts["stale"]:
        flags.append("stale")
    if counts["duplicate"]:
        flags.append("duplicate")
    if not counts["blocked"] and not counts["passable"]:
        flags.append("incomplete")
    return {"blocked": blocked, "passable": passable, "counts": counts, "flags": flags}
