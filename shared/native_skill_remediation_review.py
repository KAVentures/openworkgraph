"""Export a minimized, read-only review of an ordered mixed remediation journal.

The export contains original pinned JSON plans, audit documents and receipt
artifacts, never the private backup or instruction bytes. The local mixed
journal inspector recomputes the original retained evidence before and after
collection. A receiver must still independently retain the reviewed order,
preparation, mixed plan and optional final receipt pins. This is not a
certificate of client invocation, permission enforcement or business outcome.
"""
from __future__ import annotations

import argparse

from . import native_skill_local_io as io
from . import native_skill_batch_install as batch
from . import ai_skill_project_version as version
from . import native_skill_remediation_apply as mixed

FORMAT = "openworkgraph.native-skill-mixed-remediation-review-bundle.v1"


def original_or_none(status, folder, name):
    return io.read_json(folder / name) if status == "exact" else None


def original_nested_artifacts(ctx, step, row, folder, expected_after):
    if row["operation_journal_status"] != "exact_retained_receipt":
        return None
    inner = io.real_directory(folder / "operation-journal")
    pin = mixed.read_inner_receipt(ctx, step, inner, expected_after)
    io.require(pin == row["operation_receipt_sha256"], "Nested original receipt changed during export")
    if step["kind"] == "missing_batch":
        plan = ctx.previews[step["preview_filename"]]
        receipts = io.real_directory(inner / "receipts")
        return {
            "kind": "missing_batch",
            "staged": io.read_json(inner / "staged-inventory.json"),
            "individual_receipts": [
                io.read_json(receipts / (r["package_sha256"] + ".json"))
                for r in plan["operations"]
            ],
            "post_audit": io.read_json(inner / "post-audit.json"),
            "receipt": io.read_json(inner / "batch-receipt.json"),
        }
    return {"kind": "upgrade", "receipt": io.read_json(inner / "receipt.json")}


def collect_step(ctx, step, row, folder, after):
    """Retain the exact complete original artifacts; partial items stay null."""
    step_dir = folder / "steps" / step["step_directory"]
    return {
        "ordinal": step["ordinal"],
        "preview": ctx.previews[step["preview_filename"]],
        "before_audit": original_or_none(row["before_audit_status"], step_dir, "before-audit.json"),
        "after_audit": original_or_none(row["after_audit_status"], step_dir, "after-audit.json"),
        "nested_artifacts": original_nested_artifacts(ctx, step, row, step_dir, after),
        "step_receipt": original_or_none(row["step_receipt_status"], step_dir, "step-receipt.json"),
    }


def export_review(order_path, order_pin, coordinator_plan_pin, bundle_pin, audit_pin,
                  project, directory, preparation_pin, plan, plan_pin, journal,
                  receipt_pin=None, *, confirmed=False):
    io.require(confirmed is True, "Explicit sensitive minimized journal review export required")
    common = (order_path, order_pin, coordinator_plan_pin, bundle_pin, audit_pin,
              project, directory, preparation_pin)
    ctx = mixed.read_prepared(*common)
    mixed.validate_plan(ctx, plan, plan_pin)
    folder = io.real_directory(journal)
    io.disjoint(ctx.root, ctx.folder, folder, io.path_value(order_path))
    initial = mixed.inspect_journal(*common, plan, plan_pin, folder, receipt_pin, confirmed=True)
    steps = mixed.ordered_steps(ctx)
    documents = [collect_step(ctx, step, row, folder, after)
                 for (step, before, after), row in zip(steps, initial["steps"])]
    final_audit = original_or_none(initial["final_audit_status"], folder, "final-audit.json")
    original_receipt = None
    if initial["completion_receipt_status"] in ("present_without_independent_pin",
                                                  "exact_independently_pinned_receipt"):
        original_receipt = io.read_json(folder / "receipt.json")
    # Revalidate the exact historical originals and current audit at the
    # end of collection. This detects ordinary changes during export, not
    # a transactional snapshot against a non-cooperating writer.
    final = mixed.inspect_journal(*common, plan, plan_pin, folder, receipt_pin, confirmed=True)
    mixed.equal_required(final, initial, "Selected mixed journal or current audit changed during export")
    # Recompute receipt and audit pin inventory of every collected document
    # as a separate check before returning. No original private files are
    # included, only the fixed receipt and preview JSON contracts.
    for (step, before, after), row, collected in zip(steps, initial["steps"], documents):
        mixed.equal_required(collected, collect_step(ctx, step, row, folder, after),
                             "Original mixed step documents changed during export")
    mixed.equal_required(final_audit,
                         original_or_none(initial["final_audit_status"], folder, "final-audit.json"),
                         "Original final audit changed during export")
    if original_receipt is not None:
        mixed.equal_required(original_receipt, io.read_json(folder / "receipt.json"),
                             "Original mixed receipt changed during export")
    result = io.seal(FORMAT, {
        "order_sha256": order_pin,
        "coordinator_plan_sha256": coordinator_plan_pin,
        "bundle_sha256": bundle_pin,
        "expected_audit_sha256": audit_pin,
        "preparation_sha256": preparation_pin,
        "plan_sha256": plan_pin,
        "inspection_sha256": initial["inspection_sha256"],
        "project_id": ctx.order["project_id"],
        "preparation": ctx.receipt,
        "plan": plan,
        "inspection": initial,
        "steps": documents,
        "final_audit": final_audit,
        "receipt": original_receipt,
        "contains_private_instruction_text": False,
        "original_private_journal_included": False,
        "original_private_order_included": False,
        "project_change_performed": False,
        **mixed.flags(),
    }, "review_bundle_sha256")
    io.require(len(io.canonical(result)) + 1 <= io.MAX_FILE,
               "Minimized review export exceeds the bounded local JSON budget")
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("order", "order-sha256", "coordinator-plan-sha256", "bundle-sha256",
                "audit-sha256", "project", "directory", "preparation-sha256",
                "plan", "plan-sha256", "journal"):
        parser.add_argument("--" + arg, required=True)
    parser.add_argument("--receipt-sha256")
    parser.add_argument("--confirm-sensitive-review-export", action="store_true", required=True)
    args = parser.parse_args(argv)
    try:
        result = export_review(args.order, args.order_sha256, args.coordinator_plan_sha256,
                               args.bundle_sha256, args.audit_sha256, args.project,
                               args.directory, args.preparation_sha256, io.read_json(args.plan),
                               args.plan_sha256, args.journal, args.receipt_sha256,
                               confirmed=args.confirm_sensitive_review_export)
        print(io.canonical(result).decode("utf-8"))
    except mixed.VALIDATION_ERRORS:
        parser.exit(2, "Mixed remediation review export refused. Check exact original pins and private journal inventory. No project changes or automatic recovery were performed.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
