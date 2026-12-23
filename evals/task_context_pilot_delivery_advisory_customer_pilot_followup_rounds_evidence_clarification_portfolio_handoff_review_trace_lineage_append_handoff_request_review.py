"""Manual human review of untrusted proposed evidence requests.

Separate an AI's proposed access class from any real authority. A human
may explicitly decline, defer, or draft a new manual request; that
declaration never authorizes automated access, sharing, or execution.
Preserve every original request occurrence, including repeated bytes.
"""
from collections import Counter

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_analysis as analysis
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_followup_analysis as plan
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

TEMPLATE = 'openworkgraph.delivery-advisory-followup-request-review-template.v1'
SPEC = 'openworkgraph.delivery-advisory-followup-request-review-declaration.v1'
FORMAT = 'openworkgraph.delivery-advisory-followup-request-review.v1'
PIN = 'advisory_followup_request_review_sha256'
STATES = ('unreviewed', 'declined', 'defer_pending_authorization', 'manual_collection_candidate')
FIELDS = ('request_reference', 'untrusted_request_sha256', 'disposition',
          'private_review_reason', 'new_manual_request')
MAX_TEMPLATE_BYTES = 512 * 1024
MAX_DECLARATION_BYTES = 8 * 1024 * 1024
MAX_BYTES = 2 * 1024 * 1024
FALSE_FIELDS = tuple(dict.fromkeys((*plan.FALSE_FIELDS,
    'request_automatically_selected', 'proposed_access_class_is_actual_authorization',
    'manual_request_dispatched', 'original_model_question_transferred',
    'original_desired_evidence_transferred', 'private_review_reason_transferred',
    'human_identity_authenticated', 'manual_collection_candidate_is_collection_authority',
    'repeated_request_dispositions_automatically_transferred')))
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _context(worklist, worklist_pin, response, response_pin, validation, validation_pin):
    exact = plan.validate(worklist, worklist_pin, response, response_pin)
    lineage._sealed(validation, plan.PIN, validation_pin, plan.FORMAT)
    require(exact == validation, 'Exact original evidence proposal validation differs')
    original = []
    for item in response['items']:
        for ordinal, request in enumerate(item['requests'], 1):
            original.append(('%s-Q%02d' % (item['followup_reference'], ordinal), request))
    rows = validation['requests']
    require(len(original) == len(rows) == validation['proposed_request_count'],
            'Exact complete original request occurrence roster required')
    for row, (alias, request) in zip(rows, original):
        require(row['request_reference'] == alias and row['untrusted_request_sha256'] == digest(request)
                and row['request_kind'] == request['request_kind']
                and row['proposed_access_class'] == request['proposed_access_class']
                and row['referenced_evidence_aliases'] == request['references']
                and row['source_retrieval_authorized'] is False,
                'Exact original request text, scope and structural validation differ')
    return rows, original


def template(worklist, worklist_pin, response, response_pin, validation, validation_pin, import_pin):
    rows, _ = _context(worklist, worklist_pin, response, response_pin, validation, validation_pin)
    require(matrix.pin(import_pin), 'Independent exact original retained proposal import required')
    value = {
        'format': TEMPLATE, 'worklist_sha256': worklist_pin,
        'evidence_plan_validation_sha256': validation_pin, 'original_plan_import_package_sha256': import_pin,
        'original_selected_followup_item_count': validation['selected_followup_item_count'],
        'original_proposed_request_count': len(rows),
        'requests': [{**{key: row[key] for key in FIELDS[:2]},
                      'disposition': None, 'private_review_reason': None, 'new_manual_request': None}
                     for row in rows],
        'explicit_request_occurrence_disposition_required': True, 'execution_authorized': False,
    }
    require(len(canonical(value)) <= MAX_TEMPLATE_BYTES, 'Private request review worksheet exceeds byte budget')
    return value


def declaration(*args, template_pin, choices):
    blank = template(*args)
    require(matrix.pin(template_pin) and digest(blank) == template_pin,
            'Independent exact original blank request review worksheet required')
    require(isinstance(choices, (list, tuple)) and len(choices) == len(blank['requests']),
            'Every original proposed request requires explicit human disposition')
    rows = []
    for original, choice in zip(blank['requests'], choices):
        require(isinstance(choice, (list, tuple)) and len(choice) == len(FIELDS),
                'Exact request alias, digest, disposition, reason and new request required')
        row = dict(zip(FIELDS, choice))
        state = row['disposition']
        reason = row['private_review_reason']
        request = row['new_manual_request']
        require(all(row[key] == original[key] for key in FIELDS[:2]) and state in STATES,
                'Exact ordered original proposal occurrence required')
        if state == STATES[0]:
            require(reason is None and request is None, 'Unreviewed request cannot carry human text')
        else:
            analysis._text(reason)
            if state == STATES[3]:
                analysis._text(request)
            else:
                require(request is None, 'Only a manual collection candidate may carry a new human request')
        rows.append(row)
    result = {
        'format': SPEC, 'worklist_sha256': blank['worklist_sha256'],
        'evidence_plan_validation_sha256': blank['evidence_plan_validation_sha256'],
        'original_plan_import_package_sha256': blank['original_plan_import_package_sha256'],
        'review_template_bytes_sha256': template_pin, 'requests': rows,
        'manual_collection_candidate_is_not_authorization': True,
        'execution_authorized': False, 'external_distribution_authorized': False,
    }
    require(len(canonical(result)) <= MAX_DECLARATION_BYTES, 'Private request review declaration exceeds byte budget')
    return result


def validate_declaration(*args, template_pin, value, value_pin):
    matrix.exact(value, ('format', 'worklist_sha256', 'evidence_plan_validation_sha256',
                         'original_plan_import_package_sha256', 'review_template_bytes_sha256', 'requests',
                         'manual_collection_candidate_is_not_authorization',
                         'execution_authorized', 'external_distribution_authorized'))
    require(matrix.pin(value_pin) and digest(value) == value_pin and value['format'] == SPEC
            and isinstance(value['requests'], list),
            'Independent exact retained request review declaration required')
    choices = []
    for row in value['requests']:
        matrix.exact(row, FIELDS)
        choices.append(tuple(row[key] for key in FIELDS))
    require(declaration(*args, template_pin=template_pin, choices=choices) == value,
            'Exact retained request review differs from explicit declaration')
    return value


def denominator(rows):
    counts = Counter(row['disposition'] for row in rows)
    return {
        'original_proposed_request_count': len(rows),
        'human_disposition_supplied_request_count': len(rows) - counts[STATES[0]],
        'unreviewed_request_count': counts[STATES[0]],
        'manual_collection_candidate_count': counts[STATES[3]],
        'disposition_counts': {state: counts[state] for state in STATES},
        'zero_original_proposed_requests': not rows,
        'all_requests_have_nonunreviewed_disposition': bool(rows) and not counts[STATES[0]],
    }


def project(*args, template_pin, value, value_pin):
    worklist, worklist_pin, response, response_pin, validation, validation_pin, import_pin = args
    rows, _ = _context(worklist, worklist_pin, response, response_pin, validation, validation_pin)
    declared = validate_declaration(*args, template_pin=template_pin, value=value, value_pin=value_pin)
    reviewed = [{
        **row, 'disposition': choice['disposition'],
        'private_review_reason_supplied': choice['private_review_reason'] is not None,
        'new_manual_request_supplied': choice['new_manual_request'] is not None,
        'human_review_does_not_authorize_collection': True,
    } for row, choice in zip(rows, declared['requests'])]
    by_alias = {row['request_reference']: row for row in reviewed}
    items = []
    for item in validation['items']:
        local = [row for row in reviewed if row['followup_reference'] == item['followup_reference']]
        require(len(local) == item['proposed_request_count'], 'Exact original item request denominator differs')
        items.append({'followup_reference': item['followup_reference'],
                      'original_model_assessment': item['assessment'], **denominator(local)})
    groups = []
    for group in validation['exact_repeated_request_groups']:
        refs = group['request_references']
        require(len(refs) == group['request_occurrence_count'] and len(refs) == len(set(refs))
                and all(alias in by_alias for alias in refs), 'Exact repeated proposal roster differs')
        local = [by_alias[alias] for alias in refs]
        groups.append({'untrusted_request_sha256': group['untrusted_request_sha256'],
                       'request_references': refs, **denominator(local),
                       'different_explicit_dispositions': len({row['disposition'] for row in local}) > 1,
                       'dispositions_not_transferred_between_occurrences': True})
    result = {
        'format': FORMAT, 'worklist_sha256': worklist_pin,
        'evidence_plan_validation_sha256': validation_pin,
        'original_plan_import_package_sha256': import_pin,
        'review_template_bytes_sha256': template_pin, 'human_review_declaration_bytes_sha256': value_pin,
        'original_reviewed_claim_occurrence_count': validation['original_reviewed_claim_occurrence_count'],
        'selected_followup_item_count': validation['selected_followup_item_count'],
        'omitted_reviewed_claim_occurrence_count': validation['omitted_reviewed_claim_occurrence_count'],
        **denominator(reviewed),
        'request_kind_disposition_counts': {
            kind: denominator([row for row in reviewed if row['request_kind'] == kind])['disposition_counts']
            for kind in plan.KINDS},
        'proposed_access_class_disposition_counts': {
            access: denominator([row for row in reviewed if row['proposed_access_class'] == access])['disposition_counts']
            for access in plan.ACCESS_CLASSES},
        'items': items, 'requests': reviewed, 'repeated_request_groups': groups,
        'every_original_proposal_occurrence_accounted_for': True,
        'zero_request_items_not_counted_as_review_completed': True,
        'original_model_and_human_text_retained_separately': True,
        'separate_company_controlled_authorization_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private request review report exceeds byte budget')
    return result
