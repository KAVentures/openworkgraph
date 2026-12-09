"""Exact local release proposal declarations preserve all original advice and limits."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_release_decision as decision


def original(count=4):
    rows = []
    for number in range(1, count + 1):
        reference = 'r' + str(number).zfill(3)
        rows.append({'untrusted_advice': {'proposal_number': number, 'category': 'investigate_missingness',
                                         'references': [reference], 'rationale': 'Untrusted advice',
                                         'uncertainty': 'Only selected facts'},
                     'original_references': [{'reference': reference, 'row_sha256': 'a' * 64,
                                              'page_sha256': 'b' * 64, 'fact_sha256': 'c' * 64}]})
    value = {'format': decision.RETURN_FORMAT, 'proposal_count': count, 'proposals': rows,
             **dict.fromkeys(decision.FALSE_FIELDS, False), 'resolved_original_action_count': 0,
             **dict.fromkeys(('release_history_sha256', 'release_context_chain_sha256', 'custody_sha256',
                              'packet_bytes_sha256', 'response_bytes_sha256'), 'd' * 64)}
    value[decision.RETURN_PIN] = decision.digest(value)
    return value


def declaration(source):
    return decision.declaration(source, source[decision.RETURN_PIN], 'reviewer')


def review(source, value):
    return decision.review(source, source[decision.RETURN_PIN], value, decision.digest(value))


def test_all_proposals_remain_pending_by_default():
    source = original()
    result = review(source, declaration(source))
    assert result['proposal_count'] == 4
    assert result['disposition_counts']['pending'] == 4
    assert not result['all_proposals_have_nonpending_declarations']
    assert result['local_declaration_retained']
    assert not result['human_review_declared']
    assert not result['execution_authorized']


def test_explicit_mixed_dispositions_preserve_original_untrusted_proposals():
    source = original()
    value = declaration(source)
    for row, state in zip(value['proposals'], decision.STATES):
        if state != 'pending':
            row.update(state=state, declared_review_date='2027-01-05', note='Explicit local declaration')
    result = review(source, value)
    assert result['disposition_counts'] == dict.fromkeys(decision.STATES, 1)
    assert [row['original_untrusted_proposal'] for row in result['proposals']] == source['proposals']
    assert result['human_review_declared']
    assert not result['reviewer_identity_verified']
    assert not result['chronological_order_verified']
    assert not result['semantic_advice_verified']
    assert not result['production_deployment_approved']
    assert result['resolved_original_action_count'] == 0


def test_no_proposals_is_not_positive_evidence():
    source = original(0)
    result = review(source, declaration(source))
    assert result['no_original_proposals']
    assert not result['all_proposals_have_nonpending_declarations']
    assert not result['business_outcome_verified']


@pytest.mark.parametrize('fault', ['missing', 'reorder', 'wrong_pin', 'wrong_ref', 'bool_ordinal',
                                  'bad_state', 'pending_note', 'pending_date', 'extra_field',
                                  'missing_note', 'bad_date', 'oversize_note', 'bad_label'])
def test_invalid_declaration_refused(fault):
    source = original()
    value = declaration(source)
    row = value['proposals'][0]
    if fault == 'missing':
        value['proposals'].pop()
    elif fault == 'reorder':
        value['proposals'].reverse()
    elif fault == 'wrong_pin':
        row['proposal_sha256'] = '0' * 64
    elif fault == 'wrong_ref':
        row['references'] = ['r999']
    elif fault == 'bool_ordinal':
        row['proposal_number'] = True
    elif fault == 'bad_state':
        row['state'] = 'execute'
    elif fault == 'pending_note':
        row['note'] = 'Unexpected'
    elif fault == 'pending_date':
        row['declared_review_date'] = '2027-01-01'
    elif fault == 'extra_field':
        row['approved'] = True
    elif fault == 'missing_note':
        row.update(state='investigate', declared_review_date='2027-01-01')
    elif fault == 'bad_date':
        row.update(state='investigate', declared_review_date='2027-02-30', note='Review')
    elif fault == 'oversize_note':
        row.update(state='decline', declared_review_date='2027-01-01', note='x' * 2001)
    else:
        value['reviewer_label'] = '../reviewer'
    with pytest.raises(ValueError):
        review(source, value)


@pytest.mark.parametrize('fault', ['false_authority', 'bad_source_pin', 'missing_ref', 'bad_row_pin'])
def test_resigned_invalid_original_report_refused(fault):
    source = original()
    if fault == 'false_authority':
        source['execution_authorized'] = True
    elif fault == 'bad_source_pin':
        source['custody_sha256'] = 'invalid'
    elif fault == 'missing_ref':
        source['proposals'][0]['original_references'] = []
    else:
        source['proposals'][0]['original_references'][0]['row_sha256'] = 'invalid'
    source[decision.RETURN_PIN] = decision.digest({key: value for key, value in source.items()
                                                  if key != decision.RETURN_PIN})
    with pytest.raises(ValueError):
        declaration(source)


def test_exact_declaration_pin_and_no_mutation():
    source = original()
    value = declaration(source)
    saved = deepcopy((source, value))
    result = review(source, value)
    assert result == review(source, value)
    assert (source, value) == saved
    assert result[decision.PIN] == decision.digest({k: v for k, v in result.items() if k != decision.PIN})
    with pytest.raises(ValueError):
        decision.review(source, source[decision.RETURN_PIN], value, '0' * 64)
