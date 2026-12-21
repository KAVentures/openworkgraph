"""Minimized mixed journal export using real temporary isolated project files."""
from copy import deepcopy
import json

import pytest

from shared import native_skill_remediation_review as review
from shared import native_skill_remediation_apply as mixed
from shared import ai_skill_project_version as version
from shared import native_skill_local_io as io

from test_native_skill_remediation_prepare import scenario, files_in
from test_native_skill_remediation_apply import prepared, preview, apply, P


def export(f, plan, pin=None, confirmed=True):
    return review.export_review(*f["common"], plan, plan["plan_sha256"], f["journal"],
                                pin, confirmed=confirmed)


def test_complete_export_retains_exact_nested_json_artifacts_without_private_text(prepared):
    f = prepared
    plan = preview(f)
    receipt = apply(f, plan)
    before = files_in(f["root"])
    original_journal = files_in(f["journal"])
    original_preparation = files_in(f["destination"])
    result = export(f, plan, receipt["receipt_sha256"])
    io.verify(result, result["review_bundle_sha256"], review.FORMAT, "review_bundle_sha256")
    assert result["preparation"] == f["preparation"]
    assert result["plan"] == plan
    assert result["receipt"] == receipt
    assert result["final_audit"] == io.read_json(f["journal"] / "final-audit.json")
    assert result["inspection"]["completion_receipt_status"] == "exact_independently_pinned_receipt"
    first, second = result["steps"]
    assert first["nested_artifacts"]["kind"] == "missing_batch"
    assert first["nested_artifacts"]["receipt"] == io.read_json(
        f["journal"] / "steps/step-001/operation-journal/batch-receipt.json")
    assert first["nested_artifacts"]["staged"] == io.read_json(
        f["journal"] / "steps/step-001/operation-journal/staged-inventory.json")
    assert len(first["nested_artifacts"]["individual_receipts"]) == 1
    assert second["nested_artifacts"]["kind"] == "upgrade"
    assert set(second["nested_artifacts"]) == {"kind", "receipt"}
    assert second["step_receipt"] == io.read_json(f["journal"] / "steps/step-002/step-receipt.json")
    raw = io.canonical(result).decode("utf-8")
    for value in ("Draft original invoice", "Draft revised invoice", "Draft customer follow-up",
                  "PRIVATE client settings", str(f["root"]), str(f["destination"]), str(f["journal"])):
        assert value not in raw
    assert result["contains_private_instruction_text"] is False
    assert result["project_change_performed"] is False
    assert all(result[k] is False for k in mixed.FLAGS)
    assert files_in(f["root"]) == before
    assert files_in(f["journal"]) == original_journal
    assert files_in(f["destination"]) == original_preparation


def test_partial_export_does_not_infer_completion(prepared, monkeypatch):
    f = prepared
    plan = preview(f)

    def interrupted(*args, **kwargs):
        raise OSError("synthetic upgrade interruption")

    monkeypatch.setattr(version, "apply_upgrade", interrupted)
    with pytest.raises(OSError):
        apply(f, plan)
    result = export(f, plan)
    assert result["receipt"] is None
    assert result["final_audit"] is None
    first, second = result["steps"]
    assert first["nested_artifacts"] is not None
    assert first["step_receipt"] is not None
    assert second["before_audit"] is not None
    assert second["after_audit"] is None
    assert second["nested_artifacts"] is None
    assert second["step_receipt"] is None
    assert second["preview"]["operation"] == "upgrade"
    assert result["inspection"]["exact_retained_operation_receipt_count"] == 1
    assert result["inspection"]["exact_retained_step_receipt_count"] == 1
    assert result["inspection"]["current_exact_selected_operation_file_count"] == 1
    assert result["automatic_recovery_performed"] is False


def test_original_nested_receipt_without_outer_receipt_remains_distinct(prepared, monkeypatch):
    f = prepared
    plan = preview(f)
    original_write = io.write_json

    def fail_outer(path, doc):
        if path.name == "step-receipt.json":
            raise OSError("synthetic outer receipt interruption")
        return original_write(path, doc)

    monkeypatch.setattr(io, "write_json", fail_outer)
    with pytest.raises(OSError):
        apply(f, plan)
    result = export(f, plan)
    first, second = result["steps"]
    assert first["nested_artifacts"] is not None
    assert first["before_audit"] is not None
    assert first["after_audit"] is not None
    assert first["step_receipt"] is None
    assert second["before_audit"] is None
    assert result["inspection"]["exact_retained_operation_receipt_count"] == 1
    assert result["inspection"]["exact_retained_step_receipt_count"] == 0
    assert result["receipt"] is None


def test_historical_receipt_remains_separate_from_current_drift(prepared):
    f = prepared
    plan = preview(f)
    receipt = apply(f, plan)
    target = f["root"] / ".claude/skills/invoice-review/SKILL.md"
    target.write_bytes(b"later local file edit")
    result = export(f, plan, receipt["receipt_sha256"])
    assert result["receipt"] == receipt
    assert result["inspection"]["current_exact_selected_operation_file_count"] == 1
    assert result["inspection"]["current_complete_selected_state_matches_expected_final"] is False
    assert result["inspection"]["completion_receipt_status"] == "exact_independently_pinned_receipt"
    assert b"later local file edit" not in io.canonical(result)
    assert target.read_bytes() == b"later local file edit"


def test_invalid_original_step_receipt_omitted_without_fabrication(prepared):
    f = prepared
    plan = preview(f)
    receipt = apply(f, plan)
    file = f["journal"] / "steps/step-002/step-receipt.json"
    changed = io.read_json(file)
    changed["execution_authorized"] = True
    file.write_bytes(io.canonical(changed))
    result = export(f, plan)
    assert result["inspection"]["completion_receipt_status"] == "invalid"
    assert result["steps"][1]["nested_artifacts"] is not None
    assert result["steps"][1]["step_receipt"] is None
    assert result["receipt"] is None
    with pytest.raises(ValueError):
        export(f, plan, receipt["receipt_sha256"])


def test_confirmation_and_independent_final_pin_required_when_supplied(prepared):
    f = prepared
    plan = preview(f)
    receipt = apply(f, plan)
    with pytest.raises(ValueError):
        export(f, plan, confirmed=False)
    with pytest.raises(ValueError):
        export(f, plan, P("0"))
    result = export(f, plan)
    assert result["receipt"] == receipt
    assert result["inspection"]["completion_receipt_status"] == "present_without_independent_pin"


def test_current_audit_changed_during_export_refused(prepared, monkeypatch):
    f = prepared
    plan = preview(f)
    receipt = apply(f, plan)
    original = review.collect_step
    target = f["root"] / ".claude/skills/unchanged-skill/SKILL.md"

    def change_after_collection(*args, **kwargs):
        value = original(*args, **kwargs)
        target.write_bytes(b"simulated noncooperating writer")
        return value

    monkeypatch.setattr(review, "collect_step", change_after_collection)
    with pytest.raises(ValueError):
        export(f, plan, receipt["receipt_sha256"])
    assert target.read_bytes() == b"simulated noncooperating writer"


def test_cli_returns_exact_minimized_bundle(prepared, capsys):
    f = prepared
    plan = preview(f)
    receipt = apply(f, plan)
    a = f["common"]
    path = f["destination"].parent / "mixed-plan.json"
    io.write_json(path, plan)
    args = ["--order", str(a[0]), "--order-sha256", a[1], "--coordinator-plan-sha256", a[2],
            "--bundle-sha256", a[3], "--audit-sha256", a[4], "--project", str(a[5]),
            "--directory", str(a[6]), "--preparation-sha256", a[7], "--plan", str(path),
            "--plan-sha256", plan["plan_sha256"], "--journal", str(f["journal"]),
            "--receipt-sha256", receipt["receipt_sha256"], "--confirm-sensitive-review-export"]
    assert review.main(args) == 0
    result = json.loads(capsys.readouterr().out)
    io.verify(result, result["review_bundle_sha256"], review.FORMAT, "review_bundle_sha256")
    assert result["receipt"] == receipt
