"""Release history distinguishes missingness, repeated reports and replacement after gaps."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_cohort as cohort
from evals import task_context_pilot_delivery_advisory_investigation_cohort_release_history as history
from test_task_context_pilot_delivery_advisory_investigation_cohort import outcome, project, resign, roster, sha


def run(spec, sources, policy='report_all_changes'):
    reports = [project(spec, rows) for rows in sources]
    releases = [history.release('r' + str(number), '2027-01-' + str(number).zfill(2),
                                report, report[cohort.PIN])
                for number, report in enumerate(reports, 1)]
    return history.project(spec, cohort.digest(spec), releases, policy=policy)


def test_frozen_release_population_and_nonadjacent_reappearance(roster):
    spec, original = roster
    empty = {}
    lost = {key: value for key, value in original.items() if key != 'a'}
    changed = deepcopy(original['a'][0])
    changed['followup_snapshot']['evidence_sha256'] = sha('changed evidence')
    replacement = {**original, 'a': resign(changed)}
    result = run(spec, [empty, original, lost, replacement, replacement])
    assert result['frozen_case_count'] == 5
    assert result['release_count'] == 5
    assert result['distinct_retained_cohort_report_count'] == 4
    assert sum(result['case_transition_counts'].values()) == 20
    first = result['case_histories'][0]
    assert first['first_retained_release_number'] == 2
    assert first['last_retained_release_number'] == 5
    assert first['retained_release_count'] == 3
    assert first['distinct_retained_outcome_report_count'] == 2
    assert first['reappearance_after_gap_count'] == 1
    assert first['replacement_after_gap_count'] == 1
    assert first['transitions'][2]['last_previously_retained_report_sha256'] == original['a'][1]
    assert result['cases_never_retained_count'] == 1
    assert not result['all_previous_retained_reports_preserved']
    assert not result['chronological_order_verified']
    assert not result['causal_effect_established']
    assert not result['execution_authorized']


def test_same_report_reappears_without_replacement(roster):
    spec, original = roster
    missing = {key: value for key, value in original.items() if key != 'a'}
    result = run(spec, [original, missing, original])
    first = result['case_histories'][0]
    assert first['reappearance_after_gap_count'] == 1
    assert first['replacement_after_gap_count'] == 0
    assert first['distinct_retained_outcome_report_count'] == 1


def test_strict_history_allows_only_additions_and_exact_retention(roster):
    spec, original = roster
    before = {'a': original['a']}
    result = run(spec, [{}, before, original, original], 'require_exact_retention')
    assert result['all_previous_retained_reports_preserved']
    assert result['case_transition_counts']['report_first_retained'] == 4
    assert result['case_transition_counts']['same_exact_report'] == 5
    with pytest.raises(ValueError, match='lost or replaced'):
        run(spec, [before, original, before], 'require_exact_retention')


def test_missing_reports_do_not_become_independent_observations(roster):
    spec, _ = roster
    result = run(spec, [{}, {}, {}])
    assert result['distinct_retained_cohort_report_count'] == 1
    assert result['cases_never_retained_count'] == 5
    assert result['case_transition_counts']['report_absent_both'] == 10
    assert all(row['first_retained_release_number'] is None for row in result['case_histories'])
    assert all(row['declared_success_fraction_comparable_cases_only'] is None
               for row in result['groups'][0]['releases'])


@pytest.mark.parametrize('fault', ['duplicate_id', 'backwards_date', 'invalid_date',
                                  'wrong_pin', 'wrong_roster', 'extra_field', 'too_many'])
def test_release_metadata_and_source_refusal(roster, fault):
    spec, original = roster
    report = project(spec, original)
    values = [history.release('a', '2027-01-01', report, report[cohort.PIN]),
              history.release('b', '2027-01-02', report, report[cohort.PIN])]
    if fault == 'duplicate_id':
        values[1]['release_id'] = 'A'
    elif fault == 'backwards_date':
        values[1]['declared_date'] = '2026-01-01'
    elif fault == 'invalid_date':
        values[1]['declared_date'] = '2027-02-30'
    elif fault == 'wrong_pin':
        values[1]['report_sha256'] = '0' * 64
    elif fault == 'wrong_roster':
        spec = cohort.specification(spec['groups'], spec['cases'][:-1])
    elif fault == 'extra_field':
        values[1]['authorized'] = True
    else:
        values = values * 7
    with pytest.raises(ValueError):
        history.project(spec, cohort.digest(spec), values)


def test_report_counts_are_not_mutated_and_digest_is_stable(roster):
    spec, original = roster
    saved = deepcopy(roster)
    first = run(spec, [original, {}, original])
    assert first == run(spec, [original, {}, original])
    assert (spec, original) == saved
    assert first[history.PIN] == cohort.digest({k: v for k, v in first.items() if k != history.PIN})
