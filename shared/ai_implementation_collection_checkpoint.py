"""Private portable checkpoint for a deliberately selected evidence collection.

The checkpoint contains original local evidence response text and read failure
declarations. It is not an external AI handoff or a server-side saved session.
Every retained stage is replayed from the exact original documents before
creation or restoration. No live evidence read, model call, approval, final
selection or authorization is restored by this artifact.
"""
from __future__ import annotations

from . import ai_implementation_evidence_collection as collection
from . import ai_implementation_review as contract

FORMAT = "openworkgraph.implementation-evidence-collection-private-checkpoint.v1"
MAX_BYTES = 6 * 1024 * 1024
MAX_REQUEST = 8 * 1024 * 1024
INPUT_FIELDS = {"plan_json", "plan_sha256", "reads", "report_sha256", "selection"}
SELECTION_FIELDS = {"spec", "selection_sha256", "packet_sha256"}
FLAGS = {
    "contains_private_original_evidence": True,
    "contains_private_declared_notes": True,
    "original_raw_source_texts_preserved": True,
    "failure_dispositions_preserved": True,
    "credential_fields_added": False,
    "credentials_scanned_or_redacted": False,
    "external_sharing_authorized": False,
    "execution_authorized": False,
    "external_model_invoked": False,
    "approval_restored": False,
    "final_editor_selection_restored": False,
    "portfolio_written": False,
    "knowledge_written": False,
    "source_authenticity_verified": False,
    "representative_sample_verified": False,
    "fresh_live_read_performed": False,
    "local_private_retention_required": True,
}


def decode(raw):
    import json
    value = json.loads(raw, object_pairs_hook=contract._unique_object)
    contract._json(value)
    return value


def text_document(value, maximum, label):
    collection.require(isinstance(value, str) and 0 < len(value.encode("utf-8")) <= maximum,
                       f"Invalid {label} document bytes")
    return decode(value)


def replay(inputs):
    collection.exact(inputs, INPUT_FIELDS, "private collection checkpoint inputs")
    p = collection.require_plan(text_document(inputs["plan_json"], collection.MAX_REPORT, "original plan"),
                                inputs["plan_sha256"])
    # All disposition rows must be valid even when no inspection stage has
    # been retained. Never infer a missing read or normalize original text.
    collection.inspect_reads(p, inputs["reads"])
    report = None
    receipt = None
    packet = None
    if inputs["report_sha256"] is not None:
        collection.pin(inputs["report_sha256"])
        report = collection.report(p, inputs["plan_sha256"], inputs["reads"])
        collection.require(report["report_sha256"] == inputs["report_sha256"], "Original collection inspection changed")
    if inputs["selection"] is not None:
        collection.require(report is not None, "A retained selection requires its exact inspection")
        s = inputs["selection"]
        collection.exact(s, SELECTION_FIELDS, "retained collection selection")
        collection.pin(s["selection_sha256"])
        collection.pin(s["packet_sha256"])
        receipt, packet = collection.prepare(p, p["plan_sha256"], inputs["reads"], report["report_sha256"], s["spec"], True)
        collection.require(receipt["selection_sha256"] == s["selection_sha256"] and packet["packet_sha256"] == s["packet_sha256"],
                           "Original collection selection or packet changed")
    return {"plan": p, "report": report, "receipt": receipt, "packet_preview": packet}


def create(inputs, *, confirmed):
    collection.require(confirmed is True, "Explicit private checkpoint preparation required")
    result = replay(inputs)
    stage = "selected_packet" if result["receipt"] is not None else "inspected" if result["report"] is not None else "collection"
    body = {"format": FORMAT, "inputs": inputs, "retained_stage": stage, **FLAGS}
    doc = {**body, "checkpoint_sha256": contract._digest(body)}
    raw = contract._json(doc).decode("utf-8")
    collection.require(len(raw.encode("utf-8")) <= MAX_BYTES, "Private collection checkpoint exceeds 6 MiB")
    collection.require(len(contract._json({"checkpoint_json": raw, "expected_checkpoint_sha256": doc["checkpoint_sha256"],
                                           "confirmed": True})) <= MAX_REQUEST,
                       "Private checkpoint would exceed the local restore request budget")
    return doc, result


def restore(raw, expected, *, confirmed):
    collection.require(confirmed is True, "Explicit private checkpoint replacement required")
    collection.pin(expected)
    value = text_document(raw, MAX_BYTES, "private collection checkpoint")
    collection.require(isinstance(value, dict) and value.get("format") == FORMAT and value.get("checkpoint_sha256") == expected,
                       "Wrong original checkpoint or retained digest")
    collection.require(contract._digest({k: v for k, v in value.items() if k != "checkpoint_sha256"}) == expected,
                       "Private collection checkpoint changed")
    rebuilt, result = create(value["inputs"], confirmed=True)
    collection.require(contract._json(rebuilt) == contract._json(value), "Private checkpoint differs from exact original collection inputs")
    return rebuilt, result
