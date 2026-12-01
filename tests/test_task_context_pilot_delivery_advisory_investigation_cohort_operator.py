"""Verified cohort source inventory and exact original outcome recomputation."""
from copy import deepcopy
import json
from pathlib import Path

import pytest

from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_advisory_investigation_cohort as cohort
from evals import task_context_pilot_delivery_advisory_investigation_cohort_operator as operator
from evals import task_context_pilot_delivery_advisory_investigation_outcome as outcome
from evals import task_context_pilot_delivery_advisory_investigation_outcome_operator as matched
from test_task_context_pilot_delivery_advisory_investigation_outcome_operator import (
    retained_histories, retained_protocol,
)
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


@pytest.fixture
def frozen(retained_protocol, tmp_path):
    base, before, after, protocol_path, protocol_pin = retained_protocol
    result = matched.preview(*retained_protocol, confirmed=True)
    path = tmp_path / 'outcome.json'
    matched.export(*retained_protocol, path, result[outcome.PIN], confirmed=True)
    row = result['comparisons'][0]
    criterion = row['original_criterion']
    groups = [cohort.group(name, criterion['metric'], criterion['unit'], row['direction'],
                           row['minimum_improvement'],
                           require_followup_threshold_met=row['require_followup_threshold_met'])
              for name in ('control', 'intervention')]
    cases = [cohort.case('c1', 'control', base[-1], protocol_pin,
                         row['task_id'], row['task_sha256'], row['criterion_id'],
                         criterion['operator'], criterion['threshold']),
             cohort.case('i1', 'intervention', base[-1], cohort.digest('not-yet-retained-protocol'),
                         row['task_id'], row['task_sha256'], row['criterion_id'],
                         criterion['operator'], criterion['threshold'])]
    spec = cohort.specification(groups, cases)
    spec_path, spec_pin = save(tmp_path / 'cohort-spec.json', spec)
    rows = [operator.entry('c1', operator.source_entry(before, after, protocol_path, protocol_pin,
                                                       path, result[outcome.PIN])),
            operator.entry('i1')]
    return base, spec_path, spec_pin, rows


@pytest.fixture
def indexed_cohort(frozen, tmp_path):
    base, spec_path, spec_pin, rows = frozen
    index_path = tmp_path / 'cohort-index.json'
    index_pin = operator.preview_index(spec_path, spec_pin, rows, confirmed=True)
    assert operator.export_index(spec_path, spec_pin, rows, index_path, index_pin,
                                 confirmed=True) == index_pin
    return {base[-1]: base}, spec_path, spec_pin, index_path, index_pin


@pytest.fixture
def retained_cohort(indexed_cohort, tmp_path):
    result = operator.preview(*indexed_cohort, confirmed=True)
    target = tmp_path / 'cohort-report.json'
    assert operator.export(*indexed_cohort, target, result[cohort.PIN], confirmed=True) == result
    return indexed_cohort, target, result[cohort.PIN]


def test_cohort_round_trip(retained_cohort, tmp_path):
    args, target, pin = retained_cohort
    result = operator.verify(*args, target, pin, confirmed=True)
    assert result['declared_case_count'] == 2
    assert result['retained_report_case_count'] == 1
    assert result['comparable_case_count'] == 1
    assert result['cases'][0]['same_observation_artifact_bytes']
    assert result['cases'][1]['disposition'] == 'report_not_retained'
    assert not result['roi_established']
    assert not result['execution_authorized']
    assert str(tmp_path).encode() not in target.read_bytes()
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.verify(*args, target, pin, confirmed=True)


@pytest.mark.parametrize('which', ['baseline_index', 'baseline_report', 'extended_index',
                                  'extended_report', 'protocol', 'outcome_report'])
def test_exact_source_tamper_refused(indexed_cohort, which):
    rows = json.loads(indexed_cohort[3].read_bytes())['cases']
    path = Path(rows[0]['source'][which])
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview(*indexed_cohort, confirmed=True)


@pytest.mark.parametrize('fault', ['missing_case', 'extra_case', 'wrong_order',
                                  'wrong_protocol', 'relative_path', 'role_alias', 'extra_field'])
def test_invalid_source_inventory_refused(frozen, fault):
    _, spec, pin, rows = frozen
    rows = deepcopy(rows)
    if fault == 'missing_case':
        rows.pop()
    elif fault == 'extra_case':
        rows.append(operator.entry('extra'))
    elif fault == 'wrong_order':
        rows.reverse()
    elif fault == 'wrong_protocol':
        rows[0]['source']['protocol_sha256'] = '0' * 64
    elif fault == 'relative_path':
        rows[0]['source']['protocol'] = 'protocol.json'
    elif fault == 'role_alias':
        rows[0]['source']['protocol'] = rows[0]['source']['baseline_index']
    else:
        rows[0]['approved'] = True
    with pytest.raises(ValueError):
        operator.preview_index(spec, pin, rows, confirmed=True)


def test_missing_reports_require_no_original_base(frozen, tmp_path):
    _, spec, pin, rows = frozen
    empty = [operator.entry(row['case_id']) for row in rows]
    index, index_pin = save(tmp_path / 'empty-cohort-index.json',
                            operator.source_index(json.loads(spec.read_bytes()), pin, empty))
    result = operator.preview({}, spec, pin, index, index_pin, confirmed=True)
    assert result['retained_report_case_count'] == 0
    assert result['missing_report_case_count'] == 2


def test_wrong_base_or_source_pin_refused(indexed_cohort):
    bases, *args = indexed_cohort
    with pytest.raises(ValueError):
        operator.preview({}, *args, confirmed=True)
    with pytest.raises(ValueError):
        operator.preview(bases, *args[:-1], '0' * 64, confirmed=True)


def test_protected_output_aliases(indexed_cohort):
    result = operator.preview(*indexed_cohort, confirmed=True)
    rows = json.loads(indexed_cohort[3].read_bytes())['cases']
    paths = [Path(rows[0]['source'][key]) for key in operator.SOURCE_FIELDS[::2]]
    for target in (*indexed_cohort[1::2], *paths):
        with pytest.raises(ValueError):
            operator.export(*indexed_cohort, target, result[cohort.PIN], confirmed=True)


def test_confirmation_and_cli(indexed_cohort):
    with pytest.raises(ValueError):
        operator.preview(*indexed_cohort)
    parser = operator._parser()
    for name in ('preview-index', 'export-index', 'preview', 'export', 'verify'):
        with pytest.raises(SystemExit) as exc:
            parser.parse_args([name, '--help'])
        assert exc.value.code == 0
