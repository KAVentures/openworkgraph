"""Local native shadow case preparation delegates to the real Node observer."""
from copy import deepcopy
import json
import shutil

import pytest

from shared import native_skill_shadow_case_prepare as shadow
from shared import native_skill_local_io as io
from shared import native_skill_project_bundle as bundles

from test_native_skill_project_bundle import original_file, package_fixture, install_fixture, repin
from test_native_skill_remediation_prepare import files_in

P = lambda c: c * 64
NODE = shutil.which("node")


def handoff(audit, package):
    row = package["row"]
    return io.seal(shadow.HANDOFF, {
        "mixed_fleet_report_sha256": P("1"), "baseline_sha256": P("2"),
        "mixed_ledger_sha256": P("3"), "following_checkpoint_sha256": P("4"),
        "project_id": audit["project_id"], "reviewer_id": "handoff_reviewer",
        "review_record_sha256": P("5"), "selected_skill_count": 1,
        "rows": [{
            "project_id": audit["project_id"], "skill_name": row["skill_name"],
            "desired_package_sha256": row["package_sha256"], "case_selection_review_sha256": P("6"),
            "preparation_sha256": P("7"), "preview_sha256": P("8"), "mixed_review_sha256": P("9"),
            "step_receipt_sha256": P("a"), "independent_final_receipt_sha256": P("b"),
            "following_capture_sha256": P("c"), "following_audit_sha256": audit["audit_sha256"],
            "required_separate_reviews": [
                "fresh_exact_local_setup_review", "independent_case_and_task_selection",
                "company_policy_and_tool_scope", "isolated_native_client_observation",
                "independent_output_and_source_outcome_review",
            ],
            "invocation_required_but_not_established": True,
        }],
        "shadow_design_only": True, "actual_shadow_test_authorized": False,
        "source_case_association_verified": False, "includes_private_instruction_text": False,
        "original_private_library_included": False, "other_project_material_included": False,
        **dict.fromkeys(shadow.HANDOFF_FLAGS, False),
    }, "handoff_sha256")


def roster(audit, design, package, case):
    row = package["row"]
    skill = package["material"]["manifest"]["files"][f"claude/{row['skill_name']}/SKILL.md"]
    return io.seal(shadow.ROSTER, {
        "shadow_design_handoff_sha256": design["handoff_sha256"],
        "mixed_fleet_report_sha256": design["mixed_fleet_report_sha256"],
        "following_checkpoint_sha256": design["following_checkpoint_sha256"],
        "project_id": audit["project_id"], "client": audit["client"], "bundle_sha256": audit["bundle_sha256"],
        "collection_handoff_sha256": audit["handoff_sha256"], "intake_sha256": audit["intake_sha256"],
        "following_capture_sha256": design["rows"][0]["following_capture_sha256"],
        "following_audit_sha256": audit["audit_sha256"], "project_binding_sha256": audit["project_binding_sha256"],
        "reviewer_id": "case_reviewer", "review_record_sha256": P("d"), "selected_skill_count": 1, "case_count": 1,
        "skills": [{
            "skill_name": row["skill_name"], "desired_package_sha256": row["package_sha256"],
            "archive_file_sha256": row["archive_file_sha256"], "inspection_sha256": row["inspection_sha256"],
            "desired_skill_sha256": skill["sha256"], "desired_skill_bytes": skill["bytes"],
            "case_selection_review_sha256": design["rows"][0]["case_selection_review_sha256"],
        }],
        "cases": [case], "declared_case_type_counts": {k: int(k == case["case_type"]) for k in shadow.CASE_TYPES},
        "separate_private_originals_required": True, "shadow_design_only": True,
        "project_change_performed": False, "includes_private_instruction_text": False,
        "other_project_material_included": False, **shadow.flags(),
    }, "roster_sha256")


@pytest.fixture
def scenario(tmp_path):
    desired = package_fixture("invoice-review", "PRIVATE reviewed invoice task. Ä 😀\n")
    other = package_fixture("unselected-skill", "PRIVATE other selected project instruction.\n")
    value, checked, packages, bundle_args = original_file(tmp_path, packages=[desired, other])
    project = tmp_path / "project"
    project.mkdir()
    target = install_fixture(project, desired)
    other_target = install_fixture(project, other)
    (project / ".claude" / "settings.json").write_text("PRIVATE settings; preserve")
    (project / "keep.txt").write_text("leave intact")
    audit = bundles.audit_project(*bundle_args, project, confirmed=True)
    task = tmp_path / "case-command.txt"
    task.write_bytes("/invoice-review synthetic Ä 😀".encode("utf-8"))
    policy = tmp_path / "policy.json"
    io.write_json(policy, {"mode": "isolated", "PRIVATE": "reviewed policy"})
    tools = tmp_path / "reviewed-tools.json"
    names = ["mcp__source__lookup", "Read"]
    io.write_json(tools, names)
    case = {
        "case_id": "case_a", "skill_name": "invoice-review", "case_type": "representative",
        "task_sha256": io.sha(task.read_bytes()), "policy_record_sha256": io.sha(policy.read_bytes()),
        "reviewed_tool_names_sha256": io.sha(io.canonical(sorted(names))), "reviewed_tool_count": len(names),
        "review_rubric_sha256": P("e"), "source_check_spec_sha256": P("f"), "case_review_sha256": P("a"),
    }
    design = handoff(audit, desired)
    original = roster(audit, design, desired, case)
    handoff_path = tmp_path / "handoff.json"
    roster_path = tmp_path / "roster.json"
    io.write_json(handoff_path, design)
    io.write_json(roster_path, original)
    return {
        "desired": desired, "other": other, "bundle": value, "checked": checked,
        "bundle_args": bundle_args, "audit": audit, "project": project, "target": target,
        "other_target": other_target, "task": task, "policy": policy, "tools": tools,
        "design": design, "roster": original, "handoff_path": handoff_path,
        "roster_path": roster_path, "destination": tmp_path / "private-case",
    }


def common(f):
    return (f["roster_path"], f["roster"]["roster_sha256"], f["handoff_path"],
            f["design"]["handoff_sha256"], f["bundle_args"][0], f["project"], "case_a",
            f["task"], f["policy"], f["tools"], "2.1.100", f["destination"])


def prepare(f, **options):
    return shadow.prepare(*common(f), **({"confirmed": True} | options))


def verify(f, pin):
    return shadow.verify_preparation(*common(f), pin, confirmed=True)


def test_read_only_case_basis_and_exact_original_pins(scenario):
    f = scenario
    before = files_in(f["project"])
    ctx = shadow.load_basis(*common(f)[:7])
    assert ctx.case["case_id"] == "case_a"
    assert ctx.skill["desired_package_sha256"] == f["desired"]["row"]["package_sha256"]
    assert shadow.read_case_originals(ctx, f["task"], f["policy"], f["tools"]) == ["Read", "mcp__source__lookup"]
    assert shadow.expected_setup(ctx)["operation"] == "review"
    assert files_in(f["project"]) == before
    assert not f["destination"].exists()


@pytest.mark.skipif(NODE is None, reason="Native observer requires Node")
def test_real_node_prepare_and_verify_preserve_project_and_other_files(scenario):
    f = scenario
    before = files_in(f["project"])
    result = prepare(f)
    assert set(p.name for p in f["destination"].iterdir()) == shadow.PRIVATE_FILES
    assert result["setup_receipt"]["operation"] == "review"
    assert result["setup_receipt_sha256"] == result["setup_receipt"]["receipt_sha256"]
    assert result["observation_plan"]["package_sha256"] == f["desired"]["row"]["package_sha256"]
    assert result["observation_plan"]["task_sha256"] == f["roster"]["cases"][0]["task_sha256"]
    assert result["observation_plan"]["policy_record_sha256"] == f["roster"]["cases"][0]["policy_record_sha256"]
    assert result["observation_plan"]["expected_hook_types"] == list(shadow.HOOKS)
    assert result["native_observation_preparation_performed"] is True
    assert result["client_started"] is False
    assert result["settings_modified"] is False
    assert all(result[k] is False for k in shadow.FLAGS)
    folder = f["destination"]
    assert {p.name for p in (folder / "packages").iterdir()} == {f["desired"]["row"]["package_sha256"]}
    assert not list((folder / "capture/events").iterdir())
    assert result["hook_fragment_file_sha256"] == io.sha((folder / "capture/hook-fragment.json").read_bytes())
    assert result["observation_plan_file_sha256"] == io.sha((folder / "capture/plan.json").read_bytes())
    assert result["setup_file_sha256"] == io.sha((folder / "setup-receipt.json").read_bytes())
    text = io.canonical(result).decode("utf-8")
    for value in ("PRIVATE reviewed invoice task", "PRIVATE other selected project instruction",
                  "PRIVATE settings", "synthetic Ä", "reviewed policy", "mcp__source__lookup",
                  str(f["project"]), str(folder)):
        assert value not in text
    assert files_in(f["project"]) == before
    private_before = files_in(folder)
    assert verify(f, result["preparation_sha256"]) == result
    assert files_in(folder) == private_before
    assert files_in(f["project"]) == before


@pytest.mark.parametrize("kind", ["task", "policy", "tool-name", "tool-count", "tool-duplicate",
                                  "tool-option", "other-skill", "selected-skill", "wrong-command"])
def test_changed_exact_case_or_full_selected_audit_refused_before_preparation(scenario, kind):
    f = scenario
    if kind == "task":
        f["task"].write_bytes(f["task"].read_bytes() + b"\n")
    elif kind == "policy":
        f["policy"].write_bytes(b"changed")
    elif kind == "tool-name":
        f["tools"].write_bytes(b'["Read","Write"]')
    elif kind == "tool-count":
        f["tools"].write_bytes(b'["Read"]')
    elif kind == "tool-duplicate":
        f["tools"].write_bytes(b'["Read","Read"]')
    elif kind == "tool-option":
        f["tools"].write_bytes(b'["Read","--tool"]')
    elif kind == "other-skill":
        (f["other_target"] / "SKILL.md").write_bytes(b"later edit")
    elif kind == "selected-skill":
        (f["target"] / "SKILL.md").write_bytes(b"later edit")
    else:
        f["task"].write_bytes(b"/unselected-skill synthetic")
        case = {**f["roster"]["cases"][0], "task_sha256": io.sha(f["task"].read_bytes())}
        f["roster"] = repin(f["roster"], "roster_sha256", cases=[case])
        f["roster_path"].write_bytes(io.canonical(f["roster"]))
    before = files_in(f["project"])
    with pytest.raises(ValueError):
        prepare(f)
    assert not f["destination"].exists()
    assert files_in(f["project"]) == before


@pytest.mark.parametrize("kind", ["wrong-pin", "handoff-pin", "case", "client-version", "unconfirmed", "overlap"])
def test_independent_inputs_and_explicit_preparation_confirmation(scenario, kind):
    f = scenario
    args = list(common(f))
    if kind in ("wrong-pin", "handoff-pin", "case", "client-version", "overlap"):
        index, replacement = {
            "wrong-pin": (1, P("0")), "handoff-pin": (3, P("0")),
            "case": (6, "unknown_case"), "client-version": (10, "--invalid"),
            "overlap": (11, f["project"] / "private-case"),
        }[kind]
        args[index] = replacement
    with pytest.raises(ValueError):
        shadow.prepare(*args, confirmed=kind != "unconfirmed")
    assert not f["destination"].exists()


@pytest.mark.parametrize("kind", ["authority", "extra-case-content", "duplicate-case",
                                  "no-representative", "wrong-skill", "bool-count", "wrong-audit",
                                  "wrong-binding", "handoff-authority"])
def test_repinned_invalid_shadow_roster_or_handoff_refused(scenario, kind):
    f = scenario
    original = f["roster"]
    cases = deepcopy(original["cases"])
    if kind == "authority":
        updates = {"actual_shadow_test_authorized": True}
    elif kind == "extra-case-content":
        cases[0]["task_text"] = "PRIVATE extra"
        updates = {"cases": cases}
    elif kind == "duplicate-case":
        updates = {"cases": cases + cases, "case_count": 2}
    elif kind == "no-representative":
        cases[0]["case_type"] = "exception"
        updates = {"cases": cases, "declared_case_type_counts": {"representative": 0, "exception": 1,
                   "boundary": 0, "negative_control": 0}}
    elif kind == "wrong-skill":
        cases[0]["skill_name"] = "unselected-skill"
        updates = {"cases": cases}
    elif kind == "bool-count":
        updates = {"case_count": True}
    elif kind == "wrong-audit":
        updates = {"following_audit_sha256": P("0")}
    elif kind == "wrong-binding":
        updates = {"project_binding_sha256": P("0")}
    else:
        design = repin(f["design"], "handoff_sha256", actual_shadow_test_authorized=True)
        f["design"] = design
        f["handoff_path"].write_bytes(io.canonical(design))
        updates = {"shadow_design_handoff_sha256": design["handoff_sha256"]}
    f["roster"] = repin(original, "roster_sha256", **updates)
    f["roster_path"].write_bytes(io.canonical(f["roster"]))
    with pytest.raises(ValueError):
        prepare(f)
    assert not f["destination"].exists()


@pytest.mark.skipif(NODE is None, reason="Native observer requires Node")
@pytest.mark.parametrize("relative", ["setup-receipt.json", "capture/plan.json", "capture/private-config.json",
                                      "capture/hook-fragment.json", "case-preparation.json"])
def test_preparation_verification_refuses_changed_private_artifact(scenario, relative):
    f = scenario
    receipt = prepare(f)
    file = f["destination"] / relative
    original = file.read_bytes()
    value = io.decode_json(original)
    value["unexpected"] = True
    file.write_bytes(io.canonical(value))
    with pytest.raises(ValueError):
        verify(f, receipt["preparation_sha256"])
    file.write_bytes(original)
    assert verify(f, receipt["preparation_sha256"]) == receipt


@pytest.mark.skipif(NODE is None, reason="Native observer requires Node")
def test_existing_capture_events_and_later_project_drift_not_fresh_preparation(scenario):
    f = scenario
    receipt = prepare(f)
    event = f["destination"] / "capture/events/unexpected.json"
    io.write_json(event, {"not": "an actual observation"})
    with pytest.raises(ValueError):
        verify(f, receipt["preparation_sha256"])
    event.unlink()
    (f["other_target"] / "SKILL.md").write_bytes(b"later unrelated selected file edit")
    with pytest.raises(ValueError):
        verify(f, receipt["preparation_sha256"])
    assert (f["other_target"] / "SKILL.md").read_bytes() == b"later unrelated selected file edit"


@pytest.mark.skipif(NODE is None, reason="Native observer requires Node")
def test_tool_array_order_can_change_without_changing_reviewed_scope(scenario):
    f = scenario
    receipt = prepare(f)
    f["tools"].write_bytes(b'["Read","mcp__source__lookup"]')
    assert verify(f, receipt["preparation_sha256"]) == receipt


def test_existing_private_destination_not_overwritten(scenario):
    f = scenario
    f["destination"].mkdir()
    keep = f["destination"] / "keep.txt"
    keep.write_text("unchanged")
    with pytest.raises(ValueError):
        prepare(f)
    assert keep.read_text() == "unchanged"


@pytest.mark.skipif(NODE is None, reason="Native observer requires Node")
def test_cli_preparation_and_fresh_verification(scenario, capsys):
    f = scenario
    a = common(f)
    args = ["--roster", str(a[0]), "--roster-sha256", a[1], "--handoff", str(a[2]), "--handoff-sha256", a[3],
            "--bundle", str(a[4]), "--project", str(a[5]), "--case-id", a[6], "--task", str(a[7]),
            "--policy", str(a[8]), "--tools", str(a[9]), "--client-version", a[10], "--directory", str(a[11]),
            "--confirm-isolated-preparation-only"]
    assert shadow.main(["prepare", *args]) == 0
    receipt = json.loads(capsys.readouterr().out)
    assert shadow.main(["verify-preparation", *args, "--preparation-sha256", receipt["preparation_sha256"]]) == 0
    assert json.loads(capsys.readouterr().out) == receipt
