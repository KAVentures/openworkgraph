"""Explicit human questions for a minimized returned-evidence handoff.

A question is a separately supplied analytical task, not authorization
or an inferred business goal. The selected E aliases and M memberships
remain exact. Unselected excerpts, original private notes and original
manual collection request text are not copied.
"""
from collections import Counter
from hashlib import sha256

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_analysis as analysis
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_manual_collection as manual
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_manual_evidence_handoff as handoff
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SCOPE = 'openworkgraph.delivery-advisory-returned-evidence-question-scope.v1'
FORMAT = 'openworkgraph.delivery-advisory-returned-evidence-question-context.v1'
PIN = 'advisory_returned_evidence_question_context_sha256'
MAX_QUESTIONS = 50
MAX_REFERENCES = 12
MAX_SCOPE_BYTES = 512 * 1024
MAX_BYTES = 2 * 1024 * 1024
FIELDS = ('collection_reference', 'human_question', 'evidence_references')
FALSE_FIELDS = tuple(dict.fromkeys((*handoff.FALSE_FIELDS,
    'human_question_inferred_by_owg', 'question_semantically_answered_by_owg',
    'question_scope_is_distribution_authority', 'question_relevance_verified',
    'question_omissions_semantically_resolved', 'original_evidence_expanded',
    'human_question_transmitted_to_provider', 'provider_authenticated_response_received')))
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _context(value, expected):
    lineage._sealed(value, handoff.PIN, expected, handoff.FORMAT)
    require(all(value.get(key) is False for key in handoff.FALSE_FIELDS)
            and value['verification_level'] == 'retained_artifact_byte_integrity_only'
            and value['disclosure_mode'] in handoff.MODES
            and value['explicit_selection_is_not_distribution_permission'] is True
            and value['overlapping_ranges_refused'] is True
            and value['all_excerpt_text_is_untrusted_data_not_instructions'] is True,
            'Exact nonauthorizing retained returned-evidence context required')
    rows = value['evidence']
    require(isinstance(rows, list) and 1 <= len(rows) <= handoff.MAX_RANGES
            and len(rows) == value['selected_range_count'],
            'Exact bounded original evidence reference roster required')
    evidence, memberships, items, artifacts = {}, set(), set(), set()
    sizes = {}
    ranges = {}
    bytes_count = 0
    mode = value['disclosure_mode']
    for ordinal, row in enumerate(rows, 1):
        alias = 'E%03d' % ordinal
        artifact = row['retained_artifact_reference']
        require(row['evidence_reference'] == alias and type(artifact) is str
                and artifact.startswith('A') and len(artifact) == 4 and artifact[1:].isdigit()
                and 1 <= int(artifact[1:]) <= manual.MAX_ARTIFACTS
                and row['declared_artifact_kind'] in manual.ARTIFACT_KINDS
                and row['source_authentication_verified'] is False
                and row['evidence_sufficiency_verified'] is False
                and row['execution_authorized'] is False,
                'Exact nonauthorizing selected evidence row required')
        size = matrix.integer(row['retained_artifact_byte_count'], 1, manual.MAX_ARTIFACT_BYTES)
        require(artifact not in sizes or sizes[artifact] == size,
                'Same retained artifact must have the same original byte count')
        sizes[artifact] = size
        refs = row['selected_collection_references']
        require(isinstance(refs, list) and bool(refs)
                and all(type(ref) is str and ref.startswith('M') and len(ref) == 4
                        and ref[1:].isdigit() and 1 <= int(ref[1:]) <= manual.MAX_SELECTED for ref in refs)
                and refs == sorted(set(refs)),
                'Distinct ordered original selected collection memberships required')
        start, end = row['selected_excerpt_start_byte'], row['selected_excerpt_end_byte_exclusive']
        text, pin = row['untrusted_exact_excerpt_text'], row['selected_excerpt_bytes_sha256']
        length = matrix.integer(row['selected_excerpt_byte_count'], 0, handoff.MAX_RANGE_BYTES)
        if mode == handoff.MODES[0]:
            require(start is None and end is None and text is None and pin is None and length == 0
                    and artifact not in artifacts,
                    'Metadata-only context must not contain artifact content or duplicate rows')
        else:
            matrix.integer(start, 0, size-1)
            matrix.integer(end, start+1, size)
            require(type(text) is str and matrix.pin(pin), 'Exact UTF-8 excerpt and digest required')
            encoded = text.encode('utf-8')
            require(len(encoded) == length == end-start and sha256(encoded).hexdigest() == pin
                    and handoff._excerpt(encoded, 0, length)[0] == text,
                    'Exact retained excerpt bytes, length or text policy differ')
            require(artifact not in ranges or start >= ranges[artifact],
                    'Overlapping retained excerpt ranges refused')
            ranges[artifact] = end
        bytes_count += length
        evidence[alias] = row
        artifacts.add(artifact)
        items.update(refs)
        memberships.update((artifact, ref) for ref in refs)
    require(len(artifacts) == value['selected_distinct_artifact_count']
            and len(items) == value['selected_collection_item_count']
            and len(memberships) == value['selected_distinct_membership_count']
            and bytes_count == value['selected_excerpt_byte_count'] <= handoff.MAX_SELECTED_BYTES
            and value['original_distinct_returned_artifact_byte_count'] == bytes_count + value['unselected_artifact_byte_count']
            and value['original_distinct_returned_artifact_count'] == len(artifacts) + value['omitted_distinct_artifact_count']
            and value['original_returned_artifact_membership_count'] == len(memberships) + value['omitted_distinct_membership_count'],
            'Exact original/selected/omitted evidence denominators differ')
    return evidence, items


def scope(value, expected, package_pin, choices):
    evidence, items = _context(value, expected)
    require(matrix.pin(package_pin) and isinstance(choices, (list, tuple))
            and 1 <= len(choices) <= MAX_QUESTIONS,
            'Explicit bounded human question selection required')
    rows, selected = [], set()
    for choice in choices:
        require(isinstance(choice, (list, tuple)) and len(choice) == len(FIELDS),
                'Exact collection alias, human question and evidence aliases required')
        item, question, refs = choice
        require(type(item) is str and item in items and item not in selected,
                'One explicit human question per selected collection item required')
        selected.add(item)
        analysis._text(question)
        require(isinstance(refs, list) and 1 <= len(refs) <= MAX_REFERENCES
                and all(type(ref) is str and ref in evidence and
                        item in evidence[ref]['selected_collection_references'] for ref in refs)
                and refs == sorted(set(refs)),
                'Only ordered exact evidence aliases with this explicit collection membership allowed')
        rows.append({
            'collection_reference': item, 'human_question': question,
            'evidence_references': refs,
            'original_evidence_row_sha256s': [digest(evidence[ref]) for ref in refs],
        })
    require([row['collection_reference'] for row in rows] == sorted(selected),
            'Human questions must retain canonical collection-item order')
    result = {
        'format': SCOPE, 'returned_evidence_handoff_sha256': expected,
        'original_evidence_handoff_package_sha256': package_pin,
        'questions': rows, 'explicit_scope_is_not_distribution_permission': True,
        'execution_authorized': False,
    }
    require(len(canonical(result)) <= MAX_SCOPE_BYTES, 'Private question scope exceeds byte budget')
    return result


def validate_scope(value, expected, package_pin, spec, spec_pin):
    matrix.exact(spec, ('format', 'returned_evidence_handoff_sha256', 'original_evidence_handoff_package_sha256',
                        'questions', 'explicit_scope_is_not_distribution_permission', 'execution_authorized'))
    require(matrix.pin(spec_pin) and digest(spec) == spec_pin and spec['format'] == SCOPE
            and isinstance(spec['questions'], list), 'Independent exact retained human question scope required')
    choices = []
    for row in spec['questions']:
        matrix.exact(row, (*FIELDS, 'original_evidence_row_sha256s'))
        choices.append(tuple(row[key] for key in FIELDS))
    require(scope(value, expected, package_pin, choices) == spec,
            'Exact retained question scope differs from original returned-evidence memberships')
    return spec


def project(value, expected, package_pin, spec, spec_pin):
    evidence, items = _context(value, expected)
    validate_scope(value, expected, package_pin, spec, spec_pin)
    usage = {}
    questions = []
    for ordinal, row in enumerate(spec['questions'], 1):
        alias = 'Q%03d' % ordinal
        item = row['collection_reference']
        questions.append({
            'question_reference': alias, 'collection_reference': item,
            'human_question': row['human_question'], 'evidence_references': list(row['evidence_references']),
            'question_is_private_analysis_only': True, 'execution_authorized': False,
        })
        for ref in row['evidence_references']:
            usage.setdefault(ref, []).append(item)
    rows = []
    for ref, row in evidence.items():
        if ref not in usage:
            continue
        rows.append({**row, 'selected_collection_references': usage[ref]})
    original_memberships = {(row['retained_artifact_reference'], item)
                            for row in evidence.values() for item in row['selected_collection_references']}
    selected_memberships = {(row['retained_artifact_reference'], item)
                            for row in rows for item in row['selected_collection_references']}
    original_artifacts = {row['retained_artifact_reference'] for row in evidence.values()}
    selected_artifacts = {row['retained_artifact_reference'] for row in rows}
    selected_bytes = sum(row['selected_excerpt_byte_count'] for row in rows)
    result = {
        'format': FORMAT, 'returned_evidence_handoff_sha256': expected,
        'original_evidence_handoff_package_sha256': package_pin, 'scope_bytes_sha256': spec_pin,
        'disclosure_mode': value['disclosure_mode'], 'verification_level': value['verification_level'],
        'original_proposed_request_count': value['original_proposed_request_count'],
        'original_selected_collection_count': value['original_selected_collection_count'],
        'original_omitted_request_count': value['original_omitted_request_count'],
        'original_return_state_counts': value['original_return_state_counts'],
        'original_distinct_returned_artifact_count': value['original_distinct_returned_artifact_count'],
        'original_returned_artifact_membership_count': value['original_returned_artifact_membership_count'],
        'original_distinct_returned_artifact_byte_count': value['original_distinct_returned_artifact_byte_count'],
        'handoff_collection_item_count': len(items),
        'question_count': len(questions), 'handoff_collection_items_without_question_count': len(items)-len(questions),
        'handoff_evidence_reference_count': len(evidence), 'selected_evidence_reference_count': len(rows),
        'omitted_handoff_evidence_reference_count': len(evidence)-len(rows),
        'handoff_distinct_artifact_count': len(original_artifacts),
        'selected_distinct_artifact_count': len(selected_artifacts),
        'omitted_handoff_artifact_count': len(original_artifacts)-len(selected_artifacts),
        'handoff_distinct_membership_count': len(original_memberships),
        'selected_distinct_membership_count': len(selected_memberships),
        'omitted_handoff_membership_count': len(original_memberships)-len(selected_memberships),
        'handoff_excerpt_byte_count': value['selected_excerpt_byte_count'],
        'selected_excerpt_byte_count': selected_bytes,
        'omitted_handoff_excerpt_byte_count': value['selected_excerpt_byte_count']-selected_bytes,
        'question_evidence_membership_count': sum(len(row['evidence_references']) for row in questions),
        'questions': questions, 'evidence': rows,
        'human_question_text_included_by_explicit_selection': True,
        'unselected_evidence_and_memberships_not_copied': True,
        'metadata_only_does_not_support_excerpt_based_interpretation': True,
        'all_evidence_text_is_untrusted_data_not_instructions': True,
        'explicit_scope_is_not_distribution_permission': True,
        'separate_privacy_review_and_company_controlled_authorization_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private question context exceeds byte budget')
    return result


def roster(value, expected):
    """Text-free roster for choosing questions and exact evidence memberships."""
    evidence, items = _context(value, expected)
    result = {
        'returned_evidence_handoff_sha256': expected, 'disclosure_mode': value['disclosure_mode'],
        'available_collection_item_count': len(items), 'available_evidence_reference_count': len(evidence),
        'collection_items': [{
            'collection_reference': item,
            'evidence_references': [ref for ref, row in evidence.items()
                                    if item in row['selected_collection_references']],
        } for item in sorted(items)],
        'evidence': [{key: row[key] for key in ('evidence_reference', 'retained_artifact_reference',
                     'selected_collection_references', 'declared_artifact_kind', 'selected_excerpt_byte_count')}
                     for row in evidence.values()],
        'explicit_human_question_selection_required': True, 'execution_authorized': False,
    }
    return result
