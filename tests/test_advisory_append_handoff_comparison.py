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
