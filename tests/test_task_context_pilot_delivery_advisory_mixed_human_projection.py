"""Pure human declaration tests independent of filesystem and provider clients."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_mixed_human_projection as human


def original(count=2):
    result = {
        'format': human.RETURN_REPORT, 'proposal_count': count,
        'proposals': [{'untrusted_advice': {'proposal_number': i, 'references': ['r001'],
                                           'suggested_human_investigation': 'Untrusted suggestion'},
                       'original_references': [{'reference': 'r001', 'row_sha256': 'a' * 64}]}
                      for i in range(1, count + 1)],
        'resolved_original_action_count': 0,
        **dict.fromkeys(('semantic_advice_verified', 'provider_identity_verified', 'provider_delivery_verified',
                         'human_review_declared', 'historical_completeness_verified',
                         'external_distribution_authorized', 'execution_authorized'), False),
    }
    result[human.RETURN_PIN] = human.digest(result)
    return result


def decide(report, value):
    return human.review(report, report[human.RETURN_PIN], value, human.digest(value))


def test_pending_template_does_not_claim_human_review_or_execution():
    report = original()
    value = human.declaration(report, report[human.RETURN_PIN], 'local-reviewer')
    result = decide(report, value)
    assert result['disposition_counts'] == {'pending': 2, 'investigate': 0, 'need_more_context': 0, 'decline': 0}
    assert not result['all_proposals_have_nonpending_declarations']
    assert not result['reviewer_identity_verified']
    assert not result['execution_authorized']
    assert result['resolved_original_action_count'] == 0


@pytest.mark.parametrize('state', human.STATES[1:])
def test_explicit_decision_preserves_original_untrusted_proposal(state):
    report = original()
    value = human.declaration(report, report[human.RETURN_PIN], 'local-reviewer')
    value['proposals'][0].update(state=state, note='Independent local review note')
    value['proposals'][1].update(state='decline', note='Not supported by retained evidence')
    result = decide(report, value)
    assert result['all_proposals_have_nonpending_declarations']
    assert result['proposals'][0]['declared_human_disposition'] == state
    assert result['proposals'][0]['original_untrusted_proposal'] == report['proposals'][0]
    assert not result['proposals'][0]['execution_authorized']
    assert not result['proposals'][0]['original_action_resolved']
    assert not result['semantic_advice_verified']


def test_empty_proposal_population_is_not_review_completion():
    report = original(0)
    result = decide(report, human.declaration(report, report[human.RETURN_PIN], 'reviewer'))
    assert result['no_original_proposals']
    assert not result['all_proposals_have_nonpending_declarations']


@pytest.mark.parametrize('fault', ['missing', 'extra', 'reorder', 'wrong_pin', 'wrong_reference',
                                  'boolean_ordinal', 'unknown_state', 'pending_note', 'no_note',
                                  'long_note', 'control_character', 'extra_authority', 'wrong_template'])
def test_invalid_declaration_refused(fault):
    report = original()
    value = human.declaration(report, report[human.RETURN_PIN], 'reviewer')
    row = value['proposals'][0]
    if fault == 'missing':
        value['proposals'].pop()
    elif fault == 'extra':
        value['proposals'].append(deepcopy(row))
    elif fault == 'reorder':
        value['proposals'].reverse()
    elif fault == 'wrong_pin':
        row['proposal_sha256'] = '0' * 64
    elif fault == 'wrong_reference':
        row['references'] = ['r999']
    elif fault == 'boolean_ordinal':
        row['proposal_number'] = True
    elif fault == 'unknown_state':
        row['state'] = 'execute'
    elif fault == 'pending_note':
        row['note'] = 'Not pending'
    elif fault == 'no_note':
        row['state'] = 'investigate'
    elif fault == 'long_note':
        row.update(state='investigate', note='x' * 2001)
    elif fault == 'control_character':
        row.update(state='decline', note='bad\x00text')
    elif fault == 'extra_authority':
        row['execution_authorized'] = True
    else:
        value['template_sha256'] = '0' * 64
    with pytest.raises(ValueError):
        decide(report, value)


@pytest.mark.parametrize('label', ['', '../reviewer', 'a' * 65, ' reviewer', True])
def test_private_reviewer_label_is_explicit(label):
    report = original()
    with pytest.raises(ValueError):
        human.declaration(report, report[human.RETURN_PIN], label)


def test_source_and_declaration_independent_pins():
    report = original()
    value = human.declaration(report, report[human.RETURN_PIN], 'reviewer')
    with pytest.raises(ValueError):
        human.review(report, report[human.RETURN_PIN], value, '0' * 64)
    report['proposals'][0]['untrusted_advice']['references'] = ['r999']
    with pytest.raises(ValueError):
        decide(report, value)


def test_resigned_source_cannot_assert_execution():
    report = original()
    report['execution_authorized'] = True
    report[human.RETURN_PIN] = human.digest({k: v for k, v in report.items() if k != human.RETURN_PIN})
    with pytest.raises(ValueError):
        human.template(report, report[human.RETURN_PIN])


def test_determinism_and_no_input_mutation():
    report = original()
    value = human.declaration(report, report[human.RETURN_PIN], 'reviewer')
    original_report, original_value = deepcopy(report), deepcopy(value)
    first = decide(report, value)
    assert first == decide(report, value)
    assert report == original_report and value == original_value
    assert first[human.PIN] == human.digest({k: v for k, v in first.items() if k != human.PIN})
