"""Apply a reviewed mixed native skill remediation order in an isolated project.

The existing preparation, missing-only installer and individual version tool
remain the only writers of skill contents. This coordinator freezes the exact
prepared previews, orders the missing-only batch before upgrades, checks the
complete selected project population before and after every operation, and
retains a private journal. It does not launch a client, execute instructions,
grant permissions, inspect unrelated project files or perform automatic recovery.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from dataclasses import dataclass

from . import native_skill_local_io as io
from . import native_skill_project_bundle as bundles
from . import native_skill_batch_install as batch
from . import ai_skill_project_version as version
from . import native_skill_remediation_prepare as prep

PLAN = "openworkgraph.native-skill-mixed-remediation-plan.v1"
STEP = "openworkgraph.native-skill-mixed-remediation-step-receipt.v1"
RECEIPT = "openworkgraph.native-skill-mixed-remediation-receipt.v1"
INSPECTION = "openworkgraph.native-skill-mixed-remediation-journal-inspection.v1"
LOCK = ".owg-native-mixed-remediation-lock"
FLAGS = (
    "project_identity_verified", "project_isolation_verified", "client_stopped_verified",
    "previous_package_identity_verified", "actual_installed_version_verified",
    "client_permissions_verified", "client_discovery_verified", "skill_invocation_verified",
    "business_outcome_verified", "deployment_verified", "execution_authorized",
    "external_sharing_authorized", "automatic_recovery_performed",
)
JOURNAL_FIELDS = {"plan.json", "steps", "final-audit.json", "receipt.json"}
STEP_FILES = {"before-audit.json", "operation-journal", "after-audit.json", "step-receipt.json"}
VALIDATION_ERRORS = (ValueError, TypeError, KeyError, AttributeError, OSError,
                     RecursionError, OverflowError)


@dataclass(frozen=True)
class Prepared:
    order: dict
    checked: bundles.CheckedBundle
    audit: dict
    previous: dict
    folder: object
    receipt: dict
    previews: dict
    root: object

    @property
    def common(self):
        o = self.order
        return (self.folder / "original-project-bundle.json", o["bundle_sha256"],
                o["handoff_sha256"], o["intake_sha256"])


def flags():
    return dict.fromkeys(FLAGS, False)


def same(a, b):
    return prep.same(a, b)


def equal_required(a, b, label):
    io.require(same(a, b), label)


def preview_filename(operation):
    if operation["action"] == "preview_missing_install":
        return "missing-batch-plan.json"
    io.require(operation["action"] == "preview_version_upgrade", "Unknown prepared operation")
    return f"upgrade-{operation['skill_name']}-plan.json"


def prepared_inventory(order):
    return {"original-project-bundle.json", "packages", "preparation-receipt.json",
            *(preview_filename(o) for o in order["operations"])}


def check_version_preview(root, folder, operation, retained):
    """Reconstruct exact historical preview without needing the old live file."""
    old, new = operation["previous_package_sha256"], operation["desired_package_sha256"]
    old_name, old_version, old_raw = version.version_material(folder / prep.path_for(old), old)
    new_name, new_version, new_raw = version.version_material(folder / prep.path_for(new), new)
    io.require(old_name == new_name == operation["skill_name"],
               "Prepared exact upgrade skill name differs")
    io.require(old_version["skill_sha256"] == operation["expected_current_skill_sha256"]
               and old_version["skill_bytes"] == operation["expected_current_skill_bytes"]
               and new_version["skill_sha256"] == operation["desired_skill_sha256"]
               and new_version["skill_bytes"] == operation["desired_skill_bytes"],
               "Prepared exact upgrade file bytes differ")
    rebuilt = version.plan_document(root, old_name, retained["operation_id"], "upgrade",
                                    old_version, new_version, old_raw, new_raw)
    equal_required(retained, rebuilt, "Exact retained upgrade preview differs")
    return rebuilt


def read_prepared(order_path, order_pin, plan_pin, bundle_pin, audit_pin, project,
                  directory, preparation_pin):
    """Verify all original retained material, without asserting current files.

    This also works after a successful or interrupted installation. A separate
    live preflight is required before applying anything.
    """
    root = io.real_directory(project)
    folder = io.real_directory(directory)
    io.disjoint(root, folder, io.path_value(order_path))
    order, checked, audit, previous = prep.checked_file(order_path, order_pin, plan_pin,
                                                        bundle_pin, audit_pin)
    batch.verify_audit(checked, audit, audit_pin, root)
    io.require({p.name for p in folder.iterdir()} == prepared_inventory(order),
               "Private prepared file inventory differs")
    equal_required(io.read_json(folder / "original-project-bundle.json"),
                   order["original_project_bundle"], "Exact prepared original bundle differs")
    stages = prep.expected_stages(folder, prep.staged_population(checked, previous, order))
    retained = {}
    missing = [o["desired_package_sha256"] for o in order["operations"]
               if o["action"] == "preview_missing_install"]
    if missing:
        name = "missing-batch-plan.json"
        plan = io.read_json(folder / name)
        batch.validate_plan(checked, root, plan, plan["plan_sha256"])
        io.require(plan["selection_mode"] == "explicit"
                   and plan["selected_package_sha256s"] == sorted(missing)
                   and same(plan["preflight_audit"], audit),
                   "Prepared missing-only preview differs from exact reviewed selection")
        retained[name] = plan
    for operation in order["operations"]:
        if operation["action"] == "preview_version_upgrade":
            name = preview_filename(operation)
            retained[name] = check_version_preview(root, folder, operation, io.read_json(folder / name))
    ids = [plan["operation_id"] for plan in retained.values()]
    io.require(len(set(ids)) == len(ids), "Prepared preview operation IDs must be distinct")
    receipt = io.read_json(folder / "preparation-receipt.json")
    io.verify(receipt, preparation_pin, prep.PREPARATION, "preparation_sha256")
    equal_required(receipt, prep.preparation_document(order, stages, retained),
                   "Exact retained preparation receipt differs")
    return Prepared(order, checked, audit, previous, folder, receipt, retained, root)


def after_audit(before, selected):
    """Derive the exact expected full selected audit, not a new observation."""
    selected = set(selected)
    rows = []
    for r in before["rows"]:
        row = dict(r)
        if r["package_sha256"] in selected:
            row.update(state="exact_desired_skill_bytes_present",
                       current_skill_sha256=r["desired_skill_sha256"],
                       current_skill_bytes=r["desired_skill_bytes"])
        rows.append(row)
    body = {k: v for k, v in before.items() if k not in ("format", "audit_sha256")}
    return io.seal(bundles.AUDIT, {
        **body, "rows": rows,
        "state_counts": {state: sum(r["state"] == state for r in rows) for state in bundles.AUDIT_STATES},
    }, "audit_sha256")


def ordered_steps(ctx):
    """Missing batch first; upgrades ordered by their exact native skill name."""
    order = ctx.order
    missing = [o for o in order["operations"] if o["action"] == "preview_missing_install"]
    upgrades = sorted((o for o in order["operations"] if o["action"] == "preview_version_upgrade"),
                      key=lambda o: o["skill_name"])
    groups = ([missing] if missing else []) + [[operation] for operation in upgrades]
    before = ctx.audit
    result = []
    for ordinal, operations in enumerate(groups, 1):
        name = preview_filename(operations[0])
        retained = ctx.previews[name]
        pins = sorted(o["desired_package_sha256"] for o in operations)
        following = after_audit(before, pins)
        row = {
            "ordinal": ordinal, "kind": "missing_batch" if name == "missing-batch-plan.json" else "upgrade",
            "step_directory": f"step-{ordinal:03d}", "preview_filename": name,
            "preview_sha256": retained["plan_sha256"], "preview_operation_id": retained["operation_id"],
            "operations": [{
                "skill_name": o["skill_name"], "desired_package_sha256": o["desired_package_sha256"],
                "previous_package_sha256": o["previous_package_sha256"],
                "desired_skill_sha256": o["desired_skill_sha256"],
                "desired_skill_bytes": o["desired_skill_bytes"],
            } for o in operations],
            "expected_before_audit_sha256": before["audit_sha256"],
            "expected_after_audit_sha256": following["audit_sha256"],
        }
        result.append((row, before, following))
        before = following
    io.require(len(result) > 0, "No exact selected remediation operations")
    return result


def plan_document(ctx, operation_id):
    op = batch.operation_id(operation_id)
    io.require(all(op != p["operation_id"] for p in ctx.previews.values()),
               "Mixed operation ID must differ from prepared preview IDs")
    steps = ordered_steps(ctx)
    o = ctx.order
    return io.seal(PLAN, {
        "order_sha256": o["order_sha256"], "coordinator_plan_sha256": o["plan_sha256"],
        "preparation_sha256": ctx.receipt["preparation_sha256"], "bundle_sha256": o["bundle_sha256"],
        "handoff_sha256": o["handoff_sha256"], "intake_sha256": o["intake_sha256"],
        "project_id": o["project_id"], "client": o["client"], "operation_id": op,
        "project_binding_sha256": ctx.audit["project_binding_sha256"],
        "initial_audit_sha256": ctx.audit["audit_sha256"],
        "expected_final_audit_sha256": steps[-1][2]["audit_sha256"],
        "step_count": len(steps), "selected_operation_count": len(o["operations"]),
        "other_selected_package_count": len(ctx.checked.packages) - len(o["operations"]),
        "steps": [s[0] for s in steps], "missing_batch_first": True,
        "complete_selected_population_recheck_required": True,
        "project_change_performed": False, "includes_private_instruction_text": False,
        **flags(),
    }, "plan_sha256")


def validate_plan(ctx, plan, plan_pin):
    io.verify(plan, plan_pin, PLAN, "plan_sha256")
    rebuilt = plan_document(ctx, plan["operation_id"])
    equal_required(plan, rebuilt, "Exact mixed remediation plan differs")
    return rebuilt


def current_audit(ctx):
    return bundles.audit_project(*ctx.common, ctx.root, confirmed=True)


def require_current(ctx, expected):
    actual = current_audit(ctx)
    equal_required(actual, expected, "Complete selected project state changed; request fresh review")
    return actual


def require_fresh_preparation(ctx, order_path):
    o = ctx.order
    actual = prep.verify_preparation(order_path, o["order_sha256"], o["plan_sha256"],
                                     o["bundle_sha256"], o["expected_audit_sha256"],
                                     ctx.root, ctx.folder, ctx.receipt["preparation_sha256"],
                                     confirmed=True)
    equal_required(actual, ctx.receipt, "Exact live preparation recheck differs")
    require_current(ctx, ctx.audit)


def preview(order_path, order_pin, plan_pin, bundle_pin, audit_pin, project,
            directory, preparation_pin, op, *, confirmed=False):
    io.require(confirmed is True, "Explicit isolated mixed remediation preview required")
    ctx = read_prepared(order_path, order_pin, plan_pin, bundle_pin, audit_pin,
                        project, directory, preparation_pin)
    require_fresh_preparation(ctx, order_path)
    return plan_document(ctx, op)


@contextmanager
def coordinator_lock(root):
    root = io.real_directory(root)
    lock = root / LOCK
    try:
        lock.mkdir(mode=0o700, exist_ok=False)
    except FileExistsError as exc:
        raise ValueError("Mixed remediation lock exists; inspect stopped project manually") from exc
    identity = lock.lstat()
    try:
        yield
    finally:
        if io.present(lock) and io.same_identity(identity, lock.lstat()):
            lock.rmdir()


def expected_step_receipt(plan, step, operation_receipt_pin):
    io.pin(operation_receipt_pin, "exact individual operation receipt")
    return io.seal(STEP, {
        "plan_sha256": plan["plan_sha256"], "ordinal": step["ordinal"],
        "operation_id": plan["operation_id"], "kind": step["kind"],
        "preview_sha256": step["preview_sha256"], "preview_operation_id": step["preview_operation_id"],
        "operation_receipt_sha256": operation_receipt_pin,
        "before_audit_sha256": step["expected_before_audit_sha256"],
        "after_audit_sha256": step["expected_after_audit_sha256"],
        "changed_package_sha256s": [o["desired_package_sha256"] for o in step["operations"]],
        "complete_selected_population_checked_before_and_after": True,
        "project_change_performed": True, **flags(),
    }, "step_receipt_sha256")


def expected_receipt(plan, step_receipts):
    io.require(len(step_receipts) == plan["step_count"], "Incomplete exact mixed step receipt population")
    for step, receipt in zip(plan["steps"], step_receipts):
        equal_required(receipt, expected_step_receipt(plan, step, receipt["operation_receipt_sha256"]),
                       "Exact mixed step receipt differs")
    return io.seal(RECEIPT, {
        "plan_sha256": plan["plan_sha256"], "order_sha256": plan["order_sha256"],
        "coordinator_plan_sha256": plan["coordinator_plan_sha256"],
        "preparation_sha256": plan["preparation_sha256"], "bundle_sha256": plan["bundle_sha256"],
        "handoff_sha256": plan["handoff_sha256"], "intake_sha256": plan["intake_sha256"],
        "project_id": plan["project_id"], "operation_id": plan["operation_id"],
        "project_binding_sha256": plan["project_binding_sha256"],
        "initial_audit_sha256": plan["initial_audit_sha256"],
        "final_audit_sha256": plan["expected_final_audit_sha256"],
        "completed_step_count": len(step_receipts),
        "changed_skill_count": plan["selected_operation_count"],
        "installed_missing_count": sum(len(s["operations"]) for s in plan["steps"] if s["kind"] == "missing_batch"),
        "upgraded_skill_count": sum(len(s["operations"]) for s in plan["steps"] if s["kind"] == "upgrade"),
        "other_selected_package_count": plan["other_selected_package_count"],
        "step_receipts": [{
            "ordinal": r["ordinal"], "kind": r["kind"], "preview_sha256": r["preview_sha256"],
            "operation_receipt_sha256": r["operation_receipt_sha256"], "step_receipt_sha256": r["step_receipt_sha256"],
        } for r in step_receipts],
        "complete_selected_final_state_checked": True,
        "other_selected_file_states_unchanged": True, "project_change_performed": True, **flags(),
    }, "receipt_sha256")


def read_inner_receipt(ctx, step, inner, expected_after):
    """Recompute retained nested journal artifacts, not the current file state."""
    inner = io.real_directory(inner)
    retained = ctx.previews[step["preview_filename"]]
    if step["kind"] == "missing_batch":
        result = batch.inspect_journal(*ctx.common, ctx.root, retained, step["preview_sha256"],
                                       inner, confirmed=True)
        io.require(result["batch_receipt_status"] == "present_without_independent_pin",
                   "Original missing-only batch receipt incomplete or invalid")
        receipt = io.read_json(inner / "batch-receipt.json")
        io.verify(receipt, result["batch_receipt_sha256"], batch.COMPLETE, "batch_receipt_sha256")
        equal_required(io.read_json(inner / "post-audit.json"), expected_after,
                       "Exact missing-only batch post-audit differs from ordered plan")
        return receipt["batch_receipt_sha256"]
    original, old_raw, new_raw, receipt, status = version.read_journal(
        ctx.root, inner, step["preview_sha256"])
    io.require(status == "receipt_present_without_independent_pin" and receipt is not None,
               "Original upgrade receipt incomplete or invalid")
    equal_required(original, retained, "Exact original upgrade preview differs")
    equal_required(receipt, version.receipt_document(retained), "Exact upgrade receipt differs")
    io.verify(receipt, receipt["receipt_sha256"], version.RECEIPT, "receipt_sha256")
    return receipt["receipt_sha256"]


def apply_inner(ctx, step, journal):
    retained = ctx.previews[step["preview_filename"]]
    if step["kind"] == "missing_batch":
        result = batch.apply(*ctx.common, ctx.root, retained, step["preview_sha256"], journal,
                             confirmed=True, client_stopped=True, confirm_install=True)
        return result["batch_receipt_sha256"]
    operation = step["operations"][0]
    old = operation["previous_package_sha256"]
    new = operation["desired_package_sha256"]
    result = version.apply_upgrade(ctx.root, ctx.folder / prep.path_for(old), old,
                                   ctx.folder / prep.path_for(new), new,
                                   retained, step["preview_sha256"], journal,
                                   confirmed=True, client_stopped=True, confirm_change=True)
    return result["receipt_sha256"]


def apply(order_path, order_pin, coordinator_plan_pin, bundle_pin, audit_pin, project,
          directory, preparation_pin, plan, plan_pin, journal, *,
          confirmed=False, client_stopped=False, confirm_change=False):
    io.require(confirmed is True and client_stopped is True and confirm_change is True,
               "Explicit isolated project, stopped client and exact ordered change confirmations required")
    root = io.real_directory(project)
    journal = io.path_value(journal)
    io.disjoint(root, journal, io.path_value(directory), io.path_value(order_path))
    ctx = read_prepared(order_path, order_pin, coordinator_plan_pin, bundle_pin, audit_pin,
                        root, directory, preparation_pin)
    validate_plan(ctx, plan, plan_pin)
    with coordinator_lock(root):
        require_fresh_preparation(ctx, order_path)
        folder = io.new_directory(journal)
        io.write_json(folder / "plan.json", plan)
        steps_root = io.new_directory(folder / "steps")
        io.sync_directory(folder)
        completed = []
        steps = ordered_steps(ctx)
        for step, before, after in steps:
            # Recheck immutable prepared originals as well as the entire
            # selected live file population before each separate write.
            fresh = read_prepared(order_path, order_pin, coordinator_plan_pin, bundle_pin,
                                  audit_pin, root, directory, preparation_pin)
            validate_plan(fresh, plan, plan_pin)
            observed_before = require_current(fresh, before)
            step_dir = io.new_directory(steps_root / step["step_directory"])
            io.write_json(step_dir / "before-audit.json", observed_before)
            io.sync_directory(step_dir)
            inner = step_dir / "operation-journal"
            receipt_pin = apply_inner(fresh, step, inner)
            observed_after = require_current(fresh, after)
            io.require(read_inner_receipt(fresh, step, inner, after) == receipt_pin,
                       "Nested original operation receipt differs")
            io.write_json(step_dir / "after-audit.json", observed_after)
            receipt = expected_step_receipt(plan, step, receipt_pin)
            io.write_json(step_dir / "step-receipt.json", receipt)
            io.sync_directory(step_dir)
            io.sync_directory(steps_root)
            completed.append(receipt)
        final = require_current(ctx, steps[-1][2])
        result = expected_receipt(plan, completed)
        io.write_json(folder / "final-audit.json", final)
        io.write_json(folder / "receipt.json", result)
        io.sync_directory(folder)
        return result


def optional_exact(path, expected):
    if not io.present(path):
        return "missing"
    try:
        return "exact" if same(io.read_json(path), expected) else "invalid"
    except VALIDATION_ERRORS:
        return "invalid"


def directory_status(path, permitted):
    if not io.present(path):
        return "missing"
    try:
        root = io.real_directory(path)
        return "present" if {p.name for p in root.iterdir()} <= permitted else "invalid"
    except VALIDATION_ERRORS:
        return "invalid"


def inspect_step(ctx, plan, step, before, after, steps_root, parent_status):
    folder = steps_root / step["step_directory"]
    status = directory_status(folder, STEP_FILES) if parent_status == "present" else parent_status
    before_status = after_status = receipt_status = inner_status = status
    operation_pin = step_pin = None
    original = None
    if status == "present":
        before_status = optional_exact(folder / "before-audit.json", before)
        after_status = optional_exact(folder / "after-audit.json", after)
        inner = folder / "operation-journal"
        inner_status = "missing"
        if io.present(inner):
            try:
                operation_pin = read_inner_receipt(ctx, step, inner, after)
                inner_status = "exact_retained_receipt"
            except VALIDATION_ERRORS:
                inner_status = "incomplete_or_invalid"
        receipt_status = "missing"
        if io.present(folder / "step-receipt.json"):
            try:
                io.require(before_status == after_status == "exact" and operation_pin is not None,
                           "Original mixed step has incomplete retained evidence")
                expected = expected_step_receipt(plan, step, operation_pin)
                original = io.read_json(folder / "step-receipt.json")
                equal_required(original, expected, "Exact retained step receipt differs")
                receipt_status = "exact"
                step_pin = original["step_receipt_sha256"]
            except VALIDATION_ERRORS:
                receipt_status = "invalid"
                original = None
    return ({
        "ordinal": step["ordinal"], "kind": step["kind"], "preview_sha256": step["preview_sha256"],
        "before_audit_status": before_status, "after_audit_status": after_status,
        "operation_journal_status": inner_status, "operation_receipt_sha256": operation_pin,
        "step_receipt_status": receipt_status, "step_receipt_sha256": step_pin,
    }, original)


def inspect_journal(order_path, order_pin, coordinator_plan_pin, bundle_pin, audit_pin,
                    project, directory, preparation_pin, plan, plan_pin, journal,
                    receipt_pin=None, *, confirmed=False):
    io.require(confirmed is True, "Explicit read-only mixed remediation journal inspection required")
    ctx = read_prepared(order_path, order_pin, coordinator_plan_pin, bundle_pin, audit_pin,
                        project, directory, preparation_pin)
    validate_plan(ctx, plan, plan_pin)
    folder = io.real_directory(journal)
    io.disjoint(ctx.root, ctx.folder, folder, io.path_value(order_path))
    io.require({p.name for p in folder.iterdir()} <= JOURNAL_FIELDS,
               "Unexpected private mixed remediation journal entries")
    plan_status = optional_exact(folder / "plan.json", plan)
    steps = ordered_steps(ctx)
    steps_root = folder / "steps"
    parent_status = directory_status(steps_root, {s[0]["step_directory"] for s in steps})
    rows, completed = [], []
    for step, before, after in steps:
        row, original = inspect_step(ctx, plan, step, before, after, steps_root, parent_status)
        rows.append(row)
        if original is not None:
            completed.append(original)
    final_status = optional_exact(folder / "final-audit.json", steps[-1][2])
    overall_status, overall_pin = "missing", None
    if io.present(folder / "receipt.json"):
        try:
            io.require(plan_status == final_status == "exact" and parent_status == "present"
                       and len(completed) == len(steps), "Incomplete retained mixed remediation evidence")
            original = io.read_json(folder / "receipt.json")
            rebuilt = expected_receipt(plan, completed)
            equal_required(original, rebuilt, "Exact original mixed remediation receipt differs")
            overall_pin = original["receipt_sha256"]
            overall_status = "present_without_independent_pin"
            if receipt_pin is not None:
                io.verify(original, receipt_pin, RECEIPT, "receipt_sha256")
                overall_status = "exact_independently_pinned_receipt"
        except VALIDATION_ERRORS:
            overall_status, overall_pin = "invalid", None
    io.require(receipt_pin is None or overall_status == "exact_independently_pinned_receipt",
               "Independent mixed remediation completion receipt missing or invalid")
    current = current_audit(ctx)
    desired = {op["desired_package_sha256"] for op in ctx.order["operations"]}
    exact_current = sum(r["package_sha256"] in desired
                        and r["state"] == "exact_desired_skill_bytes_present" for r in current["rows"])
    # Historic completion and current file drift are independent. In
    # particular, a new exact current file with no receipt is not completion.
    return io.seal(INSPECTION, {
        "plan_sha256": plan_pin, "order_sha256": order_pin,
        "preparation_sha256": preparation_pin, "bundle_sha256": bundle_pin,
        "project_id": plan["project_id"], "operation_id": plan["operation_id"],
        "project_binding_sha256": plan["project_binding_sha256"],
        "journal_plan_status": plan_status, "steps_directory_status": parent_status,
        "planned_step_count": len(steps), "exact_retained_step_receipt_count": len(completed),
        "exact_retained_operation_receipt_count": sum(r["operation_journal_status"] == "exact_retained_receipt" for r in rows),
        "steps": rows, "final_audit_status": final_status,
        "completion_receipt_status": overall_status, "completion_receipt_sha256": overall_pin,
        "current_audit": current, "current_audit_sha256": current["audit_sha256"],
        "current_exact_selected_operation_file_count": exact_current,
        "selected_operation_count": len(desired),
        "current_complete_selected_state_matches_expected_final": same(current, steps[-1][2]),
        "project_change_performed": False, "includes_private_instruction_text": False, **flags(),
    }, "inspection_sha256")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    sub.add_parser("new-operation-id")
    for mode in ("preview", "apply", "inspect-journal"):
        cmd = sub.add_parser(mode)
        for arg in ("order", "order-sha256", "coordinator-plan-sha256", "bundle-sha256",
                    "audit-sha256", "project", "directory", "preparation-sha256"):
            cmd.add_argument("--" + arg, required=True)
        cmd.add_argument("--confirm-isolated-project", action="store_true", required=True)
        if mode == "preview":
            cmd.add_argument("--operation-id", required=True)
        else:
            for arg in ("plan", "plan-sha256", "journal"):
                cmd.add_argument("--" + arg, required=True)
        if mode == "apply":
            cmd.add_argument("--confirm-client-stopped", action="store_true", required=True)
            cmd.add_argument("--confirm-exact-change", action="store_true", required=True)
        if mode == "inspect-journal":
            cmd.add_argument("--receipt-sha256")
    args = parser.parse_args(argv)
    try:
        if args.mode == "new-operation-id":
            result = {"operation_id": batch.new_operation_id()}
        else:
            common = (args.order, args.order_sha256, args.coordinator_plan_sha256,
                      args.bundle_sha256, args.audit_sha256, args.project,
                      args.directory, args.preparation_sha256)
            if args.mode == "preview":
                result = preview(*common, args.operation_id, confirmed=args.confirm_isolated_project)
            elif args.mode == "apply":
                result = apply(*common, io.read_json(args.plan), args.plan_sha256, args.journal,
                               confirmed=args.confirm_isolated_project,
                               client_stopped=args.confirm_client_stopped, confirm_change=args.confirm_exact_change)
            else:
                result = inspect_journal(*common, io.read_json(args.plan), args.plan_sha256,
                                         args.journal, args.receipt_sha256,
                                         confirmed=args.confirm_isolated_project)
        print(io.canonical(result).decode("utf-8"))
    except VALIDATION_ERRORS:
        parser.exit(2, "Mixed native skill remediation refused or interrupted. Inspect the original private journal and current selected project files before further action. Some selected file changes may already have occurred. No automatic recovery or invocation was performed.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
