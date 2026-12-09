"""Separate exact reviewer declarations with missingness and exact kappa arithmetic."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_trial_adjudication as review
from evals import task_context_pilot_delivery_advisory_trial_agreement as agree
from test_task_context_pilot_delivery_advisory_trial_adjudication import prepared, complete, p


def material():
    args = prepared()
    first = args[-2]
    second = deepcopy(first)
    second['private_reviewer_label'] = 'another-reviewer'
    return args[:-2], first, second


def run(args, *values):
    return agree.project(*args, [agree.source(value, p(value)) for value in values])


def test_exact_pairwise_agreement_and_negative_kappa():
    args, left, right = material()
    for i, (a, b) in enumerate(zip(left['units'], right['units'])):
        complete(a, i % 2)
        complete(b, 1 - i % 2)
    result = run(args, left, right)
    assert result['selected_unit_count'] == 8
    assert result['frozen_task_occurrence_count'] == 16
    assert result['planned_selected_reviewer_unit_count'] == 16
    assert result['reviewed_declaration_unit_count'] == 16
    row = result['reviewer_pairs'][0]['dimensions']['grounding']['assessable_categories_only']
    assert row['agreement_count'] == 0 and row['disagreement_count'] == 8
    assert row['cohens_kappa'] == {'numerator': -1, 'denominator': 1}
    assert not result['consensus_label_established']
    assert not result['agreement_establishes_correctness']
    assert b'Private review note' not in agree.canonical(result)


def test_constant_agreement_does_not_invent_kappa():
    args, left, right = material()
    for row in left['units'] + right['units']:
        complete(row)
    result = run(args, left, right)
    row = result['reviewer_pairs'][0]['dimensions']['grounding']['all_declared_categories']
    assert row['observed_agreement'] == {'numerator': 1, 'denominator': 1}
    assert row['cohens_kappa'] is None
    assert row['cohens_kappa_state'] == 'undefined_constant_marginals'


def test_pending_and_cannot_assess_have_distinct_denominators():
    args, left, right = material()
    for value, n, state in ((left, 0, 0), (right, 0, 2), (left, 1, 0), (right, 2, 0),
                             (left, 3, 1), (right, 3, 1)):
        complete(value['units'][n], state)
    result = run(args, left, right)
    row = result['reviewer_pairs'][0]['dimensions']['grounding']
    assert row['review_coverage_counts'] == {'both_reviewed': 2, 'left_only_reviewed': 1,
                                             'right_only_reviewed': 1, 'neither_reviewed': 4}
    assert row['both_reviewed_with_cannot_assess_count'] == 1
    assert row['all_declared_categories']['paired_count'] == 2
    assert row['assessable_categories_only']['paired_count'] == 1
    assert row['assessable_categories_only']['cohens_kappa'] is None
    assert result['units'][0]['dimensions']['grounding']['all_assessable_judgments_agree'] is None


def test_all_pending_is_not_agreement():
    args, left, right = material()
    result = run(args, left, right)
    row = result['reviewer_pairs'][0]['dimensions']['grounding']['all_declared_categories']
    assert row['cohens_kappa_state'] == 'no_paired_judgments'
    assert row['observed_agreement'] is None
    assert all(row['dimensions']['grounding']['all_reviewed_judgments_agree'] is None for row in result['units'])


def test_three_reviewers_all_pairs_and_no_mutation():
    args, left, right = material()
    third = deepcopy(left)
    third['private_reviewer_label'] = 'third'
    complete(left['units'][0])
    complete(right['units'][0], 1)
    complete(third['units'][0], 2)
    saved = deepcopy((args, left, right, third))
    result = run(args, left, right, third)
    assert len(result['reviewer_pairs']) == 3
    assert result['units'][0]['dimensions']['grounding']['declared_counts'] == {
        'grounded': 1, 'unsupported': 1, 'cannot_assess': 1}
    assert not result['units'][0]['dimensions']['grounding']['all_assessable_judgments_agree']
    assert result == run(args, left, right, third)
    assert (args, left, right, third) == saved


@pytest.mark.parametrize('which', ['label', 'packet', 'custody', 'unit', 'state', 'judgment', 'note',
                                   'order', 'missing', 'one', 'many', 'pin'])
def test_invalid_or_unrelated_declaration_refused(which):
    args, left, right = material()
    values = [left, right]
    if which == 'label': right['private_reviewer_label'] = left['private_reviewer_label'].upper()
    elif which == 'packet': right['review_packet_bytes_sha256'] = '0' * 64
    elif which == 'custody': right['private_custody_sha256'] = '0' * 64
    elif which == 'unit': right['units'][0]['review_unit_sha256'] = '0' * 64
    elif which == 'state': right['units'][0]['state'] = 'accepted'
    elif which == 'judgment': right['units'][0]['judgments']['grounding'] = 'grounded'
    elif which == 'note': right['units'][0]['private_note'] = 'implicit review'
    elif which == 'order': right['units'].reverse()
    elif which == 'missing': right['units'].pop()
    elif which == 'one': values = values[:1]
    elif which == 'many': values = values * 5
    with pytest.raises(ValueError):
        if which == 'pin':
            agree.project(*args, [agree.source(left, p(left)), agree.source(right, '0' * 64)])
        else:
            run(args, *values)


@pytest.mark.parametrize('counts,expected', [([('a', 'a'), ('b', 'b')], 1),
    ([('a', 'a'), ('a', 'b'), ('b', 'a'), ('b', 'b')], 0),
    ([('a', 'b'), ('b', 'a')], -1)])
def test_exact_reference_kappa(counts, expected):
    result = agree._contingency(counts, ('a', 'b'))
    assert result['cohens_kappa'] == {'numerator': expected, 'denominator': 1}
