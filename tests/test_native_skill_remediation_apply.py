"""Ordered mixed remediation using actual temporary isolated project files."""
from copy import deepcopy
import json
from pathlib import Path

import pytest

from shared import native_skill_remediation_apply as mixed
from shared import native_skill_remediation_prepare as prep
from shared import native_skill_batch_install as batch
from shared import ai_skill_project_version as version
from shared import native_skill_local_io as io
from shared import native_skill_project_bundle as bundles

from test_native_skill_remediation_prepare import scenario, args_for, run, files_in, make_order
from test_native_skill_project_bundle import repin

OP = "a" * 32
P = lambda c: c * 64
CONFIRM = dict(confirmed=True, client_stopped=True, confirm_change=True)


@pytest.fixture
def prepared(scenario):
    f = scenario
    f["preparation"] = run(f)
    f["journal"] = f["destination"].parent / "mixed-journal"
    f["common"] = (*args_for(f), f["root"], f["destination"], f["preparation"]["preparation_sha256"])
    return f


def preview(f, op=OP):
    return mixed.preview(*f["common"], op, confirmed=True)


def apply(f, plan, **overrides):
    return mixed.apply(*f["common"], plan, plan["plan_sha256"], f["journal"], **(CONFIRM | overrides))


def inspect(f, plan, pin=None):
    return mixed.inspect_journal(*f["common"], plan, plan["plan_sha256"], f["journal"], pin,
                                 confirmed=True)


def test_preview_preserves_files_and_binds_expected_audit_chain(prepared):
    f = prepared
    before = files_in(f["root"])
    original_preparation = files_in(f["destination"])
    plan = preview(f)
    assert plan["step_count"] == 2
    assert plan["selected_operation_count"] == 2
    assert plan["other_selected_package_count"] == 1
    assert [s["kind"] for s in plan["steps"]] == ["missing_batch", "upgrade"]
    first, second = plan["steps"]
    assert first["expected_before_audit_sha256"] == f["audit"]["audit_sha256"]
    assert first["expected_after_audit_sha256"] == second["expected_before_audit_sha256"]
    assert plan["expected_final_audit_sha256"] == second["expected_after_audit_sha256"]
    assert first["operations"][0]["skill_name"] == "customer-followup"
    assert second["operations"][0]["skill_name"] == "invoice-review"
    assert first["preview_sha256"] == f["preparation"]["missing_batch_plan_sha256"]
    assert second["preview_sha256"] == next(r["preview_sha256"] for r in f["preparation"]["operations"]
                                            if r["action"] == "preview_version_upgrade")
    assert plan["project_change_performed"] is False
    assert all(plan[k] is False for k in mixed.FLAGS)
    assert files_in(f["root"]) == before
    assert files_in(f["destination"]) == original_preparation
    assert not f["journal"].exists()
    assert preview(f) == plan


def test_apply_exact_mixed_change_and_independent_historical_inspection(prepared):
    f = prepared
    before = files_in(f["root"])
    original_preparation = files_in(f["destination"])
    plan = preview(f)
    result = apply(f, plan)
    assert result["changed_skill_count"] == 2
    assert result["installed_missing_count"] == result["upgraded_skill_count"] == 1
    assert result["completed_step_count"] == 2
    assert result["other_selected_file_states_unchanged"]
    assert all(result[k] is False for k in mixed.FLAGS)
    after = files_in(f["root"])
    old_target = ".claude/skills/invoice-review/SKILL.md"
    missing_target = ".claude/skills/customer-followup/SKILL.md"
    assert after[old_target] == f["desired"]["members"]["claude/invoice-review/SKILL.md"]
    assert after[missing_target] == f["missing"]["members"]["claude/customer-followup/SKILL.md"]
    assert {k: v for k, v in after.items() if k not in (old_target, missing_target)} == {
        k: v for k, v in before.items() if k != old_target}
    assert files_in(f["destination"]) == original_preparation
    assert not (f["root"] / mixed.LOCK).exists()
    assert not (f["root"] / batch.ROOT_LOCK).exists()
    assert not (f["root"] / ".claude/skills/.owg-native-version-lock").exists()
    journal = f["journal"]
    assert {p.name for p in journal.iterdir()} == mixed.JOURNAL_FIELDS
    assert (journal / "steps/step-002/operation-journal/previous-skill.md").read_bytes() == before[old_target]
    # Historical prepared previews remain reconstructible after applying.
    ctx = mixed.read_prepared(*f["common"])
    assert mixed.plan_document(ctx, OP) == plan
    report = inspect(f, plan, result["receipt_sha256"])
    assert report["completion_receipt_status"] == "exact_independently_pinned_receipt"
    assert report["exact_retained_step_receipt_count"] == 2
    assert report["exact_retained_operation_receipt_count"] == 2
    assert report["current_exact_selected_operation_file_count"] == 2
    assert report["current_complete_selected_state_matches_expected_final"]
    assert report["project_change_performed"] is False
    assert str(f["root"]) not in json.dumps(report)
    assert "PRIVATE client settings" not in json.dumps(report)
    assert inspect(f, plan)["completion_receipt_status"] == "present_without_independent_pin"
    with pytest.raises(ValueError):
        inspect(f, plan, P("0"))
    with pytest.raises(ValueError):
        apply(f, plan)


@pytest.mark.parametrize("confirmation", ["confirmed", "client_stopped", "confirm_change"])
def test_apply_requires_all_explicit_confirmations(prepared, confirmation):
    f = prepared
    plan = preview(f)
    before = files_in(f["root"])
    with pytest.raises(ValueError):
        apply(f, plan, **{confirmation: False})
    assert files_in(f["root"]) == before
    assert not f["journal"].exists()


@pytest.mark.parametrize("kind", ["changed-unselected", "changed-upgrade", "empty-missing-directory",
                                  "changed-prepared-preview", "changed-preparation-receipt", "extra-stage"])
def test_stale_or_tampered_preflight_refused_before_skill_writes(prepared, kind):
    f = prepared
    plan = preview(f)
    root, folder = f["root"], f["destination"]
    if kind == "changed-unselected":
        (root / ".claude/skills/unchanged-skill/SKILL.md").write_bytes(b"later edit")
    elif kind == "changed-upgrade":
        (root / ".claude/skills/invoice-review/SKILL.md").write_bytes(b"later edit")
    elif kind == "empty-missing-directory":
        (root / ".claude/skills/customer-followup").mkdir()
    elif kind == "changed-prepared-preview":
        path = folder / "upgrade-invoice-review-plan.json"
        value = io.read_json(path)
        path.write_bytes(io.canonical(repin(value, "plan_sha256", execution_authorized=True)))
    elif kind == "changed-preparation-receipt":
        path = folder / "preparation-receipt.json"
        value = io.read_json(path)
        path.write_bytes(io.canonical(repin(value, "preparation_sha256", project_change_performed=True)))
    else:
        (folder / "packages" / "extra").mkdir()
    before = files_in(root)
    with pytest.raises(ValueError):
        apply(f, plan)
    assert not f["journal"].exists()
    assert files_in(root) == before


@pytest.mark.parametrize("kind", ["reorder", "skip", "audit", "target", "authority", "extra", "bool-count"])
def test_repinned_modified_plan_is_not_accepted(prepared, kind):
    f = prepared
    plan = preview(f)
    steps = deepcopy(plan["steps"])
    if kind == "reorder":
        updates = {"steps": steps[::-1]}
    elif kind == "skip":
        updates = {"steps": steps[1:]}
    elif kind == "audit":
        steps[0]["expected_after_audit_sha256"] = P("0")
        updates = {"steps": steps}
    elif kind == "target":
        steps[0]["step_directory"] = "../outside"
        updates = {"steps": steps}
    elif kind == "authority":
        updates = {"execution_authorized": True}
    elif kind == "extra":
        updates = {"untrusted_command": "never execute"}
    else:
        updates = {"step_count": True}
    forged = repin(plan, "plan_sha256", **updates)
    before = files_in(f["root"])
    with pytest.raises(ValueError):
        apply(f, forged)
    assert files_in(f["root"]) == before
    assert not f["journal"].exists()


def test_fresh_mixed_operation_id_and_separate_paths_required(prepared):
    f = prepared
    with pytest.raises(ValueError):
        preview(f, f["preparation"]["operations"][0]["operation_id"])
    with pytest.raises(ValueError):
        preview(f, "../not-opaque")
    plan = preview(f)
    for path in (f["root"] / "journal", f["destination"] / "journal", f["destination"]):
        with pytest.raises(ValueError):
            mixed.apply(*f["common"], plan, plan["plan_sha256"], path, **CONFIRM)
    assert not f["journal"].exists()


def test_existing_lock_and_journal_never_removed(prepared):
    f = prepared
    plan = preview(f)
    lock = f["root"] / mixed.LOCK
    lock.mkdir()
    with pytest.raises(ValueError):
        apply(f, plan)
    assert lock.is_dir()
    assert not f["journal"].exists()
    lock.rmdir()
    f["journal"].mkdir()
    keep = f["journal"] / "keep.txt"
    keep.write_text("unchanged")
    with pytest.raises(ValueError):
        apply(f, plan)
    assert keep.read_text() == "unchanged"


def test_interrupted_upgrade_retains_completed_missing_batch(prepared, monkeypatch):
    f = prepared
    plan = preview(f)
    original_upgrade = (f["root"] / ".claude/skills/invoice-review/SKILL.md").read_bytes()

    def fail(*args, **kwargs):
        raise OSError("synthetic upgrade interruption")

    monkeypatch.setattr(version, "apply_upgrade", fail)
    with pytest.raises(OSError):
        apply(f, plan)
    report = inspect(f, plan)
    assert report["completion_receipt_status"] == "missing"
    assert report["exact_retained_step_receipt_count"] == 1
    assert report["exact_retained_operation_receipt_count"] == 1
    assert report["current_exact_selected_operation_file_count"] == 1
    assert report["steps"][0]["step_receipt_status"] == "exact"
    assert report["steps"][1]["before_audit_status"] == "exact"
    assert report["steps"][1]["operation_journal_status"] == "missing"
    assert report["steps"][1]["step_receipt_status"] == "missing"
    assert (f["root"] / ".claude/skills/invoice-review/SKILL.md").read_bytes() == original_upgrade
    assert report["automatic_recovery_performed"] is False
    with pytest.raises(ValueError):
        apply(f, plan)


def test_interrupted_after_nested_receipt_before_outer_receipt(prepared, monkeypatch):
    f = prepared
    plan = preview(f)
    original_write = io.write_json

    def fail_outer(path, doc):
        if Path(path).name == "step-receipt.json":
            raise OSError("synthetic outer receipt interruption")
        return original_write(path, doc)

    monkeypatch.setattr(io, "write_json", fail_outer)
    with pytest.raises(OSError):
        apply(f, plan)
    report = inspect(f, plan)
    assert report["completion_receipt_status"] == "missing"
    assert report["exact_retained_operation_receipt_count"] == 1
    assert report["exact_retained_step_receipt_count"] == 0
    assert report["current_exact_selected_operation_file_count"] == 1
    assert report["steps"][0]["operation_journal_status"] == "exact_retained_receipt"
    assert report["steps"][0]["after_audit_status"] == "exact"
    assert report["steps"][0]["step_receipt_status"] == "missing"


def test_noncooperating_writer_stops_next_step_without_automatic_recovery(prepared, monkeypatch):
    f = prepared
    plan = preview(f)
    original_apply = mixed.apply_inner

    def drift(ctx, step, journal):
        receipt = original_apply(ctx, step, journal)
        if step["kind"] == "missing_batch":
            (ctx.root / ".claude/skills/unchanged-skill/SKILL.md").write_bytes(b"other writer")
        return receipt

    monkeypatch.setattr(mixed, "apply_inner", drift)
    with pytest.raises(ValueError):
        apply(f, plan)
    report = inspect(f, plan)
    assert report["completion_receipt_status"] == "missing"
    assert report["exact_retained_operation_receipt_count"] == 1
    assert report["exact_retained_step_receipt_count"] == 0
    assert report["steps"][1]["operation_journal_status"] == "missing"
    assert report["current_complete_selected_state_matches_expected_final"] is False
    assert (f["root"] / ".claude/skills/unchanged-skill/SKILL.md").read_bytes() == b"other writer"


def test_historical_completion_remains_distinct_from_current_file_drift(prepared):
    f = prepared
    plan = preview(f)
    receipt = apply(f, plan)
    target = f["root"] / ".claude/skills/invoice-review/SKILL.md"
    target.write_bytes(b"later manually edited")
    report = inspect(f, plan, receipt["receipt_sha256"])
    assert report["completion_receipt_status"] == "exact_independently_pinned_receipt"
    assert report["exact_retained_step_receipt_count"] == 2
    assert report["current_exact_selected_operation_file_count"] == 1
    assert report["current_complete_selected_state_matches_expected_final"] is False
    assert target.read_bytes() == b"later manually edited"


@pytest.mark.parametrize("relative", ["steps/step-001/step-receipt.json",
                                      "steps/step-002/operation-journal/receipt.json",
                                      "steps/step-002/after-audit.json", "receipt.json"])
def test_tampered_journal_document_refuses_exact_completion(prepared, relative):
    f = prepared
    plan = preview(f)
    receipt = apply(f, plan)
    target = f["journal"] / relative
    original = target.read_bytes()
    value = io.decode_json(original)
    # Strict canonical comparison avoids Python's bool/int equality trap.
    value["execution_authorized"] = 0
    target.write_bytes(io.canonical(value))
    report = inspect(f, plan)
    assert report["completion_receipt_status"] == "invalid"
    with pytest.raises(ValueError):
        inspect(f, plan, receipt["receipt_sha256"])
    target.write_bytes(original)
    assert inspect(f, plan, receipt["receipt_sha256"])["completion_receipt_status"] == "exact_independently_pinned_receipt"


def test_unexpected_journal_inventory_refused(prepared):
    f = prepared
    plan = preview(f)
    receipt = apply(f, plan)
    path = f["journal"] / "unexpected.txt"
    path.write_text("do not remove")
    with pytest.raises(ValueError):
        inspect(f, plan)
    assert path.read_text() == "do not remove"


@pytest.mark.parametrize("action", ["preview_missing_install", "preview_version_upgrade"])
def test_single_kind_orders_use_existing_primitives(scenario, action):
    f = scenario
    original = f["order"]
    selected = [o for o in original["operations"] if o["action"] == action]
    previous = original["previous_packages"] if action == "preview_version_upgrade" else []
    order = make_order(f["value"], f["audit"], selected, previous)
    f["order"] = order
    f["path"].write_bytes(io.canonical(order))
    f["preparation"] = run(f)
    f["journal"] = f["destination"].parent / "mixed-journal"
    f["common"] = (*args_for(f), f["root"], f["destination"], f["preparation"]["preparation_sha256"])
    plan = preview(f)
    assert plan["step_count"] == 1
    receipt = apply(f, plan)
    assert receipt["changed_skill_count"] == 1
    assert receipt["installed_missing_count"] == int(action == "preview_missing_install")
    assert receipt["upgraded_skill_count"] == int(action == "preview_version_upgrade")
    assert inspect(f, plan, receipt["receipt_sha256"])["current_complete_selected_state_matches_expected_final"]


def test_cli_preview_apply_inspect_exact_artifacts(prepared, capsys):
    f = prepared
    a = f["common"]
    common = ["--order", str(a[0]), "--order-sha256", a[1], "--coordinator-plan-sha256", a[2],
              "--bundle-sha256", a[3], "--audit-sha256", a[4], "--project", str(a[5]),
              "--directory", str(a[6]), "--preparation-sha256", a[7], "--confirm-isolated-project"]
    assert mixed.main(["preview", *common, "--operation-id", OP]) == 0
    plan = json.loads(capsys.readouterr().out)
    path = f["destination"].parent / "mixed-plan.json"
    io.write_json(path, plan)
    exact = [*common, "--plan", str(path), "--plan-sha256", plan["plan_sha256"], "--journal", str(f["journal"])]
    assert mixed.main(["apply", *exact, "--confirm-client-stopped", "--confirm-exact-change"]) == 0
    receipt = json.loads(capsys.readouterr().out)
    assert receipt["changed_skill_count"] == 2
    assert mixed.main(["inspect-journal", *exact, "--receipt-sha256", receipt["receipt_sha256"]]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["completion_receipt_status"] == "exact_independently_pinned_receipt"
    with pytest.raises(SystemExit) as exc:
        mixed.main(["apply", *exact, "--confirm-client-stopped", "--confirm-exact-change"])
    assert exc.value.code == 2
    assert "Some selected file changes may already have occurred" in capsys.readouterr().err
