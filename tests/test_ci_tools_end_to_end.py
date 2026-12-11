"""Exercise the CI review tools through their actual CLI and Git/pytest processes."""
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest
from scripts import ci_test_sharding as shard

ROOT = Path(__file__).resolve().parents[1]


def command(args, cwd, expected=0):
    env = os.environ.copy()
    env['PYTHONPATH'] = str(ROOT)
    env.pop('PYTEST_ADDOPTS', None)
    env['PYTEST_DISABLE_PLUGIN_AUTOLOAD'] = '1'
    result = subprocess.run(args, cwd=cwd, env=env, capture_output=True, text=True, timeout=60)
    assert result.returncode == expected, result.stdout + result.stderr
    return result.stdout.strip()


def git(repo, *args):
    return command(['git', *args], repo)


def cli(repo, module, *args, expected=0):
    return command([sys.executable, '-m', 'scripts.' + module, *map(str, args)], repo, expected)


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def write(path, value):
    path.write_text(json.dumps(value), encoding='utf-8')
    return path


@pytest.fixture
def project(tmp_path):
    repo = tmp_path / 'repo'
    repo.mkdir()
    git(repo, 'init', '-b', 'main')
    git(repo, 'config', 'user.email', 'test@example.invalid')
    git(repo, 'config', 'user.name', 'Test')
    (repo / 'test_alpha.py').write_text('import pytest\n@pytest.mark.parametrize("x",[1,2])\ndef test_alpha(x): assert x>0\n', encoding='utf-8')
    (repo / 'test_beta.py').write_text('import pytest\ndef test_beta(): assert True\n@pytest.mark.skip(reason="synthetic")\ndef test_skip(): pass\n', encoding='utf-8')
    (repo / 'test_gamma.py').write_text('import pytest\n@pytest.mark.xfail(reason="synthetic")\ndef test_gamma(): assert False\n', encoding='utf-8')
    git(repo, 'add', '.')
    git(repo, 'commit', '-m', 'baseline')
    return repo, git(repo, 'rev-parse', 'HEAD')


def record(repo, head, path, mode='execution', expected=0):
    args = [sys.executable, '-m', 'pytest', '-q', '-p', 'scripts.ci_test_inventory_plugin',
            '--owg-ci-record', str(path), '--owg-ci-commit', head, '--owg-ci-scope', path.stem]
    if mode == 'collection':
        args.append('--collect-only')
    command(args, repo, expected)
    return read(path) if path.exists() else None


def test_real_two_clone_sharding_cli_and_exact_outcome_union(tmp_path, project):
    repo, head = project
    collection_path = tmp_path / 'collection.json'
    baseline_path = tmp_path / 'baseline.json'
    collection = record(repo, head, collection_path, 'collection')
    baseline = record(repo, head, baseline_path)
    repeat = record(repo, head, tmp_path / 'same-checkout-repeat.json')
    assert {n['nodeid']:shard.outcome(n['phases']) for n in baseline['tests']} == {
        n['nodeid']:shard.outcome(n['phases']) for n in repeat['tests']}
    plan_path = tmp_path / 'plan.json'
    common = ('--collection', collection_path, '--baseline', baseline_path)
    cli(repo, 'ci_test_sharding', 'plan', *common, '--collection-sha256', collection['inventory_sha256'],
        '--baseline-sha256', baseline['inventory_sha256'], '--shards', 2, '--output', plan_path)
    plan = read(plan_path)
    assert plan['test_count'] == 5
    reports = []
    for number in (1, 2):
        clone = tmp_path / ('checkout-%s' % number)
        git(tmp_path, 'clone', '--no-local', str(repo), str(clone))
        assert git(clone, 'rev-parse', 'HEAD') == head
        output = tmp_path / ('shard-%s.json' % number)
        cli(repo, 'ci_test_sharding', 'run-shard', *common, '--plan', plan_path,
            '--plan-sha256', plan['plan_sha256'], '--repo', clone, '--shard', number,
            '--scope', 'isolated-%s' % number, '--output', output, '--confirm-trusted-checkout')
        report = read(output)
        reports.append({'shard':number,'report':report,'inventory_sha256':report['inventory_sha256']})
    assert reports[0]['report']['checkout_path_sha256'] != reports[1]['report']['checkout_path_sha256']
    reports_path = write(tmp_path / 'reports.json', reports)
    result_path = tmp_path / 'review.json'
    review_args = ('review', *common, '--plan', plan_path, '--plan-sha256', plan['plan_sha256'], '--reports', reports_path)
    cli(repo, 'ci_test_sharding', *review_args, '--output', result_path)
    result = read(result_path)
    assert result['exact_test_inventory_equal'] and result['comparable_declared_pilot']
    assert not result['required_check_replacement_authorized']
    # The output is append-only. A missing shard is a valid negative result,
    # but must not be mistaken for successful acceptance.
    cli(repo, 'ci_test_sharding', *review_args, '--output', result_path, expected=2)
    write(reports_path, reports[:1])
    partial = tmp_path / 'partial.json'
    cli(repo, 'ci_test_sharding', *review_args, '--output', partial)
    assert read(partial)['missing_shards'] == [2]
    assert not read(partial)['comparable_declared_pilot']


def test_actual_database_write_is_detected_by_recorder(tmp_path, project):
    repo, _ = project
    (repo/'test_database.py').write_text('from pathlib import Path\ndef test_leak():\n p=Path("data/workflow_observer.db")\n p.parent.mkdir(exist_ok=True)\n p.write_bytes(b"synthetic")\n', encoding='utf-8')
    git(repo,'add','.');git(repo,'commit','-m','synthetic db leak')
    head=git(repo,'rev-parse','HEAD')
    report=record(repo,head,tmp_path/'leak.json')
    assert report['exit_status']==0 and not report['after']['repository_databases_absent']
    with pytest.raises(ValueError):
        shard.inventory(report,report['inventory_sha256'],'execution')


def test_actual_dirty_checkout_refused_before_test_execution(tmp_path, project):
    repo,head=project
    (repo/'test_alpha.py').write_text('raise RuntimeError("must not run")\n', encoding='utf-8')
    output=tmp_path/'dirty.json'
    assert record(repo,head,output,expected=4) is None


def test_exact_tree_audit_cli_json_roundtrip_and_no_overwrite(tmp_path, project):
    repo,main=project
    git(repo,'checkout','-b','source-a')
    (repo/'a.txt').write_text('source A\n',encoding='utf-8')
    git(repo,'add','.');git(repo,'commit','-m','A');a=git(repo,'rev-parse','HEAD')
    git(repo,'checkout','-b','source-b',main)
    (repo/'b.txt').write_text('source B\n',encoding='utf-8')
    git(repo,'add','.');git(repo,'commit','-m','B');b=git(repo,'rev-parse','HEAD')
    git(repo,'checkout','-b','candidate',main)
    git(repo,'merge','--no-edit',a);git(repo,'merge','--no-edit',b)
    head=git(repo,'rev-parse','HEAD')
    sources=write(tmp_path/'sources.json',[{'pr':2,'head':a},{'pr':3,'head':b}])
    out=tmp_path/'audit.json'
    args=('--repo',repo,'--main',main,'--candidate',head,'--sources',sources,'--output',out)
    cli(repo,'ci_batch_audit',*args)
    result=read(out)
    assert result['source_delta_preservation_established'] and not result['merge_authorized']
    assert git(repo,'rev-parse','HEAD')==head
    cli(repo,'ci_batch_audit',*args,expected=2)
    assert read(out)==result
