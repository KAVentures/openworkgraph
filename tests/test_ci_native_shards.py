"""The sharded native suite must run every test exactly once and fail closed (#1712)."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from scripts import ci_native_shards as shards
from scripts import ci_workflow_contract as contract
from test_ci_test_sharding import report, repin

ROOT = Path(__file__).resolve().parents[1]
NODES = ["tests/test_a.py::test_1", "tests/test_a.py::test_2", "tests/test_b.py::test_3"]


def native_workflow():
    return contract.load_yaml((ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8"))


@pytest.mark.parametrize("count", [1, 3, 5, 6])
def test_every_repository_test_file_is_in_exactly_one_shard(count):
    planned = shards.plan(ROOT, count)
    files = [name for shard in planned for name in shard]
    assert len(planned) == count and all(planned)
    assert len(files) == len(set(files))
    assert set(files) == {p.relative_to(ROOT).as_posix() for p in (ROOT / "tests").rglob("test_*.py")}
    assert planned == shards.plan(ROOT, count)


def test_unmeasured_and_deleted_files_need_no_bookkeeping(tmp_path):
    (tmp_path / "tests/sub").mkdir(parents=True)
    for name in ("test_slow", "test_quick", "sub/test_new"):
        (tmp_path / f"tests/{name}.py").write_text("")
    (tmp_path / shards.DURATIONS).write_text(json.dumps(
        {"tests/test_slow.py": 60, "tests/test_quick.py": 1, "tests/test_deleted.py": 5}))
    assert shards.plan(tmp_path, 2) == [["tests/test_slow.py"], ["tests/sub/test_new.py", "tests/test_quick.py"]]
    for count in (0, 4):
        with pytest.raises(ValueError, match="cannot split"):
            shards.plan(tmp_path, count)


@pytest.fixture
def records(tmp_path):
    def write(name, value):
        (tmp_path / f"{name}.json").write_text(json.dumps(repin(value)))
    write("collection", report(NODES, "collection"))
    write("shard-1", report(NODES[:2]))
    write("shard-2", report(NODES[2:]))
    return tmp_path, write


def test_complete_passing_shards_are_accepted(records):
    result = shards.verify(records[0], 2)
    assert result["tests"] == 3 and result["outcomes"] == {"passed": 3}


@pytest.mark.parametrize("change,reason", [
    (lambda r: r.update(exit_status=1), "did not pass"),
    (lambda r: r["tests"][0]["phases"].pop("call"), "did not pass"),
    (lambda r: r["tests"][0]["phases"]["call"].update(outcome="failed"), "did not pass"),
    (lambda r: r.update(tests=report(NODES[1:])["tests"]), "ran more than once"),
    (lambda r: r.update(tests=report(["tests/test_c.py::test_x"])["tests"]), "never ran"),
    (lambda r: r.update(tests=report([NODES[2], "tests/test_c.py::test_x"])["tests"]), "not in the complete"),
    (lambda r: r.update(deselected_count=1), "incomplete or filtered"),
    (lambda r: r.update(invalid_metadata=1, tests=[]), "test name is longer than 4096"),
    (lambda r: r["after"].update(repository_databases_absent=False), "database assertion"),
    (lambda r: [r.update(commit_sha="c" * 40), r["before"].update(head="c" * 40), r["after"].update(head="c" * 40)],
     "another commit"),
])
def test_incomplete_or_failed_shards_are_refused(records, change, reason):
    folder, write = records
    value = report(NODES[2:])
    change(value)
    write("shard-2", value)
    with pytest.raises(ValueError, match=reason):
        shards.verify(folder, 2)


def test_missing_or_edited_records_are_refused(records):
    folder, _ = records
    with pytest.raises(ValueError, match="shard-3.json is missing"):
        shards.verify(folder, 3)
    with pytest.raises(ValueError, match="never ran"):
        shards.verify(folder, 1)
    text = (folder / "shard-1.json").read_text()
    (folder / "shard-1.json").write_text(text.replace("test_1", "test_9"))
    with pytest.raises(ValueError, match="pin"):
        shards.verify(folder, 2)


def test_real_shards_of_a_repository_verify_and_a_failure_does_not(tmp_path):
    repo, out = tmp_path / "repo", tmp_path / "records"
    (repo / "tests").mkdir(parents=True)
    scripts = ("__init__", "ci_native_shards", "ci_native_shard_plugin", "ci_test_inventory_plugin", "ci_test_sharding", "ci_batch_audit",
               "ci_queue_inventory", "ci_test_duration_inventory")
    (repo / "scripts").mkdir()
    for name in scripts:
        source = ROOT / f"scripts/{name}.py"
        if source.is_file():
            (repo / f"scripts/{name}.py").write_bytes(source.read_bytes())
    (repo / ".gitignore").write_text("__pycache__/\n.pytest_cache/\n")
    (repo / "tests/ci_test_durations.json").write_text("{}")
    (repo / "tests/test_one.py").write_text("import pytest\n@pytest.mark.parametrize('x',['a','é'])\ndef test_x(x): pass\n",
                                            encoding="utf-8")
    (repo / "tests/test_two.py").write_text("import os, sys\ndef test_y(): assert not os.environ.get('BREAK')\n"
                                            # Each shard starts with the complete suite imported.
                                            "def test_z(): assert 'test_one' in sys.modules\n")

    def call(*args, **env):
        import os
        environment = {k: v for k, v in os.environ.items() if k not in ("PYTEST_ADDOPTS", "GITHUB_STEP_SUMMARY")}
        return subprocess.run(args, cwd=repo, env={**environment, **env}, capture_output=True, text=True, timeout=120)

    for args in (["init", "-q"], ["add", "."],
                 ["-c", "user.name=T", "-c", "user.email=t@example.invalid", "commit", "-qm", "x"]):
        done = call("git", *args)
        assert done.returncode == 0, done.stderr
    tool = [sys.executable, "-m", "scripts.ci_native_shards"]
    for shard in "12":
        done = call(*tool, "run", "--shard", shard, "--shards", "2", "--record", str(out), "--",
                    f"--junitxml={tmp_path / shard}.xml")
        assert done.returncode == 0, done.stdout + done.stderr
        assert (tmp_path / f"{shard}.xml").is_file()
    done = call(*tool, "verify", "--shards", "2", "--records", str(out))
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout)["tests"] == 4

    # The Linux repeat has no record, and a failing shard fails its job.
    assert call(*tool, "run", "--shard", "2", "--shards", "2", BREAK="1").returncode == 1
    (out / "shard-2.json").unlink()
    call(*tool, "run", "--shard", "2", "--shards", "2", "--record", str(out), BREAK="1")
    done = call(*tool, "verify", "--shards", "2", "--records", str(out))
    assert done.returncode == 1 and "shard 2 did not pass" in done.stderr


def test_a_test_name_the_gate_cannot_record_stops_shard_one_before_it_runs(tmp_path, monkeypatch, capsys):
    # Otherwise every shard passes, and the gate refuses them all hours later.
    commands = []

    def fake(command, **_):
        commands.append(command)
        target = Path(command[command.index("--owg-ci-record") + 1])
        target.write_text(json.dumps(repin({**report(NODES, "collection"), "invalid_metadata": 1, "tests": []})))
        return subprocess.CompletedProcess(command, 0)
    monkeypatch.setattr(shards, "subprocess", type("fake", (), {
        "run": staticmethod(fake), "DEVNULL": None, "SubprocessError": subprocess.SubprocessError,
        "check_output": staticmethod(lambda *_, **__: "a" * 40)}))
    assert shards.main(["run", "--shard", "1", "--shards", "2", "--record", str(tmp_path)]) == 1
    assert len(commands) == 1 and "test name is longer" in capsys.readouterr().err


def test_workflow_runs_every_shard_the_gate_expects():
    jobs = native_workflow()["jobs"]
    matrix = jobs["pytest-shard"]["strategy"]["matrix"]
    counts = contract.shard_counts(jobs["pytest-shard"])
    assert counts == contract.shard_counts(jobs["pytest"])
    excluded = {(row["os"], row["shard"]) for row in matrix["exclude"]}
    for system in matrix["os"]:
        assert [n for n in matrix["shard"] if (system, n) not in excluded] == list(range(1, counts[system] + 1))
    assert jobs["pytest"]["name"] == "pytest (${{ matrix.os }}, ${{ matrix.python-version }})"
    assert jobs["pytest"]["strategy"]["matrix"]["python-version"] == ["3.11"]
    # A shard that failed at any step, including the Linux repeat, uploads no record.
    last = jobs["pytest-shard"]["steps"][-1]
    assert last["with"]["name"].startswith("shard-record-") and "if" not in last
    assert last["with"]["if-no-files-found"] == "error"


def test_contract_audit_recognises_the_shards_and_notices_weakening():
    assert all(contract.native_contract(native_workflow()).values())
    for change in (lambda j: j["pytest"]["steps"].pop(), lambda j: j["pytest"].pop("needs"),
                   lambda j: j["pytest"]["strategy"]["matrix"]["include"][0].update(shards=5),
                   lambda j: j["pytest-shard"]["env"].update(SHARD_ARGS="--shard 1 --shards 1"),
                   lambda j: j["pytest-shard"]["strategy"]["matrix"]["os"].pop(),
                   lambda j: j["pytest-shard"]["steps"].__delitem__(slice(-3, None))):
        document = native_workflow()
        change(document["jobs"])
        assert not all(contract.native_contract(document).values())
