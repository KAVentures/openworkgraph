"""A proposal survives work recorded while the AI was writing it, never the removal of its evidence.

Real service, database, privacy middleware and MCP stdio client; synthetic events only.
"""
from __future__ import annotations

import asyncio
import json
import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from evals.mcp_evidence_quality import running_owg
from mcp_server.local_proposal import refused
from shared.external_ai_proposal import FORMAT, SECTIONS

APPS = ("Gmail", "Google Sheets", "Salesforce")
CHANGED = ("Evidence pin mismatch: the protected evidence is no longer", "do not match the evidence this AI may read now")
SECRET = "Northwind renewal terms"


def _span(event_id, stamp, app, session):
    return {"event_id": event_id, "observed_at": stamp.isoformat(), "device_id": "fixture", "session_id": session,
            "source": "desktop", "app": app, "window_title": f"{app} - {SECRET}", "event_type": "focus_span",
            "duration_seconds": 30.0, "metadata": {}}


def _proposal(prepared):
    pin = prepared["proposal_request"]["evidence_sha256"]
    run = prepared["canonical_evidence"][0]
    sections = {key: [{"kind": "unknown", "text": "Unresolved", "citations": []}] for key in SECTIONS}
    sections["goal"] = [{"kind": "observed", "text": "Observed app activity", "citations": [
        {"execution_id": run["execution_id"], "event_ref": run["events"][0]["event_ref"]}]}]
    return {**prepared["proposal_request"]["review_parameters"], "evidence_sha256": pin,
            "proposal_json": json.dumps({"format": FORMAT, "evidence_sha256": pin, "sections": sections})}


def test_a_proposal_is_reviewed_against_the_evidence_it_was_written_from(tmp_path):
    now = datetime.now(UTC)
    start = now - timedelta(minutes=10)

    async def exercise():
        async with running_owg(tmp_path) as owg:
            def record(*events):
                owg.http.post("/v1/events", json={"events": list(events)}).raise_for_status()

            async def ask(**arguments):
                result = await owg.session.call_tool("get_workflow_evidence", arguments)
                return result.is_error, result.structured_content or result.content[0].text

            record(*(_span(f"e{run}{n}", start - timedelta(days=run) + timedelta(seconds=35 * n), app, f"s{run}")
                     for run in (2, 1, 0) for n, app in enumerate(APPS)))
            families = owg.http.get("/v1/workflow-evidence/families", params={"min_runs": 1}).json()
            ids = ",".join(dict.fromkeys(i for family in families["families"] for i in family["execution_ids"]))
            failed, prepared = await ask(execution_ids=ids, include_proposal_request=True)
            assert not failed, prepared
            review = _proposal(prepared)
            assert review["until"] is None and review["stored_through"] == 9

            # Recording goes on: a window that began before the request is stored now, then a new one.
            record(_span("open-window", start + timedelta(seconds=140), "Gmail", "s0"))
            record(_span("next", datetime.now(UTC), "Google Sheets", "s0"))
            failed, receipt = await ask(**review)
            assert not failed, receipt
            assert receipt["schema_and_citation_membership_validated"] is True
            assert receipt["execution_authorized"] is False

            # The bound is part of the pinned evidence, and the reason reaches the client.
            assert "Evidence pin mismatch" in (await ask(**{**review, "max_events_per_run": 99}))[1]
            for changed in ({"stored_through": 11}, {"stored_through": None}, {"max_events_per_run": 99}):
                failed, reason = await ask(**{**review, **changed})
                assert failed and any(text in reason for text in CHANGED), reason
                assert SECRET not in reason and review["evidence_sha256"] not in reason
            failed, reason = await ask(**{**review, "proposal_json": "{}"})
            assert failed and "invalid window or input" in reason

            # Turning saved history off refuses the same review; granting it again allows it.
            grant = {"mode": "all_saved", "expires_minutes": 60}
            owg.http.post("/v1/history/ai-access", json={"mode": "off"}, headers=owg.person).raise_for_status()
            failed, reason = await ask(**review)
            assert failed and SECRET not in reason and reason.count(": ") and len(reason) > 60
            owg.http.post("/v1/history/ai-access", json=grant, headers=owg.person).raise_for_status()
            assert (await ask(**review))[0] is False

            # Evidence removed after preparation: refused although the run and the citation still exist.
            with sqlite3.connect(tmp_path / "data" / "workflow_observer.db") as conn:
                conn.execute("DELETE FROM events WHERE event_id = 'e01'")
            failed, reason = await ask(**review)
            assert failed and any(text in reason for text in CHANGED), reason
            assert SECRET not in reason

    asyncio.run(exercise())


@pytest.mark.parametrize("exc", [KeyError(SECRET), json.JSONDecodeError(SECRET, SECRET, 0), ValueError(SECRET * 40)])
def test_only_our_own_short_refusal_texts_reach_the_client(exc):
    assert SECRET not in str(refused(exc))
    assert "Citation is not in" in str(refused(ValueError("Citation is not in this selected execution excerpt")))
