"""Fast isolated structural-comparison tests; real retained-package round trip is separate."""
from copy import deepcopy
from hashlib import sha256
import json

import pytest

from evals import advisory_investigation as cli
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff as handoff
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_analysis as analysis
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_compare as compare
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_compare_operator as op
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_operator as handoffop


def _pin(label):
    return sha256(label.encode('ascii')).hexdigest()


def _seal(value, key):
    value.pop(key, None)
    value[key] = compare.digest(value)
    return value


@pytest.fixture
def context():
    # Minimal independently sealed synthetic context exercises the actual
    # analysis contract without expensive portfolio source reproduction.
    rows = [
        {'job_ordinal': 1, 'reference': 'J01', 'trace_occurrence_count': 2,
         'occurrences': [{'reference': 'J01-O01', 'job_reference': 'J01'},
                         {'reference': 'J01-O02', 'job_reference': 'J01'}]},
        {'job_ordinal': 3, 'reference': 'J03', 'trace_occurrence_count': 1,
         'occurrences': [{'reference': 'J03-O01', 'job_reference': 'J03'}]},
    ]
    value = {
        'format': handoff.FORMAT, 'verification_level': 'retained_artifact_integrity_only',
        'reference_aliases_local_to_this_handoff': True,
        'detail_mode': 'occurrence_detail', 'analysis_task': 'compare_retained_alternatives',
        'original': {'prepared_job_count': 3},
        'selected': {'prepared_job_count': 2}, 'omitted': {'prepared_job_count': 1},
        'jobs': rows, 'summary_reference': 'S',
        'reference_roster': ['S', 'J01', 'J01-O01', 'J01-O02', 'J03', 'J03-O01'],
        **dict.fromkeys(handoff.FALSE_FIELDS, False),
    }
    return _seal(value, handoff.PIN)


def _claim(kind, text, refs):
    return {'kind': kind, 'text': text, 'references': refs}


def _response(context, first, second, cross=()):
    result = analysis.blank(context, context[handoff.PIN])
    for row, (state, claims) in zip(result['jobs'], (first, second)):
        row['assessment'], row['claims'] = state, list(claims)
    result['cross_job_claims'] = list(cross)
    return result


def _entry(context, response, name):
    pin = analysis.digest(response)
    validated = analysis.validate(context, context[handoff.PIN], response, pin)
    return response, pin, validated, validated[analysis.PIN], _pin(name)


@pytest.fixture
def entries(context):
    common = _claim('retained_artifact_observation', 'Exact shared structural claim.', ['J01', 'S'])
    second = _claim('hypothesis', 'First hypothetical explanation.', ['J01-O01'])
    alt = _claim('hypothesis', 'Different hypothetical explanation.', ['J01-O01'])
    question = _claim('evidence_question', 'What else is known?', ['J03'])
    cross = _claim('evidence_question', 'Which evidence would support a comparison?', ['J01', 'J03'])
    a = _response(context, ('analysis_provided', [common, second]),
                  ('insufficient_evidence', [question]), [cross])
    b = _response(context, ('analysis_provided', [deepcopy(common), alt]),
                  ('not_assessed', []))
    c = _response(context, ('insufficient_evidence', [
        _claim('evidence_question', 'What remains missing?', ['J01-O02'])]),
        ('analysis_provided', [_claim('review_proposal', 'Review the retained record.', ['J03-O01'])]))
    return [_entry(context, item, name) for item, name in zip((a, b, c), ('import-a', 'import-b', 'import-c'))]


def test_comparison_counts_exact_matches_without_semantic_inference(context, entries):
    result = compare.project(context, context[handoff.PIN], _pin('handoff-package'), entries)
    assert result['response_count'] == 3
    assert result['response_job_assessment_count'] == 6
    assert result['original_prepared_job_count'] == 3
    assert result['scoped_prepared_job_count'] == 2
    assert result['omitted_prepared_job_count'] == 1
    assert result['total_claim_occurrence_count'] == 8
    assert result['distinct_exact_claim_count'] == 7
    assert result['job_local_claim_occurrence_count'] == 7
    assert result['cross_job_claim_occurrence_count'] == 1
    assert result['job_assessment_relation_counts'][compare.ASSESSMENT_RELATIONS[3]] == 2
    assert result['exact_claim_multi_response_group_count'] == 1
    exact = result['exact_claim_groups'][0]
    assert exact['distinct_response_count'] == 2
    assert exact['claim_references'] == ['R01-J01-C01', 'R02-J01-C01']
    assert not exact['semantic_corroboration_verified']
    patterns = result['reference_pattern_groups']
    hypotheses = next(row for row in patterns if row['claim_kind'] == 'hypothesis')
    assert hypotheses['distinct_exact_claim_count'] == 2
    assert hypotheses['distinct_exact_text_count'] == 2
    assert hypotheses['reference_aliases'] == ['J01-O01']
    assert not hypotheses['semantic_agreement_or_contradiction_determined']
    assert all(result[field] is False for field in compare.FALSE_FIELDS)
    assert sum(result['claim_kind_counts'].values()) == 8
    raw = compare.canonical(result)
    assert b'Exact shared structural claim.' not in raw
    assert b'Different hypothetical explanation.' not in raw
    assert b'What remains missing?' not in raw
    assert all('exact_text_sha256' not in row for row in result['claims'])
    assert [row['job_reference'] for row in result['jobs']] == ['J01', 'J03']
    assert result == compare.project(context, context[handoff.PIN], _pin('handoff-package'), entries)


def test_comparison_distinguishes_reference_order_from_text_identity(context):
    claim = _claim('hypothesis', 'Same text and reference set.', ['J01', 'S'])
    a = _response(context, ('analysis_provided', [claim]), ('not_assessed', []))
    b = deepcopy(a)
    b['jobs'][0]['claims'][0]['references'].reverse()
    result = compare.project(context, context[handoff.PIN], _pin('handoff-package'),
                             [_entry(context, a, 'a'), _entry(context, b, 'b')])
    assert result['exact_claim_groups'] == []
    assert len(result['reference_pattern_groups']) == 1
    group = result['reference_pattern_groups'][0]
    assert group['distinct_exact_text_count'] == 1
    assert group['distinct_exact_claim_count'] == 2
    assert group['reference_aliases'] == ['J01', 'S']
    assert result['jobs'][0]['assessment_relation'] == compare.ASSESSMENT_RELATIONS[2]
    assert result['jobs'][1]['assessment_relation'] == compare.ASSESSMENT_RELATIONS[0]


def test_comparison_all_insufficient_evidence_is_structural_not_consensus(context):
    a = _response(context, ('insufficient_evidence', [_claim('evidence_question', 'Question A?', ['J01'])]),
                  ('not_assessed', []))
    b = _response(context, ('insufficient_evidence', [_claim('evidence_question', 'Question B?', ['J01'])]),
                  ('not_assessed', []))
    result = compare.project(context, context[handoff.PIN], _pin('handoff-package'),
                             [_entry(context, a, 'a'), _entry(context, b, 'b')])
    assert result['jobs'][0]['assessment_relation'] == compare.ASSESSMENT_RELATIONS[1]
    assert result['jobs'][0]['distinct_exact_claim_count'] == 2
    assert result['jobs'][1]['claim_occurrence_count'] == 0
    assert not result['automated_consensus_performed']


@pytest.mark.parametrize('bad', [
    'missing', 'single', 'too_many', 'duplicate_response', 'duplicate_receipt', 'wrong_response_pin',
    'wrong_validation_pin', 'resealed_validation', 'wrong_context_pin', 'wrong_handoff_package_pin',
    'foreign_reference', 'wrong_task', 'authorizing', 'invalid_tuple',
])
def test_comparison_refuses_inexact_response_roster(context, entries, bad):
    items = deepcopy(entries)
    context_pin, handoff_pin = context[handoff.PIN], _pin('handoff-package')
    if bad == 'missing':
        items = []
    elif bad == 'single':
        items = items[:1]
    elif bad == 'too_many':
        items *= 3
    elif bad == 'duplicate_response':
        items[1] = (*items[0][:4], items[1][4])
    elif bad == 'duplicate_receipt':
        items[1] = (*items[1][:4], items[0][4])
    elif bad == 'wrong_response_pin':
        items[0] = (items[0][0], '0' * 64, *items[0][2:])
    elif bad == 'wrong_validation_pin':
        items[0] = (*items[0][:3], '0' * 64, items[0][-1])
    elif bad == 'resealed_validation':
        items[0][2]['total_claim_count'] += 1
        _seal(items[0][2], analysis.PIN)
        items[0] = (*items[0][:3], items[0][2][analysis.PIN], items[0][-1])
    elif bad == 'wrong_context_pin':
        context_pin = '0' * 64
    elif bad == 'wrong_handoff_package_pin':
        handoff_pin = 'invalid'
    elif bad == 'foreign_reference':
        items[0][0]['jobs'][0]['claims'][0]['references'] = ['J02']
        items[0] = (items[0][0], analysis.digest(items[0][0]), *items[0][2:])
    elif bad == 'wrong_task':
        items[0][0]['analysis_task'] = handoff.TASKS[0]
        items[0] = (items[0][0], analysis.digest(items[0][0]), *items[0][2:])
    elif bad == 'authorizing':
        items[0][0]['execution_authorized'] = True
        items[0] = (items[0][0], analysis.digest(items[0][0]), *items[0][2:])
    elif bad == 'invalid_tuple':
        items[0] = items[0][:-1]
    with pytest.raises(ValueError):
        compare.project(context, context_pin, handoff_pin, items)


@pytest.mark.parametrize('family', [
    'responses', 'jobs', 'claims', 'exact_claim_groups', 'reference_pattern_groups',
    'evidence_reference_usage',
])
def test_comparison_pages_preserve_complete_denominators(context, entries, family):
    result = compare.project(context, context[handoff.PIN], _pin('handoff-package'), entries)
    rows = result[family]
    page = compare.page(result, result[compare.PIN], family, 0, 1)
    assert page['original_row_count'] == len(rows)
    assert page['rows'] == rows[:1]
    assert page['response_count'] == 3 and page['total_claim_occurrence_count'] == 8
    assert page['next_offset'] == (1 if len(rows) > 1 else None)
    empty = compare.page(result, result[compare.PIN], family, len(rows), 1)
    assert empty['rows'] == [] and empty['next_offset'] is None
    for offset, limit in ((-1, 1), (len(rows) + 1, 1), (0, 0), (0, 101), (True, 1)):
        with pytest.raises(ValueError):
            compare.page(result, result[compare.PIN], family, offset, limit)


def test_comparison_index_binds_independent_paths_and_receipts(tmp_path):
    a = (tmp_path / 'response-a.json', _pin('a'), tmp_path / 'package-a', _pin('pa'), 100000)
    b = (tmp_path / 'response-b.json', _pin('b'), tmp_path / 'package-b', _pin('pb'), 100000)
    value = op.specification(_pin('handoff'), [a, b])
    parsed, paths = op.validate_specification(value, op.digest(value))
    assert parsed == [a, b] and len(paths) == 4
    for bad in ([a], [a, a], [a, (b[0], a[1], *b[2:])], [a, (*b[:3], a[3], b[4])],
                [a, (a[2] / 'nested.json', *b[1:])], [a, (*b[:2], a[2], *b[3:])],
                [a, (*b[:4], 0)], [a, ('relative.json', *b[1:])]):
        with pytest.raises((ValueError, OSError)):
            op.specification(_pin('handoff'), bad)
    with pytest.raises(ValueError):
        op.validate_specification(value, '0' * 64)
    value['responses'].reverse()
    with pytest.raises(ValueError):
        op.validate_specification(value, op.digest(value))


def test_shared_import_builder_preserves_exact_response_bytes(context, entries):
    response, response_pin, validated, validation_pin, _ = entries[0]
    raw = analysis.canonical(response)
    args = ('ordinary_lineage', _pin('append'), _pin('scope'), _pin('handoff-package'),
            context, raw, response, response_pin, handoffop.MAX_IMPORT_BYTES)
    files, receipt = handoffop._analysis_files(*args)
    assert files[handoffop.RESPONSE] == raw
    assert files[handoffop.VALIDATION] == analysis.canonical(validated)
    assert receipt['analysis_validation_sha256'] == validation_pin
    assert receipt['untrusted_model_response_bytes_sha256'] == response_pin
    assert receipt[handoffop.IMPORT_PIN] == compare.digest(
        {key: value for key, value in receipt.items() if key != handoffop.IMPORT_PIN})
    assert handoffop._analysis_files(*args) == (files, receipt)
    for bad_raw in (raw + b' ', json.dumps(response, indent=2).encode('utf-8')):
        with pytest.raises(ValueError):
            handoffop._analysis_files(*args[:5], bad_raw, *args[6:])
    with pytest.raises(ValueError):
        handoffop._analysis_files(*args[:-1], 1)


def test_comparison_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-compare', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()

@pytest.fixture
def schema_module():
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_schema as schema
    return schema


@pytest.fixture
def jsonschema_validator():
    # The focused draft workflow explicitly installs this standard
    # validator; pure projection tests still run without the test extra.
    return pytest.importorskip('jsonschema').Draft202012Validator


@pytest.mark.parametrize('mode', ['schema_and_compact_context', 'schema_context_and_blank_worksheet'])
def test_structured_request_exact_scope_and_byte_profile(context, schema_module, mode):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_schema_operator as schemaop

    schema = schema_module
    original = b'Fixed original separate-file instructions.'
    value = schema.schema(context, context[handoff.PIN])
    assert value['$schema'] == schema.SCHEMA_VERSION
    assert value['properties']['handoff_sha256'] == {'const': context[handoff.PIN]}
    assert value['properties']['jobs']['minItems'] == 2
    assert value['properties']['jobs']['maxItems'] == 2
    assert value['properties']['jobs']['items'] is False
    assert not value['additionalProperties']
    schema_pin = schema.digest(value)
    request = schema.request(context, context[handoff.PIN], _pin('handoff-package'),
                              value, schema_pin, original, mode, schema.MAX_REQUEST_BYTES)
    assert request['evidence_context'] == context
    assert request['original_handoff_instructions_bytes_sha256'] == sha256(original).hexdigest()
    assert request['local_validation_remains_mandatory']
    assert request['response_schema_is_separate_file']
    assert request['blank_worksheet'] == (
        analysis.blank(context, context[handoff.PIN]) if mode == schema.MODES[1] else None)
    if mode == schema.MODES[0]:
        assert 'no blank worksheet is included' in request['fixed_instructions']
    assert all(request[key] is False for key in schema.FALSE_FIELDS)
    profile = schema.byte_profile(context, value, request, original)
    assert profile['portable_request_bytes'] == len(schema.canonical(request))
    assert profile['response_schema_bytes'] == len(schema.canonical(value))
    assert profile['portable_request_and_separate_schema_bytes'] == (
        profile['portable_request_bytes'] + profile['response_schema_bytes'])
    assert profile['exact_serialized_bytes_not_token_estimate']
    assert profile['provider_transport_and_token_overhead_not_measured']
    assert profile['omitted_prepared_job_count'] == 1
    assert schema.request(context, context[handoff.PIN], _pin('handoff-package'),
                          value, schema_pin, original, mode, len(schema.canonical(request))) == request
    with pytest.raises(ValueError):
        schema.request(context, context[handoff.PIN], _pin('handoff-package'),
                       value, schema_pin, original, mode, len(schema.canonical(request)) - 1)
    files, receipt = schemaop.project(context, context[handoff.PIN], _pin('handoff-package'),
                                      original, mode, schema.MAX_REQUEST_BYTES, schemaop.MAX_PACKAGE_BYTES)
    assert set(files) == set(schemaop.LIMITS)
    assert files[schemaop.SCHEMA] == schema.canonical(value)
    assert files[schemaop.REQUEST] == schema.canonical(request)
    assert json.loads(files[schemaop.PROFILE]) == profile
    assert receipt['response_schema_bytes_sha256'] == schema_pin
    with pytest.raises(ValueError):
        schemaop.project(context, context[handoff.PIN], _pin('handoff-package'),
                         original, mode, schema.MAX_REQUEST_BYTES, 1)


def test_standard_schema_accepts_all_authoritatively_valid_responses(context, entries, schema_module,
                                                               jsonschema_validator):
    schema = schema_module.schema(context, context[handoff.PIN])
    jsonschema_validator.check_schema(schema)
    validator = jsonschema_validator(schema)
    for response, response_pin, *_ in entries:
        validator.validate(response)
        assert analysis.validate(context, context[handoff.PIN], response, response_pin)
    unassessed = _response(context, ('not_assessed', []), ('not_assessed', []))
    validator.validate(unassessed)
    assert analysis.validate(context, context[handoff.PIN], unassessed, analysis.digest(unassessed))


@pytest.mark.parametrize('bad', [
    'missing_job', 'reversed_jobs', 'wrong_handoff', 'wrong_task', 'extra_field', 'unknown_assessment',
    'null_assessment', 'not_assessed_claim', 'insufficient_hypothesis', 'empty_analysis',
    'unknown_kind', 'empty_text', 'long_text', 'unknown_reference', 'duplicate_reference',
    'summary_only_reference', 'foreign_job_reference', 'cross_one_job', 'cross_unassessed',
    'cross_insufficient', 'authorizing', 'unknown_claim_field',
])
def test_standard_schema_refuses_invalid_structural_responses(context, entries, schema_module,
                                                            jsonschema_validator, bad):
    schema = schema_module.schema(context, context[handoff.PIN])
    validator = jsonschema_validator(schema)
    response = deepcopy(entries[0][0])
    first, second = response['jobs']
    claim = first['claims'][0]
    if bad == 'missing_job':
        response['jobs'].pop()
    elif bad == 'reversed_jobs':
        response['jobs'].reverse()
    elif bad == 'wrong_handoff':
        response['handoff_sha256'] = '0' * 64
    elif bad == 'wrong_task':
        response['analysis_task'] = handoff.TASKS[0]
    elif bad == 'extra_field':
        response['command'] = 'untrusted'
    elif bad == 'unknown_assessment':
        first['assessment'] = 'approved'
    elif bad == 'null_assessment':
        first['assessment'] = None
    elif bad == 'not_assessed_claim':
        first['assessment'] = 'not_assessed'
    elif bad == 'insufficient_hypothesis':
        first['assessment'] = 'insufficient_evidence'
    elif bad == 'empty_analysis':
        first['claims'] = []
    elif bad == 'unknown_kind':
        claim['kind'] = 'approved_truth'
    elif bad == 'empty_text':
        claim['text'] = ''
    elif bad == 'long_text':
        claim['text'] = 'x' * 1001
    elif bad == 'unknown_reference':
        claim['references'] = ['J01-O99']
    elif bad == 'duplicate_reference':
        claim['references'] = ['J01', 'J01']
    elif bad == 'summary_only_reference':
        claim['references'] = ['S']
    elif bad == 'foreign_job_reference':
        claim['references'] = ['J01', 'J03']
    elif bad == 'cross_one_job':
        response['cross_job_claims'][0]['references'] = ['J01', 'J01-O01']
    elif bad == 'cross_unassessed':
        second['assessment'], second['claims'] = 'not_assessed', []
    elif bad == 'cross_insufficient':
        response['cross_job_claims'][0]['kind'] = 'hypothesis'
    elif bad == 'authorizing':
        response['execution_authorized'] = True
    elif bad == 'unknown_claim_field':
        claim['execute'] = False
    assert not validator.is_valid(response)
    with pytest.raises(ValueError):
        analysis.validate(context, context[handoff.PIN], response, analysis.digest(response))


def test_standard_schema_is_not_authoritative_text_or_duplicate_claim_validation(
        context, entries, schema_module, jsonschema_validator):
    validator = jsonschema_validator(schema_module.schema(context, context[handoff.PIN]))
    response = deepcopy(entries[0][0])
    response['jobs'][0]['claims'][0]['text'] = 'Unsafe control\ntext'
    # Standard JSON Schema length does not establish text policy.
    assert validator.is_valid(response)
    with pytest.raises(ValueError):
        analysis.validate(context, context[handoff.PIN], response, analysis.digest(response))
    response = deepcopy(entries[0][0])
    response['jobs'][0]['claims'].append(deepcopy(response['jobs'][0]['claims'][0]))
    assert validator.is_valid(response)
    with pytest.raises(ValueError):
        analysis.validate(context, context[handoff.PIN], response, analysis.digest(response))


def test_schema_refuses_modified_schema_even_if_resealed(context, schema_module):
    schema = schema_module
    value = schema.schema(context, context[handoff.PIN])
    value['properties']['execution_authorized'] = {'const': True}
    with pytest.raises(ValueError):
        schema.request(context, context[handoff.PIN], _pin('handoff-package'),
                       value, schema.digest(value), b'Original instructions.', schema.MODES[0],
                       schema.MAX_REQUEST_BYTES)


def test_schema_single_job_forbids_cross_job_claims(context, schema_module, jsonschema_validator):
    context = deepcopy(context)
    context['jobs'] = context['jobs'][:1]
    context['selected']['prepared_job_count'] = 1
    context['omitted']['prepared_job_count'] = 2
    context['reference_roster'] = context['reference_roster'][:4]
    _seal(context, handoff.PIN)
    schema = schema_module.schema(context, context[handoff.PIN])
    validator = jsonschema_validator(schema)
    response = analysis.blank(context, context[handoff.PIN])
    response['jobs'][0]['assessment'] = 'not_assessed'
    validator.validate(response)
    response['cross_job_claims'] = [_claim('evidence_question', 'Compare jobs?', ['J01', 'J01-O01'])]
    assert not validator.is_valid(response)
    with pytest.raises(ValueError):
        analysis.validate(context, context[handoff.PIN], response, analysis.digest(response))


def test_structured_request_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-schema', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


@pytest.fixture
def comparison_review_material(context, entries):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_compare_review as review

    value = compare.project(context, context[handoff.PIN], _pin('handoff-package'), entries)
    pin, package = value[compare.PIN], _pin('comparison-package')
    blank = review.template(value, pin, package)
    return review, value, pin, package, blank, review.digest(blank)


def _review_choices(blank, states):
    return [(row['claim_reference'], row['exact_claim_sha256'], state,
             None if state == 'unreviewed' else 'Private human reason for ' + row['claim_reference'])
            for row, state in zip(blank['claims'], states)]


@pytest.mark.parametrize('state', ['unreviewed', 'rejected_for_followup',
                                   'needs_more_evidence', 'candidate_for_human_followup'])
def test_comparison_review_preserves_all_original_occurrences(comparison_review_material, state):
    review, value, pin, package, blank, template_pin = comparison_review_material
    choices = _review_choices(blank, [state] * len(blank['claims']))
    declaration = review.declaration(value, pin, package, template_pin, choices)
    result = review.project(value, pin, package, template_pin, declaration, review.digest(declaration))
    assert result['original_claim_occurrence_count'] == 8
    assert result['original_response_count'] == 3
    assert result['original_prepared_job_count'] == 3
    assert result['scoped_prepared_job_count'] == 2
    assert result['omitted_prepared_job_count'] == 1
    assert result['disposition_counts'][state] == 8
    assert result['human_disposition_supplied_occurrence_count'] == (0 if state == 'unreviewed' else 8)
    assert result['all_occurrences_have_nonunreviewed_disposition'] is (state != 'unreviewed')
    assert result['unreviewed_occurrence_count'] == (8 if state == 'unreviewed' else 0)
    assert result['cross_job']['original_claim_occurrence_count'] == 1
    assert sum(row['original_claim_occurrence_count'] for row in result['responses']) == 8
    assert sum(row['original_claim_occurrence_count'] for row in result['jobs']) == 7
    assert all(result[field] is False for field in review.FALSE_FIELDS)
    assert b'Private human reason' not in review.canonical(result)
    assert result == review.project(value, pin, package, template_pin, declaration, review.digest(declaration))


def test_comparison_review_exact_claim_matches_do_not_transfer_human_dispositions(comparison_review_material):
    review, value, pin, package, blank, template_pin = comparison_review_material
    group = value['exact_claim_groups'][0]['claim_references']
    states = []
    for row in blank['claims']:
        alias = row['claim_reference']
        states.append(review.STATES[1] if alias == group[0] else
                      review.STATES[3] if alias == group[1] else review.STATES[0])
    choices = _review_choices(blank, states)
    declared = review.declaration(value, pin, package, template_pin, choices)
    result = review.project(value, pin, package, template_pin, declared, review.digest(declared))
    assert result['human_disposition_supplied_occurrence_count'] == 2
    exact = result['exact_claim_group_dispositions'][0]
    assert exact['disposition_relation'] == 'different_explicit_occurrence_dispositions'
    assert exact['disposition_counts'][review.STATES[1]] == 1
    assert exact['disposition_counts'][review.STATES[3]] == 1
    assert exact['group_does_not_transfer_dispositions']
    assert not result['identical_claims_automatically_share_disposition']
    assert not result['majority_disposition_treated_as_approval']


@pytest.mark.parametrize('bad', [
    'missing', 'extra', 'reordered', 'duplicate', 'wrong_alias', 'wrong_digest',
    'invalid_state', 'unreviewed_reason', 'reviewed_null_reason', 'empty_reason',
    'control_reason', 'long_reason', 'wrong_template_pin', 'wrong_comparison_pin',
    'wrong_package_pin',
])
def test_comparison_review_refuses_incomplete_or_detached_choices(comparison_review_material, bad):
    review, value, pin, package, blank, template_pin = comparison_review_material
    choices = [list(row) for row in _review_choices(blank, [review.STATES[2]] * len(blank['claims']))]
    if bad == 'missing':
        choices.pop()
    elif bad == 'extra':
        choices.append(choices[-1])
    elif bad == 'reordered':
        choices.reverse()
    elif bad == 'duplicate':
        choices[1] = choices[0]
    elif bad == 'wrong_alias':
        choices[0][0] = 'R09-J01-C01'
    elif bad == 'wrong_digest':
        choices[0][1] = '0' * 64
    elif bad == 'invalid_state':
        choices[0][2] = 'approved'
    elif bad == 'unreviewed_reason':
        choices[0][2] = 'unreviewed'
    elif bad == 'reviewed_null_reason':
        choices[0][3] = None
    elif bad == 'empty_reason':
        choices[0][3] = ''
    elif bad == 'control_reason':
        choices[0][3] = 'invalid\nreason'
    elif bad == 'long_reason':
        choices[0][3] = 'x' * 1001
    elif bad == 'wrong_template_pin':
        template_pin = '0' * 64
    elif bad == 'wrong_comparison_pin':
        pin = '0' * 64
    elif bad == 'wrong_package_pin':
        package = '0' * 64
    with pytest.raises(ValueError):
        review.declaration(value, pin, package, template_pin, choices)


def test_comparison_review_refuses_resealed_authorizing_declaration(comparison_review_material):
    review, value, pin, package, blank, template_pin = comparison_review_material
    choices = _review_choices(blank, [review.STATES[0]] * len(blank['claims']))
    original = review.declaration(value, pin, package, template_pin, choices)
    for field in ('execution_authorized', 'external_distribution_authorized'):
        altered = deepcopy(original)
        altered[field] = True
        with pytest.raises(ValueError):
            review.project(value, pin, package, template_pin, altered, review.digest(altered))
    with pytest.raises(ValueError):
        review.project(value, pin, package, template_pin, original, '0' * 64)


def test_comparison_review_zero_claim_response_preserves_zero_denominator(context, entries):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_compare_review as review

    unassessed = _response(context, ('not_assessed', []), ('not_assessed', []))
    all_rows = [entries[0], _entry(context, unassessed, 'zero')]
    value = compare.project(context, context[handoff.PIN], _pin('handoff-package'), all_rows)
    pin, package = value[compare.PIN], _pin('comparison-package')
    blank = review.template(value, pin, package)
    choices = _review_choices(blank, [review.STATES[3]] * len(blank['claims']))
    template_pin = review.digest(blank)
    declaration = review.declaration(value, pin, package, template_pin, choices)
    result = review.project(value, pin, package, template_pin, declaration, review.digest(declaration))
    zero = result['responses'][1]
    assert zero['original_claim_occurrence_count'] == 0
    assert zero['zero_original_claim_occurrences']
    assert not zero['all_occurrences_have_nonunreviewed_disposition']
    assert result['zero_claim_responses_not_counted_as_review_completed']


@pytest.mark.parametrize('family', ['responses', 'jobs', 'claims', 'exact_claim_group_dispositions',
                                   'reference_pattern_group_dispositions'])
def test_comparison_review_pages_preserve_complete_denominator(comparison_review_material, family):
    review, value, pin, package, blank, template_pin = comparison_review_material
    choices = _review_choices(blank, [review.STATES[0]] * len(blank['claims']))
    declared = review.declaration(value, pin, package, template_pin, choices)
    result = review.project(value, pin, package, template_pin, declared, review.digest(declared))
    page = review.page(result, result[review.PIN], family, 0, 1)
    assert page['rows'] == result[family][:1]
    assert page['original_claim_occurrence_count'] == 8
    assert page['unreviewed_occurrence_count'] == 8
    assert page['original_response_count'] == 3
    with pytest.raises(ValueError):
        review.page(result, result[review.PIN], family, 0, 101)
    with pytest.raises(ValueError):
        review.page(result, '0' * 64, family, 0, 1)


def test_comparison_review_choices_preserve_exact_independent_template(comparison_review_material):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_compare_review_operator as reviewop

    review, value, pin, package, blank, template_pin = comparison_review_material
    choices = _review_choices(blank, [review.STATES[0]] * len(blank['claims']))
    spec = reviewop.choices_value(template_pin, choices)
    assert reviewop._choices(spec, reviewop.digest(spec), template_pin) == choices
    with pytest.raises(ValueError):
        reviewop._choices(spec, reviewop.digest(spec), '0' * 64)
    with pytest.raises(ValueError):
        reviewop._choices(spec, '0' * 64, template_pin)
    altered = deepcopy(spec)
    altered['claims'][0]['extra'] = True
    with pytest.raises(ValueError):
        reviewop._choices(altered, reviewop.digest(altered), template_pin)


def test_comparison_review_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-compare-review', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


def test_workbench_exact_claim_identity_and_inert_model_text(context, entries):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_compare_workbench_operator as workbench
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_compare_review as review
    import base64

    entries = deepcopy(entries)
    response = deepcopy(entries[0][0])
    response['jobs'][0]['claims'][0]['text'] = '</script><img src=x onerror=alert(1)> & "Å"'
    entries[0] = _entry(context, response, 'changed')
    report = compare.project(context, context[handoff.PIN], _pin('handoff-package'), entries)
    package_pin = _pin('comparison-package')
    data = workbench.data(context, report, report[compare.PIN], package_pin, entries)
    assert data['template'] == review.template(report, report[compare.PIN], package_pin)
    assert data['template_bytes_sha256'] == review.digest(data['template'])
    assert len(data['claims']) == report['total_claim_occurrence_count']
    assert data['claims'][0]['untrusted_model_text'] == response['jobs'][0]['claims'][0]['text']
    assert data['claims'][0]['exact_claim_sha256'] == analysis.digest(response['jobs'][0]['claims'][0])
    script = workbench._script()
    html = workbench._html(data, script)
    assert b'</script><img src=x' not in html
    assert b'<img src=x' not in html
    assert b'\\u003c/script\\u003e' in html
    assert b'connect-src \'none\'' in html
    assert b'form-action \'none\'' in html
    sha = base64.b64encode(sha256(script.encode('utf-8')).digest())
    assert b'sha256-' + sha in html
    payload = html.split(b'<script type="application/json" id="workbench-data">', 1)[1].split(b'</script>', 1)[0]
    assert json.loads(payload) == data
    assert html == workbench._html(data, script)
    assert html.count(b'</script>') == 2
    assert b'localStorage' not in script.encode('utf-8')
    assert b'sessionStorage' not in script.encode('utf-8')


@pytest.mark.parametrize('bad', [
    'wrong_report_pin', 'wrong_package_pin', 'reordered_entries', 'changed_text',
    'resealed_report', 'wrong_context',
])
def test_workbench_refuses_detached_original_comparison(context, entries, bad):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_compare_workbench_operator as workbench

    report = compare.project(context, context[handoff.PIN], _pin('handoff-package'), entries)
    pin, package = report[compare.PIN], _pin('comparison-package')
    entries = deepcopy(entries)
    if bad == 'wrong_report_pin':
        pin = '0' * 64
    elif bad == 'wrong_package_pin':
        package = 'invalid'
    elif bad == 'reordered_entries':
        entries.reverse()
    elif bad == 'changed_text':
        entries[0][0]['jobs'][0]['claims'][0]['text'] = 'Different claim'
    elif bad == 'resealed_report':
        report['claims'][0]['exact_claim_sha256'] = '0' * 64
        _seal(report, compare.PIN)
        pin = report[compare.PIN]
    elif bad == 'wrong_context':
        context = deepcopy(context)
        context['analysis_task'] = handoff.TASKS[0]
        _seal(context, handoff.PIN)
    with pytest.raises(ValueError):
        workbench.data(context, report, pin, package, entries)


def test_workbench_zero_claim_response_preserves_denominator(context, entries):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_compare_workbench_operator as workbench

    empty = _response(context, ('not_assessed', []), ('not_assessed', []))
    rows = [entries[0], _entry(context, empty, 'empty')]
    report = compare.project(context, context[handoff.PIN], _pin('handoff-package'), rows)
    data = workbench.data(context, report, report[compare.PIN], _pin('comparison-package'), rows)
    assert data['original_response_count'] == 2
    assert len(data['claims']) == entries[0][2]['total_claim_count']
    assert all(row['response_reference'] == 'R01' for row in data['claims'])


def test_workbench_repeated_claim_bytes_preserve_distinct_occurrences(context, entries):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_compare_workbench_operator as workbench

    report = compare.project(context, context[handoff.PIN], _pin('handoff-package'), entries)
    data = workbench.data(context, report, report[compare.PIN], _pin('comparison-package'), entries)
    common = [row for row in data['claims'] if row['repeated_claim_occurrence_count'] == 2]
    assert len(common) == 2
    assert common[0]['exact_claim_sha256'] == common[1]['exact_claim_sha256']
    assert common[0]['claim_reference'] != common[1]['claim_reference']
    assert common[0]['untrusted_model_text'] == common[1]['untrusted_model_text']
    assert all(row['disposition'] is None for row in data['template']['claims'])


def test_workbench_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-compare-workbench', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


@pytest.fixture
def followup_material(context, entries, comparison_review_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_followup as followup

    review, comparison, comparison_pin, package, blank, template_pin = comparison_review_material
    states = {
        'R01-J01-C01': review.STATES[1],
        'R01-J01-C02': review.STATES[2],
        'R02-J01-C01': review.STATES[3],
        'R03-J03-C01': review.STATES[2],
    }
    choices = _review_choices(blank, [states.get(row['claim_reference'], review.STATES[0])
                                      for row in blank['claims']])
    declaration = review.declaration(comparison, comparison_pin, package, template_pin, choices)
    summary = review.project(comparison, comparison_pin, package, template_pin, declaration,
                             review.digest(declaration))
    local = (context, context[handoff.PIN], comparison, comparison_pin, summary, summary[review.PIN],
             _pin('review-package'))
    return followup, local


@pytest.mark.parametrize('mode', ['references_only', 'explicit_human_requests'])
@pytest.mark.parametrize('aliases', [
    ['R01-J01-C02'], ['R02-J01-C01'], ['R03-J03-C01'],
    ['R01-J01-C02', 'R02-J01-C01'],
    ['R01-J01-C02', 'R02-J01-C01', 'R03-J03-C01'],
])
def test_followup_worklist_exact_scope_and_denominator(followup_material, mode, aliases):
    followup, local = followup_material
    requests = [(alias, 'Private new human request for ' + alias if mode == followup.MODES[1] else None)
                for alias in aliases]
    scope = followup.scope(*local, mode, requests)
    result = followup.project(*local, scope, followup.digest(scope))
    assert result['original']['claim_occurrence_count'] == 8
    assert result['original']['eligible_followup_occurrence_count'] == 3
    assert result['selected']['claim_occurrence_count'] == len(aliases)
    assert result['omitted']['claim_occurrence_count'] == 8 - len(aliases)
    assert result['omitted']['eligible_followup_occurrence_count'] == 3 - len(aliases)
    assert result['original_prepared_job_count'] == 3
    assert result['previously_scoped_prepared_job_count'] == 2
    assert result['previously_omitted_prepared_job_count'] == 1
    assert [row['original_claim_reference'] for row in result['followup_items']] == aliases
    assert [row['followup_reference'] for row in result['followup_items']] == [
        'F%03d' % i for i in range(1, len(aliases) + 1)]
    assert [row['human_followup_request'] for row in result['followup_items']] == [
        request for _, request in requests]
    assert all(result[field] is False for field in followup.FALSE_FIELDS)
    assert result['human_followup_request_text_included'] is (mode == followup.MODES[1])
    assert result['scope_is_not_distribution_permission']
    for state in followup.review.STATES:
        assert result['selected']['disposition_counts'][state] + result['omitted']['disposition_counts'][state] == (
            result['original']['disposition_counts'][state])
    refs = {ref for row in result['followup_items'] for ref in row['referenced_evidence_aliases']}
    assert set(result['reference_roster']) == refs
    assert result['selected_evidence_reference_count'] == len(refs)
    assert result['selected_evidence_reference_count'] + result['omitted_evidence_reference_count'] == (
        result['original_evidence_reference_count'])
    assert [row['reference'] for row in result['evidence']] == result['reference_roster']
    for row in result['evidence']:
        if row['kind'] == 'job_summary':
            assert 'occurrences' not in row['retained']
            assert 'selected_occurrence_reference' not in row['retained']
    raw = followup.canonical(result)
    assert b'Exact shared structural claim.' not in raw
    assert b'First hypothetical explanation.' not in raw
    assert b'Private human reason' not in raw
    assert result == followup.project(*local, scope, followup.digest(scope))


def test_followup_occurrence_detail_does_not_expand_uncited_job_or_occurrences(followup_material):
    followup, local = followup_material
    scope = followup.scope(*local, followup.MODES[0], [('R01-J01-C02', None)])
    result = followup.project(*local, scope, followup.digest(scope))
    assert result['reference_roster'] == ['J01-O01']
    assert result['evidence'] == [{'reference': 'J01-O01', 'kind': 'occurrence_detail',
                                   'retained': {'reference': 'J01-O01', 'job_reference': 'J01'}}]
    assert b'J01-O02' not in followup.canonical(result)
    assert b'J03-O01' not in followup.canonical(result)


def test_followup_job_reference_does_not_expand_occurrence_detail(followup_material):
    followup, local = followup_material
    scope = followup.scope(*local, followup.MODES[0], [('R02-J01-C01', None)])
    result = followup.project(*local, scope, followup.digest(scope))
    assert result['reference_roster'] == ['S', 'J01']
    assert result['evidence'][0]['kind'] == 'aggregate_summary'
    assert result['evidence'][1]['kind'] == 'job_summary'
    assert 'occurrences' not in result['evidence'][1]['retained']
    assert b'J01-O01' not in followup.canonical(result)


@pytest.mark.parametrize('choices,mode', [
    ([], 'references_only'), ([('R01-J01-C01', None)], 'references_only'),
    ([('R01-X-C01', None)], 'references_only'), ([('R09-J01-C01', None)], 'references_only'),
    ([('R01-J01-C02', None), ('R01-J01-C02', None)], 'references_only'),
    ([('R02-J01-C01', None), ('R01-J01-C02', None)], 'references_only'),
    ([('R01-J01-C02', 'unexpected')], 'references_only'),
    ([('R01-J01-C02', None)], 'explicit_human_requests'),
    ([('R01-J01-C02', '')], 'explicit_human_requests'),
    ([('R01-J01-C02', 'bad\nline')], 'explicit_human_requests'),
    ([('R01-J01-C02', 'x' * 1001)], 'explicit_human_requests'),
    ([('R01-J01-C02', None)], 'automatic'),
])
def test_followup_refuses_implicit_or_ineligible_selection(followup_material, choices, mode):
    followup, local = followup_material
    with pytest.raises(ValueError):
        followup.scope(*local, mode, choices)


@pytest.mark.parametrize('bad', [
    'wrong_scope_pin', 'wrong_row_pin', 'wrong_review_pin', 'wrong_comparison_pin',
    'wrong_package_pin', 'wrong_handoff_pin', 'authorization', 'changed_mode', 'foreign_claim',
])
def test_followup_refuses_resealed_detached_scope(followup_material, bad):
    followup, local = followup_material
    local = list(local)
    scope = followup.scope(*local, followup.MODES[0], [('R01-J01-C02', None)])
    if bad == 'wrong_row_pin':
        scope['claims'][0]['reviewed_claim_row_sha256'] = '0' * 64
    elif bad == 'wrong_review_pin':
        local[5] = '0' * 64
    elif bad == 'wrong_comparison_pin':
        local[3] = '0' * 64
    elif bad == 'wrong_package_pin':
        local[6] = '0' * 64
    elif bad == 'wrong_handoff_pin':
        local[1] = '0' * 64
    elif bad == 'authorization':
        scope['execution_authorized'] = True
    elif bad == 'changed_mode':
        scope['disclosure_mode'] = followup.MODES[1]
    elif bad == 'foreign_claim':
        scope['claims'][0]['claim_reference'] = 'R01-J01-C01'
    pin = '0' * 64 if bad == 'wrong_scope_pin' else followup.digest(scope)
    with pytest.raises(ValueError):
        followup.project(*local, scope, pin)


def test_followup_rejects_resealed_summary_that_changes_occurrence_identity(followup_material):
    followup, local = followup_material
    local = list(deepcopy(local))
    local[4]['claims'][1]['reference_aliases'] = ['J03']
    _seal(local[4], followup.review.PIN)
    local[5] = local[4][followup.review.PIN]
    with pytest.raises(ValueError):
        followup.scope(*local, followup.MODES[0], [('R01-J01-C02', None)])


@pytest.mark.parametrize('family', ['followup_items', 'evidence'])
def test_followup_pages_preserve_original_selected_and_omitted_denominators(followup_material, family):
    followup, local = followup_material
    scope = followup.scope(*local, followup.MODES[0], [('R01-J01-C02', None), ('R02-J01-C01', None)])
    result = followup.project(*local, scope, followup.digest(scope))
    page = followup.page(result, result[followup.PIN], family, 0, 1)
    assert page['rows'] == result[family][:1]
    assert page['original_claim_occurrence_count'] == 8
    assert page['selected_claim_occurrence_count'] == 2
    assert page['omitted_claim_occurrence_count'] == 6
    assert page['next_offset'] == 1
    empty = followup.page(result, result[followup.PIN], family, len(result[family]), 1)
    assert empty['rows'] == [] and empty['next_offset'] is None
    with pytest.raises(ValueError):
        followup.page(result, '0' * 64, family, 0, 1)
    with pytest.raises(ValueError):
        followup.page(result, result[followup.PIN], family, 0, 101)


def test_followup_choices_exact_review_binding_and_new_human_requests(followup_material):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_followup_operator as op

    followup, local = followup_material
    choices = [('R01-J01-C02', 'Inspect independently retained evidence.')]
    value = op.choices_value(local[5], followup.MODES[1], choices)
    assert op._choices(value, op.digest(value), local[5]) == (followup.MODES[1], choices)
    with pytest.raises(ValueError):
        op._choices(value, op.digest(value), '0' * 64)
    with pytest.raises(ValueError):
        op._choices(value, '0' * 64, local[5])
    altered = deepcopy(value)
    altered['claims'][0]['extra'] = True
    with pytest.raises(ValueError):
        op._choices(altered, op.digest(altered), local[5])
    assert b'intentionally includes no new human request text' in op._instructions(followup.MODES[0])
    assert b'newly supplied human request text' in op._instructions(followup.MODES[1])


def test_followup_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-followup', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


@pytest.fixture
def evidence_plan_material(followup_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_followup_analysis as plan

    followup, local = followup_material
    choices = [('R01-J01-C02', None), ('R02-J01-C01', None), ('R03-J03-C01', None)]
    scope = followup.scope(*local, followup.MODES[0], choices)
    worklist = followup.project(*local, scope, followup.digest(scope))
    expected = worklist[followup.PIN]
    value = plan.blank(worklist, expected)
    value['items'][0]['assessment'] = plan.STATES[1]
    value['items'][0]['requests'] = [{
        'request_kind': plan.KINDS[0], 'question': 'Which evidence is missing?',
        'desired_evidence': 'Human clarification of the retained observation.',
        'proposed_access_class': plan.ACCESS_CLASSES[0], 'references': ['J01-O01'],
    }]
    value['items'][1]['assessment'] = plan.STATES[2]
    value['items'][1]['requests'] = [{
        'request_kind': plan.KINDS[1], 'question': 'What source record would help?',
        'desired_evidence': 'An independently retained source record.',
        'proposed_access_class': plan.ACCESS_CLASSES[1], 'references': ['J01', 'S'],
    }]
    value['items'][2]['assessment'] = plan.STATES[0]
    return plan, worklist, expected, value


def test_evidence_plan_explicit_item_assessments_and_text_free_validation(evidence_plan_material):
    plan, worklist, expected, value = evidence_plan_material
    pin = plan.digest(value)
    result = plan.validate(worklist, expected, value, pin)
    assert result['original_reviewed_claim_occurrence_count'] == 8
    assert result['selected_followup_item_count'] == 3
    assert result['omitted_reviewed_claim_occurrence_count'] == 5
    assert result['item_assessment_counts'] == dict.fromkeys(plan.STATES, 1)
    assert result['proposed_request_count'] == 2
    assert result['distinct_exact_request_count'] == 2
    assert result['request_kind_counts'][plan.KINDS[0]] == 1
    assert result['request_kind_counts'][plan.KINDS[1]] == 1
    assert result['proposed_access_class_counts'][plan.ACCESS_CLASSES[0]] == 1
    assert result['proposed_access_class_counts'][plan.ACCESS_CLASSES[1]] == 1
    assert result['available_evidence_alias_count'] == 4
    assert result['referenced_distinct_alias_count'] == 3
    assert result['unused_selected_evidence_alias_count'] == 1
    assert [row['request_reference'] for row in result['requests']] == ['F001-Q01', 'F002-Q01']
    assert all(row['source_retrieval_authorized'] is False for row in result['requests'])
    assert all(result[field] is False for field in plan.FALSE_FIELDS)
    assert result['separate_human_review_and_source_authorization_required']
    raw = plan.canonical(result)
    assert b'Which evidence is missing?' not in raw
    assert b'An independently retained source record.' not in raw
    assert result == plan.validate(worklist, expected, value, pin)


@pytest.mark.parametrize('bad', [
    'blank', 'wrong_worklist', 'wrong_response_pin', 'wrong_format', 'missing_item',
    'extra_item', 'reversed_items', 'duplicate_item', 'unknown_assessment', 'not_assessed_requests',
    'missing_requests', 'too_many_requests', 'unknown_kind', 'unknown_access',
    'clarification_wrong_kind', 'clarification_wrong_access', 'human_kind_wrong_access',
    'empty_question', 'control_question', 'long_desired_evidence', 'empty_desired_evidence',
    'foreign_reference', 'omitted_reference', 'duplicate_reference', 'empty_references',
    'duplicate_request', 'request_extra_field', 'item_extra_field', 'root_extra_field',
    'authorizing', 'untrusted_flag_false',
])
def test_evidence_plan_refuses_invalid_or_out_of_scope_proposal(evidence_plan_material, bad):
    plan, worklist, expected, original = evidence_plan_material
    value = deepcopy(original)
    first, second, third = value['items']
    request = first['requests'][0]
    if bad == 'blank':
        value = plan.blank(worklist, expected)
    elif bad == 'wrong_worklist':
        value['followup_worklist_sha256'] = '0' * 64
    elif bad == 'wrong_format':
        value['format'] = 'invalid'
    elif bad == 'missing_item':
        value['items'].pop()
    elif bad == 'extra_item':
        value['items'].append(deepcopy(third))
    elif bad == 'reversed_items':
        value['items'].reverse()
    elif bad == 'duplicate_item':
        value['items'][1] = deepcopy(first)
    elif bad == 'unknown_assessment':
        first['assessment'] = 'approved'
    elif bad == 'not_assessed_requests':
        first['assessment'] = plan.STATES[0]
    elif bad == 'missing_requests':
        first['requests'] = []
    elif bad == 'too_many_requests':
        first['requests'] = [dict(request, question='Question %d?' % i) for i in range(5)]
    elif bad == 'unknown_kind':
        request['request_kind'] = 'verified_source'
    elif bad == 'unknown_access':
        request['proposed_access_class'] = 'authorized'
    elif bad == 'clarification_wrong_kind':
        request['request_kind'] = plan.KINDS[1]
    elif bad == 'clarification_wrong_access':
        request['proposed_access_class'] = plan.ACCESS_CLASSES[1]
    elif bad == 'human_kind_wrong_access':
        first['assessment'] = plan.STATES[2]
        request['proposed_access_class'] = plan.ACCESS_CLASSES[2]
    elif bad == 'empty_question':
        request['question'] = ''
    elif bad == 'control_question':
        request['question'] = 'Question\nwith control'
    elif bad == 'long_desired_evidence':
        request['desired_evidence'] = 'x' * 1001
    elif bad == 'empty_desired_evidence':
        request['desired_evidence'] = ''
    elif bad == 'foreign_reference':
        request['references'] = ['J01']
    elif bad == 'omitted_reference':
        request['references'] = ['J01-O02']
    elif bad == 'duplicate_reference':
        request['references'] = ['J01-O01', 'J01-O01']
    elif bad == 'empty_references':
        request['references'] = []
    elif bad == 'duplicate_request':
        first['requests'].append(deepcopy(request))
    elif bad == 'request_extra_field':
        request['command'] = 'execute'
    elif bad == 'item_extra_field':
        first['approved'] = True
    elif bad == 'root_extra_field':
        value['source_results'] = []
    elif bad == 'authorizing':
        value['execution_authorized'] = True
    elif bad == 'untrusted_flag_false':
        value['output_is_untrusted_model_evidence_proposal'] = False
    pin = '0' * 64 if bad == 'wrong_response_pin' else plan.digest(value)
    with pytest.raises(ValueError):
        plan.validate(worklist, expected, value, pin)


def test_evidence_plan_schema_uses_exact_item_local_aliases(evidence_plan_material, jsonschema_validator):
    plan, worklist, expected, value = evidence_plan_material
    schema = plan.schema(worklist, expected)
    jsonschema_validator.check_schema(schema)
    validator = jsonschema_validator(schema)
    validator.validate(value)
    assert schema['properties']['followup_worklist_sha256'] == {'const': expected}
    assert schema['properties']['items']['minItems'] == 3
    assert schema['properties']['items']['maxItems'] == 3
    assert schema['properties']['items']['items'] is False
    assert not validator.is_valid(plan.blank(worklist, expected))
    mutations = [
        lambda row: row['items'].pop(),
        lambda row: row['items'].reverse(),
        lambda row: row['items'][0]['requests'][0].update(references=['J01']),
        lambda row: row['items'][0]['requests'][0].update(request_kind=plan.KINDS[1]),
        lambda row: row['items'][0]['requests'][0].update(proposed_access_class=plan.ACCESS_CLASSES[1]),
        lambda row: row['items'][0]['requests'][0].update(references=['J01-O01', 'J01-O01']),
        lambda row: row['items'][0]['requests'][0].update(desired_evidence='x' * 1001),
        lambda row: row['items'][0]['requests'].append(deepcopy(row['items'][0]['requests'][0])),
        lambda row: row['items'][0].update(assessment=plan.STATES[0]),
        lambda row: row['items'][0].update(requests=[]),
        lambda row: row.update(execution_authorized=True),
    ]
    for mutate in mutations:
        changed = deepcopy(value)
        mutate(changed)
        assert not validator.is_valid(changed)
        with pytest.raises(ValueError):
            plan.validate(worklist, expected, changed, plan.digest(changed))
    changed = deepcopy(value)
    changed['items'][0]['requests'][0]['question'] = 'Control\ntext'
    assert validator.is_valid(changed)
    with pytest.raises(ValueError):
        plan.validate(worklist, expected, changed, plan.digest(changed))


def test_evidence_plan_repeated_exact_requests_remain_separate_occurrences(context, comparison_review_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_followup as followup
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_followup_analysis as plan

    review, comparison, comparison_pin, package, blank, template_pin = comparison_review_material
    repeated = comparison['exact_claim_groups'][0]['claim_references']
    choices = _review_choices(blank, [review.STATES[2] if row['claim_reference'] in repeated else review.STATES[0]
                                      for row in blank['claims']])
    declaration = review.declaration(comparison, comparison_pin, package, template_pin, choices)
    summary = review.project(comparison, comparison_pin, package, template_pin, declaration,
                             review.digest(declaration))
    local = (context, context[handoff.PIN], comparison, comparison_pin, summary, summary[review.PIN],
             _pin('review-package'))
    scope = followup.scope(*local, followup.MODES[0], [(alias, None) for alias in repeated])
    worklist = followup.project(*local, scope, followup.digest(scope))
    expected = worklist[followup.PIN]
    response = plan.blank(worklist, expected)
    request = {'request_kind': plan.KINDS[0], 'question': 'Which evidence is missing?',
               'desired_evidence': 'Human clarification.', 'proposed_access_class': plan.ACCESS_CLASSES[0],
               'references': ['J01', 'S']}
    for row in response['items']:
        row['assessment'] = plan.STATES[1]
        row['requests'] = [deepcopy(request)]
    result = plan.validate(worklist, expected, response, plan.digest(response))
    assert result['proposed_request_count'] == 2
    assert result['distinct_exact_request_count'] == 1
    assert result['exact_repeated_request_group_count'] == 1
    assert result['exact_repeated_request_groups'][0]['request_references'] == ['F001-Q01', 'F002-Q01']
    assert not result['exact_repeated_request_groups'][0]['automatic_deduplication_performed']


@pytest.mark.parametrize('family', ['items', 'requests', 'exact_repeated_request_groups'])
def test_evidence_plan_pages_preserve_denominators(evidence_plan_material, family):
    plan, worklist, expected, value = evidence_plan_material
    result = plan.validate(worklist, expected, value, plan.digest(value))
    page = plan.page(result, result[plan.PIN], family, 0, 1)
    assert page['rows'] == result[family][:1]
    assert page['selected_followup_item_count'] == 3
    assert page['omitted_reviewed_claim_occurrence_count'] == 5
    assert page['proposed_request_count'] == 2
    assert page['next_offset'] == (1 if len(result[family]) > 1 else None)
    with pytest.raises(ValueError):
        plan.page(result, result[plan.PIN], family, 0, 101)
    with pytest.raises(ValueError):
        plan.page(result, '0' * 64, family, 0, 1)


def test_evidence_plan_import_preserves_exact_raw_and_canonical_bytes(evidence_plan_material):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_followup_analysis_operator as op

    plan, worklist, expected, value = evidence_plan_material
    raw = json.dumps(value, indent=4, ensure_ascii=False).encode('utf-8')
    pin = sha256(raw).hexdigest()
    schema_pin = plan.digest(plan.schema(worklist, expected))
    worksheet_pin = plan.digest(plan.blank(worklist, expected))
    args = (worklist, expected, _pin('worklist-package'), schema_pin, worksheet_pin, raw, pin, op.MAX_PACKAGE_BYTES)
    files, receipt, validation = op.project(*args)
    assert set(files) == set(op.LIMITS)
    assert files[op.RAW] == raw
    assert files[op.CANONICAL] == plan.canonical(value)
    assert files[op.VALIDATION] == plan.canonical(validation)
    assert receipt['raw_untrusted_model_response_bytes_sha256'] == pin
    assert receipt['canonical_untrusted_model_response_bytes_sha256'] == plan.digest(value)
    assert not receipt['raw_was_already_canonical']
    assert not receipt['original_response_repaired']
    assert all(receipt[field] is False for field in op.FALSE_FIELDS)
    assert op.project(*args) == (files, receipt, validation)
    for index in (2, 3, 4, 6):
        altered = list(args)
        altered[index] = 'invalid' if index == 2 else '0' * 64
        with pytest.raises(ValueError):
            op.project(*altered)
    with pytest.raises(ValueError):
        op.project(*args[:-1], 1)
    malformed = b'```json\\n' + raw + b'\\n```'
    with pytest.raises(ValueError):
        op.project(*args[:5], malformed, sha256(malformed).hexdigest(), args[-1])


def test_evidence_plan_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-followup-analysis', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


@pytest.fixture
def request_review_material(evidence_plan_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_request_review as review

    plan, worklist, expected, response = evidence_plan_material
    response_pin = plan.digest(response)
    validation = plan.validate(worklist, expected, response, response_pin)
    local = (worklist, expected, response, response_pin, validation, validation[plan.PIN], _pin('plan-import'))
    blank = review.template(*local)
    return review, local, blank, review.digest(blank)


def _request_review_choices(blank, states):
    return [(row['request_reference'], row['untrusted_request_sha256'], state,
             None if state == 'unreviewed' else 'Private request review reason ' + row['request_reference'],
             'New human manual request ' + row['request_reference'] if state == 'manual_collection_candidate' else None)
            for row, state in zip(blank['requests'], states)]


@pytest.mark.parametrize('states', [
    ('unreviewed', 'unreviewed'), ('declined', 'defer_pending_authorization'),
    ('manual_collection_candidate', 'manual_collection_candidate'),
    ('manual_collection_candidate', 'unreviewed'),
])
def test_request_review_preserves_complete_proposal_and_item_denominators(request_review_material, states):
    review, local, blank, template_pin = request_review_material
    choices = _request_review_choices(blank, states)
    declared = review.declaration(*local, template_pin=template_pin, choices=choices)
    summary = review.project(*local, template_pin=template_pin, value=declared, value_pin=review.digest(declared))
    assert summary['original_proposed_request_count'] == 2
    assert summary['selected_followup_item_count'] == 3
    assert summary['original_reviewed_claim_occurrence_count'] == 8
    assert summary['omitted_reviewed_claim_occurrence_count'] == 5
    assert summary['manual_collection_candidate_count'] == states.count(review.STATES[3])
    assert summary['unreviewed_request_count'] == states.count(review.STATES[0])
    assert summary['human_disposition_supplied_request_count'] == 2 - states.count(review.STATES[0])
    assert summary['items'][2]['zero_original_proposed_requests']
    assert not summary['items'][2]['all_requests_have_nonunreviewed_disposition']
    assert [row['disposition'] for row in summary['requests']] == list(states)
    assert all(row['source_retrieval_authorized'] is False for row in summary['requests'])
    assert all(summary[field] is False for field in review.FALSE_FIELDS)
    raw = review.canonical(summary)
    for text in (b'Which evidence is missing?', b'Private request review reason', b'New human manual request'):
        assert text not in raw
    assert summary == review.project(*local, template_pin=template_pin, value=declared,
                                     value_pin=review.digest(declared))


@pytest.mark.parametrize('bad', [
    'missing', 'extra', 'reordered', 'duplicate', 'wrong_alias', 'wrong_digest', 'invalid_state',
    'unreviewed_reason', 'unreviewed_request', 'reviewed_no_reason', 'reviewed_no_request',
    'declined_with_request', 'deferred_with_request', 'control_reason', 'empty_request',
    'long_request', 'wrong_template_pin',
])
def test_request_review_rejects_implicit_or_unauthorized_choices(request_review_material, bad):
    review, local, blank, template_pin = request_review_material
    choices = [list(row) for row in _request_review_choices(blank, [review.STATES[3]] * 2)]
    if bad == 'missing':
        choices.pop()
    elif bad == 'extra':
        choices.append(choices[-1])
    elif bad == 'reordered':
        choices.reverse()
    elif bad == 'duplicate':
        choices[1] = choices[0]
    elif bad == 'wrong_alias':
        choices[0][0] = 'F999-Q01'
    elif bad == 'wrong_digest':
        choices[0][1] = '0' * 64
    elif bad == 'invalid_state':
        choices[0][2] = 'authorized'
    elif bad == 'unreviewed_reason':
        choices[0][2], choices[0][4] = review.STATES[0], None
    elif bad == 'unreviewed_request':
        choices[0][2], choices[0][3] = review.STATES[0], None
    elif bad == 'reviewed_no_reason':
        choices[0][3] = None
    elif bad == 'reviewed_no_request':
        choices[0][4] = None
    elif bad == 'declined_with_request':
        choices[0][2] = review.STATES[1]
    elif bad == 'deferred_with_request':
        choices[0][2] = review.STATES[2]
    elif bad == 'control_reason':
        choices[0][3] = 'invalid\nreason'
    elif bad == 'empty_request':
        choices[0][4] = ''
    elif bad == 'long_request':
        choices[0][4] = 'x' * 1001
    elif bad == 'wrong_template_pin':
        template_pin = '0' * 64
    with pytest.raises(ValueError):
        review.declaration(*local, template_pin=template_pin, choices=choices)


def test_request_review_rejects_resealed_authorizing_declaration(request_review_material):
    review, local, blank, template_pin = request_review_material
    declared = review.declaration(*local, template_pin=template_pin,
                                  choices=_request_review_choices(blank, [review.STATES[0]] * 2))
    for field in ('execution_authorized', 'external_distribution_authorized'):
        altered = deepcopy(declared)
        altered[field] = True
        with pytest.raises(ValueError):
            review.project(*local, template_pin=template_pin, value=altered, value_pin=review.digest(altered))
    with pytest.raises(ValueError):
        review.project(*local, template_pin=template_pin, value=declared, value_pin='0' * 64)


def test_request_review_zero_proposals_not_completed_human_review(evidence_plan_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_request_review as review

    plan, worklist, expected, response = evidence_plan_material
    for row in response['items']:
        row['assessment'], row['requests'] = plan.STATES[0], []
    response_pin = plan.digest(response)
    validation = plan.validate(worklist, expected, response, response_pin)
    local = (worklist, expected, response, response_pin, validation, validation[plan.PIN], _pin('empty-import'))
    blank = review.template(*local)
    assert blank['requests'] == []
    template_pin = review.digest(blank)
    declared = review.declaration(*local, template_pin=template_pin, choices=[])
    summary = review.project(*local, template_pin=template_pin, value=declared, value_pin=review.digest(declared))
    assert summary['zero_original_proposed_requests']
    assert not summary['all_requests_have_nonunreviewed_disposition']
    assert summary['human_disposition_supplied_request_count'] == 0


def test_request_review_static_inspection_escapes_original_model_text(evidence_plan_material):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_request_review_operator as op

    plan, worklist, expected, response = evidence_plan_material
    response['items'][0]['requests'][0]['question'] = '</script><img src=x onerror=alert(1)>'
    response_pin = plan.digest(response)
    validation = plan.validate(worklist, expected, response, response_pin)
    local = (worklist, expected, response, response_pin, validation, validation[plan.PIN], _pin('plan-import'))
    raw = op._html(local)
    assert b'<img src=x' not in raw and b'<script' not in raw
    assert b'&lt;img src=x' in raw
    assert b'not authorization' in raw and b'form-action' in raw
    assert raw == op._html(local)


@pytest.fixture
def manual_collection_material(request_review_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_manual_collection as manual

    review, local, blank, template_pin = request_review_material
    declared = review.declaration(*local, template_pin=template_pin,
                                  choices=_request_review_choices(blank, [review.STATES[3]] * 2))
    declared_pin = review.digest(declared)
    summary = review.project(*local, template_pin=template_pin, value=declared, value_pin=declared_pin)
    return manual, (local, template_pin, declared, declared_pin, summary, summary[review.PIN], _pin('review-package'))


@pytest.mark.parametrize('selected', [['F001-Q01'], ['F002-Q01'], ['F001-Q01', 'F002-Q01']])
def test_manual_collection_explicit_selection_and_text_minimization(manual_collection_material, selected):
    manual, values = manual_collection_material
    spec = manual.scope(*values, selected)
    packet = manual.project(*values, spec, manual.digest(spec))
    assert packet['original']['original_proposed_request_count'] == 2
    assert packet['selected']['original_proposed_request_count'] == len(selected)
    assert packet['omitted']['original_proposed_request_count'] == 2 - len(selected)
    assert [row['original_request_reference'] for row in packet['collection_items']] == selected
    assert [row['collection_reference'] for row in packet['collection_items']] == [
        'M%03d' % i for i in range(1, len(selected) + 1)]
    assert all(row['manual_human_supply_only'] for row in packet['collection_items'])
    assert all(row['source_retrieval_authorized'] is False for row in packet['collection_items'])
    assert all(packet[field] is False for field in manual.FALSE_FIELDS)
    raw = manual.canonical(packet)
    assert b'Private request review reason' not in raw
    assert b'Which evidence is missing?' not in raw
    assert b'What source record would help?' not in raw
    assert b'proposed_access_class":' not in raw
    for alias in selected:
        assert ('New human manual request ' + alias).encode() in raw
    assert packet == manual.project(*values, spec, manual.digest(spec))


@pytest.mark.parametrize('bad', [[], ['F999-Q01'], ['F001-Q01', 'F001-Q01'],
                                 ['F002-Q01', 'F001-Q01'], [1], 'F001-Q01'])
def test_manual_scope_rejects_invalid_selection(manual_collection_material, bad):
    manual, values = manual_collection_material
    with pytest.raises(ValueError):
        manual.scope(*values, bad)


def test_manual_scope_refuses_non_candidate_and_resealed_row(manual_collection_material, request_review_material):
    manual, _ = manual_collection_material
    review, local, blank, template_pin = request_review_material
    declared = review.declaration(*local, template_pin=template_pin,
                                  choices=_request_review_choices(blank, [review.STATES[3], review.STATES[2]]))
    pin = review.digest(declared)
    summary = review.project(*local, template_pin=template_pin, value=declared, value_pin=pin)
    args = (local, template_pin, declared, pin, summary, summary[review.PIN], _pin('review-package'))
    with pytest.raises(ValueError):
        manual.scope(*args, ['F002-Q01'])
    spec = manual.scope(*args, ['F001-Q01'])
    for field in ('reviewed_request_row_sha256', 'new_manual_request_sha256'):
        changed = deepcopy(spec)
        changed['selected_requests'][0][field] = '0' * 64
        with pytest.raises(ValueError):
            manual.project(*args, changed, manual.digest(changed))
    changed = deepcopy(spec)
    changed['execution_authorized'] = True
    with pytest.raises(ValueError):
        manual.project(*args, changed, manual.digest(changed))


@pytest.fixture
def manual_return_material(manual_collection_material):
    manual, values = manual_collection_material
    spec = manual.scope(*values, ['F001-Q01', 'F002-Q01'])
    packet = manual.project(*values, spec, manual.digest(spec))
    pin, package_pin = packet[manual.PIN], _pin('collection-package')
    template = manual.return_template(packet, pin, package_pin)
    return manual, (packet, pin, package_pin, manual.digest(template)), template


def _return_choices(template, states, memberships, notes):
    return [(row['collection_reference'], row['collection_item_sha256'], state, note, refs)
            for row, state, refs, note in zip(template['returns'], states, memberships, notes)]


def test_manual_intake_shared_artifact_bytes_and_separate_item_memberships(manual_return_material):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_manual_intake_operator as op

    manual, local, blank = manual_return_material
    raw = [b'opaque private bytes\x00\xff', b'independent retained artifact']
    inventory = [manual.artifact(i, value, manual.ARTIFACT_KINDS[i-1])
                 for i, value in enumerate(raw, 1)]
    choices = _return_choices(blank, [manual.RETURN_STATES[3]] * 2, [[1], [1, 2]],
                              [None, 'Private return note.'])
    declared = manual.return_declaration(*local, inventory, choices)
    summary = manual.intake(*local, declared, manual.digest(declared), raw)
    assert summary['distinct_returned_artifact_count'] == 2
    assert summary['returned_artifact_membership_count'] == 3
    assert summary['shared_artifact_count'] == 1
    assert summary['distinct_returned_artifact_byte_count'] == sum(map(len, raw))
    assert summary['supplied_unverified_item_count'] == 2
    assert summary['artifacts'][0]['retained_item_membership_count'] == 2
    assert summary['returns'][1]['artifact_references'] == ['A001', 'A002']
    assert all(summary[field] is False for field in manual.FALSE_FIELDS)
    assert b'Private return note.' not in manual.canonical(summary)
    assert b'opaque private bytes' not in manual.canonical(summary)
    files, limits, receipt, retained = op.project(local, declared, manual.digest(declared), raw,
                                                   _pin('local-index'), op.MAX_PACKAGE_BYTES)
    assert retained == summary and set(files) == set(limits)
    assert files[op._name(1)] == raw[0] and files[op._name(2)] == raw[1]
    assert receipt['returned_artifact_bytes_integrity_verified']
    assert not receipt['returned_artifacts_source_authenticated']
    assert files[op.DECLARATION] == manual.canonical(declared)
    assert files[op.REPORT] == manual.canonical(summary)
    with pytest.raises(ValueError):
        op.project(local, declared, manual.digest(declared), raw, _pin('local-index'), 1)


@pytest.mark.parametrize('states,notes', [
    (['not_supplied', 'not_supplied'], [None, None]),
    (['unavailable', 'declined'], ['Not currently available.', 'Collection declined.']),
    (['not_supplied', 'unavailable'], [None, 'Not currently available.']),
])
def test_manual_intake_zero_artifacts_preserves_explicit_absence(manual_return_material, states, notes):
    manual, local, blank = manual_return_material
    choices = _return_choices(blank, states, [[], []], notes)
    declared = manual.return_declaration(*local, [], choices)
    summary = manual.intake(*local, declared, manual.digest(declared), [])
    assert summary['distinct_returned_artifact_count'] == 0
    assert summary['supplied_unverified_item_count'] == 0
    assert summary['item_without_supplied_artifact_count'] == 2
    assert summary['zero_supplied_artifacts_does_not_establish_completed_collection']
    assert [row['state'] for row in summary['returns']] == states


@pytest.mark.parametrize('bad', [
    'missing', 'extra', 'reversed', 'wrong_alias', 'wrong_item_pin', 'unknown_state', 'missing_artifacts',
    'foreign_artifact', 'duplicate_membership', 'unsorted_membership', 'bool_membership',
    'not_supplied_with_artifacts', 'not_supplied_with_note', 'declined_with_artifacts',
    'unavailable_without_note', 'unassociated_artifact', 'duplicate_artifact', 'wrong_artifact_ordinal',
    'invalid_artifact_kind', 'wrong_artifact_size', 'wrong_template_pin', 'invalid_note',
])
def test_manual_return_declaration_rejects_incomplete_or_inexact_population(manual_return_material, bad):
    manual, local, blank = manual_return_material
    local = list(local)
    inventory = [manual.artifact(1, b'first', manual.ARTIFACT_KINDS[0]),
                 manual.artifact(2, b'second', manual.ARTIFACT_KINDS[1])]
    choices = [list(row) for row in _return_choices(
        blank, [manual.RETURN_STATES[3]] * 2, [[1], [2]], [None, None])]
    if bad == 'missing':
        choices.pop()
    elif bad == 'extra':
        choices.append(choices[0])
    elif bad == 'reversed':
        choices.reverse()
    elif bad == 'wrong_alias':
        choices[0][0] = 'M999'
    elif bad == 'wrong_item_pin':
        choices[0][1] = '0' * 64
    elif bad == 'unknown_state':
        choices[0][2] = 'verified'
    elif bad == 'missing_artifacts':
        choices[0][4] = []
    elif bad == 'foreign_artifact':
        choices[0][4] = [3]
    elif bad == 'duplicate_membership':
        choices[0][4] = [1, 1]
    elif bad == 'unsorted_membership':
        choices[0][4] = [2, 1]
    elif bad == 'bool_membership':
        choices[0][4] = [True]
    elif bad == 'not_supplied_with_artifacts':
        choices[0][2] = manual.RETURN_STATES[0]
    elif bad == 'not_supplied_with_note':
        choices[0][2], choices[0][3], choices[0][4] = manual.RETURN_STATES[0], 'Note', []
    elif bad == 'declined_with_artifacts':
        choices[0][2], choices[0][3] = manual.RETURN_STATES[1], 'Declined'
    elif bad == 'unavailable_without_note':
        choices[0][2], choices[0][4] = manual.RETURN_STATES[2], []
    elif bad == 'unassociated_artifact':
        choices[1][4] = [1]
    elif bad == 'duplicate_artifact':
        inventory[1]['bytes_sha256'] = inventory[0]['bytes_sha256']
    elif bad == 'wrong_artifact_ordinal':
        inventory[1]['artifact_ordinal'] = 1
    elif bad == 'invalid_artifact_kind':
        inventory[1]['declared_artifact_kind'] = 'authenticated_source'
    elif bad == 'wrong_artifact_size':
        inventory[1]['byte_count'] = 0
    elif bad == 'wrong_template_pin':
        local[3] = '0' * 64
    elif bad == 'invalid_note':
        choices[0][3] = 'bad\nline'
    with pytest.raises(ValueError):
        manual.return_declaration(*local, inventory, choices)


def test_manual_intake_refuses_wrong_artifact_bytes_and_resealed_authorization(manual_return_material):
    manual, local, blank = manual_return_material
    raw = [b'first', b'second']
    inventory = [manual.artifact(i, value, manual.ARTIFACT_KINDS[0]) for i, value in enumerate(raw, 1)]
    choices = _return_choices(blank, [manual.RETURN_STATES[3]] * 2, [[1], [2]], [None, None])
    declared = manual.return_declaration(*local, inventory, choices)
    for altered in ([b'other', raw[1]], raw[::-1], raw[:1], [b'', raw[1]], [raw[0], raw[1], b'extra']):
        with pytest.raises(ValueError):
            manual.intake(*local, declared, manual.digest(declared), altered)
    changed = deepcopy(declared)
    changed['execution_authorized'] = True
    with pytest.raises(ValueError):
        manual.intake(*local, changed, manual.digest(changed), raw)


def test_manual_artifact_index_private_exact_bytes_and_no_path_aliases(tmp_path):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_manual_intake_operator as op

    manual = op.collection
    tmp_path.chmod(0o700)
    path = tmp_path / 'opaque.bin'
    raw = b'opaque\x00\xff'
    path.write_bytes(raw)
    path.chmod(0o600)
    entry = (path, sha256(raw).hexdigest(), len(raw), manual.ARTIFACT_KINDS[0])
    index = op.artifact_index(_pin('collection'), [entry])
    descriptors, paths = op.validate_index(index, op.digest(index), _pin('collection'))
    assert paths == [path]
    assert descriptors == [manual.artifact(1, raw, manual.ARTIFACT_KINDS[0])]
    assert op._read_artifacts(descriptors, paths) == [raw]
    with pytest.raises(ValueError):
        op.validate_index(index, op.digest(index), _pin('foreign'))
    with pytest.raises(ValueError):
        op.artifact_index(_pin('collection'), [entry, entry])
    path.write_bytes(b'changed')
    with pytest.raises((ValueError, OSError)):
        op._read_artifacts(descriptors, paths)
    path.write_bytes(raw)
    path.chmod(0o644)
    import os
    if os.name == 'posix':
        with pytest.raises(ValueError):
            op._read_artifacts(descriptors, paths)
    path.chmod(0o600)
    link = tmp_path / 'alias.bin'
    link.symlink_to(path)
    with pytest.raises(ValueError):
        op.artifact_index(_pin('collection'), [(link, *entry[1:])])


@pytest.mark.parametrize('route', ["customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-request-review","customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-manual-collection","customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-manual-intake"])
def test_manual_collection_dispatcher_help(capsys, route):
    with pytest.raises(SystemExit) as exc:
        cli.main([route, '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


@pytest.fixture
def returned_evidence_material(manual_return_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_manual_evidence_handoff as handoff

    manual, local, blank = manual_return_material
    raw = ['Alpha Å 🧪\nBeta retained evidence\nPrivate omitted tail'.encode('utf-8'),
           b'opaque binary\x00\xff not safe to decode']
    inventory = [manual.artifact(i, value, manual.ARTIFACT_KINDS[i-1])
                 for i, value in enumerate(raw, 1)]
    choices = _return_choices(blank, [manual.RETURN_STATES[3]] * 2,
                              [[1], [1, 2]], ['Private return note.', None])
    declared = manual.return_declaration(*local, inventory, choices)
    summary = manual.intake(*local, declared, manual.digest(declared), raw)
    return handoff, (summary, summary[manual.RETURN_PIN], raw, _pin('intake-package'))


def test_returned_evidence_metadata_only_minimizes_membership_and_content(returned_evidence_material):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_manual_evidence_handoff_operator as op

    handoff, local = returned_evidence_material
    choices = [('A001', ['M002'], None, None)]
    spec = handoff.scope(*local, handoff.MODES[0], choices)
    result = handoff.project(*local, spec, handoff.digest(spec))
    assert result['original_distinct_returned_artifact_count'] == 2
    assert result['selected_distinct_artifact_count'] == 1
    assert result['omitted_distinct_artifact_count'] == 1
    assert result['original_returned_artifact_membership_count'] == 3
    assert result['selected_distinct_membership_count'] == 1
    assert result['omitted_distinct_membership_count'] == 2
    assert result['selected_collection_item_count'] == 1
    assert result['omitted_supplied_collection_item_count'] == 1
    assert result['selected_excerpt_byte_count'] == 0
    assert result['unselected_artifact_byte_count'] == sum(map(len, local[2]))
    assert result['evidence'][0]['selected_collection_references'] == ['M002']
    assert result['evidence'][0]['untrusted_exact_excerpt_text'] is None
    assert not result['selected_excerpt_text_included']
    assert all(result[field] is False for field in handoff.FALSE_FIELDS)
    raw = handoff.canonical(result)
    for text in (b'Alpha', b'Private omitted tail', b'Private return note.', b'opaque binary'):
        assert text not in raw
    assert local[0]['artifacts'][0]['bytes_sha256'].encode() not in raw
    files, receipt, retained = op.project(local, spec, handoff.digest(spec), op.MAX_PACKAGE_BYTES)
    assert retained == result and set(files) == set(op.LIMITS)
    assert files[op.CONTEXT] == raw
    assert not receipt['distribution_permission_granted']
    assert not receipt['selected_excerpt_text_included']
    assert b'Metadata-only mode' in files[op.INSTRUCTIONS]
    with pytest.raises(ValueError):
        op.project(local, spec, handoff.digest(spec), 1)


def test_returned_evidence_exact_utf8_ranges_shared_memberships_and_byte_denominators(returned_evidence_material):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_manual_evidence_handoff_operator as op

    handoff, local = returned_evidence_material
    first = 'Alpha Å 🧪\n'.encode('utf-8')
    second = b'Beta retained evidence'
    choices = [('A001', ['M001', 'M002'], 0, len(first)),
               ('A001', ['M001'], len(first), len(first) + len(second))]
    spec = handoff.scope(*local, handoff.MODES[1], choices)
    result = handoff.project(*local, spec, handoff.digest(spec))
    assert result['selected_range_count'] == 2
    assert result['selected_distinct_artifact_count'] == 1
    assert result['selected_distinct_membership_count'] == 2
    assert result['omitted_distinct_membership_count'] == 1
    assert result['selected_collection_item_count'] == 2
    assert result['selected_excerpt_byte_count'] == len(first) + len(second)
    assert result['unselected_artifact_byte_count'] == sum(map(len, local[2])) - len(first) - len(second)
    assert [row['evidence_reference'] for row in result['evidence']] == ['E001', 'E002']
    for row, expected in zip(result['evidence'], [first, second]):
        assert row['untrusted_exact_excerpt_text'].encode('utf-8') == expected
        assert row['selected_excerpt_bytes_sha256'] == sha256(expected).hexdigest()
    assert b'Private omitted tail' not in handoff.canonical(result)
    assert b'Private return note.' not in handoff.canonical(result)
    assert not result['automatic_redaction_performed']
    assert not result['selected_text_privacy_verified']
    assert not result['selected_text_source_authentication_verified']
    page = handoff.page(result, result[handoff.PIN], 0, 1)
    assert page['next_offset'] == 1
    assert 'untrusted_exact_excerpt_text' not in page['rows'][0]
    assert b'Alpha' not in handoff.canonical(page)
    assert page['selected_excerpt_byte_count'] == result['selected_excerpt_byte_count']
    files, receipt, _ = op.project(local, spec, handoff.digest(spec), op.MAX_PACKAGE_BYTES)
    assert b'not whole documents or' in files[op.INSTRUCTIONS]
    assert receipt['selected_excerpt_text_included']
    assert receipt['no_original_artifact_file_copied']
    assert receipt['local_export_only']


@pytest.mark.parametrize('bad', [
    'missing', 'unknown_artifact', 'unlinked_membership', 'duplicate_membership',
    'unsorted_memberships', 'empty_membership', 'metadata_range', 'excerpt_null',
    'negative_start', 'empty_range', 'end_outside', 'bool_range', 'split_utf8',
    'binary_control', 'overlap', 'repeat', 'reversed_ranges', 'reversed_artifacts',
    'invalid_mode',
])
def test_returned_evidence_scope_rejects_implicit_or_invalid_selection(returned_evidence_material, bad):
    handoff, local = returned_evidence_material
    mode = handoff.MODES[1]
    choices = [('A001', ['M001'], 0, 5)]
    if bad == 'missing':
        choices = []
    elif bad == 'unknown_artifact':
        choices = [('A999', ['M001'], 0, 1)]
    elif bad == 'unlinked_membership':
        choices = [('A002', ['M001'], 0, 1)]
    elif bad == 'duplicate_membership':
        choices = [('A001', ['M001', 'M001'], 0, 1)]
    elif bad == 'unsorted_memberships':
        choices = [('A001', ['M002', 'M001'], 0, 1)]
    elif bad == 'empty_membership':
        choices = [('A001', [], 0, 1)]
    elif bad == 'metadata_range':
        mode = handoff.MODES[0]
    elif bad == 'excerpt_null':
        choices = [('A001', ['M001'], None, None)]
    elif bad == 'negative_start':
        choices = [('A001', ['M001'], -1, 1)]
    elif bad == 'empty_range':
        choices = [('A001', ['M001'], 1, 1)]
    elif bad == 'end_outside':
        choices = [('A001', ['M001'], 0, len(local[2][0]) + 1)]
    elif bad == 'bool_range':
        choices = [('A001', ['M001'], False, 1)]
    elif bad == 'split_utf8':
        choices = [('A001', ['M001'], 0, len(b'Alpha ') + 1)]
    elif bad == 'binary_control':
        choices = [('A002', ['M002'], 0, len(b'opaque binary\x00'))]
    elif bad == 'overlap':
        choices.append(('A001', ['M002'], 4, 5))
    elif bad == 'repeat':
        choices.append(choices[0])
    elif bad == 'reversed_ranges':
        choices = [('A001', ['M001'], 1, 5), ('A001', ['M001'], 0, 1)]
    elif bad == 'reversed_artifacts':
        mode = handoff.MODES[0]
        choices = [('A002', ['M002'], None, None), ('A001', ['M001'], None, None)]
    elif bad == 'invalid_mode':
        mode = 'whole_artifact_automatic'
    with pytest.raises(ValueError):
        handoff.scope(*local, mode, choices)


@pytest.mark.parametrize('field', [
    'original_artifact_row_sha256', 'original_artifact_bytes_sha256',
    'original_return_row_sha256s', 'exact_excerpt_bytes_sha256',
])
def test_returned_evidence_refuses_resealed_detached_scope(returned_evidence_material, field):
    handoff, local = returned_evidence_material
    spec = handoff.scope(*local, handoff.MODES[1], [('A001', ['M001'], 0, 5)])
    spec['selected_ranges'][0][field] = ['0' * 64] if field.endswith('sha256s') else '0' * 64
    with pytest.raises(ValueError):
        handoff.project(*local, spec, handoff.digest(spec))


def test_returned_evidence_refuses_modified_bytes_and_unauthorized_summary(returned_evidence_material):
    handoff, local = returned_evidence_material
    spec = handoff.scope(*local, handoff.MODES[1], [('A001', ['M001'], 0, 5)])
    for raw in ([b'changed', local[2][1]], local[2][::-1], local[2][:1]):
        with pytest.raises(ValueError):
            handoff.project(*local[:2], raw, local[3], spec, handoff.digest(spec))
    with pytest.raises(ValueError):
        handoff.project(*local, spec, '0' * 64)
    changed = deepcopy(spec)
    changed['execution_authorized'] = True
    with pytest.raises(ValueError):
        handoff.project(*local, changed, handoff.digest(changed))


def test_returned_evidence_excerpt_policy_exact_byte_bounds(returned_evidence_material):
    handoff, _ = returned_evidence_material
    raw = b'x' * (handoff.MAX_RANGE_BYTES + 1)
    text, excerpt = handoff._excerpt(raw, 0, handoff.MAX_RANGE_BYTES)
    assert excerpt == raw[:-1] and text.encode() == excerpt
    with pytest.raises(ValueError):
        handoff._excerpt(raw, 0, len(raw))
    for value in (b'   ', b'\x00', b'\xff', '\u202eabc'.encode('utf-8')):
        with pytest.raises(ValueError):
            handoff._excerpt(value, 0, len(value))
    value = 'Å 🧪\r\n\tBeta'.encode('utf-8')
    assert handoff._excerpt(value, 0, len(value))[1] == value


def test_returned_evidence_choices_bind_exact_intake_and_scope(returned_evidence_material):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_manual_evidence_handoff_operator as op

    handoff, local = returned_evidence_material
    choices = [('A001', ['M001'], 0, 5)]
    value = op.choices_value(local[3], handoff.MODES[1], choices)
    assert op._choices(value, op.digest(value), local[3]) == (handoff.MODES[1], choices)
    for pin in ('0' * 64, 'invalid'):
        with pytest.raises(ValueError):
            op._choices(value, op.digest(value), pin)
    changed = deepcopy(value)
    changed['selected_ranges'][0]['extra'] = True
    with pytest.raises(ValueError):
        op._choices(changed, op.digest(changed), local[3])


def test_returned_evidence_handoff_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-manual-evidence-handoff', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


@pytest.fixture
def returned_question_material(returned_evidence_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_questions as questions

    handoff, local = returned_evidence_material
    first = 'Alpha Å 🧪\n'.encode('utf-8')
    second = b'Beta retained evidence'
    spec = handoff.scope(*local, handoff.MODES[1], [
        ('A001', ['M001', 'M002'], 0, len(first)),
        ('A001', ['M001'], len(first), len(first) + len(second))])
    value = handoff.project(*local, spec, handoff.digest(spec))
    return questions, (value, value[handoff.PIN], _pin('evidence-handoff-package'))


@pytest.mark.parametrize('choices,expected_rows,expected_memberships', [
    ([('M001', 'What does the excerpt show?', ['E001'])], ['E001'], 1),
    ([('M002', 'What remains unknown?', ['E001'])], ['E001'], 1),
    ([('M001', 'What is recorded?', ['E001', 'E002']),
      ('M002', 'What is missing?', ['E001'])], ['E001', 'E002'], 2),
    ([('M001', 'What is recorded?', ['E002']),
      ('M002', 'What is missing?', ['E001'])], ['E001', 'E002'], 2),
])
def test_returned_questions_explicit_scope_preserves_exact_membership_denominators(
        returned_question_material, choices, expected_rows, expected_memberships):
    questions, local = returned_question_material
    scope = questions.scope(*local, choices)
    result = questions.project(*local, scope, questions.digest(scope))
    assert result['question_count'] == len(choices)
    assert result['handoff_collection_item_count'] == 2
    assert result['handoff_collection_items_without_question_count'] == 2-len(choices)
    assert result['handoff_evidence_reference_count'] == 2
    assert result['selected_evidence_reference_count'] == len(expected_rows)
    assert result['omitted_handoff_evidence_reference_count'] == 2-len(expected_rows)
    assert result['selected_distinct_membership_count'] == expected_memberships
    assert result['handoff_distinct_membership_count'] == 2
    assert result['omitted_handoff_membership_count'] == 2-expected_memberships
    assert [row['evidence_reference'] for row in result['evidence']] == expected_rows
    for row in result['evidence']:
        assert row['selected_collection_references'] == [
            item for item, _, refs in choices if row['evidence_reference'] in refs]
    assert [row['human_question'] for row in result['questions']] == [choice[1] for choice in choices]
    assert result['question_evidence_membership_count'] == sum(len(choice[2]) for choice in choices)
    assert result['selected_excerpt_byte_count'] + result['omitted_handoff_excerpt_byte_count'] == (
        result['handoff_excerpt_byte_count'])
    assert all(result[field] is False for field in questions.FALSE_FIELDS)
    assert result['explicit_scope_is_not_distribution_permission']
    assert b'Private omitted tail' not in questions.canonical(result)
    assert b'Private return note.' not in questions.canonical(result)
    if 'E002' not in expected_rows:
        assert b'Beta retained evidence' not in questions.canonical(result)
    assert result == questions.project(*local, scope, questions.digest(scope))


@pytest.mark.parametrize('choices', [
    [], [('M999', 'Unknown item?', ['E001'])], [('M002', 'Wrong membership?', ['E002'])],
    [('M001', 'Unknown evidence?', ['E999'])], [('M001', 'Empty evidence?', [])],
    [('M001', 'Duplicate evidence?', ['E001', 'E001'])],
    [('M001', 'Wrong order?', ['E002', 'E001'])],
    [('M002', 'Second first?', ['E001']), ('M001', 'First second?', ['E001'])],
    [('M001', 'First?', ['E001']), ('M001', 'Duplicate?', ['E002'])],
    [('M001', '', ['E001'])], [('M001', 'bad\nline', ['E001'])],
    [('M001', 'x'*1001, ['E001'])], [('M001', None, ['E001'])],
])
def test_returned_questions_reject_invalid_or_implicit_question_choices(returned_question_material, choices):
    questions, local = returned_question_material
    with pytest.raises(ValueError):
        questions.scope(*local, choices)


def test_returned_questions_reject_detached_scope_and_changed_excerpt(returned_question_material):
    questions, local = returned_question_material
    spec = questions.scope(*local, [('M001', 'What is present?', ['E001'])])
    for field in ('execution_authorized', 'original_evidence_handoff_package_sha256'):
        changed = deepcopy(spec)
        changed[field] = True if field == 'execution_authorized' else '0'*64
        with pytest.raises(ValueError):
            questions.project(*local, changed, questions.digest(changed))
    changed = deepcopy(spec)
    changed['questions'][0]['original_evidence_row_sha256s'] = ['0'*64]
    with pytest.raises(ValueError):
        questions.project(*local, changed, questions.digest(changed))
    altered = deepcopy(local[0])
    altered['evidence'][0]['untrusted_exact_excerpt_text'] = 'Changed text'
    _seal(altered, questions.handoff.PIN)
    with pytest.raises(ValueError):
        questions.scope(altered, altered[questions.handoff.PIN], local[2],
                        [('M001', 'What is present?', ['E001'])])
    with pytest.raises(ValueError):
        questions.project(*local, spec, '0'*64)


def test_returned_question_roster_has_no_excerpt_or_private_text(returned_question_material):
    questions, local = returned_question_material
    roster = questions.roster(*local[:2])
    assert roster['collection_items'] == [
        {'collection_reference': 'M001', 'evidence_references': ['E001', 'E002']},
        {'collection_reference': 'M002', 'evidence_references': ['E001']}]
    assert roster['available_evidence_reference_count'] == 2
    assert b'Alpha' not in questions.canonical(roster)
    assert b'Beta retained evidence' not in questions.canonical(roster)
    assert not roster['execution_authorized']


@pytest.fixture
def returned_analysis_material(returned_question_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_analysis as analysis

    questions, local = returned_question_material
    spec = questions.scope(*local, [('M001', 'What is recorded?', ['E001', 'E002']),
                                     ('M002', 'What is missing?', ['E001'])])
    value = questions.project(*local, spec, questions.digest(spec))
    pin = value[questions.PIN]
    response = analysis.blank(value, pin)
    response['questions'][0]['assessment'] = analysis.STATES[2]
    response['questions'][0]['claims'] = [
        {'kind': analysis.KINDS[2], 'text': 'Candidate interpretation, not verified.',
         'evidence_references': ['E001', 'E002'], 'quotes': [
             {'evidence_reference': 'E001', 'start_byte': 6,
              'end_byte_exclusive': 8, 'quote': 'Å'},
             {'evidence_reference': 'E002', 'start_byte': 0,
              'end_byte_exclusive': 4, 'quote': 'Beta'}]},
        {'kind': analysis.KINDS[0], 'text': 'Source authentication remains unknown.',
         'evidence_references': ['E001'], 'quotes': []},
    ]
    response['questions'][1]['assessment'] = analysis.STATES[1]
    response['questions'][1]['claims'] = [
        {'kind': analysis.KINDS[1], 'text': 'What independently retained record is available?',
         'evidence_references': ['E001'], 'quotes': []}]
    return analysis, value, pin, response


def test_returned_analysis_exact_quote_bytes_not_entailment(returned_analysis_material):
    analysis, value, pin, response = returned_analysis_material
    result = analysis.validate(value, pin, response, analysis.digest(response))
    assert result['selected_human_question_count'] == 2
    assert result['untrusted_claim_count'] == 3
    assert result['question_assessment_counts'] == dict(zip(analysis.STATES, (0, 1, 1)))
    assert result['exact_quote_occurrence_count'] == 2
    assert result['exact_quote_byte_membership_count'] == 6
    assert result['referenced_distinct_evidence_count'] == 2
    assert result['unused_selected_evidence_reference_count'] == 0
    quotes = result['claims'][0]['quotes']
    assert quotes[0]['quote_bytes_sha256'] == sha256('Å'.encode()).hexdigest()
    assert quotes[1]['quote_bytes_sha256'] == sha256(b'Beta').hexdigest()
    assert all(row['quote_bytes_match_retained_excerpt'] and not row['semantic_entailment_verified']
               for row in quotes)
    assert all(result[field] is False for field in analysis.FALSE_FIELDS)
    raw = analysis.canonical(result)
    for text in (b'What is recorded?', b'Candidate interpretation, not verified.',
                 b'Source authentication remains unknown.', b'Beta'):
        assert text not in raw
    assert result == analysis.validate(value, pin, response, analysis.digest(response))


@pytest.mark.parametrize('bad', [
    'blank', 'wrong_context', 'wrong_response_pin', 'missing_item', 'extra_item', 'reversed_items',
    'invalid_state', 'not_assessed_claims', 'empty_assessment', 'too_many_claims', 'missing_candidate',
    'insufficient_candidate', 'invalid_kind', 'empty_text', 'long_text', 'control_text',
    'missing_refs', 'foreign_ref', 'duplicate_ref', 'unsorted_ref', 'cross_question_ref',
    'missing_quotes', 'unquoted_reference', 'duplicate_quote', 'overlap_quote', 'unsorted_quotes',
    'wrong_quote', 'split_multibyte', 'wrong_offset', 'empty_quote', 'bool_offset', 'outside_quote',
    'quote_unlisted_ref', 'quote_foreign_ref', 'extra_claim', 'extra_quote', 'extra_root',
    'authorizing', 'untrusted_false',
])
def test_returned_analysis_refuses_invalid_quote_or_scope(returned_analysis_material, bad):
    analysis, value, pin, original = returned_analysis_material
    response = deepcopy(original)
    first, second = response['questions']
    claim = first['claims'][0]
    quote = claim['quotes'][0]
    if bad == 'blank':
        response = analysis.blank(value, pin)
    elif bad == 'wrong_context':
        response['question_context_sha256'] = '0'*64
    elif bad == 'missing_item':
        response['questions'].pop()
    elif bad == 'extra_item':
        response['questions'].append(deepcopy(second))
    elif bad == 'reversed_items':
        response['questions'].reverse()
    elif bad == 'invalid_state':
        first['assessment'] = 'verified'
    elif bad == 'not_assessed_claims':
        first['assessment'] = analysis.STATES[0]
    elif bad == 'empty_assessment':
        first['claims'] = []
    elif bad == 'too_many_claims':
        first['claims'] = [dict(claim, text='Claim %d' % i) for i in range(6)]
    elif bad == 'missing_candidate':
        first['claims'].pop(0)
    elif bad == 'insufficient_candidate':
        first['assessment'] = analysis.STATES[1]
    elif bad == 'invalid_kind':
        claim['kind'] = 'approved_fact'
    elif bad == 'empty_text':
        claim['text'] = ''
    elif bad == 'long_text':
        claim['text'] = 'x'*1001
    elif bad == 'control_text':
        claim['text'] = 'bad\nline'
    elif bad == 'missing_refs':
        claim['evidence_references'] = []
    elif bad == 'foreign_ref':
        claim['evidence_references'] = ['E999']
    elif bad == 'duplicate_ref':
        claim['evidence_references'] = ['E001', 'E001']
    elif bad == 'unsorted_ref':
        claim['evidence_references'].reverse()
    elif bad == 'cross_question_ref':
        second['claims'][0]['evidence_references'] = ['E002']
    elif bad == 'missing_quotes':
        claim['quotes'] = []
    elif bad == 'unquoted_reference':
        claim['quotes'].pop()
    elif bad == 'duplicate_quote':
        claim['quotes'].insert(0, deepcopy(quote))
    elif bad == 'overlap_quote':
        claim['quotes'].insert(0, {'evidence_reference':'E001', 'start_byte':0,
                                   'end_byte_exclusive':8, 'quote':'Alpha Å'})
    elif bad == 'unsorted_quotes':
        claim['quotes'].reverse()
    elif bad == 'wrong_quote':
        quote['quote'] = 'A'
    elif bad == 'split_multibyte':
        quote['end_byte_exclusive'] = 7
    elif bad == 'wrong_offset':
        quote['start_byte'] = 5
    elif bad == 'empty_quote':
        quote['quote'] = ''
    elif bad == 'bool_offset':
        quote['start_byte'] = False
    elif bad == 'outside_quote':
        quote['end_byte_exclusive'] = 99999
    elif bad == 'quote_unlisted_ref':
        claim['evidence_references'] = ['E002']
    elif bad == 'quote_foreign_ref':
        quote['evidence_reference'] = 'E999'
    elif bad == 'extra_claim':
        claim['approved'] = True
    elif bad == 'extra_quote':
        quote['source_authenticated'] = True
    elif bad == 'extra_root':
        response['extra'] = True
    elif bad == 'authorizing':
        response['execution_authorized'] = True
    elif bad == 'untrusted_false':
        response['output_is_untrusted_model_analysis'] = False
    response_pin = '0'*64 if bad == 'wrong_response_pin' else analysis.digest(response)
    with pytest.raises(ValueError):
        analysis.validate(value, pin, response, response_pin)


@pytest.fixture
def metadata_analysis_material(returned_evidence_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_questions as questions
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_analysis as analysis

    handoff, local = returned_evidence_material
    spec = handoff.scope(*local, handoff.MODES[0], [('A002', ['M002'], None, None)])
    handoff_value = handoff.project(*local, spec, handoff.digest(spec))
    bound = (handoff_value, handoff_value[handoff.PIN], _pin('metadata-handoff'))
    scope = questions.scope(*bound, [('M002', 'What is missing?', ['E001'])])
    value = questions.project(*bound, scope, questions.digest(scope))
    pin = value[questions.PIN]
    response = analysis.blank(value, pin)
    response['questions'][0]['assessment'] = analysis.STATES[1]
    response['questions'][0]['claims'] = [{
        'kind': analysis.KINDS[0], 'text': 'Metadata only; contents not provided.',
        'evidence_references': ['E001'], 'quotes': []}]
    return analysis, value, pin, response


def test_metadata_only_analysis_never_accepts_quotes_or_interpretations(metadata_analysis_material, jsonschema_validator):
    analysis, value, pin, response = metadata_analysis_material
    result = analysis.validate(value, pin, response, analysis.digest(response))
    assert result['exact_quote_occurrence_count'] == 0
    schema = analysis.schema(value, pin)
    jsonschema_validator.check_schema(schema)
    validator = jsonschema_validator(schema)
    validator.validate(response)
    for mutation in ('quote', 'candidate'):
        changed = deepcopy(response)
        claim = changed['questions'][0]['claims'][0]
        if mutation == 'quote':
            claim['quotes'] = [{'evidence_reference':'E001', 'start_byte':0,
                                'end_byte_exclusive':1, 'quote':'x'}]
        else:
            changed['questions'][0]['assessment'] = analysis.STATES[2]
            claim['kind'] = analysis.KINDS[2]
        assert not validator.is_valid(changed)
        with pytest.raises(ValueError):
            analysis.validate(value, pin, changed, analysis.digest(changed))


def test_returned_analysis_standard_schema_and_authoritative_exact_quote_validation(
        returned_analysis_material, jsonschema_validator):
    analysis, value, pin, response = returned_analysis_material
    schema = analysis.schema(value, pin)
    jsonschema_validator.check_schema(schema)
    validator = jsonschema_validator(schema)
    validator.validate(response)
    assert not validator.is_valid(analysis.blank(value, pin))
    for mutation in (
        lambda row: row['questions'].reverse(),
        lambda row: row['questions'][0].update(assessment=analysis.STATES[0]),
        lambda row: row['questions'][0]['claims'][0].update(quotes=[]),
        lambda row: row['questions'][1]['claims'][0].update(evidence_references=['E002']),
        lambda row: row['questions'][0]['claims'][0]['quotes'][0].update(end_byte_exclusive=999),
        lambda row: row.update(execution_authorized=True),
    ):
        changed = deepcopy(response)
        mutation(changed)
        assert not validator.is_valid(changed)
        with pytest.raises(ValueError):
            analysis.validate(value, pin, changed, analysis.digest(changed))
    # JSON Schema cannot compare a quote's actual UTF-8 bytes to the
    # context or express all ordering and offset relationships.
    changed = deepcopy(response)
    changed['questions'][0]['claims'][0]['quotes'][0]['quote'] = 'wrong'
    assert validator.is_valid(changed)
    with pytest.raises(ValueError):
        analysis.validate(value, pin, changed, analysis.digest(changed))


@pytest.mark.parametrize('family', ['questions', 'claims', 'exact_repeated_claim_groups'])
def test_returned_analysis_pages_preserve_denominators(returned_analysis_material, family):
    analysis, value, pin, response = returned_analysis_material
    report = analysis.validate(value, pin, response, analysis.digest(response))
    result = analysis.page(report, report[analysis.PIN], family, 0, 1)
    assert result['rows'] == report[family][:1]
    assert result['selected_human_question_count'] == 2
    assert result['untrusted_claim_count'] == 3
    assert result['exact_quote_occurrence_count'] == 2
    with pytest.raises(ValueError):
        analysis.page(report, report[analysis.PIN], family, 0, 101)
    with pytest.raises(ValueError):
        analysis.page(report, '0'*64, family, 0, 1)


def test_returned_question_package_and_strict_raw_analysis_import(returned_question_material, returned_analysis_material):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_questions_operator as qop
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_analysis_operator as aop

    questions, local = returned_question_material
    spec = questions.scope(*local, [('M001', 'What is recorded?', ['E001', 'E002']),
                                     ('M002', 'What is missing?', ['E001'])])
    files, receipt, value = qop.project(local, spec, questions.digest(spec), qop.MAX_PACKAGE_BYTES)
    analysis, expected, pin, response = returned_analysis_material
    assert value == expected
    assert set(files) == set(qop.LIMITS)
    assert receipt['response_schema_bytes_sha256'] == analysis.digest(analysis.schema(value, pin))
    assert receipt['blank_response_bytes_sha256'] == analysis.digest(analysis.blank(value, pin))
    assert b'Exact matching does not prove semantic entailment' in files[qop.INSTRUCTIONS]
    with pytest.raises(ValueError):
        qop.project(local, spec, questions.digest(spec), 1)
    raw = json.dumps(response, indent=2, ensure_ascii=False).encode('utf-8')
    args = (value, pin, receipt[qop.PIN], receipt['response_schema_bytes_sha256'],
            receipt['blank_response_bytes_sha256'], raw, sha256(raw).hexdigest(), aop.MAX_PACKAGE_BYTES)
    imported, import_receipt, report = aop.project(*args)
    assert set(imported) == set(aop.LIMITS)
    assert imported[aop.RAW] == raw
    assert imported[aop.CANONICAL] == analysis.canonical(response)
    assert imported[aop.VALIDATION] == analysis.canonical(report)
    assert import_receipt['exact_quote_occurrence_count'] == 2
    assert not import_receipt['raw_was_already_canonical']
    assert not import_receipt['original_response_repaired']
    assert not import_receipt['model_claim_semantically_verified']
    for index in (2, 3, 4, 6):
        altered = list(args)
        altered[index] = 'invalid' if index == 2 else '0'*64
        with pytest.raises(ValueError):
            aop.project(*altered)
    with pytest.raises(ValueError):
        aop.project(*args[:-1], 1)
    malformed = b'prefix ' + raw
    with pytest.raises(ValueError):
        aop.project(*args[:5], malformed, sha256(malformed).hexdigest(), args[-1])


@pytest.mark.parametrize('route', ["customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-returned-questions","customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-returned-analysis"])
def test_returned_analysis_dispatcher_help(capsys, route):
    with pytest.raises(SystemExit) as exc:
        cli.main([route, '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


@pytest.fixture
def returned_comparison_material(returned_analysis_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_comparison as compare

    analysis, value, pin, original = returned_analysis_material
    second = deepcopy(original)
    second['questions'][0]['claims'][0]['text'] = 'Different candidate interpretation.'
    second['questions'][0]['claims'][0]['quotes'][0] = {
        'evidence_reference': 'E001', 'start_byte': 0, 'end_byte_exclusive': 8, 'quote': 'Alpha Å'}
    second['questions'][1]['assessment'] = analysis.STATES[0]
    second['questions'][1]['claims'] = []
    supplied = [(_pin('import-%d' % i), _pin('raw-%d' % i), response, analysis.digest(response))
                for i, response in enumerate((original, second, deepcopy(original)), 1)]
    return compare, value, pin, supplied


def test_returned_comparison_exact_groups_and_union_not_votes(returned_comparison_material):
    compare, value, pin, supplied = returned_comparison_material
    args = (value, pin, _pin('question-package'), _pin('index'), supplied)
    report = compare.project(*args)
    assert report['supplied_response_count'] == 3
    assert report['distinct_canonical_response_count'] == 2
    assert report['repeated_canonical_response_group_count'] == 1
    assert report['question_response_membership_count'] == 6
    assert report['claim_occurrence_count'] == 8
    assert report['distinct_question_local_exact_claim_count'] == 4
    assert report['repeated_question_local_exact_claim_group_count'] == 3
    assert report['assessment_category_relation_counts'] == dict(zip(compare.RELATIONS, (0, 1, 1)))
    assert report['quote_occurrence_count'] == 6
    assert report['quote_byte_membership_count'] == 24
    assert report['distinct_quoted_byte_count'] == 12
    assert report['unquoted_selected_excerpt_byte_count'] == value['selected_excerpt_byte_count'] - 12
    assert report['exact_response_groups'][0]['response_references'] == ['B001', 'B003']
    assert report['questions'][0]['assessment_category_relation'] == compare.RELATIONS[1]
    assert report['questions'][1]['assessment_category_relation'] == compare.RELATIONS[2]
    assert report['questions'][1]['distinct_quoted_byte_count'] == 0
    assert report['evidence_quote_coverage'][0]['distinct_quoted_byte_ranges'] == [[0, 8]]
    assert report['evidence_quote_coverage'][1]['distinct_quoted_byte_ranges'] == [[0, 4]]
    assert all(report[field] is False for field in compare.FALSE_FIELDS)
    assert report['canonical_duplicates_retained_as_separate_occurrences']
    assert report['every_selected_question_and_response_membership_accounted_for']
    assert [row['comparison_claim_reference'] for row in report['claims']][:3] == [
        'B001-Q001-C01', 'B001-Q001-C02', 'B001-Q002-C01']
    encoded = compare.canonical(report)
    for text in (b'Different candidate interpretation.', b'What is recorded?', b'Beta',
                 b'Candidate interpretation, not verified.', b'Source authentication remains unknown.'):
        assert text not in encoded
    assert report == compare.project(*args)


@pytest.mark.parametrize('bad', [
    'single', 'too_many', 'duplicate_raw', 'duplicate_package', 'invalid_package',
    'wrong_response_pin', 'foreign_context', 'invalid_quote', 'authorizing',
    'wrong_context_pin', 'invalid_question_package', 'invalid_index',
])
def test_returned_comparison_refuses_invalid_or_detached_inputs(returned_comparison_material, bad):
    compare, value, pin, supplied = returned_comparison_material
    supplied = [list(row) for row in supplied]
    question_pin, index_pin = _pin('question-package'), _pin('index')
    if bad == 'single':
        supplied = supplied[:1]
    elif bad == 'too_many':
        supplied *= 3
    elif bad == 'duplicate_raw':
        supplied[1][1] = supplied[0][1]
    elif bad == 'duplicate_package':
        supplied[1][0] = supplied[0][0]
    elif bad == 'invalid_package':
        supplied[1][0] = 'invalid'
    elif bad == 'wrong_response_pin':
        supplied[1][3] = '0'*64
    elif bad == 'foreign_context':
        supplied[1][2]['question_context_sha256'] = '0'*64
        supplied[1][3] = compare.digest(supplied[1][2])
    elif bad == 'invalid_quote':
        supplied[1][2]['questions'][0]['claims'][0]['quotes'][0]['quote'] = 'wrong'
        supplied[1][3] = compare.digest(supplied[1][2])
    elif bad == 'authorizing':
        supplied[1][2]['execution_authorized'] = True
        supplied[1][3] = compare.digest(supplied[1][2])
    elif bad == 'wrong_context_pin':
        pin = '0'*64
    elif bad == 'invalid_question_package':
        question_pin = 'invalid'
    elif bad == 'invalid_index':
        index_pin = 'invalid'
    with pytest.raises(ValueError):
        compare.project(value, pin, question_pin, index_pin, supplied)


@pytest.mark.parametrize('intervals,length,merged,count', [
    ([], 0, [], 0), ([], 12, [], 0), ([(0, 4)], 4, [[0, 4]], 4),
    ([(2, 4), (0, 2), (1, 3)], 8, [[0, 4]], 4),
    ([(0, 2), (4, 6), (0, 2)], 8, [[0, 2], [4, 6]], 4),
    ([(1, 10), (2, 3), (9, 12)], 12, [[1, 12]], 11),
])
def test_returned_comparison_exact_interval_union(returned_comparison_material, intervals, length, merged, count):
    compare, *_ = returned_comparison_material
    assert compare._union(intervals, length) == (merged, count)


@pytest.mark.parametrize('intervals,length', [
    ([(-1, 1)], 4), ([(0, 0)], 4), ([(2, 1)], 4),
    ([(0, 5)], 4), ([(False, 1)], 4), ([(0, 1)], 0),
])
def test_returned_comparison_union_rejects_invalid_ranges(returned_comparison_material, intervals, length):
    compare, *_ = returned_comparison_material
    with pytest.raises(ValueError):
        compare._union(intervals, length)


def test_returned_comparison_metadata_only_and_all_not_assessed(metadata_analysis_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_comparison as compare

    analysis, value, pin, response = metadata_analysis_material
    for row in response['questions']:
        row['assessment'] = analysis.STATES[0]
        row['claims'] = []
    supplied = [(_pin('package%d' % i), _pin('raw%d' % i), response, analysis.digest(response))
                for i in range(2)]
    report = compare.project(value, pin, _pin('question'), _pin('index'), supplied)
    assert report['assessment_category_relation_counts'][compare.RELATIONS[0]] == 1
    assert report['claim_occurrence_count'] == 0
    assert report['distinct_quoted_byte_count'] == report['quote_occurrence_count'] == 0
    assert report['distinct_canonical_response_count'] == 1
    assert not report['question_answered_by_owg']


def test_returned_comparison_pages_and_package_denominators(returned_comparison_material):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_comparison_operator as op

    compare, value, pin, supplied = returned_comparison_material
    args = (value, pin, _pin('question'), _pin('index'), supplied, op.MAX_PACKAGE_BYTES)
    files, receipt, report = op.project(*args)
    assert set(files) == set(op.LIMITS)
    assert files[op.REPORT] == compare.canonical(report)
    assert receipt['returned_analysis_comparison_sha256'] == report[compare.PIN]
    assert receipt['distinct_quoted_byte_count'] == report['distinct_quoted_byte_count']
    assert receipt['quote_byte_membership_count'] == report['quote_byte_membership_count']
    assert all(receipt[field] is False for field in compare.FALSE_FIELDS)
    with pytest.raises(ValueError):
        op.project(*args[:-1], 1)
    for family in compare.FAMILIES:
        page = compare.page(report, report[compare.PIN], family, 0, 1)
        assert page['rows'] == report[family][:1]
        assert page['original_row_count'] == len(report[family])
        assert page['supplied_response_count'] == 3
        assert page['distinct_quoted_byte_count'] == 12
        empty = compare.page(report, report[compare.PIN], family, len(report[family]), 1)
        assert empty['rows'] == [] and empty['next_offset'] is None
        with pytest.raises(ValueError):
            compare.page(report, report[compare.PIN], family, 0, 101)
        with pytest.raises(ValueError):
            compare.page(report, '0'*64, family, 0, 1)


def test_returned_comparison_replays_exact_private_imports_against_common_questions(
        returned_question_material, returned_analysis_material, tmp_path, monkeypatch):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_questions_operator as qop
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_analysis_operator as aop
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_comparison_operator as cop

    tmp_path.chmod(0o700)
    questions, local = returned_question_material
    spec = questions.scope(*local, [('M001', 'What is recorded?', ['E001', 'E002']),
                                    ('M002', 'What is missing?', ['E001'])])
    qfiles, qr, value = qop.project(local, spec, questions.digest(spec), qop.MAX_PACKAGE_BYTES)
    analysis, expected, pin, response = returned_analysis_material
    assert value == expected
    qroot = tmp_path / 'question-package'
    qop.handoffop._write(qroot, qfiles, qop.LIMITS, False)
    entries = []
    for i, indent in enumerate((2, 4), 1):
        raw = json.dumps(response, indent=indent, ensure_ascii=False).encode('utf-8')
        raw_path = tmp_path / ('response-%d.json' % i)
        raw_path.write_bytes(raw)
        raw_path.chmod(0o600)
        raw_pin = sha256(raw).hexdigest()
        files, receipt, _ = aop.project(value, pin, qr[qop.PIN], qr['response_schema_bytes_sha256'],
                                        qr['blank_response_bytes_sha256'], raw, raw_pin, aop.MAX_PACKAGE_BYTES)
        root = tmp_path / ('import-%d' % i)
        aop.handoffop._write(root, files, aop.LIMITS, False)
        entries.append((raw_path, raw_pin, root, receipt[aop.PIN], aop.MAX_PACKAGE_BYTES))
    index = cop.index(qr[qop.PIN], entries)
    index_path = tmp_path / 'index.json'
    index_path.write_bytes(cop.canonical(index))
    index_path.chmod(0o600)
    index_pin = cop.digest(index)
    calls = []

    def replay(*args, extras=()):
        calls.append(extras)
        return qfiles, qr, value

    monkeypatch.setattr(cop.questionop, '_package', replay)
    args = ((None,)*6, qroot, qr[qop.PIN], index_path, index_pin, cop.MAX_PACKAGE_BYTES)
    receipt = cop.preview(*args, confirmed=True)
    assert len(calls) == 1
    assert receipt['supplied_response_count'] == 2
    assert receipt['distinct_canonical_response_count'] == 1
    assert receipt['quote_byte_membership_count'] == 12
    assert receipt['distinct_quoted_byte_count'] == 6
    out = tmp_path / 'comparison'
    assert cop.retain(*args, target=out, expected=receipt[cop.PIN], confirmed=True) == receipt
    assert cop.retain(*args, target=out, expected=receipt[cop.PIN], verify=True, confirmed=True) == receipt
    report = json.loads((out/cop.REPORT).read_bytes())
    assert report['exact_response_groups'][0]['response_references'] == ['B001', 'B002']
    assert str(tmp_path).encode() not in (out/cop.REPORT).read_bytes()
    with pytest.raises(ValueError):
        cop.preview(*args)
    with pytest.raises(ValueError):
        cop.retain(*args, target=entries[0][2], expected=receipt[cop.PIN], verify=True, confirmed=True)
    with pytest.raises(ValueError):
        cop.retain(*args, target=tmp_path/'wrong', expected='0'*64, confirmed=True)
    raw_file = entries[1][0]
    original = raw_file.read_bytes()
    raw_file.write_bytes(b'changed')
    with pytest.raises(ValueError):
        cop.preview(*args, confirmed=True)
    raw_file.write_bytes(original)
    (entries[1][2]/aop.VALIDATION).write_bytes(b'changed')
    with pytest.raises(ValueError):
        cop.preview(*args, confirmed=True)


@pytest.mark.parametrize('bad', ['duplicate_path', 'duplicate_pin', 'duplicate_package', 'nested',
                                 'wrong_ordinal', 'wrong_question', 'wrong_limit', 'extra_field'])
def test_returned_comparison_private_index_rejects_invalid_entries(tmp_path, bad):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_comparison_operator as op

    question_pin = _pin('question')
    entries = [(tmp_path/('raw%d.json' % i), _pin('raw%d' % i),
                tmp_path/('import%d' % i), _pin('import%d' % i), 1000000) for i in range(2)]
    value = op.index(question_pin, entries)
    first, second = value['imports']
    if bad == 'duplicate_path':
        second['raw_response_path'] = first['raw_response_path']
    elif bad == 'duplicate_pin':
        second['raw_response_bytes_sha256'] = first['raw_response_bytes_sha256']
    elif bad == 'duplicate_package':
        second['import_package_sha256'] = first['import_package_sha256']
    elif bad == 'nested':
        second['raw_response_path'] = first['import_package_path']+'/raw.json'
    elif bad == 'wrong_ordinal':
        second['ordinal'] = 1
    elif bad == 'wrong_question':
        value['original_question_package_sha256'] = _pin('foreign-question')
    elif bad == 'wrong_limit':
        second['maximum_import_bytes'] = 0
    elif bad == 'extra_field':
        second['approved'] = True
    with pytest.raises(ValueError):
        op.validate_index(value, op.digest(value), question_pin)


def test_returned_comparison_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-returned-comparison', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


@pytest.fixture
def returned_comparison_review_material(returned_comparison_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_comparison_review as review

    compare, value, pin, supplied = returned_comparison_material
    report = compare.project(value, pin, _pin('question-package'), _pin('index'), supplied)
    local = (report, report[compare.PIN], _pin('comparison-package'))
    return review, local, (value, supplied)


@pytest.mark.parametrize('selected,expected_claims', [(['Q001'], 6), (['Q002'], 2), (['Q001', 'Q002'], 8)])
def test_returned_comparison_review_explicit_scope_and_occurrence_denominators(
        returned_comparison_review_material, selected, expected_claims):
    review, local, originals = returned_comparison_review_material
    spec = review.scope(*local, selected)
    args = (*local, spec, review.digest(spec))
    blank = review.template(*args)
    assert blank['selected_claim_occurrence_count'] == expected_claims
    assert blank['original_claim_occurrence_count'] == 8
    assert blank['selected_question_count'] == len(selected)
    assert all(row['disposition'] is None and row['private_reason'] is None for row in blank['claims'])
    choices = [(row['comparison_claim_reference'], row['claim_row_sha256'],
                review.STATES[i % 4], None if i % 4 == 0 else 'Private review reason.')
               for i, row in enumerate(blank['claims'])]
    template_pin = review.digest(blank)
    declaration = review.declaration(*args, template_pin=template_pin, choices=choices)
    summary = review.project(*args, template_pin=template_pin, value=declaration,
                             value_pin=review.digest(declaration))
    assert summary['selected_claim_occurrence_count'] == expected_claims
    assert summary['omitted_claim_occurrence_count'] == 8-expected_claims
    assert summary['selected_question_count'] == len(selected)
    assert summary['omitted_question_count'] == 2-len(selected)
    assert sum(summary['disposition_counts'].values()) == expected_claims
    assert summary['nonunreviewed_disposition_count'] == sum(row[2] != review.STATES[0] for row in choices)
    assert [row['comparison_claim_reference'] for row in summary['claims']] == [row[0] for row in choices]
    assert all(row['claim_approved'] is False for row in summary['claims'])
    assert all(summary[field] is False for field in review.FALSE_FIELDS)
    assert b'Private review reason.' not in review.canonical(summary)
    assert b'Different candidate interpretation.' not in review.canonical(summary)
    assert b'What is recorded?' not in review.canonical(summary)


def test_returned_comparison_review_repeated_claim_dispositions_not_transferred(returned_comparison_review_material):
    review, local, _ = returned_comparison_review_material
    spec = review.scope(*local, ['Q001'])
    args = (*local, spec, review.digest(spec))
    blank = review.template(*args)
    states = {'B001-Q001-C01': review.STATES[1], 'B003-Q001-C01': review.STATES[3]}
    choices = [(row['comparison_claim_reference'], row['claim_row_sha256'],
                states.get(row['comparison_claim_reference'], review.STATES[0]),
                'Private reason.' if row['comparison_claim_reference'] in states else None)
               for row in blank['claims']]
    template_pin = review.digest(blank)
    declaration = review.declaration(*args, template_pin=template_pin, choices=choices)
    summary = review.project(*args, template_pin=template_pin, value=declaration,
                             value_pin=review.digest(declaration))
    group = next(row for row in summary['exact_claim_groups']
                 if 'B001-Q001-C01' in row['comparison_claim_references'])
    assert group['comparison_claim_references'] == ['B001-Q001-C01', 'B003-Q001-C01']
    assert group['mixed_explicit_dispositions']
    assert group['disposition_counts'][review.STATES[1]] == 1
    assert group['disposition_counts'][review.STATES[3]] == 1
    assert group['dispositions_not_transferred_between_occurrences']
    assert not summary['candidate_is_approved_knowledge']


@pytest.mark.parametrize('bad', [[], ['Q999'], ['Q001', 'Q001'], ['Q002', 'Q001'], ['Q001', 2]])
def test_returned_comparison_review_refuses_invalid_scope(returned_comparison_review_material, bad):
    review, local, _ = returned_comparison_review_material
    with pytest.raises(ValueError):
        review.scope(*local, bad)


@pytest.mark.parametrize('bad', ['missing', 'extra', 'reversed', 'wrong_alias', 'wrong_pin', 'invalid_state',
                                 'unreviewed_reason', 'reviewed_without_reason', 'invalid_reason',
                                 'wrong_template_pin', 'authorizing'])
def test_returned_comparison_review_refuses_inexact_or_implicit_dispositions(returned_comparison_review_material, bad):
    review, local, _ = returned_comparison_review_material
    spec = review.scope(*local, ['Q001'])
    args = (*local, spec, review.digest(spec))
    blank = review.template(*args)
    template_pin = review.digest(blank)
    choices = [[row['comparison_claim_reference'], row['claim_row_sha256'], review.STATES[1], 'Private reason.']
               for row in blank['claims']]
    if bad == 'missing':
        choices.pop()
    elif bad == 'extra':
        choices.append(choices[-1])
    elif bad == 'reversed':
        choices.reverse()
    elif bad == 'wrong_alias':
        choices[0][0] = 'B999-Q001-C01'
    elif bad == 'wrong_pin':
        choices[0][1] = '0'*64
    elif bad == 'invalid_state':
        choices[0][2] = 'approved'
    elif bad == 'unreviewed_reason':
        choices[0][2] = review.STATES[0]
    elif bad == 'reviewed_without_reason':
        choices[0][3] = None
    elif bad == 'invalid_reason':
        choices[0][3] = 'bad\nline'
    elif bad == 'wrong_template_pin':
        template_pin = '0'*64
    elif bad == 'authorizing':
        declared = review.declaration(*args, template_pin=template_pin, choices=choices)
        declared['execution_authorized'] = True
        with pytest.raises(ValueError):
            review.project(*args, template_pin=template_pin, value=declared, value_pin=review.digest(declared))
        return
    with pytest.raises(ValueError):
        review.declaration(*args, template_pin=template_pin, choices=choices)


def test_returned_comparison_review_zero_claims_not_completed(metadata_analysis_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_comparison as compare
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_comparison_review as review

    analysis, value, pin, response = metadata_analysis_material
    response['questions'][0]['assessment'] = analysis.STATES[0]
    response['questions'][0]['claims'] = []
    supplied = [(_pin('package%d' % i), _pin('raw%d' % i), response, analysis.digest(response))
                for i in range(2)]
    report = compare.project(value, pin, _pin('question'), _pin('index'), supplied)
    local = (report, report[compare.PIN], _pin('comparison'))
    spec = review.scope(*local, ['Q001'])
    args = (*local, spec, review.digest(spec))
    blank = review.template(*args)
    assert blank['claims'] == []
    template_pin = review.digest(blank)
    declared = review.declaration(*args, template_pin=template_pin, choices=[])
    summary = review.project(*args, template_pin=template_pin, value=declared, value_pin=review.digest(declared))
    assert summary['zero_selected_claims']
    assert not summary['all_selected_claims_explicitly_reviewed']
    assert summary['zero_claim_questions_not_counted_as_review_completed']


def test_returned_comparison_review_static_html_exact_scoped_and_escaped(returned_comparison_review_material):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_comparison_review_operator as op

    review, local, (value, supplied) = returned_comparison_review_material
    altered = [list(row) for row in deepcopy(supplied)]
    altered[0][2]['questions'][0]['claims'][0]['text'] = '<img src=x onerror=alert(1)>'
    altered[0][3] = review.digest(altered[0][2])
    comparison = review.compare.project(value, local[0]['question_context_sha256'],
                                        local[0]['original_question_package_sha256'],
                                        local[0]['private_analysis_index_sha256'], altered)
    local = (comparison, comparison[review.compare.PIN], local[2])
    spec = review.scope(*local, ['Q001'])
    raw = op._html(local, (value, altered), spec, review.digest(spec))
    assert b'&lt;img src=x' in raw and b'<img src=x' not in raw
    assert b'<script' not in raw and b'form-action' in raw
    assert b'What is recorded?' in raw and b'What is missing?' not in raw
    assert b'Beta retained evidence' in raw
    assert b'B001-Q001-C01' in raw and b'B001-Q002-C01' not in raw
    assert b'What independently retained record is available?' not in raw
    assert raw == op._html(local, (value, altered), spec, review.digest(spec))
    with pytest.raises(ValueError):
        op._html(local, (value, supplied), spec, review.digest(spec))


def test_returned_comparison_review_choices_bound_to_exact_template(returned_comparison_review_material):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_comparison_review_operator as op

    review, local, _ = returned_comparison_review_material
    spec = review.scope(*local, ['Q001'])
    args = (*local, spec, review.digest(spec))
    blank = review.template(*args)
    pin = review.digest(blank)
    choices = [(row['comparison_claim_reference'], row['claim_row_sha256'], review.STATES[0], None)
               for row in blank['claims']]
    value = op.choices_value(pin, choices)
    assert op._choices(value, op.digest(value), pin) == choices
    with pytest.raises(ValueError):
        op._choices(value, op.digest(value), '0'*64)
    value['claims'][0]['approved'] = True
    with pytest.raises(ValueError):
        op._choices(value, op.digest(value), pin)


def test_returned_comparison_review_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-returned-comparison-review', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


def test_returned_comparison_review_private_package_roundtrip_and_tamper_refusal(
        returned_comparison_review_material, tmp_path, monkeypatch):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_comparison_operator as cop
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_comparison_review_operator as op

    review, local, (context, supplied) = returned_comparison_review_material
    tmp_path.chmod(0o700)
    original = local[0]
    files, receipt, report = cop.project(context, original['question_context_sha256'],
                                         original['original_question_package_sha256'],
                                         original['private_analysis_index_sha256'], supplied,
                                         cop.MAX_PACKAGE_BYTES)
    assert report == original
    comparison_root = tmp_path / 'comparison'
    cop.handoffop._write(comparison_root, files, cop.LIMITS, False)
    calls = []

    def replay(*args, extras=(), include_originals=False):
        assert include_originals
        calls.append(extras)
        return files, receipt, report, context, supplied

    monkeypatch.setattr(cop, '_material', replay)
    binding = ((None,)*6, comparison_root, receipt[cop.PIN])
    scope_args = (*binding, ['Q001'])
    spec = op.scope_preview(*scope_args, confirmed=True)
    spec_pin = op.digest(spec)
    scope_path = tmp_path / 'scope.json'
    assert op.scope_retain(*scope_args, target=scope_path, expected=spec_pin, confirmed=True) == spec
    assert scope_path.read_bytes() == op.canonical(spec)
    assert op.scope_retain(*scope_args, target=scope_path, expected=spec_pin, verify=True, confirmed=True) == spec
    inspection_args = (*binding, scope_path, spec_pin, op.MAX_INSPECTION_BYTES)
    inspection_receipt = op.inspection_preview(*inspection_args, confirmed=True)
    inspection_root = tmp_path / 'inspection'
    assert op.inspection_retain(*inspection_args, target=inspection_root,
                                expected=inspection_receipt[op.INSPECTION_PIN],
                                confirmed=True) == inspection_receipt
    assert set(path.name for path in inspection_root.iterdir()) == set(op.INSPECTION_LIMITS)
    assert b'What is recorded?' in (inspection_root/op.HTML).read_bytes()
    assert b'What is missing?' not in (inspection_root/op.HTML).read_bytes()
    blank = json.loads((inspection_root/op.WORKSHEET).read_bytes())
    template_pin = inspection_receipt['review_template_bytes_sha256']
    assert template_pin == op.digest(blank)
    choices = [(row['comparison_claim_reference'], row['claim_row_sha256'], review.STATES[2], 'Private reason.')
               for row in blank['claims']]
    choices_value = op.choices_value(template_pin, choices)
    choices_path = tmp_path / 'choices.json'
    choices_path.write_bytes(op.canonical(choices_value))
    choices_path.chmod(0o600)
    choices_pin = op.digest(choices_value)
    declaration_args = (inspection_args, inspection_root, inspection_receipt[op.INSPECTION_PIN],
                        choices_path, choices_pin)
    declaration = op.declaration_preview(*declaration_args, confirmed=True)
    declaration_path = tmp_path / 'declaration.json'
    declaration_pin = op.digest(declaration)
    assert op.declaration_retain(*declaration_args, target=declaration_path,
                                 expected=declaration_pin, confirmed=True) == declaration
    review_args = (inspection_args, inspection_root, inspection_receipt[op.INSPECTION_PIN],
                   declaration_path, declaration_pin, op.MAX_PACKAGE_BYTES)
    review_receipt = op.package_preview(*review_args, confirmed=True)
    root = tmp_path / 'review-result'
    assert op.package_retain(*review_args, target=root, expected=review_receipt[op.PIN],
                             confirmed=True) == review_receipt
    assert op.package_retain(*review_args, target=root, expected=review_receipt[op.PIN],
                             verify=True, confirmed=True) == review_receipt
    summary = json.loads((root/op.REPORT).read_bytes())
    assert summary['selected_claim_occurrence_count'] == 6
    assert summary['disposition_counts'][review.STATES[2]] == 6
    assert b'Private reason.' not in (root/op.REPORT).read_bytes()
    assert b'Private reason.' in (root/op.DECLARATION).read_bytes()
    assert (root/op.DECLARATION).read_bytes() == declaration_path.read_bytes()
    for path in (comparison_root/cop.REPORT, inspection_root/op.WORKSHEET, declaration_path, scope_path):
        old = path.read_bytes()
        path.write_bytes(old+b' ')
        try:
            with pytest.raises(ValueError):
                op.package_preview(*review_args, confirmed=True)
        finally:
            path.write_bytes(old)
    assert calls


def test_returned_comparison_workbench_preserves_original_inspection_and_blank(
        returned_comparison_review_material, tmp_path, monkeypatch):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_comparison_review_operator as rop
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_comparison_workbench_operator as op

    import base64

    review, local, originals = returned_comparison_review_material
    tmp_path.chmod(0o700)
    spec = review.scope(*local, ['Q001'])
    args = (*local, spec, review.digest(spec))
    blank = review.template(*args)
    template_pin = review.digest(blank)
    original_files = {rop.HTML: rop._html(local, originals, spec, review.digest(spec)),
                      rop.WORKSHEET: rop.canonical(blank)}
    original_receipt = {
        'review_template_bytes_sha256': template_pin,
        'selected_claim_occurrence_count': blank['selected_claim_occurrence_count'],
        'selected_question_count': blank['selected_question_count'],
    }
    original_receipt[rop.INSPECTION_PIN] = rop.digest(original_receipt)
    inspection_pin = original_receipt[rop.INSPECTION_PIN]
    original_files[rop.INSPECTION_RECEIPT] = rop.canonical(original_receipt)
    root = tmp_path / 'inspection'
    rop.handoffop._write(root, original_files, rop.INSPECTION_LIMITS, False)
    calls = []

    def replay(inspection_args, inspection_root, expected, extras=()):
        assert expected == inspection_pin and inspection_root == root
        calls.append(extras)
        rop.reconcileop._repeat(root, original_files, rop.INSPECTION_LIMITS)
        return args, (root, original_files, original_receipt)

    monkeypatch.setattr(rop, '_verified_inspection', replay)
    binding = ((None,)*6, root, inspection_pin, op.MAX_PACKAGE_BYTES)
    files, receipt = op._package(*binding)
    assert set(files) == set(op.LIMITS)
    assert files[op.INSPECTION] == original_files[rop.HTML]
    assert files[op.WORKSHEET] == original_files[rop.WORKSHEET]
    assert receipt['original_static_inspection_bytes_sha256'] == sha256(files[op.INSPECTION]).hexdigest()
    assert receipt['review_template_bytes_sha256'] == template_pin
    assert receipt['selected_claim_occurrence_count'] == 6
    assert receipt['checkpoint_is_not_final_choices']
    assert not receipt['candidate_is_approved_knowledge']
    html = files[op.HTML]
    assert b'connect-src \'none\'' in html
    assert b'form-action \'none\'' in html
    assert b'What is recorded?' not in html
    assert b'Candidate interpretation, not verified.' not in html
    assert b'Beta retained evidence' not in html
    assert b'localStorage' not in html and b'sessionStorage' not in html
    assert html.count(b'</script>') == 2
    sha = base64.b64encode(sha256(op._script().encode('utf-8')).digest())
    assert b'sha256-' + sha in html
    data = json.loads(html.split(b'<script type="application/json" id="workbench-data">', 1)[1]
                      .split(b'</script>', 1)[0])
    assert data['template'] == blank
    assert data['template_bytes_sha256'] == template_pin
    assert data['inspection_package_sha256'] == inspection_pin
    assert not data['claim_text_included']
    assert not data['execution_authorized']
    assert op.preview(*binding, confirmed=True) == receipt
    output = tmp_path / 'workbench'
    assert op.retain(*binding, target=output, expected=receipt[op.PIN], confirmed=True) == receipt
    assert op.retain(*binding, target=output, expected=receipt[op.PIN], verify=True,
                     confirmed=True) == receipt
    for name in files:
        assert (output/name).read_bytes() == files[name]
    with pytest.raises(ValueError):
        op.preview(*binding)
    with pytest.raises(ValueError):
        op.preview(*binding[:-1], 1, confirmed=True)
    with pytest.raises(ValueError):
        op.retain(*binding, target=tmp_path/'wrong', expected='0'*64, confirmed=True)
    old = (root/rop.WORKSHEET).read_bytes()
    (root/rop.WORKSHEET).write_bytes(old+b' ')
    with pytest.raises(ValueError):
        op.preview(*binding, confirmed=True)
    assert calls


def test_returned_comparison_workbench_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-returned-comparison-workbench', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


@pytest.fixture
def returned_batch_material(returned_question_material, returned_analysis_material):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_questions_operator as qop
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_analysis_batch_operator as batch

    questions, local = returned_question_material
    spec = questions.scope(*local, [('M001', 'What is recorded?', ['E001', 'E002']),
                                    ('M002', 'What is missing?', ['E001'])])
    qfiles, qr, value = qop.project(local, spec, questions.digest(spec), qop.MAX_PACKAGE_BYTES)
    analysis, expected, pin, response = returned_analysis_material
    assert value == expected
    raws = [json.dumps(response, indent=indent, ensure_ascii=False).encode('utf-8')
            for indent in (2, 4)]
    entries = [(raw, sha256(raw).hexdigest(), batch.analysisop.MAX_PACKAGE_BYTES) for raw in raws]
    return batch, qfiles, qr, value, pin, entries


def test_returned_analysis_batch_exact_single_response_import_equivalence(returned_batch_material):
    batch, qfiles, qr, value, pin, entries = returned_batch_material
    args = (value, pin, qr[batch.questionop.PIN], qr['response_schema_bytes_sha256'],
            qr['blank_response_bytes_sha256'], _pin('raw-index'), entries, batch.MAX_BATCH_BYTES)
    packages, receipt = batch.project(*args)
    assert list(packages) == ['private-analysis-001', 'private-analysis-002']
    assert receipt['supplied_raw_response_count'] == 2
    assert receipt['distinct_canonical_response_count'] == 1
    assert receipt['repeated_canonical_response_group_count'] == 1
    assert receipt['exact_canonical_response_groups'][0]['import_ordinals'] == [1, 2]
    assert receipt['quote_byte_membership_count'] == 12
    assert receipt['quote_occurrence_count'] == 4
    assert receipt['all_imports_use_existing_exact_single_response_format']
    assert all(receipt[field] is False for field in batch.FALSE_FIELDS)
    total = 0
    for ordinal, (raw, raw_pin, budget) in enumerate(entries, 1):
        files, single, _ = batch.analysisop.project(value, pin, qr[batch.questionop.PIN],
                                                    qr['response_schema_bytes_sha256'],
                                                    qr['blank_response_bytes_sha256'], raw, raw_pin, budget)
        name = batch._name(ordinal)
        assert packages[name] == files
        row = receipt['imports'][ordinal-1]
        assert row['import_package_sha256'] == single[batch.analysisop.PIN]
        assert row['raw_response_bytes_sha256'] == raw_pin
        assert row['relative_import_directory'] == name
        assert row['retained_import_byte_count'] == sum(map(len, files.values()))
        total += row['retained_import_byte_count']
    assert receipt['nested_import_byte_count'] == total
    assert receipt[batch.PIN] == batch.digest({k:v for k,v in receipt.items() if k != batch.PIN})
    assert batch.project(*args) == (packages, receipt)
    with pytest.raises(ValueError):
        batch.project(*args[:-1], 1)


@pytest.mark.parametrize('bad', [
    'single', 'too_many', 'duplicate', 'wrong_raw_pin', 'bad_json', 'wrong_context',
    'wrong_schema', 'wrong_blank', 'bad_index_pin', 'small_import_budget',
])
def test_returned_analysis_batch_refuses_invalid_raw_population(returned_batch_material, bad):
    batch, _, qr, value, pin, entries = returned_batch_material
    schema_pin, blank_pin, index_pin = qr['response_schema_bytes_sha256'], qr['blank_response_bytes_sha256'], _pin('raw-index')
    if bad == 'single':
        entries = entries[:1]
    elif bad == 'too_many':
        entries *= 4
    elif bad == 'duplicate':
        entries[1] = entries[0]
    elif bad == 'wrong_raw_pin':
        entries[1] = (entries[1][0], '0'*64, entries[1][2])
    elif bad == 'bad_json':
        raw = b'not JSON'
        entries[1] = (raw, sha256(raw).hexdigest(), entries[1][2])
    elif bad == 'wrong_context':
        response = json.loads(entries[1][0])
        response['question_context_sha256'] = '0'*64
        raw = json.dumps(response).encode()
        entries[1] = (raw, sha256(raw).hexdigest(), entries[1][2])
    elif bad == 'wrong_schema':
        schema_pin = '0'*64
    elif bad == 'wrong_blank':
        blank_pin = '0'*64
    elif bad == 'bad_index_pin':
        index_pin = 'invalid'
    elif bad == 'small_import_budget':
        entries[1] = (entries[1][0], entries[1][1], 1)
    with pytest.raises(ValueError):
        batch.project(value, pin, qr[batch.questionop.PIN], schema_pin, blank_pin,
                      index_pin, entries, batch.MAX_BATCH_BYTES)


def test_returned_analysis_batch_one_common_replay_and_comparison_index(
        returned_batch_material, tmp_path, monkeypatch):
    batch, qfiles, qr, value, pin, entries = returned_batch_material
    tmp_path.chmod(0o700)
    qroot = tmp_path / 'question-package'
    batch.handoffop._write(qroot, qfiles, batch.questionop.LIMITS, False)
    paths = []
    for ordinal, (raw, raw_pin, budget) in enumerate(entries, 1):
        path = tmp_path/('raw-%d.json' % ordinal)
        path.write_bytes(raw)
        path.chmod(0o600)
        paths.append((path, raw_pin, budget))
    source_index = batch.index(qr[batch.questionop.PIN], paths)
    index_path = tmp_path/'raw-index.json'
    index_path.write_bytes(batch.canonical(source_index))
    index_path.chmod(0o600)
    index_pin = batch.digest(source_index)
    calls = []

    def replay(*args, extras=()):
        calls.append(extras)
        return qfiles, qr, value

    monkeypatch.setattr(batch.questionop, '_package', replay)
    args = ((None,)*6, qroot, qr[batch.questionop.PIN], index_path, index_pin, batch.MAX_BATCH_BYTES)
    receipt = batch.preview(*args, confirmed=True)
    assert len(calls) == 1
    root = tmp_path/'batch'
    assert batch.retain(*args, target=root, expected=receipt[batch.PIN], confirmed=True) == receipt
    assert len(calls) == 2
    assert batch.retain(*args, target=root, expected=receipt[batch.PIN], verify=True,
                        confirmed=True) == receipt
    assert len(calls) == 3
    assert set(path.name for path in root.iterdir()) == {batch.RECEIPT, batch._name(1), batch._name(2)}
    for ordinal, (raw, raw_pin, budget) in enumerate(entries, 1):
        assert (root/batch._name(ordinal)/batch.analysisop.RAW).read_bytes() == raw
    assert str(tmp_path).encode() not in (root/batch.RECEIPT).read_bytes()
    compare_index = batch.comparison_index_preview(args, root, receipt[batch.PIN], confirmed=True)
    compare_pin = batch.digest(compare_index)
    expected_entries = [(path, raw_pin, root/batch._name(ordinal),
                         receipt['imports'][ordinal-1]['import_package_sha256'], budget)
                        for ordinal, (path, raw_pin, budget) in enumerate(paths, 1)]
    assert compare_index == batch.compareop.index(qr[batch.questionop.PIN], expected_entries)
    comparison_path = tmp_path/'comparison-index.json'
    assert batch.comparison_index_retain(args, root, receipt[batch.PIN], target=comparison_path,
                                         expected=compare_pin, confirmed=True) == compare_index
    assert batch.comparison_index_retain(args, root, receipt[batch.PIN], target=comparison_path,
                                         expected=compare_pin, verify=True, confirmed=True) == compare_index
    _, comparison_receipt, report = batch.compareop._material(
        (None,)*6, qroot, qr[batch.questionop.PIN], comparison_path, compare_pin,
        batch.compareop.MAX_PACKAGE_BYTES)
    assert report['supplied_response_count'] == 2
    assert report['distinct_canonical_response_count'] == 1
    assert report['distinct_quoted_byte_count'] == 6
    assert comparison_receipt['quote_byte_membership_count'] == 12
    with pytest.raises(ValueError):
        batch.preview(*args)
    with pytest.raises(ValueError):
        batch.retain(*args, target=root, expected=receipt[batch.PIN], confirmed=True)
    with pytest.raises(ValueError):
        batch.comparison_index_preview(args, root, '0'*64, confirmed=True)
    with pytest.raises(ValueError):
        batch.comparison_index_retain(args, root, receipt[batch.PIN], target=root/'bad-index.json',
                                     expected=compare_pin, confirmed=True)
    for path in (root/batch.RECEIPT, root/batch._name(1)/batch.analysisop.VALIDATION, paths[1][0], index_path):
        old = path.read_bytes()
        path.write_bytes(old+b' ')
        try:
            with pytest.raises(ValueError):
                batch.comparison_index_preview(args, root, receipt[batch.PIN], confirmed=True)
        finally:
            path.write_bytes(old)
    (root/'unexpected').write_bytes(b'extra')
    with pytest.raises(ValueError):
        batch.retain(*args, target=root, expected=receipt[batch.PIN], verify=True, confirmed=True)


@pytest.mark.parametrize('bad', ['duplicate_path', 'duplicate_pin', 'nested', 'ordinal',
                                 'wrong_question', 'wrong_budget', 'extra_field'])
def test_returned_analysis_batch_private_index_refuses_invalid_population(tmp_path, bad):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_analysis_batch_operator as batch

    question_pin = _pin('question')
    value = batch.index(question_pin, [(tmp_path/'one.json', _pin('one'), 1000000),
                                       (tmp_path/'two.json', _pin('two'), 1000000)])
    first, second = value['raw_responses']
    if bad == 'duplicate_path':
        second['raw_response_path'] = first['raw_response_path']
    elif bad == 'duplicate_pin':
        second['raw_response_bytes_sha256'] = first['raw_response_bytes_sha256']
    elif bad == 'nested':
        second['raw_response_path'] = first['raw_response_path']+'/nested'
    elif bad == 'ordinal':
        second['ordinal'] = 1
    elif bad == 'wrong_question':
        value['original_question_package_sha256'] = _pin('other-question')
    elif bad == 'wrong_budget':
        second['maximum_import_bytes'] = 0
    elif bad == 'extra_field':
        second['approved'] = True
    with pytest.raises(ValueError):
        batch.validate_index(value, batch.digest(value), question_pin)


def test_returned_analysis_batch_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-returned-analysis-batch', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


@pytest.fixture
def reviewed_claim_evaluation_material(returned_comparison_review_material):
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_reviewed_claim_evaluation as evaluation

    review, local, originals = returned_comparison_review_material
    spec = review.scope(*local, ['Q001'])
    local = (*local, spec, review.digest(spec))
    blank = review.template(*local)
    choices = [(row['comparison_claim_reference'], row['claim_row_sha256'],
                review.STATES[i % 4], None if i % 4 == 0 else 'Private human review reason.')
               for i, row in enumerate(blank['claims'])]
    declaration = review.declaration(*local, template_pin=review.digest(blank), choices=choices)
    declaration_pin = review.digest(declaration)
    summary = review.project(*local, template_pin=review.digest(blank), value=declaration,
                             value_pin=declaration_pin)
    return evaluation, (local, originals, declaration, declaration_pin, summary,
                        summary[review.PIN], _pin('retained-human-review'))


def test_reviewed_evaluation_roster_preserves_original_and_eligible_denominators(reviewed_claim_evaluation_material):
    evaluation, local = reviewed_claim_evaluation_material
    roster = evaluation.roster(*local)
    assert roster['original_claim_occurrence_count'] == 8
    assert roster['review_selected_claim_occurrence_count'] == 6
    assert roster['eligible_claim_occurrence_count'] == 2
    assert [row['comparison_claim_reference'] for row in roster['eligible_claims']] == [
        'B002-Q001-C01', 'B002-Q001-C02']
    assert [row['disposition'] for row in roster['eligible_claims']] == list(evaluation.ELIGIBLE)
    assert all(roster[field] is False for field in evaluation.FALSE_FIELDS)
    assert b'Private human review reason.' not in evaluation.canonical(roster)


@pytest.mark.parametrize('mode', ['metadata_only', 'claim_and_exact_quotes'])
@pytest.mark.parametrize('task', ['identify_missing_verification', 'propose_independent_source_check',
                                  'assess_limits_of_supplied_evidence'])
@pytest.mark.parametrize('selected', [['B002-Q001-C01'], ['B002-Q001-C02'],
                                      ['B002-Q001-C01', 'B002-Q001-C02']])
def test_reviewed_evaluation_handoff_exact_scope_and_text_minimization(
        reviewed_claim_evaluation_material, mode, task, selected):
    evaluation, local = reviewed_claim_evaluation_material
    spec = evaluation.scope(*local, mode=mode, task=task, selected=selected)
    context = evaluation.project(*local, spec, evaluation.digest(spec))
    textual = mode == evaluation.MODES[1]
    has_quotes = 'B002-Q001-C01' in selected
    assert context['original_claim_occurrence_count'] == 8
    assert context['review_selected_claim_occurrence_count'] == 6
    assert context['eligible_claim_occurrence_count'] == 2
    assert context['selected_claim_occurrence_count'] == len(selected)
    assert context['omitted_eligible_claim_occurrence_count'] == 2-len(selected)
    assert context['omitted_original_claim_occurrence_count'] == 8-len(selected)
    assert context['selected_question_count'] == 1
    assert context['omitted_question_count'] == 1
    assert context['exact_quote_occurrence_count'] == (2 if has_quotes else 0)
    assert context['quote_byte_membership_count'] == (12 if has_quotes else 0)
    assert context['distinct_quoted_byte_count'] == (12 if has_quotes else 0)
    assert context['disclosed_quote_byte_membership_count'] == (12 if has_quotes and textual else 0)
    assert context['selected_evidence_reference_count'] == (2 if has_quotes else 1)
    assert context['selected_claim_text_included'] is textual
    assert context['selected_question_text_included'] is textual
    assert not context['full_excerpt_text_included']
    assert context['metadata_only_mode_is_not_substantive_evidence'] is (not textual)
    assert [row['comparison_claim_reference'] for row in context['claims']] == selected
    assert [row['evaluation_reference'] for row in context['claims']] == [
        'V%03d' % i for i in range(1,len(selected)+1)]
    assert all(context[field] is False for field in evaluation.FALSE_FIELDS)
    assert all(row['untrusted_claim_text'] is not None for row in context['claims']) is textual
    for row in context['claims']:
        assert all((quote['untrusted_quote_text'] is not None) is textual for quote in row['quotes'])
    raw = evaluation.canonical(context)
    assert b'Private human review reason.' not in raw
    assert b'What is missing?' not in raw
    assert b'Beta retained evidence' not in raw
    assert b'Candidate interpretation, not verified.' not in raw
    if not textual:
        assert b'Different candidate interpretation.' not in raw
        assert b'What is recorded?' not in raw
        assert b'Beta' not in raw
    assert context == evaluation.project(*local, spec, evaluation.digest(spec))


@pytest.mark.parametrize('bad', [
    [], ['B001-Q001-C01'], ['B001-Q001-C02'], ['B003-Q002-C01'],
    ['B999-Q001-C01'], ['B002-Q001-C01', 'B002-Q001-C01'],
    ['B002-Q001-C02', 'B002-Q001-C01'],
])
def test_reviewed_evaluation_refuses_unreviewed_declined_or_unselected_claims(reviewed_claim_evaluation_material, bad):
    evaluation, local = reviewed_claim_evaluation_material
    with pytest.raises(ValueError):
        evaluation.scope(*local, mode=evaluation.MODES[0], task=evaluation.TASKS[0], selected=bad)


@pytest.mark.parametrize('bad', ['review_pin', 'review_package_pin', 'declaration_pin', 'review_claim_state',
                                 'scope_pin', 'scope_claim_pin', 'scope_mode', 'scope_task',
                                 'authority', 'original_model_text'])
def test_reviewed_evaluation_refuses_detached_or_modified_artifacts(reviewed_claim_evaluation_material, bad):
    evaluation, original = reviewed_claim_evaluation_material
    local = list(deepcopy(original))
    spec = evaluation.scope(*local, mode=evaluation.MODES[1], task=evaluation.TASKS[0],
                            selected=['B002-Q001-C01'])
    spec_pin = evaluation.digest(spec)
    if bad == 'review_pin':
        local[5] = '0'*64
    elif bad == 'review_package_pin':
        local[6] = '0'*64
    elif bad == 'declaration_pin':
        local[3] = '0'*64
    elif bad == 'review_claim_state':
        local[4]['claims'][0]['disposition'] = evaluation.ELIGIBLE[1]
        local[4][evaluation.review.PIN] = evaluation.digest({
            k:v for k,v in local[4].items() if k != evaluation.review.PIN})
        local[5] = local[4][evaluation.review.PIN]
    elif bad == 'scope_pin':
        spec_pin = '0'*64
    elif bad == 'scope_claim_pin':
        spec['selected_claims'][0]['review_row_sha256'] = '0'*64
        spec_pin = evaluation.digest(spec)
    elif bad == 'scope_mode':
        spec['disclosure_mode'] = 'full_source'
        spec_pin = evaluation.digest(spec)
    elif bad == 'scope_task':
        spec['evaluation_task'] = 'approve_and_execute'
        spec_pin = evaluation.digest(spec)
    elif bad == 'authority':
        spec['execution_authorized'] = True
        spec_pin = evaluation.digest(spec)
    elif bad == 'original_model_text':
        local[1][1][0][2]['questions'][0]['claims'][0]['text'] = 'Modified original.'
    with pytest.raises(ValueError):
        evaluation.project(*local, spec, spec_pin)


def test_reviewed_evaluation_retained_package_and_private_scope_roundtrip(
        reviewed_claim_evaluation_material, tmp_path, monkeypatch):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_reviewed_claim_evaluation_operator as op

    evaluation, original = reviewed_claim_evaluation_material
    local, originals, declaration, declaration_pin, report, review_pin, _ = original
    tmp_path.chmod(0o700)
    receipt = {'human_review_declaration_bytes_sha256': declaration_pin}
    receipt[op.comparisonop.PIN] = op.digest(receipt)
    result_pin = receipt[op.comparisonop.PIN]
    files = {op.comparisonop.DECLARATION: op.canonical(declaration),
             op.comparisonop.REPORT: op.canonical(report), op.comparisonop.RECEIPT: op.canonical(receipt)}
    root = tmp_path/'retained-review'
    op.handoffop._write(root, files, op.comparisonop.LIMITS, False)
    calls = []

    def replay(*args, extras=(), include_originals=False):
        assert include_originals
        calls.append(extras)
        return files, receipt, report, local, originals, declaration

    monkeypatch.setattr(op.comparisonop, '_package', replay)
    args = ((None,)*6, root, result_pin)
    roster = op.roster_preview(*args, confirmed=True)
    assert roster['eligible_claim_occurrence_count'] == 2
    scope_args = (*args, evaluation.MODES[1], evaluation.TASKS[0], ['B002-Q001-C01'])
    spec = op.scope_preview(*scope_args, confirmed=True)
    spec_pin = op.digest(spec)
    spec_path = tmp_path/'scope.json'
    assert op.scope_retain(*scope_args, target=spec_path, expected=spec_pin, confirmed=True) == spec
    assert op.scope_retain(*scope_args, target=spec_path, expected=spec_pin, verify=True, confirmed=True) == spec
    package_args = (*args, spec_path, spec_pin, op.MAX_PACKAGE_BYTES)
    package_receipt = op.package_preview(*package_args, confirmed=True)
    target = tmp_path/'evaluation'
    assert op.package_retain(*package_args, target=target, expected=package_receipt[op.PIN],
                             confirmed=True) == package_receipt
    assert op.package_retain(*package_args, target=target, expected=package_receipt[op.PIN],
                             verify=True, confirmed=True) == package_receipt
    context = json.loads((target/op.CONTEXT).read_bytes())
    assert context['selected_claim_occurrence_count'] == 1
    assert context['claims'][0]['untrusted_claim_text'] == 'Different candidate interpretation.'
    assert context['claims'][0]['quotes'][0]['untrusted_quote_text'] == 'Alpha Å'
    assert b'Private human review reason.' not in (target/op.CONTEXT).read_bytes()
    assert b'not entailment' in (target/op.INSTRUCTIONS).read_bytes()
    with pytest.raises(ValueError):
        op.package_preview(*package_args)
    with pytest.raises(ValueError):
        op.package_preview(*package_args[:-1], 1, confirmed=True)
    for path in (spec_path, root/op.comparisonop.REPORT):
        raw = path.read_bytes()
        path.write_bytes(raw+b' ')
        try:
            with pytest.raises(ValueError):
                op.package_preview(*package_args, confirmed=True)
        finally:
            path.write_bytes(raw)
    assert calls


def test_reviewed_evaluation_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-reviewed-claim-evaluation', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


@pytest.fixture
def reviewed_evaluation_response_material(reviewed_claim_evaluation_material):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_reviewed_claim_evaluation_operator as eop
    from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_reviewed_claim_evaluation_response as response

    evaluation, local = reviewed_claim_evaluation_material
    spec = evaluation.scope(*local, mode=evaluation.MODES[1], task=evaluation.TASKS[1],
                            selected=['B002-Q001-C01', 'B002-Q001-C02'])
    files, receipt, value = eop.project(local, spec, evaluation.digest(spec), eop.MAX_PACKAGE_BYTES)
    pin = value[evaluation.PIN]
    supplied = response.blank(value, pin)
    supplied['claims'][0]['assessment'] = response.STATES[2]
    supplied['claims'][0]['items'] = [
        {'kind': response.KINDS[1], 'text': 'Request separately authorized primary records.',
         'evidence_references': ['E001', 'E002']},
        {'kind': response.KINDS[0], 'text': 'Missing source authentication.',
         'evidence_references': ['E001']},
    ]
    supplied['claims'][1]['assessment'] = response.STATES[1]
    supplied['claims'][1]['items'] = [
        {'kind': response.KINDS[0], 'text': 'Missing source authentication.',
         'evidence_references': ['E001']},
    ]
    return response, eop, files, receipt, value, pin, supplied


def test_reviewed_evaluation_response_schema_validation_and_exact_repeated_item_denominators(
        reviewed_evaluation_response_material, jsonschema_validator):
    response, eop, files, receipt, value, pin, supplied = reviewed_evaluation_response_material
    schema = response.schema(value, pin)
    jsonschema_validator.check_schema(schema)
    validator = jsonschema_validator(schema)
    validator.validate(supplied)
    assert not validator.is_valid(response.blank(value, pin))
    assert json.loads(files[eop.SCHEMA]) == schema
    assert receipt['response_schema_bytes_sha256'] == response.digest(schema)
    assert receipt['blank_response_bytes_sha256'] == response.digest(response.blank(value, pin))
    report = response.validate(value, pin, supplied, response.digest(supplied))
    assert report['selected_claim_occurrence_count'] == 2
    assert report['assessment_counts'] == dict(zip(response.STATES, (0, 1, 1)))
    assert report['untrusted_item_occurrence_count'] == 3
    assert report['distinct_exact_item_count'] == 2
    assert report['referenced_evidence_reference_count'] == 2
    assert report['exact_repeated_item_groups'][0]['evaluation_item_references'] == [
        'V001-I02', 'V002-I01']
    assert [row['original_claim_disposition'] for row in report['claims']] == list(response.evaluation.ELIGIBLE)
    assert all(report[field] is False for field in response.FALSE_FIELDS)
    assert all(row['verification_completed'] is False for row in report['items'])
    raw = response.canonical(report)
    assert b'Missing source authentication.' not in raw
    assert b'Request separately authorized primary records.' not in raw
    assert b'Private human review reason.' not in raw
    assert report == response.validate(value, pin, supplied, response.digest(supplied))


@pytest.mark.parametrize('bad', [
    'blank', 'wrong_context', 'wrong_pin', 'missing_claim', 'extra_claim', 'wrong_order',
    'wrong_alias', 'invalid_state', 'not_assessed_items', 'assessed_empty', 'too_many',
    'no_check', 'insufficient_with_check', 'invalid_kind', 'empty_text', 'long_text',
    'control_text', 'missing_refs', 'foreign_ref', 'cross_claim_ref', 'duplicate_ref',
    'unsorted_ref', 'duplicate_item', 'extra_item_key', 'extra_claim_key',
    'approved', 'executed', 'untrusted_false',
])
def test_reviewed_evaluation_response_refuses_implicit_approval_or_out_of_scope_proposals(
        reviewed_evaluation_response_material, bad):
    response, _, _, _, value, pin, original = reviewed_evaluation_response_material
    supplied = deepcopy(original)
    first, second = supplied['claims']
    item = first['items'][0]
    if bad == 'blank':
        supplied = response.blank(value, pin)
    elif bad == 'wrong_context':
        supplied['evaluation_context_sha256'] = '0'*64
    elif bad == 'missing_claim':
        supplied['claims'].pop()
    elif bad == 'extra_claim':
        supplied['claims'].append(deepcopy(second))
    elif bad == 'wrong_order':
        supplied['claims'].reverse()
    elif bad == 'wrong_alias':
        first['evaluation_reference'] = 'V999'
    elif bad == 'invalid_state':
        first['assessment'] = 'verified'
    elif bad == 'not_assessed_items':
        first['assessment'] = response.STATES[0]
    elif bad == 'assessed_empty':
        first['items'] = []
    elif bad == 'too_many':
        first['items'] = [dict(item, text='Item %d' % i) for i in range(6)]
    elif bad == 'no_check':
        first['items'].pop(0)
    elif bad == 'insufficient_with_check':
        first['assessment'] = response.STATES[1]
    elif bad == 'invalid_kind':
        item['kind'] = 'approve_claim'
    elif bad == 'empty_text':
        item['text'] = ''
    elif bad == 'long_text':
        item['text'] = 'x'*1001
    elif bad == 'control_text':
        item['text'] = 'bad\nline'
    elif bad == 'missing_refs':
        item['evidence_references'] = []
    elif bad == 'foreign_ref':
        item['evidence_references'] = ['E999']
    elif bad == 'cross_claim_ref':
        second['items'][0]['evidence_references'] = ['E002']
    elif bad == 'duplicate_ref':
        item['evidence_references'] = ['E001', 'E001']
    elif bad == 'unsorted_ref':
        item['evidence_references'].reverse()
    elif bad == 'duplicate_item':
        first['items'].append(deepcopy(item))
    elif bad == 'extra_item_key':
        item['verification_completed'] = True
    elif bad == 'extra_claim_key':
        first['approved'] = True
    elif bad == 'approved':
        supplied['approved'] = True
    elif bad == 'executed':
        supplied['execution_authorized'] = True
    elif bad == 'untrusted_false':
        supplied['output_is_untrusted_evaluation_proposal'] = False
    response_pin = '0'*64 if bad == 'wrong_pin' else response.digest(supplied)
    with pytest.raises(ValueError):
        response.validate(value, pin, supplied, response_pin)


@pytest.mark.parametrize('family', ['claims', 'items', 'exact_repeated_item_groups'])
def test_reviewed_evaluation_response_page_preserves_denominators(reviewed_evaluation_response_material, family):
    response, _, _, _, value, pin, supplied = reviewed_evaluation_response_material
    report = response.validate(value, pin, supplied, response.digest(supplied))
    page = response.page(report, report[response.PIN], family, 0, 1)
    assert page['rows'] == report[family][:1]
    assert page['selected_claim_occurrence_count'] == 2
    assert page['untrusted_item_occurrence_count'] == 3
    assert all(page[field] is False for field in response.FALSE_FIELDS)
    assert response.page(report, report[response.PIN], family, len(report[family]), 1)['rows'] == []
    with pytest.raises(ValueError):
        response.page(report, report[response.PIN], family, 0, 101)
    with pytest.raises(ValueError):
        response.page(report, '0'*64, family, 0, 1)


def test_reviewed_evaluation_raw_import_preserves_exact_bytes_and_private_summary(
        reviewed_evaluation_response_material, tmp_path, monkeypatch):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_reviewed_claim_evaluation_response_operator as op

    response, eop, files, receipt, value, pin, supplied = reviewed_evaluation_response_material
    tmp_path.chmod(0o700)
    root = tmp_path/'retained-evaluation'
    op.handoffop._write(root, files, eop.LIMITS, False)
    raw = json.dumps(supplied, indent=2, ensure_ascii=False).encode('utf-8')
    path = tmp_path/'raw-proposal.json'
    path.write_bytes(raw)
    path.chmod(0o600)
    raw_pin = sha256(raw).hexdigest()
    calls = []

    def replay(*args, extras=()):
        calls.append(extras)
        return files, receipt, value

    monkeypatch.setattr(eop, '_package', replay)
    args = ((None,)*6, root, receipt[eop.PIN], path, raw_pin, op.MAX_PACKAGE_BYTES)
    preview = op.preview(*args, confirmed=True)
    assert preview['selected_claim_occurrence_count'] == 2
    assert preview['untrusted_item_occurrence_count'] == 3
    assert not preview['raw_was_already_canonical']
    output = tmp_path/'import'
    assert op.retain(*args, target=output, expected=preview[op.PIN], confirmed=True) == preview
    assert op.retain(*args, target=output, expected=preview[op.PIN], verify=True,
                     confirmed=True) == preview
    assert (output/op.RAW).read_bytes() == raw
    assert (output/op.CANONICAL).read_bytes() == response.canonical(supplied)
    assert b'Missing source authentication.' not in (output/op.VALIDATION).read_bytes()
    assert str(tmp_path).encode() not in (output/op.RECEIPT).read_bytes()
    assert len(calls) == 3
    with pytest.raises(ValueError):
        op.preview(*args)
    with pytest.raises(ValueError):
        op.preview(*args[:-1], 1, confirmed=True)
    for artifact in (root/eop.SCHEMA, root/eop.WORKSHEET, path):
        original = artifact.read_bytes()
        artifact.write_bytes(original+b' ')
        try:
            with pytest.raises(ValueError):
                op.preview(*args, confirmed=True)
        finally:
            artifact.write_bytes(original)


@pytest.mark.parametrize('raw', [b'not JSON', b'{} trailing', b'{"a":1,"a":2}',
                                  b'{"x":NaN}', b'\xef\xbb\xbf{}'])
def test_reviewed_evaluation_import_refuses_malformed_raw_response(reviewed_evaluation_response_material, raw):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_reviewed_claim_evaluation_response_operator as op

    _, eop, _, receipt, value, pin, _ = reviewed_evaluation_response_material
    with pytest.raises(ValueError):
        op.project(value, pin, receipt[eop.PIN], receipt['response_schema_bytes_sha256'],
                   receipt['blank_response_bytes_sha256'], raw, sha256(raw).hexdigest(),
                   op.MAX_PACKAGE_BYTES)


def test_reviewed_evaluation_response_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-reviewed-claim-evaluation-response', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()
