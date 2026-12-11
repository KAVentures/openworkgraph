"""Exact intake of the original OWG-produced native shadow skill ZIP.

Only the deterministic three-member stored ZIP from ai_skill_archive is
supported. No generic extractall, arbitrary path, symlink or extra member.
"""
from __future__ import annotations

import argparse
from io import BytesIO
import re
import struct
from zipfile import ZIP_STORED, BadZipFile, ZipFile, ZipInfo

from . import native_skill_local_io as io
from . import ai_skill_stage as staging
from . import ai_skill_project_install as install
from .ai_skill_archive import MAX_BYTES

INSPECTION = "openworkgraph.native-skill-archive-inspection.v1"
EXTRACTION = "openworkgraph.native-skill-archive-extraction.v1"
FORMAT = "openworkgraph.ai-shadow-skill-package.v1"
MAX_ARCHIVE = MAX_BYTES + 4096
FIELDS = {
    "format", "name", "packet_sha256", "proposal_sha256", "structural_review_sha256",
    "draft_sha256", "review_note_sha256", "selected_option_index", "selected_environment",
    "files", "mode", "semantic_correctness_verified", "deployment_verified",
    "client_permissions_verified", "execution_authorized", "package_sha256",
}
AUTHORITY = (
    "semantic_correctness_verified", "deployment_verified",
    "client_permissions_verified", "execution_authorized",
)
ENVIRONMENTS = {"cloud_model", "local_model", "hybrid", "deterministic", "human"}
NAME = re.compile(r"[a-z](?:[a-z0-9-]{0,62}[a-z0-9])?\Z")


def expected_members(name):
    io.require(isinstance(name, str) and NAME.fullmatch(name) and "--" not in name,
               "Invalid native skill name")
    return {"manifest.json", "CHATGPT_INSTRUCTIONS.md", f"claude/{name}/SKILL.md"}


def validate_material(manifest, package_pin, members):
    """Validate all exact current package members before any write."""
    io.exact(manifest, FIELDS, "reviewed shadow manifest")
    io.verify(manifest, package_pin, FORMAT, "package_sha256")
    io.require(manifest["mode"] == "shadow_only"
               and all(manifest[k] is False for k in AUTHORITY),
               "Expected unapproved shadow-only package")
    for key in FIELDS:
        if key.endswith("_sha256"):
            io.pin(manifest[key], key)
    io.require(type(manifest["selected_option_index"]) is int
               and 0 <= manifest["selected_option_index"] <= 1000
               and manifest["selected_environment"] in ENVIRONMENTS,
               "Invalid reviewed option")
    name = manifest["name"]
    paths = expected_members(name)
    io.require(isinstance(members, dict) and set(members) == paths,
               "Unexpected package member inventory")
    io.require(all(isinstance(raw, bytes) and 0 < len(raw) <= MAX_BYTES for raw in members.values())
               and sum(map(len, members.values())) <= MAX_BYTES,
               "Package exceeds exact byte budget")
    io.require(members["manifest.json"] == io.canonical(manifest),
               "Expected exact canonical original package manifest")
    io.exact(manifest["files"], paths - {"manifest.json"}, "reviewed package file inventory")
    for path in paths - {"manifest.json"}:
        entry = manifest["files"][path]
        io.exact(entry, {"sha256", "bytes"}, "reviewed member pin")
        io.require(type(entry["bytes"]) is int and entry == {
            "sha256": io.sha(members[path]), "bytes": len(members[path])},
            "Exact reviewed package member differs")
    skill = members[f"claude/{name}/SKILL.md"].decode("utf-8", errors="strict")
    manual = members["CHATGPT_INSTRUCTIONS.md"].decode("utf-8", errors="strict")
    lines = skill.split("\n", 5)
    io.require(len(lines) == 6 and lines[:2] == ["---", "name: " + name]
               and lines[2].startswith("description: ")
               and lines[3:5] == ["disable-model-invocation: true", "---"],
               "Expected reviewed manual-invocation skill header")
    description = io.decode_json(lines[2][len("description: "):].encode())
    io.require(isinstance(description, str) and 0 < len(description.strip()) <= 200
               and "\n" not in description and "\t" not in description,
               "Invalid reviewed skill description")
    io.require(lines[5] == "\n" + manual
               and manual.startswith(f"# {name} — shadow evaluation only\n\n"),
               "Manual instructions differ from exact reviewed skill body")
    io.require(not re.search(r"!\s*\x60|\x60{3,}\s*!", skill + "\n" + description),
               "Dynamic shell injection is not permitted")
    return manifest


def canonical_archive(members):
    """Reconstruct exactly the deterministic producer's ZIP metadata."""
    buf = BytesIO()
    with ZipFile(buf, "w", compression=ZIP_STORED) as out:
        for path, raw in sorted(members.items()):
            info = ZipInfo(path, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100600 << 16
            info.compress_type = ZIP_STORED
            out.writestr(info, raw)
    return buf.getvalue()


def read_archive(raw, archive_pin, package_pin):
    io.pin(archive_pin, "independent archive byte pin")
    io.pin(package_pin, "independent reviewed package pin")
    io.require(isinstance(raw, bytes) and 0 < len(raw) <= MAX_ARCHIVE
               and io.sha(raw) == archive_pin, "Exact original archive bytes differ")
    try:
        with ZipFile(BytesIO(raw), "r") as z:
            infos = z.infolist()
            io.require(len(infos) == 3 and len({i.filename for i in infos}) == 3,
                       "Expected exactly three unique archive members")
            io.require(not z.comment, "Unexpected archive comment")
            for item in infos:
                io.require(item.filename == item.orig_filename
                           and not item.is_dir() and item.compress_type == ZIP_STORED
                           and item.flag_bits == 0 and item.file_size == item.compress_size
                           and 0 < item.file_size <= MAX_BYTES
                           and item.create_system == 3 and item.external_attr == 0o100600 << 16
                           and not item.extra and not item.comment,
                           "Unexpected archive member representation")
            io.require(sum(i.file_size for i in infos) <= MAX_BYTES
                       and "manifest.json" in {i.filename for i in infos},
                       "Archive expanded size or manifest differs")
            manifest_raw = z.read("manifest.json")
            manifest = io.decode_json(manifest_raw, MAX_BYTES)
            io.require(isinstance(manifest, dict), "Invalid package manifest")
            io.require({i.filename for i in infos} == expected_members(manifest.get("name")),
                       "Unexpected archive member path")
            members = {i.filename: z.read(i) for i in infos}
    except (BadZipFile, RuntimeError, NotImplementedError, OSError, EOFError, struct.error) as exc:
        raise ValueError("Original archive refused") from exc
    validate_material(manifest, package_pin, members)
    # Reject trailing data, altered local/central metadata, prefix data,
    # noncanonical ordering or an independently repinned re-archive.
    io.require(raw == canonical_archive(members),
               "Archive differs from original deterministic OWG representation")
    return manifest, members


def inspection(manifest, members, raw, archive_pin):
    return io.seal(INSPECTION, {
        "archive_file_sha256": archive_pin,
        "archive_bytes": len(raw),
        "package_sha256": manifest["package_sha256"],
        "packet_sha256": manifest["packet_sha256"],
        "proposal_sha256": manifest["proposal_sha256"],
        "draft_sha256": manifest["draft_sha256"],
        "name": manifest["name"],
        "members": {path: {"sha256": io.sha(data), "bytes": len(data)}
                    for path, data in sorted(members.items())},
        "exact_original_archive_verified": True,
        "extraction_performed": False,
        "installation_performed": False,
        "source_authenticity_verified": False,
        "client_permissions_verified": False,
        "deployment_verified": False,
        "execution_authorized": False,
    }, "inspection_sha256")


def inspect_archive(archive, archive_pin, package_pin):
    raw = io.read_file(archive, MAX_ARCHIVE)
    manifest, members = read_archive(raw, archive_pin, package_pin)
    return inspection(manifest, members, raw, archive_pin)


def read_directory(package, package_pin):
    """Recompute exact current package material from a real local directory."""
    root = io.real_directory(package)
    raw = io.read_file(root / "manifest.json", MAX_BYTES)
    manifest = io.decode_json(raw, MAX_BYTES)
    io.require(isinstance(manifest, dict), "Invalid package manifest")
    name = manifest.get("name")
    paths = expected_members(name)
    io.require({p.name for p in root.iterdir()} == {
        "manifest.json", "CHATGPT_INSTRUCTIONS.md", "claude"},
        "Unexpected package root inventory")
    claude = io.real_directory(root / "claude")
    io.require({p.name for p in claude.iterdir()} == {name},
               "Unexpected package Claude inventory")
    skill_dir = io.real_directory(claude / name)
    io.require({p.name for p in skill_dir.iterdir()} == {"SKILL.md"},
               "Unexpected package skill inventory")
    members = {path: io.read_file(root / path, MAX_BYTES) for path in paths}
    validate_material(manifest, package_pin, members)
    staging.verify(root, package_pin)
    skill_name, skill, verified = install.verified_skill(root, package_pin)
    io.require(skill_name == name and verified == manifest
               and skill == members[f"claude/{name}/SKILL.md"],
               "Existing package verifier differs")
    return manifest, members


def extraction_receipt(original, manifest):
    return io.seal(EXTRACTION, {
        "inspection_sha256": original["inspection_sha256"],
        "archive_file_sha256": original["archive_file_sha256"],
        "package_sha256": manifest["package_sha256"],
        "name": manifest["name"],
        "exact_extracted_members_verified": True,
        "installation_performed": False,
        "source_authenticity_verified": False,
        "client_permissions_verified": False,
        "deployment_verified": False,
        "execution_authorized": False,
    }, "extraction_sha256")


def extract_archive(archive, archive_pin, package_pin, inspection_pin, destination, *, confirmed=False):
    io.require(confirmed is True, "Explicit local shadow archive extraction required")
    io.pin(inspection_pin, "retained inspection pin")
    raw = io.read_file(archive, MAX_ARCHIVE)
    manifest, members = read_archive(raw, archive_pin, package_pin)
    original = inspection(manifest, members, raw, archive_pin)
    io.require(original["inspection_sha256"] == inspection_pin,
               "Original archive inspection changed")
    root = io.new_directory(destination)
    claude = root / "claude"
    claude.mkdir(mode=0o700, exist_ok=False)
    (claude / manifest["name"]).mkdir(mode=0o700, exist_ok=False)
    for path, data in sorted(members.items()):
        io.write_new(root / path, data)
    actual_manifest, actual_members = read_directory(root, package_pin)
    io.require(actual_manifest == manifest and actual_members == members,
               "Extracted original package differs")
    return extraction_receipt(original, manifest)


def verify_extraction(archive, archive_pin, package_pin, inspection_pin, destination, receipt, receipt_pin):
    raw = io.read_file(archive, MAX_ARCHIVE)
    manifest, members = read_archive(raw, archive_pin, package_pin)
    original = inspection(manifest, members, raw, archive_pin)
    io.require(original["inspection_sha256"] == inspection_pin, "Original archive inspection differs")
    io.verify(receipt, receipt_pin, EXTRACTION, "extraction_sha256")
    io.require(receipt == extraction_receipt(original, manifest), "Extraction receipt differs")
    actual_manifest, actual_members = read_directory(destination, package_pin)
    io.require(actual_manifest == manifest and actual_members == members,
               "Extracted package no longer matches original archive")
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    for mode in ("inspect", "extract", "verify"):
        command = sub.add_parser(mode)
        command.add_argument("--archive", required=True)
        command.add_argument("--archive-sha256", required=True)
        command.add_argument("--package-sha256", required=True)
        if mode != "inspect":
            command.add_argument("--inspection-sha256", required=True)
            command.add_argument("--directory", required=True)
        if mode == "extract":
            command.add_argument("--confirm-local-extraction", action="store_true", required=True)
        if mode == "verify":
            command.add_argument("--receipt", required=True)
            command.add_argument("--receipt-sha256", required=True)
    args = parser.parse_args(argv)
    try:
        common = (args.archive, args.archive_sha256, args.package_sha256)
        if args.mode == "inspect":
            result = inspect_archive(*common)
        elif args.mode == "extract":
            result = extract_archive(*common, args.inspection_sha256, args.directory,
                                     confirmed=args.confirm_local_extraction)
        else:
            result = verify_extraction(*common, args.inspection_sha256, args.directory,
                                       io.read_json(args.receipt), args.receipt_sha256)
        print(io.canonical(result).decode("utf-8"))
    except (ValueError, TypeError, KeyError, AttributeError, OSError, RecursionError, OverflowError):
        parser.exit(2, "Native shadow archive refused. Check exact independent pins, original archive and new private directory. No installation or invocation was performed.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
