"""Read-only selected project fleet audit capture, with actual temporary files."""
from copy import deepcopy
import json
from types import SimpleNamespace
import re

import pytest

from shared import native_skill_fleet_audit as fleet
from shared import native_skill_local_io as io
from shared import native_skill_project_bundle as bundles

from test_native_skill_project_bundle import original_file, package_fixture, install_fixture, repin

P = lambda c: c * 64
MINUTE = 200
OPERATOR = "operator_a"


def make_request(checked, *, opened=100, **overrides):
    info = checked.inspection
    return io.seal(fleet.REQUEST, {
        "scope_sha256": P("7"), "project_id": info["project_id"],
        "client": info["client"], "bundle_sha256": info["bundle_sha256"],
        "handoff_sha256": info["handoff_sha256"], "intake_sha256": info["intake_sha256"],
        "opened_minute": opened, "selected_package_count": len(checked.packages),
        "selected_packages": fleet.selected_rows(checked),
        "includes_private_instruction_text": False, "other_projects_included": False,
        "read_only_audit_requested": True, **fleet.flags(), **overrides,
    }, "request_sha256")


def files_in(root):
    return {p.relative_to(root).as_posix(): p.read_bytes()
            for p in root.rglob("*") if p.is_file()}


@pytest.fixture
def scenario(tmp_path, monkeypatch):
    value, checked, packages, args = original_file(
        tmp_path, packages=[package_fixture("exact-skill"), package_fixture("missing-skill"),
                            package_fixture("different-skill")])
    by = {p["row"]["skill_name"]: p for p in packages}
    root = tmp_path / "project"
    root.mkdir()
    install_fixture(root, by["exact-skill"])
    install_fixture(root, by["different-skill"], raw=b"private local existing instruction")
    (root / ".claude" / "settings.json").write_text("private settings")
    unrelated = root / ".claude" / "skills" / "unrelated-skill"
    unrelated.mkdir()
    (unrelated / "SKILL.md").write_text("private unrelated skill")
    req = make_request(checked)
    path = tmp_path / "request.json"
    io.write_json(path, req)
    monkeypatch.setattr(fleet, "time", SimpleNamespace(time=lambda: MINUTE * 60))
    return {"value": value, "checked": checked, "packages": packages,
            "args": args, "root": root, "request": req, "request_path": path}


def capture(f, *, request=None, confirmed=True, operator=OPERATOR, project=None):
    if request is None:
        request = f["request"]
    return fleet.capture_audit(f["request_path"], request["request_sha256"],
                               *f["args"], operator,
                               f["root"] if project is None else project,
                               confirmed=confirmed)


def test_exact_selected_request_and_capture_without_project_writes(scenario):
    f = scenario
    before = files_in(f["root"])
    result = capture(f)
    io.verify(result, result["capture_sha256"], fleet.CAPTURE, "capture_sha256")
    assert result["scope_sha256"] == f["request"]["scope_sha256"]
    assert result["request_sha256"] == f["request"]["request_sha256"]
    assert result["declared_capture_minute"] == MINUTE
    assert result["operator_id"] == OPERATOR
    assert re.fullmatch(r"[a-f0-9]{32}", result["run_id"])
    rows = {r["skill_name"]: r for r in result["audit"]["rows"]}
    assert rows["exact-skill"]["state"] == "exact_desired_skill_bytes_present"
    assert rows["missing-skill"]["state"] == "missing_skill"
    assert rows["different-skill"]["state"] == "different_skill_bytes"
    assert rows["different-skill"]["current_skill_sha256"] == io.sha(b"private local existing instruction")
    assert result["audit_sha256"] == result["audit"]["audit_sha256"]
    assert result["fresh_local_read_declared"]
    assert not result["local_clock_independently_verified"]
    assert all(result[k] is False for k in fleet.FLAGS)
    assert files_in(f["root"]) == before
    serialized = io.canonical(result).decode()
    for secret in ("private local existing instruction", "private settings",
                   "private unrelated skill", "unrelated-skill", str(f["root"])):
        assert secret not in serialized


def test_identical_audit_can_be_reobserved_with_distinct_run_id(scenario):
    f = scenario
    a = capture(f)
    b = capture(f)
    assert a["audit_sha256"] == b["audit_sha256"]
    assert a["declared_capture_minute"] == b["declared_capture_minute"]
    assert a["run_id"] != b["run_id"]
    assert a["capture_sha256"] != b["capture_sha256"]
    target = f["root"] / ".claude/skills/different-skill/SKILL.md"
    target.write_bytes(b"later observed edit")
    c = capture(f)
    assert c["audit_sha256"] != b["audit_sha256"]
    assert c["run_id"] not in (a["run_id"], b["run_id"])


@pytest.mark.parametrize("kind", ["scope", "project", "client", "bundle", "handoff", "intake",
                                 "count", "bool-count", "rows", "row-pin", "row-size", "row-order",
                                 "authority", "privacy", "other-projects", "extra-field"])
def test_repinned_invalid_request_is_refused(scenario, kind):
    f = scenario
    req = f["request"]
    rows = deepcopy(req["selected_packages"])
    if kind == "scope":
        changes = {"scope_sha256": "bad"}
    elif kind == "project":
        changes = {"project_id": "project_other"}
    elif kind == "client":
        changes = {"client": "chatgpt"}
    elif kind == "bundle":
        changes = {"bundle_sha256": P("0")}
    elif kind == "handoff":
        changes = {"handoff_sha256": P("0")}
    elif kind == "intake":
        changes = {"intake_sha256": P("0")}
    elif kind == "count":
        changes = {"selected_package_count": 1}
    elif kind == "bool-count":
        changes = {"selected_package_count": True}
    elif kind == "rows":
        changes = {"selected_packages": rows[:-1]}
    elif kind == "row-pin":
        rows[0]["desired_skill_sha256"] = P("0")
        changes = {"selected_packages": rows}
    elif kind == "row-size":
        rows[0]["desired_skill_bytes"] = True
        changes = {"selected_packages": rows}
    elif kind == "row-order":
        changes = {"selected_packages": rows[::-1]}
    elif kind == "authority":
        changes = {"deployment_verified": True}
    elif kind == "privacy":
        changes = {"includes_private_instruction_text": True}
    elif kind == "other-projects":
        changes = {"other_projects_included": True}
    else:
        changes = {"raw_project_path": "/private/path"}
    bad = repin(req, "request_sha256", **changes)
    f["request_path"].write_bytes(io.canonical(bad))
    before = files_in(f["root"])
    with pytest.raises(ValueError):
        capture(f, request=bad)
    assert files_in(f["root"]) == before


def test_request_wrong_pin_unconfirmed_and_unsafe_operator_refused(scenario):
    f = scenario
    with pytest.raises(ValueError):
        fleet.capture_audit(f["request_path"], P("0"), *f["args"], OPERATOR,
                            f["root"], confirmed=True)
    with pytest.raises(ValueError):
        capture(f, confirmed=False)
    with pytest.raises(ValueError):
        capture(f, operator="../private")
    with pytest.raises(ValueError):
        fleet.capture_audit(f["request_path"], f["request"]["request_sha256"],
                            *f["args"][:-1], P("0"), OPERATOR, f["root"], confirmed=True)


def test_local_clock_before_scope_or_backward_movement_refused(scenario, monkeypatch):
    f = scenario
    monkeypatch.setattr(fleet, "time", SimpleNamespace(time=lambda: 99 * 60))
    with pytest.raises(ValueError):
        capture(f)
    times = iter([MINUTE * 60, (MINUTE - 1) * 60])
    monkeypatch.setattr(fleet, "time", SimpleNamespace(time=lambda: next(times)))
    with pytest.raises(ValueError):
        capture(f)


def test_manual_client_capture_reports_unsupported_without_fs_binding(tmp_path, monkeypatch):
    _, checked, _, args = original_file(tmp_path, client="chatgpt")
    req = make_request(checked)
    path = tmp_path / "request.json"
    io.write_json(path, req)
    monkeypatch.setattr(fleet, "time", SimpleNamespace(time=lambda: MINUTE * 60))
    result = fleet.capture_audit(path, req["request_sha256"], *args, OPERATOR,
                                 confirmed=True)
    assert result["audit"]["rows"][0]["state"] == "client_not_supported"
    assert result["audit"]["project_binding_sha256"] is None
    assert not result["actual_installed_version_verified"]
    project = tmp_path / "project"
    project.mkdir()
    with pytest.raises(ValueError):
        fleet.capture_audit(path, req["request_sha256"], *args, OPERATOR,
                            project, confirmed=True)
    assert list(project.iterdir()) == []


def test_cli_returns_exact_capture_json_and_no_private_path_in_error(scenario, capsys):
    f = scenario
    args = f["args"]
    common = ["--request", str(f["request_path"]), "--request-sha256", f["request"]["request_sha256"],
              "--bundle", str(args[0]), "--bundle-sha256", args[1], "--handoff-sha256", args[2],
              "--intake-sha256", args[3], "--operator-id", OPERATOR, "--project", str(f["root"]),
              "--confirm-read-only-isolated-audit"]
    assert fleet.main(common) == 0
    result = json.loads(capsys.readouterr().out)
    io.verify(result, result["capture_sha256"], fleet.CAPTURE, "capture_sha256")
    assert result["declared_capture_minute"] == MINUTE
    wrong = common.copy()
    wrong[wrong.index("--request-sha256") + 1] = P("0")
    with pytest.raises(SystemExit) as exc:
        fleet.main(wrong)
    assert exc.value.code == 2
    assert str(f["root"]) not in capsys.readouterr().err
