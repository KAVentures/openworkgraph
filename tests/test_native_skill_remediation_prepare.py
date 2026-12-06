"""Exact mixed remediation preview preparation using real temporary files."""
from copy import deepcopy
import json
from pathlib import Path

import pytest

from shared import ai_skill_project_version as version
from shared import native_skill_batch_install as batch
from shared import native_skill_local_io as io
from shared import native_skill_project_bundle as bundles
from shared import native_skill_remediation_prepare as prepare

from test_native_skill_project_bundle import original_file, package_fixture, install_fixture, repin

P = lambda c: c * 64


def operation(desired, audit_row, previous=None):
    old = previous["row"]["package_sha256"] if previous else None
    return {
        "skill_name": desired["row"]["skill_name"],
        "action": "preview_version_upgrade" if previous else "preview_missing_install",
        "desired_package_sha256": desired["row"]["package_sha256"],
        "desired_skill_sha256": audit_row["desired_skill_sha256"],
        "desired_skill_bytes": audit_row["desired_skill_bytes"],
        "decision_review_sha256": P("a"),
        "previous_package_sha256": old,
        "direct_version_review_sha256": P("b") if previous else None,
        "expected_current_skill_sha256": audit_row["current_skill_sha256"],
        "expected_current_skill_bytes": audit_row["current_skill_bytes"],
    }


def predecessor(package):
    row = package["row"]
    skill = package["material"]["manifest"]["files"][f"claude/{row['skill_name']}/SKILL.md"]
    return {
        "package_sha256": row["package_sha256"], "archive_file_sha256": row["archive_file_sha256"],
        "inspection_sha256": row["inspection_sha256"], "skill_name": row["skill_name"],
        "skill_sha256": skill["sha256"], "skill_bytes": skill["bytes"],
        "version_label": "v1", "direct_version_review_sha256": P("b"),
        "material": package["material"],
    }


def make_order(value, audit, operations, previous):
    return io.seal(prepare.ORDER, {
        "plan_sha256": P("c"), "scope_sha256": P("d"), "fleet_report_sha256": P("e"),
        "project_id": audit["project_id"], "client": audit["client"],
        "bundle_sha256": value["bundle_sha256"], "handoff_sha256": value["handoff_sha256"],
        "intake_sha256": audit["intake_sha256"], "expected_audit_sha256": audit["audit_sha256"],
        "expected_project_audit": audit, "original_project_bundle": value,
        "operations": sorted(operations, key=lambda x: x["skill_name"]),
        "previous_packages": previous,
        "selected_operation_count": len(operations), "contains_private_reviewed_instructions": True,
        "other_project_material_included": False, "full_library_included": False,
        "preparation_only": True, "project_change_performed": False, **prepare.flags(),
    }, "order_sha256")


def files_in(root):
    return {p.relative_to(root).as_posix(): p.read_bytes()
            for p in root.rglob("*") if p.is_file()}


@pytest.fixture
def scenario(tmp_path):
    old = package_fixture("invoice-review", "Draft original invoice only. Ä 😀\n")
    desired = package_fixture("invoice-review", "Draft revised invoice and escalate exceptions. Ä 😀\n")
    missing = package_fixture("customer-followup", "Draft customer follow-up.\n")
    existing = package_fixture("unchanged-skill", "Draft unrelated selected case.\n")
    value, checked, packages, args = original_file(tmp_path, packages=[desired, missing, existing])
    root = tmp_path / "project"
    root.mkdir()
    install_fixture(root, old)
    install_fixture(root, existing)
    (root / ".claude" / "settings.json").write_text("PRIVATE client settings")
    (root / "keep.txt").write_text("keep intact")
    audit = bundles.audit_project(*args, root, confirmed=True)
    by = {r["skill_name"]: r for r in audit["rows"]}
    assert by["invoice-review"]["state"] == "different_skill_bytes"
    assert by["customer-followup"]["state"] == "missing_skill"
    order = make_order(value, audit, [operation(desired, by["invoice-review"], old),
                                     operation(missing, by["customer-followup"])], [predecessor(old)])
    path = tmp_path / "order.json"
    io.write_json(path, order)
    return {
        "old": old, "desired": desired, "missing": missing, "existing": existing,
        "value": value, "checked": checked, "audit": audit, "bundle_args": args,
        "order": order, "path": path, "root": root, "destination": tmp_path / "prepared",
    }


def args_for(f, order=None):
    order = f["order"] if order is None else order
    return (f["path"], order["order_sha256"], order["plan_sha256"],
            order["bundle_sha256"], order["expected_audit_sha256"])


def run(f, order=None, confirmed=True):
    return prepare.prepare(*args_for(f, order), f["root"], f["destination"], confirmed=confirmed)


def test_exact_order_intake_and_mixed_private_preview(scenario):
    f = scenario
    before = files_in(f["root"])
    original, checked, audit, previous = prepare.checked_file(*args_for(f))
    intake = prepare.intake_document(original, checked, audit, previous)
    assert intake["missing_preview_count"] == 1
    assert intake["upgrade_preview_count"] == 1
    assert intake["exact_original_predecessor_archive_count"] == 1
    assert not intake["current_project_files_checked"]
    assert not intake["coordinator_full_private_plan_reconstructed"]
    receipt = run(f)
    assert receipt["selected_operation_count"] == 2
    assert receipt["upgrade_preview_count"] == 1
    assert receipt["missing_batch_plan_sha256"]
    assert len(receipt["stages"]) == 3
    assert receipt["exact_current_selected_file_preflight_checked"]
    assert receipt["existing_preview_functions_used"]
    assert not receipt["project_change_performed"]
    assert all(receipt[k] is False for k in prepare.FLAGS)
    folder = f["destination"]
    assert {p.name for p in folder.iterdir()} == {
        "original-project-bundle.json", "packages", "missing-batch-plan.json",
        "upgrade-invoice-review-plan.json", "preparation-receipt.json",
    }
    missing_plan = io.read_json(folder / "missing-batch-plan.json")
    upgrade = io.read_json(folder / "upgrade-invoice-review-plan.json")
    assert missing_plan["selected_package_sha256s"] == [f["missing"]["row"]["package_sha256"]]
    assert missing_plan["preflight_audit"]["audit_sha256"] == f["audit"]["audit_sha256"]
    assert upgrade["previous"]["package_sha256"] == f["old"]["row"]["package_sha256"]
    assert upgrade["following"]["package_sha256"] == f["desired"]["row"]["package_sha256"]
    assert upgrade["operation_id"] != missing_plan["operation_id"]
    assert not upgrade["project_change_performed"]
    assert files_in(f["root"]) == before
    assert not (f["root"] / ".claude/skills/customer-followup").exists()
    assert prepare.verify_preparation(*args_for(f), f["root"], folder,
                                      receipt["preparation_sha256"], confirmed=True) == receipt
    assert files_in(f["root"]) == before
    assert str(f["root"]) not in json.dumps(receipt)


def test_unselected_existing_package_is_not_staged(scenario):
    f = scenario
    receipt = run(f)
    pins = {row["package_sha256"] for row in receipt["stages"]}
    assert pins == {f[k]["row"]["package_sha256"] for k in ("old", "desired", "missing")}
    assert not (f["destination"] / "packages" / f["existing"]["row"]["package_sha256"]).exists()
    assert io.read_json(f["destination"] / "original-project-bundle.json") == f["value"]


def test_single_missing_or_upgrade_order(scenario):
    f = scenario
    original = f["order"]
    missing = [o for o in original["operations"] if o["action"] == "preview_missing_install"]
    order = make_order(f["value"], f["audit"], missing, [])
    f["path"].write_bytes(io.canonical(order))
    result = run(f, order)
    assert result["selected_operation_count"] == 1
    assert result["upgrade_preview_count"] == 0
    assert result["missing_batch_plan_sha256"]
    assert len(result["stages"]) == 1
    assert prepare.verify_preparation(*args_for(f, order), f["root"], f["destination"],
                                      result["preparation_sha256"], confirmed=True) == result
    f["destination"] = f["destination"].parent / "upgrade-only"
    upgrades = [o for o in original["operations"] if o["action"] == "preview_version_upgrade"]
    upgrade_order = make_order(f["value"], f["audit"], upgrades, original["previous_packages"])
    f["path"].write_bytes(io.canonical(upgrade_order))
    upgrade_result = run(f, upgrade_order)
    assert upgrade_result["selected_operation_count"] == 1
    assert upgrade_result["upgrade_preview_count"] == 1
    assert upgrade_result["missing_batch_plan_sha256"] is None
    assert len(upgrade_result["stages"]) == 2
    assert not (f["destination"] / "missing-batch-plan.json").exists()


@pytest.mark.parametrize("kind", ["wrong-pin", "plan", "bundle", "audit", "unconfirmed"])
def test_independent_pins_and_explicit_confirmation_required(scenario, kind):
    f = scenario
    args = list(args_for(f))
    if kind != "unconfirmed":
        index = {"wrong-pin": 1, "plan": 2, "bundle": 3, "audit": 4}[kind]
        args[index] = P("0")
    before = files_in(f["root"])
    with pytest.raises(ValueError):
        prepare.prepare(*args, f["root"], f["destination"], confirmed=kind != "unconfirmed")
    assert not f["destination"].exists()
    assert files_in(f["root"]) == before


@pytest.mark.parametrize("kind", ["extra-predecessor", "missing-predecessor", "changed-predecessor",
                                 "wrong-lineage", "reordered-operations", "duplicate-operation",
                                 "invalid-action", "authority", "privacy", "wrong-current", "bool-bytes",
                                 "wrong-project", "extra-field"])
def test_repinned_invalid_order_refused(scenario, kind):
    f = scenario
    o = f["order"]
    operations = deepcopy(o["operations"])
    previous = deepcopy(o["previous_packages"])
    if kind == "extra-predecessor":
        changes = {"previous_packages": previous + previous}
    elif kind == "missing-predecessor":
        changes = {"previous_packages": []}
    elif kind == "changed-predecessor":
        previous[0]["material"]["rendered_files"]["CHATGPT_INSTRUCTIONS.md"] += "changed"
        changes = {"previous_packages": previous}
    elif kind == "wrong-lineage":
        previous[0]["direct_version_review_sha256"] = P("0")
        changes = {"previous_packages": previous}
    elif kind == "reordered-operations":
        changes = {"operations": operations[::-1]}
    elif kind == "duplicate-operation":
        changes = {"operations": [operations[0], operations[0]]}
    elif kind == "invalid-action":
        operations[0]["action"] = "install_now"
        changes = {"operations": operations}
    elif kind == "authority":
        changes = {"deployment_verified": True}
    elif kind == "privacy":
        changes = {"full_library_included": True}
    elif kind == "wrong-current":
        operations[1]["expected_current_skill_sha256"] = P("0")
        changes = {"operations": operations}
    elif kind == "bool-bytes":
        operations[1]["expected_current_skill_bytes"] = True
        changes = {"operations": operations}
    elif kind == "wrong-project":
        changes = {"project_id": "project_other"}
    else:
        changes = {"raw_project_path": "/private/path"}
    bad = repin(o, "order_sha256", **changes)
    f["path"].write_bytes(io.canonical(bad))
    with pytest.raises(ValueError):
        run(f, bad)
    assert not f["destination"].exists()


def test_stale_selected_project_or_unselected_file_change_refused(scenario):
    f = scenario
    target = f["root"] / ".claude/skills/unchanged-skill/SKILL.md"
    original = target.read_bytes()
    target.write_bytes(b"later edit in nonoperation selected skill")
    with pytest.raises(ValueError):
        run(f)
    assert not f["destination"].exists()
    target.write_bytes(original)
    target = f["root"] / ".claude/skills/invoice-review/SKILL.md"
    target.write_bytes(b"unexpected current edit")
    with pytest.raises(ValueError):
        run(f)
    assert not f["destination"].exists()
    assert target.read_bytes() == b"unexpected current edit"


def test_existing_empty_missing_skill_directory_refused(scenario):
    f = scenario
    empty = f["root"] / ".claude/skills/customer-followup"
    empty.mkdir()
    with pytest.raises(ValueError):
        run(f)
    assert empty.is_dir()
    assert not f["destination"].exists()


def test_existing_destination_or_substituted_project_refused(scenario, tmp_path):
    f = scenario
    f["destination"].mkdir()
    (f["destination"] / "keep.txt").write_text("leave intact")
    with pytest.raises(ValueError):
        run(f)
    assert (f["destination"] / "keep.txt").read_text() == "leave intact"
    other = tmp_path / "other-project"
    other.mkdir()
    install_fixture(other, f["old"])
    install_fixture(other, f["existing"])
    with pytest.raises(ValueError):
        prepare.prepare(*args_for(f), other, tmp_path / "new-prepared", confirmed=True)
    assert not (tmp_path / "new-prepared").exists()


def test_interrupted_private_stage_never_changes_project(scenario, monkeypatch):
    f = scenario
    before = files_in(f["root"])
    original = batch.stage_package
    calls = []
    def fail_second(package, parent):
        calls.append(package.row["package_sha256"])
        if len(calls) == 2:
            raise OSError("synthetic private stage interruption")
        return original(package, parent)
    monkeypatch.setattr(batch, "stage_package", fail_second)
    with pytest.raises(OSError):
        run(f)
    assert files_in(f["root"]) == before
    assert f["destination"].is_dir()
    assert not (f["destination"] / "preparation-receipt.json").exists()


def test_verify_refuses_changed_preview_stage_and_receipt(scenario):
    f = scenario
    receipt = run(f)
    folder = f["destination"]
    original = (folder / "missing-batch-plan.json").read_bytes()
    doc = io.decode_json(original)
    doc["execution_authorized"] = 0
    (folder / "missing-batch-plan.json").write_bytes(io.canonical(doc))
    with pytest.raises(ValueError):
        prepare.verify_preparation(*args_for(f), f["root"], folder,
                                   receipt["preparation_sha256"], confirmed=True)
    (folder / "missing-batch-plan.json").write_bytes(original)
    archive = folder / "packages" / f["old"]["row"]["package_sha256"] / "archive.zip"
    old = archive.read_bytes()
    archive.write_bytes(old + b"changed")
    with pytest.raises(ValueError):
        prepare.verify_preparation(*args_for(f), f["root"], folder,
                                   receipt["preparation_sha256"], confirmed=True)
    archive.write_bytes(old)
    (folder / "unexpected.json").write_text("{}")
    with pytest.raises(ValueError):
        prepare.verify_preparation(*args_for(f), f["root"], folder,
                                   receipt["preparation_sha256"], confirmed=True)
    (folder / "unexpected.json").unlink()
    fake = repin(receipt, "preparation_sha256", execution_authorized=True)
    (folder / "preparation-receipt.json").write_bytes(io.canonical(fake))
    with pytest.raises(ValueError):
        prepare.verify_preparation(*args_for(f), f["root"], folder,
                                   fake["preparation_sha256"], confirmed=True)


def test_preparation_does_not_authorize_apply_and_later_state_invalidates_preview(scenario):
    f = scenario
    receipt = run(f)
    target = f["root"] / ".claude/skills/invoice-review/SKILL.md"
    target.write_bytes(f["desired"]["members"]["claude/invoice-review/SKILL.md"])
    with pytest.raises(ValueError):
        prepare.verify_preparation(*args_for(f), f["root"], f["destination"],
                                   receipt["preparation_sha256"], confirmed=True)
    assert not receipt["execution_authorized"]
    assert not receipt["deployment_verified"]


def test_cli_inspect_prepare_verify_without_project_mutation(scenario, capsys):
    f = scenario
    args = args_for(f)
    common = ["--order", str(args[0]), "--order-sha256", args[1], "--plan-sha256", args[2],
              "--bundle-sha256", args[3], "--audit-sha256", args[4]]
    before = files_in(f["root"])
    assert prepare.main(["inspect", *common]) == 0
    intake = json.loads(capsys.readouterr().out)
    assert intake["selected_operation_count"] == 2
    exact = [*common, "--project", str(f["root"]), "--directory", str(f["destination"]),
             "--confirm-private-preview-only"]
    assert prepare.main(["prepare", *exact]) == 0
    receipt = json.loads(capsys.readouterr().out)
    assert prepare.main(["verify-preparation", *exact, "--preparation-sha256",
                         receipt["preparation_sha256"]]) == 0
    assert json.loads(capsys.readouterr().out) == receipt
    assert files_in(f["root"]) == before
    with pytest.raises(SystemExit) as exc:
        prepare.main(["prepare", *exact])
    assert exc.value.code == 2
    assert str(f["root"]) not in capsys.readouterr().err
