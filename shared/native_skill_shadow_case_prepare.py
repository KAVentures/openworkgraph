"""Prepare one independently reviewed isolated native shadow case.

This tool validates a purpose-limited shadow design handoff and case roster
against the original project bundle and exact latest declared audit. It
reviews the selected installed skill without changing it and delegates hook
capture preparation to the existing native observation CLI. It never starts
the AI client, modifies client settings, runs a task, grants permissions,
reads source records, or certifies any outcome.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import re
import shutil
import subprocess

from . import native_skill_local_io as io
from . import native_skill_project_bundle as bundles
from . import native_skill_batch_install as batch
from . import native_skill_remediation_prepare as prep
from . import ai_skill_project_install as individual

HANDOFF = "openworkgraph.native-skill-mixed-fleet-shadow-design-handoff.v1"
ROSTER = "openworkgraph.native-skill-shadow-case-roster.v1"
PREPARATION = "openworkgraph.native-skill-shadow-case-preparation.v1"
OBSERVATION_PLAN = "openworkgraph.native-client-observation-plan.v1"
CASE_TYPES = ("representative", "exception", "boundary", "negative_control")
MAX_CASES = 100
TOOL = re.compile(r"[A-Za-z0-9_.:/-]{1,160}\Z")
VERSION = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,79}\Z")
UUID = re.compile(r"[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}\Z")
HOOKS = (
    "SessionStart", "UserPromptExpansion", "UserPromptSubmit", "PreToolUse",
    "PostToolUse", "PostToolUseFailure", "PermissionRequest",
    "PreSkillShellCommand", "SubagentStart", "SubagentStop", "Stop",
    "StopFailure", "SessionEnd",
)
HANDOFF_FLAGS = (
    "project_identity_verified", "operator_identity_verified", "actual_installed_version_verified",
    "client_discovery_verified", "client_permissions_verified", "skill_invocation_verified",
    "business_outcome_verified", "deployment_verified", "execution_authorized",
    "external_sharing_authorized", "actual_remediation_execution_verified",
    "causal_improvement_verified", "chronology_independently_verified",
)
FLAGS = (
    "project_identity_verified", "operator_identity_verified", "case_representativeness_verified",
    "case_source_association_verified", "policy_compliance_verified", "client_discovery_verified",
    "client_permissions_verified", "skill_invocation_verified", "business_outcome_verified",
    "deployment_verified", "execution_authorized", "external_sharing_authorized",
    "actual_shadow_test_authorized", "blindness_guaranteed",
)
ROSTER_FIELDS = {
    "format", "shadow_design_handoff_sha256", "mixed_fleet_report_sha256",
    "following_checkpoint_sha256", "project_id", "client", "bundle_sha256",
    "collection_handoff_sha256", "intake_sha256", "following_capture_sha256",
    "following_audit_sha256", "project_binding_sha256", "reviewer_id", "review_record_sha256",
    "selected_skill_count", "case_count", "skills", "cases", "declared_case_type_counts",
    "separate_private_originals_required", "shadow_design_only", "project_change_performed",
    "includes_private_instruction_text", "other_project_material_included", *FLAGS, "roster_sha256",
}
CASE_FIELDS = {
    "case_id", "skill_name", "case_type", "task_sha256", "policy_record_sha256",
    "reviewed_tool_names_sha256", "reviewed_tool_count", "review_rubric_sha256",
    "source_check_spec_sha256", "case_review_sha256",
}
SKILL_FIELDS = {
    "skill_name", "desired_package_sha256", "archive_file_sha256", "inspection_sha256",
    "desired_skill_sha256", "desired_skill_bytes", "case_selection_review_sha256",
}
PLAN_FIELDS = {
    "format", "capture_id", "client", "declared_client_version", "setup_receipt_sha256",
    "setup_file_sha256", "package_sha256", "packet_sha256", "proposal_sha256", "skill_sha256",
    "skill_name", "project_tag_sha256", "task_sha256", "policy_record_sha256", "reviewed_tool_tags",
    "expected_hook_types", "prepared_at_ms", "execution_authorized", "client_permissions_verified",
    "provider_attestation_verified", "plan_sha256",
}
PRIVATE_FILES = {"before-audit.json", "packages", "setup-receipt.json", "capture", "case-preparation.json"}
SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "owg_native_invocation_capture.mjs"
ERRORS = (ValueError, TypeError, KeyError, AttributeError, OSError, RecursionError,
          OverflowError, UnicodeError, subprocess.SubprocessError)


@dataclass(frozen=True)
class CaseBasis:
    roster: dict
    handoff: dict
    audit: dict
    bundle: bundles.CheckedBundle
    case: dict
    skill: dict
    package: bundles.CheckedPackage
    root: Path


def same(a, b):
    return io.canonical(a) == io.canonical(b)


def require_same(a, b, label):
    io.require(same(a, b), label)


def flags():
    return dict.fromkeys(FLAGS, False)


def inspect_handoff(handoff, expected):
    io.verify(handoff, expected, HANDOFF, "handoff_sha256")
    io.exact(handoff, {
        "format", "mixed_fleet_report_sha256", "baseline_sha256", "mixed_ledger_sha256",
        "following_checkpoint_sha256", "project_id", "reviewer_id", "review_record_sha256",
        "selected_skill_count", "rows", "shadow_design_only", "actual_shadow_test_authorized",
        "source_case_association_verified", "includes_private_instruction_text",
        "original_private_library_included", "other_project_material_included",
        *HANDOFF_FLAGS, "handoff_sha256",
    }, "selected shadow design handoff")
    bundles.require_false(handoff, (*HANDOFF_FLAGS, "actual_shadow_test_authorized",
                                    "source_case_association_verified", "includes_private_instruction_text",
                                    "original_private_library_included", "other_project_material_included"))
    io.require(handoff["shadow_design_only"] is True, "Expected design-only handoff")
    for k in ("mixed_fleet_report_sha256", "baseline_sha256", "mixed_ledger_sha256",
              "following_checkpoint_sha256", "review_record_sha256"):
        io.pin(handoff[k], k)
    bundles.opaque(handoff["project_id"], "project ID")
    bundles.opaque(handoff["reviewer_id"], "reviewer ID")
    rows = handoff["rows"]
    io.require(isinstance(rows, list) and 1 <= len(rows) <= bundles.MAX_PACKAGES
               and type(handoff["selected_skill_count"]) is int
               and handoff["selected_skill_count"] == len(rows), "Invalid selected shadow handoff population")
    for row in rows:
        io.exact(row, {
            "project_id", "skill_name", "desired_package_sha256", "case_selection_review_sha256",
            "preparation_sha256", "preview_sha256", "mixed_review_sha256", "step_receipt_sha256",
            "independent_final_receipt_sha256", "following_capture_sha256", "following_audit_sha256",
            "required_separate_reviews", "invocation_required_but_not_established",
        }, "selected shadow design assignment")
        io.require(row["project_id"] == handoff["project_id"] and
                   row["invocation_required_but_not_established"] is True, "Unexpected shadow design assignment")
        bundles.skill_name(row["skill_name"])
        for k in (k for k in row if k.endswith("_sha256")):
            io.pin(row[k], k)
        io.require(row["required_separate_reviews"] == [
            "fresh_exact_local_setup_review", "independent_case_and_task_selection",
            "company_policy_and_tool_scope", "isolated_native_client_observation",
            "independent_output_and_source_outcome_review",
        ], "Unexpected shadow design review requirements")
    bundles.unique(rows, "skill_name", "selected shadow design skill")
    return handoff


def inspect_cases(roster, skills):
    cases = roster["cases"]
    io.require(isinstance(cases, list) and 1 <= len(cases) <= MAX_CASES
               and type(roster["case_count"]) is int and roster["case_count"] == len(cases),
               "Invalid bounded reviewed shadow case population")
    for c in cases:
        io.exact(c, CASE_FIELDS, "selected reviewed shadow case")
        bundles.opaque(c["case_id"], "shadow case ID")
        bundles.skill_name(c["skill_name"])
        io.require(c["skill_name"] in skills and c["case_type"] in CASE_TYPES,
                   "Case is outside selected skill or declared case type")
        for k in (k for k in c if k.endswith("_sha256")):
            io.pin(c[k], k)
        prep.exact_int(c["reviewed_tool_count"], 0, 100, "declared reviewed tool count")
    bundles.unique(cases, "case_id", "shadow case")
    io.require(len({(c["skill_name"], c["task_sha256"]) for c in cases}) == len(cases),
               "Duplicate exact task for selected skill")
    require_same(cases, sorted(cases, key=lambda c: c["skill_name"] + "|" + c["case_id"]),
                 "Noncanonical reviewed case population")
    for name in skills:
        io.require(any(c["skill_name"] == name and c["case_type"] == "representative" for c in cases),
                   "Each selected skill requires a reviewed representative case")
    counts = {k: sum(c["case_type"] == k for c in cases) for k in CASE_TYPES}
    require_same(roster["declared_case_type_counts"], counts, "Declared case type counts differ")
    return cases


def inspect_roster(roster, expected, handoff, handoff_pin, checked, audit, audit_pin):
    io.require(len(io.canonical(roster)) < io.MAX_FILE, "Selected roster exceeds local byte budget")
    io.verify(roster, expected, ROSTER, "roster_sha256")
    io.exact(roster, ROSTER_FIELDS, "selected native shadow roster")
    inspect_handoff(handoff, handoff_pin)
    bundles.require_false(roster, (*FLAGS, "project_change_performed", "includes_private_instruction_text",
                                   "other_project_material_included"))
    io.require(roster["separate_private_originals_required"] is True and roster["shadow_design_only"] is True,
               "Expected separate private original case design")
    bundles.opaque(roster["reviewer_id"], "case roster reviewer")
    for k in ("review_record_sha256", "mixed_fleet_report_sha256", "following_checkpoint_sha256",
              "following_capture_sha256", "project_binding_sha256", "intake_sha256"):
        io.pin(roster[k], k)
    info = checked.inspection
    io.require(roster["shadow_design_handoff_sha256"] == handoff_pin
               and roster["mixed_fleet_report_sha256"] == handoff["mixed_fleet_report_sha256"]
               and roster["following_checkpoint_sha256"] == handoff["following_checkpoint_sha256"]
               and roster["project_id"] == handoff["project_id"] == info["project_id"]
               and roster["client"] == info["client"] == "claude_code"
               and roster["bundle_sha256"] == info["bundle_sha256"]
               and roster["collection_handoff_sha256"] == info["handoff_sha256"]
               and roster["intake_sha256"] == info["intake_sha256"]
               and roster["following_audit_sha256"] == audit_pin,
               "Selected shadow case roster lineage differs")
    prep.validate_audit_document(checked, audit, audit_pin)
    io.require(roster["project_binding_sha256"] == audit["project_binding_sha256"],
               "Exact selected declared project binding differs")
    skills = roster["skills"]
    io.require(isinstance(skills, list) and len(skills) == len(handoff["rows"])
               and type(roster["selected_skill_count"]) is int
               and roster["selected_skill_count"] == len(skills), "Selected shadow skill population differs")
    packages = batch.by_pin(checked)
    audited = {r["package_sha256"]: r for r in audit["rows"]}
    for r, h in zip(skills, handoff["rows"]):
        io.exact(r, SKILL_FIELDS, "selected exact roster skill")
        bundles.skill_name(r["skill_name"])
        for k in (k for k in r if k.endswith("_sha256")):
            io.pin(r[k], k)
        prep.exact_int(r["desired_skill_bytes"], 1, 256 * 1024, "desired skill bytes")
        package = packages.get(r["desired_package_sha256"])
        observed = audited.get(r["desired_package_sha256"])
        io.require(package is not None and observed is not None
                   and r["skill_name"] == h["skill_name"] == package.row["skill_name"]
                   and r["desired_package_sha256"] == h["desired_package_sha256"]
                   and r["case_selection_review_sha256"] == h["case_selection_review_sha256"]
                   and h["following_audit_sha256"] == audit_pin
                   and h["following_capture_sha256"] == roster["following_capture_sha256"]
                   and r["archive_file_sha256"] == package.row["archive_file_sha256"]
                   and r["inspection_sha256"] == package.row["inspection_sha256"]
                   and r["desired_skill_sha256"] == package.skill_member["sha256"]
                   and r["desired_skill_bytes"] == package.skill_member["bytes"]
                   and observed["state"] == "exact_desired_skill_bytes_present"
                   and observed["current_skill_sha256"] == r["desired_skill_sha256"]
                   and observed["current_skill_bytes"] == r["desired_skill_bytes"],
                   "Exact selected reviewed roster skill differs")
    bundles.unique(skills, "skill_name", "selected shadow roster skill")
    inspect_cases(roster, {r["skill_name"] for r in skills})
    return roster


def load_basis(roster_path, roster_pin, handoff_path, handoff_pin, bundle_path, project, case_id):
    root = io.real_directory(project)
    io.disjoint(root, io.path_value(roster_path), io.path_value(handoff_path), io.path_value(bundle_path))
    roster = io.read_json(roster_path)
    io.verify(roster, roster_pin, ROSTER, "roster_sha256")
    handoff = io.read_json(handoff_path)
    checked = bundles.read_bundle_file(bundle_path, roster["bundle_sha256"], roster["collection_handoff_sha256"])
    bundles.require_intake(checked, roster["intake_sha256"])
    audit = bundles.audit_project(bundle_path, roster["bundle_sha256"], roster["collection_handoff_sha256"],
                                  roster["intake_sha256"], root, confirmed=True)
    inspect_roster(roster, roster_pin, handoff, handoff_pin, checked, audit, roster["following_audit_sha256"])
    bundles.opaque(case_id, "selected case")
    case = next((c for c in roster["cases"] if c["case_id"] == case_id), None)
    io.require(case is not None, "Select an exact retained reviewed case")
    skill = next(r for r in roster["skills"] if r["skill_name"] == case["skill_name"])
    return CaseBasis(roster, handoff, audit, checked, case, skill,
                     batch.by_pin(checked)[skill["desired_package_sha256"]], root)


def read_case_originals(ctx, task_path, policy_path, tools_path):
    task_raw = io.read_file(task_path, 128 * 1024)
    task = task_raw.decode("utf-8", errors="strict")
    name = ctx.skill["skill_name"]
    io.require(0 < len(task.encode("utf-16-le")) // 2 <= 32000
               and not any(ord(c) < 32 or ord(c) == 127 for c in task)
               and (task == "/" + name or task.startswith("/" + name + " ")),
               "Use the exact reviewed one-line manual slash command")
    policy_raw = io.read_file(policy_path)
    tools = io.read_json(tools_path)
    io.require(isinstance(tools, list) and len(tools) <= 100
               and all(isinstance(n, str) and TOOL.fullmatch(n) and not n.startswith("--") for n in tools)
               and len(set(tools)) == len(tools), "Invalid exact reviewed tool name inventory")
    tools = sorted(tools)
    case = ctx.case
    io.require(io.sha(task_raw) == case["task_sha256"]
               and io.sha(policy_raw) == case["policy_record_sha256"]
               and io.sha(io.canonical(tools)) == case["reviewed_tool_names_sha256"]
               and len(tools) == case["reviewed_tool_count"],
               "Exact original reviewed task, policy or tool inventory differs")
    return tools


def expected_setup(ctx):
    original = batch.expected_install_receipt(ctx.package)
    body = {k: v for k, v in original.items() if k not in ("format", "receipt_sha256")}
    return io.seal(individual.FORMAT, {**body, "operation": "review"}, "receipt_sha256")


def resolve_node(value):
    resolved = shutil.which(value)
    io.require(resolved is not None, "Select an existing trusted Node executable")
    node = Path(resolved).resolve(strict=True)
    io.require(node.is_file(), "Select an existing trusted Node executable")
    return node


def plan_tag(plan, domain, value):
    return io.sha(io.canonical([plan["capture_id"], domain, value]))


def inspect_observation_plan(ctx, plan, setup_file_pin, setup, tools, version):
    io.exact(plan, PLAN_FIELDS, "original observation plan")
    io.verify(plan, plan["plan_sha256"], OBSERVATION_PLAN, "plan_sha256")
    io.require(isinstance(plan["capture_id"], str) and UUID.fullmatch(plan["capture_id"]),
               "Invalid opaque observation capture ID")
    io.require(isinstance(version, str) and VERSION.fullmatch(version)
               and plan["declared_client_version"] == version
               and plan["client"] == "claude_code", "Declared observation client version differs")
    for k in (k for k in PLAN_FIELDS if k.endswith("_sha256")):
        io.pin(plan[k], k)
    io.require(plan["setup_receipt_sha256"] == setup["receipt_sha256"]
               and plan["setup_file_sha256"] == setup_file_pin
               and plan["package_sha256"] == setup["package_sha256"]
               and plan["packet_sha256"] == setup["packet_sha256"]
               and plan["proposal_sha256"] == setup["proposal_sha256"]
               and plan["skill_sha256"] == setup["skill_sha256"]
               and plan["skill_name"] == ctx.skill["skill_name"]
               and plan["project_tag_sha256"] == plan_tag(plan, "project", str(ctx.root))
               and plan["task_sha256"] == ctx.case["task_sha256"]
               and plan["policy_record_sha256"] == ctx.case["policy_record_sha256"]
               and plan["reviewed_tool_tags"] == sorted(plan_tag(plan, "tool", n) for n in tools)
               and plan["expected_hook_types"] == list(HOOKS),
               "Original observation plan differs from exact reviewed case or local project")
    prep.exact_int(plan["prepared_at_ms"], 0, 8640000000000000, "declared observation preparation time")
    bundles.require_false(plan, ("execution_authorized", "client_permissions_verified", "provider_attestation_verified"))
    return plan


def expected_hook_fragment(capture, plan, node):
    command, script, capture_path = str(node), str(SCRIPT), str(capture)
    for value in (command, script, capture_path):
        io.require(not any(ord(c) < 32 or ord(c) == 127 or c == "$" for c in value),
                   "Use unambiguous local hook paths")
    return {"hooks": {kind: [{"hooks": [{
        "type": "command", "command": command,
        "args": [script, "observe", "--capture", capture_path, "--plan-pin", plan["plan_sha256"]],
        "timeout": 10,
    }]}] for kind in HOOKS}}


def inspect_capture(ctx, capture, setup, setup_file_pin, tools, version, node):
    capture = io.real_directory(capture)
    io.require({p.name for p in capture.iterdir()} == {"plan.json", "private-config.json", "hook-fragment.json", "events"},
               "Observation capture is not an exact fresh preparation")
    events = io.real_directory(capture / "events")
    io.require(not any(events.iterdir()), "Observation already contains events")
    plan_raw = io.read_file(capture / "plan.json", 64 * 1024)
    plan = inspect_observation_plan(ctx, io.decode_json(plan_raw), setup_file_pin, setup, tools, version)
    require_same(io.read_json(capture / "private-config.json", 64 * 1024),
                 {"project_path": str(ctx.root), "plan_sha256": plan["plan_sha256"]},
                 "Original private observation configuration differs")
    hook_raw = io.read_file(capture / "hook-fragment.json", 64 * 1024)
    require_same(io.decode_json(hook_raw), expected_hook_fragment(capture, plan, node),
                 "Generated local hook fragment differs from exact observational commands")
    return plan, io.sha(plan_raw), io.sha(hook_raw)


def prepared_document(ctx, stage, setup, setup_file_pin, plan, plan_file_pin, hook_file_pin):
    roster, case, skill = ctx.roster, ctx.case, ctx.skill
    return io.seal(PREPARATION, {
        "roster_sha256": roster["roster_sha256"], "shadow_design_handoff_sha256": roster["shadow_design_handoff_sha256"],
        "project_id": roster["project_id"], "bundle_sha256": roster["bundle_sha256"],
        "following_audit_sha256": roster["following_audit_sha256"],
        "following_capture_sha256": roster["following_capture_sha256"],
        "project_binding_sha256": roster["project_binding_sha256"], "case_id": case["case_id"],
        "case_review_sha256": case["case_review_sha256"], "case_type": case["case_type"],
        "skill_name": skill["skill_name"], "package_sha256": skill["desired_package_sha256"],
        "skill_sha256": skill["desired_skill_sha256"], "stage": stage, "setup_receipt": setup,
        "setup_receipt_sha256": setup["receipt_sha256"], "setup_file_sha256": setup_file_pin,
        "observation_plan": plan, "observation_plan_sha256": plan["plan_sha256"],
        "observation_plan_file_sha256": plan_file_pin, "hook_fragment_file_sha256": hook_file_pin,
        "task_sha256": case["task_sha256"], "policy_record_sha256": case["policy_record_sha256"],
        "reviewed_tool_names_sha256": case["reviewed_tool_names_sha256"],
        "reviewed_tool_count": case["reviewed_tool_count"], "review_rubric_sha256": case["review_rubric_sha256"],
        "source_check_spec_sha256": case["source_check_spec_sha256"],
        "exact_selected_project_audit_rechecked": True, "fresh_read_only_setup_review_performed": True,
        "native_observation_preparation_performed": True, "client_started": False,
        "settings_modified": False, "project_change_performed": False,
        "original_case_files_included": False, "includes_private_instruction_text": False,
        "coordinator_full_private_review_reconstructed": False, **flags(),
    }, "preparation_sha256")


def original_paths(roster_path, handoff_path, bundle_path, task_path, policy_path, tools_path):
    return tuple(io.path_value(p) for p in (roster_path, handoff_path, bundle_path, task_path, policy_path, tools_path))


def recheck_basis(ctx, *basis_args):
    current = load_basis(*basis_args)
    require_same(current.roster, ctx.roster, "Original reviewed roster changed")
    require_same(current.handoff, ctx.handoff, "Original shadow design handoff changed")
    require_same(current.audit, ctx.audit, "Complete selected project state changed")
    return current


def prepare(roster_path, roster_pin, handoff_path, handoff_pin, bundle_path, project, case_id,
            task_path, policy_path, tools_path, client_version, destination, *,
            node_executable="node", confirmed=False):
    io.require(confirmed is True, "Explicit isolated shadow preparation-only review required")
    io.require(isinstance(client_version, str) and VERSION.fullmatch(client_version), "Declare an exact client version")
    basis_args = (roster_path, roster_pin, handoff_path, handoff_pin, bundle_path, project, case_id)
    ctx = load_basis(*basis_args)
    destination = io.path_value(destination)
    io.disjoint(ctx.root, destination, *original_paths(roster_path, handoff_path, bundle_path, task_path, policy_path, tools_path))
    tools = read_case_originals(ctx, task_path, policy_path, tools_path)
    node = resolve_node(node_executable)
    folder = io.new_directory(destination)
    io.write_json(folder / "before-audit.json", ctx.audit)
    packages = io.new_directory(folder / "packages")
    stage = batch.stage_package(ctx.package, packages)
    pin = ctx.skill["desired_package_sha256"]
    package = packages / pin / "package"
    recheck_basis(ctx, *basis_args)
    setup = individual.operate("review", package, pin, ctx.root, confirm_isolated=True)
    require_same(setup, expected_setup(ctx), "Exact fresh read-only setup review differs")
    setup_path = io.write_json(folder / "setup-receipt.json", setup)
    setup_pin = io.sha(io.read_file(setup_path))
    capture = folder / "capture"
    args = [str(node), str(SCRIPT), "prepare", "--capture", str(capture),
            "--project", str(ctx.root), "--setup", str(setup_path), "--setup-pin", setup["receipt_sha256"],
            "--task", str(io.path_value(task_path)), "--policy", str(io.path_value(policy_path)),
            "--client-version", client_version, "--confirm-isolated"]
    for name in tools:
        args.extend(("--reviewed-tool", name))
    # Fixed local repository script, no shell, no user-supplied command or
    # client startup. The existing observer writes only the private capture.
    result = subprocess.run(args, check=True, capture_output=True, timeout=30)
    summary = io.decode_json(result.stdout, 64 * 1024)
    plan, plan_file_pin, hook_file_pin = inspect_capture(ctx, capture, setup, setup_pin, tools, client_version, node)
    require_same(summary, {
        "plan_sha256": plan["plan_sha256"], "skill_sha256": plan["skill_sha256"],
        "setup_file_sha256": plan["setup_file_sha256"], "task_sha256": plan["task_sha256"],
        "policy_record_sha256": plan["policy_record_sha256"],
        "settings_modified": False, "client_started": False, "execution_authorized": False,
    }, "Existing native observation preparation output differs")
    recheck_basis(ctx, *basis_args)
    require_same(read_case_originals(ctx, task_path, policy_path, tools_path), tools,
                 "Original reviewed case files changed")
    require_same(batch.verify_staged_package(ctx.package, packages / pin), stage,
                 "Exact private selected staged package changed")
    receipt = prepared_document(ctx, stage, setup, setup_pin, plan, plan_file_pin, hook_file_pin)
    io.write_json(folder / "case-preparation.json", receipt)
    io.sync_directory(folder)
    return receipt


def verify_preparation(roster_path, roster_pin, handoff_path, handoff_pin, bundle_path, project, case_id,
                       task_path, policy_path, tools_path, client_version, directory, preparation_pin, *,
                       node_executable="node", confirmed=False):
    io.require(confirmed is True, "Explicit read-only fresh shadow preparation verification required")
    basis_args = (roster_path, roster_pin, handoff_path, handoff_pin, bundle_path, project, case_id)
    ctx = load_basis(*basis_args)
    folder = io.real_directory(directory)
    io.disjoint(ctx.root, folder, *original_paths(roster_path, handoff_path, bundle_path, task_path, policy_path, tools_path))
    io.require({p.name for p in folder.iterdir()} == PRIVATE_FILES, "Unexpected private shadow preparation inventory")
    require_same(io.read_json(folder / "before-audit.json"), ctx.audit, "Exact original before audit differs")
    tools = read_case_originals(ctx, task_path, policy_path, tools_path)
    node = resolve_node(node_executable)
    packages = io.real_directory(folder / "packages")
    pin = ctx.skill["desired_package_sha256"]
    io.require({p.name for p in packages.iterdir()} == {pin}, "Unexpected private selected package inventory")
    stage = batch.verify_staged_package(ctx.package, packages / pin)
    setup_raw = io.read_file(folder / "setup-receipt.json")
    setup = io.decode_json(setup_raw)
    require_same(setup, expected_setup(ctx), "Exact retained original read-only setup receipt differs")
    current_setup = individual.operate("review", packages / pin / "package", pin, ctx.root, confirm_isolated=True)
    require_same(current_setup, setup, "Current read-only setup review differs")
    plan, plan_file_pin, hook_file_pin = inspect_capture(ctx, folder / "capture", setup, io.sha(setup_raw), tools,
                                                        client_version, node)
    receipt = io.read_json(folder / "case-preparation.json")
    io.verify(receipt, preparation_pin, PREPARATION, "preparation_sha256")
    require_same(receipt, prepared_document(ctx, stage, setup, io.sha(setup_raw), plan, plan_file_pin, hook_file_pin),
                 "Exact retained fresh shadow case preparation differs")
    recheck_basis(ctx, *basis_args)
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    for mode in ("prepare", "verify-preparation"):
        cmd = sub.add_parser(mode)
        for arg in ("roster", "roster-sha256", "handoff", "handoff-sha256", "bundle", "project",
                    "case-id", "task", "policy", "tools", "client-version", "directory"):
            cmd.add_argument("--" + arg, required=True)
        cmd.add_argument("--node-executable", default="node")
        cmd.add_argument("--confirm-isolated-preparation-only", action="store_true", required=True)
        if mode == "verify-preparation":
            cmd.add_argument("--preparation-sha256", required=True)
    args = parser.parse_args(argv)
    common = (args.roster, args.roster_sha256, args.handoff, args.handoff_sha256, args.bundle, args.project,
              args.case_id, args.task, args.policy, args.tools, args.client_version, args.directory)
    options = dict(node_executable=args.node_executable, confirmed=args.confirm_isolated_preparation_only)
    try:
        if args.mode == "prepare":
            result = prepare(*common, **options)
        else:
            result = verify_preparation(*common, args.preparation_sha256, **options)
        print(io.canonical(result).decode("utf-8"))
    except ERRORS:
        parser.exit(2, "Native shadow case preparation refused. Check exact original reviewed pins, selected project audit, case files, and new private capture destination. Incomplete private output may remain; no client or task was started.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
