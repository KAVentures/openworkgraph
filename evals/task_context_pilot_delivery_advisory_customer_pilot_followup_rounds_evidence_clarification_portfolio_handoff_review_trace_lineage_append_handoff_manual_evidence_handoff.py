"""Minimized local handoff of explicitly selected returned evidence.

Returned opaque bytes are not automatically parsed or disclosed. A
human may select metadata only or exact bounded UTF-8 byte ranges,
and explicitly select the item memberships for each range. Original
private return notes, paths, model questions and unselected bytes
are not copied. This is a private draft, not distribution authority.
"""
from hashlib import sha256
import unicodedata

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_manual_collection as manual
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SCOPE = 'openworkgraph.delivery-advisory-manual-evidence-handoff-scope.v1'
FORMAT = 'openworkgraph.delivery-advisory-manual-evidence-handoff.v1'
PIN = 'advisory_manual_evidence_handoff_sha256'
PAGE_FORMAT = 'openworkgraph.delivery-advisory-manual-evidence-handoff-page.v1'
PAGE_PIN = 'advisory_manual_evidence_handoff_page_sha256'
MODES = ('metadata_only', 'exact_utf8_excerpts')
MAX_RANGES = 50
MAX_RANGE_BYTES = 16 * 1024
MAX_SELECTED_BYTES = 128 * 1024
MAX_SCOPE_BYTES = 512 * 1024
MAX_BYTES = 2 * 1024 * 1024
FIELDS = ('artifact_reference', 'collection_references', 'start_byte', 'end_byte_exclusive')
FALSE_FIELDS = tuple(dict.fromkeys((*manual.FALSE_FIELDS,
    'automatic_excerpt_selection_performed', 'automatic_redaction_performed',
    'selected_text_privacy_verified', 'selected_text_semantic_relevance_verified',
    'selected_text_source_authentication_verified', 'selected_text_sufficiency_verified',
    'omitted_artifacts_irrelevant', 'omitted_memberships_resolved',
    'omitted_bytes_semantically_redundant', 'distribution_permission_granted',
    'provider_invocation_performed', 'untrusted_excerpt_text_executed')))
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _context(summary, expected, raw):
    lineage._sealed(summary, manual.RETURN_PIN, expected, manual.RETURN_FORMAT)
    require(all(summary.get(key) is False for key in manual.FALSE_FIELDS)
            and summary['returned_bytes_integrity_verified'] is True
            and summary['supplied_artifacts_retained_as_opaque_private_bytes'] is True,
            'Exact nonauthorizing retained manual evidence intake summary required')
    rows = summary['artifacts']
    require(isinstance(rows, list) and isinstance(raw, (tuple, list))
            and len(rows) == len(raw) == summary['distinct_returned_artifact_count'] <= manual.MAX_ARTIFACTS,
            'Exact bounded original returned artifact population required')
    descriptors = [{key: row[key] for key in manual.ARTIFACT_FIELDS} for row in rows]
    total = manual._artifacts(descriptors)
    require(total == summary['distinct_returned_artifact_byte_count'],
            'Exact original returned artifact byte denominator differs')
    artifacts = {}
    for ordinal, (row, value) in enumerate(zip(rows, raw), 1):
        alias = 'A%03d' % ordinal
        require(row['artifact_reference'] == alias
                and row['source_authentication_verified'] is False
                and manual.artifact(ordinal, value, row['declared_artifact_kind']) == descriptors[ordinal-1],
                'Exact original returned artifact bytes or identity differ')
        artifacts[alias] = (row, value)
    returns = summary['returns']
    count = matrix.integer(summary['original_selected_collection_count'], 1, manual.MAX_SELECTED)
    require(isinstance(returns, list) and len(returns) == count,
            'Exact original selected manual collection roster required')
    memberships = {}
    for ordinal, row in enumerate(returns, 1):
        alias = 'M%03d' % ordinal
        require(row['collection_reference'] == alias and row['state'] in manual.RETURN_STATES
                and row['source_truth_verified'] is False and row['evidence_sufficiency_verified'] is False
                and matrix.pin(row['collection_item_sha256']),
                'Exact original nonauthorizing return row required')
        refs = row['artifact_references']
        require(isinstance(refs, list) and len(refs) == len(set(refs)) == row['artifact_membership_count']
                and all(ref in artifacts for ref in refs)
                and bool(refs) is (row['state'] == manual.RETURN_STATES[3]),
                'Exact declared returned artifact memberships required')
        for ref in refs:
            memberships[(ref, alias)] = row
    require(len(memberships) == summary['returned_artifact_membership_count'],
            'Exact original membership denominator differs')
    for alias, (row, _) in artifacts.items():
        require(row['retained_item_membership_count'] == sum(ref == alias for ref, _ in memberships),
                'Exact original per-artifact membership denominator differs')
    return artifacts, memberships


def _excerpt(raw, start, end):
    matrix.integer(start, 0, len(raw)-1)
    matrix.integer(end, start+1, len(raw))
    value = raw[start:end]
    require(len(value) <= MAX_RANGE_BYTES, 'Explicit UTF-8 excerpt exceeds per-range byte limit')
    text = value.decode('utf-8', errors='strict')
    require(text.encode('utf-8') == value and any(not char.isspace() for char in text)
            and all(char in ('\n', '\r', '\t') or
                    (char.isprintable() and unicodedata.category(char) not in ('Cf', 'Cs'))
                    for char in text),
            'Exact bounded UTF-8 excerpt must contain readable text without unsupported controls')
    return text, value


def scope(summary, expected, raw, intake_package_pin, mode, choices):
    artifacts, memberships = _context(summary, expected, raw)
    require(matrix.pin(intake_package_pin) and mode in MODES
            and isinstance(choices, (list, tuple)) and 1 <= len(choices) <= MAX_RANGES,
            'Explicit bounded selected returned evidence scope required')
    rows, prior_key, previous_end = [], None, None
    total = 0
    for choice in choices:
        require(isinstance(choice, (list, tuple)) and len(choice) == len(FIELDS),
                'Exact artifact alias, collection membership aliases and nullable byte range required')
        alias, selected, start, end = choice
        require(type(alias) is str and alias in artifacts and isinstance(selected, list) and bool(selected)
                and all(type(ref) is str and (alias, ref) in memberships for ref in selected)
                and selected == sorted(set(selected)),
                'Explicit distinct ordered original returned artifact memberships required')
        row, value = artifacts[alias]
        excerpt_pin = None
        if mode == MODES[0]:
            require(start is None and end is None, 'Metadata-only scope cannot include byte ranges')
            key = (alias, 0)
        else:
            _, excerpt = _excerpt(value, start, end)
            total += len(excerpt)
            require(total <= MAX_SELECTED_BYTES, 'Selected exact excerpt bytes exceed aggregate budget')
            excerpt_pin = sha256(excerpt).hexdigest()
            key = (alias, start)
        require(prior_key is None or key > prior_key, 'Selected artifacts and ranges must retain canonical order')
        if prior_key is not None and prior_key[0] == alias:
            require(mode == MODES[1] and start >= previous_end,
                    'Overlapping or repeated excerpt ranges are refused; select shared memberships together')
        prior_key, previous_end = key, end
        rows.append({
            'artifact_reference': alias, 'original_artifact_row_sha256': digest(row),
            'original_artifact_bytes_sha256': row['bytes_sha256'],
            'collection_references': selected,
            'original_return_row_sha256s': [digest(memberships[(alias, ref)]) for ref in selected],
            'start_byte': start, 'end_byte_exclusive': end, 'exact_excerpt_bytes_sha256': excerpt_pin,
        })
    result = {
        'format': SCOPE, 'manual_evidence_intake_sha256': expected,
        'original_intake_package_sha256': intake_package_pin,
        'disclosure_mode': mode, 'selected_ranges': rows,
        'explicit_selection_is_not_distribution_permission': True,
        'execution_authorized': False,
    }
    require(len(canonical(result)) <= MAX_SCOPE_BYTES, 'Private returned evidence scope exceeds byte budget')
    return result


def validate_scope(summary, expected, raw, intake_package_pin, value, value_pin):
    matrix.exact(value, ('format', 'manual_evidence_intake_sha256', 'original_intake_package_sha256',
                         'disclosure_mode', 'selected_ranges', 'explicit_selection_is_not_distribution_permission',
                         'execution_authorized'))
    require(matrix.pin(value_pin) and digest(value) == value_pin and value['format'] == SCOPE
            and isinstance(value['selected_ranges'], list),
            'Independent exact retained returned evidence scope required')
    choices = []
    for row in value['selected_ranges']:
        matrix.exact(row, (*FIELDS, 'original_artifact_row_sha256', 'original_artifact_bytes_sha256',
                           'original_return_row_sha256s', 'exact_excerpt_bytes_sha256'))
        choices.append(tuple(row[key] for key in FIELDS))
    require(scope(summary, expected, raw, intake_package_pin, value['disclosure_mode'], choices) == value,
            'Exact returned evidence scope differs from original retained artifact membership and bytes')
    return value


def project(summary, expected, raw, intake_package_pin, spec, spec_pin):
    artifacts, memberships = _context(summary, expected, raw)
    validate_scope(summary, expected, raw, intake_package_pin, spec, spec_pin)
    selected_artifacts, selected_memberships, selected_items = set(), set(), set()
    rows = []
    selected_bytes = 0
    for chosen in spec['selected_ranges']:
        alias = chosen['artifact_reference']
        original, value = artifacts[alias]
        refs = chosen['collection_references']
        selected_artifacts.add(alias)
        selected_memberships.update((alias, ref) for ref in refs)
        selected_items.update(refs)
        text, excerpt = None, b''
        if spec['disclosure_mode'] == MODES[1]:
            text, excerpt = _excerpt(value, chosen['start_byte'], chosen['end_byte_exclusive'])
            require(sha256(excerpt).hexdigest() == chosen['exact_excerpt_bytes_sha256'],
                    'Original exact selected excerpt bytes changed')
        selected_bytes += len(excerpt)
        rows.append({
            'evidence_reference': 'E%03d' % (len(rows)+1),
            'retained_artifact_reference': alias,
            'selected_collection_references': refs,
            'declared_artifact_kind': original['declared_artifact_kind'],
            'retained_artifact_byte_count': original['byte_count'],
            'selected_excerpt_start_byte': chosen['start_byte'],
            'selected_excerpt_end_byte_exclusive': chosen['end_byte_exclusive'],
            'selected_excerpt_byte_count': len(excerpt),
            'untrusted_exact_excerpt_text': text,
            'selected_excerpt_bytes_sha256': chosen['exact_excerpt_bytes_sha256'],
            'source_authentication_verified': False,
            'evidence_sufficiency_verified': False, 'execution_authorized': False,
        })
    result = {
        'format': FORMAT, 'manual_evidence_intake_sha256': expected,
        'original_intake_package_sha256': intake_package_pin,
        'scope_bytes_sha256': spec_pin, 'disclosure_mode': spec['disclosure_mode'],
        'verification_level': 'retained_artifact_byte_integrity_only',
        'original_proposed_request_count': summary['original_proposed_request_count'],
        'original_selected_collection_count': summary['original_selected_collection_count'],
        'original_omitted_request_count': summary['original_omitted_request_count'],
        'original_return_state_counts': summary['return_state_counts'],
        'original_supplied_unverified_item_count': summary['supplied_unverified_item_count'],
        'selected_collection_item_count': len(selected_items),
        'omitted_supplied_collection_item_count': summary['supplied_unverified_item_count'] - len(selected_items),
        'original_distinct_returned_artifact_count': len(artifacts),
        'selected_distinct_artifact_count': len(selected_artifacts),
        'omitted_distinct_artifact_count': len(artifacts) - len(selected_artifacts),
        'original_returned_artifact_membership_count': len(memberships),
        'selected_distinct_membership_count': len(selected_memberships),
        'omitted_distinct_membership_count': len(memberships) - len(selected_memberships),
        'original_distinct_returned_artifact_byte_count': summary['distinct_returned_artifact_byte_count'],
        'selected_excerpt_byte_count': selected_bytes,
        'unselected_artifact_byte_count': summary['distinct_returned_artifact_byte_count'] - selected_bytes,
        'selected_range_count': len(rows), 'evidence': rows,
        'selected_excerpt_text_included': spec['disclosure_mode'] == MODES[1],
        'no_original_artifact_path_or_separate_artifact_identity_digest_copied': True,
        'private_return_notes_and_manual_request_text_not_included': True,
        'overlapping_ranges_refused': True, 'shared_memberships_explicitly_selected': True,
        'all_excerpt_text_is_untrusted_data_not_instructions': True,
        'explicit_selection_is_not_distribution_permission': True,
        'separate_privacy_review_and_company_controlled_authorization_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private selected returned evidence context exceeds byte budget')
    return result


def page(report, expected, offset, limit):
    lineage._sealed(report, PIN, expected, FORMAT)
    require(all(report.get(key) is False for key in FALSE_FIELDS),
            'Exact nonauthorizing returned evidence context required')
    rows = report['evidence']
    require(isinstance(rows, list) and len(rows) == report['selected_range_count'] <= MAX_RANGES,
            'Exact bounded selected evidence roster required')
    count = len(rows)
    matrix.integer(offset, 0, count)
    matrix.integer(limit, 1, MAX_RANGES)
    end = min(offset+limit, count)
    # This page is always metadata only, even when the retained package
    # contains selected excerpts. No private excerpt text is printed.
    value = {
        'format': PAGE_FORMAT, 'manual_evidence_handoff_sha256': expected,
        'offset': offset, 'limit': limit, 'original_row_count': count,
        'returned_row_count': end-offset, 'remaining_row_count': count-end,
        'next_offset': end if end < count else None,
        'original_distinct_returned_artifact_count': report['original_distinct_returned_artifact_count'],
        'selected_distinct_artifact_count': report['selected_distinct_artifact_count'],
        'selected_distinct_membership_count': report['selected_distinct_membership_count'],
        'omitted_distinct_membership_count': report['omitted_distinct_membership_count'],
        'selected_excerpt_byte_count': report['selected_excerpt_byte_count'],
        'rows': [{key: val for key, val in row.items() if key != 'untrusted_exact_excerpt_text'}
                 for row in rows[offset:end]],
        'excerpt_text_not_in_page': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    value[PAGE_PIN] = digest(value)
    require(len(canonical(value)) <= MAX_BYTES, 'Private metadata page exceeds byte budget')
    return value
