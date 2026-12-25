"""One preparedness exercise: a plain-JSON state plus the rules that change it.

Nothing here dispatches anyone. A field check produces a finding; a person must
approve that finding before the shared access picture changes.
"""
from __future__ import annotations

import secrets
from datetime import datetime, timezone

from app.frontier import evidence, scenario
from app.frontier.hazards import HAZARDS
from app.frontier.priority import ASSUMPTIONS, ReachKernel, analyze, plausibility, status_of
from app.routing import nearest_node

CODE_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
MAX_REPORTS = 300


class ExerciseError(ValueError):
    pass


class World:
    """Immutable graph lookups shared by every session."""

    def __init__(self, graph, anchors):
        self.graph = graph
        self.base = anchors["origin"]
        self.base_node = nearest_node(graph, self.base["lon"], self.base["lat"])[0]
        self.edges = {data["id"]: data for _, _, data in graph.edges(data=True)}
        self.catalog = {k: v for k, v in scenario.road_edges(graph).items() if v}
        self.names = {r["id"]: r["name"] for r in scenario.ROADS}
        self.owner = {eid: road for road, ids in self.catalog.items() for eid in ids}
        self.nodes = {h["id"]: nearest_node(graph, h["lon"], h["lat"])[0] for h in scenario.HOUSEHOLDS}
        self.kernels: dict = {}
        self.route_snaps: dict = {}

    def road(self, road_id):
        ids = self.catalog.get(road_id)
        if ids is None and road_id.startswith("seg:"):
            physical = road_id[4:]
            ids = [i for i in (physical, physical + ":f", physical + ":b") if i in self.edges]
        if not ids:
            raise ExerciseError("Unknown road")
        lines, seen = [], set()
        for eid in ids:
            base = eid.rsplit(":", 1)[0]
            if base not in seen:
                seen.add(base)
                lines.append(self.edges[eid]["geometry"])
        points = [p for line in lines for p in line]
        name = self.names.get(road_id) or f"{self.edges[ids[0]]['name']} segment"
        return {"id": road_id, "name": name, "edge_ids": ids, "lines": lines,
                "lon": sum(p[0] for p in points) / len(points), "lat": sum(p[1] for p in points) / len(points)}

    def road_for_edge(self, edge_id):
        return self.owner.get(edge_id) or "seg:" + (edge_id.rsplit(":", 1)[0] if edge_id.endswith((":f", ":b")) else edge_id)

    def kernel(self, road_ids, households):
        key = (tuple(road_ids), tuple((h["id"], h.get("node") or self.nodes[h["id"]]) for h in households))
        if key not in self.kernels:
            if len(self.kernels) >= 32:
                self.kernels.pop(next(iter(self.kernels)))
            self.kernels[key] = ReachKernel(self.graph, self.base_node, dict(key[1]),
                                            {r: self.road(r)["edge_ids"] for r in road_ids})
        return self.kernels[key]


def _now():
    return datetime.now(timezone.utc).isoformat()


def clock(minute):
    return f"{minute // 60 % 24:02d}:{minute % 60:02d}"


class Exercise:
    def __init__(self, world: World, state: dict):
        self.world, self.state = world, state

    # ------------------------------------------------------------------ creation
    @classmethod
    def create(cls, world, hazard="flood", seed=scenario.DEFAULT_SEED):
        if hazard not in HAZARDS:
            raise ExerciseError("Unknown incident type")
        state = {"id": "".join(secrets.choice(CODE_ALPHABET) for _ in range(6)), "hazard": hazard, "seed": seed,
                 "created_at": _now(), "revision": 0, "minute": scenario.START_MIN, "budget": scenario.BUDGET,
                 "checks": [], "reports": [], "roads": {}, "extra_households": [], "assessments": [],
                 "log": [], "rank_log": [], "last_ranking": [], "finished": False}
        ex = cls(world, state)
        for row in scenario.opening_reports(ex.hazard):
            ex._store_report({**row, "simulated": True})
        ex._log("system", f"Exercise opened with {len(state['reports'])} synthetic reports.")
        ex._remember_ranking()
        return ex

    @property
    def hazard(self):
        return {**HAZARDS[self.state["hazard"]], "key": self.state["hazard"]}

    @property
    def households(self):
        return [*scenario.HOUSEHOLDS, *self.state["extra_households"]]

    # ------------------------------------------------------------------ reports
    def _log(self, kind, text, **extra):
        self.state["log"].append({"id": len(self.state["log"]) + 1, "minute": self.state["minute"],
                                  "clock": clock(self.state["minute"]), "at": _now(), "kind": kind, "text": text, **extra})

    def _store_report(self, row):
        s = self.state
        report = {"id": f"R{len(s['reports']) + 1:03d}", "client_id": None, "lang": "en", "state": "received",
                  "duplicate_of": None, "outcome": None, "simulated": False, "received_at": _now(), **row}
        if report["received_min"] is None:
            report["received_min"] = s["minute"]
        if report["kind"] == "road":
            self.world.road(report["road_id"])
            report["duplicate_of"] = evidence.find_duplicate(report, s["reports"])
            road = s["roads"].setdefault(report["road_id"], {"status": "unresolved", "basis": None})
            if road["status"] != "unresolved":
                report["outcome"] = "agrees" if road["status"] == ("blocked" if report["condition"] == "blocked" else "open") \
                    else "conflicts" if report["condition"] != "unknown" else None
        s["reports"].append(report)
        return report

    def add_report(self, row: dict):
        """Idempotent on client_id, so a phone may safely retry forever."""
        s = self.state
        known = next((r for r in s["reports"] if r["client_id"] and r["client_id"] == row["client_id"]), None)
        if known:
            return known, True
        if s["finished"]:
            raise ExerciseError("This exercise has ended")
        if len(s["reports"]) >= MAX_REPORTS:
            raise ExerciseError("This exercise has reached its report limit")
        if row["kind"] == "road" and row["road_id"] not in self.world.catalog and not row["road_id"].startswith("seg:"):
            raise ExerciseError("Unknown road")
        if row.get("household_id") and row["household_id"] not in {h["id"] for h in self.households}:
            raise ExerciseError("Unknown household")
        row = {**row, "note": evidence.redact(row.get("note", ""))[:280]}
        report = self._store_report({**row, "received_min": s["minute"]})
        if report["kind"] == "road":
            self._after(f"New report on {self.world.road(report['road_id'])['name']}", report["road_id"])
        self._touch()
        return report, False

    def add_household(self, client_id, lon, lat, place, people):
        """A native-app SOS becomes one more point in the access calculation."""
        found = next((h for h in self.state["extra_households"] if h["client_id"] == client_id), None)
        if found:
            return found["id"]
        node, snap = nearest_node(self.world.graph, lon, lat)
        if snap > 800:
            return None
        home = {"id": f"P{len(self.state['extra_households']) + 1:02d}", "client_id": client_id, "place": place or "iPhone request",
                "lon": lon, "lat": lat, "people": people or 1, "node": node, "native": True}
        self.state["extra_households"].append(home)
        return home["id"]

    def report(self, report_id):
        found = next((r for r in self.state["reports"] if r["id"] == report_id), None)
        if not found:
            raise ExerciseError("Unknown report")
        return found

    def acknowledge(self, report_id):
        report = self.report(report_id)
        if report["state"] == "received":
            report["state"] = "acknowledged"
            self._log("acknowledge", f"Coordinator acknowledged {report_id}.", report_id=report_id)
            self._touch()
        return report

    # ------------------------------------------------------------------ analysis
    def road_evidence(self):
        grouped = {r: [] for r in self.state["roads"]}
        for report in self.state["reports"]:
            if report["kind"] == "road":
                grouped[report["road_id"]].append(report)
        stale = self.hazard["stale_after_min"]
        return {r: {**evidence.assess(rows, self.state["minute"], stale), "report_ids": [x["id"] for x in rows]}
                for r, rows in grouped.items()}

    def picture(self, assumption="evidence", override=None, detail=True):
        """``override`` previews a finding: {road_id: 'blocked'|'open'}."""
        ev = self.road_evidence()
        status = {r: v["status"] for r, v in self.state["roads"].items()} | (override or {})
        unresolved = [r for r in status if status[r] == "unresolved"]       # first-reported first
        q = {r: plausibility(ev[r]["blocked"], ev[r]["passable"], assumption) for r in unresolved}
        kernel = self.world.kernel(list(status), self.households)
        blocked = [r for r in status if status[r] == "blocked"]
        return analyze(kernel, unresolved, q, blocked, detail), q, ev

    def counts(self, access):
        out = {"reachable": 0, "uncertain": 0, "cut_off": 0}
        for weight in access.values():
            out[status_of(weight)] += 1
        return out

    def _remember_ranking(self):
        picture, _, ev = self.picture()
        self.state["last_ranking"] = [
            {"road_id": r, "value": picture.roads[r]["value"], "rank": i + 1,
             "depends_on": [d["road_id"] for d in picture.roads[r]["depends_on"]],
             "evidence": [ev[r]["blocked"], ev[r]["passable"]]} for i, r in enumerate(picture.ranking)]

    def _after(self, cause, cause_road=None):
        """Compare the ranking before and after one event, and say why each road moved."""
        before = {row["road_id"]: row for row in self.state["last_ranking"]}
        self._remember_ranking()
        changes, name = [], lambda r: self.world.road(r)["name"]
        shifted = {r["road_id"] for r in self.state["last_ranking"]
                   if r["road_id"] in before and before[r["road_id"]]["evidence"] != r["evidence"]}
        for row in self.state["last_ranking"]:
            old, rid = before.get(row["road_id"]), row["road_id"]
            if old and abs(old["value"] - row["value"]) < 0.05:
                continue        # a pure shuffle caused by another road is not worth a sentence
            if old is None:
                reason = "First report on this road, so it is now an open question."
            elif rid == cause_road or (cause_road is None and old["evidence"] != row["evidence"]):
                reason = "The evidence on this road changed."
            elif cause_road and (cause_road in old["depends_on"] or cause_road in row["depends_on"]):
                more = row["value"] > old["value"]
                reason = f"{name(cause_road)} serves some of the same households, so this answer now matters {'more' if more else 'less'}."
            elif old["evidence"] != row["evidence"]:
                reason = "An older report passed the staleness limit and now counts half."
            elif linked := next((d for d in row["depends_on"] if d in shifted), None):
                reason = f"The evidence on {name(linked)} changed, and it serves some of the same households."
            else:
                reason = "Other evidence shifted what is still uncertain."
            changes.append({"road_id": rid, "from_rank": old and old["rank"], "to_rank": row["rank"],
                            "from_value": old and old["value"], "to_value": row["value"], "reason": reason})
        self.state["rank_log"].append({"minute": self.state["minute"], "clock": clock(self.state["minute"]), "cause": cause,
                                       "cause_road": cause_road, "changes": changes})

    # ------------------------------------------------------------------ decisions
    @property
    def pending(self):
        return [a for a in self.state["assessments"] if a["status"] == "pending"]

    def _propose(self, road_id, condition, source, basis):
        finding = "blocked" if condition == "blocked" else "open"
        before, _, _ = self.picture(detail=False)
        after, _, _ = self.picture(override={road_id: finding}, detail=False)
        changed = [{"household_id": h, "from": status_of(w), "to": status_of(after.access[h])}
                   for h, w in before.access.items() if status_of(w) != status_of(after.access[h])]
        self.state["assessments"].append({
            "id": f"A{len(self.state['assessments']) + 1:02d}", "road_id": road_id, "finding": finding, "source": source,
            "basis": basis, "status": "pending", "minute": self.state["minute"], "decided_minute": None,
            "before": self.counts(before.access), "after": self.counts(after.access),
            "bits_before": before.total_bits, "bits_after": after.total_bits, "changed": changed, "note": ""})

    def field_check(self, road_id):
        s = self.state
        if s["finished"]:
            raise ExerciseError("This exercise has ended")
        if self.pending:
            raise ExerciseError("Decide the waiting finding first")
        if len(s["checks"]) >= s["budget"]:
            raise ExerciseError("No field checks left")
        if road_id not in s["roads"] or s["roads"][road_id]["status"] != "unresolved":
            raise ExerciseError("This road is not an open question")
        if any(c["road_id"] == road_id for c in s["checks"]):
            raise ExerciseError("This road was already checked; review the held finding")
        rank = next(r for r in s["last_ranking"] if r["road_id"] == road_id)
        s["minute"] += scenario.CHECK_MIN
        truth = scenario.hidden_truth(road_id, s["seed"])
        name = self.world.road(road_id)["name"]
        s["checks"].append({"road_id": road_id, "minute": s["minute"], "rank_when_chosen": rank["rank"],
                            "ranked_roads": len(s["last_ranking"]), "value_when_chosen": rank["value"], "finding": truth})
        self._log("check", f"Simulated field check of {name}: {truth}.", road_id=road_id)
        self._propose(road_id, truth, "field_check", "Simulated field check, treated as accurate in this exercise")
        self._touch()

    def decide(self, assessment_id, decision, note=""):
        found = next((a for a in self.state["assessments"] if a["id"] == assessment_id), None)
        if not found:
            raise ExerciseError("Unknown assessment")
        if found["status"] == "approved" or (found["status"] == "held" and decision != "approve"):
            raise ExerciseError("Already decided")
        if self.state["finished"]:
            raise ExerciseError("This exercise has ended")
        first = found["status"] == "pending"
        road, name = self.state["roads"][found["road_id"]], self.world.road(found["road_id"])["name"]
        found.update(status="approved" if decision == "approve" else "held", decided_minute=self.state["minute"],
                     note=evidence.redact(note)[:280])
        if decision == "approve":
            road.update(status=found["finding"], basis=found["source"])
            for r in self.state["reports"]:
                if r["kind"] == "road" and r["road_id"] == found["road_id"] and r["condition"] != "unknown":
                    r["outcome"] = "agrees" if (r["condition"] == "blocked") == (found["finding"] == "blocked") else "conflicts"
            self._log("approve", f"Coordinator approved: {name} is {found['finding']}.", road_id=found["road_id"], assessment_id=assessment_id)
            self._after(f"{name} confirmed {found['finding']}", found["road_id"])
        else:
            self._log("hold", f"Coordinator held the finding on {name}. The access picture did not change.",
                      road_id=found["road_id"], assessment_id=assessment_id)
        if first and found["source"] == "field_check":
            self._timeline(len(self.state["checks"]))
        self._touch()

    def _timeline(self, checks):
        """Scripted arrivals. Their content is synthetic; any road state comes from the seeded draw."""
        s = self.state
        if checks == 1:
            for row in scenario.held_reports(self.hazard):
                self._store_report({**row, "simulated": True})
            self._log("connectivity", "Phones in a dead zone reconnected. 3 held reports arrived late.")
            self._after("3 delayed reports arrived from phones that were offline")
        elif checks == 2:
            road = next((r for r in scenario.OFFICIAL_ORDER if s["roads"].get(r, {}).get("status") == "unresolved"
                         and not any(a["road_id"] == r for a in s["assessments"])), None)
            if road:
                truth, name = scenario.hidden_truth(road, s["seed"]), self.world.road(road)["name"]
                self._log("official", f"Simulated road crew reported {name}: {truth}.", road_id=road)
                self._propose(road, truth, "official_update", "Simulated road-crew inspection; no field check spent")

    def finish(self):
        if not self.state["finished"]:
            if self.pending:
                raise ExerciseError("Decide the waiting finding first")
            self.state["finished"] = True
            self._log("system", "Coordinator ended the exercise.")
            self._touch()

    def _touch(self):
        self.state["revision"] += 1

    # ------------------------------------------------------------------ views
    def view(self):
        """Everything Command may see. The hidden road states are never included."""
        s = self.state
        picture, q, ev = self.picture()
        others = {a: self.picture(a, detail=False)[0].ranking for a in ASSUMPTIONS if a != "evidence"}
        held = {a["road_id"]: a["id"] for a in s["assessments"] if a["status"] == "held"}
        moves = {}      # everything that happened at this clock time, merged into one before/after per road
        for entry in (e for e in s["rank_log"] if e["minute"] == s["minute"]):
            for c in entry["changes"]:
                first = moves.get(c["road_id"])
                moves[c["road_id"]] = {**c, "from_rank": first["from_rank"], "from_value": first["from_value"],
                                       "reason": first["reason"] if first["reason"] == c["reason"] else f"{first['reason']} {c['reason']}"} if first else c
        roads = []
        for rid, meta in s["roads"].items():
            info = {**{k: v for k, v in self.world.road(rid).items() if k != "edge_ids"}, **meta, "evidence": ev[rid],
                    "held_assessment": held.get(rid), "checked": any(c["road_id"] == rid for c in s["checks"])}
            if meta["status"] == "unresolved":
                d = picture.roads[rid]
                ranks = [picture.ranking.index(rid) + 1, *(o.index(rid) + 1 for o in others.values())]
                info.update(rank=ranks[0], value=d["value"], blocked_weight=q[rid], pivotal=d["pivotal"], alone=d["alone"],
                            depends_on=d["depends_on"], if_open=d["if_open"], if_blocked=d["if_blocked"],
                            rank_range=[min(ranks), max(ranks)], move=moves.get(rid))
            roads.append(info)
        roads.sort(key=lambda r: (r["status"] != "unresolved", r.get("rank", 0)))
        requests = {r["household_id"]: r for r in s["reports"] if r["kind"] == "assistance" and r.get("household_id")}
        homes = [{"id": h["id"], "place": h["place"], "lon": h["lon"], "lat": h["lat"], "people": h["people"],
                  "native": h.get("native", False), "weight": picture.access[h["id"]],
                  "status": status_of(picture.access[h["id"]]), "request": h["id"] in requests} for h in self.households]
        return {
            "id": s["id"], "revision": s["revision"], "hazard": {"id": s["hazard"], "label": self.hazard["label"],
            "stale_after_min": self.hazard["stale_after_min"]}, "seed": s["seed"], "clock": clock(s["minute"]), "minute": s["minute"],
            "budget": s["budget"], "checks_used": len(s["checks"]), "checks": s["checks"], "finished": s["finished"],
            "base": {"lon": self.world.base["lon"], "lat": self.world.base["lat"]},
            "households": homes, "household_order": [h["id"] for h in homes], "counts": self.counts(picture.access),
            "total_bits": picture.total_bits, "method": picture.method, "states": picture.states, "roads": roads,
            "reports": [{**{k: v for k, v in r.items() if k != "client_id"}, "observed": clock(r["observed_min"]), "received": clock(r["received_min"]),
                         "stale": r["kind"] == "road" and s["minute"] - r["observed_min"] > self.hazard["stale_after_min"]}
                        for r in reversed(s["reports"])],
            "assessments": s["assessments"], "log": s["log"], "rank_log": s["rank_log"], "assumptions": ASSUMPTIONS}

    def mine(self, client_ids):
        """A resident sees only reports whose client id their own device already holds."""
        out, wanted = [], set(client_ids)
        for r in self.state["reports"]:
            if r["client_id"] in wanted:
                road = self.state["roads"].get(r["road_id"]) if r["kind"] == "road" else None
                out.append({"client_id": r["client_id"], "id": r["id"], "state": r["state"], "received": clock(r["received_min"]),
                            "road_status": road and road["status"], "outcome": r["outcome"], "duplicate": bool(r["duplicate_of"])})
        return out
