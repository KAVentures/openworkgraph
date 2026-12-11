"""Missing-only batch installation in a stopped isolated temporary project."""
from copy import deepcopy
import json
from pathlib import Path

import pytest

from shared import native_skill_batch_install as batch
from shared import native_skill_local_io as io
from shared import native_skill_project_bundle as bundles

# The sibling suite constructs original deterministic archive/bundle
# fixtures independently of the batch installer. Pytest's default test
# module import path makes this helper available without a package change.
from test_native_skill_project_bundle import original_file, package_fixture, install_fixture, repin

A = "1" * 32
B = "2" * 32
P = lambda c: c * 64
CONFIRM = dict(confirmed=True, client_stopped=True, confirm_install=True)


@pytest.fixture
def project_fixture(tmp_path):
    packages = [package_fixture(name) for name in (
        "already-exact", "different-skill", "empty-skill", "missing-one", "missing-two")]
    value, checked, packages, args = original_file(tmp_path, packages=packages)
    project = tmp_path / "project"
    project.mkdir()
    by = {p["row"]["skill_name"]: p for p in packages}
    install_fixture(project, by["already-exact"])
    install_fixture(project, by["different-skill"], raw=b"manual unrelated content")
    empty = project / ".claude" / "skills" / "empty-skill"
    empty.mkdir()
    unrelated = project / ".claude" / "skills" / "unrelated-skill"
    unrelated.mkdir()
    (unrelated / "SKILL.md").write_text("PRIVATE unrelated skill")
    (project / ".claude" / "settings.json").write_text("PRIVATE client settings")
    (project / "unrelated.txt").write_text("leave intact")
    return {"value": value, "checked": checked, "packages": packages, "args": args,
            "project": project, "by": by, "journal": tmp_path / "batch-journal"}


def package_pin(f, name):
    return f["by"][name]["row"]["package_sha256"]


def project_files(project):
    return {p.relative_to(project).as_posix(): p.read_bytes()
            for p in project.rglob("*") if p.is_file()}


def plan_for(f, selected=None, all_missing=True, op=A):
    return batch.preview(*f["args"], f["project"], op,
                         selected=selected, all_missing=all_missing, confirmed=True)


def apply(f, plan, **kwargs):
    return batch.apply(*f["args"], f["project"], plan, plan["plan_sha256"],
                       f["journal"], **(CONFIRM | kwargs))


def inspect(f, plan, receipt_pin=None):
    return batch.inspect_journal(*f["args"], f["project"], plan, plan["plan_sha256"],
                                 f["journal"], receipt_pin, confirmed=True)


def test_preview_only_absent_directories_without_project_writes(project_fixture):
    f = project_fixture
    before = project_files(f["project"])
    plan = plan_for(f)
    assert plan["selection_mode"] == "all_missing"
    assert {r["skill_name"] for r in plan["operations"]} == {"missing-one", "missing-two"}
    assert plan["candidate_package_sha256s"] == sorted([
        package_pin(f, "missing-one"), package_pin(f, "missing-two")])
    assert plan["selected_package_sha256s"] == plan["candidate_package_sha256s"]
    assert plan["other_selected_package_count"] == 3
    assert plan["preflight_audit"]["state_counts"]["missing_skill"] == 3  # existing empty folder is blocked
    assert plan["preflight_audit"]["state_counts"]["different_skill_bytes"] == 1
    assert not plan["project_change_performed"]
    assert not plan["execution_authorized"]
    assert project_files(f["project"]) == before
    assert not f["journal"].exists()
    assert not (f["project"] / batch.ROOT_LOCK).exists()
    assert str(f["project"]) not in json.dumps(plan)


def test_explicit_subset_and_canonical_selection(project_fixture):
    f = project_fixture
    one = package_pin(f, "missing-one")
    two = package_pin(f, "missing-two")
    plan = plan_for(f, [one], all_missing=False)
    assert plan["selection_mode"] == "explicit"
    assert plan["selected_package_sha256s"] == [one]
    assert len(plan["operations"]) == 1
    both = plan_for(f, [one, two], all_missing=False)
    reversed_plan = plan_for(f, [two, one], all_missing=False)
    assert both == reversed_plan
    assert plan["plan_sha256"] != both["plan_sha256"]


@pytest.mark.parametrize("selection", ["existing", "different", "empty", "unknown", "duplicate", "none", "ambiguous"])
def test_preview_refuses_nonabsent_or_ambiguous_selection(project_fixture, selection):
    f = project_fixture
    args = (*f["args"], f["project"], A)
    if selection == "existing":
        selected = [package_pin(f, "already-exact")]
    elif selection == "different":
        selected = [package_pin(f, "different-skill")]
    elif selection == "empty":
        selected = [package_pin(f, "empty-skill")]
    elif selection == "unknown":
        selected = [P("0")]
    elif selection == "duplicate":
        selected = [package_pin(f, "missing-one")] * 2
    elif selection == "none":
        selected = []
    else:
        selected = [package_pin(f, "missing-one")]
    with pytest.raises(ValueError):
        batch.preview(*args, selected=selected, all_missing=selection == "ambiguous", confirmed=True)


def test_apply_exact_missing_skills_preserves_every_existing_file(project_fixture):
    f = project_fixture
    before = project_files(f["project"])
    plan = plan_for(f)
    result = apply(f, plan)
    assert result["installed_missing_skill_count"] == 2
    assert result["exact_selected_files_checked"]
    assert result["other_selected_file_states_unchanged"]
    assert not result["existing_skill_overwrite_performed"]
    assert not result["existing_skill_removal_performed"]
    assert not result["deployment_verified"] and not result["execution_authorized"]
    after = project_files(f["project"])
    assert {k: after[k] for k in before} == before
    for name in ("missing-one", "missing-two"):
        rel = f".claude/skills/{name}/SKILL.md"
        assert after[rel] == f["by"][name]["members"][f"claude/{name}/SKILL.md"]
    assert len(after) == len(before) + 2
    assert not (f["project"] / batch.ROOT_LOCK).exists()
    assert not (f["project"] / ".claude" / "skills" / ".owg-native-version-lock").exists()
    inspected = inspect(f, plan, result["batch_receipt_sha256"])
    assert inspected["journal_plan_status"] == "exact"
    assert inspected["staged_inventory_status"] == "exact"
    assert inspected["batch_receipt_status"] == "exact_independently_pinned_receipt"
    assert inspected["exact_retained_stage_count"] == 2
    assert inspected["exact_retained_individual_receipt_count"] == 2
    assert inspected["current_exact_desired_file_count"] == 2
    assert not inspected["automatic_recovery_performed"]
    assert not inspected["project_change_performed"]
    assert inspect(f, plan)["batch_receipt_status"] == "present_without_independent_pin"
    with pytest.raises(ValueError):
        inspect(f, plan, P("0"))
    with pytest.raises(ValueError):
        apply(f, plan)


def test_explicit_subset_leaves_other_missing_candidate_uninstalled(project_fixture):
    f = project_fixture
    plan = plan_for(f, [package_pin(f, "missing-one")], all_missing=False)
    result = apply(f, plan)
    assert result["installed_missing_skill_count"] == 1
    assert (f["project"] / ".claude/skills/missing-one/SKILL.md").is_file()
    assert not (f["project"] / ".claude/skills/missing-two").exists()


@pytest.mark.parametrize("confirmation", ["confirmed", "client_stopped", "confirm_install"])
def test_apply_requires_every_explicit_confirmation(project_fixture, confirmation):
    f = project_fixture
    plan = plan_for(f)
    before = project_files(f["project"])
    with pytest.raises(ValueError):
        apply(f, plan, **{confirmation: False})
    assert project_files(f["project"]) == before
    assert not f["journal"].exists()


def test_stale_plan_refuses_changed_unselected_skill_or_new_missing_directory(project_fixture):
    f = project_fixture
    plan = plan_for(f)
    target = f["project"] / ".claude/skills/different-skill/SKILL.md"
    original = target.read_bytes()
    target.write_bytes(b"changed after preview")
    with pytest.raises(ValueError):
        apply(f, plan)
    assert not f["journal"].exists()
    assert target.read_bytes() == b"changed after preview"
    target.write_bytes(original)
    # Still reported missing by the audit, but no longer an absent
    # directory candidate. Must not silently reuse the stale plan.
    empty = f["project"] / ".claude/skills/missing-one"
    empty.mkdir()
    with pytest.raises(ValueError):
        apply(f, plan)
    assert not f["journal"].exists()
    assert empty.is_dir()


def test_existing_batch_lock_and_journal_are_never_removed(project_fixture):
    f = project_fixture
    plan = plan_for(f)
    lock = f["project"] / batch.ROOT_LOCK
    lock.mkdir()
    with pytest.raises(ValueError):
        apply(f, plan)
    assert lock.is_dir()
    assert not f["journal"].exists()
    lock.rmdir()
    f["journal"].mkdir()
    (f["journal"] / "keep.txt").write_text("do not remove")
    with pytest.raises(ValueError):
        apply(f, plan)
    assert (f["journal"] / "keep.txt").read_text() == "do not remove"


def test_repin_false_authority_or_substitute_project_refused(project_fixture, tmp_path):
    f = project_fixture
    plan = plan_for(f)
    forged = repin(plan, "plan_sha256", execution_authorized=True)
    with pytest.raises(ValueError):
        apply(f, forged)
    other = tmp_path / "other-project"
    other.mkdir()
    with pytest.raises(ValueError):
        batch.apply(*f["args"], other, plan, plan["plan_sha256"], f["journal"], **CONFIRM)
    assert not (other / ".claude").exists()
    assert not f["journal"].exists()


def test_preview_and_apply_new_empty_isolated_project(tmp_path):
    _, _, packages, args = original_file(tmp_path, packages=[package_fixture("one"), package_fixture("two")])
    project = tmp_path / "new-project"
    project.mkdir()
    journal = tmp_path / "new-journal"
    plan = batch.preview(*args, project, A, all_missing=True, confirmed=True)
    assert not (project / ".claude").exists()
    result = batch.apply(*args, project, plan, plan["plan_sha256"], journal, **CONFIRM)
    assert result["installed_missing_skill_count"] == 2
    for package in packages:
        name = package["row"]["skill_name"]
        assert (project / ".claude/skills" / name / "SKILL.md").read_bytes() == package["members"][f"claude/{name}/SKILL.md"]
    with pytest.raises(ValueError):
        batch.preview(*args, project, B, all_missing=True, confirmed=True)


def test_interrupted_staging_does_not_write_project_skills(project_fixture, monkeypatch):
    f = project_fixture
    before = project_files(f["project"])
    plan = plan_for(f)
    original = batch.stage_package
    calls = []
    def fail_second(package, parent):
        calls.append(package.row["package_sha256"])
        if len(calls) == 2:
            raise OSError("synthetic private staging failure")
        return original(package, parent)
    monkeypatch.setattr(batch, "stage_package", fail_second)
    with pytest.raises(OSError):
        apply(f, plan)
    assert project_files(f["project"]) == before
    report = inspect(f, plan)
    assert report["batch_receipt_status"] == "missing"
    assert report["staged_inventory_status"] == "missing"
    assert report["exact_retained_stage_count"] == 1
    assert report["exact_retained_individual_receipt_count"] == 0
    assert report["current_exact_desired_file_count"] == 0
    assert not report["automatic_recovery_performed"]


def test_interrupted_second_install_retains_first_exact_receipt(project_fixture, monkeypatch):
    f = project_fixture
    plan = plan_for(f)
    original = batch.individual.operate
    calls = []
    def fail_second(*args, **kwargs):
        calls.append(args[2])
        if len(calls) == 2:
            raise OSError("synthetic second install failure")
        return original(*args, **kwargs)
    monkeypatch.setattr(batch.individual, "operate", fail_second)
    with pytest.raises(OSError):
        apply(f, plan)
    report = inspect(f, plan)
    assert report["batch_receipt_status"] == "missing"
    assert report["staged_inventory_status"] == "exact"
    assert report["exact_retained_individual_receipt_count"] == 1
    assert report["current_exact_desired_file_count"] == 1
    assert report["rows"][0]["individual_receipt_status"] == "exact"
    assert report["rows"][1]["individual_receipt_status"] == "missing"
    assert not report["automatic_recovery_performed"]
    # A fresh explicit plan can select the remaining missing directory;
    # the interrupted original cannot be automatically re-applied.
    fresh = plan_for(f, op=B)
    assert len(fresh["operations"]) == 1
    with pytest.raises(ValueError):
        apply(f, plan)


def test_interruption_after_file_write_before_receipt_does_not_infer_completion(project_fixture, monkeypatch):
    f = project_fixture
    plan = plan_for(f)
    original = io.write_json
    def fail_receipt(path, document):
        if Path(path).parent.name == "receipts":
            raise OSError("synthetic receipt write failure")
        return original(path, document)
    monkeypatch.setattr(io, "write_json", fail_receipt)
    with pytest.raises(OSError):
        apply(f, plan)
    report = inspect(f, plan)
    assert report["batch_receipt_status"] == "missing"
    assert report["current_exact_desired_file_count"] == 1
    assert report["exact_retained_individual_receipt_count"] == 0
    assert report["rows"][0]["current_file_state"] == "exact_desired_skill_bytes_present"
    assert report["rows"][0]["individual_receipt_status"] == "missing"


def test_historical_completion_distinguished_from_current_drift(project_fixture):
    f = project_fixture
    plan = plan_for(f)
    receipt = apply(f, plan)
    target = f["project"] / ".claude/skills/missing-one/SKILL.md"
    target.write_bytes(b"manual later edit")
    report = inspect(f, plan, receipt["batch_receipt_sha256"])
    assert report["batch_receipt_status"] == "exact_independently_pinned_receipt"
    assert report["exact_retained_individual_receipt_count"] == 2
    assert report["current_exact_desired_file_count"] == 1
    assert target.read_bytes() == b"manual later edit"
    assert not report["actual_installed_version_verified"]


def test_tampered_or_boolean_to_integer_receipt_never_exact(project_fixture):
    f = project_fixture
    plan = plan_for(f)
    receipt = apply(f, plan)
    pin = plan["operations"][0]["package_sha256"]
    path = f["journal"] / "receipts" / (pin + ".json")
    original = path.read_bytes()
    doc = io.decode_json(original)
    # Retain original pin but alter JSON type: Python dict equality alone
    # would consider 0 and False equal.
    doc["execution_authorized"] = 0
    path.write_bytes(io.canonical(doc))
    report = inspect(f, plan)
    assert report["exact_retained_individual_receipt_count"] == 1
    assert report["batch_receipt_status"] == "invalid"
    with pytest.raises(ValueError):
        inspect(f, plan, receipt["batch_receipt_sha256"])
    path.write_bytes(original)
    assert inspect(f, plan, receipt["batch_receipt_sha256"])["batch_receipt_status"] == "exact_independently_pinned_receipt"


def test_tampered_stage_and_extra_journal_entries_refused(project_fixture):
    f = project_fixture
    plan = plan_for(f)
    receipt = apply(f, plan)
    pin = plan["operations"][0]["package_sha256"]
    archive = f["journal"] / "staged" / pin / "archive.zip"
    original = archive.read_bytes()
    archive.write_bytes(original + b"changed")
    report = inspect(f, plan)
    assert report["exact_retained_stage_count"] == 1
    assert report["staged_inventory_status"] == "invalid"
    assert report["batch_receipt_status"] == "invalid"
    archive.write_bytes(original)
    (f["journal"] / "unexpected.txt").write_text("leave")
    with pytest.raises(ValueError):
        inspect(f, plan)
    assert (f["journal"] / "unexpected.txt").read_text() == "leave"


def test_symlink_selected_ancestor_and_manual_client_are_blocked(tmp_path):
    _, _, _, args = original_file(tmp_path)
    project = tmp_path / "project"
    project.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    try:
        (project / ".claude").symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("symlink privilege unavailable")
    with pytest.raises(ValueError):
        batch.preview(*args, project, A, all_missing=True, confirmed=True)
    assert list(outside.iterdir()) == []
    manual = tmp_path / "manual"
    manual.mkdir()
    _, _, _, manual_args = original_file(manual, client="chatgpt")
    with pytest.raises(ValueError):
        batch.preview(*manual_args, project, A, all_missing=True, confirmed=True)


def test_cli_preview_apply_and_read_only_journal_inspection(project_fixture, tmp_path, capsys):
    f = project_fixture
    args = f["args"]
    common = ["--bundle", str(args[0]), "--bundle-sha256", args[1], "--handoff-sha256", args[2],
              "--intake-sha256", args[3], "--project", str(f["project"]), "--confirm-isolated-project"]
    assert batch.main(["preview", *common, "--operation-id", A, "--all-missing"]) == 0
    plan = json.loads(capsys.readouterr().out)
    path = tmp_path / "retained-plan.json"
    io.write_json(path, plan)
    exact = [*common, "--plan", str(path), "--plan-sha256", plan["plan_sha256"], "--journal", str(f["journal"])]
    assert batch.main(["apply", *exact, "--confirm-client-stopped", "--confirm-exact-install"]) == 0
    receipt = json.loads(capsys.readouterr().out)
    assert receipt["installed_missing_skill_count"] == 2
    assert batch.main(["inspect-journal", *exact, "--batch-receipt-sha256", receipt["batch_receipt_sha256"]]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["current_exact_desired_file_count"] == 2
    assert not report["execution_authorized"]
    with pytest.raises(SystemExit) as exc:
        batch.main(["apply", *exact, "--confirm-client-stopped", "--confirm-exact-install"])
    assert exc.value.code == 2
    assert "Some selected files may already have been installed" in capsys.readouterr().err


def test_actual_batch_receipts_match_independent_cross_language_fixture(tmp_path, monkeypatch):
    _, _, _, args = original_file(tmp_path)
    root = tmp_path / "project"
    root.mkdir()
    folder = tmp_path / "journal"
    monkeypatch.setattr(bundles, "project_binding", lambda root, pin: P("a"))
    plan = batch.preview(*args, root, A, all_missing=True, confirmed=True)
    assert plan["preflight_audit"]["audit_sha256"] == "f4773905221ac295dfa8d8df4baa8cea4a7fb3fbf2c64202dd7fba7aa6e83824"
    assert plan["plan_sha256"] == "aa26dbb56579b55b3265dc2acb629648a87303d954cdd212bcc2d8384b45ab04"
    receipt = batch.apply(*args, root, plan, plan["plan_sha256"], folder, **CONFIRM)
    assert receipt["staged_sha256"] == "4bfbfe62f75903d2cc3a92c263b39b24bee2270eb98c544449fd0475d85776d1"
    assert receipt["individual_receipts"][0]["receipt_sha256"] == "ec6ecb7953f1ca871ff2e2daddb2978e5dd62fcc662d2954d092deb94087e594"
    assert receipt["batch_receipt_sha256"] == "f4d8d7917e56df13d1d43bf407abd43d930c1d5410c0fb3c3d4d2aa4e0816044"
    report = batch.inspect_journal(*args, root, plan, plan["plan_sha256"], folder,
                                  receipt["batch_receipt_sha256"], confirmed=True)
    assert report["inspection_sha256"] == "71b68145572a664ed9f148007278e833e397a89e5938f285b052ee36b87d04a0"
