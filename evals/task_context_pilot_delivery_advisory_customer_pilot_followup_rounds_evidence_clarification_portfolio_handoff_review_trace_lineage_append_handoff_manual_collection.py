"""Explicit human-selected manual collection packet and opaque evidence intake.

A collection packet is a private draft for separate company-controlled
human collection. No provider, source system or recipient is contacted.
The returned evidence is independently byte-pinned, but artifact
integrity is not provenance authentication, relevance or sufficiency.
"""
from collections import Counter
from hashlib import sha256

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_analysis as analysis
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_request_review as review
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_followup_analysis as plan
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SCOPE = 'openworkgraph.delivery-advisory-manual-evidence-collection-scope.v1'
FORMAT = 'openworkgraph.delivery-advisory-manual-evidence-collection.v1'
PIN = 'advisory_manual_evidence_collection_sha256'
RETURN_TEMPLATE = 'openworkgraph.delivery-advisory-manual-evidence-return-template.v1'
RETURN_SPEC = 'openworkgraph.delivery-advisory-manual-evidence-return-declaration.v1'
RETURN_FORMAT = 'openworkgraph.delivery-advisory-manual-evidence-intake.v1'
RETURN_PIN = 'advisory_manual_evidence_intake_sha256'
RETURN_STATES = ('not_supplied', 'declined', 'unavailable', 'supplied_unverified')
ARTIFACT_KINDS = ('human_statement', 'source_record_export', 'company_policy_document',
                  'work_example', 'exception_example', 'outcome_observation', 'other_unknown')
MAX_SELECTED = 100
MAX_ARTIFACTS = 40
MAX_ARTIFACT_BYTES = 4 * 1024 * 1024
MAX_ARTIFACT_TOTAL = 32 * 1024 * 1024
MAX_SCOPE_BYTES = 256 * 1024
MAX_COLLECTION_BYTES = 2 * 1024 * 1024
MAX_RETURN_SPEC_BYTES = 1024 * 1024
MAX_RETURN_BYTES = 2 * 1024 * 1024
ARTIFACT_FIELDS = ('artifact_ordinal', 'bytes_sha256', 'byte_count', 'declared_artifact_kind')
RETURN_FIELDS = ('collection_reference', 'collection_item_sha256', 'state', 'private_note', 'artifact_ordinals')
FALSE_FIELDS = tuple(dict.fromkeys((*review.FALSE_FIELDS,
    'collection_authorization_verified', 'collection_packet_dispatched',
    'recipient_identity_authenticated', 'source_systems_contacted',
    'automatic_collection_performed', 'returned_artifacts_source_authenticated',
    'returned_artifacts_semantically_reviewed', 'returned_evidence_sufficiency_verified',
    'return_disposition_is_successful_business_outcome', 'human_note_transferred_to_external_ai',
    'returned_artifacts_transferred_to_external_ai', 'artifact_contents_executed',
    'artifact_contents_interpreted', 'artifact_automatically_selected_for_ai')))
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _reviewed(local, template_pin, declared, declared_pin, summary, summary_pin, review_package_pin):
    require(matrix.pin(review_package_pin), 'Independent exact original reviewed request package required')
    exact = review.project(*local, template_pin=template_pin, value=declared, value_pin=declared_pin)
    lineage._sealed(summary, review.PIN, summary_pin, review.FORMAT)
    require(exact == summary, 'Exact retained human request review differs from original declaration')
    return {row['request_reference']: (row, choice)
            for row, choice in zip(summary['requests'], declared['requests'])}


def scope(local, template_pin, declared, declared_pin, summary, summary_pin, review_package_pin, selected):
    rows = _reviewed(local, template_pin, declared, declared_pin, summary, summary_pin, review_package_pin)
    require(isinstance(selected, (list, tuple)) and 1 <= len(selected) <= MAX_SELECTED
            and all(type(alias) is str and alias in rows for alias in selected)
            and len(selected) == len(set(selected)),
            'Explicit bounded distinct selected manual request aliases required')
    seen = set(selected)
    require(list(selected) == [alias for alias in rows if alias in seen],
            'Selected manual request aliases must preserve original order')
    result_rows = []
    for alias in selected:
        row, choice = rows[alias]
        require(row['disposition'] == review.STATES[3] and choice['new_manual_request'] is not None,
                'Only explicit human-authored manual collection candidates may be selected')
        result_rows.append({
            'request_reference': alias, 'reviewed_request_row_sha256': digest(row),
            'new_manual_request_sha256': digest(choice['new_manual_request']),
        })
    value = {
        'format': SCOPE, 'request_review_sha256': summary_pin,
        'original_request_review_package_sha256': review_package_pin,
        'human_review_declaration_bytes_sha256': declared_pin,
        'selected_requests': result_rows,
        'scope_is_not_collection_or_distribution_permission': True,
        'execution_authorized': False,
    }
    require(len(canonical(value)) <= MAX_SCOPE_BYTES, 'Private manual collection scope exceeds byte budget')
    return value


def validate_scope(local, template_pin, declared, declared_pin, summary, summary_pin,
                   review_package_pin, spec, spec_pin):
    matrix.exact(spec, ('format', 'request_review_sha256', 'original_request_review_package_sha256',
                        'human_review_declaration_bytes_sha256', 'selected_requests',
                        'scope_is_not_collection_or_distribution_permission', 'execution_authorized'))
    require(matrix.pin(spec_pin) and digest(spec) == spec_pin and spec['format'] == SCOPE
            and isinstance(spec['selected_requests'], list),
            'Independent exact retained manual collection scope required')
    selected = []
    for row in spec['selected_requests']:
        matrix.exact(row, ('request_reference', 'reviewed_request_row_sha256', 'new_manual_request_sha256'))
        selected.append(row['request_reference'])
    require(scope(local, template_pin, declared, declared_pin, summary, summary_pin,
                  review_package_pin, selected) == spec,
            'Exact manual collection scope differs from explicit reviewed request selection')
    return spec


def project(local, template_pin, declared, declared_pin, summary, summary_pin,
            review_package_pin, spec, spec_pin):
    rows = _reviewed(local, template_pin, declared, declared_pin, summary, summary_pin, review_package_pin)
    validate_scope(local, template_pin, declared, declared_pin, summary, summary_pin,
                   review_package_pin, spec, spec_pin)
    selected_aliases = {row['request_reference'] for row in spec['selected_requests']}
    selected, omitted, collection = [], [], []
    for alias, (row, choice) in rows.items():
        if alias not in selected_aliases:
            omitted.append(row)
            continue
        selected.append(row)
        collection.append({
            'collection_reference': 'M%03d' % (len(collection) + 1),
            'original_request_reference': alias,
            'original_followup_reference': row['followup_reference'],
            'original_proposed_evidence_kind': row['request_kind'],
            'original_referenced_evidence_aliases': list(row['referenced_evidence_aliases']),
            'human_authored_manual_request': choice['new_manual_request'],
            'manual_human_supply_only': True,
            'separate_collection_authorization_required': True,
            'source_retrieval_authorized': False, 'execution_authorized': False,
        })
    require(len(collection) == len(spec['selected_requests'])
            and len(collection) + len(omitted) == len(rows),
            'Exact original, selected and omitted manual collection request denominator required')
    result = {
        'format': FORMAT, 'request_review_sha256': summary_pin,
        'original_request_review_package_sha256': review_package_pin,
        'evidence_plan_validation_sha256': summary['evidence_plan_validation_sha256'],
        'scope_bytes_sha256': spec_pin,
        'original': review.denominator(list(row for row, _ in rows.values())),
        'selected': review.denominator(selected), 'omitted': review.denominator(omitted),
        'original_selected_followup_item_count': summary['selected_followup_item_count'],
        'collection_items': collection,
        'only_explicit_new_human_requests_included': True,
        'original_model_question_and_private_review_reason_not_copied': True,
        'proposed_access_class_not_transferred_as_authority': True,
        'collection_packet_is_private_undispatched_draft': True,
        'separate_company_controlled_authorization_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_COLLECTION_BYTES, 'Private collection packet exceeds byte budget')
    return result


def _collection(value, expected):
    lineage._sealed(value, PIN, expected, FORMAT)
    require(all(value.get(key) is False for key in FALSE_FIELDS)
            and value['collection_packet_is_private_undispatched_draft'] is True
            and value['only_explicit_new_human_requests_included'] is True,
            'Exact nonauthorizing manual collection packet required')
    count = matrix.integer(value['selected']['original_proposed_request_count'], 1, MAX_SELECTED)
    original = matrix.integer(value['original']['original_proposed_request_count'], count, plan.MAX_REQUESTS)
    rows = value['collection_items']
    require(isinstance(rows, list) and len(rows) == count
            and value['omitted']['original_proposed_request_count'] == original - count,
            'Exact original, selected and omitted collection population required')
    seen = set()
    for ordinal, row in enumerate(rows, 1):
        require(row['collection_reference'] == 'M%03d' % ordinal
                and row['original_request_reference'] not in seen
                and row['manual_human_supply_only'] is True
                and row['separate_collection_authorization_required'] is True
                and row['source_retrieval_authorized'] is False
                and row['execution_authorized'] is False,
                'Exact nonauthorizing manual collection item required')
        analysis._text(row['human_authored_manual_request'])
        seen.add(row['original_request_reference'])
    return rows


def return_template(value, expected, package_pin):
    rows = _collection(value, expected)
    require(matrix.pin(package_pin), 'Independent exact retained collection package required')
    result = {
        'format': RETURN_TEMPLATE, 'collection_sha256': expected,
        'original_collection_package_sha256': package_pin,
        'original_selected_collection_count': len(rows),
        'artifacts': [],
        'returns': [{
            'collection_reference': row['collection_reference'], 'collection_item_sha256': digest(row),
            'state': None, 'private_note': None, 'artifact_ordinals': [],
        } for row in rows],
        'explicit_return_for_every_selected_item_required': True,
        'artifact_bytes_not_source_truth': True, 'execution_authorized': False,
    }
    require(len(canonical(result)) <= MAX_RETURN_SPEC_BYTES, 'Private return worksheet exceeds byte budget')
    return result


def artifact(ordinal, raw, kind):
    matrix.integer(ordinal, 1, MAX_ARTIFACTS)
    require(type(raw) is bytes and 0 < len(raw) <= MAX_ARTIFACT_BYTES and kind in ARTIFACT_KINDS,
            'Bounded nonempty opaque returned artifact and explicit declared kind required')
    return dict(zip(ARTIFACT_FIELDS, (ordinal, sha256(raw).hexdigest(), len(raw), kind)))


def _artifacts(artifacts):
    require(isinstance(artifacts, list) and len(artifacts) <= MAX_ARTIFACTS,
            'Explicit bounded returned artifact inventory required')
    seen = set()
    total = 0
    for ordinal, row in enumerate(artifacts, 1):
        matrix.exact(row, ARTIFACT_FIELDS)
        require(matrix.integer(row['artifact_ordinal'], 1, MAX_ARTIFACTS) == ordinal
                and matrix.pin(row['bytes_sha256']) and row['bytes_sha256'] not in seen
                and row['declared_artifact_kind'] in ARTIFACT_KINDS,
                'Exact distinct returned artifact byte identity and declared kind required')
        seen.add(row['bytes_sha256'])
        total += matrix.integer(row['byte_count'], 1, MAX_ARTIFACT_BYTES)
    require(total <= MAX_ARTIFACT_TOTAL, 'Returned artifact inventory exceeds aggregate byte budget')
    return total


def return_declaration(value, expected, package_pin, template_pin, artifacts, choices):
    blank = return_template(value, expected, package_pin)
    require(matrix.pin(template_pin) and digest(blank) == template_pin,
            'Independent exact blank return worksheet required')
    _artifacts(artifacts)
    require(isinstance(choices, (list, tuple)) and len(choices) == len(blank['returns']),
            'Every original selected collection item requires an explicit return state')
    used = set()
    rows = []
    for original, choice in zip(blank['returns'], choices):
        require(isinstance(choice, (tuple, list)) and len(choice) == len(RETURN_FIELDS),
                'Exact collection alias, item digest, return state, private note and artifact roster required')
        row = dict(zip(RETURN_FIELDS, choice))
        state, note, refs = row['state'], row['private_note'], row['artifact_ordinals']
        require(all(row[key] == original[key] for key in RETURN_FIELDS[:2])
                and state in RETURN_STATES and isinstance(refs, list)
                and all(type(i) is int and 1 <= i <= len(artifacts) for i in refs)
                and refs == sorted(set(refs)),
                'Exact ordered selected collection item and distinct artifact membership required')
        if state == RETURN_STATES[0]:
            require(note is None and not refs, 'Not-supplied item cannot carry artifacts or a note')
        elif state in RETURN_STATES[1:3]:
            analysis._text(note)
            require(not refs, 'Declined or unavailable item cannot carry returned artifacts')
        else:
            require(bool(refs), 'Supplied-unverified item requires at least one exact returned artifact')
            if note is not None:
                analysis._text(note)
        used.update(refs)
        rows.append(row)
    require(used == set(range(1, len(artifacts) + 1)),
            'Every retained returned artifact must be explicitly associated with a selected item')
    result = {
        'format': RETURN_SPEC, 'collection_sha256': expected,
        'original_collection_package_sha256': package_pin, 'return_template_bytes_sha256': template_pin,
        'artifacts': artifacts, 'returns': rows,
        'declared_return_is_not_source_verification': True, 'execution_authorized': False,
    }
    require(len(canonical(result)) <= MAX_RETURN_SPEC_BYTES, 'Private return declaration exceeds byte budget')
    return result


def validate_return(value, expected, package_pin, template_pin, declared, declared_pin):
    matrix.exact(declared, ('format', 'collection_sha256', 'original_collection_package_sha256',
                            'return_template_bytes_sha256', 'artifacts', 'returns',
                            'declared_return_is_not_source_verification', 'execution_authorized'))
    require(matrix.pin(declared_pin) and digest(declared) == declared_pin and declared['format'] == RETURN_SPEC
            and isinstance(declared['returns'], list), 'Independent exact retained return declaration required')
    choices = []
    for row in declared['returns']:
        matrix.exact(row, RETURN_FIELDS)
        choices.append(tuple(row[key] for key in RETURN_FIELDS))
    require(return_declaration(value, expected, package_pin, template_pin, declared['artifacts'], choices) == declared,
            'Exact retained return declaration differs from explicit collection population')
    return declared


def intake(value, expected, package_pin, template_pin, declared, declared_pin, artifact_bytes):
    rows = _collection(value, expected)
    returned = validate_return(value, expected, package_pin, template_pin, declared, declared_pin)
    require(isinstance(artifact_bytes, (list, tuple)) and len(artifact_bytes) == len(returned['artifacts']),
            'Exact bounded original returned artifact bytes required')
    inventory = [artifact(i, raw, descriptor['declared_artifact_kind'])
                 for i, (raw, descriptor) in enumerate(zip(artifact_bytes, returned['artifacts']), 1)]
    require(inventory == returned['artifacts'], 'Original returned artifact bytes differ from independent declaration')
    total = _artifacts(inventory)
    counts, memberships, result_rows = Counter(), Counter(), []
    for collection, row in zip(rows, returned['returns']):
        counts[row['state']] += 1
        memberships.update(row['artifact_ordinals'])
        result_rows.append({
            'collection_reference': row['collection_reference'],
            'original_request_reference': collection['original_request_reference'],
            'collection_item_sha256': row['collection_item_sha256'], 'state': row['state'],
            'private_note_supplied': row['private_note'] is not None,
            'artifact_references': ['A%03d' % i for i in row['artifact_ordinals']],
            'artifact_membership_count': len(row['artifact_ordinals']),
            'declared_supplied_is_not_source_verification': True,
            'source_truth_verified': False, 'evidence_sufficiency_verified': False,
        })
    artifacts = [{
        **row, 'artifact_reference': 'A%03d' % row['artifact_ordinal'],
        'retained_item_membership_count': memberships[row['artifact_ordinal']],
        'source_authentication_verified': False,
        'declared_kind_not_content_classification': True,
    } for row in inventory]
    result = {
        'format': RETURN_FORMAT, 'collection_sha256': expected,
        'original_collection_package_sha256': package_pin, 'return_template_bytes_sha256': template_pin,
        'return_declaration_bytes_sha256': declared_pin,
        'original_proposed_request_count': value['original']['original_proposed_request_count'],
        'original_selected_collection_count': len(rows),
        'original_omitted_request_count': value['omitted']['original_proposed_request_count'],
        'return_state_counts': {state: counts[state] for state in RETURN_STATES},
        'supplied_unverified_item_count': counts[RETURN_STATES[3]],
        'item_without_supplied_artifact_count': len(rows) - counts[RETURN_STATES[3]],
        'distinct_returned_artifact_count': len(inventory),
        'returned_artifact_membership_count': sum(memberships.values()),
        'shared_artifact_count': sum(count > 1 for count in memberships.values()),
        'distinct_returned_artifact_byte_count': total,
        'returns': result_rows, 'artifacts': artifacts,
        'every_selected_collection_item_explicitly_accounted_for': True,
        'returned_bytes_integrity_verified': True,
        'supplied_artifacts_retained_as_opaque_private_bytes': True,
        'zero_supplied_artifacts_does_not_establish_completed_collection': True,
        'private_notes_and_original_request_text_not_in_summary': True,
        'separate_source_verification_and_human_review_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[RETURN_PIN] = digest(result)
    require(len(canonical(result)) <= MAX_RETURN_BYTES, 'Private return intake summary exceeds byte budget')
    return result
