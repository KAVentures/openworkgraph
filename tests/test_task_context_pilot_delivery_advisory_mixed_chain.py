"""Integration of mixed chain reconciliation with original verified custody."""
from copy import deepcopy
import json
from pathlib import Path

import pytest

from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_advisory_evidence_projection as evidence
from evals import task_context_pilot_delivery_advisory_mixed_context as context
from evals import task_context_pilot_delivery_advisory_mixed_context_projection as mixed
from evals import task_context_pilot_delivery_advisory_mixed_chain as audit
from evals import task_context_pilot_delivery_advisory_mixed_chain_projection as chain
from test_task_context_pilot_delivery_advisory_mixed_context import planned_mixed
from test_task_context_pilot_delivery_advisory_evidence_query import verified
from test_task_context_pilot_delivery_advisory_status_continuity import snapshots
from test_task_context_pilot_delivery_advisory_workbench_status import declared, rounds
from test_task_context_pilot_delivery_advisory_workbench import kit
from test_task_context_pilot_delivery_advisory_batch import exported
from test_task_context_pilot_delivery_advisory_packet_plan import original, plan
from test_task_context_pilot_delivery_registered_continuity import registered_pair


@pytest.fixture
def retained_mixed(planned_mixed, tmp_path):
    args, rows, value = planned_mixed
    first = context.preview(*args, confirmed=True)
    first_dir = tmp_path / 'mixed-first'
    context.export(*args, first_dir, first[mixed.PIN], confirmed=True)
    params = (args, first_dir, first[mixed.PIN], 48, 131072)
    resumed = context.preview_resume(*params, confirmed=True)
    next_plan = tmp_path / 'mixed-next-plan.json'
    context.export_resume(*params, next_plan, resumed[context.RESUME_PIN], confirmed=True)
    next_pin = resumed['resumed_plan_bytes_sha256']
    next_args = (*args[:-2], next_plan, next_pin)
    second = context.preview(*next_args, confirmed=True)
    second_dir = tmp_path / 'mixed-second'
    context.export(*next_args, second_dir, second[mixed.PIN], confirmed=True)
    rows = [audit.entry(args[-2], args[-1], first_dir, first[mixed.PIN]),
            audit.entry(next_plan, next_pin, second_dir, second[mixed.PIN])]
    return args[:-2], rows


@pytest.fixture
def indexed_mixed(retained_mixed, tmp_path):
    args, rows = retained_mixed
    path = tmp_path / 'mixed-index.json'
    pin = audit.preview_index(*args, rows, confirmed=True)
    audit.export_index(*args, rows, path, pin, confirmed=True)
    return (*args, path, pin), rows


def test_exact_cumulative_report(indexed_mixed, tmp_path):
    args, rows = indexed_mixed
    result = audit.preview(*args, confirmed=True)
    assert result['all_query_populations_included']
    assert result['stage_count'] == 2
    assert [row['emitted_rows'] for row in result['queries']] == [4, 3, 6]
    assert result['serialization_measurement']['emitted_total_context_bytes'] == sum(
        p.stat().st_size for row in rows for p in Path(row['bundle']).iterdir())
    assert not result['prior_context_consumption_verified']
    assert not result['execution_authorized']
    target = tmp_path / 'mixed-audit.json'
    assert audit.export(*args, target, result[chain.PIN], confirmed=True) == result
    assert audit.verify(*args, target, result[chain.PIN], confirmed=True) == result
    assert target.read_bytes() == evidence.canonical(result)
    assert str(tmp_path).encode() not in target.read_bytes()
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        audit.verify(*args, target, result[chain.PIN], confirmed=True)


@pytest.mark.parametrize('fault', ['reverse', 'repeat', 'plan_pin', 'bundle_pin', 'alias', 'extra'])
def test_invalid_retained_stage_order_or_custody(retained_mixed, fault):
    args, rows = retained_mixed
    rows = deepcopy(rows)
    if fault == 'reverse':
        rows.reverse()
    elif fault == 'repeat':
        rows.append(rows[0])
    elif fault == 'plan_pin':
        rows[-1]['plan_sha256'] = '0' * 64
    elif fault == 'bundle_pin':
        rows[-1]['bundle_sha256'] = '0' * 64
    elif fault == 'alias':
        rows[-1]['plan'] = rows[0]['bundle']
    else:
        rows[0]['approved'] = True
    with pytest.raises(ValueError):
        audit.preview_index(*args, rows, confirmed=True)


@pytest.mark.parametrize('name', [mixed.RECEIPT, 'page-001.json'])
def test_stage_tamper_refused(indexed_mixed, name):
    args, rows = indexed_mixed
    path = Path(rows[-1]['bundle']) / name
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        audit.preview(*args, confirmed=True)


def test_output_disjoint_from_all_stages(indexed_mixed, tmp_path):
    args, rows = indexed_mixed
    result = audit.preview(*args, confirmed=True)
    for target in (args[-2], Path(rows[0]['bundle']) / 'nested.json',
                   Path(rows[1]['plan']), args[3] / 'nested.json'):
        with pytest.raises(ValueError):
            audit.export(*args, target, result[chain.PIN], confirmed=True)
    target = tmp_path / 'wrong-report.json'
    with pytest.raises(ValueError):
        audit.export(*args, target, '0' * 64, confirmed=True)
    assert not target.exists()


def test_index_bytes_are_independently_pinned(indexed_mixed):
    args, rows = indexed_mixed
    path = args[-2]
    value = json.loads(path.read_bytes())
    value['stages'].reverse()
    raw = evidence.canonical(value)
    path.write_bytes(raw)
    with pytest.raises(ValueError):
        audit.preview(*args, confirmed=True)
    with pytest.raises(ValueError):
        audit.preview(*args[:-1], collector.sha(raw), confirmed=True)


def test_partial_stage_valid_but_not_complete(retained_mixed, tmp_path):
    args, rows = retained_mixed
    target = tmp_path / 'partial-index.json'
    pin = audit.preview_index(*args, rows[:1], confirmed=True)
    audit.export_index(*args, rows[:1], target, pin, confirmed=True)
    result = audit.preview(*args, target, pin, confirmed=True)
    assert not result['all_query_populations_included']
    assert not result['all_queries_complete_from_original_starts']
    assert [q['remaining_rows'] for q in result['queries']] == [3, 2, 5]


def test_requires_explicit_confirmation(retained_mixed, indexed_mixed):
    args, rows = retained_mixed
    with pytest.raises(ValueError):
        audit.preview_index(*args, rows)
    with pytest.raises(ValueError):
        audit.preview(*indexed_mixed[0])
