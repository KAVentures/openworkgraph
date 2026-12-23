"""Exact shared packet comparison does not imply semantic or independent correctness."""
from copy import deepcopy

import pytest
from evals import task_context_pilot_delivery_advisory_review_comparison as compare
from evals import task_context_pilot_delivery_advisory_review_client as client


def report(response, advice):
    rows = []
    for number, state in enumerate(advice, 1):
        ref = f't{number:03d}'
        rows.append({'original_task': {'reference': ref, 'task_id': f'task-{number}',
                                      'task_sha256': client.digest(number), 'original_task_row_sha256': client.digest([number])},
                     'untrusted_advice': {'reference': ref, 'advice': state,
                                          'priority': 'unspecified' if state == 'no_suggestion' else 'first',
                                          'rationale': 'Private untrusted prose', 'uncertainty': 'Unverified'}})
    value = {'format': compare.SOURCE, **{key: client.digest(key) for key in compare.IDENTITIES},
             'response_bytes_sha256': client.digest(response), 'selected_task_count': len(rows),
             'disposition_counts': {key: advice.count(key) for key in compare.ADVICE}, 'dispositions': rows,
             **dict.fromkeys(compare.FALSE_FIELDS, False), 'resolved_original_action_count': 0}
    return client._sign(value, compare.SOURCE_PIN)


def entry(label, response, advice):
    value = report(response, advice)
    return compare.source(label, value, value[compare.SOURCE_PIN])


def sources():
    return [entry('a', 'response-a', [compare.ADVICE[0], compare.ADVICE[1]]),
            entry('b', 'response-b', [compare.ADVICE[0], compare.ADVICE[2]]),
            entry('c', 'response-a', [compare.ADVICE[0], compare.ADVICE[1]])]


def resign(row):
    report = row['return_report']
    report[compare.SOURCE_PIN] = client.digest({k: v for k, v in report.items() if k != compare.SOURCE_PIN})
    row['return_report_sha256'] = report[compare.SOURCE_PIN]


def test_exact_comparison_preserves_disagreement_and_duplicate_responses():
    inputs = sources()
    saved = deepcopy(inputs)
    result = compare.project(inputs)
    assert result['source_count'] == 3 and result['selected_task_count'] == 2
    assert result['distinct_response_byte_identity_count'] == 2
    assert result['repeated_response_byte_occurrence_count'] == 1
    assert result['sources'][-1]['first_earlier_source_with_same_response_bytes'] == 1
    assert result['categorical_advice_disagreement_task_count'] == 1
    assert result['categorical_priority_disagreement_task_count'] == 1
    assert result['tasks'][0]['all_categorical_advice_agrees']
    assert not result['tasks'][1]['all_categorical_advice_agrees']
    assert result['pairwise_counts'][0]['joint_categorical_agreement_count'] == 1
    assert result['pairwise_counts'][1]['joint_categorical_agreement_count'] == 2
    assert result['pairwise_counts'][1]['same_exact_response_bytes']
    assert b'Private untrusted prose' not in compare.canonical(result)
    assert not result['provider_independence_verified'] and not result['agreement_establishes_correctness']
    assert not result['execution_authorized'] and not result['provider_ranking_established']
    assert result == compare.project(inputs)
    result['tasks'][0]['original_task']['task_id'] = 'mutated'
    assert inputs == saved


@pytest.mark.parametrize('which', ['scope', 'exchange', 'packet', 'worklist', 'mapping', 'task', 'count',
    'advice', 'priority', 'provider_identity', 'execution', 'text', 'pin', 'label', 'duplicate_label', 'few', 'many'])
def test_incompatible_or_malformed_sources_refused(which):
    rows = sources()
    entry = rows[1]
    report = entry['return_report']
    if which in ('scope', 'exchange', 'packet', 'worklist'):
        report[{'scope': 'scope_sha256', 'exchange': 'retained_exchange_sha256', 'packet': 'packet_bytes_sha256',
                'worklist': 'worklist_sha256'}[which]] = '0' * 64
    elif which == 'mapping': report['dispositions'][0]['original_task']['original_task_row_sha256'] = '0' * 64
    elif which == 'task': report['dispositions'][0]['original_task']['task_id'] = 'other'
    elif which == 'count': report['disposition_counts'][compare.ADVICE[0]] += 1
    elif which == 'advice': report['dispositions'][0]['untrusted_advice']['advice'] = 'execute'
    elif which == 'priority': report['dispositions'][1]['untrusted_advice']['priority'] = 'first'
    elif which == 'provider_identity': report['provider_identity_verified'] = True
    elif which == 'execution': report['execution_authorized'] = True
    elif which == 'text': report['dispositions'][0]['untrusted_advice']['rationale'] = ''
    elif which == 'label': entry['declared_source_label'] = '../other'
    elif which == 'duplicate_label': entry['declared_source_label'] = 'A'
    elif which == 'few': rows = rows[:1]
    elif which == 'many': rows = rows * 4
    resign(entry)
    if which == 'pin': entry['return_report_sha256'] = '0' * 64
    with pytest.raises(ValueError):
        compare.project(rows)



def test_same_response_byte_digest_cannot_bind_conflicting_return_report():
    rows = sources()
    rows[-1]['return_report']['dispositions'][0]['untrusted_advice']['rationale'] = 'Different private rationale'
    resign(rows[-1])
    with pytest.raises(ValueError, match='conflicting reconciled reports'):
        compare.project(rows)
