"""The CI duration inventory plans shards deterministically and never loses or duplicates a test (#1712)."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

_SPEC = importlib.util.spec_from_file_location(
    "ci_inv", Path(__file__).resolve().parents[1] / "scripts" / "ci_test_duration_inventory.py")
inv = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(inv)

XML = """<testsuites><testsuite>
<testcase classname="tests.test_a" name="t1" time="5.0"/>
<testcase classname="tests.test_a" name="t2" time="1.0"/>
<testcase classname="tests.test_b" name="t1" time="4.0"><skipped/></testcase>
<testcase classname="tests.test_c.TestX" name="t1" time="2.0"><failure/></testcase>
<testcase classname="tests.test_d" name="t1" time="1.0"/>
</testsuite></testsuites>"""


def _report(tmp_path):
    path = tmp_path / "r.xml"
    path.write_text(XML)
    return str(path)


def test_files_are_summed_and_sharded_longest_first(tmp_path):
    result = inv.inventory([_report(tmp_path)], 2, ["tests/test_a.py", "tests/test_e.py"])
    assert result["total_seconds"] == 13.0 and result["files"] == 4
    assert [(s["files"], s["seconds"]) for s in result["shards"]] == [
        (["tests/test_a.py", "tests/test_d.py"], 7.0), (["tests/test_b.py", "tests/test_c.py"], 6.0)]
    assert result["verification"]["inventory_equal"] and result["verification"]["assigned_tests"] == 5
    assert result["unmeasured_files"] == ["tests/test_e.py"]
    assert result["slowest_files"][2]["outcomes"] == {"failed": 1}
    assert result["speedup_claimed"] is False


def test_plan_is_deterministic_and_verification_catches_loss(tmp_path):
    report = _report(tmp_path)
    assert inv.inventory([report], 3) == inv.inventory([report], 3)
    files = inv.read_reports([report])
    buckets = inv.plan_shards(files, 2)
    buckets[0]["files"] = []
    assert inv.verify(files, buckets)["missing_test_ids"] == 3
    buckets[0]["files"] = ["tests/test_a.py", "tests/test_d.py", "tests/test_b.py"]
    assert inv.verify(files, buckets)["duplicate_test_ids"] == 1
    with pytest.raises(ValueError):
        inv.plan_shards(files, 0)


def test_cli_writes_json(tmp_path, capsys):
    out = tmp_path / "plan.json"
    assert inv.main([_report(tmp_path), "--shards", "2", "--json", str(out)]) == 0
    assert "inventory_equal=True" in capsys.readouterr().out and out.exists()


def test_shard_runner_covers_every_file_once(tmp_path):
    spec = importlib.util.spec_from_file_location(
        "run_shard", Path(__file__).resolve().parents[1] / "scripts" / "run_test_shard.py")
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    plan = inv.inventory([_report(tmp_path)], 2)
    repo = ["tests/test_a.py", "tests/test_b.py", "tests/test_c.py", "tests/test_new.py"]  # d gone, new unplanned
    assert runner.shard_files(plan, 1, repo) == ["tests/test_a.py", "tests/test_new.py"]
    assert runner.shard_files(plan, 2, repo) == ["tests/test_b.py", "tests/test_c.py"]
    assert runner.all_shards_cover(plan, repo)
    with pytest.raises(ValueError):
        runner.shard_files(plan, 3, repo)
    with pytest.raises(ValueError):
        runner.shard_files({**plan, "verification": {"inventory_equal": False}}, 1, repo)
