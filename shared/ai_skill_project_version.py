"""Explicit reversible version maintenance for existing isolated Claude skills.

The existing package validator and installer remain the source of reviewed
package structure. This tool changes only one exact installed SKILL.md after
an independent preview pin and explicit stopped-project confirmation. It
does not start a client, update client settings, grant permissions, or undo
external actions. Private journals retain original and replacement bytes.
"""
from __future__ import annotations

import argparse
import difflib
import re
from uuid import uuid4

from . import native_skill_local_io as io
from . import ai_skill_archive_intake as intake

PLAN = "openworkgraph.native-skill-version-transition-plan.v1"
RECEIPT = "openworkgraph.native-skill-version-transition-receipt.v1"
INSPECTION = "openworkgraph.native-skill-version-journal-inspection.v1"
OPERATION_ID = re.compile(r"[a-f0-9]{32}\Z")
VERSION_FIELDS = {
    "package_sha256", "packet_sha256", "proposal_sha256", "draft_sha256",
    "manifest_file_sha256", "skill_sha256", "skill_bytes",
}
PLAN_FIELDS = {
    "format", "operation", "operation_id", "name", "project_binding_sha256",
    "skill_relative_path", "previous", "following", "reviewed_diff",
    "rollback_of_receipt_sha256", "project_change_performed",
    "execution_authorized", "deployment_verified", "plan_sha256",
}
AUTHORITY = (
    "project_isolation_verified", "client_stopped_verified",
    "client_permissions_verified", "client_discovery_verified",
    "skill_invocation_verified", "business_outcome_verified",
    "external_side_effects_undone", "deployment_verified", "execution_authorized",
)
JOURNAL_FILES = {"plan.json", "previous-skill.md", "following-skill.md"}
MAX_DIFF_LINES = 4000


def operation_id(value):
    io.require(isinstance(value, str) and OPERATION_ID.fullmatch(value),
               "Use a fresh opaque 32-hex operation ID")
    return value


def new_operation_id():
    return uuid4().hex


def project_binding(root, op):
    root = io.real_directory(root)
    st = root.lstat()
    return io.sha(io.canonical({
        "local_path": str(root), "device": st.st_dev,
        "inode": st.st_ino, "operation_id": operation_id(op),
    }))


def version_material(package, expected):
    manifest, members = intake.read_directory(package, expected)
    name = manifest["name"]
    skill = members[f"claude/{name}/SKILL.md"]
    version = {
        **{k: manifest[k] for k in (
            "package_sha256", "packet_sha256", "proposal_sha256", "draft_sha256")},
        "manifest_file_sha256": io.sha(members["manifest.json"]),
        "skill_sha256": io.sha(skill), "skill_bytes": len(skill),
    }
    return name, version, skill


def validate_version(version, raw):
    io.exact(version, VERSION_FIELDS, "reviewed skill version")
    for key in VERSION_FIELDS:
        if key.endswith("_sha256"):
            io.pin(version[key], key)
    io.require(type(version["skill_bytes"]) is int
               and isinstance(raw, bytes) and 0 < len(raw) <= intake.MAX_BYTES
               and version["skill_bytes"] == len(raw)
               and version["skill_sha256"] == io.sha(raw),
               "Exact retained skill version bytes differ")


def diff_summary(previous, following):
    a = previous.decode("utf-8", errors="strict").splitlines(keepends=True)
    b = following.decode("utf-8", errors="strict").splitlines(keepends=True)
    base = {"previous_line_count": len(a), "following_line_count": len(b)}
    if max(len(a), len(b)) > MAX_DIFF_LINES:
        return {**base, "diff_available": False, "added_lines": None,
                "removed_lines": None, "diff_sha256": None}
    matcher = difflib.SequenceMatcher(None, a, b, autojunk=True)
    added = removed = 0
    for tag, i, j, k, l in matcher.get_opcodes():
        if tag in ("replace", "delete"):
            removed += j - i
        if tag in ("replace", "insert"):
            added += l - k
    diff = "".join(difflib.unified_diff(
        a, b, fromfile="previous/SKILL.md", tofile="following/SKILL.md",
        lineterm="\n")).encode("utf-8")
    return {**base, "diff_available": True, "added_lines": added,
            "removed_lines": removed, "diff_sha256": io.sha(diff)}


def plan_document(project, name, op, kind, before, after, before_raw, after_raw,
                  rollback_of=None):
    operation_id(op)
    io.require(kind in ("upgrade", "rollback"), "Unknown native version transition")
    intake.expected_members(name)
    validate_version(before, before_raw)
    validate_version(after, after_raw)
    io.require(before["package_sha256"] != after["package_sha256"]
               and before_raw != after_raw, "No changed installed skill version")
    if kind == "rollback":
        io.pin(rollback_of, "original applied receipt pin")
    else:
        io.require(rollback_of is None, "Upgrade cannot claim rollback lineage")
    return io.seal(PLAN, {
        "operation": kind, "operation_id": op, "name": name,
        "project_binding_sha256": project_binding(project, op),
        "skill_relative_path": f".claude/skills/{name}/SKILL.md",
        "previous": before, "following": after,
        "reviewed_diff": diff_summary(before_raw, after_raw),
        "rollback_of_receipt_sha256": rollback_of,
        "project_change_performed": False,
        "deployment_verified": False, "execution_authorized": False,
    }, "plan_sha256")


def validate_plan(plan, expected, project, previous, following):
    io.exact(plan, PLAN_FIELDS, "retained version transition")
    io.verify(plan, expected, PLAN, "plan_sha256")
    rebuilt = plan_document(project, plan["name"], plan["operation_id"],
                            plan["operation"], plan["previous"], plan["following"],
                            previous, following, plan["rollback_of_receipt_sha256"])
    io.require(rebuilt == plan, "Version transition differs from exact retained plan")
    return plan


def preview_upgrade(project, previous_package, previous_pin, following_package,
                    following_pin, op, *, confirmed=False):
    io.require(confirmed is True, "Explicit isolated project review required")
    root = io.real_directory(project)
    a = io.real_directory(previous_package)
    b = io.real_directory(following_package)
    io.disjoint(root, a, b)
    old_name, old, old_raw = version_material(a, previous_pin)
    new_name, new, new_raw = version_material(b, following_pin)
    io.require(old_name == new_name, "Version replacement must preserve exact skill name")
    _, _, target = io.project_target(root, old_name)
    io.check_target(target, old_raw)
    return plan_document(root, old_name, op, "upgrade", old, new, old_raw, new_raw)


def receipt_document(plan):
    return io.seal(RECEIPT, {
        "plan_sha256": plan["plan_sha256"], "operation": plan["operation"],
        "operation_id": plan["operation_id"], "name": plan["name"],
        "project_binding_sha256": plan["project_binding_sha256"],
        "previous_package_sha256": plan["previous"]["package_sha256"],
        "following_package_sha256": plan["following"]["package_sha256"],
        "previous_skill_sha256": plan["previous"]["skill_sha256"],
        "following_skill_sha256": plan["following"]["skill_sha256"],
        "rollback_of_receipt_sha256": plan["rollback_of_receipt_sha256"],
        "exact_previous_bytes_checked": True,
        "exact_replacement_bytes_checked": True,
        "private_backup_retained": True,
        "project_change_performed": True,
        **dict.fromkeys(AUTHORITY, False),
    }, "receipt_sha256")


def require_confirmations(confirmed, client_stopped, confirm_change):
    io.require(confirmed is True and client_stopped is True and confirm_change is True,
               "Explicit isolated project, stopped client and exact change confirmations required")


def _apply_under_lock(project, target, plan, expected, previous, following, journal):
    validate_plan(plan, expected, project, previous, following)
    io.check_target(target, previous)
    dest = io.new_directory(journal)
    # Durable intent and both exact originals are retained before mutation.
    # An interrupted or unreceipted transaction is never automatically applied.
    io.write_json(dest / "plan.json", plan)
    io.write_new(dest / "previous-skill.md", previous)
    io.write_new(dest / "following-skill.md", following)
    io.sync_directory(dest)
    io.require(io.read_json(dest / "plan.json") == plan
               and io.read_file(dest / "previous-skill.md") == previous
               and io.read_file(dest / "following-skill.md") == following,
               "Private transition journal differs before replacement")
    io.replace_exact_skill(target, previous, following)
    receipt = receipt_document(plan)
    io.write_json(dest / "receipt.json", receipt)
    io.sync_directory(dest)
    return receipt


def apply_upgrade(project, previous_package, previous_pin, following_package,
                  following_pin, plan, plan_pin, journal, *,
                  confirmed=False, client_stopped=False, confirm_change=False):
    require_confirmations(confirmed, client_stopped, confirm_change)
    io.verify(plan, plan_pin, PLAN, "plan_sha256")
    io.require(plan.get("operation") == "upgrade", "Expected exact upgrade plan")
    root = io.real_directory(project)
    a = io.real_directory(previous_package)
    b = io.real_directory(following_package)
    journal = io.path_value(journal)
    io.disjoint(root, a, b, journal)
    _, skills, target = io.project_target(root, plan.get("name"))
    with io.project_lock(skills):
        rebuilt = preview_upgrade(root, a, previous_pin, b, following_pin,
                                  plan.get("operation_id"), confirmed=True)
        io.require(rebuilt == plan, "Upgrade preview changed; review again")
        old_name, old, old_raw = version_material(a, previous_pin)
        new_name, new, new_raw = version_material(b, following_pin)
        io.require(old_name == new_name == plan["name"]
                   and old == plan["previous"] and new == plan["following"],
                   "Reviewed package changed during transition")
        return _apply_under_lock(root, target, plan, plan_pin, old_raw, new_raw, journal)


def read_journal(project, journal, plan_pin, receipt_pin=None):
    root = io.real_directory(project)
    folder = io.real_directory(journal)
    io.disjoint(root, folder)
    names = {p.name for p in folder.iterdir()}
    io.require(names in (JOURNAL_FILES, JOURNAL_FILES | {"receipt.json"}),
               "Incomplete or unexpected private journal inventory; review manually")
    plan = io.read_json(folder / "plan.json")
    previous = io.read_file(folder / "previous-skill.md", intake.MAX_BYTES)
    following = io.read_file(folder / "following-skill.md", intake.MAX_BYTES)
    validate_plan(plan, plan_pin, root, previous, following)
    receipt = None
    status = "missing_receipt"
    if "receipt.json" in names:
        try:
            candidate = io.read_json(folder / "receipt.json")
            io.require(candidate == receipt_document(plan), "Transition receipt differs")
            if receipt_pin is not None:
                io.verify(candidate, receipt_pin, RECEIPT, "receipt_sha256")
                status = "exact_independently_pinned_receipt"
            else:
                status = "receipt_present_without_independent_pin"
            receipt = candidate
        except (ValueError, TypeError, KeyError, OSError, AttributeError):
            io.require(receipt_pin is None, "Independent transition receipt differs")
            status = "invalid_receipt"
    else:
        io.require(receipt_pin is None, "Independent transition receipt missing")
    return plan, previous, following, receipt, status


def current_file_state(project, name, previous, following):
    try:
        _, _, target = io.project_target(project, name)
        io.require({p.name for p in target.iterdir()} == {"SKILL.md"},
                   "Unexpected installed skill inventory")
        actual = io.read_file(target / "SKILL.md", intake.MAX_BYTES)
        if actual == previous:
            return "exact_previous_skill_present"
        if actual == following:
            return "exact_following_skill_present"
    except (ValueError, TypeError, OSError):
        pass
    return "unrecognized_or_missing_skill"


def inspect_journal(project, journal, plan_pin, receipt_pin=None):
    plan, previous, following, receipt, status = read_journal(
        project, journal, plan_pin, receipt_pin)
    current = current_file_state(project, plan["name"], previous, following)
    return io.seal(INSPECTION, {
        "plan_sha256": plan_pin, "operation": plan["operation"],
        "name": plan["name"], "project_binding_sha256": plan["project_binding_sha256"],
        "receipt_status": status,
        "receipt_sha256": receipt["receipt_sha256"] if receipt else None,
        "current_file_state": current,
        "private_backup_bytes_verified": True,
        "current_file_matches_previous": current == "exact_previous_skill_present",
        "current_file_matches_following": current == "exact_following_skill_present",
        "automatic_recovery_performed": False,
        "project_change_performed": False,
        **dict.fromkeys(AUTHORITY, False),
    }, "inspection_sha256")


def preview_rollback(project, journal, original_plan_pin, original_receipt_pin,
                     op, *, confirmed=False):
    io.require(confirmed is True, "Explicit isolated rollback review required")
    io.pin(original_receipt_pin, "original independent receipt pin")
    root = io.real_directory(project)
    plan, previous, following, receipt, status = read_journal(
        root, journal, original_plan_pin, original_receipt_pin)
    io.require(plan["operation"] == "upgrade"
               and status == "exact_independently_pinned_receipt",
               "Only a retained exact applied upgrade can be rolled back")
    io.require(op != plan["operation_id"], "Use a fresh rollback operation ID")
    _, _, target = io.project_target(root, plan["name"])
    io.check_target(target, following)
    return plan_document(root, plan["name"], op, "rollback", plan["following"],
                         plan["previous"], following, previous, receipt["receipt_sha256"])


def apply_rollback(project, original_journal, original_plan_pin,
                   original_receipt_pin, plan, plan_pin, journal, *,
                   confirmed=False, client_stopped=False, confirm_change=False):
    require_confirmations(confirmed, client_stopped, confirm_change)
    io.verify(plan, plan_pin, PLAN, "plan_sha256")
    io.require(plan.get("operation") == "rollback", "Expected exact rollback plan")
    root = io.real_directory(project)
    original_journal = io.real_directory(original_journal)
    journal = io.path_value(journal)
    io.disjoint(root, original_journal, journal)
    _, skills, target = io.project_target(root, plan.get("name"))
    with io.project_lock(skills):
        rebuilt = preview_rollback(root, original_journal, original_plan_pin,
                                   original_receipt_pin, plan.get("operation_id"),
                                   confirmed=True)
        io.require(rebuilt == plan, "Rollback preview changed; review again")
        old_plan, previous, following, _, _ = read_journal(
            root, original_journal, original_plan_pin, original_receipt_pin)
        io.require(old_plan["name"] == plan["name"], "Original skill name differs")
        return _apply_under_lock(root, target, plan, plan_pin, following, previous, journal)


def _add_project(command, *, operation=False):
    command.add_argument("--project", required=True)
    command.add_argument("--confirm-isolated-project", action="store_true", required=True)
    if operation:
        command.add_argument("--operation-id", required=True)


def _add_upgrade(command):
    command.add_argument("--previous-package", required=True)
    command.add_argument("--previous-package-sha256", required=True)
    command.add_argument("--following-package", required=True)
    command.add_argument("--following-package-sha256", required=True)


def _add_rollback(command):
    command.add_argument("--original-journal", required=True)
    command.add_argument("--original-plan-sha256", required=True)
    command.add_argument("--original-receipt-sha256", required=True)


def _add_apply(command):
    command.add_argument("--plan", required=True)
    command.add_argument("--plan-sha256", required=True)
    command.add_argument("--journal", required=True)
    command.add_argument("--confirm-client-stopped", action="store_true", required=True)
    command.add_argument("--confirm-exact-change", action="store_true", required=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    sub.add_parser("new-operation-id")
    for kind in ("upgrade", "rollback"):
        preview = sub.add_parser("preview-" + kind)
        apply = sub.add_parser("apply-" + kind)
        _add_project(preview, operation=True)
        _add_project(apply)
        for command in (preview, apply):
            (_add_upgrade if kind == "upgrade" else _add_rollback)(command)
        _add_apply(apply)
    inspect = sub.add_parser("inspect-journal")
    _add_project(inspect)
    inspect.add_argument("--journal", required=True)
    inspect.add_argument("--plan-sha256", required=True)
    inspect.add_argument("--receipt-sha256")
    args = parser.parse_args(argv)
    try:
        if args.mode == "new-operation-id":
            result = {"operation_id": new_operation_id()}
        elif args.mode == "inspect-journal":
            result = inspect_journal(args.project, args.journal,
                                     args.plan_sha256, args.receipt_sha256)
        else:
            is_upgrade = args.mode.endswith("upgrade")
            previewing = args.mode.startswith("preview")
            common = ((args.project, args.previous_package, args.previous_package_sha256,
                       args.following_package, args.following_package_sha256) if is_upgrade else
                      (args.project, args.original_journal, args.original_plan_sha256,
                       args.original_receipt_sha256))
            if previewing:
                function = preview_upgrade if is_upgrade else preview_rollback
                result = function(*common, args.operation_id, confirmed=args.confirm_isolated_project)
            else:
                function = apply_upgrade if is_upgrade else apply_rollback
                result = function(*common, io.read_json(args.plan), args.plan_sha256,
                                  args.journal, confirmed=args.confirm_isolated_project,
                                  client_stopped=args.confirm_client_stopped,
                                  confirm_change=args.confirm_exact_change)
        print(io.canonical(result).decode("utf-8"))
    except (ValueError, TypeError, KeyError, AttributeError, OSError, RecursionError, OverflowError):
        parser.exit(2, "Native skill version transition refused. Check exact retained pins, stopped isolated project, current file and private journal. Inspect interrupted journals manually; no automatic recovery was performed.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
