"""Exact original OWG ZIP intake and reversible isolated skill version tests."""
from copy import deepcopy
from io import BytesIO
import json
import os
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

import pytest

from shared import ai_skill_archive as archive
from shared import ai_skill_archive_intake as intake
from shared import ai_skill_project_install as install
from shared import ai_skill_project_version as version
from shared import ai_skill_stage as staging
from shared import native_skill_local_io as io

P = lambda c: c * 64
A = "1" * 32
B = "2" * 32
C = "3" * 32
CONFIRM = dict(confirmed=True, client_stopped=True, confirm_change=True)


def reviewer(sources, proposal):
    return {
        "status": "structural_review_only", "human_review_required": True,
        "packet_sha256": proposal["packet_sha256"],
        "proposal_sha256": staging.sha(staging.canonical(proposal)),
        **dict.fromkeys(("semantic_correctness_verified", "source_authenticity_verified",
                         "deployment_verified", "execution_authorized", "spending_authorized"), False),
    }


def request(instructions="Draft only; do not make changes.", name="example"):
    return {
        "sources": [{"private_evidence": "ORIGINAL PRIVATE EVIDENCE"}],
        "proposal": {"packet_sha256": P("a"), "execution_options": [
            {"environment": "local_model", "required_tools": ["lookup"]}]},
        "draft": {"name": name, "description": "Reviewed shadow draft ä",
                  "option_index": 0, "instructions": instructions,
                  "tool_mappings": {"lookup": "Read-only fixture"},
                  "source_verification": "Compare fixture independently.",
                  "test_plan": "Retain ordinary and exception cases.",
                  "escalation": "Stop on missing approvals.",
                  "rollback": "Discard draft and remove only staged skill.",
                  "review_note": "Reviewed by fixture human."},
    }


def prepare(sources, proposal, draft):
    return staging.prepare(sources, proposal, draft, reviewer=reviewer)


def original_zip(tmp_path, label, instructions="Draft only; do not make changes.", name="example"):
    req = request(instructions, name)
    preview = archive.preview(req, prepare=prepare)
    package_pin = preview["manifest"]["package_sha256"]
    raw, manifest = archive.archive({
        "draft_request": req, "expected_package_sha256": package_pin,
        "confirm_shadow_download": True,
    }, prepare=prepare)
    path = tmp_path / (label + ".zip")
    path.write_bytes(raw)
    return path, raw, manifest


def unpack(tmp_path, label, instructions="Draft only; do not make changes.", name="example"):
    path, raw, manifest = original_zip(tmp_path, label, instructions, name)
    pin = manifest["package_sha256"]
    inspection = intake.inspect_archive(path, io.sha(raw), pin)
    destination = tmp_path / label
    receipt = intake.extract_archive(path, io.sha(raw), pin, inspection["inspection_sha256"],
                                     destination, confirmed=True)
    return destination, pin, receipt, path, raw, manifest


def zip_members(raw):
    with ZipFile(BytesIO(raw)) as z:
        return {name: z.read(name) for name in z.namelist()}


def modified_package(raw, change):
    members = zip_members(raw)
    manifest = io.decode_json(members["manifest.json"])
    change(manifest, members)
    manifest["package_sha256"] = io.sha(io.canonical({
        k: v for k, v in manifest.items() if k != "package_sha256"}))
    members["manifest.json"] = io.canonical(manifest)
    return intake.canonical_archive(members), manifest["package_sha256"]


def test_exact_original_archive_roundtrip_and_existing_installer(tmp_path):
    package, pin, receipt, path, raw, manifest = unpack(tmp_path, "original")
    inspection = intake.inspect_archive(path, io.sha(raw), pin)
    assert intake.canonical_archive(zip_members(raw)) == raw
    assert inspection["members"]["manifest.json"]["sha256"] == io.sha(io.canonical(manifest))
    assert inspection["exact_original_archive_verified"]
    assert not inspection["extraction_performed"]
    assert receipt["exact_extracted_members_verified"]
    assert not receipt["installation_performed"]
    assert not receipt["execution_authorized"]
    assert intake.verify_extraction(path, io.sha(raw), pin, inspection["inspection_sha256"],
                                    package, receipt, receipt["extraction_sha256"]) == receipt
    project = tmp_path / "project"
    project.mkdir()
    installed = install.operate("install", package, pin, project, confirm_isolated=True, confirm_change=True)
    assert (project / installed["skill_relative_path"]).read_bytes() == zip_members(raw)["claude/example/SKILL.md"]
    assert installed["exact_installed_file_checked"] and not installed["skill_invocation_verified"]
    assert b"ORIGINAL PRIVATE EVIDENCE" not in raw


def test_archive_refuses_wrong_pins_confirmation_and_existing_destination(tmp_path):
    path, raw, manifest = original_zip(tmp_path, "original")
    pin = manifest["package_sha256"]
    inspect = intake.inspect_archive(path, io.sha(raw), pin)
    target = tmp_path / "extract"
    with pytest.raises(ValueError):
        intake.inspect_archive(path, P("0"), pin)
    with pytest.raises(ValueError):
        intake.inspect_archive(path, io.sha(raw), P("0"))
    with pytest.raises(ValueError):
        intake.extract_archive(path, io.sha(raw), pin, P("0"), target, confirmed=True)
    with pytest.raises(ValueError):
        intake.extract_archive(path, io.sha(raw), pin, inspect["inspection_sha256"], target)
    assert not target.exists()
    target.mkdir()
    (target / "unrelated.txt").write_text("leave intact")
    with pytest.raises(ValueError):
        intake.extract_archive(path, io.sha(raw), pin, inspect["inspection_sha256"], target, confirmed=True)
    assert (target / "unrelated.txt").read_text() == "leave intact"


@pytest.mark.parametrize("kind", ["trailing", "truncated", "crc", "prefix", "reordered", "compressed", "extra", "duplicate",
                                 "traversal", "symlink", "comment", "modified_metadata"])
def test_noncanonical_archive_refused_even_with_new_byte_pin(tmp_path, kind):
    _, raw, manifest = original_zip(tmp_path, "original")
    members = zip_members(raw)
    if kind == "trailing":
        changed = raw + b"unexpected"
    elif kind == "truncated":
        changed = raw[:-30]
    elif kind == "crc":
        needle = members["CHATGPT_INSTRUCTIONS.md"]
        position = raw.index(needle)
        changed = raw[:position] + bytes([raw[position] ^ 1]) + raw[position + 1:]
    elif kind == "prefix":
        changed = b"unexpected" + raw
    else:
        buf = BytesIO()
        with ZipFile(buf, "w", compression=ZIP_STORED) as z:
            names = sorted(members, reverse=kind == "reordered")
            for name in names:
                actual = "../outside" if kind == "traversal" and name.endswith("SKILL.md") else name
                info = ZipInfo(actual, date_time=(1980, 1, 1, 0, 0, 0))
                info.create_system = 3
                info.external_attr = (0o120777 if kind == "symlink" and name.endswith("SKILL.md")
                                      else 0o100600) << 16
                info.compress_type = ZIP_DEFLATED if kind == "compressed" else ZIP_STORED
                if kind == "modified_metadata":
                    info.date_time = (2000, 1, 1, 0, 0, 0)
                z.writestr(info, members[name])
            if kind == "extra":
                z.writestr("extra", b"x")
            if kind == "duplicate":
                with pytest.warns(UserWarning):
                    z.writestr("manifest.json", members["manifest.json"])
            if kind == "comment":
                z.comment = b"unexpected"
        changed = buf.getvalue()
    with pytest.raises(ValueError):
        intake.read_archive(changed, io.sha(changed), manifest["package_sha256"])


@pytest.mark.parametrize("kind", ["authority", "mode", "manual_diverges", "shell", "header", "extra_manifest",
                                 "bad_digest", "unsafe_name", "bool_size"])
def test_repinned_invalid_package_material_refused(tmp_path, kind):
    _, raw, manifest = original_zip(tmp_path, "original")
    def mutate(m, members):
        skill = "claude/example/SKILL.md"
        manual = "CHATGPT_INSTRUCTIONS.md"
        if kind == "authority":
            m["execution_authorized"] = True
        elif kind == "mode":
            m["mode"] = "production"
        elif kind == "extra_manifest":
            m["unexpected"] = True
        elif kind == "bad_digest":
            m["files"][skill]["sha256"] = P("0")
        elif kind == "unsafe_name":
            m["name"] = "../outside"
        elif kind == "bool_size":
            m["files"][skill]["bytes"] = True
        else:
            if kind == "manual_diverges":
                members[manual] += b"Different."
            elif kind == "shell":
                injected = b"!" + bytes([96]) + b"echo example" + bytes([96])
                members[manual] += injected
                members[skill] += injected
            else:
                members[skill] = members[skill].replace(b"disable-model-invocation: true", b"allowed-tools: Bash")
            for path in (skill, manual):
                m["files"][path] = {"sha256": io.sha(members[path]), "bytes": len(members[path])}
    changed, package_pin = modified_package(raw, mutate)
    with pytest.raises(ValueError):
        intake.read_archive(changed, io.sha(changed), package_pin)


def test_archive_and_directory_tampering_refused(tmp_path):
    package, pin, receipt, path, raw, manifest = unpack(tmp_path, "original")
    inspect = intake.inspect_archive(path, io.sha(raw), pin)
    target = package / "CHATGPT_INSTRUCTIONS.md"
    original = target.read_bytes()
    target.write_bytes(original + b"changed")
    with pytest.raises(ValueError):
        intake.verify_extraction(path, io.sha(raw), pin, inspect["inspection_sha256"],
                                 package, receipt, receipt["extraction_sha256"])
    target.write_bytes(original)
    (package / "extra.json").write_text("{}")
    with pytest.raises(ValueError):
        intake.read_directory(package, pin)
    (package / "extra.json").unlink()
    fake = dict(receipt, deployment_verified=True)
    fake["extraction_sha256"] = io.sha(io.canonical({k: v for k, v in fake.items() if k != "extraction_sha256"}))
    with pytest.raises(ValueError):
        intake.verify_extraction(path, io.sha(raw), pin, inspect["inspection_sha256"],
                                 package, fake, fake["extraction_sha256"])


def test_local_io_strict_json_and_exclusive_write(tmp_path):
    path = tmp_path / "original.json"
    io.write_new(path, b'{"a":1}')
    assert io.read_json(path) == {"a": 1}
    with pytest.raises(FileExistsError):
        io.write_new(path, b'{"a":2}')
    assert io.read_json(path) == {"a": 1}
    for raw in (b'{"a":1,"\\u0061":2}', b'{"a":NaN}', b'\xff', b'{"x":"\\ud800"}'):
        with pytest.raises((ValueError, UnicodeError)):
            io.decode_json(raw)
    with pytest.raises(ValueError):
        io.read_file(path, 1)


def test_local_io_symlink_refusal(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    source = outside / "original.txt"
    source.write_text("unchanged")
    link = tmp_path / "link"
    try:
        link.symlink_to(source)
        directory_link = tmp_path / "dirlink"
        directory_link.symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("symlink privilege unavailable")
    with pytest.raises(ValueError):
        io.read_file(link)
    with pytest.raises(ValueError):
        io.read_file(directory_link / "original.txt")
    with pytest.raises(ValueError):
        io.new_directory(directory_link / "new")
    assert source.read_text() == "unchanged"


@pytest.fixture
def transition(tmp_path):
    a, ap, *_ = unpack(tmp_path, "previous", "Draft original case only.")
    b, bp, *_ = unpack(tmp_path, "following", "Draft revised case with exception handling.")
    project = tmp_path / "project"
    project.mkdir()
    (project / "unrelated.txt").write_text("leave intact")
    install.operate("install", a, ap, project, confirm_isolated=True, confirm_change=True)
    target = project / ".claude/skills/example/SKILL.md"
    previous = target.read_bytes()
    following = (b / "claude/example/SKILL.md").read_bytes()
    plan = version.preview_upgrade(project, a, ap, b, bp, A, confirmed=True)
    return {"a": a, "ap": ap, "b": b, "bp": bp, "project": project,
            "target": target, "previous": previous, "following": following,
            "plan": plan, "journal": tmp_path / "upgrade-journal",
            "rollback_journal": tmp_path / "rollback-journal"}


def apply(f, **kwargs):
    return version.apply_upgrade(f["project"], f["a"], f["ap"], f["b"], f["bp"],
                                 f["plan"], f["plan"]["plan_sha256"], f["journal"],
                                 **(CONFIRM | kwargs))


def test_upgrade_preview_and_exact_rollback_preserve_unrelated_files(transition):
    f = transition
    plan = f["plan"]
    assert plan["previous"]["skill_sha256"] == io.sha(f["previous"])
    assert plan["following"]["skill_sha256"] == io.sha(f["following"])
    assert plan["reviewed_diff"]["diff_available"]
    assert plan["reviewed_diff"]["added_lines"] > 0
    assert not plan["project_change_performed"]
    assert f["target"].read_bytes() == f["previous"]
    assert str(f["project"]) not in json.dumps(plan)
    receipt = apply(f)
    assert f["target"].read_bytes() == f["following"]
    assert receipt["exact_previous_bytes_checked"] and receipt["exact_replacement_bytes_checked"]
    assert not receipt["client_stopped_verified"] and not receipt["deployment_verified"]
    assert (f["journal"] / "previous-skill.md").read_bytes() == f["previous"]
    assert (f["journal"] / "following-skill.md").read_bytes() == f["following"]
    assert (f["project"] / "unrelated.txt").read_text() == "leave intact"
    reviewed = install.operate("review", f["b"], f["bp"], f["project"], confirm_isolated=True)
    assert reviewed["skill_sha256"] == plan["following"]["skill_sha256"]
    inspected = version.inspect_journal(f["project"], f["journal"], plan["plan_sha256"], receipt["receipt_sha256"])
    assert inspected["current_file_state"] == "exact_following_skill_present"
    assert inspected["receipt_status"] == "exact_independently_pinned_receipt"
    rollback = version.preview_rollback(f["project"], f["journal"], plan["plan_sha256"],
                                        receipt["receipt_sha256"], B, confirmed=True)
    assert rollback["rollback_of_receipt_sha256"] == receipt["receipt_sha256"]
    assert rollback["following"] == plan["previous"]
    returned = version.apply_rollback(f["project"], f["journal"], plan["plan_sha256"], receipt["receipt_sha256"],
                                      rollback, rollback["plan_sha256"], f["rollback_journal"], **CONFIRM)
    assert f["target"].read_bytes() == f["previous"]
    assert not returned["external_side_effects_undone"]
    assert not returned["execution_authorized"]
    assert version.inspect_journal(f["project"], f["journal"], plan["plan_sha256"])["current_file_state"] == "exact_previous_skill_present"
    assert version.inspect_journal(f["project"], f["rollback_journal"], rollback["plan_sha256"],
                                   returned["receipt_sha256"])["current_file_state"] == "exact_following_skill_present"


@pytest.mark.parametrize("confirmation", ["confirmed", "client_stopped", "confirm_change"])
def test_upgrade_requires_each_explicit_confirmation(transition, confirmation):
    with pytest.raises(ValueError):
        apply(transition, **{confirmation: False})
    assert transition["target"].read_bytes() == transition["previous"]
    assert not transition["journal"].exists()


def test_upgrade_refuses_stale_plan_and_current_changed_skill(transition):
    f = transition
    f["target"].write_bytes(f["previous"] + b"changed")
    with pytest.raises(ValueError):
        apply(f)
    assert f["target"].read_bytes() == f["previous"] + b"changed"
    assert not f["journal"].exists()
    f["target"].write_bytes(f["previous"])
    extra = f["target"].parent / "manual-note.txt"
    extra.write_text("preserve")
    with pytest.raises(ValueError):
        apply(f)
    assert extra.read_text() == "preserve"
    assert f["target"].read_bytes() == f["previous"]


def test_upgrade_refuses_changed_package_and_forged_plan(transition):
    f = transition
    plan = deepcopy(f["plan"])
    plan["project_change_performed"] = True
    plan["plan_sha256"] = io.sha(io.canonical({k: v for k, v in plan.items() if k != "plan_sha256"}))
    with pytest.raises(ValueError):
        version.apply_upgrade(f["project"], f["a"], f["ap"], f["b"], f["bp"], plan,
                              plan["plan_sha256"], f["journal"], **CONFIRM)
    manual = f["b"] / "CHATGPT_INSTRUCTIONS.md"
    manual.write_bytes(manual.read_bytes() + b"changed")
    with pytest.raises(ValueError):
        apply(f)
    assert f["target"].read_bytes() == f["previous"]
    assert not f["journal"].exists()


def test_version_plan_bound_to_exact_project(transition, tmp_path):
    f = transition
    other = tmp_path / "other-project"
    other.mkdir()
    install.operate("install", f["a"], f["ap"], other, confirm_isolated=True, confirm_change=True)
    with pytest.raises(ValueError):
        version.apply_upgrade(other, f["a"], f["ap"], f["b"], f["bp"], f["plan"],
                              f["plan"]["plan_sha256"], f["journal"], **CONFIRM)
    assert (other / f["plan"]["skill_relative_path"]).read_bytes() == f["previous"]
    assert f["target"].read_bytes() == f["previous"]


def test_project_lock_and_existing_journal_refuse_changes(transition):
    f = transition
    lock = f["target"].parent.parent / ".owg-native-version-lock"
    lock.mkdir()
    with pytest.raises(ValueError):
        apply(f)
    assert lock.is_dir()
    lock.rmdir()
    f["journal"].mkdir()
    (f["journal"] / "unrelated.txt").write_text("leave")
    with pytest.raises(ValueError):
        apply(f)
    assert (f["journal"] / "unrelated.txt").read_text() == "leave"
    assert f["target"].read_bytes() == f["previous"]


def test_interrupted_journal_never_auto_applied_or_rolled_back(transition, monkeypatch):
    f = transition
    original = io.replace_exact_skill
    def fail_before(*args):
        raise OSError("synthetic interrupted replacement")
    monkeypatch.setattr(io, "replace_exact_skill", fail_before)
    with pytest.raises(OSError):
        apply(f)
    inspected = version.inspect_journal(f["project"], f["journal"], f["plan"]["plan_sha256"])
    assert inspected["receipt_status"] == "missing_receipt"
    assert inspected["current_file_state"] == "exact_previous_skill_present"
    assert not inspected["automatic_recovery_performed"]
    assert f["target"].read_bytes() == f["previous"]
    with pytest.raises(ValueError):
        version.preview_rollback(f["project"], f["journal"], f["plan"]["plan_sha256"], P("0"), B, confirmed=True)
    monkeypatch.setattr(io, "replace_exact_skill", original)


def test_interruption_after_replacement_reports_exact_following_without_receipt(transition, monkeypatch):
    f = transition
    original = io.write_json
    def fail_receipt(path, doc):
        if Path(path).name == "receipt.json":
            raise OSError("synthetic interrupted receipt")
        return original(path, doc)
    monkeypatch.setattr(io, "write_json", fail_receipt)
    with pytest.raises(OSError):
        apply(f)
    inspected = version.inspect_journal(f["project"], f["journal"], f["plan"]["plan_sha256"])
    assert inspected["receipt_status"] == "missing_receipt"
    assert inspected["current_file_state"] == "exact_following_skill_present"
    assert not inspected["project_change_performed"]
    assert not inspected["automatic_recovery_performed"]


def test_rollback_refuses_changed_current_and_changed_journal(transition):
    f = transition
    receipt = apply(f)
    f["target"].write_bytes(f["following"] + b"manual edit")
    inspected = version.inspect_journal(f["project"], f["journal"], f["plan"]["plan_sha256"], receipt["receipt_sha256"])
    assert inspected["current_file_state"] == "unrecognized_or_missing_skill"
    with pytest.raises(ValueError):
        version.preview_rollback(f["project"], f["journal"], f["plan"]["plan_sha256"],
                                 receipt["receipt_sha256"], B, confirmed=True)
    assert f["target"].read_bytes() == f["following"] + b"manual edit"
    f["target"].write_bytes(f["following"])
    (f["journal"] / "previous-skill.md").write_bytes(f["previous"] + b"tamper")
    with pytest.raises(ValueError):
        version.preview_rollback(f["project"], f["journal"], f["plan"]["plan_sha256"],
                                 receipt["receipt_sha256"], B, confirmed=True)


def test_cli_original_archive_and_version_maintenance(transition, tmp_path, capsys):
    f = transition
    args = ["--project", str(f["project"]), "--previous-package", str(f["a"]),
            "--previous-package-sha256", f["ap"], "--following-package", str(f["b"]),
            "--following-package-sha256", f["bp"], "--confirm-isolated-project"]
    assert version.main(["preview-upgrade", *args, "--operation-id", A]) == 0
    plan = json.loads(capsys.readouterr().out)
    assert plan == f["plan"]
    path = tmp_path / "retained-plan.json"
    io.write_json(path, plan)
    apply_args = ["apply-upgrade", *args, "--plan", str(path),
                  "--plan-sha256", plan["plan_sha256"], "--journal", str(f["journal"]),
                  "--confirm-client-stopped", "--confirm-exact-change"]
    assert version.main(apply_args) == 0
    receipt = json.loads(capsys.readouterr().out)
    assert receipt["project_change_performed"] and not receipt["execution_authorized"]
    assert version.main(["inspect-journal", "--project", str(f["project"]),
                         "--journal", str(f["journal"]), "--plan-sha256", plan["plan_sha256"],
                         "--receipt-sha256", receipt["receipt_sha256"], "--confirm-isolated-project"]) == 0
    assert json.loads(capsys.readouterr().out)["current_file_matches_following"]
    with pytest.raises(SystemExit) as exc:
        version.main(apply_args)
    assert exc.value.code == 2
    assert str(f["project"]) not in capsys.readouterr().err
