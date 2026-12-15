"""Exercise retained plans and declarations with independently pinned local review custody.

Only the original multi-stage human review verifier is replaced here. Plan
and amendment reproduction, private path checks, file reads, and lineage
projection are real. Full original review integration is covered separately.
"""
from pathlib import Path

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_operator as shared
from evals import task_context_pilot_delivery_advisory_investigation_plan as planning
from evals import task_context_pilot_delivery_advisory_investigation_plan_amendment as amendment
from evals import task_context_pilot_delivery_advisory_investigation_plan_lineage as lineage
from evals import task_context_pilot_delivery_advisory_investigation_plan_lineage_operator as operator
from evals import task_context_pilot_delivery_advisory_investigation_release_decision as decision
from evals import task_context_pilot_workspace_review as output
from test_task_context_pilot_delivery_advisory_investigation_release_plan_source import reviewed
from test_task_context_pilot_delivery_advisory_investigation_release_plan import task


def save(path, value):
    shared._save(path, planning.canonical(value), 4 * 1024 * 1024)
    return path, planning.digest(value)


@pytest.fixture
def retained_chain(tmp_path, monkeypatch):
    tmp_path.chmod(0o700)
    source = reviewed()
    human_path, _ = save(tmp_path / 'human.json', source)
    source_pin = source[decision.PIN]
    human = ('test-only-original-verifier', human_path, source_pin)
    calls = []

    def human_verify(params, path, pin, target):
        assert params == human[0]
        output.disjoint_outputs([target], [path])
        assert path == human_path and pin == source_pin
        assert path.read_bytes() == planning.canonical(source)
        calls.append(pin)
        return source

    original_paths = shared._human_paths

    def human_paths(params, retained_path):
        if params == human[0]:
            return [retained_path]
        return original_paths(params, retained_path)

    monkeypatch.setattr(shared, '_human', human_verify)
    monkeypatch.setattr(shared, '_human_paths', human_paths)
    plans, reports = [], []
    for number, tasks in enumerate(([task(name='a')], [task(name='a'), task(name='b')],
                                    [task(name='b')]), 1):
        spec = planning.specification(source, source_pin)
        spec['tasks'] = tasks
        spec_path, spec_pin = save(tmp_path / f'spec-{number}.json', spec)
        report = planning.project(source, source_pin, spec, spec_pin)
        report_path, _ = save(tmp_path / f'plan-{number}.json', report)
        plans.append((spec_path, spec_pin, report_path, report[planning.PIN]))
        reports.append(report)
    amendments = []
    for number, (old, new) in enumerate(zip(reports, reports[1:]), 1):
        material = (source, source_pin, old, old[planning.PIN], new, new[planning.PIN])
        value = amendment.declaration(*material, 'reviewer', f'2027-01-0{number + 5}',
                                      'allow_explicit_task_amendments')
        value['private_overall_reason'] = 'Explicit local amendment'
        for row in value['task_changes']:
            if row['contract_change'] != 'unchanged_contract':
                row['private_reason'] = 'Explicit task change'
        dec_path, dec_pin = save(tmp_path / f'declaration-{number}.json', value)
        report = amendment.project(*material, value, dec_pin)
        report_path, _ = save(tmp_path / f'amendment-{number}.json', report)
        amendments.append(operator.amendment_source(dec_path, dec_pin, report_path, report[amendment.PIN]))
    return (human, plans, amendments), calls


def test_exact_lineage_round_trip_and_shared_source_verification(retained_chain, tmp_path):
    args, calls = retained_chain
    result = operator.preview(*args, confirmed=True)
    assert result['version_count'] == 3
    assert result['distinct_task_id_count'] == 2
    assert result['task_histories'][0]['occurrences'][-1]['state'] == 'removed_task'
    assert len(calls) == 2
    target = tmp_path / 'lineage.json'
    assert operator.export(*args, target, result[lineage.PIN], confirmed=True) == result
    assert operator.verify(*args, target, result[lineage.PIN], confirmed=True) == result
    assert len(calls) == 6
    assert str(tmp_path).encode() not in target.read_bytes()
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.verify(*args, target, result[lineage.PIN], confirmed=True)


@pytest.mark.parametrize('which', ['spec', 'plan', 'declaration', 'amendment'])
def test_exact_retained_source_tampering_refused(retained_chain, which):
    (human, plans, amendments), _ = retained_chain
    paths = {'spec': plans[0][0], 'plan': plans[1][2],
             'declaration': amendments[0][0], 'amendment': amendments[1][2]}
    target = paths[which]
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview(human, plans, amendments, confirmed=True)


def test_wrong_sequence_and_output_alias_refused(retained_chain, tmp_path):
    args, _ = retained_chain
    human, plans, amendments = args
    with pytest.raises(ValueError):
        operator.preview(human, plans, list(reversed(amendments)), confirmed=True)
    result = operator.preview(*args, confirmed=True)
    for target in (human[1], plans[0][0], plans[1][2], amendments[0][0], amendments[1][2]):
        with pytest.raises(ValueError):
            operator.export(*args, target, result[lineage.PIN], confirmed=True)
    wrong = tmp_path / 'wrong.json'
    with pytest.raises(ValueError):
        operator.export(*args, wrong, '0' * 64, confirmed=True)
    assert not wrong.exists()


def test_second_pass_detects_changed_source(retained_chain, monkeypatch):
    args, _ = retained_chain
    original = operator._pass
    calls = []

    def changed(*params):
        result = original(*params)
        calls.append(True)
        if len(calls) == 1:
            target = args[2][0][0]
            target.write_bytes(target.read_bytes() + b' ')
        return result

    monkeypatch.setattr(operator, '_pass', changed)
    with pytest.raises(ValueError):
        operator.preview(*args, confirmed=True)


def test_both_cli_source_types_and_confirmation():
    with pytest.raises(ValueError):
        operator.preview()
    parser = operator._parser()
    for source in ('mixed', 'release'):
        for operation in ('preview', 'export', 'verify'):
            with pytest.raises(SystemExit) as exc:
                parser.parse_args([source + '-' + operation, '--help'])
            assert exc.value.code == 0
