"""Reviewed installation of missing skills from one selected native project bundle.

The existing exact archive intake and individual Claude Code installer are
reused. The plan selects only absent skill directories in one explicitly
declared stopped, isolated project. Existing or changed skills are never
overwritten, repaired or removed. Each selected archive is fully staged in a
private new journal before any project skill write. An interrupted operation
is inspected, never automatically resumed or rolled back.

No client is launched; no external tool, credential, permission or business
system is changed. The cooperative lock cannot prevent non-cooperating writers.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import re
from uuid import uuid4

from . import native_skill_local_io as io
from . import ai_skill_archive_intake as zip_intake
from . import ai_skill_project_install as individual
from . import native_skill_project_bundle as bundles

PLAN = "openworkgraph.native-skill-batch-install-plan.v1"
STAGED = "openworkgraph.native-skill-batch-staged-inventory.v1"
COMPLETE = "openworkgraph.native-skill-batch-install-receipt.v1"
INSPECTION = "openworkgraph.native-skill-batch-install-journal-inspection.v1"
OPERATION_ID = re.compile(r"[a-f0-9]{32}\Z")
ROOT_LOCK = ".owg-native-batch-install-lock"
MAX_OPERATIONS = bundles.MAX_PACKAGES
AUTHORITY = (
    "project_isolation_verified", "client_stopped_verified",
    "client_permissions_verified", "client_discovery_verified",
    "skill_invocation_verified", "actual_installed_version_verified",
    "business_outcome_verified", "deployment_verified",
    "execution_authorized", "external_sharing_authorized",
)
PLAN_FIELDS = {
    "format", "bundle_sha256", "handoff_sha256", "intake_sha256",
    "project_id", "client", "operation_id", "project_binding_sha256",
    "preflight_audit", "candidate_package_sha256s", "selection_mode",
    "selected_package_sha256s", "operations", "other_selected_package_count",
    "project_change_performed", *AUTHORITY, "plan_sha256",
}
JOURNAL_TOP = {"plan.json", "staged", "receipts", "staged-inventory.json",
               "post-audit.json", "batch-receipt.json"}


def flags():
    return dict.fromkeys(AUTHORITY, False)


def same_document(a, b):
    # Python equality treats False and 0 as equal. Exact retained JSON
    # receipts must preserve the original boolean and integer types.
    return io.canonical(a) == io.canonical(b)


def operation_id(value):
    io.require(isinstance(value, str) and OPERATION_ID.fullmatch(value),
               "Use a fresh opaque 32-hex operation ID")
    return value


def new_operation_id():
    return uuid4().hex


def by_pin(checked):
    return {p.row["package_sha256"]: p for p in checked.packages}


def canonical_pins(values, allowed, label, *, allow_empty=False):
    io.require(isinstance(values, list) and (allow_empty or values)
               and len(values) <= MAX_OPERATIONS, "Invalid " + label + " population")
    for value in values:
        io.pin(value, label)
    io.require(len(set(values)) == len(values) and set(values) <= set(allowed),
               "Unknown or duplicate " + label)
    return sorted(values)


def verify_audit(checked, audit, expected, root):
    """Validate a retained point-in-time audit as data, not current observation."""
    io.verify(audit, expected, bundles.AUDIT, "audit_sha256")
    io.exact(audit, {
        "format", "bundle_sha256", "handoff_sha256", "intake_sha256",
        "project_id", "client", "project_binding_sha256", "selected_package_count",
        "rows", "state_counts", "project_files_read_only",
        "unrelated_skill_inventory_inspected", "actual_installed_version_verified",
        "project_identity_verified", "client_discovery_verified",
        "skill_invocation_verified", "installation_performed", *bundles.SAFETY,
        "audit_sha256",
    }, "retained local project file audit")
    info = checked.inspection
    io.require(info["client"] == "claude_code" and audit["client"] == "claude_code"
               and audit["bundle_sha256"] == info["bundle_sha256"]
               and audit["handoff_sha256"] == info["handoff_sha256"]
               and audit["intake_sha256"] == info["intake_sha256"]
               and audit["project_id"] == info["project_id"]
               and audit["project_binding_sha256"] == bundles.project_binding(root, info["bundle_sha256"])
               and type(audit["selected_package_count"]) is int
               and audit["selected_package_count"] == len(checked.packages)
               and audit["project_files_read_only"] is True,
               "Retained project audit lineage differs")
    bundles.require_false(audit, (
        "unrelated_skill_inventory_inspected", "actual_installed_version_verified",
        "project_identity_verified", "client_discovery_verified",
        "skill_invocation_verified", "installation_performed", *bundles.SAFETY,
    ))
    rows = audit["rows"]
    io.require(isinstance(rows, list) and len(rows) == len(checked.packages),
               "Audit must retain the entire selected package population")
    for package, row in zip(checked.packages, rows):
        io.exact(row, {"skill_name", "package_sha256", "desired_skill_sha256",
                       "desired_skill_bytes", "state", "current_skill_sha256",
                       "current_skill_bytes"}, "retained project audit row")
        desired = package.skill_member
        io.require(row["skill_name"] == package.row["skill_name"]
                   and row["package_sha256"] == package.row["package_sha256"]
                   and row["desired_skill_sha256"] == desired["sha256"]
                   and type(row["desired_skill_bytes"]) is int
                   and row["desired_skill_bytes"] == desired["bytes"]
                   and row["state"] in bundles.AUDIT_STATES[:-1],
                   "Retained desired skill file pin or state differs")
        if row["state"] in ("exact_desired_skill_bytes_present", "different_skill_bytes"):
            io.pin(row["current_skill_sha256"], "declared observed current file pin")
            io.require(type(row["current_skill_bytes"]) is int
                       and 1 <= row["current_skill_bytes"] <= io.MAX_FILE,
                       "Invalid declared current file byte count")
            same = (row["current_skill_sha256"] == desired["sha256"]
                    and row["current_skill_bytes"] == desired["bytes"])
            io.require(same == (row["state"] == "exact_desired_skill_bytes_present"),
                       "Declared current file state differs from its pins")
        else:
            io.require(row["current_skill_sha256"] is None and row["current_skill_bytes"] is None,
                       "Missing or unreadable file cannot assert observed bytes")
    counts = {s: sum(r["state"] == s for r in rows) for s in bundles.AUDIT_STATES}
    io.require(isinstance(audit["state_counts"], dict)
               and all(type(v) is int for v in audit["state_counts"].values())
               and audit["state_counts"] == counts,
               "Retained project audit counts differ")
    return audit


def absent_skill_directory(root, skill_name):
    """Check selected ancestors only; empty existing skill folders are blocked."""
    bundles.skill_name(skill_name)
    target = io.real_directory(root)
    try:
        for component in (".claude", "skills"):
            target = target / component
            if not io.present(target):
                return True
            target = io.real_directory(target)
        return not io.present(target / skill_name)
    except (ValueError, TypeError, OSError):
        return False


def absent_candidates(checked, audit, root):
    return sorted(r["package_sha256"] for r in audit["rows"]
                  if r["state"] == "missing_skill"
                  and absent_skill_directory(root, r["skill_name"]))


def operation_row(package):
    row = package.row
    return {
        "skill_name": row["skill_name"], "package_sha256": row["package_sha256"],
        "archive_file_sha256": row["archive_file_sha256"],
        "inspection_sha256": row["inspection_sha256"],
        "skill_relative_path": f".claude/skills/{row['skill_name']}/SKILL.md",
        "desired_skill_sha256": package.skill_member["sha256"],
        "desired_skill_bytes": package.skill_member["bytes"],
        "action": "install_missing_only",
    }


def plan_document(checked, root, audit, op, candidates, selection_mode, selected):
    operation_id(op)
    audit = verify_audit(checked, audit, audit.get("audit_sha256"), root)
    missing = {r["package_sha256"] for r in audit["rows"] if r["state"] == "missing_skill"}
    candidates = canonical_pins(candidates, missing, "absent directory candidate", allow_empty=True)
    selected = canonical_pins(selected, candidates, "explicit selected install package")
    io.require(selection_mode in ("explicit", "all_missing")
               and (selection_mode != "all_missing" or selected == candidates),
               "Invalid missing skill selection mode")
    info = checked.inspection
    operations = [operation_row(p) for p in checked.packages
                  if p.row["package_sha256"] in set(selected)]
    return io.seal(PLAN, {
        "bundle_sha256": info["bundle_sha256"], "handoff_sha256": info["handoff_sha256"],
        "intake_sha256": info["intake_sha256"], "project_id": info["project_id"],
        "client": info["client"], "operation_id": op,
        "project_binding_sha256": audit["project_binding_sha256"],
        "preflight_audit": audit, "candidate_package_sha256s": candidates,
        "selection_mode": selection_mode, "selected_package_sha256s": selected,
        "operations": operations, "other_selected_package_count": len(checked.packages) - len(operations),
        "project_change_performed": False, **flags(),
    }, "plan_sha256")


def validate_plan(checked, root, plan, expected):
    io.exact(plan, PLAN_FIELDS, "retained missing-skill batch install plan")
    io.verify(plan, expected, PLAN, "plan_sha256")
    rebuilt = plan_document(checked, root, plan["preflight_audit"], plan["operation_id"],
                            plan["candidate_package_sha256s"], plan["selection_mode"],
                            plan["selected_package_sha256s"])
    io.require(same_document(rebuilt, plan), "Exact retained missing-skill install plan differs")
    return plan


def read_checked(bundle_path, bundle_pin, handoff_pin, intake_pin):
    checked = bundles.read_bundle_file(bundle_path, bundle_pin, handoff_pin)
    bundles.require_intake(checked, intake_pin)
    io.require(checked.handoff["client"] == "claude_code",
               "Batch file installation supports isolated Claude Code projects only")
    return checked


def preview(bundle_path, bundle_pin, handoff_pin, intake_pin, project, op, *,
            selected=None, all_missing=False, confirmed=False):
    io.require(confirmed is True, "Explicit isolated project preview required")
    io.require(type(all_missing) is bool and (all_missing != (selected is not None)),
               "Explicitly select exact package pins or all currently absent candidates")
    root = io.real_directory(project)
    io.disjoint(root, io.path_value(bundle_path))
    checked = read_checked(bundle_path, bundle_pin, handoff_pin, intake_pin)
    audit = bundles.audit_project(bundle_path, bundle_pin, handoff_pin, intake_pin, root,
                                  confirmed=True)
    candidates = absent_candidates(checked, audit, root)
    requested = candidates if all_missing else selected
    return plan_document(checked, root, audit, op, candidates,
                         "all_missing" if all_missing else "explicit", requested)


def fresh_plan(bundle_path, bundle_pin, handoff_pin, intake_pin, root, plan):
    all_missing = plan["selection_mode"] == "all_missing"
    return preview(bundle_path, bundle_pin, handoff_pin, intake_pin, root,
                   plan["operation_id"], all_missing=all_missing,
                   selected=None if all_missing else plan["selected_package_sha256s"],
                   confirmed=True)


@contextmanager
def batch_lock(root):
    root = io.real_directory(root)
    lock = root / ROOT_LOCK
    try:
        lock.mkdir(mode=0o700, exist_ok=False)
    except FileExistsError as exc:
        raise ValueError("Batch installation lock exists; inspect stopped project manually") from exc
    identity = lock.lstat()
    try:
        yield
    finally:
        if io.present(lock) and io.same_identity(identity, lock.lstat()):
            lock.rmdir()


def make_skills_parent(root):
    parent = io.real_directory(root)
    for name in (".claude", "skills"):
        child = parent / name
        if not io.present(child):
            child.mkdir(mode=0o700, exist_ok=False)
        parent = io.real_directory(child)
    return parent


def stage_package(package, parent):
    dest = io.new_directory(parent / package.row["package_sha256"])
    archive = io.write_new(dest / "archive.zip", package.archive)
    io.require(io.read_file(archive, zip_intake.MAX_ARCHIVE) == package.archive,
               "Staged original archive bytes differ")
    row = package.row
    extracted = zip_intake.extract_archive(
        archive, row["archive_file_sha256"], row["package_sha256"],
        row["inspection_sha256"], dest / "package", confirmed=True)
    io.write_json(dest / "extraction.json", extracted)
    return verify_staged_package(package, dest)


def verify_staged_package(package, dest):
    dest = io.real_directory(dest)
    io.require({p.name for p in dest.iterdir()} == {"archive.zip", "package", "extraction.json"},
               "Unexpected or incomplete staged package inventory")
    row = package.row
    archive = dest / "archive.zip"
    io.require(io.read_file(archive, zip_intake.MAX_ARCHIVE) == package.archive,
               "Staged exact original archive differs")
    receipt = io.read_json(dest / "extraction.json")
    zip_intake.verify_extraction(
        archive, row["archive_file_sha256"], row["package_sha256"], row["inspection_sha256"],
        dest / "package", receipt, receipt["extraction_sha256"])
    return {
        "skill_name": row["skill_name"], "package_sha256": row["package_sha256"],
        "archive_file_sha256": row["archive_file_sha256"],
        "inspection_sha256": row["inspection_sha256"],
        "extraction_sha256": receipt["extraction_sha256"],
        "exact_staged_package_verified": True,
    }


def staged_document(plan, rows):
    io.require([r["package_sha256"] for r in rows] == [r["package_sha256"] for r in plan["operations"]],
               "Staged package population differs from exact planned operations")
    return io.seal(STAGED, {
        "plan_sha256": plan["plan_sha256"], "bundle_sha256": plan["bundle_sha256"],
        "operation_id": plan["operation_id"], "rows": rows,
        "staged_package_count": len(rows), "project_change_performed": False,
        **flags(),
    }, "staged_sha256")


def expected_install_receipt(package):
    manifest = package.manifest
    row = package.row
    body = {
        "format": individual.FORMAT, "operation": "install",
        "package_sha256": row["package_sha256"],
        "packet_sha256": manifest["packet_sha256"], "proposal_sha256": manifest["proposal_sha256"],
        "skill_relative_path": f".claude/skills/{row['skill_name']}/SKILL.md",
        "skill_sha256": package.skill_member["sha256"],
        "exact_installed_file_checked": True, "skill_present_after_operation": True,
        "project_isolation_verified": False, "client_discovery_verified": False,
        "skill_invocation_verified": False, "client_permissions_verified": False,
        "deployment_verified": False, "business_outcome_verified": False,
        "execution_authorized": False,
    }
    return {**body, "receipt_sha256": io.sha(io.canonical(body))}


def completion_document(checked, root, plan, staged, receipts, post):
    post = verify_audit(checked, post, post["audit_sha256"], root)
    selected = set(plan["selected_package_sha256s"])
    previous = {r["package_sha256"]: r for r in plan["preflight_audit"]["rows"]}
    io.require(len(receipts) == len(plan["operations"]), "Incomplete individual installation receipt inventory")
    packages = by_pin(checked)
    for op, receipt in zip(plan["operations"], receipts):
        io.require(same_document(receipt, expected_install_receipt(packages[op["package_sha256"]])),
                   "Exact individual installation receipt differs")
    for row in post["rows"]:
        if row["package_sha256"] in selected:
            io.require(row["state"] == "exact_desired_skill_bytes_present",
                       "Selected installed file does not match exact desired bytes")
        else:
            io.require(same_document(row, previous[row["package_sha256"]]),
                       "Other selected skill state changed during installation")
    return io.seal(COMPLETE, {
        "plan_sha256": plan["plan_sha256"], "staged_sha256": staged["staged_sha256"],
        "bundle_sha256": plan["bundle_sha256"], "handoff_sha256": plan["handoff_sha256"],
        "intake_sha256": plan["intake_sha256"], "project_id": plan["project_id"],
        "operation_id": plan["operation_id"], "project_binding_sha256": plan["project_binding_sha256"],
        "post_audit_sha256": post["audit_sha256"],
        "installed_missing_skill_count": len(receipts),
        "individual_receipts": [{
            "package_sha256": r["package_sha256"], "receipt_sha256": r["receipt_sha256"],
            "skill_sha256": r["skill_sha256"], "skill_relative_path": r["skill_relative_path"],
        } for r in receipts],
        "exact_selected_files_checked": True, "other_selected_file_states_unchanged": True,
        "existing_skill_overwrite_performed": False, "existing_skill_removal_performed": False,
        "project_change_performed": True, **flags(),
    }, "batch_receipt_sha256")


def apply(bundle_path, bundle_pin, handoff_pin, intake_pin, project, plan, plan_pin,
          journal, *, confirmed=False, client_stopped=False, confirm_install=False):
    io.require(confirmed is True and client_stopped is True and confirm_install is True,
               "Explicit isolated project, stopped client and exact batch install confirmations required")
    root = io.real_directory(project)
    journal = io.path_value(journal)
    io.disjoint(root, journal, io.path_value(bundle_path))
    checked = read_checked(bundle_path, bundle_pin, handoff_pin, intake_pin)
    validate_plan(checked, root, plan, plan_pin)
    with batch_lock(root):
        io.require(fresh_plan(bundle_path, bundle_pin, handoff_pin, intake_pin, root, plan) == plan,
                   "Missing skill preflight changed; review again")
        # No project skill directory is written until all exact requested
        # archives are retained and independently verified in the journal.
        folder = io.new_directory(journal)
        io.write_json(folder / "plan.json", plan)
        staged_root = io.new_directory(folder / "staged")
        receipts_root = io.new_directory(folder / "receipts")
        packages = by_pin(checked)
        selected = [packages[r["package_sha256"]] for r in plan["operations"]]
        rows = [stage_package(package, staged_root) for package in selected]
        staged = staged_document(plan, rows)
        io.write_json(folder / "staged-inventory.json", staged)
        io.sync_directory(folder)
        io.require(fresh_plan(bundle_path, bundle_pin, handoff_pin, intake_pin, root, plan) == plan,
                   "Missing skill preflight changed during private staging")
        skills = make_skills_parent(root)
        receipts = []
        with io.project_lock(skills):
            io.require(fresh_plan(bundle_path, bundle_pin, handoff_pin, intake_pin, root, plan) == plan,
                       "Missing skill preflight changed before installation")
            for package in selected:
                pin = package.row["package_sha256"]
                target = staged_root / pin
                io.require(verify_staged_package(package, target) in rows,
                           "Exact staged package changed before installation")
                io.require(absent_skill_directory(root, package.row["skill_name"]),
                           "Selected skill directory now exists; no overwrite")
                receipt = individual.operate("install", target / "package", pin, root,
                                             confirm_isolated=True, confirm_change=True)
                io.require(same_document(receipt, expected_install_receipt(package))
                           and bundles.audit_selected_skill(root, package)["state"] ==
                           "exact_desired_skill_bytes_present",
                           "Installed exact selected skill check differs")
                # Per-skill receipt is written immediately. A failure before
                # receipt creation is not automatically treated as success.
                io.write_json(receipts_root / (pin + ".json"), receipt)
                io.sync_directory(receipts_root)
                receipts.append(receipt)
            post = bundles.audit_project(bundle_path, bundle_pin, handoff_pin, intake_pin,
                                         root, confirmed=True)
            result = completion_document(checked, root, plan, staged, receipts, post)
            io.write_json(folder / "post-audit.json", post)
            io.write_json(folder / "batch-receipt.json", result)
            io.sync_directory(folder)
            return result


def read_optional_json(path):
    if not io.present(path):
        return None, "missing"
    try:
        return io.read_json(path), "present"
    except (ValueError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        return None, "invalid"


def check_journal_top(folder):
    folder = io.real_directory(folder)
    io.require({p.name for p in folder.iterdir()} <= JOURNAL_TOP,
               "Unexpected private batch journal entries; inspect manually")
    return folder


def subdirectory_status(path, allowed):
    if not io.present(path):
        return "missing"
    try:
        directory = io.real_directory(path)
        if not {p.name for p in directory.iterdir()} <= allowed:
            return "invalid"
        return "present"
    except (ValueError, TypeError, OSError):
        return "invalid"


def inspect_journal(bundle_path, bundle_pin, handoff_pin, intake_pin, project,
                    plan, plan_pin, journal, batch_receipt_pin=None, *, confirmed=False):
    io.require(confirmed is True, "Explicit read-only isolated batch journal inspection required")
    root = io.real_directory(project)
    folder = check_journal_top(journal)
    io.disjoint(root, folder, io.path_value(bundle_path))
    checked = read_checked(bundle_path, bundle_pin, handoff_pin, intake_pin)
    validate_plan(checked, root, plan, plan_pin)
    retained_plan, plan_status = read_optional_json(folder / "plan.json")
    if plan_status == "present":
        plan_status = "exact" if same_document(retained_plan, plan) else "invalid"
    selected = [by_pin(checked)[op["package_sha256"]] for op in plan["operations"]]
    pins = set(plan["selected_package_sha256s"])
    staged_root = folder / "staged"
    receipts_root = folder / "receipts"
    staged_root_status = subdirectory_status(staged_root, pins)
    receipts_root_status = subdirectory_status(receipts_root, {p + ".json" for p in pins})
    stage_rows, receipts, status_rows = [], [], []
    current = bundles.audit_project(bundle_path, bundle_pin, handoff_pin, intake_pin, root,
                                    confirmed=True)
    current_by = {r["package_sha256"]: r for r in current["rows"]}
    for package in selected:
        pin = package.row["package_sha256"]
        stage_status = staged_root_status
        if staged_root_status == "present":
            if not io.present(staged_root / pin):
                stage_status = "missing"
            else:
                try:
                    stage_rows.append(verify_staged_package(package, staged_root / pin))
                    stage_status = "exact"
                except (ValueError, TypeError, KeyError, AttributeError, OSError, RecursionError, OverflowError):
                    stage_status = "invalid"
        receipt_status, receipt_pin = receipts_root_status, None
        if receipts_root_status == "present":
            candidate, receipt_status = read_optional_json(receipts_root / (pin + ".json"))
            if receipt_status == "present":
                if same_document(candidate, expected_install_receipt(package)):
                    receipt_status = "exact"
                    receipt_pin = candidate["receipt_sha256"]
                    receipts.append(candidate)
                else:
                    receipt_status = "invalid"
        current_row = current_by[pin]
        status_rows.append({
            "skill_name": package.row["skill_name"], "package_sha256": pin,
            "stage_status": stage_status, "individual_receipt_status": receipt_status,
            "individual_receipt_sha256": receipt_pin,
            "current_file_state": current_row["state"],
            "current_skill_sha256": current_row["current_skill_sha256"],
            "desired_skill_sha256": current_row["desired_skill_sha256"],
        })
    stage_doc, stage_status = read_optional_json(folder / "staged-inventory.json")
    if stage_status == "present":
        if len(stage_rows) == len(selected) and same_document(stage_doc, staged_document(plan, stage_rows)):
            stage_status = "exact"
        else:
            stage_status = "invalid"
    final, final_status = read_optional_json(folder / "batch-receipt.json")
    post, post_status = read_optional_json(folder / "post-audit.json")
    final_pin = None
    if final_status == "present":
        try:
            io.require(plan_status == "exact" and stage_status == "exact" and post_status == "present",
                       "Incomplete exact retained batch completion lineage")
            expected = completion_document(checked, root, plan, stage_doc, receipts, post)
            io.require(same_document(final, expected), "Exact batch completion receipt differs")
            final_pin = final["batch_receipt_sha256"]
            if batch_receipt_pin is None:
                final_status = "present_without_independent_pin"
            else:
                io.verify(final, batch_receipt_pin, COMPLETE, "batch_receipt_sha256")
                final_status = "exact_independently_pinned_receipt"
        except (ValueError, TypeError, KeyError, AttributeError, OSError, RecursionError, OverflowError):
            final_status = "invalid"
            final_pin = None
    io.require(batch_receipt_pin is None or final_status == "exact_independently_pinned_receipt",
               "Independent batch completion receipt missing or invalid")
    return io.seal(INSPECTION, {
        "plan_sha256": plan_pin, "bundle_sha256": bundle_pin, "handoff_sha256": handoff_pin,
        "intake_sha256": intake_pin, "project_id": plan["project_id"],
        "operation_id": plan["operation_id"], "project_binding_sha256": plan["project_binding_sha256"],
        "current_audit_sha256": current["audit_sha256"], "planned_install_count": len(selected),
        "journal_plan_status": plan_status, "staged_inventory_status": stage_status,
        "batch_receipt_status": final_status, "batch_receipt_sha256": final_pin,
        "rows": status_rows,
        "exact_retained_stage_count": sum(r["stage_status"] == "exact" for r in status_rows),
        "exact_retained_individual_receipt_count": sum(r["individual_receipt_status"] == "exact" for r in status_rows),
        "current_exact_desired_file_count": sum(r["current_file_state"] == "exact_desired_skill_bytes_present"
                                               for r in status_rows),
        "automatic_recovery_performed": False, "project_change_performed": False,
        **flags(),
    }, "inspection_sha256")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    sub.add_parser("new-operation-id")
    for mode in ("preview", "apply", "inspect-journal"):
        cmd = sub.add_parser(mode)
        cmd.add_argument("--bundle", required=True)
        cmd.add_argument("--bundle-sha256", required=True)
        cmd.add_argument("--handoff-sha256", required=True)
        cmd.add_argument("--intake-sha256", required=True)
        cmd.add_argument("--project", required=True)
        cmd.add_argument("--confirm-isolated-project", action="store_true", required=True)
        if mode == "preview":
            cmd.add_argument("--operation-id", required=True)
            choice = cmd.add_mutually_exclusive_group(required=True)
            choice.add_argument("--package-sha256", action="append")
            choice.add_argument("--all-missing", action="store_true")
        else:
            cmd.add_argument("--plan", required=True)
            cmd.add_argument("--plan-sha256", required=True)
            cmd.add_argument("--journal", required=True)
        if mode == "apply":
            cmd.add_argument("--confirm-client-stopped", action="store_true", required=True)
            cmd.add_argument("--confirm-exact-install", action="store_true", required=True)
        if mode == "inspect-journal":
            cmd.add_argument("--batch-receipt-sha256")
    args = parser.parse_args(argv)
    try:
        if args.mode == "new-operation-id":
            result = {"operation_id": new_operation_id()}
        else:
            common = (args.bundle, args.bundle_sha256, args.handoff_sha256,
                      args.intake_sha256, args.project)
            if args.mode == "preview":
                result = preview(*common, args.operation_id, selected=args.package_sha256,
                                 all_missing=args.all_missing, confirmed=args.confirm_isolated_project)
            elif args.mode == "apply":
                result = apply(*common, io.read_json(args.plan), args.plan_sha256, args.journal,
                               confirmed=args.confirm_isolated_project, client_stopped=args.confirm_client_stopped,
                               confirm_install=args.confirm_exact_install)
            else:
                result = inspect_journal(*common, io.read_json(args.plan), args.plan_sha256,
                                         args.journal, args.batch_receipt_sha256,
                                         confirmed=args.confirm_isolated_project)
        print(io.canonical(result).decode("utf-8"))
    except (ValueError, TypeError, KeyError, AttributeError, OSError, RecursionError, OverflowError):
        parser.exit(2, "Native batch installation refused or interrupted. Inspect the exact private journal and current selected skill files before further action. Some selected files may already have been installed; no automatic recovery was performed.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
