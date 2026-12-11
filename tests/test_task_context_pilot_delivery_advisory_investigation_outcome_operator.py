"""Exact retained matched comparison from original investigation artifact custody."""
from copy import deepcopy
import json

import pytest

from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_advisory_investigation_history as history
from evals import task_context_pilot_delivery_advisory_investigation_history_operator as archive
from evals import task_context_pilot_delivery_advisory_investigation_outcome as outcome
from evals import task_context_pilot_delivery_advisory_investigation_outcome_operator as operator
from test_task_context_pilot_delivery_advisory_investigation_history_operator import retained_history
from test_task_context_pilot_delivery_advisory_investigation_operator import (
    investigation, investigation_evidence, investigation_acceptance, human_source, save,
)
from test_task_context_pilot_delivery_advisory_mixed_human import declaration
from test_task_context_pilot_delivery_advisory_mixed_review import retained_packet, retained_return
from test_task_context_pilot_delivery_advisory_mixed_context import planned_mixed
from test_task_context_pilot_delivery_advisory_evidence_query import verified
from test_task_context_pilot_delivery_advisory_status_continuity import snapshots
from test_task_context_pilot_delivery_advisory_workbench_status import declared, rounds
from test_task_context_pilot_delivery_advisory_workbench import kit
from test_task_context_pilot_delivery_advisory_batch import exported
from test_task_context_pilot_delivery_advisory_packet_plan import original, plan
from test_task_context_pilot_delivery_registered_continuity import registered_pair


def retain(base, rows, tmp_path, name):
    index, pin = save(tmp_path / (name + '-index.json'), archive.index(base[-1], rows))
    result = archive.preview(base, index, pin, confirmed=True)
    report = tmp_path / (name + '-report.json')
    archive.export(base, index, pin, report, result[history.PIN], confirmed=True)
    return index, pin, report, result[history.PIN]


@pytest.fixture
def retained_histories(retained_history, tmp_path):
    base, rows = retained_history
    return base, retain(base, rows[:2], tmp_path, 'baseline'), retain(base, rows, tmp_path, 'extended')


@pytest.fixture
def retained_protocol(retained_histories, tmp_path):
    base, before, after = retained_histories
    selectors = [outcome.selector('inspect', 'c1', 'decrease', 0)]
    value = operator.preview_protocol(base, before, selectors, 'again', 5, confirmed=True)
    path = tmp_path / 'protocol.json'
    pin = value['protocol_bytes_sha256']
    assert operator.export_protocol(base, before, selectors, 'again', 5, path, pin,
                                    confirmed=True) == pin
    assert path.read_bytes() == outcome.canonical(value['protocol'])
    assert collector.sha(path.read_bytes()) == pin
    return base, before, after, path, pin


def test_matched_comparison_round_trip(retained_protocol, tmp_path):
    result = operator.preview(*retained_protocol, confirmed=True)
    assert result['selected_criterion_count'] == 1
    assert result['all_selected_pairs_comparable']
    assert result['all_selected_declared_change_criteria_met']
    assert result['same_observation_artifact_pair_count'] == 1
    assert not result['business_outcome_verified']
    assert not result['roi_established']
    assert not result['execution_authorized']
    target = tmp_path / 'comparison.json'
    assert operator.export(*retained_protocol, target, result[outcome.PIN], confirmed=True) == result
    assert operator.verify(*retained_protocol, target, result[outcome.PIN], confirmed=True) == result
    assert str(tmp_path).encode() not in target.read_bytes()
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.verify(*retained_protocol, target, result[outcome.PIN], confirmed=True)


@pytest.mark.parametrize('which', ['baseline_index', 'baseline_report', 'extended_index',
                                  'extended_report', 'protocol'])
def test_exact_source_tamper_refused(retained_protocol, which):
    base, before, after, protocol, pin = retained_protocol
    path = {'baseline_index': before[0], 'baseline_report': before[2],
            'extended_index': after[0], 'extended_report': after[2],
            'protocol': protocol}[which]
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview(*retained_protocol, confirmed=True)


def test_wrong_report_pin_and_output_alias(retained_protocol):
    base, before, after, protocol, pin = retained_protocol
    with pytest.raises(ValueError):
        operator.preview(base, (*before[:3], '0' * 64), after, protocol, pin,
                         confirmed=True)
    result = operator.preview(*retained_protocol, confirmed=True)
    for path in (before[0], before[2], after[0], after[2], protocol, base[1]):
        with pytest.raises(ValueError):
            operator.export(*retained_protocol, path, result[outcome.PIN], confirmed=True)


def test_exact_retained_source_roster_prefix_required(retained_histories, tmp_path):
    base, before, after = retained_histories
    rows = json.loads(after[0].read_bytes())['snapshots']
    changed = deepcopy(rows)
    old = changed[1]['evidence']
    original = json.loads(open(old['declaration'], encoding='utf-8').read())
    new_path, new_pin = save(tmp_path / 'same-declaration-different-path.json', original)
    old['declaration'] = str(new_path)
    old['declaration_sha256'] = new_pin
    changed_after = retain(base, changed, tmp_path, 'changed')
    value = operator.preview_protocol(base, before, [
        outcome.selector('inspect', 'c1', 'decrease', 0)], 'again', 5, confirmed=True)
    protocol, pin = save(tmp_path / 'protocol.json', value['protocol'])
    with pytest.raises(ValueError):
        operator.preview(base, before, changed_after, protocol, pin, confirmed=True)


def test_explicit_confirmation_required(retained_protocol):
    with pytest.raises(ValueError):
        operator.preview(*retained_protocol)


def test_cli_contracts():
    parser = operator._parser()
    for name in ('preview-protocol', 'export-protocol', 'preview', 'export', 'verify'):
        with pytest.raises(SystemExit) as exc:
            parser.parse_args([name, '--help'])
        assert exc.value.code == 0
    assert operator._selector(['inspect', 'c1', 'decrease', '0', 'yes'])['minimum_improvement'] == 0
    with pytest.raises(ValueError):
        operator._selector(['inspect', 'c1', 'decrease', '-1', 'yes'])
