"""Shallow preflight is distinct from full retained pilot reproduction."""
from pathlib import Path

from evals import task_context_pilot_delivery_advisory_investigation_pilot_review_manifest_operator as operator
from test_task_context_pilot_delivery_advisory_investigation_pilot_review_package import package_source
from test_task_context_pilot_delivery_advisory_investigation_worklist_trial_brief_operator import brief_source
from test_task_context_pilot_delivery_advisory_investigation_worklist_trial_policy_operator import criteria_source
from test_task_context_pilot_delivery_advisory_investigation_worklist_trial_resolution_operator import original
from test_task_context_pilot_delivery_advisory_investigation_worklist_trial_agreement_operator import roster
from test_task_context_pilot_delivery_advisory_investigation_worklist_trial_adjudication_operator import preparation, selection_source
from test_task_context_pilot_delivery_advisory_investigation_worklist_trial_operator import observed_trial, frozen_trial
from test_task_context_pilot_delivery_advisory_investigation_worklist_exchange_operator import prepared
from test_task_context_pilot_delivery_advisory_investigation_lineage_scope_operator import scope_source
from test_task_context_pilot_delivery_advisory_investigation_lineage_query_operator import query_source
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_progress_operator import retained_progress
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_operator import retained_chain


def test_manifest_preflight_checks_top_level_bindings_not_transitive_evidence(package_source):
    manifest_args, args, value, artifact, calls = package_source
    result = operator.preflight(*manifest_args, confirmed=True)
    assert result['all_declared_role_bytes_shallow_verified']
    assert result['all_performed_cross_checks_matched']
    assert result['role_state_counts']['verified_shallow'] == 10
    assert not result['retained_attempt_sources_reproduced']
    artifact.write_bytes(artifact.read_bytes() + b' ')
    assert operator.preflight(*manifest_args, confirmed=True) == result
    assert len(calls) == 3


def test_altered_required_role_is_diagnosed_without_echoing_path(package_source):
    manifest_args, args, value, artifact, calls = package_source
    path = Path(value['sources']['criteria']['path'])
    path.write_bytes(path.read_bytes() + b' ')
    result = operator.preflight(*manifest_args, confirmed=True)
    assert not result['all_declared_role_bytes_shallow_verified']
    assert result['role_state_counts']['invalid_or_unreadable'] == 1
    assert next(row for row in result['roles'] if row['role'] == 'criteria')['state'] == 'invalid_or_unreadable'
    assert str(path).encode() not in operator.canonical(result)
    assert len(calls) == 3
