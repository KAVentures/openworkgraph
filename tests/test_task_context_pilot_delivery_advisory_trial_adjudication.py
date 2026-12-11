"""Label-masked review preserves explicit human judgments and all denominators."""
from copy import deepcopy

import pytest
from evals import task_context_pilot_delivery_advisory_trial_adjudication as review
from evals import task_context_pilot_delivery_advisory_trial_matrix as matrix
from test_task_context_pilot_delivery_advisory_trial_matrix import material, p


def packet(case_id):
    return {'format': review.PACKET_FORMATS[0], 'selected_task_count': 2,
            'observations': [{'reference': f't{i:03d}', 'state': 'missing_evidence', 'count': i}
                             for i in range(1, 3)], 'challenge': p(case_id),
            'execution_authorized': False, 'external_distribution_authorized': False}


def returned(case, trial):
    rows = [{'original_task': {'reference': f't{i:03d}', 'task_id': f'private-task-{i}',
                              'task_sha256': p([case['case_id'], i]), 'original_task_row_sha256': p(['row', i])},
             'untrusted_advice': {'reference': f't{i:03d}', 'advice': review.ADVICE[0], 'priority': 'first',
                                  'rationale': 'Inspect the missing evidence', 'uncertainty': 'Only selected data is present'}}
            for i in range(1, 3)]
    value = {'format': review.RETURN, 'scope_sha256': case['scope_sha256'],
             'retained_exchange_sha256': case['retained_exchange_sha256'],
             'packet_bytes_sha256': case['packet_bytes_sha256'], 'response_bytes_sha256': trial['response_bytes_sha256'],
             'selected_task_count': 2, 'dispositions': rows, 'disposition_counts': dict(zip(review.ADVICE, (2, 0, 0))),
             **dict.fromkeys(('semantic_advice_verified', 'provider_identity_verified', 'provider_delivery_verified',
                 'human_review_declared', 'actual_task_execution_verified', 'external_distribution_authorized',
                 'execution_authorized'), False)}
    value[review.RETURN_PIN] = p(value)
    return value


def inputs(ids=('v0001', 'v0003', 'v0006', 'v0008')):
    spec, observations = material()
    packets = {case['case_id']: packet(case['case_id']) for case in spec['cases']}
    for case in spec['cases']:
        case['packet_bytes_sha256'] = p(packets[case['case_id']])
    spec_pin = p(spec)
    report = matrix.project(spec, spec_pin, observations)
    report_pin = report[matrix.PIN]
    selected = review.selection(spec_pin, report_pin, ids, 'a' * 64)
    sources = []
    for name in ids:
        trial = next(row for row in report['trials'] if row['trial_id'] == name)
        case = next(row for row in spec['cases'] if row['case_id'] == trial['case_id'])
        value = returned(case, trial)
        sources.append(review.source(name, packets[case['case_id']], value, value[review.RETURN_PIN]))
    return [spec, spec_pin, report, report_pin, selected, p(selected), sources]


def prepared():
    args = inputs()
    packet, custody = review.prepare(*args)
    value = review.declaration(packet, custody, custody[review.CUSTODY_PIN], 'reviewer')
    return [*args, packet, custody, custody[review.CUSTODY_PIN], value, p(value)]


def complete(row, index=0):
    row.update(state='reviewed', declared_review_date='2027-01-08', private_note='Private review note')
    row['judgments'] = {key: values[index] for key, values in review.DIMENSIONS.items()}


def test_label_masked_packet_and_stable_exact_private_mapping():
    args = inputs()
    packet, custody = review.prepare(*args)
    assert packet['selected_review_unit_count'] == 8
    assert packet['declared_model_labels_omitted']
    assert not packet['reviewer_blinding_independently_verified']
    raw = review.canonical(packet)
    for secret in ('private-task-', 'model-1', 'model-2', 'api.example.com', 'private_shuffle_seed',
                   'v0001', 'trial_id', 'arm_id', 'case_id', 'client_result_sha256'):
        assert secret.encode() not in raw
    assert len({row['review_reference'] for row in custody['mapping']}) == 8
    assert [row['review_reference'] for row in packet['units']] == [f'j{i:04d}' for i in range(1, 9)]
    assert review.prepare(*args) == (packet, custody)
    different = deepcopy(args)
    different[4]['private_shuffle_seed'] = 'b' * 64
    different[5] = p(different[4])
    _, other = review.prepare(*different)
    assert [row['trial_id'] for row in custody['mapping']] != [row['trial_id'] for row in other['mapping']]


def test_declared_judgments_keep_full_planned_and_paired_denominators():
    args = prepared()
    custody, value = args[8], args[-2]
    for mapping, row in zip(custody['mapping'], value['units']):
        if mapping['trial_id'] != 'v0008' or mapping['original_reference'] != 't002':
            complete(row, 0 if mapping['arm_id'] == 'a1' else 1)
    args[-1] = p(value)
    result = review.project(*args)
    assert result['frozen_task_occurrence_count'] == 16
    assert result['overall']['reviewed_unit_count'] == 7
    assert result['overall']['pending_selected_unit_count'] == 1
    assert result['arms'][0]['frozen_task_occurrence_count'] == 8
    assert result['arms'][0]['pinned_completed_task_occurrence_count'] == 6
    assert result['arms'][0]['pinned_task_occurrences_not_selected_for_review'] == 2
    assert result['arms'][0]['task_occurrences_without_pinned_completion'] == 2
    assert result['arms'][0]['declared_judgment_counts']['grounding']['grounded'] == 4
    assert result['arms'][1]['declared_judgment_counts']['uncertainty']['overconfident'] == 3
    pair = result['pairwise'][0]
    assert pair['frozen_paired_task_occurrence_count'] == 8
    assert pair['both_reviewed_task_occurrence_count'] == 3
    assert next(row['count'] for row in pair['declared_paired_judgments']['grounding']
                if row['left'] == 'grounded' and row['right'] == 'unsupported') == 3
    assert b'Private review note' not in review.canonical(result)
    assert not result['semantic_correctness_independently_verified'] and not result['provider_ranking_established']
    assert not result['reviewer_independence_verified'] and not result['execution_authorized']


def test_pending_and_cannot_assess_are_distinct():
    args = prepared()
    value = args[-2]
    complete(value['units'][0], 2)
    args[-1] = p(value)
    result = review.project(*args)
    assert result['overall']['reviewed_unit_count'] == 1
    assert result['overall']['pending_selected_unit_count'] == 7
    assert result['overall']['declared_judgment_counts']['grounding']['cannot_assess'] == 1
    assert result['pairwise'][0]['both_reviewed_task_occurrence_count'] == 0


@pytest.mark.parametrize('which', ['selection_pin', 'spec_pin', 'report_pin', 'missing_trial', 'unpinned_trial', 'duplicate',
    'source_order', 'packet', 'return_pin', 'return_scope', 'return_response', 'return_reference', 'return_authority',
    'return_count', 'budget'])
def test_invalid_original_review_sources_refused(which):
    args = inputs()
    selected, sources = args[4], args[-1]
    first = sources[0]
    returned = first['return_report']
    if which == 'selection_pin': args[5] = '0' * 64
    elif which == 'spec_pin': selected['frozen_specification_sha256'] = '0' * 64
    elif which == 'report_pin': selected['trial_report_sha256'] = '0' * 64
    elif which == 'missing_trial': selected['selected_trial_ids'][0] = 'v9999'
    elif which == 'unpinned_trial': selected['selected_trial_ids'][0] = first['trial_id'] = 'v0007'
    elif which == 'duplicate': selected['selected_trial_ids'][1] = selected['selected_trial_ids'][0]
    elif which == 'source_order': sources[0], sources[1] = sources[1], sources[0]
    elif which == 'packet': first['packet']['execution_authorized'] = True
    elif which == 'return_pin': first['return_report_sha256'] = '0' * 64
    elif which == 'return_scope': returned['scope_sha256'] = '0' * 64
    elif which == 'return_response': returned['response_bytes_sha256'] = '0' * 64
    elif which == 'return_reference': returned['dispositions'][0]['untrusted_advice']['reference'] = 't999'
    elif which == 'return_authority': returned['execution_authorized'] = True
    elif which == 'return_count': returned['disposition_counts'][review.ADVICE[0]] += 1
    elif which == 'budget': selected['max_bytes'] = 4095
    if which != 'selection_pin': args[5] = p(selected)
    if which.startswith('return_') and which != 'return_pin':
        returned[review.RETURN_PIN] = p({key: value for key, value in returned.items() if key != review.RETURN_PIN})
        first['return_report_sha256'] = returned[review.RETURN_PIN]
    with pytest.raises(ValueError):
        review.prepare(*args)


@pytest.mark.parametrize('which', ['packet', 'custody', 'custody_pin', 'reviewer', 'declaration_pin', 'missing_unit',
    'wrong_order', 'wrong_unit_pin', 'pending_note', 'pending_judgment', 'reviewed_without_date', 'invalid_judgment',
    'invalid_date', 'unknown_state', 'extra_field', 'missing_dimension'])
def test_invalid_human_declarations_refused(which):
    args = prepared()
    packet, custody, value = args[7], args[8], args[-2]
    row = value['units'][0]
    if which == 'packet': packet['rubric']['grounding'] = 'Invent evidence'
    elif which == 'custody': custody['mapping'][0]['arm_id'] = 'other'
    elif which == 'custody_pin': args[9] = '0' * 64
    elif which == 'reviewer': value['private_reviewer_label'] = '../reviewer'
    elif which == 'declaration_pin': args[-1] = '0' * 64
    elif which == 'missing_unit': value['units'].pop()
    elif which == 'wrong_order': value['units'][0], value['units'][1] = value['units'][1], value['units'][0]
    elif which == 'wrong_unit_pin': row['review_unit_sha256'] = '0' * 64
    elif which == 'pending_note': row['private_note'] = 'inferred note'
    elif which == 'pending_judgment': row['judgments']['grounding'] = 'grounded'
    elif which == 'reviewed_without_date': complete(row); row['declared_review_date'] = None
    elif which == 'invalid_judgment': complete(row); row['judgments']['grounding'] = 'approved'
    elif which == 'invalid_date': complete(row); row['declared_review_date'] = '2027-02-30'
    elif which == 'unknown_state': row['state'] = 'approved'
    elif which == 'extra_field': row['execution_authorized'] = True
    else: del row['judgments']['grounding']
    if which != 'declaration_pin': args[-1] = p(value)
    with pytest.raises(ValueError):
        review.project(*args)


def test_deterministic_report_no_mutation():
    args = prepared()
    saved = deepcopy(args)
    first = review.project(*args)
    assert first == review.project(*args)
    first['units'][0]['judgments'].clear()
    assert args == saved
