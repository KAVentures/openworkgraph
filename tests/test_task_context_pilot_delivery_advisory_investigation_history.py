"""Reconcile exact retained investigation histories and preserve unknown reports."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_plan as planning
from evals import task_context_pilot_delivery_advisory_investigation_evidence as intake
from evals import task_context_pilot_delivery_advisory_investigation_acceptance as acceptance
from evals import task_context_pilot_delivery_advisory_investigation_history as history
from test_task_context_pilot_delivery_advisory_investigation_plan import reviewed
from test_task_context_pilot_delivery_advisory_investigation_evidence import planned, populated, project
from test_task_context_pilot_delivery_advisory_investigation_acceptance import accepted, decide


def evidence(planned, amounts):
    value, artifacts = populated(planned, amounts)
    return project(planned, value, artifacts)


def accepted_report(planned, observation):
    pair = planned, observation
    return decide(pair, accepted(pair))


def snap(number, observation=None, decision=None):
    return history.snapshot(f's{number}', f'2027-01-{5 + number:02d}',
                            observation, observation[intake.PIN] if observation else None,
                            decision, decision[acceptance.PIN] if decision else None)


def run(planned, rows):
    return history.project(planned, planned[planning.PIN], rows)


@pytest.fixture
def sequence(planned):
    absent = project(planned, intake.declaration(planned, planned[planning.PIN]), {})
    passing = evidence(planned, (0, 0))
    failing = evidence(planned, (0, 1))
    return [
        snap(1, absent), snap(2, passing, accepted_report(planned, passing)),
        snap(3, failing), snap(4), snap(5, passing, accepted_report(planned, passing)),
        snap(6, absent), snap(7, passing, accepted_report(planned, passing)),
    ]


def test_history_preserves_complete_adjacent_population(planned, sequence):
    result = run(planned, sequence)
    assert result['snapshot_count'] == 7
    assert result['transition_count'] == 6
    assert result['task_count'] == 2
    for row in result['transitions']:
        assert sum(row['evidence_change_counts'].values()) == 2
        assert sum(row['acceptance_change_counts'].values()) == 2
        assert sum(row['artifact_change_counts'].values()) == 2
        assert sum(row['criterion_change_counts'].values()) == 2
    assert result['retained_slot_digest_count'] == 3
    assert not result['actual_task_execution_verified']
    assert not result['measurement_truth_verified']
    assert not result['production_deployment_approved']
    assert not result['acceptance_transfer_authorized']


def test_threshold_regression_and_dependency_regression_remain_distinct(planned, sequence):
    result = run(planned, sequence)
    second, first = result['task_histories']
    assert first['transitions'][1]['criterion_changes'][0]['change'] == 'threshold_regressed'
    assert second['transitions'][1]['criterion_changes'][0]['change'] == 'same_declared_observation'
    assert first['transitions'][1]['evidence_change'] == 'criteria_no_longer_declared_met'
    assert second['transitions'][1]['evidence_change'] == 'criteria_no_longer_declared_met'
    assert first['transitions'][1]['acceptance_change'] == 'report_became_unobserved'
    assert first['transitions'][1]['artifact_changes'][0]['change'] == 'replaced_with_new_bytes'


def test_gap_is_not_removal_or_reappearance(planned, sequence):
    first = run(planned, sequence)['task_histories'][1]
    assert first['transitions'][2]['artifact_changes'][0]['change'] == 'report_became_unobserved'
    assert first['transitions'][3]['artifact_changes'][0]['change'] == 'observed_retained_after_gap'
    assert first['transitions'][3]['artifact_changes'][0]['after_digest_previously_observed_in_slot']
    assert first['transitions'][3]['criterion_changes'][0]['change'] == 'observed_after_gap'
    assert first['transitions'][3]['acceptance_change'] == 'observed_after_gap'


def test_explicit_removal_and_reappearance(planned, sequence):
    first = run(planned, sequence)['task_histories'][1]
    assert first['transitions'][4]['artifact_changes'][0]['change'] == 'removed_declared'
    assert first['transitions'][5]['artifact_changes'][0]['change'] == 'previously_retained_reappeared'
    assert first['transitions'][4]['criterion_changes'][0]['change'] == 'measurement_no_longer_declared'
    assert first['transitions'][5]['criterion_changes'][0]['change'] == 'measurement_declared'


def test_same_source_repeated_is_not_new_attempt(planned, sequence):
    a = sequence[1]
    b = deepcopy(a)
    b['snapshot_id'] = 'repeat'
    b['declared_date'] = '2027-01-09'
    result = run(planned, [a, b])
    for row in result['task_histories']:
        change = row['transitions'][0]
        assert change['evidence_change'] == 'same_task_evidence'
        assert change['acceptance_change'] == 'same_acceptance_declaration'
        assert change['artifact_changes'][0]['change'] == 'same_retained_bytes'
    assert result['retained_slot_digest_count'] == 2


def test_different_evidence_never_transfers_acceptance(planned):
    before = evidence(planned, (0, 0))
    value, artifacts = populated(planned)
    value['tasks'][0]['state'] = 'blocked_declared'
    value['tasks'][0]['blocked_reason'] = 'New concern'
    after = project(planned, value, artifacts)
    a = accepted_report(planned, before)
    b = acceptance.declaration(planned, planned[planning.PIN], after, after[intake.PIN])
    b = acceptance.project(planned, planned[planning.PIN], after, after[intake.PIN],
                           b, acceptance.digest(b))
    result = run(planned, [snap(1, before, a), snap(2, after, b)])
    change = result['task_histories'][0]['transitions'][0]
    assert change['acceptance_change'] == 'different_evidence_requires_separate_review'
    assert not change['acceptance_transfer_authorized']


@pytest.mark.parametrize('fault', ['duplicate_id', 'backwards_date', 'wrong_evidence_pin',
                                  'wrong_review_pin', 'review_without_evidence',
                                  'review_date_after_snapshot', 'extra_field', 'missing_report_pin'])
def test_invalid_snapshot_refused(planned, sequence, fault):
    rows = deepcopy(sequence[:2])
    if fault == 'duplicate_id':
        rows[1]['snapshot_id'] = rows[0]['snapshot_id'].upper()
    elif fault == 'backwards_date':
        rows[1]['declared_date'] = '2027-01-01'
    elif fault == 'wrong_evidence_pin':
        rows[1]['evidence_sha256'] = '0' * 64
    elif fault == 'wrong_review_pin':
        rows[1]['acceptance_sha256'] = '0' * 64
    elif fault == 'review_without_evidence':
        rows[1]['evidence_report'] = rows[1]['evidence_sha256'] = None
    elif fault == 'review_date_after_snapshot':
        rows[0]['declared_date'] = rows[1]['declared_date'] = '2027-01-04'
    elif fault == 'extra_field':
        rows[1]['approved'] = True
    else:
        rows[1]['evidence_sha256'] = None
    with pytest.raises(ValueError):
        run(planned, rows)


def test_wrong_evidence_for_acceptance_refused(planned, sequence):
    rows = deepcopy(sequence[:2])
    rows[1]['evidence_report'] = rows[0]['evidence_report']
    rows[1]['evidence_sha256'] = rows[0]['evidence_sha256']
    with pytest.raises(ValueError):
        run(planned, rows)


def test_resigned_invalid_artifact_correspondence_refused(planned, sequence):
    rows = deepcopy(sequence[:2])
    report = rows[0]['evidence_report']
    report['tasks'][0]['artifacts'][0]['artifact_id'] = 'other'
    report[intake.PIN] = intake.digest({k: v for k, v in report.items() if k != intake.PIN})
    rows[0]['evidence_sha256'] = report[intake.PIN]
    with pytest.raises(ValueError):
        run(planned, rows)


def test_determinism_no_mutation_and_no_private_text(planned, sequence):
    saved = deepcopy((planned, sequence))
    result = run(planned, sequence)
    assert result == run(planned, sequence)
    assert (planned, sequence) == saved
    assert result[history.PIN] == history.digest({k: v for k, v in result.items() if k != history.PIN})
    raw = history.canonical(result)
    for private in (b'Untrusted suggestion', b'Review retained local evidence',
                    b'private_blocked_reason', b'declared_reviewer_label', b'declared_owner_label'):
        assert private not in raw
