"""Prepare exact existing installer/version previews from a selected fleet order.

The order contains only one selected project and original desired and explicitly
reviewed predecessor package material. The coordinator's independent plan pin
is checked, but its full private library and fleet review are not reconstructed
here. Every target is reobserved locally before preparation. All outputs are
written in a new private directory, not the project. The tool never applies a
plan, invokes a client, changes settings, grants permissions or executes a model.
"""
from __future__ import annotations

import argparse

from . import native_skill_local_io as io
from . import native_skill_project_bundle as bundles
from . import native_skill_batch_install as batch
from . import ai_skill_project_version as version

ORDER = "openworkgraph.native-skill-project-remediation-order.v1"
PREPARATION = "openworkgraph.native-skill-project-remediation-preparation.v1"
INSPECTION = "openworkgraph.native-skill-project-remediation-intake.v1"
MAX_BYTES = 8 * 1024 * 1024 - 1
FLAGS = (
    "project_identity_verified", "actual_installed_version_verified",
    "previous_package_identity_verified", "client_permissions_verified",
    "client_discovery_verified", "skill_invocation_verified", "business_outcome_verified",
    "deployment_verified", "execution_authorized", "external_sharing_authorized",
)
ORDER_FIELDS = {
    "format", "plan_sha256", "scope_sha256", "fleet_report_sha256", "project_id", "client",
    "bundle_sha256", "handoff_sha256", "intake_sha256", "expected_audit_sha256",
    "expected_project_audit", "original_project_bundle", "operations", "previous_packages",
    "selected_operation_count", "contains_private_reviewed_instructions",
    "other_project_material_included", "full_library_included", "preparation_only",
    "project_change_performed", *FLAGS, "order_sha256",
}
OP_FIELDS = {
    "skill_name", "action", "desired_package_sha256", "desired_skill_sha256",
    "desired_skill_bytes", "decision_review_sha256", "previous_package_sha256",
    "direct_version_review_sha256", "expected_current_skill_sha256",
    "expected_current_skill_bytes",
}
PREVIOUS_FIELDS = {
    "package_sha256", "archive_file_sha256", "inspection_sha256", "skill_name",
    "skill_sha256", "skill_bytes", "version_label", "direct_version_review_sha256", "material",
}


def flags():
    return dict.fromkeys(FLAGS, False)


def same(a, b):
    return io.canonical(a) == io.canonical(b)


def exact_int(value, lower, upper, label):
    io.require(type(value) is int and lower <= value <= upper, "Invalid " + label)


def validate_audit_document(checked, audit, expected):
    """Validate original audit shape without asserting its local binding."""
    io.verify(audit, expected, bundles.AUDIT, "audit_sha256")
    info = checked.inspection
    io.exact(audit, {
        "format", "bundle_sha256", "handoff_sha256", "intake_sha256", "project_id", "client",
        "project_binding_sha256", "selected_package_count", "rows", "state_counts",
        "project_files_read_only", "unrelated_skill_inventory_inspected",
        "actual_installed_version_verified", "project_identity_verified", "client_discovery_verified",
        "skill_invocation_verified", "installation_performed", *bundles.SAFETY, "audit_sha256",
    }, "original expected project file audit")
    io.require(audit["bundle_sha256"] == info["bundle_sha256"]
               and audit["handoff_sha256"] == info["handoff_sha256"]
               and audit["intake_sha256"] == info["intake_sha256"]
               and audit["project_id"] == info["project_id"]
               and audit["client"] == info["client"] == "claude_code"
               and audit["project_files_read_only"] is True,
               "Original expected project audit lineage differs")
    io.pin(audit["project_binding_sha256"], "expected local project binding")
    bundles.require_false(audit, (
        "unrelated_skill_inventory_inspected", "actual_installed_version_verified",
        "project_identity_verified", "client_discovery_verified", "skill_invocation_verified",
        "installation_performed", *bundles.SAFETY,
    ))
    exact_int(audit["selected_package_count"], 1, bundles.MAX_PACKAGES, "selected audit count")
    rows = audit["rows"]
    io.require(isinstance(rows, list) and len(rows) == audit["selected_package_count"] == len(checked.packages),
               "Expected audit must cover entire original selected project")
    for package, row in zip(checked.packages, rows):
        io.exact(row, {"skill_name", "package_sha256", "desired_skill_sha256", "desired_skill_bytes",
                       "state", "current_skill_sha256", "current_skill_bytes"}, "expected project audit row")
        desired = package.skill_member
        exact_int(row["desired_skill_bytes"], 1, 256 * 1024, "desired skill bytes")
        io.require(row["skill_name"] == package.row["skill_name"]
                   and row["package_sha256"] == package.row["package_sha256"]
                   and row["desired_skill_sha256"] == desired["sha256"]
                   and row["desired_skill_bytes"] == desired["bytes"]
                   and row["state"] in bundles.AUDIT_STATES[:-1],
                   "Expected audit desired file or state differs")
        if row["state"] in ("exact_desired_skill_bytes_present", "different_skill_bytes"):
            io.pin(row["current_skill_sha256"], "expected current file hash")
            exact_int(row["current_skill_bytes"], 1, io.MAX_FILE, "expected current file bytes")
            same_file = (row["current_skill_sha256"] == desired["sha256"]
                         and row["current_skill_bytes"] == desired["bytes"])
            io.require(same_file == (row["state"] == "exact_desired_skill_bytes_present"),
                       "Expected current state differs from declared file bytes")
        else:
            io.require(row["current_skill_sha256"] is None and row["current_skill_bytes"] is None,
                       "Unknown expected file state cannot assert current bytes")
    counts = {s: sum(r["state"] == s for r in rows) for s in bundles.AUDIT_STATES}
    io.require(same(audit["state_counts"], counts), "Expected audit state counts differ")
    return audit


def restore_previous(value, operation):
    io.exact(value, PREVIOUS_FIELDS, "original retained predecessor package")
    bundles.opaque(value["version_label"], "declared predecessor version")
    io.pin(value["direct_version_review_sha256"], "direct reviewed version record")
    exact_int(value["skill_bytes"], 1, 256 * 1024, "previous skill bytes")
    io.require(value["skill_name"] == operation["skill_name"]
               and value["package_sha256"] == operation["previous_package_sha256"]
               and value["direct_version_review_sha256"] == operation["direct_version_review_sha256"]
               and value["skill_sha256"] == operation["expected_current_skill_sha256"]
               and value["skill_bytes"] == operation["expected_current_skill_bytes"],
               "Expected predecessor file or reviewed relationship differs")
    row = {k: value[k] for k in ("skill_name", "package_sha256", "archive_file_sha256", "inspection_sha256")}
    entry = {"package_sha256": value["package_sha256"], "material": value["material"]}
    checked = bundles.restore_package(row, entry)
    member = checked.skill_member
    io.require(member["sha256"] == value["skill_sha256"] and member["bytes"] == value["skill_bytes"],
               "Original predecessor package does not match expected current bytes")
    return checked


def inspect_order(order, expected, plan_pin, bundle_pin, audit_pin):
    io.require(len(io.canonical(order)) <= MAX_BYTES, "Selected order exceeds local byte budget")
    io.verify(order, expected, ORDER, "order_sha256")
    io.exact(order, ORDER_FIELDS, "selected project remediation order")
    for pin in (plan_pin, bundle_pin, audit_pin, order["scope_sha256"], order["fleet_report_sha256"]):
        io.pin(pin)
    bundles.require_false(order, FLAGS)
    io.require(order["plan_sha256"] == plan_pin and order["bundle_sha256"] == bundle_pin
               and order["expected_audit_sha256"] == audit_pin and order["client"] == "claude_code"
               and order["contains_private_reviewed_instructions"] is True
               and order["other_project_material_included"] is False
               and order["full_library_included"] is False
               and order["preparation_only"] is True and order["project_change_performed"] is False,
               "Selected preparation-only order lineage differs")
    checked = bundles.inspect_bundle(order["original_project_bundle"], bundle_pin, order["handoff_sha256"])
    bundles.require_intake(checked, order["intake_sha256"])
    audit = validate_audit_document(checked, order["expected_project_audit"], audit_pin)
    io.require(order["project_id"] == audit["project_id"], "Selected project differs")
    operations, previous = order["operations"], order["previous_packages"]
    io.require(isinstance(operations, list) and 1 <= len(operations) <= len(checked.packages)
               and type(order["selected_operation_count"]) is int
               and order["selected_operation_count"] == len(operations)
               and isinstance(previous, list) and len(previous) <= len(operations),
               "Invalid selected preparation population")
    for row in operations:
        io.exact(row, OP_FIELDS, "selected file preparation operation")
        bundles.skill_name(row["skill_name"])
    bundles.unique(operations, "skill_name", "selected remediation skill")
    io.require(operations == sorted(operations, key=lambda r: r["skill_name"]),
               "Noncanonical selected preparation order")
    for row in previous:
        io.exact(row, PREVIOUS_FIELDS, "original retained predecessor package")
        io.pin(row["package_sha256"])
    bundles.unique(previous, "package_sha256", "retained predecessor package")
    previous_by = {p["package_sha256"]: p for p in previous}
    desired_by = batch.by_pin(checked)
    audit_by = {a["package_sha256"]: a for a in audit["rows"]}
    restored = {}
    for operation in operations:
        pin = io.pin(operation["desired_package_sha256"], "selected desired package")
        io.pin(operation["decision_review_sha256"], "selected decision review")
        desired, observed = desired_by.get(pin), audit_by.get(pin)
        exact_int(operation["desired_skill_bytes"], 1, 256 * 1024, "desired skill bytes")
        io.require(desired is not None and observed is not None
                   and operation["skill_name"] == desired.row["skill_name"]
                   and operation["desired_skill_sha256"] == observed["desired_skill_sha256"]
                   and operation["desired_skill_bytes"] == observed["desired_skill_bytes"]
                   and operation["expected_current_skill_sha256"] == observed["current_skill_sha256"]
                   and same(operation["expected_current_skill_bytes"], observed["current_skill_bytes"]),
                   "Exact selected desired/current file operation differs")
        if operation["action"] == "preview_missing_install":
            io.require(observed["state"] == "missing_skill"
                       and operation["previous_package_sha256"] is None
                       and operation["direct_version_review_sha256"] is None,
                       "Missing-only preparation cannot overwrite existing files")
        elif operation["action"] == "preview_version_upgrade":
            previous_pin = io.pin(operation["previous_package_sha256"], "selected predecessor package")
            io.pin(operation["direct_version_review_sha256"], "direct reviewed version record")
            io.require(observed["state"] == "different_skill_bytes" and previous_pin != pin
                       and previous_pin in previous_by and previous_pin not in restored,
                       "Expected exact distinct retained predecessor package required")
            restored[previous_pin] = restore_previous(previous_by[previous_pin], operation)
        else:
            raise ValueError("Unsupported file preparation action")
    io.require(set(restored) == set(previous_by), "Unselected predecessor material included")
    return checked, audit, restored


def intake_document(order, checked, audit, previous):
    return io.seal(INSPECTION, {
        "order_sha256": order["order_sha256"], "plan_sha256": order["plan_sha256"],
        "bundle_sha256": order["bundle_sha256"], "expected_audit_sha256": order["expected_audit_sha256"],
        "project_id": order["project_id"], "selected_operation_count": len(order["operations"]),
        "missing_preview_count": sum(o["action"] == "preview_missing_install" for o in order["operations"]),
        "upgrade_preview_count": sum(o["action"] == "preview_version_upgrade" for o in order["operations"]),
        "exact_original_desired_project_bundle_checked": True,
        "exact_original_predecessor_archive_count": len(previous),
        "coordinator_full_private_plan_reconstructed": False,
        "current_project_files_checked": False, "project_change_performed": False, **flags(),
    }, "intake_sha256")


def checked_file(path, expected, plan_pin, bundle_pin, audit_pin):
    order = io.read_json(path)
    checked, audit, previous = inspect_order(order, expected, plan_pin, bundle_pin, audit_pin)
    return order, checked, audit, previous


def preflight(root, checked, audit, order):
    """Require the full selected audit to be unchanged and missing directories absent."""
    batch.verify_audit(checked, audit, order["expected_audit_sha256"], root)
    current = [bundles.audit_selected_skill(root, p) for p in checked.packages]
    io.require(same(current, audit["rows"]), "Selected project file state changed; request a fresh fleet audit")
    for operation in order["operations"]:
        if operation["action"] == "preview_missing_install":
            io.require(batch.absent_skill_directory(root, operation["skill_name"]),
                       "Missing file has an existing or unsafe directory; review manually")
    io.require(bundles.project_binding(root, order["bundle_sha256"]) == audit["project_binding_sha256"],
               "Selected local project identity changed")


def staged_population(checked, previous, order):
    desired = batch.by_pin(checked)
    pins = set(previous)
    for operation in order["operations"]:
        pins.add(operation["desired_package_sha256"])
    combined = {**desired, **previous}
    return [combined[p] for p in sorted(pins)]


def path_for(pin):
    return f"packages/{pin}/package"


def stage_all(folder, packages):
    parent = io.new_directory(folder / "packages")
    return [batch.stage_package(p, parent) for p in packages]


def expected_stages(folder, packages):
    parent = io.real_directory(folder / "packages")
    io.require({p.name for p in parent.iterdir()} == {p.row["package_sha256"] for p in packages},
               "Private prepared package inventory differs")
    return [batch.verify_staged_package(p, parent / p.row["package_sha256"]) for p in packages]


def create_previews(folder, root, order, *, operation_ids=None):
    """Use only the original existing preview functions; no project writes."""
    bundle_path = folder / "original-project-bundle.json"
    common = (bundle_path, order["bundle_sha256"], order["handoff_sha256"], order["intake_sha256"])
    missing = [o["desired_package_sha256"] for o in order["operations"] if o["action"] == "preview_missing_install"]
    upgrades = [o for o in order["operations"] if o["action"] == "preview_version_upgrade"]
    generated = {}
    if missing:
        op = batch.new_operation_id() if operation_ids is None else operation_ids["missing_batch"]
        plan = batch.preview(*common, root, op, selected=missing, all_missing=False, confirmed=True)
        io.require(plan["preflight_audit"]["audit_sha256"] == order["expected_audit_sha256"],
                   "Missing-only preview no longer matches expected audit")
        generated["missing-batch-plan.json"] = plan
    for operation in upgrades:
        old, new = operation["previous_package_sha256"], operation["desired_package_sha256"]
        op = version.new_operation_id() if operation_ids is None else operation_ids[operation["skill_name"]]
        plan = version.preview_upgrade(root, folder / path_for(old), old,
                                       folder / path_for(new), new, op, confirmed=True)
        io.require(plan["previous"]["skill_sha256"] == operation["expected_current_skill_sha256"]
                   and plan["following"]["skill_sha256"] == operation["desired_skill_sha256"],
                   "Exact existing version preview differs from reviewed file operation")
        generated[f"upgrade-{operation['skill_name']}-plan.json"] = plan
    ids = [p["operation_id"] for p in generated.values()]
    io.require(len(set(ids)) == len(ids), "Prepared operation IDs must be distinct")
    return generated


def preparation_document(order, stages, previews):
    missing = previews.get("missing-batch-plan.json")
    operations = []
    for operation in order["operations"]:
        action = operation["action"]
        old, new = operation["previous_package_sha256"], operation["desired_package_sha256"]
        filename = "missing-batch-plan.json" if action == "preview_missing_install" else f"upgrade-{operation['skill_name']}-plan.json"
        plan = previews[filename]
        operations.append({
            "skill_name": operation["skill_name"], "action": action,
            "desired_package_sha256": new, "previous_package_sha256": old,
            "following_package_directory": path_for(new),
            "previous_package_directory": path_for(old) if old else None,
            "preview_filename": filename, "preview_sha256": plan["plan_sha256"],
            "operation_id": plan["operation_id"],
        })
    return io.seal(PREPARATION, {
        "order_sha256": order["order_sha256"], "plan_sha256": order["plan_sha256"],
        "bundle_sha256": order["bundle_sha256"], "expected_audit_sha256": order["expected_audit_sha256"],
        "project_id": order["project_id"], "selected_operation_count": len(operations),
        "original_bundle_filename": "original-project-bundle.json", "stages": stages,
        "missing_batch_plan_sha256": missing["plan_sha256"] if missing else None,
        "upgrade_preview_count": sum(o["action"] == "preview_version_upgrade" for o in operations),
        "operations": operations, "exact_current_selected_file_preflight_checked": True,
        "exact_private_stages_checked": True, "coordinator_full_private_plan_reconstructed": False,
        "existing_preview_functions_used": True, "project_change_performed": False,
        **flags(),
    }, "preparation_sha256")


def prepare(order_path, order_pin, plan_pin, bundle_pin, audit_pin, project, destination, *, confirmed=False):
    io.require(confirmed is True, "Explicit private preparation-only operation required")
    root = io.real_directory(project)
    destination = io.path_value(destination)
    io.disjoint(root, destination, io.path_value(order_path))
    order, checked, audit, previous = checked_file(order_path, order_pin, plan_pin, bundle_pin, audit_pin)
    preflight(root, checked, audit, order)
    folder = io.new_directory(destination)
    io.write_json(folder / "original-project-bundle.json", order["original_project_bundle"])
    packages = staged_population(checked, previous, order)
    stages = stage_all(folder, packages)
    io.require(same(stages, expected_stages(folder, packages)), "Exact staged inventory changed")
    preflight(root, checked, audit, order)
    previews = create_previews(folder, root, order)
    for filename, plan in previews.items():
        io.write_json(folder / filename, plan)
    preflight(root, checked, audit, order)
    receipt = preparation_document(order, stages, previews)
    io.write_json(folder / "preparation-receipt.json", receipt)
    io.sync_directory(folder)
    return receipt


def verify_preparation(order_path, order_pin, plan_pin, bundle_pin, audit_pin, project,
                       destination, preparation_pin, *, confirmed=False):
    io.require(confirmed is True, "Explicit read-only preparation verification required")
    root = io.real_directory(project)
    folder = io.real_directory(destination)
    io.disjoint(root, folder, io.path_value(order_path))
    order, checked, audit, previous = checked_file(order_path, order_pin, plan_pin, bundle_pin, audit_pin)
    preflight(root, checked, audit, order)
    filenames = {"original-project-bundle.json", "packages", "preparation-receipt.json"}
    if any(o["action"] == "preview_missing_install" for o in order["operations"]):
        filenames.add("missing-batch-plan.json")
    filenames.update(f"upgrade-{o['skill_name']}-plan.json" for o in order["operations"]
                     if o["action"] == "preview_version_upgrade")
    io.require({p.name for p in folder.iterdir()} == filenames, "Private prepared file inventory differs")
    io.require(same(io.read_json(folder / "original-project-bundle.json"), order["original_project_bundle"]),
               "Exact prepared original bundle differs")
    stages = expected_stages(folder, staged_population(checked, previous, order))
    retained = {}
    ids = {}
    for filename in filenames - {"original-project-bundle.json", "packages", "preparation-receipt.json"}:
        plan = io.read_json(folder / filename)
        retained[filename] = plan
        if filename == "missing-batch-plan.json":
            ids["missing_batch"] = batch.operation_id(plan["operation_id"])
        else:
            name = filename[len("upgrade-"):-len("-plan.json")]
            ids[name] = version.operation_id(plan["operation_id"])
    rebuilt = create_previews(folder, root, order, operation_ids=ids)
    io.require(same(retained, rebuilt), "Exact prepared preview changed or current selected files differ")
    receipt = io.read_json(folder / "preparation-receipt.json")
    io.verify(receipt, preparation_pin, PREPARATION, "preparation_sha256")
    io.require(same(receipt, preparation_document(order, stages, rebuilt)), "Exact preparation receipt differs")
    preflight(root, checked, audit, order)
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    for mode in ("inspect", "prepare", "verify-preparation"):
        cmd = sub.add_parser(mode)
        cmd.add_argument("--order", required=True)
        cmd.add_argument("--order-sha256", required=True)
        cmd.add_argument("--plan-sha256", required=True)
        cmd.add_argument("--bundle-sha256", required=True)
        cmd.add_argument("--audit-sha256", required=True)
        if mode != "inspect":
            cmd.add_argument("--project", required=True)
            cmd.add_argument("--directory", required=True)
            cmd.add_argument("--confirm-private-preview-only", required=True, action="store_true")
        if mode == "verify-preparation":
            cmd.add_argument("--preparation-sha256", required=True)
    args = parser.parse_args(argv)
    try:
        common = (args.order, args.order_sha256, args.plan_sha256, args.bundle_sha256, args.audit_sha256)
        if args.mode == "inspect":
            result = intake_document(*checked_file(*common))
        elif args.mode == "prepare":
            result = prepare(*common, args.project, args.directory, confirmed=args.confirm_private_preview_only)
        else:
            result = verify_preparation(*common, args.project, args.directory, args.preparation_sha256,
                                        confirmed=args.confirm_private_preview_only)
        print(io.canonical(result).decode("utf-8"))
    except (ValueError, TypeError, KeyError, AttributeError, OSError, RecursionError, OverflowError):
        parser.exit(2, "Native remediation preparation refused. Check exact original pins, current selected project file state and new private destination. Incomplete private output may remain; no project changes or automatic execution were performed.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
