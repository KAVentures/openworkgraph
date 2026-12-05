"""Frozen cohort revisions retain losses and do not infer chronological order."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_cohort as cohort
from evals import task_context_pilot_delivery_advisory_investigation_cohort_revision as revision
from test_task_context_pilot_delivery_advisory_investigation_cohort import (
    outcome, project, resign, roster, sha,
)


def compare(spec, before, after, **kwargs):
    old, new = project(spec, before), project(spec, after)
    return revision.compare(spec, cohort.digest(spec), old, old[cohort.PIN],
                            new, new[cohort.PIN], **kwargs)


def test_exact_retention_allows_newly_observed_case(roster):
    spec, before = roster
    after = {**before, 'e': outcome(spec['cases'][4], spec['groups'][0], 20, 8)}
    result = compare(spec, before, after, policy='require_exact_retention')
    assert result['previous_retained_reports_preserved']
    assert result['summary']['change_counts']['report_first_retained'] == 1
    assert result['summary']['change_counts']['same_exact_report'] == 4
    assert result['summary']['newly_comparable_count'] == 1
    assert result['summary']['newly_declared_success_count'] == 1
    assert result['summary']['declared_success_fraction_change_all_frozen_cases'] == {
        'numerator': 1, 'denominator': 5}
    assert not result['causal_effect_established']
    assert not result['chronological_order_verified']
    assert not result['execution_authorized']
    assert result['resolved_original_action_count'] == 0


def test_lost_report_remains_in_frozen_denominator(roster):
    spec, before = roster
    after = {key: value for key, value in before.items() if key != 'a'}
    result = compare(spec, before, after)
    assert not result['previous_retained_reports_preserved']
    assert result['summary']['frozen_case_count'] == 5
    assert result['summary']['change_counts']['report_no_longer_retained'] == 1
    assert result['summary']['change_counts']['report_absent_both'] == 1
    assert result['summary']['no_longer_comparable_count'] == 1
    assert result['summary']['no_longer_declared_success_count'] == 1
    assert result['summary']['declared_success_fraction_change_all_frozen_cases'] == {
        'numerator': -1, 'denominator': 5}
    with pytest.raises(ValueError, match='lost or replaced'):
        compare(spec, before, after, policy='require_exact_retention')


def test_rewrapped_same_endpoint_is_not_exact_retention(roster):
    spec, before = roster
    raw = deepcopy(before['a'][0])
    raw['extended_history_sha256'] = sha('new envelope')
    after = {**before, 'a': resign(raw)}
    result = compare(spec, before, after)
    assert result['cases'][0]['change'] == 'source_changed_same_endpoint'
    assert result['summary']['newly_declared_success_count'] == 0
    assert not result['previous_retained_reports_preserved']
    with pytest.raises(ValueError):
        compare(spec, before, after, policy='require_exact_retention')


def test_replaced_endpoint_is_reported(roster):
    spec, before = roster
    raw = deepcopy(before['a'][0])
    raw['followup_snapshot']['evidence_sha256'] = sha('changed evidence')
    after = {**before, 'a': resign(raw)}
    result = compare(spec, before, after)
    assert result['cases'][0]['change'] == 'endpoint_changed'
    assert result['summary']['newly_comparable_count'] == 0


def test_rejects_wrong_pins_and_policy(roster):
    spec, sources = roster
    old = project(spec, sources)
    with pytest.raises(ValueError):
        revision.compare(spec, sha('wrong'), old, old[cohort.PIN], old, old[cohort.PIN])
    with pytest.raises(ValueError):
        revision.compare(spec, cohort.digest(spec), old, old[cohort.PIN], old, sha('wrong'))
    with pytest.raises(ValueError):
        compare(spec, sources, sources, policy='invented')


def test_resigned_case_with_same_report_pin_cannot_change_arithmetic(roster):
    spec, sources = roster
    before = project(spec, sources)
    altered = deepcopy(sources['a'][0])
    altered['followup_snapshot']['evidence_sha256'] = sha('changed evidence')
    after = project(spec, {**sources, 'a': resign(altered)})
    after['cases'][0]['outcome_report_sha256'] = before['cases'][0]['outcome_report_sha256']
    after[cohort.PIN] = cohort.digest({key: value for key, value in after.items() if key != cohort.PIN})
    with pytest.raises(ValueError, match='inconsistent case contents'):
        revision.compare(spec, cohort.digest(spec), before, before[cohort.PIN],
                         after, after[cohort.PIN])
