"""Synthetic local retained-pilot continuity regressions."""
from copy import deepcopy
from pathlib import Path

import pytest

from evals import advisory_investigation as cli
from evals import task_context_pilot_delivery_advisory_customer_pilot_acceptance as acceptance
from evals import task_context_pilot_delivery_advisory_customer_pilot_continuity as continuity
from evals import task_context_pilot_delivery_advisory_customer_pilot_dashboard as dashboard
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_continuity_operator as op
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_package_operator as package
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_package_inspect_operator import make
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_operator import save


def pair(tmp_path):
    roots = []
    for name, full in (('initial', False), ('later', True)):
        parent = tmp_path / name
        parent.mkdir(mode=0o700)
        root, receipt, args, sources = make(parent, full)
        roots.append((root, receipt[package.PIN]))
        # No original source declaration is needed for retained review.
        args[0].unlink()
        for source in sources.values():
            if source is not None:
                Path(source['path']).unlink()
    return roots


def reseal(value, key):
    value[key] = continuity.digest({k: v for k, v in value.items() if k != key})


def change_observation(snapshot, occurrence, metric, value):
    a, d = snapshot['acceptance'], snapshot['dashboard']
    row = a['occurrences'][occurrence]
    row['criteria_values'][metric] = value
    for original, shown in zip(a['arms'], d['arms']):
        chosen = [r['criteria_values'] for r in a['occurrences'] if r['arm_id'] == original['arm_id']]
        original['criteria'] = [
            acceptance._gate([r[name] for r in chosen], name, gate['threshold_basis_points'])
            for name, gate in zip(acceptance.METRICS, original['criteria'])]
        shown['criteria'] = [{k: gate[k] for k in (
            'criterion', 'state', 'observed_yes_count', 'observed_no_count', 'unresolved_count')}
            for gate in original['criteria']]
        shown['critical_failure_declaration_count'] = sum(
            r['either_critical_failure_declared'] is True for r in chosen)
        shown['all_declared_acceptance_criteria_met'] = all(
            gate['state'] == acceptance.STATES[0] for gate in original['criteria'])
    reseal(a, acceptance.PIN)
    reseal(d, dashboard.PIN)
    snapshot['acceptance_sha256'] = a[acceptance.PIN]
    snapshot['dashboard_sha256'] = d[dashboard.PIN]


def test_exact_history_export_verify_and_dispatcher(tmp_path, capsys):
    roots = pair(tmp_path)
    index, pin = save(tmp_path / 'history-index.json', op.specification(roots))
    result = op.preview(index, pin, confirmed=True)
    target = tmp_path / 'history.json'
    assert op.export(index, pin, target, result[continuity.PIN], confirmed=True) == result
    assert op.verify(index, pin, target, result[continuity.PIN], confirmed=True) == result
    assert result['snapshot_count'] == 2
    assert result['frozen_occurrence_count'] == 4
    assert result['transitions'][0]['changed_observation_count'] > 0
    assert result['exact_frozen_population_and_thresholds_checked']
    assert not result['original_source_bytes_reproduced']
    assert not result['deployment_approved']
    assert not result['declared_order_is_authenticated_chronology']
    assert str(tmp_path).encode() not in target.read_bytes()
    assert cli.main(['customer-pilot-continuity', 'preview', '--index', str(index),
                     '--index-sha256', pin, '--confirm-local']) == 0
    assert capsys.readouterr().out.strip() == result[continuity.PIN]


@pytest.mark.parametrize('which', ['index', 'package', 'report', 'wrong_pin', 'nested_output'])
def test_exact_boundaries_fail_closed(tmp_path, which):
    roots = pair(tmp_path)
    index, pin = save(tmp_path / 'history-index.json', op.specification(roots))
    result = op.preview(index, pin, confirmed=True)
    target = tmp_path / 'history.json'
    if which == 'index':
        index.write_bytes(index.read_bytes() + b' ')
    elif which == 'package':
        path = roots[0][0] / package.HTML
        path.write_bytes(path.read_bytes() + b' ')
    elif which == 'wrong_pin':
        pin = '0' * 64
    elif which == 'nested_output':
        target = roots[0][0] / 'history.json'
    else:
        op.export(index, pin, target, result[continuity.PIN], confirmed=True)
        target.write_bytes(target.read_bytes() + b' ')
        with pytest.raises(ValueError):
            op.verify(index, pin, target, result[continuity.PIN], confirmed=True)
        return
    with pytest.raises((ValueError, OSError)):
        op.export(index, pin, target, result[continuity.PIN], confirmed=True)


@pytest.mark.parametrize('later', [False, None])
def test_original_critical_failure_survives_later_declaration(tmp_path, later):
    first, second = [op._load(*row) for row in pair(tmp_path)]
    metric = 'either_critical_failure_declared'
    change_observation(first, 0, metric, True)
    change_observation(second, 0, metric, later)
    result = continuity.project([first, second])
    ident = first['acceptance']['occurrences'][0]['occurrence_id']
    retained = next(r for r in result['historical_adverse_observations']
                    if r['criterion'] == metric and r['occurrence_id'] == ident)
    assert retained['adverse_snapshot_ordinals'] == [1]
    assert retained['current_disposition'] == ('unknown' if later is None else 'favorable')
    assert retained['adverse_no_longer_declared_requires_review']


@pytest.mark.parametrize('which', ['criterion_pin', 'population', 'arm_mode', 'duplicate', 'bool_as_int', 'gate'])
def test_changed_contract_or_invalid_report_refused(tmp_path, which):
    first, second = [op._load(*row) for row in pair(tmp_path)]
    if which == 'duplicate':
        second = deepcopy(first)
    elif which == 'criterion_pin':
        second['acceptance']['criteria_specification_bytes_sha256'] = 'a' * 64
    elif which == 'population':
        second['acceptance']['occurrences'][0]['occurrence_id'] = 'different'
    elif which == 'arm_mode':
        second['dashboard']['arms'][0]['mode'] = 'different'
    elif which == 'bool_as_int':
        second['acceptance']['occurrences'][0]['criteria_values'][acceptance.METRICS[0]] = 1
    else:
        second['acceptance']['arms'][0]['criteria'][0]['observed_yes_count'] += 1
    reseal(second['acceptance'], acceptance.PIN)
    reseal(second['dashboard'], dashboard.PIN)
    second['acceptance_sha256'] = second['acceptance'][acceptance.PIN]
    second['dashboard_sha256'] = second['dashboard'][dashboard.PIN]
    with pytest.raises(ValueError):
        continuity.project([first, second])


def test_confirmation_and_repeated_roots_refused(tmp_path):
    roots = pair(tmp_path)
    index, pin = save(tmp_path / 'index.json', op.specification(roots))
    with pytest.raises(ValueError):
        op.preview(index, pin)
    with pytest.raises(ValueError):
        op.specification([roots[0], roots[0]])
