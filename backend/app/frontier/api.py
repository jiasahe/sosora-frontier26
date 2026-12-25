"""HTTP and WebSocket surface for Community, Command and the native app bridge."""
from __future__ import annotations

import json
import re
import os
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from app.frontier import after_action, scenario
from app.frontier.exercise import Exercise, ExerciseError, World, clock
from app.frontier.hazards import HAZARDS, NOT_PREDICTED, public
from app.routing import incident_routes

router = APIRouter()
EVALUATION = Path(__file__).parent / "data" / "evaluation.json"
CACHE_LIMIT, STORE_LIMIT = 100, 2000


def hosted() -> bool:
    return os.getenv("HOSTED_DEMO", "").lower() == "true"


class Manager:
    """Exercises live in SQLite; memory only caches them. Each code has its own sockets."""

    def __init__(self, engine):
        self.engine, self.conn = engine, engine.store.conn
        self.conn.execute("create table if not exists exercises (id text primary key, body text not null, updated_at text not null)")
        self.conn.execute("create table if not exists frontier_settings (key text primary key, value text)")
        self.conn.commit()
        self.world = World(engine.graph, engine.anchors)
        self.cache: OrderedDict[str, Exercise] = OrderedDict()
        self.sockets: dict[str, set] = {}

    def get(self, code: str) -> Exercise:
        code = code.upper()
        if code not in self.cache:
            row = self.conn.execute("select body from exercises where id = ?", (code,)).fetchone()
            if row is None:
                raise HTTPException(404, "Exercise not found")
            self.cache[code] = Exercise(self.world, json.loads(row[0]))
        self.cache.move_to_end(code)
        while len(self.cache) > CACHE_LIMIT:
            self.cache.popitem(last=False)
        return self.cache[code]

    def save(self, ex: Exercise):
        self.conn.execute("insert or replace into exercises values (?, ?, ?)",
                          (ex.state["id"], json.dumps(ex.state), datetime.now(timezone.utc).isoformat()))
        self.conn.execute("delete from exercises where id not in (select id from exercises order by updated_at desc limit ?)", (STORE_LIMIT,))
        self.conn.commit()

    def create(self, hazard, seed):
        ex = Exercise.create(self.world, hazard, seed)
        self.cache[ex.state["id"]] = ex
        self.save(ex)
        return ex

    # The native app has no exercise code, so one exercise at a time receives its reports.
    @property
    def native(self) -> Optional[str]:
        row = self.conn.execute("select value from frontier_settings where key = 'native'").fetchone()
        return row and row[0]

    def link_native(self, code: Optional[str]):
        self.conn.execute("insert or replace into frontier_settings values ('native', ?)", (code,))
        self.conn.commit()

    def native_exercise(self) -> Optional[Exercise]:
        try:
            ex = self.get(self.native) if self.native else None
        except HTTPException:
            return None
        return None if ex is None or ex.state["finished"] else ex

    async def announce(self, ex: Exercise):
        self.save(ex)
        code = ex.state["id"]
        for socket in list(self.sockets.get(code, ())):
            try:
                await socket.send_json({"type": "exercise", "revision": ex.state["revision"]})
            except Exception:
                self.sockets[code].discard(socket)


def manager(app) -> Manager:
    if not hasattr(app.state, "frontier"):
        app.state.frontier = Manager(app.state.engine)
    return app.state.frontier


def warm(app) -> Manager:
    """Load the road index and calculate the start-page example once, at startup, so the first visitor does not wait."""
    m = manager(app)
    if not hasattr(m, "example"):
        roads = Exercise.create(m.world).view()["roads"]
        row = lambda r: {"name": r["name"], "reports": len(r["evidence"]["report_ids"]), "households": len(r["pivotal"])}
        m.example = {"loudest": row(max(roads, key=lambda r: len(r["evidence"]["report_ids"]))), "most_informative": row(roads[0])}
    return m


def guard(action):
    try:
        return action()
    except ExerciseError as exc:
        raise HTTPException(409, str(exc))


def command_view(m: Manager, ex: Exercise) -> dict:
    return {**ex.view(), "native_linked": m.native == ex.state["id"], "hosted": hosted()}


# ------------------------------------------------------------------- exercise
class CreateIn(BaseModel):
    hazard: str = "flood"
    seed: int = Field(default=scenario.DEFAULT_SEED, ge=0, le=999_999)


@router.get("/api/hazards")
async def hazards(request: Request):
    """Incident types, plus the opening exercise's loudest and most informative road, calculated here."""
    m = warm(request.app)
    return {"hazards": public(), "not_predicted": NOT_PREDICTED, "example": m.example}


@router.post("/api/exercise")
async def create(body: CreateIn, request: Request):
    m = manager(request.app)
    ex = guard(lambda: m.create(body.hazard, body.seed))
    if not hosted():        # On a shared public server, linking must be a deliberate choice.
        m.link_native(ex.state["id"])
    return command_view(m, ex)


@router.get("/api/exercise/{code}")
async def read(code: str, request: Request):
    m = manager(request.app)
    return command_view(m, m.get(code))


class CheckIn(BaseModel):
    road_id: str = Field(max_length=80)


@router.post("/api/exercise/{code}/checks")
async def check(code: str, body: CheckIn, request: Request):
    m = manager(request.app)
    ex = m.get(code)
    guard(lambda: ex.field_check(body.road_id))
    await m.announce(ex)
    return command_view(m, ex)


class DecisionIn(BaseModel):
    decision: Literal["approve", "hold"]
    note: str = Field(default="", max_length=280)


@router.post("/api/exercise/{code}/assessments/{assessment_id}")
async def decide(code: str, assessment_id: str, body: DecisionIn, request: Request):
    m = manager(request.app)
    ex = m.get(code)
    guard(lambda: ex.decide(assessment_id, body.decision, body.note))
    await m.announce(ex)
    return command_view(m, ex)


@router.post("/api/exercise/{code}/reports/{report_id}/acknowledge")
async def acknowledge(code: str, report_id: str, request: Request):
    m = manager(request.app)
    ex = m.get(code)
    report = guard(lambda: ex.acknowledge(report_id))
    incident = next((i for i in m.engine.incidents if i["client_id"] == report["client_id"]), None) if report["client_id"] else None
    if incident and m.native == ex.state["id"]:      # the phone reads this status from the original endpoint
        incident["status"] = "Acknowledged"
        m.engine.store.save_incident(incident)
        m.engine.revision += 1
        await request.app.state.hub.broadcast({"type": "state", "state": m.engine.public_state()})
    await m.announce(ex)
    return command_view(m, ex)


@router.post("/api/exercise/{code}/finish")
async def finish(code: str, request: Request):
    m = manager(request.app)
    ex = m.get(code)
    guard(ex.finish)
    await m.announce(ex)
    return command_view(m, ex)


class NativeIn(BaseModel):
    linked: bool


@router.post("/api/exercise/{code}/native")
async def native(code: str, body: NativeIn, request: Request):
    m = manager(request.app)
    ex = m.get(code)
    if body.linked:
        m.link_native(ex.state["id"])
    elif m.native == ex.state["id"]:
        m.link_native(None)
    await m.announce(ex)
    return command_view(m, ex)


@router.get("/api/exercise/{code}/route/{household_id}")
async def route(code: str, household_id: str, request: Request):
    """The original SOSora routing engine, with confirmed blocked roads closed."""
    m = manager(request.app)
    ex = m.get(code)
    home = next((h for h in ex.households if h["id"] == household_id), None)
    if home is None:
        raise HTTPException(404, "Unknown household")
    closed = [e for r, meta in ex.state["roads"].items() if meta["status"] == "blocked" for e in m.world.road(r)["edge_ids"]]
    found = incident_routes(m.world.graph, [m.world.base], [home], closed, m.world.route_snaps)[home["id"]]
    used = set(found["edge_ids"])
    uncertain = [r for r, meta in ex.state["roads"].items() if meta["status"] == "unresolved" and used.intersection(m.world.road(r)["edge_ids"])]
    return {"status": found["status"], "length_m": found["length_m"], "geometry": found["geometry"], "uses_unresolved": uncertain,
            "note": "Shortest graph path with confirmed closures only. Not a safety statement or a travel time."}


@router.get("/api/exercise/{code}/roads/{road_id}/routes")
async def road_routes(code: str, road_id: str, request: Request, state: Literal["now", "open", "blocked"] = "now"):
    """Shortest graph routes to the households this road could affect, for the map preview."""
    m = manager(request.app)
    ex = m.get(code)
    picture, _, _ = ex.picture(detail=False)
    if road_id not in picture.roads:
        raise HTTPException(404, "Not an open question")
    homes = [h for h in ex.households if h["id"] in picture.roads[road_id]["pivotal"]]
    blocked = [r for r, meta in ex.state["roads"].items() if meta["status"] == "blocked"] + ([road_id] if state == "blocked" else [])
    closed = [e for r in blocked for e in m.world.road(r)["edge_ids"]]
    found = incident_routes(m.world.graph, [m.world.base], homes, closed, m.world.route_snaps)
    return {"road_id": road_id, "state": state, "routes": [{"household_id": h, "status": r["status"], "geometry": r["geometry"]} for h, r in found.items()]}


@router.get("/api/exercise/{code}/after-action")
async def report(code: str, request: Request):
    return after_action.build(manager(request.app).get(code))


@router.get("/api/exercise/{code}/after-action.md")
async def report_markdown(code: str, request: Request):
    ex = manager(request.app).get(code)
    return PlainTextResponse(after_action.markdown(after_action.build(ex)), media_type="text/markdown",
                             headers={"Content-Disposition": f'attachment; filename="sosora-after-action-{ex.state["id"]}.md"'})


@router.get("/api/evaluation")
def evaluation():
    if not EVALUATION.exists():
        raise HTTPException(404, "Run python -m app.frontier.benchmark first")
    return json.loads(EVALUATION.read_text())


# ------------------------------------------------------------------- community
class ReportIn(BaseModel):
    client_id: str = Field(min_length=8, max_length=64)
    kind: Literal["checkin", "assistance", "road"]
    household_id: Optional[str] = Field(default=None, max_length=8)
    road_id: Optional[str] = Field(default=None, max_length=80)
    condition: Optional[Literal["passable", "blocked", "unknown"]] = None
    cause: Optional[str] = Field(default=None, max_length=20)
    status: Optional[Literal["safe", "need_help"]] = None
    needs: list[Literal["medical", "oxygen", "water", "transport", "power", "other"]] = Field(default_factory=list, max_length=6)
    note: str = Field(default="", max_length=280)
    lang: Literal["en", "es"] = "en"
    waited_s: int = Field(default=0, ge=0, le=7 * 86400)      # how long this device held it


class BatchIn(BaseModel):
    reports: list[ReportIn] = Field(min_length=1, max_length=25)


class MineIn(BaseModel):
    client_ids: list[str] = Field(max_length=100)


@router.get("/api/community/{code}")
async def community(code: str, request: Request):
    """What a resident's phone needs. No other resident's reports are included."""
    m = manager(request.app)
    ex = m.get(code)
    hazard = ex.hazard
    return {"id": ex.state["id"], "clock": clock(ex.state["minute"]), "finished": ex.state["finished"],
            "hazard": {"id": hazard["key"], "label": hazard["label"], "causes": hazard["causes"], "question": hazard["question"]},
            "households": [{k: h[k] for k in ("id", "place", "lon", "lat", "people")} for h in scenario.HOUSEHOLDS],
            "roads": [{k: v for k, v in m.world.road(r["id"]).items() if k in ("id", "name", "lon", "lat")}
                      for r in scenario.ROADS if r["id"] in m.world.catalog]}


@router.post("/api/community/{code}/reports")
async def submit(code: str, body: BatchIn, request: Request):
    """Retry-safe. Each result says exactly what Command stored, or why it refused."""
    m = manager(request.app)
    ex = m.get(code)
    results, changed = [], False
    for r in body.reports:
        try:
            if r.kind == "road" and (not r.road_id or not r.condition):
                raise ExerciseError("A road report needs a road and a condition")
            if r.kind != "road" and not r.household_id:
                raise ExerciseError("Choose an exercise household")
            waited = min(r.waited_s // 60, 24 * 60)
            row = dict(r.model_dump(exclude={"waited_s"}), channel="web", reporter="Web " + r.client_id[-4:].upper(),
                       observed_min=ex.state["minute"] - waited, held_offline=r.waited_s >= 5)
            if r.kind != "road":
                row.update(road_id=None, condition=None)
            stored, duplicate = ex.add_report(row)
            results.append({"client_id": r.client_id, "ok": True, "id": stored["id"], "duplicate": duplicate})
            changed |= not duplicate
            if r.kind == "assistance" and not duplicate and m.native == ex.state["id"]:
                home = next(h for h in ex.households if h["id"] == r.household_id)
                # Same store the iPhone app and the original Command map already read.
                m.engine.add_incident({"client_id": r.client_id, "source_id": "seed_exercise_web", "lon": home["lon"], "lat": home["lat"],
                                       "place": home["place"], "people_affected": home["people"],
                                       "message": "[SIMULATED] " + (stored["note"] or "Assistance request: " + (", ".join(r.needs) or "unspecified"))})
                await request.app.state.hub.broadcast({"type": "state", "state": m.engine.public_state()})
        except ExerciseError as exc:
            results.append({"client_id": r.client_id, "ok": False, "error": str(exc)})
    if changed:
        await m.announce(ex)
    return {"results": results, "mine": ex.mine([r.client_id for r in body.reports])}


@router.post("/api/community/{code}/mine")
async def mine(code: str, body: MineIn, request: Request):
    ex = manager(request.app).get(code)
    return {"reports": ex.mine(body.client_ids), "clock": clock(ex.state["minute"]), "finished": ex.state["finished"]}


@router.websocket("/ws/exercise/{code}")
async def socket(websocket: WebSocket, code: str):
    m = manager(websocket.app)
    try:
        ex = m.get(code)
    except HTTPException:
        await websocket.close(code=4404)
        return
    await websocket.accept()
    peers = m.sockets.setdefault(ex.state["id"], set())
    peers.add(websocket)
    try:
        await websocket.send_json({"type": "exercise", "revision": ex.state["revision"]})
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        peers.discard(websocket)
        if not peers:
            m.sockets.pop(ex.state["id"], None)


# ------------------------------------------------------------------- native app bridge
# These run after the original endpoint has done its work. A full or closed exercise
# must never turn a report the phone already delivered into an error.
def _quietly(ex, row):
    try:
        ex.add_report(row)
    except ExerciseError:
        pass


async def mirror_native_sos(app, incident: dict):
    """Copy an iPhone SOS into the linked exercise. The original incident is untouched."""
    m = manager(app)
    ex = m.native_exercise()
    if ex is None:
        return
    home = ex.add_household(incident["client_id"], incident["lon"], incident["lat"], incident.get("place"), incident.get("people_affected"))
    _quietly(ex, dict(client_id=incident["client_id"], kind="assistance", channel="ios", reporter="iPhone app", household_id=home,
                       note=incident["message"], needs=[], status="need_help", observed_min=ex.state["minute"], held_offline=False,
                       road_id=None, condition=None))
    await m.announce(ex)


NATIVE_NOTE = re.compile(r"(?:^|\s)Observed \w{3} \d")      # the app appends its own time, place and match details here


async def mirror_native_road(app, radio_id: str, segment_id: str, condition: str, evidence_text: str):
    """Copy an iPhone road report into the linked exercise as unverified evidence."""
    m = manager(app)
    ex = m.native_exercise()
    if ex is None:
        return
    _quietly(ex, dict(client_id=radio_id, kind="road", channel="ios", reporter="iPhone responder", household_id=None,
                       road_id=m.world.road_for_edge(segment_id), condition=condition, note=NATIVE_NOTE.split(evidence_text)[0],
                       needs=[], status=None, observed_min=ex.state["minute"], held_offline=False))
    await m.announce(ex)
