import json

import pytest

from app.frontier import after_action, scenario
from app.frontier.evidence import assess, find_duplicate, redact
from app.frontier.exercise import Exercise, ExerciseError, World
from app.frontier.hazards import HAZARDS
from app.frontier.strategies import compare_exercise
from app.routing import load_anchors, load_graph


@pytest.fixture(scope="module")
def world():
    return World(load_graph(), load_anchors())


def road(**kw):
    return dict(kind="road", channel="web", reporter="r", road_id="beverly", condition="blocked", note="", observed_min=480,
                client_id="c1", held_offline=False) | kw


def test_evidence_rules():
    base = dict(id="R1", kind="road", road_id="x", condition="blocked", reporter="a", note="Water is over the road here now.", observed_min=100)
    assert find_duplicate({**base, "id": "R2", "observed_min": 110}, [base]) == "R1"
    assert find_duplicate({**base, "reporter": "b", "note": "A tree fell."}, [base]) is None      # corroboration
    assert find_duplicate({**base, "observed_min": 200}, [base]) is None                          # a later re-check
    assert find_duplicate({**base, "condition": "passable"}, [base]) is None
    rows = [base, {**base, "condition": "passable", "observed_min": 10}, {**base, "duplicate_of": "R1"}]
    out = assess(rows, now_min=200, stale_after=120)
    assert (out["blocked"], out["passable"]) == (1, .5)
    assert out["flags"] == ["contradictory", "stale", "duplicate"]
    assert redact("call 828-555-0100 or a@b.co at 12:30") == "call [removed] or [removed] at 12:30"


def test_view_never_leaks_hidden_road_states_or_device_ids(world):
    ex = Exercise.create(world)
    ex.add_report(road(client_id="secret-device"))
    text = json.dumps(ex.view())
    assert "hidden" not in text and "road_states" not in text and "secret-device" not in text


def test_a_person_must_approve_before_the_picture_changes(world):
    ex = Exercise.create(world)
    before = ex.view()
    ex.field_check("warren-wilson")
    during = ex.view()
    assert during["counts"] == before["counts"]
    with pytest.raises(ExerciseError):
        ex.field_check("beverly")
    ex.decide("A01", "hold")
    assert next(r for r in ex.view()["roads"] if r["id"] == "warren-wilson")["status"] == "unresolved"
    ex.decide("A01", "approve")
    after = ex.view()
    assert next(r for r in after["roads"] if r["id"] == "warren-wilson")["status"] in {"open", "blocked"}
    assert after["counts"] == ex.state["assessments"][0]["after"] or after["reports"] != before["reports"]
    with pytest.raises(ExerciseError):
        ex.decide("A01", "approve")


def test_budget_is_enforced_and_delayed_reports_arrive_after_first_check(world):
    ex = Exercise.create(world)
    count = len(ex.state["reports"])
    for _ in range(scenario.BUDGET):
        ex.field_check(next(r["road_id"] for r in ex.state["last_ranking"] if not any(a["road_id"] == r["road_id"] for a in ex.state["assessments"])))
        while ex.pending:
            ex.decide(ex.pending[0]["id"], "approve")
    assert len(ex.state["reports"]) == count + 3
    assert any(a["source"] == "official_update" for a in ex.state["assessments"])
    with pytest.raises(ExerciseError, match="No field checks"):
        ex.field_check(ex.state["last_ranking"][0]["road_id"])


def test_new_report_changes_ranking_with_a_reason(world):
    ex = Exercise.create(world)
    assert "shope-creek" not in ex.state["roads"]
    ex.add_report(road(road_id="shope-creek"))
    change = next(c for c in ex.state["rank_log"][-1]["changes"] if c["road_id"] == "shope-creek")
    assert change["from_rank"] is None and change["to_value"] > 0 and "First report" in change["reason"]


def test_confirming_one_of_a_backup_pair_reprices_the_other(world):
    ex = Exercise.create(world)
    value = lambda: next(r for r in ex.view()["roads"] if r["id"] == "buckeye-cove")["value"]
    before = value()
    ex.field_check("christian-creek")
    ex.decide("A01", "approve")
    status = ex.state["roads"]["christian-creek"]["status"]
    assert (value() > before) if status == "blocked" else (value() == 0)


def test_reports_are_idempotent_and_private_to_their_device(world):
    ex = Exercise.create(world)
    first, dup = ex.add_report(road())
    again, dup2 = ex.add_report(road())
    assert (dup, dup2) == (False, True) and first["id"] == again["id"]
    assert [r["client_id"] for r in ex.mine(["c1"])] == ["c1"] and ex.mine(["other"]) == []
    assert ex.mine(["c1"])[0]["road_status"] == "unresolved"


def test_after_action_is_computed_and_comparison_waits_for_the_end(world):
    ex = Exercise.create(world)
    assert after_action.build(ex)["comparison"] is None
    ex.field_check("patton-cove")       # a deliberately poor choice
    ex.decide("A01", "approve")
    ex.finish()
    report = after_action.build(ex)
    assert any("Patton Cove Road bridge" in x and "could not" in x for x in report["improvements"])
    assert any("one dependency" in x for x in report["improvements"])
    s = report["comparison"]["strategies"]
    assert len(s["value"]["picks"]) == len(s["fifo"]["picks"]) == scenario.BUDGET
    assert s["fifo"]["picks"][0] == "patton-cove"
    assert s["coordinator"]["picks"] == ["patton-cove"]
    text = after_action.markdown(report)
    assert "SIMULATED" in text and "not calibrated probabilities" in text
    with pytest.raises(ExerciseError):
        ex.add_report(road(client_id="late"))


def test_state_survives_json_round_trip(world):
    ex = Exercise.create(world)
    ex.field_check("beverly")
    copy = Exercise(world, json.loads(json.dumps(ex.state)))
    assert copy.view() == ex.view()


@pytest.mark.parametrize("hazard", HAZARDS)
def test_every_incident_type_runs_on_the_same_engine(world, hazard):
    ex = Exercise.create(world, hazard)
    view = ex.view()
    assert view["method"] == "exact" and view["roads"][0]["value"] > 0
    assert len(HAZARDS[hazard]["causes"]) == 4 and all(c["es"] for c in HAZARDS[hazard]["causes"])


def test_strategy_comparison_uses_equal_budgets(world):
    ex = Exercise.create(world)
    out = compare_exercise(ex, random_runs=5)
    assert {len(v["curve"]) for k, v in out["strategies"].items() if k != "coordinator"} == {scenario.BUDGET + 1}
    starts = [out["strategies"][k]["curve"][0]["errors"] for k in ("fifo", "value", "random")]
    assert starts[0] == starts[1] == starts[2]


def test_moves_survive_a_second_event_at_the_same_clock_time(world):
    """Approving a check releases delayed reports at once; the approval's effect must stay visible."""
    ex = Exercise.create(world)
    ex.field_check("warren-wilson")
    ex.decide("A01", "approve")
    assert [e["cause_road"] for e in ex.state["rank_log"]] == ["warren-wilson", None]
    move = next(r for r in ex.view()["roads"] if r["id"] == "long-branch")["move"]
    assert (move["from_rank"], move["to_rank"]) == (5, 3) and "matters more" in move["reason"]
