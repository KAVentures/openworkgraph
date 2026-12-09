"""Independent retained release reproduction and strict retention policy."""
import json
from pathlib import Path

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_cohort as cohort
from evals import task_context_pilot_delivery_advisory_investigation_cohort_operator as retained
from evals import task_context_pilot_delivery_advisory_investigation_cohort_revision as revision
from evals import task_context_pilot_delivery_advisory_investigation_cohort_revision_operator as operator
from test_task_context_pilot_delivery_advisory_investigation_cohort_operator import (
    frozen, indexed_cohort, retained_cohort,
)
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
def releases(retained_cohort, tmp_path):
    args, report, report_pin = retained_cohort
    bases, spec_path, spec_pin, index, index_pin = args
    spec = json.loads(spec_path.read_bytes())
    rows = [retained.entry(row['case_id']) for row in spec['cases']]
    empty_index, empty_pin = save(tmp_path / 'empty-release-index.json',
                                  retained.source_index(spec, spec_pin, rows))
    empty = retained.preview({}, spec_path, spec_pin, empty_index, empty_pin, confirmed=True)
    empty_report = tmp_path / 'empty-release.json'
    retained.export({}, spec_path, spec_pin, empty_index, empty_pin,
                    empty_report, empty[cohort.PIN], confirmed=True)
    return (bases, spec_path, spec_pin,
            operator.release(empty_index, empty_pin, empty_report, empty[cohort.PIN]),
            operator.release(index, index_pin, report, report_pin))


def test_exact_newly_retained_release_round_trip(releases, tmp_path):
    args = (*releases, 'require_exact_retention')
    result = operator.preview(*args, confirmed=True)
    assert result['previous_retained_reports_preserved']
    assert result['summary']['change_counts']['report_first_retained'] == 1
    assert result['summary']['change_counts']['report_absent_both'] == 1
    assert result['summary']['frozen_case_count'] == 2
    assert result['summary']['newly_comparable_count'] == 1
    assert not result['execution_authorized']
    assert not result['chronological_order_verified']
    target = tmp_path / 'revision.json'
    assert operator.export(*args, target, result[revision.PIN], confirmed=True) == result
    assert operator.verify(*args, target, result[revision.PIN], confirmed=True) == result
    assert str(tmp_path).encode() not in target.read_bytes()
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.verify(*args, target, result[revision.PIN], confirmed=True)


def test_lost_release_preserves_denominator_and_strictly_refuses(releases):
    base = (*releases[:3], releases[4], releases[3])
    result = operator.preview(*base, 'report_all_changes', confirmed=True)
    assert result['summary']['change_counts']['report_no_longer_retained'] == 1
    assert result['summary']['no_longer_comparable_count'] == 1
    assert result['summary']['frozen_case_count'] == 2
    assert not result['previous_retained_reports_preserved']
    with pytest.raises(ValueError, match='lost or replaced'):
        operator.preview(*base, 'require_exact_retention', confirmed=True)


@pytest.mark.parametrize('which', ['previous_index', 'previous_report', 'current_index',
                                  'current_report', 'spec', 'raw_outcome'])
def test_tampered_source_refused(releases, which):
    paths = {'previous_index': releases[3][0], 'previous_report': releases[3][2],
             'current_index': releases[4][0], 'current_report': releases[4][2],
             'spec': releases[1]}
    rows = json.loads(releases[4][0].read_bytes())['cases']
    paths['raw_outcome'] = Path(rows[0]['source']['outcome_report'])
    path = paths[which]
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview(*releases, 'report_all_changes', confirmed=True)


def test_output_boundary_and_wrong_pin(releases, tmp_path):
    args = (*releases, 'require_exact_retention')
    result = operator.preview(*args, confirmed=True)
    for target in (releases[1], releases[3][0], releases[3][2], releases[4][0], releases[4][2]):
        with pytest.raises(ValueError):
            operator.export(*args, target, result[revision.PIN], confirmed=True)
    target = tmp_path / 'wrong-revision.json'
    with pytest.raises(ValueError):
        operator.export(*args, target, '0' * 64, confirmed=True)
    assert not target.exists()


def test_explicit_source_tuple_and_confirmation(releases):
    with pytest.raises(ValueError):
        operator.preview(*releases, 'report_all_changes')
    with pytest.raises(ValueError):
        operator.preview({}, *releases[1:], 'report_all_changes', confirmed=True)
    with pytest.raises(ValueError):
        operator.preview(*releases[:3], releases[3], releases[3],
                         'report_all_changes', confirmed=True)
    with pytest.raises(ValueError):
        operator.release(releases[3][0], 'bad', releases[3][2], releases[3][3])


def test_cli_parsers():
    parser = operator._parser()
    for name in ('preview', 'export', 'verify'):
        with pytest.raises(SystemExit) as exc:
            parser.parse_args([name, '--help'])
        assert exc.value.code == 0
