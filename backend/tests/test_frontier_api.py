import pytest
from fastapi.testclient import TestClient

from app.factory import create_app
from app.routing import load_anchors, load_graph


@pytest.fixture(scope="module")
def network():
    return load_graph()


@pytest.fixture
def api(network, tmp_path, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.delenv("HOSTED_DEMO", raising=False)
    return TestClient(create_app(network, load_anchors(), str(tmp_path / "x.db")))


def report(n=1, **kw):
    return dict(client_id=f"web-0000{n}", kind="road", road_id="beverly", condition="blocked") | kw


def test_community_to_command_round_trip(api):
    code = api.post("/api/exercise", json={}).json()["id"]
    page = api.get(f"/api/community/{code.lower()}").json()
    assert len(page["roads"]) == 10 and "reports" not in page
    with api.websocket_connect(f"/ws/exercise/{code}") as ws:
        first = ws.receive_json()["revision"]
        out = api.post(f"/api/community/{code}/reports", json={"reports": [
            report(1, waited_s=1500), report(2, kind="assistance", household_id="H02", needs=["oxygen"], note="call 828-555-0100"),
            report(3, road_id="nope")]}).json()
        assert ws.receive_json()["revision"] > first
    assert [r["ok"] for r in out["results"]] == [True, True, False]
    state = api.get(f"/api/exercise/{code}").json()
    road = next(r for r in state["reports"] if r["id"] == out["results"][0]["id"])
    assert road["held_offline"] and road["observed"] == "07:35" and road["received"] == "08:00"
    help_ = next(r for r in state["reports"] if r["id"] == out["results"][1]["id"])
    assert help_["note"] == "call [removed]" and help_["state"] == "received"
    again = api.post(f"/api/community/{code}/reports", json={"reports": [report(1)]}).json()
    assert again["results"][0]["duplicate"] is True
    api.post(f"/api/exercise/{code}/reports/{help_['id']}/acknowledge")
    mine = api.post(f"/api/community/{code}/mine", json={"client_ids": ["web-00002"]}).json()["reports"]
    assert [(m["client_id"], m["state"]) for m in mine] == [("web-00002", "acknowledged")]


def test_errors_are_clear(api):
    assert api.get("/api/exercise/ZZZZZZ").status_code == 404
    assert api.post("/api/exercise", json={"hazard": "meteor"}).status_code == 409
    code = api.post("/api/exercise", json={}).json()["id"]
    assert api.post(f"/api/exercise/{code}/checks", json={"road_id": "shope-creek"}).status_code == 409
    assert api.post(f"/api/community/{code}/reports", json={"reports": [report(condition="fine")]}).status_code == 422


def test_full_exercise_over_http(api):
    state = api.post("/api/exercise", json={"hazard": "wildfire", "seed": 7}).json()
    code = state["id"]
    while state["checks_used"] < state["budget"]:
        pick = next(r["id"] for r in state["roads"] if r["status"] == "unresolved")
        state = api.post(f"/api/exercise/{code}/checks", json={"road_id": pick}).json()
        while waiting := [a for a in state["assessments"] if a["status"] == "pending"]:
            state = api.post(f"/api/exercise/{code}/assessments/{waiting[0]['id']}", json={"decision": "approve"}).json()
    assert api.get(f"/api/exercise/{code}/after-action").json()["comparison"] is None
    assert api.post(f"/api/exercise/{code}/finish").json()["finished"]
    assert api.get(f"/api/exercise/{code}/after-action").json()["comparison"]["strategies"]["value"]["curve"]
    text = api.get(f"/api/exercise/{code}/after-action.md")
    assert "Wildfire" in text.text and "attachment" in text.headers["content-disposition"]


def test_exercise_survives_a_restart(network, tmp_path):
    path = str(tmp_path / "keep.db")
    first = TestClient(create_app(network, load_anchors(), path))
    code = first.post("/api/exercise", json={}).json()["id"]
    first.post(f"/api/community/{code}/reports", json={"reports": [report()]})
    second = TestClient(create_app(network, load_anchors(), path))
    assert len(second.get(f"/api/exercise/{code}").json()["reports"]) == 18


def test_native_app_contract_feeds_the_linked_exercise(api):
    """Bodies below are exactly what ios-app APIClient.swift sends."""
    code = api.post("/api/exercise", json={}).json()["id"]
    sos = dict(client_id="SOS-1A2B3C4D", message="Medical. Needs help", people=2, place="Bee Tree Road", lat=35.63129, lng=-82.40719)
    created = api.post("/api/incidents", json=sos)
    assert created.status_code == 200 and created.json()["status"] == "Received"
    state = api.get(f"/api/exercise/{code}").json()
    phone = next(h for h in state["households"] if h["native"])
    assert phone["status"] == "uncertain"      # behind Warren Wilson Road bridge
    entry = next(r for r in state["reports"] if r["channel"] == "ios")
    api.post(f"/api/exercise/{code}/reports/{entry['id']}/acknowledge")
    # The phone looks up its own id and must see the acknowledgement, once.
    seen = [i for i in api.get("/api/mobile/state").json()["incidents"] if i["id"] == "SOS-1A2B3C4D"]
    assert [i["status"] for i in seen] == ["Acknowledged"]
    assert api.patch("/api/incidents/SOS-1A2B3C4D", json={"status": "Resolved"}).json()["status"] == "Resolved"

    segment = next(s for s in api.get("/api/road-segments").json()["segments"] if s["id"].startswith("549633356:"))
    sent = api.post("/api/road-reports", json=dict(segment_id=segment["id"], condition="blocked", source="operator",
                                                   evidence="Deck missing. Observed Dec 24, 2026 at 9:36 PM. Selected road X. Coordinate 35.61533, -82.44067 (Selected road). No photo.", verification="unverified"))
    assert sent.status_code == 200 and sent.json()["radio_id"]
    latest = api.get(f"/api/exercise/{code}").json()["reports"][0]
    assert (latest["road_id"], latest["channel"], latest["condition"]) == ("warren-wilson", "ios", "blocked")


def test_web_request_reaches_the_native_apps_endpoint_only_when_linked(api):
    code = api.post("/api/exercise", json={}).json()["id"]
    ask = lambda n: api.post(f"/api/community/{code}/reports", json={"reports": [report(n, kind="assistance", household_id="H01")]})
    ask(1)
    assert [i["source"] for i in api.get("/api/mobile/state").json()["incidents"]] == ["seed_exercise_web"]
    api.post(f"/api/exercise/{code}/native", json={"linked": False})
    ask(2)
    assert len(api.get("/api/mobile/state").json()["incidents"]) == 1


def test_public_server_never_links_the_phone_without_being_asked(api, monkeypatch):
    monkeypatch.setenv("HOSTED_DEMO", "true")
    state = api.post("/api/exercise", json={}).json()
    assert state["native_linked"] is False and state["hosted"] is True


def test_published_evaluation_is_served_with_losses(api):
    data = api.get("/api/evaluation").json()
    assert data["synthetic"] and data["design"]["primary_metric"] == "errors"
    assert data["cells"]["concentrated_bad"]["losses_to_fifo"]
    assert data["cells"]["concentrated"]["added_after_first_run"] is True


def test_household_route_uses_original_engine(api):
    code = api.post("/api/exercise", json={}).json()["id"]
    route = api.get(f"/api/exercise/{code}/route/H01").json()
    assert route["status"] == "ok" and "warren-wilson" in route["uses_unresolved"]


def test_road_preview_routes_disappear_when_the_only_crossing_is_blocked(api):
    code = api.post("/api/exercise", json={}).json()["id"]
    get = lambda state: api.get(f"/api/exercise/{code}/roads/warren-wilson/routes?state={state}").json()["routes"]
    assert len(get("open")) == 8 and all(r["geometry"] for r in get("open"))
    assert all(r["status"] == "unreachable" for r in get("blocked"))
    assert api.get(f"/api/exercise/{code}/roads/shope-creek/routes").status_code == 404


def test_start_page_example_is_calculated(api):
    example = api.get("/api/hazards").json()["example"]
    assert example["loudest"]["households"] == 0 and example["loudest"]["reports"] > example["most_informative"]["reports"]
