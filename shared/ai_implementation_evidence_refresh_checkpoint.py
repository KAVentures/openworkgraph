"""Private exact fresh-evidence revision session checkpoint.

This is a portable local file, not a stored session, access grant, approval,
or replacement for current structural review. Recompute all retained stages
against the existing packet, handoff and evidence-refresh producers before
returning a checkpoint or restoring its inputs.
"""
from __future__ import annotations

from . import ai_implementation_review as contract
from . import ai_implementation_packet as packets
from . import ai_opportunity_handoff as handoff
from . import ai_implementation_evidence_refresh as refresh

FORMAT = "openworkgraph.ai-implementation-evidence-refresh-private-checkpoint.v1"
MAX_BYTES = 6 * 1024 * 1024
MAX_REQUEST = 8 * 1024 * 1024
INPUT_FIELDS = {
    "original_sources", "original_max_bytes", "original_packet_sha256", "original_proposal_json",
    "original_title", "original_description", "original_preview_sha256", "original_proposal_sha256",
    "fresh_sources", "fresh_max_bytes", "fresh_packet_sha256", "comparison_sha256",
    "authoring", "revision",
}
AUTHOR_FIELDS = {"include_original_evidence", "authoring_sha256"}
REVISION_FIELDS = {"revised_proposal_json", "revision_sha256", "fresh_proposal_sha256", "fresh_structural_preview_sha256"}
PRIVATE_FLAGS = {
    "contains_original_private_evidence": True,
    "contains_fresh_private_evidence": True,
    "contains_original_proposal": True,
    "contains_credentials": False,  # This is not a credential field inventory; see guidance.
    "credentials_scanned_or_redacted": False,
    "external_sharing_authorized": False,
    "external_model_invoked": False,
    "portfolio_written": False,
    "approval_restored": False,
    "execution_authorized": False,
    "source_authenticity_verified": False,
    "semantic_correctness_verified": False,
    "original_ordinary_review_required_on_restore": True,
    "fresh_ordinary_review_required_before_candidate_use": True,
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def exact(value, fields, label):
    require(isinstance(value, dict) and set(value) == fields, f"Exact {label} fields required")


def raw_document(value, maximum, label):
    require(isinstance(value, str) and 0 < len(value.encode("utf-8")) <= maximum, f"Invalid {label} JSON bytes")
    return value


def sources(value, label):
    require(isinstance(value, list) and 1 <= len(value) <= contract.MAX_BUNDLES, f"Invalid bounded {label} source inventory")
    for x in value:
        raw_document(x, refresh.MAX_INPUT_BYTES, label)
    return value


def decode(raw):
    # Use the same strict duplicate-key parser and finite-value canonicalization
    # as the dashboard's original local JSON producers.
    import json
    value = json.loads(raw, object_pairs_hook=contract._unique_object)
    contract._json(value)
    return value


def check_inputs(value):
    exact(value, INPUT_FIELDS, "private refresh checkpoint input")
    sources(value["original_sources"], "original")
    sources(value["fresh_sources"], "fresh")
    for key in ("original_packet_sha256", "original_preview_sha256", "original_proposal_sha256",
                "fresh_packet_sha256", "comparison_sha256"):
        refresh.pins(value[key], key)
    for key in ("original_max_bytes", "fresh_max_bytes"):
        require(type(value[key]) is int and value[key] in refresh.BUDGETS, "Unsupported exact packet budget")
    raw_document(value["original_proposal_json"], refresh.MAX_PROPOSAL_BYTES, "original proposal")
    handoff.human_text(value["original_title"], 200, True)
    handoff.human_text(value["original_description"], 2000)
    a, r = value["authoring"], value["revision"]
    if a is not None:
        exact(a, AUTHOR_FIELDS, "retained authoring")
        require(type(a["include_original_evidence"]) is bool, "Explicit original evidence scope required")
        refresh.pins(a["authoring_sha256"], "retained authoring digest")
    if r is not None:
        require(a is not None, "A retained candidate requires its original authoring basis")
        exact(r, REVISION_FIELDS, "retained candidate")
        raw_document(r["revised_proposal_json"], refresh.MAX_PROPOSAL_BYTES, "returned proposal")
        for key in ("revision_sha256", "fresh_proposal_sha256", "fresh_structural_preview_sha256"):
            refresh.pins(r[key], key)
    require(len(contract._json(value)) <= MAX_BYTES, "Private checkpoint exceeds 6 MiB; retain narrower original inputs")
    return value


def replay(value):
    """Return original exact structural preview and every retained fresh stage.

    No checkpoint declaration can skip recomputation, and absent stages are
    never inferred from a downstream digest. Original raw files are retained
    separately from canonical server outputs.
    """
    check_inputs(value)
    old = [decode(s) for s in value["original_sources"]]
    new = [decode(s) for s in value["fresh_sources"]]
    proposal = decode(value["original_proposal_json"])
    old_packet = packets.preview(old, value["original_max_bytes"])
    require(old_packet["packet_sha256"] == value["original_packet_sha256"], "Original packet changed")
    old_preview = handoff.prepare({
        "sources": old, "proposal": proposal, "title": value["original_title"],
        "description": value["original_description"],
    })
    require(old_preview["preview_sha256"] == value["original_preview_sha256"] and
            old_preview["lineage"]["proposal_sha256"] == value["original_proposal_sha256"],
            "Original ordinary structural review changed")
    new_packet = packets.preview(new, value["fresh_max_bytes"])
    require(new_packet["packet_sha256"] == value["fresh_packet_sha256"], "Fresh packet changed")
    args = old, proposal, new
    kwargs = {k: value[k] for k in ("original_packet_sha256", "original_proposal_sha256", "fresh_packet_sha256", "fresh_max_bytes")}
    kwargs["confirmed"] = True
    comparison = refresh.check_comparison(*args, expected_comparison_sha256=value["comparison_sha256"], **kwargs)
    authored = None
    reviewed = None
    fresh_preview = None
    if value["authoring"] is not None:
        a = value["authoring"]
        authored = refresh.authoring(*args, expected_comparison_sha256=value["comparison_sha256"],
                                     include_original_evidence=a["include_original_evidence"], **kwargs)
        require(authored["authoring_sha256"] == a["authoring_sha256"], "Original authoring handoff changed")
        if value["revision"] is not None:
            r = value["revision"]
            reviewed, fresh_preview = refresh.review_revision(
                *args, decode(r["revised_proposal_json"]), expected_comparison_sha256=value["comparison_sha256"],
                expected_authoring_sha256=a["authoring_sha256"], include_original_evidence=a["include_original_evidence"], **kwargs
            )
            require(reviewed["revision_sha256"] == r["revision_sha256"] and
                    reviewed["fresh_proposal_sha256"] == r["fresh_proposal_sha256"] and
                    reviewed["fresh_structural_preview_sha256"] == r["fresh_structural_preview_sha256"],
                    "Original returned candidate structural review changed")
    return {
        "original_packet_preview": old_packet, "original_structural_preview": old_preview,
        "fresh_packet_preview": new_packet,
        "comparison": comparison,
        "authoring": authored, "revision": reviewed, "fresh_structural_preview": fresh_preview,
    }


def create(value, *, confirmed):
    require(confirmed is True, "Explicit private checkpoint preparation required")
    result = replay(value)
    body = {
        "format": FORMAT, "inputs": value,
        "retained_stage": "reviewed_revision" if result["revision"] is not None else "authoring" if result["authoring"] is not None else "comparison",
        # No credentials are requested or structurally added. Captured raw
        # evidence and proposal text could still contain sensitive strings.
        **{k: v for k, v in PRIVATE_FLAGS.items() if k != "contains_credentials"},
        "credential_fields_added": False,
        "contains_returned_proposal": result["revision"] is not None,
        "original_raw_source_texts_preserved": True,
        "fresh_raw_source_texts_preserved": True,
        "local_private_retention_required": True,
    }
    doc = {**body, "checkpoint_sha256": contract._digest(body)}
    raw = contract._json(doc).decode("utf-8")
    require(len(raw.encode("utf-8")) <= MAX_BYTES, "Private checkpoint exceeds 6 MiB")
    # Account for the nested JSON string that will be sent during restore.
    require(len(contract._json({"checkpoint_json": raw, "expected_checkpoint_sha256": doc["checkpoint_sha256"], "confirmed": True})) <= MAX_REQUEST,
            "Checkpoint restore request would exceed local dashboard budget")
    return doc, result


def restore(raw, expected, *, confirmed):
    require(confirmed is True, "Explicit replacement of private revision inputs required")
    refresh.pins(expected, "independently retained checkpoint digest")
    raw_document(raw, MAX_BYTES, "private checkpoint")
    value = decode(raw)
    require(isinstance(value, dict) and value.get("format") == FORMAT and value.get("checkpoint_sha256") == expected,
            "Wrong original checkpoint or retained digest")
    body = {k: v for k, v in value.items() if k != "checkpoint_sha256"}
    require(contract._digest(body) == expected, "Checkpoint changed after pinning")
    rebuilt, result = create(value["inputs"], confirmed=True)
    require(contract._json(value) == contract._json(rebuilt), "Checkpoint differs from the original exact inputs or current review contract")
    return rebuilt, result
