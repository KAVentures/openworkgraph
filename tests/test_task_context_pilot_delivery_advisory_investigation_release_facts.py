"""Allowlisted release facts omit private identifiers and preserve exact arithmetic."""
from copy import deepcopy
import json

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_release_facts as facts


def group():
    return {'group_id': 'secret-group', 'metric': 'private-metric', 'unit': 'milliseconds',
            'direction': 'decrease', 'minimum_improvement': 2,
            'require_followup_threshold_met': True, 'private_note': 'secret notes'}


def release():
    return {'release_number': 2, 'release_id': 'private release name', 'declared_date': '2027-01-03',
            'cohort_report_sha256': 'a' * 64, 'retained_report_case_count': 4,
            'missing_report_case_count': 1, 'comparable_case_count': 3,
            'all_frozen_cases_comparable': False, 'all_frozen_declared_change_criteria_met': False}


def group_release():
    return {'group_id': 'secret-group', 'metric': 'private-metric', 'unit': 'milliseconds',
            'release_number': 2, 'frozen_case_count': 5, 'retained_report_count': 4,
            'comparable_case_count': 3, 'declared_success_fraction_all_frozen_cases': {
                'numerator': 1, 'denominator': 5},
            'declared_success_fraction_comparable_cases_only': {'numerator': 1, 'denominator': 3}}


def case_release():
    return {'case_id': 'secret-case', 'group_id': 'secret-group', 'task_id': 'private-task',
            'criterion_id': 'private-criterion', 'task_sha256': 'a' * 64,
            'protocol_bytes_sha256': 'b' * 64, 'release_number': 2, 'case_sha256': 'c' * 64,
            'outcome_report_sha256': 'd' * 64, 'baseline_snapshot_sha256': 'e' * 64,
            'followup_snapshot_sha256': 'f' * 64, 'pair_comparable': True,
            'directional_improvement': 5, 'disposition': 'declared_change_criterion_met'}


def transition():
    return {'case_id': 'secret-case', 'group_id': 'secret-group', 'from_release_number': 2,
            'to_release_number': 3, 'change': 'report_first_retained',
            'reappeared_after_unretained_release': True, 'different_report_after_unretained_release': True,
            'last_previously_retained_report_sha256': 'f' * 64}


def selected(kind, row, **kwargs):
    scope = {'group': group(), 'group_alias': 'g001'}
    if kind.startswith('case_'):
        scope['case_alias'] = 'c001'
    scope.update(kwargs)
    return facts.fact(kind, row, **scope)


def test_release_counts_without_private_label_date_or_pins():
    result = facts.fact('release', release(), frozen_case_count=5)
    assert result == {'kind': 'release', 'release_number': 2, 'frozen_case_count': 5,
                      'retained_report_count': 4, 'missing_report_count': 1,
                      'comparable_case_count': 3, 'noncomparable_case_count': 2,
                      'all_frozen_cases_comparable': False,
                      'all_frozen_declared_change_criteria_met': False}


def test_exact_success_counts_and_reduced_rational_fractions():
    result = selected('group_release', group_release())
    assert result['declared_success_count'] == 1
    assert result['frozen_case_count'] == 5
    assert result['comparable_case_count'] == 3
    assert result['group'] == 'g001' and result['unit'] == 'milliseconds'
    assert result['declared_success_fraction_comparable_cases_only'] == {'numerator': 1, 'denominator': 3}


def test_zero_comparable_denominator_remains_null():
    row = group_release()
    row.update(retained_report_count=0, comparable_case_count=0,
               declared_success_fraction_all_frozen_cases={'numerator': 0, 'denominator': 1},
               declared_success_fraction_comparable_cases_only=None)
    result = selected('group_release', row)
    assert result['declared_success_count'] == 0
    assert result['declared_success_fraction_comparable_cases_only'] is None


@pytest.mark.parametrize('which', ['bad_fraction', 'false_denominator', 'nonreduced', 'unit', 'group', 'bool'])
def test_invalid_group_arithmetic_refused(which):
    row = group_release()
    if which == 'bad_fraction':
        row['declared_success_fraction_comparable_cases_only']['numerator'] = 2
    elif which == 'false_denominator':
        row['declared_success_fraction_all_frozen_cases']['denominator'] = 2
    elif which == 'nonreduced':
        row['declared_success_fraction_all_frozen_cases'] = {'numerator': 0, 'denominator': 5}
    elif which == 'unit':
        row['unit'] = 'bytes'
    elif which == 'group':
        row['group_id'] = 'unknown'
    else:
        row['comparable_case_count'] = True
    with pytest.raises(ValueError):
        selected('group_release', row)


@pytest.mark.parametrize('state,change,retained,comparable', [
    ('report_not_retained', None, False, False), ('not_comparable', None, True, False),
    ('minimum_change_not_met', -1, True, True), ('followup_threshold_not_met', 2, True, True),
    ('declared_change_criterion_met', 5, True, True)])
def test_case_state_missingness_and_signed_values(state, change, retained, comparable):
    row = case_release()
    row.update(disposition=state, directional_improvement=change, pair_comparable=comparable)
    if not retained:
        for key in ('outcome_report_sha256', 'baseline_snapshot_sha256', 'followup_snapshot_sha256'):
            row[key] = None
    result = selected('case_release', row)
    assert result['report_retained'] is retained
    assert result['pair_comparable'] is comparable
    assert result['directional_improvement'] == change
    assert result['case'] == 'c001'


@pytest.mark.parametrize('field,value', [('directional_improvement', 1), ('pair_comparable', False),
                                         ('outcome_report_sha256', None), ('baseline_snapshot_sha256', 'bad'),
                                         ('disposition', 'unknown'), ('directional_improvement', True)])
def test_case_inconsistent_state_refused(field, value):
    row = case_release()
    row[field] = value
    with pytest.raises(ValueError):
        selected('case_release', row)


def test_transition_is_adjacent_and_preserves_reappearance():
    result = selected('case_transition', transition())
    assert result['from_release_number'] == 2 and result['to_release_number'] == 3
    assert result['reappeared_after_unretained_release']
    assert result['different_report_after_unretained_release']
    assert 'last_previously_retained_report_sha256' not in result


@pytest.mark.parametrize('field,value', [('to_release_number', 4), ('change', 'report_absent_both'),
                                         ('reappeared_after_unretained_release', False),
                                         ('last_previously_retained_report_sha256', None)])
def test_invalid_transition_refused(field, value):
    row = transition()
    row[field] = value
    with pytest.raises(ValueError):
        selected('case_transition', row)


@pytest.mark.parametrize('group_alias,case_alias', [('secret', 'c001'), ('g000', 'c001'),
                                                  ('g001', 'g001'), ('g001', 'c129')])
def test_opaque_aliases_are_bounded(group_alias, case_alias):
    with pytest.raises(ValueError):
        selected('case_release', case_release(), group_alias=group_alias, case_alias=case_alias)


def test_allowlist_omits_all_private_identifiers_prose_paths_and_pins():
    inputs = [group_release(), case_release(), transition()]
    saved = deepcopy(inputs)
    output = [selected(kind, row) for kind, row in zip(facts.KINDS[1:], inputs)]
    raw = json.dumps(output)
    assert inputs == saved
    for secret in ('secret-group', 'secret-case', 'private-metric', 'private-task',
                   'private-criterion', 'secret notes', 'a' * 64, 'b' * 64, 'c' * 64,
                   'd' * 64, 'e' * 64, 'f' * 64, 'sha256'):
        assert secret not in raw
    inputs[1]['private_path'] = '/private/path'
    assert selected('case_release', inputs[1]) == output[1]
