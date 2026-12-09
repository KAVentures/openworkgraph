"""Verified longitudinal release history with independently pinned source reports."""
import json
from pathlib import Path

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_cohort as cohort
from evals import task_context_pilot_delivery_advisory_investigation_cohort_operator as retained
from evals import task_context_pilot_delivery_advisory_investigation_cohort_release_history as history
from evals import task_context_pilot_delivery_advisory_investigation_cohort_release_operator as operator
from test_task_context_pilot_delivery_advisory_investigation_cohort_revision_operator import releases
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
def release_sources(releases, tmp_path):
    bases, spec_path, spec_pin, before, after = releases
    # A third release retains a separate exact index/report copy, not a new
    # independent evaluation. Copies remain independently checked.
    copied_index, copied_index_pin = save(tmp_path / 'copied-index.json',
                                         json.loads(after[0].read_bytes()))
    copied_report = tmp_path / 'copied-report.json'
    result = retained.preview(bases, spec_path, spec_pin, copied_index, copied_index_pin, confirmed=True)
    retained.export(bases, spec_path, spec_pin, copied_index, copied_index_pin,
                    copied_report, result[cohort.PIN], confirmed=True)
    rows = [operator.release('r1', '2027-01-01', *before),
            operator.release('r2', '2027-01-02', *after),
            operator.release('r3', '2027-01-03', copied_index, copied_index_pin,
                             copied_report, result[cohort.PIN])]
    return bases, spec_path, spec_pin, rows


def test_exact_release_history_round_trip(release_sources, tmp_path):
    args = (*release_sources, 'require_exact_retention')
    result = operator.preview(*args, confirmed=True)
    assert result['release_count'] == 3
    assert result['frozen_case_count'] == 2
    assert result['distinct_retained_cohort_report_count'] == 2
    assert result['case_transition_counts']['report_first_retained'] == 1
    assert result['case_transition_counts']['same_exact_report'] == 1
    assert result['case_transition_counts']['report_absent_both'] == 2
    assert result['all_previous_retained_reports_preserved']
    assert not result['chronological_order_verified']
    assert not result['execution_authorized']
    target = tmp_path / 'release-history.json'
    assert operator.export(*args, target, result[history.PIN], confirmed=True) == result
    assert operator.verify(*args, target, result[history.PIN], confirmed=True) == result
    assert str(tmp_path).encode() not in target.read_bytes()
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.verify(*args, target, result[history.PIN], confirmed=True)


@pytest.mark.parametrize('which', ['index', 'report', 'outcome'])
def test_tampered_release_sources_refused(release_sources, which):
    sources = release_sources[3]
    if which == 'index':
        path = sources[0][2][0]
    elif which == 'report':
        path = sources[2][2][2]
    else:
        path = Path(json.loads(sources[1][2][0].read_bytes())['cases'][0]['source']['outcome_report'])
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview(*release_sources, 'report_all_changes', confirmed=True)


def test_wrong_roster_policy_and_duplicate_release_paths(release_sources):
    bases, spec, pin, rows = release_sources
    with pytest.raises(ValueError):
        operator.preview({}, spec, pin, rows, 'report_all_changes', confirmed=True)
    with pytest.raises(ValueError):
        operator.preview(bases, spec, pin, rows, 'unknown', confirmed=True)
    repeated = [rows[0], ('different', '2027-01-02', rows[0][2])]
    with pytest.raises(ValueError):
        operator.preview(bases, spec, pin, repeated, 'report_all_changes', confirmed=True)


def test_explicit_confirmation_and_protected_output(release_sources):
    args = (*release_sources, 'report_all_changes')
    with pytest.raises(ValueError):
        operator.preview(*args)
    result = operator.preview(*args, confirmed=True)
    with pytest.raises(ValueError):
        operator.export(*args, release_sources[3][2][2][2], result[history.PIN], confirmed=True)


def test_cli_parsers():
    parser = operator._parser()
    for name in ('preview', 'export', 'verify'):
        with pytest.raises(SystemExit) as exc:
            parser.parse_args([name, '--help'])
        assert exc.value.code == 0
