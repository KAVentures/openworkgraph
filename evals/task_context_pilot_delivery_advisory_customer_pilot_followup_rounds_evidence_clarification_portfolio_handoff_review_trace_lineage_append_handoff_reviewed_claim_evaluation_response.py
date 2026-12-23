"""Structured untrusted verification proposals against an exact reviewed handoff.

The output cannot declare a claim verified, choose a winner, approve
an action, or provide an executable instruction. Text is retained as
untrusted data for separate human review. Only exact selected claim
occurrences and their previously selected evidence aliases are in scope.
"""
from collections import Counter

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_reviewed_claim_evaluation as evaluation
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_analysis as text_policy
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SPEC = 'openworkgraph.delivery-advisory-reviewed-claim-evaluation-response.v1'
FORMAT = 'openworkgraph.delivery-advisory-reviewed-claim-evaluation-validation.v1'
PIN = 'advisory_reviewed_claim_evaluation_validation_sha256'
PAGE = 'openworkgraph.delivery-advisory-reviewed-claim-evaluation-validation-page.v1'
PAGE_PIN = 'advisory_reviewed_claim_evaluation_validation_page_sha256'
STATES = ('not_assessed', 'insufficient_context', 'verification_plan_proposed')
KINDS = ('missing_information', 'independent_source_check', 'scope_or_authorization_check',
         'comparison_or_reconciliation_check', 'unresolved_limit')
PLAN_KINDS = KINDS[1:4]
MAX_ITEMS = 5
MAX_REFERENCES = 12
MAX_RESPONSE_BYTES = text_policy.MAX_RESPONSE_BYTES
MAX_SCHEMA_BYTES = 2 * 1024 * 1024
MAX_BYTES = 2 * 1024 * 1024
FALSE_FIELDS = (*evaluation.FALSE_FIELDS, 'evaluator_identity_authenticated',
                'evaluation_proposal_semantically_verified', 'proposal_executed',
                'proposed_source_access_authorized', 'verification_completed',
                'original_claim_disposition_changed', 'proposal_text_in_summary',
                'independent_evaluator_verified')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _context(value, expected):
    body = dict(value)
    actual = body.pop(evaluation.PIN, None)
    require(matrix.pin(expected) and actual == expected and digest(body) == expected
            and value['format'] == evaluation.FORMAT
            and all(value.get(field) is False for field in evaluation.FALSE_FIELDS)
            and value['disclosure_mode'] in evaluation.MODES and value['evaluation_task'] in evaluation.TASKS
            and value['separate_human_privacy_review_required_before_distribution'] is True,
            'Exact nonauthorizing reviewed claim evaluation context required')
    rows = value['claims']
    evidence = value['evidence']
    require(isinstance(rows, list) and 1 <= len(rows) == value['selected_claim_occurrence_count'] <= evaluation.MAX_CLAIMS
            and isinstance(evidence, list) and len(evidence) == value['selected_evidence_reference_count'],
            'Exact bounded selected evaluation roster required')
    evidence_refs = set()
    for row in evidence:
        ref = row['evidence_reference']
        require(type(ref) is str and ref not in evidence_refs and row['full_excerpt_included'] is False
                and row['source_authentication_verified'] is False,
                'Exact nonauthorizing evaluation evidence identity required')
        evidence_refs.add(ref)
    claims = {}
    original_refs = set()
    seen_evidence = set()
    for ordinal, row in enumerate(rows, 1):
        ref = 'V%03d' % ordinal
        refs = row['referenced_evidence_aliases']
        original = row['comparison_claim_reference']
        require(row['evaluation_reference'] == ref and original not in original_refs
                and row['disposition'] in evaluation.ELIGIBLE and row['claim_approved'] is False
                and matrix.pin(row['exact_untrusted_claim_sha256'])
                and isinstance(refs, list) and 1 <= len(refs) <= MAX_REFERENCES
                and all(type(alias) is str and alias in evidence_refs for alias in refs)
                and refs == sorted(set(refs)),
                'Exact ordered selected claim and claim-local evidence roster required')
        original_refs.add(original)
        seen_evidence.update(refs)
        claims[ref] = row
    require(seen_evidence == evidence_refs, 'Selected claim evidence roster differs')
    return claims


def blank(value, expected):
    claims = _context(value, expected)
    return {
        'format': SPEC, 'evaluation_context_sha256': expected,
        'claims': [{'evaluation_reference': ref, 'assessment': None, 'items': []} for ref in claims],
        'output_is_untrusted_evaluation_proposal': True, 'execution_authorized': False,
    }


def _object(properties):
    return {'type': 'object', 'properties': properties, 'required': list(properties),
            'additionalProperties': False}


def schema(value, expected):
    claims = _context(value, expected)
    items = []
    for ref, row in claims.items():
        proposal = _object({
            'kind': {'enum': list(KINDS)},
            'text': {'type': 'string', 'minLength': 1, 'maxLength': text_policy.MAX_TEXT_CHARS},
            'evidence_references': {'type': 'array', 'minItems': 1,
                                    'maxItems': len(row['referenced_evidence_aliases']), 'uniqueItems': True,
                                    'items': {'enum': row['referenced_evidence_aliases']}},
        })
        item = _object({
            'evaluation_reference': {'const': ref},
            'assessment': {'enum': list(STATES)},
            'items': {'type': 'array', 'maxItems': MAX_ITEMS, 'items': proposal, 'uniqueItems': True},
        })
        item['allOf'] = [
            {'if': {'properties': {'assessment': {'const': STATES[0]}}},
             'then': {'properties': {'items': {'maxItems': 0}}}},
            {'if': {'properties': {'assessment': {'const': STATES[1]}}},
             'then': {'properties': {'items': {'minItems': 1, 'items': {
                 'properties': {'kind': {'enum': [KINDS[0], KINDS[-1]]}}}}}}},
            {'if': {'properties': {'assessment': {'const': STATES[2]}}},
             'then': {'properties': {'items': {'minItems': 1, 'contains': {
                 'properties': {'kind': {'enum': list(PLAN_KINDS)}}, 'required': ['kind']}}}}},
        ]
        items.append(item)
    result = _object({
        'format': {'const': SPEC}, 'evaluation_context_sha256': {'const': expected},
        'claims': {'type': 'array', 'minItems': len(items), 'maxItems': len(items),
                   'prefixItems': items, 'items': False},
        'output_is_untrusted_evaluation_proposal': {'const': True},
        'execution_authorized': {'const': False},
    })
    result['$schema'] = 'https://json-schema.org/draft/2020-12/schema'
    require(len(canonical(result)) <= MAX_SCHEMA_BYTES, 'Private evaluation schema exceeds byte budget')
    return result


def _counts(values, allowed):
    counts = Counter(values)
    require(set(counts) <= set(allowed), 'Unsupported evaluation proposal category')
    return {key: counts[key] for key in allowed}


def validate(value, expected, response, response_pin):
    selected = _context(value, expected)
    matrix.exact(response, ('format', 'evaluation_context_sha256', 'claims',
                            'output_is_untrusted_evaluation_proposal', 'execution_authorized'))
    require(matrix.pin(response_pin) and digest(response) == response_pin and response['format'] == SPEC
            and response['evaluation_context_sha256'] == expected
            and response['output_is_untrusted_evaluation_proposal'] is True
            and response['execution_authorized'] is False
            and len(canonical(response)) <= MAX_RESPONSE_BYTES,
            'Exact independently retained nonauthorizing evaluation response required')
    rows = response['claims']
    require(isinstance(rows, list) and len(rows) == len(selected),
            'Every selected claim occurrence requires explicit evaluator assessment')
    claim_rows, item_rows, exact_groups = [], [], {}
    for ref, row in zip(selected, rows):
        matrix.exact(row, ('evaluation_reference', 'assessment', 'items'))
        state, supplied = row['assessment'], row['items']
        require(row['evaluation_reference'] == ref and state in STATES
                and isinstance(supplied, list) and len(supplied) <= MAX_ITEMS,
                'Exact ordered selected occurrence and bounded evaluation items required')
        require((state == STATES[0]) == (not supplied),
                'Not assessed requires no items; other assessments require explicit items')
        seen, local = set(), []
        for ordinal, item in enumerate(supplied, 1):
            matrix.exact(item, ('kind', 'text', 'evidence_references'))
            kind, refs = item['kind'], item['evidence_references']
            require(kind in KINDS and (state != STATES[1] or kind in (KINDS[0], KINDS[-1])),
                    'Explicit assessment-compatible untrusted proposal category required')
            text_policy._text(item['text'])
            require(isinstance(refs, list) and 1 <= len(refs) <= MAX_REFERENCES
                    and all(type(alias) is str and alias in selected[ref]['referenced_evidence_aliases'] for alias in refs)
                    and refs == sorted(set(refs)), 'Distinct ordered claim-local evidence references required')
            pin = digest(item)
            require(pin not in seen, 'Duplicate exact item within selected occurrence refused')
            seen.add(pin)
            item_ref = '%s-I%02d' % (ref, ordinal)
            exact_groups.setdefault(pin, []).append(item_ref)
            local.append(kind)
            item_rows.append({
                'evaluation_item_reference': item_ref, 'evaluation_reference': ref,
                'original_comparison_claim_reference': selected[ref]['comparison_claim_reference'],
                'kind': kind, 'exact_untrusted_item_sha256': pin, 'evidence_references': refs,
                'is_untrusted_proposed_verification_not_result': True,
                'verification_completed': False, 'execution_authorized': False,
            })
        if state == STATES[2]:
            require(any(kind in PLAN_KINDS for kind in local),
                    'Proposed verification plan requires at least one explicit proposed check')
        claim_rows.append({
            'evaluation_reference': ref,
            'original_comparison_claim_reference': selected[ref]['comparison_claim_reference'],
            'original_claim_disposition': selected[ref]['disposition'], 'assessment': state,
            'exact_evaluation_assessment_sha256': digest(row), 'untrusted_item_count': len(local),
            'item_kind_counts': _counts(local, KINDS),
            'original_claim_disposition_changed': False, 'original_claim_verified': False,
        })
    repeated = [{
        'exact_untrusted_item_sha256': pin, 'evaluation_item_references': refs,
        'item_occurrence_count': len(refs), 'independent_corroboration_verified': False,
    } for pin, refs in exact_groups.items() if len(refs) > 1]
    result = {
        'format': FORMAT, 'evaluation_context_sha256': expected,
        'canonical_untrusted_response_sha256': response_pin, 'review_sha256': value['review_sha256'],
        'disclosure_mode': value['disclosure_mode'], 'evaluation_task': value['evaluation_task'],
        'original_claim_occurrence_count': value['original_claim_occurrence_count'],
        'eligible_claim_occurrence_count': value['eligible_claim_occurrence_count'],
        'selected_claim_occurrence_count': len(selected),
        'omitted_eligible_claim_occurrence_count': value['omitted_eligible_claim_occurrence_count'],
        'assessment_counts': _counts((row['assessment'] for row in claim_rows), STATES),
        'untrusted_item_occurrence_count': len(item_rows), 'distinct_exact_item_count': len(exact_groups),
        'item_kind_counts': _counts((row['kind'] for row in item_rows), KINDS),
        'selected_evidence_reference_count': value['selected_evidence_reference_count'],
        'referenced_evidence_reference_count': len({ref for row in item_rows for ref in row['evidence_references']}),
        'claims': claim_rows, 'items': item_rows, 'exact_repeated_item_groups': repeated,
        'every_selected_occurrence_explicitly_accounted_for': True,
        'no_new_source_or_quote_evidence_accepted': True,
        'separate_human_review_and_independent_source_access_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private evaluation validation exceeds byte budget')
    return result


def page(report, expected, family, offset, limit):
    body = dict(report)
    actual = body.pop(PIN, None)
    require(matrix.pin(expected) and actual == expected and digest(body) == expected
            and report['format'] == FORMAT and all(report.get(field) is False for field in FALSE_FIELDS),
            'Exact nonauthorizing evaluation validation report required')
    require(family in ('claims', 'items', 'exact_repeated_item_groups'), 'Explicit evaluation page family required')
    rows = report[family]
    require(isinstance(rows, list) and len(rows) <= evaluation.MAX_CLAIMS*MAX_ITEMS,
            'Bounded evaluation validation roster required')
    count = len(rows)
    matrix.integer(offset, 0, count)
    matrix.integer(limit, 1, 100)
    end = min(offset+limit, count)
    result = {
        'format': PAGE, 'evaluation_validation_sha256': expected, 'family': family,
        'offset': offset, 'limit': limit, 'original_row_count': count,
        'returned_row_count': end-offset, 'remaining_row_count': count-end,
        'next_offset': end if end < count else None, 'rows': rows[offset:end],
        'selected_claim_occurrence_count': report['selected_claim_occurrence_count'],
        'untrusted_item_occurrence_count': report['untrusted_item_occurrence_count'],
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PAGE_PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private evaluation page exceeds byte budget')
    return result
