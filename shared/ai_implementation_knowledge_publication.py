"""Prepare human-authored, evidence-linked reviewed knowledge from a proposal.

The proposal remains untrusted interpretation. A structural review is not
knowledge approval; only explicit human-authored fields and selected citation
references are saved through the existing owner-scoped KnowledgeWrite contract.
No process graph, rule library, grouping classification or execution permission
is inferred or replaced.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import Counter

from . import ai_implementation_review as contract
from . import ai_opportunity_handoff as handoff
from .workflow_knowledge import KnowledgeWrite

FORMAT = "openworkgraph.ai-implementation-knowledge-publication-preview.v1"
RESULT = "openworkgraph.ai-implementation-knowledge-publication-result.v1"
INVENTORY = "openworkgraph.ai-implementation-knowledge-publication-inventory.v1"
TARGET = "openworkgraph.ai-implementation-knowledge-publication-target.v1"
WORKFLOW_ID = re.compile(r"[a-zA-Z0-9_-]{1,80}\Z")
HEX = re.compile(r"[a-f0-9]{64}\Z")
MAX_REFS = 96  # Reserve exact packet, proposal, structural review, and human review references.
MAX_TEXT_BYTES = 192 * 1024
MAX_REPORT_BYTES = 512 * 1024
MAX_PROPOSAL_BYTES = 1024 * 1024
MAX_PAGE = 20
SOURCE_CLIENT = "OWG reviewed implementation proposal"
DRAFT_FIELDS = {
    "workflow_id", "expected_revision", "expected_content_sha256", "title", "procedure",
    "user_explanations", "decision_rules", "unresolved_questions", "selected_event_refs",
    "human_review_record_sha256",
}
BASIS_FIELDS = {"sources", "proposal", "title", "description"}
FLAGS = {
    "observed_evidence": False,
    "organization_policy": False,
    "execution_authorization": False,
    "semantic_correctness_verified": False,
    "source_authenticity_verified": False,
    "reviewer_identity_independently_verified": False,
    "current_applicability_verified": False,
    "model_invoked": False,
    "provider_contacted": False,
    "raw_captured_event_payloads_saved": False,
    "original_proposal_body_saved": False,
    "company_approval_granted": False,
    "deployment_verified": False,
    "external_sharing_authorized": False,
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def exact(value, fields, label):
    require(isinstance(value, dict) and set(value) == set(fields), f"Exact {label} fields required")


def pin(value, label="digest"):
    require(isinstance(value, str) and HEX.fullmatch(value), f"Invalid {label}")
    return value


def workflow_id(value):
    require(isinstance(value, str) and WORKFLOW_ID.fullmatch(value), "Use a bounded opaque workflow ID")
    return value


def text(value, maximum, label, *, allow_empty=False):
    require(isinstance(value, str) and len(value) <= maximum and (allow_empty or bool(value.strip())),
            f"Invalid human-entered {label}")
    require(not any(ord(c) < 32 and c not in "\n\t" or 0xD800 <= ord(c) <= 0xDFFF for c in value),
            f"Invalid {label} control character")
    # Keep exact nonempty text; no AI text rewriting or inferred review.
    return value


def entries(value, maximum, label):
    require(isinstance(value, list) and len(value) <= maximum, f"Invalid bounded {label} list")
    return [text(v, 2000, label) for v in value]


def digest(value):
    return contract._digest(value)


def sealed(format_name, body, field):
    result = {"format": format_name, **body}
    result[field] = digest(result)
    require(len(contract._json(result)) <= MAX_REPORT_BYTES, "Publication review exceeds local byte budget")
    return result


def reviewed_basis(basis, expected_preview_sha256):
    exact(basis, BASIS_FIELDS, "original proposal review")
    pin(expected_preview_sha256, "original ordinary structural preview digest")
    require(len(contract._json(basis["proposal"])) <= MAX_PROPOSAL_BYTES, "Original proposal exceeds local budget")
    preview = handoff.prepare(basis)
    require(preview["preview_sha256"] == expected_preview_sha256, "Original ordinary structural review changed")
    packet = contract.prepare(basis["sources"])
    require(preview["lineage"]["packet_sha256"] == packet["packet_sha256"], "Original reviewed packet changed")
    return preview, packet


def claim_inventory(proposal, packet):
    event_refs = {e["ref"] for b in packet["bundles"] for r in b["runs"] for e in r["events"]}
    by_ref = {}
    sections = ("outcome", "steps", "exceptions", "execution_options")
    for section in sections:
        values = [proposal[section]] if section == "outcome" else proposal[section]
        for i, row in enumerate(values):
            for ref in row["evidence_refs"]:
                require(ref in event_refs, "Original citation outside exact scoped evidence")
                by_ref.setdefault(ref, []).append({"section": section, "row_index": i})
    return [{"event_ref": ref, "proposal_claim_positions": by_ref[ref]} for ref in sorted(by_ref)]


def inventory(basis, expected_preview_sha256):
    preview, packet = reviewed_basis(basis, expected_preview_sha256)
    proposal = basis["proposal"]
    citations = claim_inventory(proposal, packet)
    return sealed(INVENTORY, {
        "original_preview_sha256": expected_preview_sha256, "packet_sha256": packet["packet_sha256"],
        "proposal_sha256": preview["lineage"]["proposal_sha256"],
        "structural_review_sha256": preview["lineage"]["structural_review_sha256"],
        "cited_event_count": len(citations), "selected_event_count": packet["event_count"],
        "coverage_gaps": packet["coverage_gaps"], "citation_inventory": citations,
        "proposed_question_count": len(proposal["questions"]),
        "proposed_approval_requirement_count": len(proposal["approval_requirements"]),
        "human_authored_fields_required": True, "proposal_text_not_preapproved_knowledge": True,
        "proposal_to_knowledge_automatic_conversion_performed": False,
        "max_selected_event_refs": MAX_REFS, "human_review_required": True, **FLAGS,
    }, "inventory_sha256")


def validate_record(record, key):
    """Check original stored digest without treating reviewed knowledge as policy."""
    require(isinstance(record, dict) and record.get("workflow_id") == key and
            record.get("format") == "openworkgraph.workflow-knowledge.v1" and
            record.get("data_layer") == "user_reviewed_knowledge" and
            record.get("review_basis") == "client_declared_user_confirmation" and
            type(record.get("revision")) is int and record["revision"] >= 1 and
            all(record.get(k) is False for k in ("observed_evidence", "organization_policy", "execution_authorization")),
            "Invalid retained reviewed knowledge")
    pin(record.get("content_sha256"), "current knowledge digest")
    original = {k: v for k, v in record.items() if k not in ("revision", "content_sha256")}
    require(hashlib.sha256(json.dumps(original, sort_keys=True).encode()).hexdigest() == record["content_sha256"],
            "Current stored knowledge digest differs")
    for name in ("title", "procedure", "source_client"):
        require(isinstance(record.get(name), str), "Invalid retained plain knowledge text")
    for name in ("user_explanations", "decision_rules", "unresolved_questions", "evidence_refs"):
        require(isinstance(record.get(name), list) and all(isinstance(x, str) for x in record[name]),
                "Invalid retained knowledge list")
    return record


def target_summary(key, current):
    key = workflow_id(key)
    if current is None:
        return {
            "workflow_id": key, "exists": False, "revision": 0, "content_sha256": None,
            "publication_supported": True, "blocked_reason": None, "current": None,
        }
    r = validate_record(current, key)
    reason = "process_graph_requires_catalog_editor" if r.get("process_model") is not None else (
        "execution_grouping_requires_grouping_editor" if r.get("execution_grouping") is not None else None)
    # Display exact reviewed fields before overwriting a revision. Do not copy
    # a graph or grouping into an unrelated plain knowledge edit.
    return {
        "workflow_id": key, "exists": True, "revision": r["revision"], "content_sha256": r["content_sha256"],
        "publication_supported": reason is None, "blocked_reason": reason,
        "current": {k: r[k] for k in ("title", "procedure", "user_explanations", "decision_rules",
                                     "unresolved_questions", "evidence_refs", "source_client")},
    }


def target(key, current):
    result = target_summary(key, current)
    return sealed(TARGET, {
        **result, "graph_or_grouping_replacement_permitted": False,
        "automatic_knowledge_update_performed": False, "human_review_required": True, **FLAGS,
    }, "target_sha256")


def normalize_draft(draft):
    exact(draft, DRAFT_FIELDS, "human-authored knowledge draft")
    key = workflow_id(draft["workflow_id"])
    revision = draft["expected_revision"]
    require(type(revision) is int and 0 <= revision <= 1000000000, "Invalid expected knowledge revision")
    current_pin = draft["expected_content_sha256"]
    if revision == 0:
        require(current_pin is None, "New workflow must not claim an existing revision digest")
    else:
        pin(current_pin, "exact current knowledge digest")
    refs = draft["selected_event_refs"]
    require(isinstance(refs, list) and 1 <= len(refs) <= MAX_REFS and
            all(isinstance(r, str) and 0 < len(r) <= 200 for r in refs) and len(set(refs)) == len(refs),
            "Select one to 96 distinct exact original event references")
    result = {
        "workflow_id": key, "expected_revision": revision, "expected_content_sha256": current_pin,
        "title": text(draft["title"], 240, "title"),
        "procedure": text(draft["procedure"], 24000, "procedure"),
        "user_explanations": entries(draft["user_explanations"], 40, "explanation"),
        "decision_rules": entries(draft["decision_rules"], 40, "reviewed rule"),
        "unresolved_questions": entries(draft["unresolved_questions"], 40, "unresolved question"),
        "selected_event_refs": refs[:], "human_review_record_sha256": pin(draft["human_review_record_sha256"], "human review record digest"),
    }
    require(len(contract._json(result)) <= MAX_TEXT_BYTES, "Human-authored knowledge draft exceeds local byte budget")
    return result


def list_delta(before, after):
    """Exact multiset differences; not a semantic comparison or rule resolution."""
    a, b = Counter(before), Counter(after)
    return {
        "removed": [x for x in before if b[x] <= 0 or not _consume(b, x)],
        "added": [x for x in after if a[x] <= 0 or not _consume(a, x)],
    }


def _consume(counter, value):
    if counter[value] > 0:
        counter[value] -= 1
        return True
    return False


def proposal_question_review(proposal, draft):
    # Existing proposal questions/approval requirements are untrusted proposals,
    # not verified rules. Expose textual omissions; no automatic policy carryover.
    def retained(values, current):
        available = Counter(current)
        missing = []
        for i, v in enumerate(values):
            if not _consume(available, v):
                missing.append({"original_index": i, "text": v})
        return missing
    return {
        "original_proposed_questions_not_retained_verbatim": retained(proposal["questions"], draft["unresolved_questions"]),
        "original_proposed_approvals_not_retained_verbatim_as_reviewed_rules": retained(proposal["approval_requirements"], draft["decision_rules"]),
        "textual_omission_is_not_semantic_resolution": True,
        "explicit_human_review_of_omissions_required": True,
    }


def prepare(basis, expected_preview_sha256, expected_inventory_sha256, draft, current):
    preview, packet = reviewed_basis(basis, expected_preview_sha256)
    inv = inventory(basis, expected_preview_sha256)
    pin(expected_inventory_sha256, "original citation inventory digest")
    require(inv["inventory_sha256"] == expected_inventory_sha256, "Original cited reference inventory changed")
    d = normalize_draft(draft)
    existing = target_summary(d["workflow_id"], current)
    require(existing["publication_supported"], "Use existing process or grouping editor for this workflow")
    require(existing["revision"] == d["expected_revision"] and existing["content_sha256"] == d["expected_content_sha256"],
            "Current knowledge revision or digest changed; load and review again")
    allowed = {r["event_ref"] for r in inv["citation_inventory"]}
    require(all(ref in allowed for ref in d["selected_event_refs"]), "Selected reference is not cited in exact original reviewed proposal")
    refs = [
        "owg:implementation-packet:" + packet["packet_sha256"],
        "owg:implementation-proposal:" + preview["lineage"]["proposal_sha256"],
        "owg:implementation-structural-review:" + preview["lineage"]["structural_review_sha256"],
        "owg:human-knowledge-review:" + d["human_review_record_sha256"],
        *["owg:packet-event:" + packet["packet_sha256"] + ":" + r for r in d["selected_event_refs"]],
    ]
    content = {
        "workflow_id": d["workflow_id"], "title": d["title"], "procedure": d["procedure"],
        "user_explanations": d["user_explanations"], "decision_rules": d["decision_rules"],
        "unresolved_questions": d["unresolved_questions"], "evidence_refs": refs, "source_client": SOURCE_CLIENT,
        "expected_revision": d["expected_revision"],
    }
    # Validate exactly against the existing store without generating or saving
    # a timestamped portable record before the user's explicit commit.
    request = KnowledgeWrite(**content, user_confirmed=False)
    require(request.model_dump(exclude={"user_confirmed", "process_model", "execution_grouping"}) == content,
            "Reviewed knowledge content differs from existing write contract")
    prior = existing["current"]
    changes = {
        "title_changed": prior is None or prior["title"] != content["title"],
        "procedure_changed": prior is None or prior["procedure"] != content["procedure"],
        **{k: list_delta(prior[k] if prior else [], content[k]) for k in
           ("user_explanations", "decision_rules", "unresolved_questions", "evidence_refs")},
    }
    result = sealed(FORMAT, {
        "original_preview_sha256": expected_preview_sha256, "inventory_sha256": expected_inventory_sha256,
        "packet_sha256": packet["packet_sha256"], "proposal_sha256": preview["lineage"]["proposal_sha256"],
        "structural_review_sha256": preview["lineage"]["structural_review_sha256"],
        "expected_prior_revision": d["expected_revision"], "expected_prior_content_sha256": d["expected_content_sha256"],
        "reviewed_content": content, "human_review_record_sha256": d["human_review_record_sha256"],
        "current_target": existing, "changes": changes, "proposal_omission_review": proposal_question_review(basis["proposal"], d),
        "selected_event_reference_count": len(d["selected_event_refs"]),
        "all_original_citations_selected": len(d["selected_event_refs"]) == inv["cited_event_count"],
        "next_revision_if_unchanged": d["expected_revision"] + 1,
        "knowledge_written": False, "human_review_required": True,
        "process_graph_or_grouping_replacement_permitted": False,
        "proposal_text_not_preapproved_knowledge": True, **FLAGS,
    }, "publication_preview_sha256")
    return result


def confirm(basis, expected_preview_sha256, expected_inventory_sha256, draft, current,
            expected_publication_preview_sha256, *, confirm_publish, confirm_omissions_reviewed):
    require(confirm_publish is True and confirm_omissions_reviewed is True,
            "Explicit exact knowledge publication and omission review required")
    pin(expected_publication_preview_sha256, "knowledge publication preview digest")
    preview = prepare(basis, expected_preview_sha256, expected_inventory_sha256, draft, current)
    require(preview["publication_preview_sha256"] == expected_publication_preview_sha256,
            "Knowledge publication preview changed; review again")
    return KnowledgeWrite(**preview["reviewed_content"], user_confirmed=True), preview


def saved_result(record, preview):
    key = preview["reviewed_content"]["workflow_id"]
    r = validate_record(record, key)
    require(r["revision"] == preview["next_revision_if_unchanged"], "Unexpected saved knowledge revision")
    content = preview["reviewed_content"]
    require(all(r[k] == content[k] for k in ("workflow_id", "title", "procedure", "user_explanations",
                                           "decision_rules", "unresolved_questions", "evidence_refs", "source_client")),
            "Saved reviewed knowledge differs from exact preview")
    require(r.get("process_model") is None and r.get("execution_grouping") is None,
            "Unexpected process graph or grouping replacement")
    return {
        "format": RESULT, "workflow_id": r["workflow_id"], "revision": r["revision"], "content_sha256": r["content_sha256"],
        "publication_preview_sha256": preview["publication_preview_sha256"], "packet_sha256": preview["packet_sha256"],
        "proposal_sha256": preview["proposal_sha256"], "human_review_record_sha256": preview["human_review_record_sha256"],
        "knowledge_written": True, "review_basis": r["review_basis"], "human_review_required": True,
        "record": r, **FLAGS,
    }
