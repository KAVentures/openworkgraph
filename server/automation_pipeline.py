"""Local automation opportunity pipeline (roadmap #326 F4).

Automation Hub-style review of candidate automations on this computer:
ideas move through explicit states (idea, assessing, approved, rejected, on
hold, implemented) with a recorded history, an ease questionnaire and an impact
estimate modeled only from the reviewer's own assumptions.

What this is not: "approved" records a person's decision in this local list. It
never authorizes an agent, changes a process, contacts anyone or claims
savings. Modeled hours come from the entered assumptions, not measurement.
"""
from __future__ import annotations

from contextlib import closing
from datetime import datetime, timedelta, timezone
import json
import os
import secrets
import sqlite3
import threading
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictFloat, StrictInt, ValidationError, model_validator

from .db import DATA_DIR

MAX_IDEAS = 1000
STATES = ("idea", "assessing", "approved", "rejected", "on_hold", "implemented")
TRANSITIONS = {
    "idea": {"assessing", "rejected", "on_hold"},
    "assessing": {"approved", "rejected", "on_hold"},
    "on_hold": {"assessing", "rejected"},
    "approved": {"implemented", "on_hold"},
    "rejected": {"idea"},
    "implemented": set(),
}
EASE_QUESTIONS = ("rules_based", "structured_inputs", "process_stability", "digital_inputs", "low_exception_rate")
# Quadrant thresholds, stated with every result rather than hidden.
EASE_THRESHOLD = 60
IMPACT_THRESHOLD_HOURS = 20
_LOCK = threading.RLock()


class PipelineError(ValueError):
    pass


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Source(_Strict):
    kind: Literal["manual", "process_catalog", "event_log", "repeated_workflow", "communications",
                  "external_ai_proposal"] = "manual"
    reference: str = Field(default="", max_length=200)


class ProcessReference(_Strict):
    workflow_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,80}$")
    revision: StrictInt = Field(ge=1, le=2**63-1)
    content_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class NewIdea(_Strict):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    source: Source = Field(default_factory=Source)


class Assessment(_Strict):
    ease: dict[str, Annotated[StrictInt, Field(ge=1, le=5)]]
    cases_per_month: Annotated[StrictInt | StrictFloat, Field(ge=0, le=10_000_000)]
    minutes_per_case: Annotated[StrictInt | StrictFloat, Field(ge=0, le=10_000)]
    eligible_share: Annotated[StrictInt | StrictFloat, Field(ge=0, le=1)]
    compliance_review_needed: bool = False
    notes: str = Field(default="", max_length=2000)
    expected_revision: StrictInt = Field(ge=1)


class Budget(_Strict):
    amount: Annotated[StrictInt | StrictFloat, Field(ge=0, le=1e12)]
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    basis: Literal["estimate", "approved_budget"] = "estimate"
    # Optional upper end when the cost is a range; ``amount`` is then the low end.
    amount_high: Annotated[StrictInt | StrictFloat, Field(ge=0, le=1e12)] | None = None

    @model_validator(mode="after")
    def _range_ordered(self) -> "Budget":
        if self.amount_high is not None and self.amount_high < self.amount:
            raise ValueError("amount_high must be at least amount")
        return self


class HourlyCost(_Strict):
    """Reviewer-entered loaded cost of one hour of the human work being replaced."""
    amount: Annotated[StrictInt | StrictFloat, Field(gt=0, le=1e6)]
    currency: str = Field(pattern=r"^[A-Z]{3}$")


class Risk(_Strict):
    """A reviewer-entered risk; levels are judgments, not calculations."""
    description: str = Field(min_length=1, max_length=300)
    likelihood: Literal["low", "medium", "high"]
    impact: Literal["low", "medium", "high"]
    mitigation: str = Field(default="", max_length=300)


class Planning(_Strict):
    owner: str = Field(default="", max_length=80)
    team: str = Field(default="", max_length=80)
    budget: Budget | None = None
    hourly_cost: HourlyCost | None = None
    target_quarter: str = Field(default="", pattern=r"^(|\d{4}-Q[1-4])$")
    depends_on: list[Annotated[str, Field(pattern=r"^idea_[0-9a-f]{16}$")]] = Field(default_factory=list, max_length=20)
    risks: list[Risk] = Field(default_factory=list, max_length=10)
    expected_revision: StrictInt = Field(ge=1)


class Transition(_Strict):
    to: Literal["idea", "assessing", "approved", "rejected", "on_hold", "implemented"]
    note: str = Field(default="", max_length=1000)
    expected_revision: StrictInt = Field(ge=1)


def _connect() -> sqlite3.Connection:
    path = DATA_DIR / "automation_pipeline.sqlite3"
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.execute("""CREATE TABLE IF NOT EXISTS ideas (
        idea_id TEXT PRIMARY KEY, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, revision INTEGER NOT NULL,
        state TEXT NOT NULL, body TEXT NOT NULL, assessment TEXT, history TEXT NOT NULL)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS idea_projects (
        project_id TEXT PRIMARY KEY, idea_id TEXT NOT NULL, idea_revision INTEGER NOT NULL,
        created_at TEXT NOT NULL, process_reference TEXT NOT NULL, spec_sha256 TEXT NOT NULL,
        archive_sha256 TEXT NOT NULL, base_archive_sha256 TEXT NOT NULL)""")
    conn.execute("CREATE INDEX IF NOT EXISTS idea_projects_by_idea ON idea_projects(idea_id)")
    conn.execute("""CREATE TABLE IF NOT EXISTS project_report_links (
        project_id TEXT NOT NULL, deployment_id TEXT NOT NULL, linked_at TEXT NOT NULL,
        PRIMARY KEY(project_id, deployment_id))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS project_source_exports (
        export_id TEXT PRIMARY KEY, project_id TEXT NOT NULL, idea_revision INTEGER NOT NULL,
        created_at TEXT NOT NULL, document_sha256 TEXT NOT NULL)""")
    conn.execute("CREATE INDEX IF NOT EXISTS project_source_exports_by_project ON project_source_exports(project_id)")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return conn


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _validate(model, payload: Any):
    try:
        return model.model_validate(payload)
    except ValidationError as exc:
        first = exc.errors()[0]
        raise PipelineError(".".join(str(p) for p in first["loc"]) + ": " + first["msg"]) from None


def score(assessment: dict[str, Any]) -> dict[str, Any]:
    """Ease 0–100 from the questionnaire; impact modeled from stated assumptions."""
    answers = assessment["ease"]
    ease = round(sum(answers[q] - 1 for q in EASE_QUESTIONS) / (4 * len(EASE_QUESTIONS)) * 100)
    hours = assessment["cases_per_month"] * assessment["minutes_per_case"] * assessment["eligible_share"] / 60
    high_ease, high_impact = ease >= EASE_THRESHOLD, hours >= IMPACT_THRESHOLD_HOURS
    quadrant = {(True, True): "quick_win", (False, True): "major_project",
                (True, False): "fill_in", (False, False): "deprioritize"}[(high_ease, high_impact)]
    return {"ease_score": ease, "modeled_hours_per_month": round(hours, 2), "quadrant": quadrant,
            "thresholds": {"ease": EASE_THRESHOLD, "modeled_hours_per_month": IMPACT_THRESHOLD_HOURS},
            "hours_are_modeled_from_entered_assumptions": True, "savings_claimed": False}


def _public(row) -> dict[str, Any]:
    idea_id, created, updated, revision, state, body, assessment, history = row
    out = {"idea_id": idea_id, "created_at": created, "updated_at": updated, "revision": revision, "state": state,
           **json.loads(body), "assessment": None, "score": None, "history": json.loads(history),
           "allowed_transitions": sorted(TRANSITIONS[state]), "execution_authorized": False}
    if assessment:
        data = json.loads(assessment)
        out["assessment"], out["score"] = data, score(data)
    return out


def _get(conn, idea_id: str):
    row = conn.execute("SELECT * FROM ideas WHERE idea_id = ?", [str(idea_id)]).fetchone()
    if not row:
        raise PipelineError("unknown idea")
    return row


def _check_revision(row, expected: int) -> None:
    if row[3] != expected:
        raise PipelineError(f"this idea changed (now revision {row[3]}); reload it before editing")


def create(payload: Any) -> dict[str, Any]:
    return _create(_validate(NewIdea, payload))


def _catalog():
    from .local_process_catalog import catalog
    return catalog


def create_from_process(payload: Any) -> dict[str, Any]:
    """Resolve a selected local revision; clients cannot assert verified lineage."""
    ref = _validate(ProcessReference, payload)
    try:
        record = _catalog().get(ref.workflow_id, ref.revision)
    except LookupError:
        raise PipelineError("selected process revision is unavailable") from None
    except Exception:
        raise PipelineError("selected process could not be checked; try again") from None
    if record["content_sha256"] != ref.content_sha256:
        raise PipelineError("selected process changed; reload it before adding an idea")
    idea = NewIdea(title=record["title"].strip()[:200] or "Saved process opportunity", description=record["process_model"]["goal"],
                   source=Source(kind="process_catalog", reference=f"{ref.workflow_id}@{ref.revision}"))
    return _create(idea, ref.model_dump())


def create_from_proposal(payload: Any) -> dict[str, Any]:
    """Add an idea from an external AI proposal after re-running its structural review.

    The client supplies the pinned evidence export and the proposal; a review
    result asserted by the client is never accepted. Only digests and counts are
    retained, not the evidence or the proposal text beyond the goal summary.
    """
    from shared import external_ai_proposal
    required = {"title", "evidence", "evidence_sha256", "proposal"}
    if not isinstance(payload, dict) or not required <= set(payload) <= required | {"supersedes"}:
        raise PipelineError("send exactly title, evidence, evidence_sha256 and proposal, and optionally supersedes")
    supersedes = payload.get("supersedes")
    if supersedes is not None and (not isinstance(supersedes, dict) or set(supersedes) != {"idea_id", "expected_revision"}
                                   or not isinstance(supersedes["idea_id"], str)
                                   or type(supersedes["expected_revision"]) is not int):
        raise PipelineError("supersedes takes exactly idea_id and expected_revision")
    evidence = payload["evidence"]
    if isinstance(evidence, dict) and "proposal_request" in evidence:
        # A saved get_workflow_evidence result: the tool adds these two keys after pinning the evidence.
        evidence = {key: value for key, value in evidence.items()
                    if key not in {"proposal_request", "mcp_tool_semantics"}}
    try:
        review = external_ai_proposal.review(evidence, payload["evidence_sha256"], payload["proposal"])
    except (ValueError, TypeError, KeyError, RecursionError, OverflowError) as exc:
        hint = (". This proposal was written for other evidence. Choose the exact file your AI read; if it read the "
                "evidence over MCP, choose that saved get_workflow_evidence result, or give your AI this export and "
                "ask for a new proposal") if str(exc) == "Evidence pin mismatch" else ""
        raise PipelineError(f"proposal review refused: {exc}{hint}") from None
    goal = " ".join(entry["text"].strip() for entry in payload["proposal"]["sections"]["goal"])
    idea = _validate(NewIdea, {
        "title": str(payload["title"])[:200], "description": goal[:2000],
        "source": {"kind": "external_ai_proposal",
                   "reference": f"proposal:{review['proposal_sha256'][:16]}@evidence:{review['evidence_sha256'][:16]}"},
    })
    summary = {key: review[key] for key in (
        "proposal_sha256", "evidence_sha256", "review_sha256", "entry_counts", "limited_excerpt_coverage",
        "distinct_cited_event_occurrences", "unreferenced_execution_count", "semantic_claims_verified",
        "policy_verified", "human_review_required", "review_attention") if key in review}
    summary["review_attention"] = _review_attention(review, evidence, payload["proposal"])
    baseline = _observed_human_baseline(evidence)
    if baseline:
        summary["observed_human_baseline"] = baseline
    from .automation_evidence_drift import fingerprint
    pinned = fingerprint(evidence)
    if pinned:
        summary["evidence_fingerprint"] = pinned
    if supersedes is None:
        return _create(idea, extra={"proposal_review": summary})
    return _create_revision(idea, summary, supersedes["idea_id"], supersedes["expected_revision"])


def _create_revision(idea: NewIdea, summary: dict[str, Any], previous_id: str, expected: int) -> dict[str, Any]:
    """A new idea from a revised proposal, linked both ways to the idea it revises.

    The earlier idea keeps its state, assessment and approval: a revision never changes a
    decision silently. It only gains a history note and a pointer to its successor; the new
    idea starts unassessed and needs its own review and approval.
    """
    with _LOCK:
        with closing(_connect()) as conn:
            row = _get(conn, previous_id)
            _check_revision(row, expected)
            previous = json.loads(row[5])
            if not previous.get("proposal_review"):
                raise PipelineError("only an idea added from an AI proposal can be revised from one")
            successor = previous.get("superseded_by")
            if successor and conn.execute("SELECT 1 FROM ideas WHERE idea_id = ?", [successor]).fetchone():
                raise PipelineError("this idea already has a revision; revise the latest one")
        created = _create(idea, extra={"proposal_review": summary, "supersedes": {
            "idea_id": previous_id, "proposal_sha256": previous["proposal_review"].get("proposal_sha256")}})
        with closing(_connect()) as conn, conn:
            row = _get(conn, previous_id)
            previous = json.loads(row[5]) | {"superseded_by": created["idea_id"]}
            now = _now()
            history = json.loads(row[7]) + [{"state": row[4], "at": now, "superseded_by": created["idea_id"],
                                             "note": "revised by a newer AI proposal; this decision is unchanged"}]
            conn.execute("UPDATE ideas SET body = ?, history = ?, revision = revision + 1, updated_at = ? "
                         "WHERE idea_id = ?", [json.dumps(previous), json.dumps(history[-100:]), now, previous_id])
        return created


def evidence_drift(idea_id: str) -> dict[str, Any]:
    """Later local runs of the reviewed families, against the evidence the proposal was reviewed on."""
    from .automation_evidence_drift import drift
    pinned = (get(idea_id).get("proposal_review") or {}).get("evidence_fingerprint")
    if not pinned:
        raise PipelineError("this idea has no reviewed evidence fingerprint to compare against")
    return drift(pinned)


def evidence_drift_all() -> dict[str, Any]:
    """Drift for every current (not superseded) idea reviewed from an AI proposal, from one evidence read."""
    from .automation_evidence_drift import drift_many
    pinned = {idea["idea_id"]: idea["proposal_review"]["evidence_fingerprint"] for idea in pipeline()["ideas"]
              if (idea.get("proposal_review") or {}).get("evidence_fingerprint") and not idea.get("superseded_by")}
    results = drift_many(pinned)
    titles = {idea["idea_id"]: idea["title"] for idea in pipeline()["ideas"]}
    rows = [{"idea_id": key, "title": titles.get(key, ""), "checkable": value.get("checkable", True), **{k: value[k] for k in (
        "related_runs", "runs_with_new_step_sequence", "new_step_sequence_count",
        "new_step_sequence_execution_ids", "observed_after")}} for key, value in results.items()]
    rows.sort(key=lambda row: (not row["checkable"], -(row["runs_with_new_step_sequence"] or 0), -(row["related_runs"] or 0), row["title"]))
    return {"format": "openworkgraph.evidence-drift-summary.v1", "ideas": rows, "checked_ideas": len(rows),
            "source_event_rows_considered": max((v["source_event_rows_considered"] for v in results.values()), default=0),
            "source_limit_reached": any(v["source_limit_reached"] for v in results.values()),
            "no_drift_proves_unchanged_process": False, "review_changed": False, "policy_changed": False}


def _review_attention(review: dict[str, Any], bundle: dict[str, Any], proposal: dict[str, Any]) -> dict[str, Any]:
    """Structural points a reviewer should look at first; none of them judges the proposal's claims.

    Sections with no cited entry, sections stated only as unknown, selected runs the proposal never
    cites, and step variants observed in the evidence while the variants and exceptions sections
    hold only unknown entries; also excerpted runs with no exact record reference.
    """
    by_section: dict[str, list[dict[str, Any]]] = {}
    for row in review.get("entries") or []:
        by_section.setdefault(row["section"], []).append(row)
    attention: dict[str, Any] = {
        "sections_without_cited_evidence": sorted(s for s, rows in by_section.items()
                                                  if not any(r["citation_count"] for r in rows)),
        "sections_only_unknown": sorted(s for s, rows in by_section.items() if all(r["kind"] == "unknown" for r in rows)),
        "unreferenced_execution_ids": sorted(c["execution_id"] for c in review.get("coverage") or []
                                             if not c.get("cited_event_count")),
    }
    paths = {json.dumps(e.get("steps") or [], sort_keys=True, default=str)
             for e in bundle.get("executions") or [] if isinstance(e, dict) and e.get("steps")}
    sections = proposal.get("sections") or {}
    addressed = any(entry.get("kind") != "unknown" for name in ("variants", "exceptions")
                    for entry in sections.get(name) or [] if isinstance(entry, dict))
    attention["observed_step_variants_not_addressed"] = len(paths) if len(paths) > 1 and not addressed else 0
    # Runs whose excerpted events carry no exact record reference: their case link is unknown.
    from shared.external_ai_proposal import runs_without_record_reference
    attention["runs_without_record_reference"] = runs_without_record_reference(bundle)
    return attention


def _observed_human_baseline(bundle: dict[str, Any]) -> dict[str, Any] | None:
    """Median observed duration of the human runs in the pinned evidence export.

    Uses each run's trace window (start to end of its inferred membership). Agent runs
    are left out. The windows come from the evidence export as supplied and may include
    unrelated nearby work, so this is an observed indication, not a measured case time.
    """
    minutes, contributors, starts = [], set(), []
    for run in bundle.get("canonical_evidence") or []:
        if not isinstance(run, dict) or run.get("event_membership_basis") == "native_agent_run":
            continue
        window = run.get("trace_lookup") if isinstance(run.get("trace_lookup"), dict) else {}
        try:
            start = datetime.fromisoformat(str(window["since"]).replace("Z", "+00:00"))
            end = datetime.fromisoformat(str(window["until"]).replace("Z", "+00:00"))
        except (KeyError, ValueError, TypeError):
            continue
        if start.tzinfo is None or end.tzinfo is None or not timedelta(0) <= end - start <= timedelta(days=7):
            continue
        minutes.append((end - start).total_seconds() / 60)
        starts.append(start)
        # One contributor per run (event actor, else device); runs with several are not counted.
        keys = {("actor:" + str(e["actor_id"])) if e.get("actor_id") else ("device:" + str(e["device_id"]))
                for e in run.get("events") or [] if isinstance(e, dict) and (e.get("actor_id") or e.get("device_id"))}
        actors = {k for k in keys if k.startswith("actor:")}
        if len(actors or keys) == 1:
            contributors |= actors or keys
    if not minutes:
        return None
    minutes.sort()
    middle = len(minutes) // 2
    median = minutes[middle] if len(minutes) % 2 else (minutes[middle - 1] + minutes[middle]) / 2
    return {"human_run_count": len(minutes), "median_minutes_per_run": round(median, 1),
            "min_minutes": round(minutes[0], 1), "max_minutes": round(minutes[-1], 1),
            "distinct_contributors": len(contributors) or None,
            # The evidence holds a sample of runs, so this is a floor on volume, not an estimate.
            "observed_span_days": round((max(starts) - min(starts)).total_seconds() / 86400, 1),
            "basis": "trace window of human runs in the pinned evidence export; membership inferred",
            "measured_case_time": False}


def create_from_ai_review(idea: dict[str, Any], lineage: dict[str, Any],
                          reviewed: dict[str, Any] | None = None) -> dict[str, Any]:
    """Internal handoff only; the authenticated caller recomputes the exact review.

    ``reviewed`` holds the exact reviewed ``sources`` and ``proposal``. As in
    create_from_proposal, only digests, counts and run references are kept from them.
    """
    extra = {"proposal_review": _handoff_review_summary(reviewed, lineage)} if reviewed else None
    return _create(_validate(NewIdea, idea), extra=extra, ai_proposal_handoff=lineage)


def _handoff_review_summary(reviewed: dict[str, Any], lineage: dict[str, Any]) -> dict[str, Any]:
    """The proposal_review of an implementation proposal, so ranking and journey see its evidence."""
    from shared.ai_implementation_review import review as structural_review
    from .automation_evidence_drift import fingerprint
    sources, proposal = reviewed["sources"], reviewed["proposal"]
    review = structural_review(sources, proposal)
    # The same run can be in several selected exports; count it once.
    merged: dict[str, list[dict[str, Any]]] = {"executions": [], "canonical_evidence": []}
    for key, rows in merged.items():
        seen: set[str] = set()
        for row in (row for source in sources for row in source[key]):
            if row["execution_id"] not in seen:
                seen.add(row["execution_id"])
                rows.append(row)
    sections = {"outcome": [proposal["outcome"]], "steps": proposal["steps"], "exceptions": proposal["exceptions"]}
    kinds = [claim["basis"] for claims in sections.values() for claim in claims]
    # References are bundle/execution/event; the bundle part is dropped so shared runs count once.
    cited = {tuple(ref.split("/")[1:]) for claims in (*sections.values(), proposal["execution_options"])
             for claim in claims for ref in claim["evidence_refs"]}
    uncited = sorted({run["execution_id"] for run in merged["canonical_evidence"]} - {run for run, _ in cited})
    paths = {json.dumps(run["steps"], sort_keys=True, default=str) for run in merged["executions"] if run.get("steps")}
    from shared.external_ai_proposal import runs_without_record_reference
    summary = {
        "proposal_sha256": lineage["proposal_sha256"], "evidence_sha256": lineage["packet_sha256"],
        "review_sha256": lineage["structural_review_sha256"],
        "entry_counts": {kind: kinds.count(kind) for kind in sorted(set(kinds))},
        "limited_excerpt_coverage": any(gap["kind"] != "unverified_membership" for gap in review["coverage_gaps"]),
        "distinct_cited_event_occurrences": len(cited), "unreferenced_execution_count": len(uncited),
        "semantic_claims_verified": False, "policy_verified": False, "human_review_required": True,
        "review_attention": {
            "sections_without_cited_evidence": [name for name, claims in sections.items() if claims
                                                and not any(claim["evidence_refs"] for claim in claims)],
            "sections_only_unknown": [name for name, claims in sections.items() if claims
                                      and all(claim["basis"] == "unknown" for claim in claims)],
            "unreferenced_execution_ids": uncited,
            "observed_step_variants_not_addressed": len(paths) if len(paths) > 1 and all(
                claim["basis"] == "unknown" for claim in proposal["exceptions"]) else 0,
            "runs_without_record_reference": runs_without_record_reference(merged)},
    }
    baseline, pinned = _observed_human_baseline(merged), fingerprint(merged)
    return {**summary, **({"observed_human_baseline": baseline} if baseline else {}),
            **({"evidence_fingerprint": pinned} if pinned else {})}


def _create(idea: NewIdea, process_reference: dict[str, Any] | None = None,
            extra: dict[str, Any] | None = None,
            *, ai_proposal_handoff: dict[str, Any] | None = None) -> dict[str, Any]:
    if not idea.title.strip():
        raise PipelineError("title must not be blank")
    with _LOCK, closing(_connect()) as conn, conn:
        if ai_proposal_handoff is not None:
            # Serialize the duplicate check and insertion across local processes.
            conn.execute("BEGIN IMMEDIATE")
            for (raw,) in conn.execute("SELECT body FROM ideas"):
                existing = json.loads(raw).get("ai_proposal_handoff")
                if existing and existing.get("packet_sha256") == ai_proposal_handoff["packet_sha256"] and existing.get("proposal_sha256") == ai_proposal_handoff["proposal_sha256"]:
                    raise PipelineError("AI proposal already recorded in the pipeline")
        if conn.execute("SELECT count(*) FROM ideas").fetchone()[0] >= MAX_IDEAS:
            raise PipelineError(f"the pipeline holds at most {MAX_IDEAS} ideas; delete some first")
        return _insert_idea(conn, idea, process_reference, extra, ai_proposal_handoff=ai_proposal_handoff)


def _insert_idea(conn, idea: NewIdea, process_reference: dict[str, Any] | None = None,
                 extra: dict[str, Any] | None = None, *, ai_proposal_handoff: dict[str, Any] | None = None) -> dict[str, Any]:
    """Ordinary row insertion. Caller owns transaction, capacity and duplicate checks."""
    if not idea.title.strip():
        raise PipelineError("title must not be blank")
    idea_id, now = "idea_" + secrets.token_hex(8), _now()
    history = [{"state": "idea", "at": now, "note": "created"}]
    body = idea.model_dump()
    if process_reference is not None:
        body["process_reference"] = process_reference
    body.update(extra or {})
    if ai_proposal_handoff is not None:
        body["ai_proposal_handoff"] = ai_proposal_handoff
    conn.execute("INSERT INTO ideas VALUES (?, ?, ?, 1, 'idea', ?, NULL, ?)",
                 [idea_id, now, now, json.dumps(body), json.dumps(history)])
    return _public(_get(conn, idea_id))


def process_status(idea_id: str) -> dict[str, Any]:
    return _process_status(get(idea_id).get("process_reference"))


def _process_status(reference: dict[str, Any] | None) -> dict[str, Any]:
    result = {"format": "openworkgraph.opportunity-process-status.v1",
              "status": "unbound_reference", "process_reference": reference,
              "latest_revision": None, "reference_is_current": False,
              "execution_authorized": False, "business_outcomes_verified": False,
              "independent_design_review_verified": False}
    if reference is None:
        return result
    try:
        ref = ProcessReference.model_validate(reference)
        catalog = _catalog()
        pinned = catalog.get(ref.workflow_id, ref.revision)
        if pinned["content_sha256"] != ref.content_sha256:
            return result | {"status": "reference_mismatch"}
        latest = catalog.get(ref.workflow_id)
        current = latest["revision"] == ref.revision and latest["content_sha256"] == ref.content_sha256
        return result | {"status": "current" if current else "changed",
                         "latest_revision": latest["revision"], "reference_is_current": current}
    except LookupError:
        return result | {"status": "unavailable"}
    except Exception:
        # The check is a refusal boundary, not a reason to expose source data or
        # treat an unavailable database as a fresh design. Reads never mutate it.
        return result | {"status": "check_failed"}


def assess(idea_id: str, payload: Any) -> dict[str, Any]:
    assessment = _validate(Assessment, payload)
    if set(assessment.ease) != set(EASE_QUESTIONS):
        raise PipelineError("answer every ease question: " + ", ".join(EASE_QUESTIONS))
    with _LOCK, closing(_connect()) as conn, conn:
        row = _get(conn, idea_id)
        _check_revision(row, assessment.expected_revision)
        if row[4] in {"implemented", "rejected"}:
            raise PipelineError(f"a {row[4]} idea cannot be reassessed")
        data = assessment.model_dump(exclude={"expected_revision"})
        now = _now()
        # An approval reviewed the previous assessment. Resubmitting it must not
        # silently retain that decision, even when the caller still has a fresh
        # optimistic revision. Keep the old basis too, including legacy rows
        # whose previous assessment was never recorded in history.
        invalidated = row[4] == "approved"
        state = "assessing" if invalidated else row[4]
        history = json.loads(row[7]) + [{
            "action": "assessment_saved", "state": state, "at": now,
            "revision": row[3] + 1, "assessment": data,
            "previous_assessment": json.loads(row[6]) if row[6] else None,
            "approval_invalidated": invalidated,
            "note": "Approval cleared; review the new assessment." if invalidated else "Assessment saved.",
        }]
        conn.execute("UPDATE ideas SET assessment = ?, state = ?, history = ?, "
                     "revision = revision + 1, updated_at = ? WHERE idea_id = ?",
                     [json.dumps(data), state, json.dumps(history[-100:]), now, row[0]])
        return _public(_get(conn, idea_id))


def _dependency_graph(conn) -> dict[str, list[str]]:
    graph = {}
    for idea_id, body in conn.execute("SELECT idea_id, body FROM ideas").fetchall():
        graph[idea_id] = list((json.loads(body).get("planning") or {}).get("depends_on") or [])
    return graph


def _reaches(graph: dict[str, list[str]], start: str, goal: str) -> bool:
    seen, stack = set(), [start]
    while stack:
        node = stack.pop()
        if node == goal:
            return True
        if node in seen:
            continue
        seen.add(node)
        stack.extend(graph.get(node, ()))
    return False


def plan(idea_id: str, payload: Any) -> dict[str, Any]:
    """Record owner, team, budget, target quarter and dependencies (R15 portfolio governance).

    Owners and teams are labels the reviewer types; they grant no access. Budgets keep
    their currency and are never converted or summed across currencies. Dependencies
    must name other ideas in this list and may not form a cycle.
    """
    planning = _validate(Planning, payload)
    with _LOCK, closing(_connect()) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        return _save_planning(conn, idea_id, planning)


def _save_planning(conn, idea_id: str, planning: Planning) -> dict[str, Any]:
    """Ordinary revision and graph validation within caller-owned transaction."""
    row = _get(conn, idea_id)
    _check_revision(row, planning.expected_revision)
    depends = list(dict.fromkeys(planning.depends_on))
    if idea_id in depends:
        raise PipelineError("an idea cannot depend on itself")
    graph = _dependency_graph(conn)
    missing = [d for d in depends if d not in graph]
    if missing:
        raise PipelineError("unknown dependency: " + ", ".join(missing))
    cycle = [d for d in depends if _reaches(graph, d, idea_id)]
    if cycle:
        raise PipelineError("dependency would create a cycle through " + ", ".join(cycle))
    data = planning.model_dump(exclude={"expected_revision"})
    data["owner"], data["team"], data["depends_on"] = data["owner"].strip(), data["team"].strip(), depends
    if data["budget"] and data["budget"]["amount_high"] is None:
        del data["budget"]["amount_high"]  # keep single-amount budgets in their original shape
    if data["hourly_cost"] is None:
        del data["hourly_cost"]
    if not data["risks"]:
        del data["risks"]  # keep plans without risks in their original shape
    elif any(not r["description"].strip() for r in data["risks"]):
        raise PipelineError("a risk needs a description")
    for risk in data.get("risks", []):
        risk["description"], risk["mitigation"] = risk["description"].strip(), risk["mitigation"].strip()
    body = json.loads(row[5])
    previous = body.get("planning")
    body["planning"] = data
    now = _now()
    history = json.loads(row[7]) + [{"action": "planning_saved", "state": row[4], "at": now,
                                     "revision": row[3] + 1, "planning": data, "previous_planning": previous}]
    conn.execute("UPDATE ideas SET body = ?, history = ?, revision = revision + 1, updated_at = ? WHERE idea_id = ?",
                 [json.dumps(body), json.dumps(history[-100:]), now, row[0]])
    return _public(_get(conn, idea_id))


def _unfinished_dependencies(conn, body: dict[str, Any]) -> list[dict[str, str]]:
    out = []
    for dep in (body.get("planning") or {}).get("depends_on") or []:
        found = conn.execute("SELECT state, body FROM ideas WHERE idea_id = ?", [dep]).fetchone()
        if found is None:
            out.append({"idea_id": dep, "state": "deleted", "title": ""})
        elif found[0] != "implemented":
            out.append({"idea_id": dep, "state": found[0], "title": json.loads(found[1]).get("title", "")})
    return out


def transition(idea_id: str, payload: Any) -> dict[str, Any]:
    move = _validate(Transition, payload)
    with _LOCK, closing(_connect()) as conn, conn:
        row = _get(conn, idea_id)
        _check_revision(row, move.expected_revision)
        if move.to not in TRANSITIONS[row[4]]:
            raise PipelineError(f"cannot move from {row[4]} to {move.to}")
        if move.to == "approved" and not row[6]:
            raise PipelineError("assess the idea before approving it")
        if move.to == "implemented":
            blockers = _unfinished_dependencies(conn, json.loads(row[5]))
            if blockers:
                raise PipelineError("implement its dependencies first: " + ", ".join(
                    f"{b['title'] or b['idea_id']} ({b['state'].replace('_', ' ')})" for b in blockers))
        reference = json.loads(row[5]).get("process_reference")
        if reference is not None and move.to in {"approved", "implemented"}:
            if not _process_status(reference)["reference_is_current"]:
                raise PipelineError("linked process changed or is unavailable; open its current revision and create a new idea")
        now = _now()
        entry = {"state": move.to, "at": now, "note": move.note.strip()}
        if move.to == "approved":
            # Pin the local decision's exact assumptions in its history entry;
            # this snapshot grants no tool or business-execution authority.
            entry.update(revision=row[3] + 1, assessment=json.loads(row[6]))
            if reference is not None:
                entry["process_reference"] = reference
            # Record what shadow evidence the reviewer approved with; approval is not gated on it.
            shadow = json.loads(row[5]).get("shadow_evaluation")
            # spec and suite digests pin which version was approved, so a later change shows as a new version.
            entry["shadow_evaluation_at_approval"] = ({k: shadow.get(k) for k in (
                "results_sha256", "case_count", "matching_case_count", "spec_sha256", "suite_sha256")}
                if shadow else None)
        history = json.loads(row[7]) + [entry]
        conn.execute("UPDATE ideas SET state = ?, history = ?, revision = revision + 1, updated_at = ? WHERE idea_id = ?",
                     [move.to, json.dumps(history[-100:]), now, row[0]])
        return _public(_get(conn, idea_id))


def delete(idea_id: str) -> dict[str, Any]:
    with _LOCK, closing(_connect()) as conn, conn:
        _get(conn, idea_id)
        dependents = [i for i, deps in _dependency_graph(conn).items() if idea_id in deps]
        if dependents:
            raise PipelineError("other ideas depend on this one; remove the dependency first: " + ", ".join(sorted(dependents)))
        conn.execute("DELETE FROM project_source_exports WHERE project_id IN "
                     "(SELECT project_id FROM idea_projects WHERE idea_id = ?)", [str(idea_id)])
        conn.execute("DELETE FROM project_report_links WHERE project_id IN "
                     "(SELECT project_id FROM idea_projects WHERE idea_id = ?)", [str(idea_id)])
        conn.execute("DELETE FROM idea_projects WHERE idea_id = ?", [str(idea_id)])
        conn.execute("CREATE TABLE IF NOT EXISTS idea_measurements (measurement_id TEXT PRIMARY KEY, "
                     "idea_id TEXT NOT NULL, created_at TEXT NOT NULL, body TEXT NOT NULL)")
        conn.execute("DELETE FROM idea_measurements WHERE idea_id = ?", [str(idea_id)])
        conn.execute("DELETE FROM ideas WHERE idea_id = ?", [str(idea_id)])
    return {"deleted": True, "idea_id": idea_id}


def get(idea_id: str) -> dict[str, Any]:
    with _LOCK, closing(_connect()) as conn:
        return _public(_get(conn, idea_id))


def pipeline(state: str | None = None) -> dict[str, Any]:
    if state is not None and state not in STATES:
        raise PipelineError("unknown state")
    with _LOCK, closing(_connect()) as conn:
        rows = conn.execute("SELECT * FROM ideas ORDER BY updated_at DESC, idea_id").fetchall()
    ideas = [_public(row) for row in rows]
    counts = {name: sum(1 for i in ideas if i["state"] == name) for name in STATES}
    if state:
        ideas = [i for i in ideas if i["state"] == state]
    order = {"quick_win": 0, "major_project": 1, "fill_in": 2, "deprioritize": 3}
    ideas.sort(key=lambda i: (i["score"] is None, order.get((i["score"] or {}).get("quadrant"), 4),
                              -((i["score"] or {}).get("modeled_hours_per_month") or 0)))
    return {"ideas": ideas, "counts": counts, "max_ideas": MAX_IDEAS,
            "ease_questions": list(EASE_QUESTIONS), "transitions": {k: sorted(v) for k, v in TRANSITIONS.items()},
            "approval_authorizes_execution": False, "savings_claimed": False,
            "interpretation": ("States record the reviewers' own decisions in this local list. Modeled hours come from "
                               "entered assumptions and are not measured savings.")}


def portfolio() -> dict[str, Any]:
    """Roll-up by team and owner: counts by state, budgets per currency, modeled hours, blocked ideas.

    Budgets are summed only within one currency and one basis. Modeled hours come from
    the entered assumptions. Owners and teams are typed labels, not verified people.
    """
    with _LOCK, closing(_connect()) as conn:
        ideas = [_public(row) for row in conn.execute("SELECT * FROM ideas ORDER BY idea_id").fetchall()]
    by_id = {i["idea_id"]: i for i in ideas}

    def group(key: str) -> list[dict[str, Any]]:
        rows: dict[str, dict[str, Any]] = {}
        for idea in ideas:
            label = (idea.get("planning") or {}).get(key) or ""
            row = rows.setdefault(label, {key: label or None, "ideas": 0, "states": {s: 0 for s in STATES},
                                          "budgets": {}, "budgets_high": {}, "modeled_monthly_value": {},
                                          "high_impact_risks": 0, "modeled_hours_per_month": 0.0})
            row["ideas"] += 1
            row["states"][idea["state"]] += 1
            budget = (idea.get("planning") or {}).get("budget")
            if budget and idea["state"] != "rejected":
                slot = budget["currency"] + ":" + budget["basis"]
                row["budgets"][slot] = round(row["budgets"].get(slot, 0) + budget["amount"], 2)
                # Upper end of ranged costs; single amounts count at their amount.
                row["budgets_high"][slot] = round(row["budgets_high"].get(slot, 0)
                                                  + (budget.get("amount_high") or budget["amount"]), 2)
            planning = idea.get("planning") or {}
            hourly = planning.get("hourly_cost")
            if hourly and idea["score"] and idea["state"] != "rejected":
                value = row["modeled_monthly_value"]
                value[hourly["currency"]] = round(value.get(hourly["currency"], 0)
                                                  + idea["score"]["modeled_hours_per_month"] * hourly["amount"], 2)
            if idea["state"] not in {"rejected", "implemented"}:
                row["high_impact_risks"] += sum(1 for r in planning.get("risks") or [] if r["impact"] == "high")
            if idea["score"] and idea["state"] not in {"rejected"}:
                row["modeled_hours_per_month"] = round(row["modeled_hours_per_month"]
                                                       + idea["score"]["modeled_hours_per_month"], 2)
        return sorted(rows.values(), key=lambda r: (r[key] is None, -r["ideas"], r[key] or ""))

    blocked, edges = [], []
    for idea in ideas:
        for dep in (idea.get("planning") or {}).get("depends_on") or []:
            edges.append({"idea_id": idea["idea_id"], "depends_on": dep})
        if idea["state"] in {"implemented", "rejected"}:
            continue
        waiting = [d for d in (idea.get("planning") or {}).get("depends_on") or []
                   if d not in by_id or by_id[d]["state"] != "implemented"]
        if waiting:
            blocked.append({"idea_id": idea["idea_id"], "title": idea["title"], "state": idea["state"],
                            "waiting_on": [{"idea_id": d, "title": by_id[d]["title"] if d in by_id else "",
                                            "state": by_id[d]["state"] if d in by_id else "deleted"} for d in waiting]})
    quarters: dict[str, int] = {}
    for idea in ideas:
        quarter = (idea.get("planning") or {}).get("target_quarter")
        if quarter and idea["state"] not in {"implemented", "rejected"}:
            quarters[quarter] = quarters.get(quarter, 0) + 1
    return {"format": "openworkgraph.automation-portfolio.v1", "ideas": len(ideas),
            "by_team": group("team"), "by_owner": group("owner"), "blocked": blocked, "dependencies": edges,
            "open_ideas_by_target_quarter": dict(sorted(quarters.items())),
            "unplanned_ideas": sum(1 for i in ideas if not i.get("planning")),
            "budgets_converted_between_currencies": False, "savings_claimed": False,
            "owners_are_typed_labels": True, "approval_authorizes_execution": False,
            "interpretation": ("Owners and teams are labels typed by reviewers. Budgets are entered estimates or "
                               "approved budgets, totalled per currency only (budgets_high adds the upper end of ranges); rejected "
                               "ideas are excluded. Modeled hours and monthly value come from entered assumptions and "
                               "are not measured savings. High-impact risks count open ideas only.")}


def attach_shadow_evaluation(idea_id: str, payload: Any) -> dict[str, Any]:
    """Record a shadow-evaluation summary for an idea linked to a saved process (#1663).

    The report must be a minimized, non-authorizing ``openworkgraph.shadow-evaluation.v1``
    report for the idea's exact linked process revision, and its specification hash is
    rechecked against the current export of that revision. Results stay customer
    assertions: authenticity, expectations and source outcomes are not verified. An
    approved idea returns to assessing, as with a new assessment.
    """
    from shared.process_shadow_review import ShadowEvaluation, inspect_shadow_report
    if not isinstance(payload, dict) or set(payload) != {"report", "expected_revision"}:
        raise PipelineError("send exactly report and expected_revision")
    expected = payload["expected_revision"]
    if type(expected) is not int or expected < 1:
        raise PipelineError("expected_revision: must be a positive integer")
    report = _validate(ShadowEvaluation, payload["report"])
    with _LOCK, closing(_connect()) as conn:
        row = _get(conn, idea_id)
    reference = json.loads(row[5]).get("process_reference")
    if not reference:
        raise PipelineError("only ideas added from a saved process can carry a shadow evaluation")
    if report.process_reference.model_dump() != reference:
        raise PipelineError("the report is for a different process revision than this idea")
    try:
        packet = _catalog().export(reference["workflow_id"], reference["revision"])
        inspect_shadow_report(packet, report, latest_revision=reference["revision"])
    except LookupError:
        raise PipelineError("the linked process revision is unavailable") from None
    except ValueError:
        raise PipelineError("the report does not match the linked process specification") from None
    summary = {"spec_sha256": report.spec_sha256, "suite_sha256": report.suite_sha256,
               "results_sha256": report.results_sha256, "evaluated_at": report.evaluated_at,
               "case_count": report.case_count, "matching_case_count": report.matching_case_count,
               "categories": {c: sum(1 for r in report.cases if r.category == c)
                              for c in ("normal", "exception", "missing_facts")},
               "reason_counts": dict(report.reason_counts), "review_required": report.review_required,
               "report_origin": "customer_supplied_unverified_evaluation",
               "source_outcomes_verified": False, "execution_authorized": False}
    with _LOCK, closing(_connect()) as conn, conn:
        row = _get(conn, idea_id)
        _check_revision(row, expected)
        if row[4] in {"implemented", "rejected"}:
            raise PipelineError(f"a {row[4]} idea cannot take a new shadow evaluation")
        body = json.loads(row[5])
        previous = body.get("shadow_evaluation")
        body["shadow_evaluation"] = summary
        now = _now()
        # Like a new assessment, new shadow evidence clears an approval that reviewed other evidence.
        invalidated = row[4] == "approved"
        state = "assessing" if invalidated else row[4]
        note = (f"Shadow evaluation: {report.matching_case_count} of {report.case_count} cases matched "
                "reviewed expectations." + (" Approval cleared; review the new evidence." if invalidated else ""))
        history = json.loads(row[7]) + [{"action": "shadow_evaluation_attached", "state": state, "at": now,
                                         "revision": row[3] + 1, "results_sha256": report.results_sha256,
                                         "previous_results_sha256": (previous or {}).get("results_sha256"),
                                         "approval_invalidated": invalidated, "note": note}]
        conn.execute("UPDATE ideas SET body = ?, state = ?, history = ?, revision = revision + 1, updated_at = ? "
                     "WHERE idea_id = ?", [json.dumps(body), state, json.dumps(history), now, idea_id])
        return _public(_get(conn, idea_id))


class ProcessLink(ProcessReference):
    expected_revision: StrictInt = Field(ge=1)


def link_process(idea_id: str, payload: Any) -> dict[str, Any]:
    """Link an idea that has no process yet to one exact saved process revision (#1663).

    This is how an idea from an AI proposal reaches shadow evaluation and project export
    once a person has designed and saved the process. The revision is resolved from the
    local catalog; a client cannot assert it. A link is set once: a different process
    is a new idea. An approval given before the link is cleared.
    """
    link = _validate(ProcessLink, payload)
    try:
        record = _catalog().get(link.workflow_id, link.revision)
    except LookupError:
        raise PipelineError("selected process revision is unavailable") from None
    except Exception:
        raise PipelineError("selected process could not be checked; try again") from None
    if record["content_sha256"] != link.content_sha256:
        raise PipelineError("selected process changed; reload it before linking")
    reference = {"workflow_id": link.workflow_id, "revision": link.revision, "content_sha256": link.content_sha256}
    with _LOCK, closing(_connect()) as conn, conn:
        row = _get(conn, idea_id)
        _check_revision(row, link.expected_revision)
        if row[4] in {"implemented", "rejected"}:
            raise PipelineError(f"a {row[4]} idea cannot be linked to a process")
        body = json.loads(row[5])
        if body.get("process_reference") is not None:
            raise PipelineError("this idea is already linked to a process; add the other process as a new idea")
        body["process_reference"] = reference
        now = _now()
        invalidated = row[4] == "approved"
        state = "assessing" if invalidated else row[4]
        history = json.loads(row[7]) + [{
            "action": "process_linked", "state": state, "at": now, "revision": row[3] + 1,
            "process_reference": reference, "approval_invalidated": invalidated,
            "note": f"Linked to saved process {link.workflow_id} revision {link.revision}."
                    + (" Approval cleared; review the linked process." if invalidated else "")}]
        conn.execute("UPDATE ideas SET body = ?, state = ?, history = ?, revision = revision + 1, updated_at = ? "
                     "WHERE idea_id = ?", [json.dumps(body), state, json.dumps(history), now, idea_id])
        return _public(_get(conn, idea_id))


def _ranking_economics(budget: dict | None, hourly: dict | None, scored: dict | None,
                       unknowns: list[str]) -> dict[str, Any]:
    """Cost range, modeled monthly value and payback, all derived from entered assumptions.

    Currencies are never converted: value and payback are only calculated when the hourly
    cost and the budget share a currency. Missing inputs become unknowns, not zeros.
    """
    out: dict[str, Any] = {}
    if budget:
        out["cost_range"] = {"low": budget["amount"], "high": budget.get("amount_high", budget["amount"]),
                             "currency": budget["currency"], "basis": budget["basis"]}
    if not hourly:
        if scored:
            unknowns.append("no hourly cost entered: modeled monthly value not calculated")
        return out
    if not scored:
        return out
    value = round(scored["modeled_hours_per_month"] * hourly["amount"], 2)
    out["modeled_monthly_value"] = {"amount": value, "currency": hourly["currency"]}
    if budget and budget["currency"] != hourly["currency"]:
        unknowns.append(f"budget in {budget['currency']} and hourly cost in {hourly['currency']}: payback not "
                        "calculated (currencies are not converted)")
    elif budget and value > 0:
        cost = out["cost_range"]
        out["payback_months_range"] = {"low": round(cost["low"] / value, 1), "high": round(cost["high"] / value, 1)}
    return out


RANKING_ORDERS = {
    "weighted_hours": "modeled hours per month x ease score / 100, descending; unassessed ideas last",
    "payback": "upper payback months, ascending; ideas without a calculable payback last",
    "modeled_value": "modeled monthly value, descending within each currency (currencies listed alphabetically, "
                     "never converted); ideas without a value last",
}


def _ranking_key(order: str, row: dict[str, Any]) -> tuple:
    d = row["deterministic"]
    if order == "payback":
        payback = d.get("payback_months_range")
        primary: tuple = (payback is None, payback["high"] if payback else 0)
    elif order == "modeled_value":
        value = d.get("modeled_monthly_value")
        primary = (value is None, value["currency"] if value else "", -(value["amount"] if value else 0))
    else:
        weighted = d["priority_hours_ease_weighted"]
        primary = (weighted is None, -(weighted or 0))
    return (*primary, len(row["unknowns"]), row["idea_id"])


def implementation_ranking(team: str | None = None, order: str = "weighted_hours") -> dict[str, Any]:
    """Rank open ideas for implementation, keeping every input's provenance explicit (#1663).

    Ordering is deterministic: assessed ideas by modeled hours x ease, then unassessed
    ideas. Each entry separates deterministic calculations, the reviewer's entered
    assumptions, observed evidence references and AI-authored content, and lists the
    unknowns a reviewer still has to resolve. Nothing here is a measured saving.
    """
    if order not in RANKING_ORDERS:
        raise PipelineError("order must be one of: " + ", ".join(RANKING_ORDERS))
    with _LOCK, closing(_connect()) as conn:
        ideas = [_public(row) for row in conn.execute("SELECT * FROM ideas ORDER BY idea_id").fetchall()]
    by_id = {i["idea_id"]: i for i in ideas}
    ranked = []
    for idea in ideas:
        planning = idea.get("planning") or {}
        if idea["state"] in {"rejected", "implemented"} or (team is not None and (planning.get("team") or "") != team):
            continue
        assessment, scored, review = idea["assessment"], idea["score"], idea.get("proposal_review")
        unknowns = []
        if not assessment:
            unknowns.append("no ease or impact assessment entered")
        elif assessment.get("compliance_review_needed"):
            unknowns.append("compliance review needed")
        if not planning.get("budget"):
            unknowns.append("no cost estimate or budget entered")
        if not planning.get("owner"):
            unknowns.append("no owner")
        risks = planning.get("risks") or []
        unmitigated = [r for r in risks if r["impact"] == "high" and not r["mitigation"]]
        if unmitigated:
            unknowns.append(f"{len(unmitigated)} high-impact risk{'' if len(unmitigated) == 1 else 's'} without a mitigation")
        waiting = [d for d in planning.get("depends_on") or []
                   if d not in by_id or by_id[d]["state"] != "implemented"]
        if waiting:
            unknowns.append(f"waiting on {len(waiting)} unfinished dependenc{'y' if len(waiting) == 1 else 'ies'}")
        revised = [d for d in planning.get("depends_on") or [] if by_id.get(d, {}).get("superseded_by")]
        if revised:
            unknowns.append(f"depends on {len(revised)} idea(s) a newer AI proposal revises; check the dependency still holds")
        shadow = idea.get("shadow_evaluation")
        if idea.get("process_reference") and not shadow:
            unknowns.append("no shadow evaluation against the linked process")
        elif shadow and shadow["matching_case_count"] < shadow["case_count"]:
            unknowns.append(f"shadow evaluation: {shadow['case_count'] - shadow['matching_case_count']} of "
                            f"{shadow['case_count']} cases did not match reviewed expectations")
        if shadow and not shadow["categories"]["exception"]:
            unknowns.append("shadow evaluation has no exception cases")
        source_kind = (idea.get("source") or {}).get("kind")
        baseline = (review or {}).get("observed_human_baseline")
        if baseline and assessment and baseline["median_minutes_per_run"] > 0:
            ratio = assessment["minutes_per_case"] / baseline["median_minutes_per_run"]
            if ratio > 2 or ratio < 0.5:
                unknowns.append(f"assumed {assessment['minutes_per_case']} min per case differs from the observed "
                                f"median of {baseline['median_minutes_per_run']} min per human run")
        span = (baseline or {}).get("observed_span_days")
        if assessment and baseline and span is not None:
            floor = baseline["human_run_count"] / max(span, 30) * 30
            if assessment["cases_per_month"] < floor:
                unknowns.append(f"assumed {assessment['cases_per_month']} cases per month is below the "
                                f"{baseline['human_run_count']} human runs already observed within "
                                f"{max(span, 30):g} days")
        if baseline and baseline.get("distinct_contributors") == 1 and baseline["human_run_count"] > 1:
            unknowns.append("observed human runs all come from one person or device; others may work differently")
        if (not review and not idea.get("process_reference") and not idea.get("ai_proposal_handoff")
                and source_kind == "manual"):
            unknowns.append("not linked to observed evidence")
        if idea.get("superseded_by"):
            unknowns.append("a newer AI proposal revises this idea; review that idea before relying on this one")
        attention = (review or {}).get("review_attention") or {}
        for key, label in (("sections_without_cited_evidence", "proposal sections without cited evidence"),
                           ("sections_only_unknown", "proposal sections stated only as unknown"),
                           ("unreferenced_execution_ids", "observed runs the proposal did not reference"),
                           ("runs_without_record_reference", "observed runs with no exact record reference")):
            if attention.get(key):
                unknowns.append(f"{label}: {len(attention[key])}")
        if attention.get("observed_step_variants_not_addressed"):
            unknowns.append(f"{attention['observed_step_variants_not_addressed']} observed step variants, but the "
                            "proposal states no variants or exceptions")
        entered = ({k: assessment[k] for k in ("cases_per_month", "minutes_per_case", "eligible_share",
                                                "compliance_review_needed")} if assessment else {})
        if planning.get("budget"):
            entered["budget"] = planning["budget"]
        if planning.get("hourly_cost"):
            entered["hourly_cost"] = planning["hourly_cost"]
        if risks:
            entered["risks"] = risks
        priority = (round(scored["modeled_hours_per_month"] * scored["ease_score"] / 100, 2) if scored else None)
        economics = _ranking_economics(planning.get("budget"), planning.get("hourly_cost"), scored, unknowns)
        ranked.append({
            "idea_id": idea["idea_id"], "title": idea["title"], "state": idea["state"],
            "team": planning.get("team") or None, "owner": planning.get("owner") or None,
            "deterministic": {"priority_hours_ease_weighted": priority,
                              **({k: scored[k] for k in ("ease_score", "modeled_hours_per_month", "quadrant")}
                                 if scored else {}),
                              "unfinished_dependencies": waiting, **economics},
            "entered_assumptions": entered or None,
            "observed_evidence": ({"evidence_sha256": review.get("evidence_sha256"),
                                   "distinct_cited_event_occurrences": review.get("distinct_cited_event_occurrences"),
                                   "unreferenced_execution_count": review.get("unreferenced_execution_count"),
                                   "human_baseline": review.get("observed_human_baseline")}
                                  if review else ({"process_reference": idea["process_reference"]}
                                                  if idea.get("process_reference") else None)),
            "shadow_evaluation": ({k: shadow[k] for k in ("case_count", "matching_case_count", "categories",
                                                            "results_sha256", "report_origin")} if shadow else None),
            "ai_authored": ({"proposal_sha256": review.get("proposal_sha256"),
                             # The reviewed-handoff path asks a person for the description; do not credit the AI.
                             "goal_summary": None if idea.get("ai_proposal_handoff") else idea["description"],
                             "semantic_claims_verified": False, "policy_verified": False} if review else None),
            "unknowns": unknowns,
        })
    ranked.sort(key=lambda r: _ranking_key(order, r))
    for position, row in enumerate(ranked, 1):
        row["rank"] = position
    return {"format": "openworkgraph.implementation-ranking.v1", "team": team, "ideas": ranked, "order": order,
            "ordering": RANKING_ORDERS[order] + "; ties by fewer unknowns",
            "savings_claimed": False, "approval_authorizes_execution": False,
            "interpretation": ("Deterministic values are calculated from entered assumptions, not measured. "
                               "AI-authored content is checked for structure and citations only; its claims "
                               "and policy are not verified. Resolve listed unknowns before approving.")}


def export_csv(state: str | None = None) -> str:
    import csv
    import io
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["idea_id", "title", "state", "source_kind", "source_reference", "ease_score",
                     "modeled_hours_per_month", "quadrant", "compliance_review_needed", "updated_at",
                     "owner", "team", "budget_amount", "budget_currency", "budget_basis", "target_quarter", "depends_on",
                     "budget_amount_high", "hourly_cost", "hourly_cost_currency", "risk_count", "high_impact_risk_count",
                     "supersedes_idea_id", "superseded_by_idea_id"])
    for idea in pipeline(state)["ideas"]:
        s, a = idea["score"] or {}, idea["assessment"] or {}
        p = idea.get("planning") or {}
        b = p.get("budget") or {}
        writer.writerow([idea["idea_id"], _cell(idea["title"]), idea["state"], idea["source"]["kind"],
                         _cell(idea["source"]["reference"]), s.get("ease_score", ""), s.get("modeled_hours_per_month", ""),
                         s.get("quadrant", ""), a.get("compliance_review_needed", ""), idea["updated_at"],
                         _cell(p.get("owner", "")), _cell(p.get("team", "")), b.get("amount", ""), b.get("currency", ""),
                         b.get("basis", ""), p.get("target_quarter", ""), " ".join(p.get("depends_on") or []),
                         b.get("amount_high", ""), (p.get("hourly_cost") or {}).get("amount", ""),
                         (p.get("hourly_cost") or {}).get("currency", ""), len(p.get("risks") or []),
                         sum(1 for r in p.get("risks") or [] if r["impact"] == "high"),
                         (idea.get("supersedes") or {}).get("idea_id", ""), idea.get("superseded_by", "")])
    return out.getvalue()


def export_ranking_csv(team: str | None = None, order: str = "weighted_hours") -> str:
    """The implementation ranking as CSV, one column group per kind of input."""
    import csv
    import io
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["rank", "idea_id", "title", "state", "team", "owner",
                     "calculated_priority_hours_ease_weighted", "calculated_ease_score",
                     "calculated_modeled_hours_per_month", "assumed_cases_per_month", "assumed_minutes_per_case",
                     "assumed_eligible_share", "assumed_budget_amount", "assumed_budget_amount_high",
                     "assumed_budget_currency", "assumed_hourly_cost", "assumed_hourly_cost_currency",
                     "calculated_modeled_monthly_value", "calculated_payback_months_low",
                     "calculated_payback_months_high", "observed_evidence_sha256", "observed_cited_events", "shadow_matching_cases", "shadow_cases",
                     "ai_proposal_sha256", "ai_claims_verified", "assumed_risks", "unknowns"])
    for row in implementation_ranking(team, order)["ideas"]:
        d, a = row["deterministic"], row["entered_assumptions"] or {}
        o, sh, ai = row["observed_evidence"] or {}, row["shadow_evaluation"] or {}, row["ai_authored"] or {}
        budget, hourly = a.get("budget") or {}, a.get("hourly_cost") or {}
        value, payback = d.get("modeled_monthly_value") or {}, d.get("payback_months_range") or {}
        writer.writerow([row["rank"], row["idea_id"], _cell(row["title"]), row["state"], _cell(row["team"] or ""),
                         _cell(row["owner"] or ""), _blank(d.get("priority_hours_ease_weighted")),
                         _blank(d.get("ease_score")), _blank(d.get("modeled_hours_per_month")),
                         _blank(a.get("cases_per_month")), _blank(a.get("minutes_per_case")),
                         _blank(a.get("eligible_share")), _blank(budget.get("amount")),
                         _blank(budget.get("amount_high")), budget.get("currency", ""),
                         _blank(hourly.get("amount")), hourly.get("currency", ""), _blank(value.get("amount")),
                         _blank(payback.get("low")), _blank(payback.get("high")),
                         o.get("evidence_sha256") or "", _blank(o.get("distinct_cited_event_occurrences")),
                         _blank(sh.get("matching_case_count")), _blank(sh.get("case_count")),
                         ai.get("proposal_sha256") or "", "false" if ai else "",
                         _cell("; ".join(f"{r['description']} ({r['likelihood']} likelihood, {r['impact']} impact"
                                         + (f"; mitigation: {r['mitigation']}" if r["mitigation"] else "") + ")"
                                         for r in a.get("risks") or [])),
                         _cell("; ".join(row["unknowns"]))])
    return out.getvalue()


def _blank(value: Any) -> Any:
    return "" if value is None else value


def _cell(value: str) -> str:
    # Spreadsheet formula injection guard for user-entered text.
    return "'" + value if value[:1] in ("=", "+", "-", "@", "\t", "\r") else value


__all__ = ["assess", "create", "delete", "export_csv", "attach_shadow_evaluation", "get", "implementation_ranking", "pipeline", "plan", "portfolio", "score", "transition"]
