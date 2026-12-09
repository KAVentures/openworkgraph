"""Structured, untrusted evidence-plan proposals for an exact follow-up worklist.

The external AI may propose what evidence would be useful and how a
human could review it. It cannot claim that any evidence was collected,
verified or authorized. Every selected worklist item requires an
explicit status, and every proposed request cites only that item's
original retained evidence aliases. No provider or source system is
contacted by these validators.
"""
from collections import Counter

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_analysis as analysis
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_followup as followup
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-clarification-append-followup-evidence-plan.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-append-followup-evidence-plan-validation.v1'
PIN = 'advisory_customer_pilot_clarification_append_followup_evidence_plan_validation_sha256'
PAGE_FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-append-followup-evidence-plan-page.v1'
PAGE_PIN = 'advisory_customer_pilot_clarification_append_followup_evidence_plan_page_sha256'
STATES = ('not_assessed', 'clarification_required', 'evidence_plan_provided')
KINDS = ('human_clarification', 'source_record', 'company_policy_or_authorization',
         'representative_work_example', 'exception_or_failure_example',
         'independent_outcome_observation', 'other_evidence_unknown')
ACCESS_CLASSES = ('human_supplied_only', 'read_only_if_separately_authorized',
                  'unknown_requires_human_review')
MAX_REQUESTS_PER_ITEM = 4
MAX_REQUESTS = followup.MAX_SELECTED * MAX_REQUESTS_PER_ITEM
MAX_REFS = analysis.MAX_REFERENCES_PER_CLAIM
MAX_RESPONSE_BYTES = analysis.MAX_RESPONSE_BYTES
MAX_BYTES = 1024 * 1024
MAX_SCHEMA_BYTES = 1024 * 1024
REQUEST_FIELDS = ('request_kind', 'question', 'desired_evidence', 'proposed_access_class', 'references')
FALSE_FIELDS = tuple(dict.fromkeys((*followup.FALSE_FIELDS,
    'new_model_text_semantically_verified', 'request_relevance_verified',
    'request_feasibility_verified', 'source_availability_verified', 'request_scope_authorized',
    'source_queries_executed', 'evidence_requests_sent', 'actual_evidence_retrieved',
    'human_review_completed', 'proposal_automatically_approved', 'proposal_executed',
    'model_author_identity_authenticated', 'model_text_included_in_validation_summary',
    'execution_plan_generated', 'external_distribution_authorized')))
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _context(worklist, expected):
    lineage._sealed(worklist, followup.PIN, expected, followup.FORMAT)
    require(all(worklist.get(key) is False for key in followup.FALSE_FIELDS)
            and worklist['verification_level'] == 'retained_artifact_integrity_only'
            and worklist['disclosure_mode'] in followup.MODES
            and worklist['scope_is_not_distribution_permission'] is True
            and worklist['only_cited_evidence_alias_details_included'] is True,
            'Exact nonauthorizing retained follow-up worklist required')
    refs = worklist['reference_roster']
    require(isinstance(refs, list) and 1 <= len(refs) <= followup.handoff.MAX_REFERENCES
            and all(type(ref) is str and bool(ref) for ref in refs)
            and len(refs) == len(set(refs)) == worklist['selected_evidence_reference_count'],
            'Exact selected evidence alias roster required')
    evidence = worklist['evidence']
    require(isinstance(evidence, list) and [row['reference'] for row in evidence] == refs,
            'Exact selected evidence detail roster required')
    rows = worklist['followup_items']
    selected = matrix.integer(worklist['selected']['claim_occurrence_count'], 1, followup.MAX_SELECTED)
    original = matrix.integer(worklist['original']['claim_occurrence_count'], selected, followup.compare.MAX_CLAIMS)
    require(isinstance(rows, list) and len(rows) == selected
            and worklist['omitted']['claim_occurrence_count'] == original - selected,
            'Exact original, selected and omitted follow-up occurrence denominator required')
    by_alias, seen_claims, used_refs = {}, set(), set()
    for ordinal, row in enumerate(rows, 1):
        alias = 'F%03d' % ordinal
        require(row['followup_reference'] == alias
                and row['original_claim_reference'] not in seen_claims
                and row['human_disposition'] in followup.ELIGIBLE
                and row['business_approval_granted'] is False
                and row['execution_authorized'] is False,
                'Exact nonauthorizing selected follow-up occurrence required')
        seen_claims.add(row['original_claim_reference'])
        local = row['referenced_evidence_aliases']
        require(isinstance(local, list) and 1 <= len(local) <= MAX_REFS
                and all(type(ref) is str and ref in refs for ref in local)
                and len(local) == len(set(local)),
                'Distinct exact item-local retained evidence aliases required')
        used_refs.update(local)
        by_alias[alias] = tuple(local)
    require(used_refs == set(refs), 'Exact selected evidence usage roster differs')
    return by_alias


def blank(worklist, expected):
    by_alias = _context(worklist, expected)
    return {
        'format': SPEC, 'followup_worklist_sha256': expected,
        'items': [{'followup_reference': alias, 'assessment': None, 'requests': []}
                  for alias in by_alias],
        'output_is_untrusted_model_evidence_proposal': True,
        'execution_authorized': False,
    }


def _request(value, allowed, state):
    matrix.exact(value, REQUEST_FIELDS)
    kind = value['request_kind']
    access = value['proposed_access_class']
    require(kind in KINDS and access in ACCESS_CLASSES,
            'Explicit evidence kind and proposed access class required')
    if state == STATES[1]:
        require(kind == KINDS[0] and access == ACCESS_CLASSES[0],
                'Clarification-required items may propose human clarification only')
    if kind == KINDS[0]:
        require(access == ACCESS_CLASSES[0], 'Human clarification must remain human supplied')
    analysis._text(value['question'])
    analysis._text(value['desired_evidence'])
    refs = value['references']
    require(isinstance(refs, list) and 1 <= len(refs) <= MAX_REFS
            and all(type(ref) is str and ref in allowed for ref in refs)
            and len(refs) == len(set(refs)),
            'Distinct references must be exact aliases belonging to this follow-up item')
    return kind, access, refs


def validate(worklist, expected, value, value_pin):
    by_alias = _context(worklist, expected)
    matrix.exact(value, ('format', 'followup_worklist_sha256', 'items',
                         'output_is_untrusted_model_evidence_proposal', 'execution_authorized'))
    require(matrix.pin(value_pin) and digest(value) == value_pin and value['format'] == SPEC
            and value['followup_worklist_sha256'] == expected
            and len(canonical(value)) <= MAX_RESPONSE_BYTES
            and value['output_is_untrusted_model_evidence_proposal'] is True
            and value['execution_authorized'] is False,
            'Exact independently retained nonauthorizing follow-up evidence proposal required')
    items = value['items']
    require(isinstance(items, list) and len(items) == len(by_alias),
            'Every selected follow-up occurrence requires explicit model assessment')
    counts, kinds, access_classes, reference_counts = Counter(), Counter(), Counter(), Counter()
    rows, requests, exact_groups = [], [], {}
    for alias, item in zip(by_alias, items):
        matrix.exact(item, ('followup_reference', 'assessment', 'requests'))
        state, proposed = item['assessment'], item['requests']
        require(item['followup_reference'] == alias and state in STATES
                and isinstance(proposed, list) and len(proposed) <= MAX_REQUESTS_PER_ITEM,
                'Exact ordered follow-up item assessment and bounded requests required')
        if state == STATES[0]:
            require(not proposed, 'Not-assessed item cannot carry proposed requests')
        else:
            require(bool(proposed), 'Clarification or evidence plan requires explicit requests')
        local_kinds, local_access, local_refs, seen = Counter(), Counter(), Counter(), set()
        for ordinal, request in enumerate(proposed, 1):
            kind, access, refs = _request(request, by_alias[alias], state)
            pin = digest(request)
            require(pin not in seen, 'Duplicate exact evidence request within one item refused')
            seen.add(pin)
            reference = '%s-Q%02d' % (alias, ordinal)
            record = {
                'request_reference': reference, 'followup_reference': alias,
                'request_kind': kind, 'proposed_access_class': access,
                'referenced_evidence_aliases': list(refs), 'untrusted_request_sha256': pin,
                'request_is_proposal_only': True, 'source_retrieval_authorized': False,
            }
            requests.append(record)
            exact_groups.setdefault(pin, []).append(reference)
            local_kinds[kind] += 1
            local_access[access] += 1
            local_refs.update(refs)
        counts[state] += 1
        kinds.update(local_kinds)
        access_classes.update(local_access)
        reference_counts.update(local_refs)
        rows.append({
            'followup_reference': alias, 'assessment': state, 'proposed_request_count': len(proposed),
            'request_kind_counts': {kind: local_kinds[kind] for kind in KINDS},
            'proposed_access_class_counts': {access: local_access[access] for access in ACCESS_CLASSES},
            'referenced_distinct_alias_count': len(local_refs),
            'untrusted_proposal_item_sha256': digest(item),
            'no_request_is_approved_or_executed': True,
        })
    require(len(requests) <= MAX_REQUESTS
            and len({row['request_reference'] for row in requests}) == len(requests),
            'Exact bounded proposed evidence request roster required')
    repeated = [{
        'untrusted_request_sha256': pin, 'request_occurrence_count': len(refs),
        'request_references': refs, 'automatic_deduplication_performed': False,
        'semantic_equivalence_verified': False,
    } for pin, refs in exact_groups.items() if len(refs) > 1]
    result = {
        'format': FORMAT, 'followup_worklist_sha256': expected,
        'untrusted_model_evidence_plan_bytes_sha256': value_pin,
        'original_reviewed_claim_occurrence_count': worklist['original']['claim_occurrence_count'],
        'selected_followup_item_count': len(by_alias),
        'omitted_reviewed_claim_occurrence_count': worklist['omitted']['claim_occurrence_count'],
        'item_assessment_counts': {state: counts[state] for state in STATES},
        'proposed_request_count': len(requests), 'distinct_exact_request_count': len(exact_groups),
        'exact_repeated_request_group_count': len(repeated),
        'request_kind_counts': {kind: kinds[kind] for kind in KINDS},
        'proposed_access_class_counts': {access: access_classes[access] for access in ACCESS_CLASSES},
        'available_evidence_alias_count': worklist['selected_evidence_reference_count'],
        'referenced_distinct_alias_count': len(reference_counts),
        'unused_selected_evidence_alias_count': worklist['selected_evidence_reference_count'] - len(reference_counts),
        'items': rows, 'requests': requests, 'exact_repeated_request_groups': repeated,
        'all_selected_items_explicitly_accounted_for': True,
        'all_request_references_structurally_item_local': True,
        'request_and_question_text_retained_separately_as_untrusted': True,
        'original_omitted_claims_not_assessed': True,
        'exact_repeated_requests_not_automatically_merged': True,
        'separate_human_review_and_source_authorization_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private evidence-plan validation exceeds byte budget')
    return result


def page(report, expected, family, offset, limit):
    lineage._sealed(report, PIN, expected, FORMAT)
    require(all(report.get(key) is False for key in FALSE_FIELDS),
            'Exact nonauthorizing evidence-plan validation required')
    require(family in ('items', 'requests', 'exact_repeated_request_groups'),
            'Explicit evidence-plan page family required')
    rows = report[family]
    require(isinstance(rows, list) and len(rows) <= MAX_REQUESTS,
            'Bounded evidence-plan page roster required')
    count = len(rows)
    matrix.integer(offset, 0, count)
    matrix.integer(limit, 1, 100)
    end = min(offset + limit, count)
    result = {
        'format': PAGE_FORMAT, 'evidence_plan_validation_sha256': expected, 'family': family,
        'offset': offset, 'limit': limit, 'original_row_count': count,
        'returned_row_count': end - offset, 'remaining_row_count': count - end,
        'next_offset': end if end < count else None, 'rows': rows[offset:end],
        'original_reviewed_claim_occurrence_count': report['original_reviewed_claim_occurrence_count'],
        'selected_followup_item_count': report['selected_followup_item_count'],
        'omitted_reviewed_claim_occurrence_count': report['omitted_reviewed_claim_occurrence_count'],
        'proposed_request_count': report['proposed_request_count'],
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PAGE_PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private evidence-plan page exceeds byte budget')
    return result


def _object(properties):
    return {'type': 'object', 'properties': properties, 'required': list(properties),
            'additionalProperties': False}


def _array(items, minimum, maximum, unique=False):
    value = {'type': 'array', 'items': items, 'minItems': minimum, 'maxItems': maximum}
    if unique:
        value['uniqueItems'] = True
    return value


def _enum(values):
    return {'type': 'string', 'enum': list(values)}


def _request_schema(aliases):
    text = {'type': 'string', 'minLength': 1, 'maxLength': analysis.MAX_TEXT_CHARS}
    value = _object({
        'request_kind': _enum(KINDS), 'question': dict(text), 'desired_evidence': dict(text),
        'proposed_access_class': _enum(ACCESS_CLASSES),
        'references': _array(_enum(aliases), 1, MAX_REFS, unique=True),
    })
    value['allOf'] = [{
        'if': {'properties': {'request_kind': {'const': KINDS[0]}}},
        'then': {'properties': {'proposed_access_class': {'const': ACCESS_CLASSES[0]}}},
    }]
    return value


def _item_schema(alias, aliases):
    request = _request_schema(aliases)
    value = _object({
        'followup_reference': {'const': alias}, 'assessment': _enum(STATES),
        'requests': _array(request, 0, MAX_REQUESTS_PER_ITEM, unique=True),
    })
    clarification = {
        'properties': {'request_kind': {'const': KINDS[0]},
                       'proposed_access_class': {'const': ACCESS_CLASSES[0]}},
    }
    value['allOf'] = [
        {'if': {'properties': {'assessment': {'const': STATES[0]}}},
         'then': {'properties': {'requests': {'maxItems': 0}}}},
        {'if': {'properties': {'assessment': {'const': STATES[1]}}},
         'then': {'properties': {'requests': {'minItems': 1, 'items': clarification}}}},
        {'if': {'properties': {'assessment': {'const': STATES[2]}}},
         'then': {'properties': {'requests': {'minItems': 1}}}},
    ]
    return value


def schema(worklist, expected):
    by_alias = _context(worklist, expected)
    value = _object({
        'format': {'const': SPEC}, 'followup_worklist_sha256': {'const': expected},
        'items': {'type': 'array', 'prefixItems': [_item_schema(alias, refs) for alias, refs in by_alias.items()],
                  'items': False, 'minItems': len(by_alias), 'maxItems': len(by_alias)},
        'output_is_untrusted_model_evidence_proposal': {'const': True},
        'execution_authorized': {'const': False},
    })
    value.update({
        '$schema': 'https://json-schema.org/draft/2020-12/schema',
        'title': 'OWG exact selected follow-up evidence proposal',
        'description': 'Structural constraints only. All proposed requests remain untrusted and unauthorized. '
                       'Authoritative local validation and separate human review are required.',
    })
    require(len(canonical(value)) <= MAX_SCHEMA_BYTES, 'Private evidence-plan response schema exceeds byte budget')
    return value
