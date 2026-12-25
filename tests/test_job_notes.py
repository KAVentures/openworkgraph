"""An AI app looks at its finished work again, because people rarely say that they fixed something."""
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from mcp_server.job_freedom import add_freedom
from server import db, job_freedom as freedom, job_notes
from server.workflow_evidence_routes import before_policy_router
from shared.workflow_knowledge import KnowledgeWrite

JOB, APP = "job-quotes", "claude_code"


@pytest.fixture
def clock(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "work.db")
    now = {"at": datetime(2026, 12, 1, 9, tzinfo=timezone.utc), "windows": []}
    monkeypatch.setattr(job_notes, "_now", lambda: now["at"])
    monkeypatch.setattr(freedom, "_today", lambda: date.isoformat(now["at"].date()))
    monkeypatch.setattr("server.workflow_evidence._load", lambda *, since, **_: [
        event for event in now["windows"] if event["observed_at"] >= since])
    return now


def _report(case, result="unchanged", noted=True, client=APP):
    note = {"delivered": f"Total 9,850 for {case}, delivery included", "where": f"Quote {case}.xlsx"} if noted else {}
    return freedom.record_result(freedom.JobResult(workflow_id=JOB, client=client, case=case, result=result, **note))


def _later(clock, opened=None, **time):
    if opened:
        clock["windows"].append({"window_title": f"Quote {opened}.xlsx - Excel", "source": "desktop",
                                 "observed_at": (clock["at"] + timedelta(hours=1)).isoformat()})
    clock["at"] += timedelta(**(time or {"days": 1}))


def _cases():
    return [(item["case"], item["opened_here_since"]) for item in freedom.to_look_at(JOB, APP)["cases"]]


def test_an_accepted_case_counts_after_the_look(clock):
    said = _report("Vesta Care")
    assert (said["counted"], said["unchanged_in_a_row"]) == (False, 0) and "looked at the work again" in said["counts_after"]
    assert _cases() == []
    with pytest.raises(ValueError, match="Too early"):
        _report("Vesta Care", "held_up", noted=False)
    _later(clock, opened="Vesta Care")
    assert _cases() == [("Vesta Care", True)]
    assert freedom.states(APP)["jobs"][0]["look_again"] == 1
    held = _report("Vesta Care", "held_up", noted=False)
    assert (held["counted"], held["unchanged_in_a_row"]) == (True, 1)
    assert _cases() == [] and "look_again" not in freedom.states(APP)["jobs"][0]
    assert b"9,850" not in db.DB_PATH.read_bytes()


def test_a_silent_fix_starts_the_count_again_and_takes_freedom_back(clock):
    freedom.knowledge.save("local", KnowledgeWrite(workflow_id=JOB, title="Quotes", procedure="1. Save the quote",
                                                   source_client="test", expected_revision=0, user_confirmed=True))
    for number in range(freedom.NEEDED):
        _report(f"Clinic {number}")
        _later(clock)
        state = _report(f"Clinic {number}", "held_up", noted=False)
    assert state["may_ask_to_do_it_alone"]
    freedom.change(freedom.FreedomChange(workflow_id=JOB, client=APP, may_do_alone=True, user_confirmed=True))
    _report("Vesta Care", "not_reviewed")
    _later(clock)
    after = _report("Vesta Care", "corrected", noted=False)
    assert (after["level"], after["unchanged_in_a_row"]) == ("ask_first", 0) and freedom.states()["notes_saved"] == 0


@pytest.mark.parametrize(("said", "opened", "result", "counts"), [
    ("not_reviewed", False, "held_up", False), ("not_reviewed", True, "held_up", True), ("not_reviewed", True, "added", True),
    ("not_reviewed", True, "cannot_open", False), ("unchanged", False, "held_up", True), ("unchanged", False, "added", True)])
def test_silence_counts_only_if_the_work_was_opened(clock, said, opened, result, counts):
    _report("Vesta Care", said)
    _later(clock, opened="Vesta Care" if opened else None)
    state = _report("Vesta Care", result, noted=False)
    assert (state["counted"], state["unchanged_in_a_row"]) == (counts, int(counts))
    assert _cases() == []  # one look settles it


def test_what_could_not_be_opened_counts_but_is_said(clock):
    _report("Vesta Care")
    _later(clock)
    state = _report("Vesta Care", "cannot_open", noted=False)
    assert state["unchanged_in_a_row"] == state["of_these_not_looked_at_again"] == 1
    jobs = [{"workflow_id": JOB}]
    add_freedom(lambda *_: {"jobs": [{**state, "may_ask_to_do_it_alone": True, "look_again": 2}]}, APP, jobs, "workflow_id")
    told = jobs[0]["freedom"]["what_it_means"]
    assert "For 1 of these cases you could not look" in told and "2 earlier cases of this job" in told


def test_without_a_note_a_case_can_still_be_reported_with_one(clock):
    bare = _report("Vesta Care", noted=False)
    assert not bare["counted"] and "delivered and where" in bare["counts_after"]
    _report("Vesta Care")
    _later(clock)
    assert _report("Vesta Care", "held_up", noted=False)["counted"]
    with pytest.raises(ValueError, match="no note"):
        _report("Vesta Care", "held_up", noted=False)


def test_notes_belong_to_one_app_and_do_not_stay(clock):
    _report("Vesta Care")
    _report("Vesta Care", client="codex")
    _later(clock)
    assert len(freedom.to_look_at(JOB, APP)["cases"]) == 1
    _later(clock, days=30)
    assert _cases() == [] and freedom.states()["notes_saved"] == 0


def test_the_oldest_three_come_first(clock):
    for number in range(5):
        _report(f"Clinic {number}")
        _later(clock, hours=1)
    _later(clock)
    found = freedom.to_look_at(JOB, APP)
    assert [item["case"] for item in found["cases"]] == ["Clinic 0", "Clinic 1", "Clinic 2"] and found["more"] == 2


def test_a_replaced_name_in_the_recorded_title_is_still_recognised(clock, monkeypatch):
    monkeypatch.setattr("shared.core.browser_title_privacy.protect_titles_at_rest",
                        lambda event: {**event, "window_title": event["window_title"].replace("Maria Holm", "PERSON_60B04A")})
    _report("Maria Holm")
    _later(clock, opened="PERSON_60B04A")
    assert _cases() == [("Maria Holm", True)]


def test_turning_notes_off_deletes_them_and_goes_back_to_the_chat(clock):
    app = FastAPI()
    app.include_router(before_policy_router)
    web = TestClient(app)
    _report("Vesta Care")
    _later(clock)
    assert web.get("/v1/job-freedom/look-again", params={"workflow_id": JOB, "client": APP}).json()["cases"][0]["case"] == "Vesta Care"
    assert web.post("/v1/job-freedom/notes", json={"on": False}).json() == {"notes_on": False}
    assert _cases() == [] and b"Vesta Care" not in db.DB_PATH.read_bytes()
    assert _report("Other")["counted"] and freedom.states()["notes_saved"] == 0
    sent = {"workflow_id": JOB, "client": APP, "case": "Other", "result": "held_up"}
    assert web.post("/v1/job-freedom/result", json=sent).status_code == 409
    web.post("/v1/job-freedom/notes", json={"on": True})
    assert not _report("Third")["counted"]


def test_deleting_the_job_deletes_its_notes(clock):
    _report("Vesta Care")
    freedom.forget(JOB)
    assert freedom.states()["notes_saved"] == 0 and b"Vesta Care" not in db.DB_PATH.read_bytes()


def test_the_published_counts_match_the_stored_answers():
    from evals.work_held_up.grade import grade
    silent = [found for situation, found in grade().items() if "without a word" in situation or "colleague" in situation]
    for model in ("stronger", "smaller"):
        assert sum(found[model].get("corrected", 0) + found[model].get("ask", 0) for found in silent) == 12
