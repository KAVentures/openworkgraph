"""Policy criteria use original retained trial and review custody."""
from pathlib import Path

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_worklist_trial_policy_operator as operator
from evals import task_context_pilot_delivery_advisory_trial_policy as policy
from evals import task_context_pilot_delivery_advisory_trial_adjudication as review
from evals import task_context_pilot_delivery_advisory_trial_resolution as resolve
from evals import task_context_pilot_delivery_advisory_investigation_operator as shared
from test_task_context_pilot_delivery_advisory_investigation_worklist_trial_resolution_operator import original, declaration
from test_task_context_pilot_delivery_advisory_investigation_worklist_trial_agreement_operator import roster
from test_task_context_pilot_delivery_advisory_investigation_worklist_trial_adjudication_operator import preparation, selection_source
from test_task_context_pilot_delivery_advisory_investigation_worklist_trial_operator import observed_trial, frozen_trial
from test_task_context_pilot_delivery_advisory_investigation_worklist_exchange_operator import prepared
from test_task_context_pilot_delivery_advisory_investigation_lineage_scope_operator import scope_source
from test_task_context_pilot_delivery_advisory_investigation_lineage_query_operator import query_source
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_progress_operator import retained_progress
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_operator import retained_chain, save


@pytest.fixture
def criteria_source(original, tmp_path):
    args, roster, artifact, calls = original
    source = args[0]
    _, spec = shared._canonical_file(source[2], source[3], 128 * 1024)
    value = policy.specification(spec, source[3], 'pilot', [
        policy.criteria(row['arm_id'], minimum_completion_bps=5000, minimum_timely_completion_bps=5000,
                        maximum_elapsed_ms=150, minimum_usage_coverage_bps=5000,
                        minimum_favorable_bps=dict.fromkeys(review.DIMENSIONS, 5000),
                        maximum_original_adverse_bps=dict.fromkeys(review.DIMENSIONS, 0))
        for row in spec['arms']])
    path, pin = save(tmp_path / 'criteria.json', value)
    return (*args, path, pin, None, None), roster, artifact, calls


def test_private_pilot_criteria_round_trip(criteria_source, tmp_path):
    args, roster, artifact, calls = criteria_source
    result = operator.preview(*args, confirmed=True)
    assert len(result['arms']) == 2
    assert all(arm['frozen_trial_count'] == 2 for arm in result['arms'])
    assert all(arm['frozen_task_occurrence_count'] == 2 for arm in result['arms'])
    assert all(arm['any_declared_criterion_not_met'] for arm in result['arms'])
    assert not result['deployment_approved']
    assert not result['criteria_declaration_time_independently_verified']
    target = tmp_path / 'criteria-report.json'
    assert operator.export(*args, target, result[policy.PIN], confirmed=True) == result
    assert operator.verify(*args, target, result[policy.PIN], confirmed=True) == result
    assert str(artifact).encode() not in target.read_bytes()
    assert len(calls) == 3


def test_explicit_resolution_does_not_remove_adverse_findings(criteria_source, original, tmp_path):
    args, roster, artifact, calls = criteria_source
    values = declaration(original, tmp_path)
    resolved = operator.preview(*args[:-2], *values[-2:], confirmed=True)
    unresolved = operator.preview(*args, confirmed=True)
    assert resolved['resolution_report_sha256'] is not None
    assert unresolved['resolution_report_sha256'] is None
    for a, b in zip(resolved['arms'], unresolved['arms']):
        for x, y in zip(a['dimensions'], b['dimensions']):
            assert x['original_adverse_declared_count'] == y['original_adverse_declared_count']
            assert x['selected_declared_outcome_counts']['favorable'] == 1
            assert y['selected_declared_outcome_counts']['unresolved'] == 1
    assert len(calls) == 3


@pytest.mark.parametrize('which', ['criteria', 'agreement', 'reviewer', 'artifact', 'trial_report'])
def test_exact_source_tampering_refused(criteria_source, which):
    args, roster, artifact, calls = criteria_source
    path = {'criteria': args[-4], 'agreement': args[-6], 'reviewer': Path(roster['declarations'][0]['path']),
            'artifact': artifact, 'trial_report': args[0][6]}[which]
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview(*args, confirmed=True)
    assert len(calls) == 3


def test_output_alias_and_confirmation_refused(criteria_source, tmp_path):
    args, roster, artifact, calls = criteria_source
    result = operator.preview(*args, confirmed=True)
    for path in (args[-4], args[-6], args[0][2], args[0][6], artifact, Path(roster['declarations'][0]['path'])):
        with pytest.raises(ValueError):
            operator.export(*args, path, result[policy.PIN], confirmed=True)
    with pytest.raises(ValueError):
        operator.preview(*args)
    assert len(calls) == 3
