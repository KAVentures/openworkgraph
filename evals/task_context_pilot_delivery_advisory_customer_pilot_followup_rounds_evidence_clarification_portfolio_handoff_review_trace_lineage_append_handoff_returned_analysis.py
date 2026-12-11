"""Structured external analysis of explicitly scoped returned evidence.

Exact quote matching is byte verification, not entailment or truth.
Metadata-only contexts cannot carry candidate interpretations. All
model text remains untrusted, and no response author is authenticated.
"""
from collections import Counter
from hashlib import sha256

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_analysis as analysis
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_manual_evidence_handoff as handoff
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_questions as questions
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SPEC = 'openworkgraph.delivery-advisory-returned-evidence-analysis-response.v1'
FORMAT = 'openworkgraph.delivery-advisory-returned-evidence-analysis-validation.v1'
PIN = 'advisory_returned_evidence_analysis_validation_sha256'
PAGE_FORMAT = 'openworkgraph.delivery-advisory-returned-evidence-analysis-validation-page.v1'
PAGE_PIN = 'advisory_returned_evidence_analysis_validation_page_sha256'
STATES = ('not_assessed', 'insufficient_context', 'candidate_interpretation_provided')
KINDS = ('limitation', 'followup_question', 'candidate_interpretation')
MAX_CLAIMS_PER_QUESTION = 5
MAX_CITATIONS_PER_CLAIM = 4
MAX_QUOTE_BYTES = 1000
MAX_RESPONSE_BYTES = analysis.MAX_RESPONSE_BYTES
MAX_BYTES = 2 * 1024 * 1024
MAX_SCHEMA_BYTES = 1024 * 1024
FALSE_FIELDS = tuple(dict.fromkeys((*questions.FALSE_FIELDS,
    'model_interpretation_entailed_by_quote_verified', 'model_claim_semantically_verified',
    'model_author_identity_authenticated', 'claim_approved', 'sufficiency_verified',
    'original_question_answered_by_owg', 'model_text_in_validation_summary',
    'quote_text_in_validation_summary', 'independent_source_corroboration_verified',
    'model_output_executed', 'business_action_authorized')))
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _context(value, expected):
    lineage._sealed(value, questions.PIN, expected, questions.FORMAT)
    require(all(value.get(key) is False for key in questions.FALSE_FIELDS)
            and value['disclosure_mode'] in handoff.MODES
            and value['verification_level'] == 'retained_artifact_byte_integrity_only'
            and value['explicit_scope_is_not_distribution_permission'] is True
            and value['unselected_evidence_and_memberships_not_copied'] is True,
            'Exact nonauthorizing retained human question context required')
    rows = value['evidence']
    require(isinstance(rows, list) and 1 <= len(rows) <= handoff.MAX_RANGES
            and len(rows) == value['selected_evidence_reference_count'],
            'Exact bounded selected evidence roster required')
    evidence = {}
    total = 0
    for row in rows:
        alias = row['evidence_reference']
        require(type(alias) is str and len(alias) == 4 and alias.startswith('E')
                and alias[1:].isascii() and alias[1:].isdigit()
                and 1 <= int(alias[1:]) <= handoff.MAX_RANGES
                and alias not in evidence
                and row['source_authentication_verified'] is False
                and row['evidence_sufficiency_verified'] is False
                and row['execution_authorized'] is False,
                'Exact nonauthorizing selected evidence identity required')
        refs = row['selected_collection_references']
        require(isinstance(refs, list) and bool(refs)
                and all(type(ref) is str for ref in refs) and refs == sorted(set(refs)),
                'Distinct selected evidence memberships required')
        text = row['untrusted_exact_excerpt_text']
        length = matrix.integer(row['selected_excerpt_byte_count'], 0, handoff.MAX_RANGE_BYTES)
        if value['disclosure_mode'] == handoff.MODES[0]:
            require(text is None and length == 0 and row['selected_excerpt_bytes_sha256'] is None,
                    'Metadata-only evidence must have no excerpt bytes')
        else:
            require(type(text) is str and len(text.encode('utf-8')) == length
                    and sha256(text.encode('utf-8')).hexdigest() == row['selected_excerpt_bytes_sha256'],
                    'Exact selected UTF-8 excerpt bytes differ')
            require(handoff._excerpt(text.encode('utf-8'), 0, length)[0] == text,
                    'Exact excerpt text policy differs')
        total += length
        evidence[alias] = row
    require(list(evidence) == sorted(evidence) and total == value['selected_excerpt_byte_count']
            and total <= handoff.MAX_SELECTED_BYTES,
            'Exact selected evidence order and byte denominator required')
    roster = value['questions']
    require(isinstance(roster, list) and 1 <= len(roster) <= questions.MAX_QUESTIONS
            and len(roster) == value['question_count'],
            'Exact ordered selected human question roster required')
    by_alias, memberships, items = {}, set(), set()
    for ordinal, row in enumerate(roster, 1):
        alias = 'Q%03d' % ordinal
        item = row['collection_reference']
        require(row['question_reference'] == alias and type(item) is str
                and item not in items and row['question_is_private_analysis_only'] is True
                and row['execution_authorized'] is False,
                'Exact nonauthorizing selected human question required')
        analysis._text(row['human_question'])
        refs = row['evidence_references']
        require(isinstance(refs, list) and 1 <= len(refs) <= questions.MAX_REFERENCES
                and all(type(ref) is str and ref in evidence and
                        item in evidence[ref]['selected_collection_references'] for ref in refs)
                and refs == sorted(set(refs)),
                'Exact ordered question-local evidence reference roster required')
        items.add(item)
        memberships.update((ref, item) for ref in refs)
        by_alias[alias] = row
    require(memberships == {(ref, item) for ref, row in evidence.items()
                            for item in row['selected_collection_references']}
            and len(memberships) == value['question_evidence_membership_count'],
            'Exact question-local selected membership denominator differs')
    return by_alias, evidence


def blank(value, expected):
    by_alias, _ = _context(value, expected)
    return {
        'format': SPEC, 'question_context_sha256': expected,
        'questions': [{'question_reference': alias, 'assessment': None, 'claims': []}
                      for alias in by_alias],
        'output_is_untrusted_model_analysis': True, 'execution_authorized': False,
    }


def _citation(citation, evidence, allowed):
    matrix.exact(citation, ('evidence_reference', 'start_byte', 'end_byte_exclusive', 'quote'))
    ref = citation['evidence_reference']
    require(type(ref) is str and ref in allowed and ref in evidence,
            'Exact question-local evidence reference required for quote')
    text = evidence[ref]['untrusted_exact_excerpt_text']
    require(type(text) is str, 'Metadata-only evidence cannot be quoted')
    raw = text.encode('utf-8')
    start = matrix.integer(citation['start_byte'], 0, len(raw)-1)
    end = matrix.integer(citation['end_byte_exclusive'], start+1, len(raw))
    excerpt = raw[start:end]
    require(len(excerpt) <= MAX_QUOTE_BYTES and type(citation['quote']) is str
            and citation['quote'].encode('utf-8') == excerpt
            and any(not char.isspace() for char in citation['quote']),
            'Exact nonempty bounded quoted UTF-8 bytes required')
    # A decoded substring must itself be valid UTF-8; a split multibyte
    # sequence cannot match the UTF-8 encoding of any valid string.
    return (ref, start, end), {
        'evidence_reference': ref, 'start_byte': start, 'end_byte_exclusive': end,
        'quote_byte_count': len(excerpt), 'quote_bytes_sha256': sha256(excerpt).hexdigest(),
        'quote_bytes_match_retained_excerpt': True, 'semantic_entailment_verified': False,
    }


def _claim(claim, mode, evidence, allowed):
    matrix.exact(claim, ('kind', 'text', 'evidence_references', 'quotes'))
    kind = claim['kind']
    require(kind in KINDS, 'Explicit bounded model claim category required')
    analysis._text(claim['text'])
    refs = claim['evidence_references']
    require(isinstance(refs, list) and 1 <= len(refs) <= questions.MAX_REFERENCES
            and all(type(ref) is str and ref in allowed for ref in refs)
            and refs == sorted(set(refs)),
            'Distinct ordered question-local evidence references required')
    citations = claim['quotes']
    require(isinstance(citations, list) and len(citations) <= MAX_CITATIONS_PER_CLAIM,
            'Explicit bounded exact quote roster required')
    if mode == handoff.MODES[0]:
        require(kind != KINDS[2] and not citations,
                'Metadata-only context cannot support excerpt-based candidate interpretations or quotes')
    if kind == KINDS[2]:
        require(bool(citations), 'Candidate interpretation requires at least one exact quoted excerpt')
    keys, validated = [], []
    for citation in citations:
        key, row = _citation(citation, evidence, refs)
        keys.append(key)
        validated.append(row)
    require(keys == sorted(set(keys)), 'Exact distinct ordered citation byte ranges required')
    for first, second in zip(keys, keys[1:]):
        require(first[0] != second[0] or second[1] >= first[2],
                'Overlapping quote ranges within one claim refused')
    if kind == KINDS[2]:
        require({row['evidence_reference'] for row in validated} == set(refs),
                'Every reference in a candidate interpretation requires an exact quote')
    return kind, refs, validated


def validate(value, expected, response, response_pin):
    by_alias, evidence = _context(value, expected)
    matrix.exact(response, ('format', 'question_context_sha256', 'questions',
                            'output_is_untrusted_model_analysis', 'execution_authorized'))
    require(matrix.pin(response_pin) and digest(response) == response_pin
            and response['format'] == SPEC and response['question_context_sha256'] == expected
            and response['output_is_untrusted_model_analysis'] is True
            and response['execution_authorized'] is False
            and len(canonical(response)) <= MAX_RESPONSE_BYTES,
            'Exact independently retained nonauthorizing model analysis required')
    rows = response['questions']
    require(isinstance(rows, list) and len(rows) == len(by_alias),
            'Every selected human question must have explicit model assessment')
    counts, categories, references = Counter(), Counter(), Counter()
    claims, question_rows, repeated = [], [], {}
    for alias, item in zip(by_alias, rows):
        matrix.exact(item, ('question_reference', 'assessment', 'claims'))
        state, supplied = item['assessment'], item['claims']
        require(item['question_reference'] == alias and state in STATES
                and isinstance(supplied, list) and len(supplied) <= MAX_CLAIMS_PER_QUESTION,
                'Exact ordered question assessment and bounded model claims required')
        if state == STATES[0]:
            require(not supplied, 'Not-assessed question cannot carry model claims')
        else:
            require(bool(supplied), 'Explicit assessed question requires claims')
        if value['disclosure_mode'] == handoff.MODES[0]:
            require(state != STATES[2], 'Metadata-only context cannot support candidate interpretations')
        local, seen = Counter(), set()
        for ordinal, claim in enumerate(supplied, 1):
            kind, refs, citations = _claim(claim, value['disclosure_mode'], evidence,
                                            by_alias[alias]['evidence_references'])
            pin = digest(claim)
            require(pin not in seen, 'Duplicate exact model claim within one question refused')
            seen.add(pin)
            if state == STATES[1]:
                require(kind != KINDS[2], 'Insufficient-context assessment cannot include candidate interpretation')
            local[kind] += 1
            references.update(refs)
            reference = '%s-C%02d' % (alias, ordinal)
            repeated.setdefault(pin, []).append(reference)
            claims.append({
                'claim_reference': reference, 'question_reference': alias,
                'collection_reference': by_alias[alias]['collection_reference'],
                'claim_kind': kind, 'exact_untrusted_claim_sha256': pin,
                'referenced_evidence_aliases': refs, 'exact_quote_count': len(citations),
                'quotes': citations, 'semantic_correctness_verified': False,
                'claim_is_untrusted_model_output': True, 'execution_authorized': False,
            })
        if state == STATES[2]:
            require(local[KINDS[2]] > 0, 'Candidate assessment must contain a candidate interpretation')
        counts[state] += 1
        categories.update(local)
        question_rows.append({
            'question_reference': alias, 'collection_reference': by_alias[alias]['collection_reference'],
            'assessment': state, 'untrusted_claim_count': len(supplied),
            'claim_kind_counts': {kind: local[kind] for kind in KINDS},
            'exact_question_response_sha256': digest(item),
            'question_semantically_answered_or_resolved_verified': False,
        })
    groups = [{'exact_untrusted_claim_sha256': pin, 'claim_references': refs,
               'claim_occurrence_count': len(refs), 'independent_corroboration_verified': False}
              for pin, refs in repeated.items() if len(refs) > 1]
    result = {
        'format': FORMAT, 'question_context_sha256': expected,
        'canonical_untrusted_model_response_sha256': response_pin,
        'disclosure_mode': value['disclosure_mode'],
        'original_selected_collection_count': value['original_selected_collection_count'],
        'handoff_collection_item_count': value['handoff_collection_item_count'],
        'selected_human_question_count': len(by_alias),
        'handoff_collection_items_without_question_count': value['handoff_collection_items_without_question_count'],
        'question_assessment_counts': {state: counts[state] for state in STATES},
        'untrusted_claim_count': len(claims), 'distinct_exact_untrusted_claim_count': len(repeated),
        'claim_kind_counts': {kind: categories[kind] for kind in KINDS},
        'exact_quote_occurrence_count': sum(row['exact_quote_count'] for row in claims),
        'exact_quote_byte_membership_count': sum(quote['quote_byte_count'] for row in claims for quote in row['quotes']),
        'selected_evidence_reference_count': len(evidence),
        'referenced_distinct_evidence_count': len(references),
        'unused_selected_evidence_reference_count': len(evidence)-len(references),
        'questions': question_rows, 'claims': claims, 'exact_repeated_claim_groups': groups,
        'every_selected_question_explicitly_accounted_for': True,
        'every_supplied_quote_matches_exact_retained_bytes': True,
        'zero_quotes_does_not_establish_semantic_verification': True,
        'quote_byte_memberships_not_distinct_source_bytes': True,
        'separate_human_review_and_source_verification_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private returned analysis validation exceeds byte budget')
    return result


def page(report, expected, family, offset, limit):
    lineage._sealed(report, PIN, expected, FORMAT)
    require(all(report.get(key) is False for key in FALSE_FIELDS),
            'Exact nonauthorizing returned analysis validation required')
    require(family in ('questions', 'claims', 'exact_repeated_claim_groups'),
            'Explicit analysis page family required')
    rows = report[family]
    require(isinstance(rows, list) and len(rows) <= questions.MAX_QUESTIONS*MAX_CLAIMS_PER_QUESTION,
            'Exact bounded validation page roster required')
    count = len(rows)
    matrix.integer(offset, 0, count)
    matrix.integer(limit, 1, 100)
    end = min(offset+limit, count)
    result = {
        'format': PAGE_FORMAT, 'returned_analysis_validation_sha256': expected, 'family': family,
        'offset': offset, 'limit': limit, 'original_row_count': count,
        'returned_row_count': end-offset, 'remaining_row_count': count-end,
        'next_offset': end if end < count else None, 'rows': rows[offset:end],
        'selected_human_question_count': report['selected_human_question_count'],
        'untrusted_claim_count': report['untrusted_claim_count'],
        'exact_quote_occurrence_count': report['exact_quote_occurrence_count'],
        'selected_evidence_reference_count': report['selected_evidence_reference_count'],
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PAGE_PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private returned analysis page exceeds byte budget')
    return result


def _object(properties):
    return {'type': 'object', 'properties': properties, 'required': list(properties),
            'additionalProperties': False}


def _array(items, minimum, maximum, unique=False):
    result = {'type': 'array', 'items': items, 'minItems': minimum, 'maxItems': maximum}
    if unique:
        result['uniqueItems'] = True
    return result


def _enum(values):
    return {'type': 'string', 'enum': list(values)}


def schema(value, expected):
    by_alias, evidence = _context(value, expected)
    metadata = value['disclosure_mode'] == handoff.MODES[0]
    items = []
    for alias, row in by_alias.items():
        refs = row['evidence_references']
        quote_options = []
        if not metadata:
            for ref in refs:
                count = evidence[ref]['selected_excerpt_byte_count']
                quote_options.append(_object({
                    'evidence_reference': {'const': ref},
                    'start_byte': {'type': 'integer', 'minimum': 0, 'maximum': count-1},
                    'end_byte_exclusive': {'type': 'integer', 'minimum': 1, 'maximum': count},
                    'quote': {'type': 'string', 'minLength': 1, 'maxLength': MAX_QUOTE_BYTES},
                }))
        claim = _object({
            'kind': _enum(KINDS[:2] if metadata else KINDS),
            'text': {'type': 'string', 'minLength': 1, 'maxLength': analysis.MAX_TEXT_CHARS},
            'evidence_references': _array(_enum(refs), 1, questions.MAX_REFERENCES, unique=True),
            'quotes': _array(False if metadata else {'oneOf': quote_options},
                             0, 0 if metadata else MAX_CITATIONS_PER_CLAIM, unique=True),
        })
        if not metadata:
            claim['allOf'] = [{
                'if': {'properties': {'kind': {'const': KINDS[2]}}},
                'then': {'properties': {'quotes': {'minItems': 1}}},
            }]
        item = _object({
            'question_reference': {'const': alias},
            'assessment': _enum(STATES[:2] if metadata else STATES),
            'claims': _array(claim, 0, MAX_CLAIMS_PER_QUESTION, unique=True),
        })
        item['allOf'] = [
            {'if': {'properties': {'assessment': {'const': STATES[0]}}},
             'then': {'properties': {'claims': {'maxItems': 0}}}},
            {'if': {'properties': {'assessment': {'const': STATES[1]}}},
             'then': {'properties': {'claims': {'minItems': 1, 'items': {
                 'properties': {'kind': _enum(KINDS[:2])}}}}}},
        ]
        if not metadata:
            item['allOf'].append({
                'if': {'properties': {'assessment': {'const': STATES[2]}}},
                'then': {'properties': {'claims': {'minItems': 1, 'contains': {
                    'properties': {'kind': {'const': KINDS[2]}}}}}},
            })
        items.append(item)
    result = _object({
        'format': {'const': SPEC}, 'question_context_sha256': {'const': expected},
        'questions': {'type': 'array', 'prefixItems': items, 'items': False,
                      'minItems': len(items), 'maxItems': len(items)},
        'output_is_untrusted_model_analysis': {'const': True}, 'execution_authorized': {'const': False},
    })
    result.update({
        '$schema': 'https://json-schema.org/draft/2020-12/schema',
        'title': 'OWG selected returned evidence analysis',
        'description': 'Structural schema only. Local validation must independently check exact quote bytes, '
                       'offset relationships, item-local membership, ordering, Unicode and byte limits. '
                       'Model interpretation remains untrusted.',
    })
    require(len(canonical(result)) <= MAX_SCHEMA_BYTES, 'Private analysis response schema exceeds byte budget')
    return result
