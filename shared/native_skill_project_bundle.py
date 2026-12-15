"""Inspect and export a purpose-limited selected native skill project bundle.

This is the offline counterpart of the browser-local project skill handoff.
It verifies the exact original OWG ZIPs and the selected project population
without needing the sender's private library. It can write original archives
only to a NEW directory outside a live project, and inspect only the exact
selected Claude Code skill paths. It never installs, invokes, upgrades,
removes a skill, changes permissions or contacts an external service.
"""
from __future__ import annotations

import argparse
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import native_skill_local_io as io
from . import ai_skill_archive_intake as zip_intake

BUNDLE = "openworkgraph.native-skill-project-bundle.v1"
HANDOFF = "openworkgraph.native-skill-collection-handoff.v1"
INTAKE = "openworkgraph.native-skill-project-bundle-intake.v1"
AUDIT = "openworkgraph.native-skill-project-file-audit.v1"
EXPORT = "openworkgraph.native-skill-project-bundle-export.v1"
MAX_BYTES = 8 * 1024 * 1024 - 1
MAX_PACKAGES = 40
NAME = re.compile(r"[a-z](?:[a-z0-9-]{0,62}[a-z0-9])?\Z")
LABEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}\Z")
CLIENTS = {"claude_code", "chatgpt", "claude_chat", "other_manual"}
SAFETY = (
    "execution_authorized", "deployment_verified", "client_permissions_verified",
    "external_sharing_authorized", "source_authenticity_verified",
)
HANDOFF_FALSE = (
    "original_private_package_bytes_included", "project_identity_verified",
    "actual_installed_version_verified", "deployment_verified", "execution_authorized",
    "external_sharing_authorized", "actual_client_setup_verified", "client_permissions_verified",
)
ROW_FIELDS = {
    "package_sha256", "archive_file_sha256", "inspection_sha256", "skill_name",
    "version_label", "assignment_review_sha256", "archive_filename",
}
AUDIT_STATES = (
    "exact_desired_skill_bytes_present", "missing_skill", "different_skill_bytes",
    "unexpected_skill_directory_contents", "unsafe_or_unreadable_skill_path", "client_not_supported",
)


@dataclass(frozen=True)
class CheckedPackage:
    row: dict[str, Any]
    manifest: dict[str, Any]
    archive: bytes
    inspection: dict[str, Any]

    @property
    def skill_member(self):
        return self.manifest["files"][f"claude/{self.row['skill_name']}/SKILL.md"]


@dataclass(frozen=True)
class CheckedBundle:
    handoff: dict[str, Any]
    inspection: dict[str, Any]
    packages: tuple[CheckedPackage, ...]


def safety():
    return dict.fromkeys(SAFETY, False)


def require_false(document, keys):
    io.require(all(document.get(k) is False for k in keys),
               "Unexpected project artifact authority assertion")


def document_budget(document):
    io.require(len(io.canonical(document)) <= MAX_BYTES,
               "Selected project bundle exceeds local byte budget")


def opaque(value, label):
    io.require(isinstance(value, str) and LABEL.fullmatch(value),
               "Use an opaque " + label)
    return value


def skill_name(value):
    io.require(isinstance(value, str) and NAME.fullmatch(value) and "--" not in value,
               "Invalid existing native skill name")
    return value


def expected_archive_filename(row):
    name = skill_name(row["skill_name"])
    pin = io.pin(row["package_sha256"])
    return f"owg-{name}-{pin[:16]}.zip"


def unique(rows, key, label):
    values = [r[key] for r in rows]
    io.require(len(set(values)) == len(values), "Duplicate " + label)


def validate_handoff(handoff, expected):
    io.verify(handoff, expected, HANDOFF, "handoff_sha256")
    io.exact(handoff, {"format", "library_sha256", "project_id", "client", "environment",
                        "packages", "package_selection_only", "handoff_sha256", *HANDOFF_FALSE},
             "standalone selected project handoff")
    io.pin(handoff["library_sha256"], "sender library pin")
    opaque(handoff["project_id"], "declared project label")
    io.require(handoff["client"] in CLIENTS and handoff["environment"] == "isolated_shadow"
               and handoff["package_selection_only"] is True, "Unsupported selected project scope")
    require_false(handoff, HANDOFF_FALSE)
    rows = handoff["packages"]
    io.require(isinstance(rows, list) and 1 <= len(rows) <= MAX_PACKAGES,
               "Invalid selected project package population")
    for row in rows:
        io.exact(row, ROW_FIELDS, "selected project package")
        for field in ("package_sha256", "archive_file_sha256", "inspection_sha256",
                      "assignment_review_sha256"):
            io.pin(row[field], field)
        skill_name(row["skill_name"])
        opaque(row["version_label"], "declared version label")
        io.require(row["archive_filename"] == expected_archive_filename(row),
                   "Unexpected portable archive filename")
    unique(rows, "package_sha256", "selected package pin")
    unique(rows, "skill_name", "selected native skill name")
    unique(rows, "archive_filename", "selected archive filename")
    io.require(rows == sorted(rows, key=lambda r: r["skill_name"]),
               "Noncanonical selected project package order")
    return handoff


def restore_package(row, entry):
    io.exact(entry, {"package_sha256", "material"}, "original selected package material")
    io.require(entry["package_sha256"] == row["package_sha256"],
               "Project bundle material substitution or reordering")
    material = entry["material"]
    io.exact(material, {"manifest", "rendered_files"}, "original native archive material")
    manifest = material["manifest"]
    io.require(isinstance(manifest, dict) and manifest.get("name") == row["skill_name"],
               "Selected package name differs")
    name = row["skill_name"]
    paths = zip_intake.expected_members(name)
    io.exact(material["rendered_files"], paths - {"manifest.json"}, "exact original rendered files")
    members = {"manifest.json": io.canonical(manifest)}
    for path in paths - {"manifest.json"}:
        text = material["rendered_files"][path]
        io.require(isinstance(text, str) and 0 < len(text) <= zip_intake.MAX_BYTES,
                   "Invalid original rendered file")
        members[path] = text.encode("utf-8", errors="strict")
    zip_intake.validate_material(manifest, row["package_sha256"], members)
    raw = zip_intake.canonical_archive(members)
    restored_manifest, restored_members = zip_intake.read_archive(
        raw, row["archive_file_sha256"], row["package_sha256"])
    io.require(restored_manifest == manifest and restored_members == members,
               "Exact original archive recomputation differs")
    inspection = zip_intake.inspection(manifest, members, raw, row["archive_file_sha256"])
    io.require(inspection["inspection_sha256"] == row["inspection_sha256"],
               "Exact original archive inspection differs")
    return CheckedPackage(row=dict(row), manifest=manifest, archive=raw, inspection=inspection)


def inspect_bundle(bundle, bundle_pin, handoff_pin):
    document_budget(bundle)
    io.verify(bundle, bundle_pin, BUNDLE, "bundle_sha256")
    io.exact(bundle, {
        "format", "handoff", "handoff_sha256", "materials", "contains_private_reviewed_instructions",
        "other_project_material_included", "full_library_included", "approval_transferred",
        "installation_performed", *SAFETY, "bundle_sha256",
    }, "purpose-limited project skill bundle")
    io.require(bundle["handoff_sha256"] == handoff_pin
               and bundle["contains_private_reviewed_instructions"] is True,
               "Original project handoff pin or privacy declaration differs")
    require_false(bundle, ("other_project_material_included", "full_library_included",
                          "approval_transferred", "installation_performed", *SAFETY))
    handoff = validate_handoff(bundle["handoff"], handoff_pin)
    materials = bundle["materials"]
    io.require(isinstance(materials, list) and len(materials) == len(handoff["packages"]),
               "Bundle material population differs from exact handoff")
    packages = tuple(restore_package(row, entry) for row, entry in zip(handoff["packages"], materials))
    inspection = io.seal(INTAKE, {
        "bundle_sha256": bundle_pin, "handoff_sha256": handoff_pin,
        "project_id": handoff["project_id"], "client": handoff["client"],
        "selected_package_count": len(packages),
        "packages": [{
            **{k: package.row[k] for k in (
                "skill_name", "package_sha256", "archive_file_sha256", "inspection_sha256", "archive_filename")},
            "archive_bytes": len(package.archive),
            "exact_original_archive_verified": True,
        } for package in packages],
        "exact_selected_population_verified": True,
        "sender_full_library_verified": False, "project_identity_verified": False,
        "actual_installed_version_verified": False, "installation_performed": False,
        **safety(),
    }, "intake_sha256")
    return CheckedBundle(handoff=handoff, inspection=inspection, packages=packages)


def read_bundle_file(path, bundle_pin, handoff_pin):
    return inspect_bundle(io.read_json(path, io.MAX_FILE), bundle_pin, handoff_pin)


def require_intake(checked, expected):
    io.pin(expected, "independently retained bundle inspection pin")
    io.require(checked.inspection["intake_sha256"] == expected,
               "Original project bundle inspection differs")


def export_receipt(checked):
    inspection = checked.inspection
    return io.seal(EXPORT, {
        "bundle_sha256": inspection["bundle_sha256"],
        "handoff_sha256": inspection["handoff_sha256"],
        "intake_sha256": inspection["intake_sha256"],
        "project_id": inspection["project_id"], "client": inspection["client"],
        "exported_package_count": len(checked.packages),
        "archives": [{
            "archive_filename": package.row["archive_filename"],
            "archive_file_sha256": package.row["archive_file_sha256"],
            "archive_bytes": len(package.archive),
            "package_sha256": package.row["package_sha256"],
        } for package in checked.packages],
        "exact_original_archive_bytes_checked": True,
        "extraction_performed": False, "installation_performed": False,
        "actual_installed_version_verified": False, **safety(),
    }, "export_sha256")


def export_archives(bundle_path, bundle_pin, handoff_pin, intake_pin, destination, *, confirmed=False):
    io.require(confirmed is True, "Explicit PRIVATE selected project archive export required")
    checked = read_bundle_file(bundle_path, bundle_pin, handoff_pin)
    require_intake(checked, intake_pin)
    root = io.new_directory(destination)
    # Only the predetermined safe filenames from the exact selected population.
    # No generic unzip, client setup or filesystem access outside this new folder.
    for package in checked.packages:
        path = io.write_new(root / package.row["archive_filename"], package.archive)
        io.require(io.read_file(path, zip_intake.MAX_ARCHIVE) == package.archive,
                   "Exported original archive bytes differ")
    io.write_json(root / "handoff.json", checked.handoff)
    io.write_json(root / "intake.json", checked.inspection)
    receipt = export_receipt(checked)
    io.write_json(root / "export-receipt.json", receipt)
    io.sync_directory(root)
    return receipt


def verify_export(bundle_path, bundle_pin, handoff_pin, intake_pin, destination, export_pin):
    checked = read_bundle_file(bundle_path, bundle_pin, handoff_pin)
    require_intake(checked, intake_pin)
    root = io.real_directory(destination)
    names = {p.row["archive_filename"] for p in checked.packages}
    io.require({p.name for p in root.iterdir()} == names | {"handoff.json", "intake.json", "export-receipt.json"},
               "Exported selected project archive inventory differs")
    io.require(io.read_json(root / "handoff.json") == checked.handoff
               and io.read_json(root / "intake.json") == checked.inspection,
               "Exported project lineage differs")
    for package in checked.packages:
        path = root / package.row["archive_filename"]
        io.require(io.read_file(path, zip_intake.MAX_ARCHIVE) == package.archive,
                   "Exported selected original archive bytes differ")
    receipt = io.read_json(root / "export-receipt.json")
    io.verify(receipt, export_pin, EXPORT, "export_sha256")
    io.require(receipt == export_receipt(checked), "Original export receipt differs")
    return receipt


def project_binding(root, bundle_pin):
    root = io.real_directory(root)
    st = root.lstat()
    return io.sha(io.canonical({
        "local_path": str(root), "device": st.st_dev,
        "inode": st.st_ino, "bundle_sha256": bundle_pin,
    }))


def state(package, status, current=None):
    io.require(status in AUDIT_STATES, "Unexpected project audit state")
    desired = package.skill_member
    return {
        "skill_name": package.row["skill_name"], "package_sha256": package.row["package_sha256"],
        "desired_skill_sha256": desired["sha256"], "desired_skill_bytes": desired["bytes"],
        "state": status, "current_skill_sha256": io.sha(current) if current is not None else None,
        "current_skill_bytes": len(current) if current is not None else None,
    }


def audit_selected_skill(root, package):
    # Only the three fixed ancestor names and selected skill name are touched.
    # Never enumerate unrelated installed skills or read settings/credentials.
    target = root
    try:
        for component in (".claude", "skills", package.row["skill_name"]):
            target = target / component
            if not io.present(target):
                return state(package, "missing_skill")
            target = io.real_directory(target)
        contents = {p.name for p in target.iterdir()}
        if not contents:
            return state(package, "missing_skill")
        if contents != {"SKILL.md"}:
            return state(package, "unexpected_skill_directory_contents")
        actual = io.read_file(target / "SKILL.md", io.MAX_FILE)
        desired = package.skill_member
        matches = io.sha(actual) == desired["sha256"] and len(actual) == desired["bytes"]
        return state(package, "exact_desired_skill_bytes_present" if matches else "different_skill_bytes", actual)
    except (ValueError, TypeError, OSError):
        return state(package, "unsafe_or_unreadable_skill_path")


def audit_project(bundle_path, bundle_pin, handoff_pin, intake_pin, project=None, *, confirmed=False):
    io.require(confirmed is True, "Explicit read-only isolated project audit required")
    checked = read_bundle_file(bundle_path, bundle_pin, handoff_pin)
    require_intake(checked, intake_pin)
    client = checked.handoff["client"]
    if client == "claude_code":
        io.require(project is not None, "Select an existing real isolated project directory")
        root = io.real_directory(project)
        binding = project_binding(root, bundle_pin)
        rows = [audit_selected_skill(root, package) for package in checked.packages]
        io.require(project_binding(root, bundle_pin) == binding,
                   "Selected project identity changed during read-only audit")
    else:
        io.require(project is None, "No filesystem project path for unsupported manual client")
        binding = None
        rows = [state(package, "client_not_supported") for package in checked.packages]
    return io.seal(AUDIT, {
        "bundle_sha256": bundle_pin, "handoff_sha256": handoff_pin,
        "intake_sha256": intake_pin, "project_id": checked.handoff["project_id"],
        "client": client, "project_binding_sha256": binding,
        "selected_package_count": len(rows), "rows": rows,
        "state_counts": {s: sum(r["state"] == s for r in rows) for s in AUDIT_STATES},
        "project_files_read_only": True, "unrelated_skill_inventory_inspected": False,
        "actual_installed_version_verified": False, "project_identity_verified": False,
        "client_discovery_verified": False, "skill_invocation_verified": False,
        "installation_performed": False, **safety(),
    }, "audit_sha256")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    for mode in ("inspect", "export", "verify-export", "audit-project"):
        command = sub.add_parser(mode)
        command.add_argument("--bundle", required=True)
        command.add_argument("--bundle-sha256", required=True)
        command.add_argument("--handoff-sha256", required=True)
        if mode != "inspect":
            command.add_argument("--intake-sha256", required=True)
        if mode in ("export", "verify-export"):
            command.add_argument("--directory", required=True)
        if mode == "export":
            command.add_argument("--confirm-private-export", action="store_true", required=True)
        if mode == "verify-export":
            command.add_argument("--export-sha256", required=True)
        if mode == "audit-project":
            command.add_argument("--project")
            command.add_argument("--confirm-read-only-isolated-audit", action="store_true", required=True)
    args = parser.parse_args(argv)
    try:
        common = (args.bundle, args.bundle_sha256, args.handoff_sha256)
        if args.mode == "inspect":
            result = read_bundle_file(*common).inspection
        elif args.mode == "export":
            result = export_archives(*common, args.intake_sha256, args.directory,
                                     confirmed=args.confirm_private_export)
        elif args.mode == "verify-export":
            result = verify_export(*common, args.intake_sha256, args.directory, args.export_sha256)
        else:
            result = audit_project(*common, args.intake_sha256, args.project,
                                   confirmed=args.confirm_read_only_isolated_audit)
        print(io.canonical(result).decode("utf-8"))
    except (ValueError, TypeError, KeyError, AttributeError, OSError, RecursionError, OverflowError):
        parser.exit(2, "Native project bundle refused. Verify exact retained pins, selected scope and local paths. Inspect incomplete exports manually; no installation or invocation was performed.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
