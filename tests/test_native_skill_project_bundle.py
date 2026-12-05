"""Purpose-limited selected native project bundle and real filesystem checks."""
from copy import deepcopy
import json
from pathlib import Path

import pytest

from shared import ai_skill_archive_intake as zip_intake
from shared import native_skill_local_io as io
from shared import native_skill_project_bundle as bundle

P = lambda c: c * 64
AUTHORITY = dict.fromkeys(("semantic_correctness_verified", "deployment_verified",
                           "client_permissions_verified", "execution_authorized"), False)


def package_fixture(name="invoice-review", body="Draft only. Ä 😀\n"):
    manual = f"# {name} — shadow evaluation only\n\n{body}"
    skill = (f"---\nname: {name}\ndescription: \"Reviewed shadow\"\n"
             f"disable-model-invocation: true\n---\n\n{manual}")
    rendered = {"CHATGPT_INSTRUCTIONS.md": manual, f"claude/{name}/SKILL.md": skill}
    members = {path: text.encode("utf-8") for path, text in rendered.items()}
    manifest = io.seal(zip_intake.FORMAT, {
        "name": name, "packet_sha256": P("1"), "proposal_sha256": P("2"),
        "structural_review_sha256": P("3"), "draft_sha256": P("4"),
        "review_note_sha256": P("5"), "selected_option_index": 0,
        "selected_environment": "local_model",
        "files": {p: {"sha256": io.sha(raw), "bytes": len(raw)} for p, raw in members.items()},
        "mode": "shadow_only", **AUTHORITY,
    }, "package_sha256")
    members["manifest.json"] = io.canonical(manifest)
    raw = zip_intake.canonical_archive(members)
    archive_pin = io.sha(raw)
    inspection = zip_intake.inspection(manifest, members, raw, archive_pin)
    return {
        "row": {
            "package_sha256": manifest["package_sha256"], "archive_file_sha256": archive_pin,
            "inspection_sha256": inspection["inspection_sha256"], "skill_name": name,
            "version_label": "v1", "assignment_review_sha256": P("8"),
            "archive_filename": f"owg-{name}-{manifest['package_sha256'][:16]}.zip",
        },
        "material": {"manifest": manifest, "rendered_files": rendered},
        "raw": raw, "members": members,
    }


def bundle_fixture(client="claude_code", packages=None):
    if packages is None:
        packages = [package_fixture()]
    packages = sorted(packages, key=lambda p: p["row"]["skill_name"])
    handoff = io.seal(bundle.HANDOFF, {
        "library_sha256": P("9"), "project_id": "project_a", "client": client,
        "environment": "isolated_shadow", "packages": [p["row"] for p in packages],
        "package_selection_only": True, **dict.fromkeys(bundle.HANDOFF_FALSE, False),
    }, "handoff_sha256")
    value = io.seal(bundle.BUNDLE, {
        "handoff": handoff, "handoff_sha256": handoff["handoff_sha256"],
        "materials": [{"package_sha256": p["row"]["package_sha256"], "material": p["material"]}
                      for p in packages],
        "contains_private_reviewed_instructions": True,
        "other_project_material_included": False, "full_library_included": False,
        "approval_transferred": False, "installation_performed": False, **bundle.safety(),
    }, "bundle_sha256")
    checked = bundle.inspect_bundle(value, value["bundle_sha256"], handoff["handoff_sha256"])
    return value, checked, packages


def repin(value, field, **changes):
    updated = {**{k: v for k, v in value.items() if k != field}, **changes}
    return {**updated, field: io.sha(io.canonical(updated))}


def original_file(tmp_path, client="claude_code", packages=None):
    value, checked, packages = bundle_fixture(client, packages)
    path = tmp_path / "selected-project.json"
    io.write_json(path, value)
    args = (path, value["bundle_sha256"], value["handoff_sha256"], checked.inspection["intake_sha256"])
    return value, checked, packages, args


def install_fixture(project, package, raw=None, extra=False):
    skill_name = package["row"]["skill_name"]
    target = project / ".claude" / "skills" / skill_name
    target.mkdir(parents=True)
    skill = package["members"][f"claude/{skill_name}/SKILL.md"]
    (target / "SKILL.md").write_bytes(skill if raw is None else raw)
    if extra:
        (target / "manual-note.txt").write_text("leave intact")
    return target


def test_cross_language_exact_known_fixture_pins():
    value, checked, packages = bundle_fixture()
    assert checked.packages[0].archive == packages[0]["raw"]
    assert packages[0]["row"]["package_sha256"] == "a8df91ff9e2a53991b92d8b1d8ef33ede5aea9f091b82315b495eb7bc5f61573"
    assert packages[0]["row"]["archive_file_sha256"] == "f4a929e576156b13da309ef2ea1ae4995d3fb026525eba2a744272266d3577a7"
    assert packages[0]["row"]["inspection_sha256"] == "77edf37ce6537d59983b3440d83d4fc169994025822c1a42cf14a943c3a07c70"
    assert value["handoff_sha256"] == "c79da9927ee421075b628fbe8075015f94378b6a557a86f320bef07c10c7c608"
    assert value["bundle_sha256"] == "ecf6aee077d224e117a83bf4e6bcae1b1553b8f586e64bf618d881d422665cbe"
    assert checked.inspection["intake_sha256"] == "5112b33a97584f3f6e2a786a07026f053622cbb24cf8f4014febefd0d43ef1b6"
    assert not checked.inspection["sender_full_library_verified"]
    assert not checked.inspection["execution_authorized"]


def test_inspect_bundle_wrong_independent_pins():
    value, checked, _ = bundle_fixture()
    with pytest.raises(ValueError):
        bundle.inspect_bundle(value, P("0"), value["handoff_sha256"])
    with pytest.raises(ValueError):
        bundle.inspect_bundle(value, value["bundle_sha256"], P("0"))


@pytest.mark.parametrize("kind", ["authority", "extra", "missing", "reordered", "tampered", "substitution"])
def test_repinned_bundle_invalid_material_or_authority(kind):
    value, _, _ = bundle_fixture(packages=[package_fixture(), package_fixture("second-skill")])
    materials = deepcopy(value["materials"])
    if kind == "authority":
        bad = repin(value, "bundle_sha256", approval_transferred=True)
    elif kind == "extra":
        bad = repin(value, "bundle_sha256", materials=materials + [materials[0]])
    elif kind == "missing":
        bad = repin(value, "bundle_sha256", materials=materials[:1])
    elif kind == "reordered":
        bad = repin(value, "bundle_sha256", materials=materials[::-1])
    elif kind == "tampered":
        materials[0]["material"]["rendered_files"]["CHATGPT_INSTRUCTIONS.md"] += "changed"
        bad = repin(value, "bundle_sha256", materials=materials)
    else:
        materials[0]["package_sha256"] = materials[1]["package_sha256"]
        bad = repin(value, "bundle_sha256", materials=materials)
    with pytest.raises(ValueError):
        bundle.inspect_bundle(bad, bad["bundle_sha256"], bad["handoff_sha256"])


@pytest.mark.parametrize("kind", ["traversal", "duplicate", "client", "live", "authority"])
def test_standalone_handoff_refuses_repinned_invalid_population(kind):
    value, _, _ = bundle_fixture()
    handoff = value["handoff"]
    rows = deepcopy(handoff["packages"])
    if kind == "traversal":
        rows[0]["archive_filename"] = "../outside.zip"
        bad = repin(handoff, "handoff_sha256", packages=rows)
    elif kind == "duplicate":
        bad = repin(handoff, "handoff_sha256", packages=rows + rows)
    elif kind == "client":
        bad = repin(handoff, "handoff_sha256", client="automatic_agent")
    elif kind == "live":
        bad = repin(handoff, "handoff_sha256", environment="production")
    else:
        bad = repin(handoff, "handoff_sha256", actual_installed_version_verified=True)
    with pytest.raises(ValueError):
        bundle.validate_handoff(bad, bad["handoff_sha256"])


def test_export_exact_selected_archives_and_verify(tmp_path):
    value, checked, packages, args = original_file(
        tmp_path, packages=[package_fixture(), package_fixture("customer-followup")])
    target = tmp_path / "private-export"
    receipt = bundle.export_archives(*args, target, confirmed=True)
    assert receipt["exported_package_count"] == 2
    assert receipt["exact_original_archive_bytes_checked"]
    assert not receipt["installation_performed"]
    assert not receipt["execution_authorized"]
    for package in packages:
        exported = target / package["row"]["archive_filename"]
        assert exported.read_bytes() == package["raw"]
        manifest, _ = zip_intake.read_archive(
            exported.read_bytes(), package["row"]["archive_file_sha256"], package["row"]["package_sha256"])
        assert manifest == package["material"]["manifest"]
    assert bundle.verify_export(*args, target, receipt["export_sha256"]) == receipt
    assert io.read_json(target / "intake.json") == checked.inspection
    assert io.read_json(target / "handoff.json") == value["handoff"]


def test_export_refuses_wrong_pin_unconfirmed_and_existing_directory(tmp_path):
    value, _, _, args = original_file(tmp_path)
    target = tmp_path / "private-export"
    with pytest.raises(ValueError):
        bundle.export_archives(*args, target)
    with pytest.raises(ValueError):
        bundle.export_archives(*args[:-1], P("0"), target, confirmed=True)
    assert not target.exists()
    target.mkdir()
    (target / "keep.txt").write_text("unchanged")
    with pytest.raises(ValueError):
        bundle.export_archives(*args, target, confirmed=True)
    assert (target / "keep.txt").read_text() == "unchanged"


def test_export_verification_refuses_changed_archive_extra_file_or_receipt(tmp_path):
    _, _, packages, args = original_file(tmp_path)
    target = tmp_path / "private-export"
    receipt = bundle.export_archives(*args, target, confirmed=True)
    file = target / packages[0]["row"]["archive_filename"]
    file.write_bytes(file.read_bytes() + b"changed")
    with pytest.raises(ValueError):
        bundle.verify_export(*args, target, receipt["export_sha256"])
    file.write_bytes(packages[0]["raw"])
    (target / "extra").write_text("leave")
    with pytest.raises(ValueError):
        bundle.verify_export(*args, target, receipt["export_sha256"])
    (target / "extra").unlink()
    fake = repin(receipt, "export_sha256", execution_authorized=True)
    (target / "export-receipt.json").write_bytes(io.canonical(fake))
    with pytest.raises(ValueError):
        bundle.verify_export(*args, target, fake["export_sha256"])


def test_actual_local_audit_matches_missing_different_and_extra_without_writing(tmp_path):
    names = ["exact-skill", "missing-skill", "different-skill", "extra-skill"]
    value, checked, packages, args = original_file(tmp_path, packages=[package_fixture(n) for n in names])
    by = {p["row"]["skill_name"]: p for p in packages}
    project = tmp_path / "project"
    project.mkdir()
    exact = install_fixture(project, by["exact-skill"])
    different = install_fixture(project, by["different-skill"], raw=b"manual unrelated content")
    extra = install_fixture(project, by["extra-skill"], extra=True)
    unrelated = project / ".claude" / "skills" / "unrelated-skill"
    unrelated.mkdir()
    (unrelated / "SKILL.md").write_text("PRIVATE unrelated file")
    settings = project / ".claude" / "settings.json"
    settings.write_text("PRIVATE settings")
    before = {p.relative_to(project).as_posix(): p.read_bytes() for p in project.rglob("*") if p.is_file()}
    audit = bundle.audit_project(*args, project, confirmed=True)
    rows = {r["skill_name"]: r for r in audit["rows"]}
    assert rows["exact-skill"]["state"] == "exact_desired_skill_bytes_present"
    assert rows["missing-skill"]["state"] == "missing_skill"
    assert rows["different-skill"]["state"] == "different_skill_bytes"
    assert rows["different-skill"]["current_skill_sha256"] == io.sha(b"manual unrelated content")
    assert rows["extra-skill"]["state"] == "unexpected_skill_directory_contents"
    assert rows["extra-skill"]["current_skill_sha256"] is None
    assert audit["selected_package_count"] == 4
    assert audit["state_counts"]["exact_desired_skill_bytes_present"] == 1
    assert audit["project_files_read_only"]
    assert not audit["unrelated_skill_inventory_inspected"]
    assert not audit["actual_installed_version_verified"]
    assert not audit["skill_invocation_verified"]
    assert not audit["deployment_verified"]
    assert str(project) not in json.dumps(audit)
    assert "PRIVATE" not in json.dumps(audit)
    after = {p.relative_to(project).as_posix(): p.read_bytes() for p in project.rglob("*") if p.is_file()}
    assert after == before


def test_audit_symlink_and_empty_skill_are_not_exact_matches(tmp_path):
    _, _, packages, args = original_file(
        tmp_path, packages=[package_fixture("symlink-skill"), package_fixture("empty-skill")])
    by = {p["row"]["skill_name"]: p for p in packages}
    project = tmp_path / "project"
    project.mkdir()
    target = install_fixture(project, by["symlink-skill"])
    outside = tmp_path / "outside.md"
    outside.write_bytes(by["symlink-skill"]["members"]["claude/symlink-skill/SKILL.md"])
    (target / "SKILL.md").unlink()
    try:
        (target / "SKILL.md").symlink_to(outside)
    except OSError:
        pytest.skip("symlink privilege unavailable")
    install_fixture(project, by["empty-skill"], raw=b"")
    audit = bundle.audit_project(*args, project, confirmed=True)
    assert audit["state_counts"]["unsafe_or_unreadable_skill_path"] == 2
    assert audit["state_counts"]["exact_desired_skill_bytes_present"] == 0
    assert outside.read_bytes() == by["symlink-skill"]["members"]["claude/symlink-skill/SKILL.md"]


def test_audit_missing_ancestors_and_manual_client_are_explicit(tmp_path):
    _, _, _, args = original_file(tmp_path)
    project = tmp_path / "project"
    project.mkdir()
    audit = bundle.audit_project(*args, project, confirmed=True)
    assert audit["rows"][0]["state"] == "missing_skill"
    assert not (project / ".claude").exists()
    with pytest.raises(ValueError):
        bundle.audit_project(*args, project, confirmed=False)
    manual_folder = tmp_path / "manual"
    manual_folder.mkdir()
    _, _, _, manual_args = original_file(manual_folder, client="chatgpt")
    manual = bundle.audit_project(*manual_args, confirmed=True)
    assert manual["project_binding_sha256"] is None
    assert manual["rows"][0]["state"] == "client_not_supported"
    assert manual["state_counts"]["client_not_supported"] == 1
    with pytest.raises(ValueError):
        bundle.audit_project(*manual_args, project, confirmed=True)


def test_audit_known_cross_language_receipt(tmp_path, monkeypatch):
    value, checked, packages, args = original_file(tmp_path)
    project = tmp_path / "project"
    project.mkdir()
    install_fixture(project, packages[0])
    monkeypatch.setattr(bundle, "project_binding", lambda root, pin: P("a"))
    audit = bundle.audit_project(*args, project, confirmed=True)
    assert audit["audit_sha256"] == "03bf615b13da985644f2735e732873e0837a740263fe8ba88dfe63b7e49f5812"


def test_cli_inspect_export_audit_and_no_partial_authority(tmp_path, capsys):
    value, checked, packages, args = original_file(tmp_path)
    common = ["--bundle", str(args[0]), "--bundle-sha256", args[1], "--handoff-sha256", args[2]]
    assert bundle.main(["inspect", *common]) == 0
    assert json.loads(capsys.readouterr().out) == checked.inspection
    export = tmp_path / "exported"
    assert bundle.main(["export", *common, "--intake-sha256", args[3], "--directory", str(export),
                        "--confirm-private-export"]) == 0
    receipt = json.loads(capsys.readouterr().out)
    assert bundle.main(["verify-export", *common, "--intake-sha256", args[3], "--directory", str(export),
                        "--export-sha256", receipt["export_sha256"]]) == 0
    assert json.loads(capsys.readouterr().out) == receipt
    project = tmp_path / "project"
    project.mkdir()
    assert bundle.main(["audit-project", *common, "--intake-sha256", args[3], "--project", str(project),
                        "--confirm-read-only-isolated-audit"]) == 0
    audit = json.loads(capsys.readouterr().out)
    assert audit["rows"][0]["state"] == "missing_skill"
    assert not audit["execution_authorized"]
    with pytest.raises(SystemExit) as exc:
        bundle.main(["export", *common, "--intake-sha256", args[3], "--directory", str(export),
                     "--confirm-private-export"])
    assert exc.value.code == 2
    assert str(export) not in capsys.readouterr().err
