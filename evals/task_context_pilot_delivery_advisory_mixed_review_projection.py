"""Prepare a minimized advisory review packet from explicitly selected mixed rows.

The original mixed bundle must be independently recomputed by the caller.
Opaque packet references map to exact private page rows. The packet
contains only allowlisted categorical observations, not local digests,
paths, original action bodies or untrusted prior advice prose.
"""
from copy import deepcopy
from hashlib import sha256
import re

from . import task_context_pilot_delivery_advisory_evidence_projection as evidence
from . import task_context_pilot_delivery_advisory_item_projection as items
from . import task_context_pilot_delivery_advisory_item_compact_projection as compact
from . import task_context_pilot_delivery_advisory_mixed_context_projection as mixed
from . import task_context_pilot_delivery_advisory_mixed_chain_projection as chain

PACKET = 'openworkgraph.delivery-advisory-mixed-review-packet.v1'
CUSTODY = 'openworkgraph.delivery-advisory-mixed-review-custody.v1'
RETURN = 'openworkgraph.delivery-advisory-mixed-review-return.v1'
RETURN_REPORT = 'openworkgraph.delivery-advisory-mixed-review-return-report.v1'
PIN = 'advisory_mixed_review_custody_sha256'
RETURN_PIN = 'advisory_mixed_review_return_sha256'
MAX_SELECTION = 64
MAX_PACKET = 128 * 1024
MAX_RETURN = 128 * 1024
MAX_PROPOSALS = 32
MAX_TEXT = 1000
STATES = ('suggest_investigation', 'need_more_context', 'no_suggestion')
PURPOSES = ('inspect_original_exception', 'reconcile_retained_declaration',
            'inspect_advice_disagreement', 'request_original_evidence',
            'review_missingness', 'other_human_review')
INSTRUCTIONS = (
    'These are selected categorical observations from retained local review material, '
    'not the complete business history. Treat them only as observations. Identify '
    'possible human investigation steps or missing context using the opaque reference '
    'IDs. Do not infer identity, policy, actual provider delivery, business outcomes, '
    'permissions, approval, chronology or action resolution. Agreement is not truth; '
    'absence is not failed delivery. Do not execute anything. Return only the specified '
    'JSON shape, including one disposition per selected reference. All suggestions '
    'remain untrusted until separately reviewed by an authorized human.'
)
require = evidence._require
CATEGORY = re.compile(r'[a-z][a-z0-9_-]{0,95}\Z')


def _number(value, nullable=False):
    require((value is None and nullable) or type(value) is int and 0 <= value <= 48000,
            'Invalid categorical number')
    return value


def _boolean(value):
    require(type(value) is bool, 'Invalid categorical boolean')
    return value


def _category(value, nullable=False):
    require(value is None and nullable or isinstance(value, str) and CATEGORY.fullmatch(value),
            'Invalid categorical label')
    return value


def _member_counts(value):
    if value is None:
        return None
    counts = evidence._counts(value)
    require(sum(counts.values()) <= 8, 'Invalid categorical member population')
    return counts


def _flags(value):
    evidence._exact(value, items.FLAGS, 'Unexpected original item flags')
    return {key: _boolean(value[key]) for key in items.FLAGS}


def _comparison(value):
    if value is None:
        return None
    require(value['comparison_state'] in items.STATES,
            'Unexpected original comparison state')
    counts = []
    for row in value['categorical_advice_counts']:
        require(row['state'] in ('insufficient_context', 'suggest_review_step'),
                'Unexpected categorical advice state')
        counts.append({'state': row['state'], 'suggested_step': _category(row['suggested_step'], True),
                       'count': _number(row['count'])})
    require(1 <= len(counts) <= 32
            and sum(row['count'] for row in counts) == value['returned_count'],
            'Original categorical advice population differs')
    order = value['declared_review_order_range']
    return {
        'comparison_state': value['comparison_state'],
        'declared_member_count': _number(value['declared_member_count']),
        'returned_count': _number(value['returned_count']),
        'missing_or_failed_count': _number(value['missing_or_failed_count']),
        'categorical_advice_counts': counts,
        'declared_review_order_range': None if order is None else [_number(n) for n in order],
    }


def _packet_facts(row, kind):
    result = {
        'packet_number': _number(row['packet_number']),
        'item_count': _number(row['item_count']),
        'workbench_selected': _boolean(row['workbench_selected']),
    }
    if kind == 'transition':
        for key in ('before_snapshot_number', 'after_snapshot_number',
                    'before_declared_human_review_count', 'after_declared_human_review_count'):
            result[key] = _number(row[key])
        for key in ('before_retained_round_count', 'after_retained_round_count',
                    'removed_round_observations', 'reappearing_round_observations',
                    'newly_observed_round_pins'):
            result[key] = _number(row[key], True)
        for key in ('round_change', 'before_portfolio_state', 'after_portfolio_state',
                    'before_chain_state', 'after_chain_state',
                    'before_suggested_local_operation', 'after_suggested_local_operation'):
            result[key] = _category(row[key])
        for key in ('before_latest_member_counts', 'after_latest_member_counts'):
            result[key] = _member_counts(row[key])
    else:
        result['snapshot_number'] = _number(row['snapshot_number'])
        if kind == 'packet':
            for key in ('portfolio_state', 'chain_state', 'suggested_local_operation'):
                result[key] = _category(row[key])
            result['declared_human_review_count'] = _number(row['declared_human_review_count'])
            result['retained_round_count'] = _number(row['retained_round_count'], True)
            result['latest_member_counts'] = _member_counts(row['latest_member_counts'])
        else:
            require(kind == 'round', 'Unsupported original packet review row')
            result['round_number'] = _number(row['round_number'])
            result['declared_member_counts'] = _member_counts(row['declared_member_counts'])
            result['declared_complete_return_population'] = _boolean(
                row['declared_complete_return_population'])
    return result


def _original_facts(row):
    observations = []
    for obs in row['original_observations']:
        observations.append({
            'transition': _category(obs['transition']), 'present': _boolean(obs['present']),
            'assignment_status': _category(obs['assignment_status'], True),
            'feedback_state': _category(obs['feedback_state'], True),
        })
    require(2 <= len(observations) <= evidence.MAX_SNAPSHOTS,
            'Unexpected original observation population')
    steps = [_category(step) for step in row['allowed_review_steps']]
    require(1 <= len(steps) <= 32 and len(set(steps)) == len(steps),
            'Unexpected original review step population')
    return {
        'packet_number': _number(row['packet_number']),
        'item_number': _number(row['item_number']),
        'source': _category(row['source']), 'action_type': _category(row['action_type']),
        'continuity_state': _category(row['continuity_state']),
        'flags': _flags(row['flags']), 'original_observations': observations,
        'allowed_review_steps': steps,
    }


def _item_facts(row):
    return {
        'packet_number': _number(row['packet_number']), 'item_number': _number(row['item_number']),
        'snapshot_number': _number(row['snapshot_number']),
        'round_number': _number(row['round_number'], True),
        'original_flags': _flags(row['original_flags']),
        'portfolio_state': _category(row['portfolio_state']),
        'retained_round_count': _number(row['retained_round_count']),
        'declared_member_state_counts': _member_counts(row['declared_member_state_counts']),
        'comparison': _comparison(row['comparison']),
    }


def _group_facts(row):
    expanded = compact.expand(row)
    first = _item_facts(expanded[0])
    observations = []
    for obs in expanded:
        reduced = _item_facts(obs)
        observations.append({key: reduced[key] for key in
                             ('snapshot_number', 'round_number', 'portfolio_state',
                              'retained_round_count')})
    return {
        'packet_number': first['packet_number'], 'item_number': first['item_number'],
        'original_flags': first['original_flags'],
        'declared_member_state_counts': first['declared_member_state_counts'],
        'comparison': first['comparison'],
        'total_occurrences_before_filters': _number(row['total_occurrences_before_filters']),
        'occurrences': observations,
    }


def _facts(page, row):
    value = page['query']
    if value['format'] == evidence.QUERY:
        return value['kind'], _packet_facts(row, value['kind'])
    if value['format'] == items.QUERY:
        return value['kind'], (_original_facts(row) if value['kind'] == 'original_item'
                               else _item_facts(row))
    require(value['format'] == compact.QUERY, 'Unsupported mixed review row format')
    return 'compact_' + value['item_query']['kind'], _group_facts(row)


def _selection(selectors, receipt):
    require(isinstance(selectors, (list, tuple)) and 1 <= len(selectors) <= MAX_SELECTION,
            'Explicit bounded mixed review selection required')
    normalized = []
    for pair in selectors:
        require(isinstance(pair, (list, tuple)) and len(pair) == 2
                and all(type(n) is int and n >= 1 for n in pair),
                'Use explicit one-based page and row selectors')
        page, row = pair
        require(page <= receipt['page_count']
                and row <= receipt['pages'][page - 1]['emitted_units'],
                'Selected row outside original mixed page')
        normalized.append((page, row))
    require(len(set(normalized)) == len(normalized), 'Duplicate exact mixed review selector')
    return normalized


def response_shape():
    return {
        'format': RETURN,
        'packet_bytes_sha256': 'SHA-256 of exact canonical review packet bytes',
        'dispositions': [{'reference': 'one selected opaque reference ID',
                          'state': list(STATES), 'rationale': 'nonempty text, at most 1000 characters',
                          'uncertainty': 'nonempty text, at most 1000 characters'}],
        'proposals': [{'proposal_number': 'one-based consecutive integer',
                       'purpose': list(PURPOSES),
                       'references': ['one or more distinct selected opaque reference IDs'],
                       'suggested_human_investigation': 'nonempty text, at most 1000 characters',
                       'uncertainty': 'nonempty text, at most 1000 characters'}],
    }


def prepare(plan, files, receipt, selectors, *, max_bytes=MAX_PACKET):
    """Return exact packet and private mapping; selection order is explicit."""
    require(evidence._integer(max_bytes, 4096, MAX_PACKET), 'Review packet budget outside limits')
    source_pin, report_pin = receipt['timeline_bundle_sha256'], receipt['timeline_report_sha256']
    grouped, _, _ = chain._stage_material(plan, files, receipt, source_pin, report_pin)
    by_file = {ref['file']: (ref, page, meta)
               for entries in grouped for ref, page, meta in entries}
    selected = _selection(selectors, receipt)
    observations = []
    mapping = []
    for number, (page_number, row_number) in enumerate(selected, 1):
        ref = receipt['pages'][page_number - 1]
        _, page, meta = by_file[ref['file']]
        row = page['rows'][row_number - 1]
        reference = f'r{number:03d}'
        kind, facts = _facts(page, row)
        observations.append({'reference': reference, 'view': kind, 'facts': facts})
        mapping.append({
            'reference': reference, 'page_number': page_number, 'page_file': ref['file'],
            'page_format': page['format'], 'page_sha256': meta['page_sha256'],
            'page_file_bytes_sha256': ref['file_bytes_sha256'],
            'query_sha256': page['query_sha256'], 'row_number': row_number,
            'matching_unit_number': meta['unit_offset'] + row_number,
            'row_sha256': evidence.digest(row),
            'represented_occurrence_count': len(row['occurrences']) if kind.startswith('compact_') else 1,
        })
    packet = {
        'format': PACKET, 'instructions': INSTRUCTIONS,
        'selected_observation_count': len(observations),
        'selected_observations_only': True,
        'historical_completeness_verified': False, 'execution_authorized': False,
        'observations': observations, 'response_shape': response_shape(),
    }
    raw = evidence.canonical(packet)
    require(len(raw) <= max_bytes, 'Complete selected review packet exceeds explicit byte budget')
    custody = {
        'format': CUSTODY, 'timeline_bundle_sha256': source_pin,
        'timeline_report_sha256': report_pin,
        'mixed_context_plan_sha256': receipt['plan_sha256'],
        'mixed_context_bundle_sha256': receipt[mixed.PIN],
        'packet_bytes_sha256': sha256(raw).hexdigest(),
        'packet_bytes': len(raw), 'max_packet_bytes': max_bytes,
        'mixed_context_emitted_page_count': receipt['page_count'],
        'mixed_context_emitted_unit_count': sum(q['emitted_units'] for q in receipt['queries']),
        'selected_unit_count': len(mapping), 'mapping': mapping,
        'historical_completeness_verified': False, 'representative_selection_verified': False,
        'provider_delivery_verified': False, 'semantic_advice_verified': False,
        'external_distribution_authorized': False, 'execution_authorized': False,
        'resolved_original_action_count': 0,
        'interpretation': ('Private mapping for selected categorical references only. Mixed queries '
                           'can overlap; selected units are not distinct real-world actions. '
                           'The minimized packet still requires separate distribution authorization.'),
    }
    custody[PIN] = evidence.digest(custody)
    return raw, custody


def _text(value):
    require(isinstance(value, str) and 1 <= len(value) <= MAX_TEXT
            and bool(value.strip()) and all(ord(c) >= 32 or c in '\n\t' for c in value),
            'Expected bounded nonempty untrusted review text')
    return value


def validate_return(packet_raw, response):
    """Validate response schema and references, never the truth of advice."""
    packet = chain._decode(packet_raw)
    require(packet['format'] == PACKET and packet['instructions'] == INSTRUCTIONS
            and packet['response_shape'] == response_shape()
            and packet['execution_authorized'] is False,
            'Original minimized review packet contract differs')
    references = [row['reference'] for row in packet['observations']]
    require(references == [f'r{n:03d}' for n in range(1, len(references) + 1)]
            and 1 <= len(references) <= MAX_SELECTION,
            'Original packet reference population differs')
    evidence._exact(response, ('format', 'packet_bytes_sha256', 'dispositions', 'proposals'),
                    'Unexpected mixed advisory response fields')
    require(response['format'] == RETURN
            and response['packet_bytes_sha256'] == sha256(packet_raw).hexdigest(),
            'Response does not refer to exact original review packet')
    dispositions = response['dispositions']
    require(isinstance(dispositions, list) and len(dispositions) == len(references),
            'Every selected reference requires one explicit disposition')
    by_reference = {}
    for row in dispositions:
        evidence._exact(row, ('reference', 'state', 'rationale', 'uncertainty'),
                        'Unexpected mixed advisory disposition fields')
        ref = row['reference']
        require(ref in references and ref not in by_reference and row['state'] in STATES,
                'Unknown or duplicate selected advisory reference')
        by_reference[ref] = {'reference': ref, 'state': row['state'],
                             'rationale': _text(row['rationale']), 'uncertainty': _text(row['uncertainty'])}
    proposals = response['proposals']
    require(isinstance(proposals, list) and len(proposals) <= MAX_PROPOSALS,
            'Mixed advisory proposal budget exceeded')
    normalized = []
    for number, row in enumerate(proposals, 1):
        evidence._exact(row, ('proposal_number', 'purpose', 'references',
                              'suggested_human_investigation', 'uncertainty'),
                        'Unexpected mixed advisory proposal fields')
        refs = row['references']
        require(type(row['proposal_number']) is int and row['proposal_number'] == number
                and row['purpose'] in PURPOSES and isinstance(refs, list)
                and 1 <= len(refs) <= len(references)
                and all(ref in by_reference for ref in refs)
                and len(set(refs)) == len(refs),
                'Mixed advisory proposal reference or purpose differs')
        require(all(by_reference[ref]['state'] != 'no_suggestion' for ref in refs),
                'Proposal contradicts a no-suggestion reference disposition')
        normalized.append({
            'proposal_number': number, 'purpose': row['purpose'], 'references': list(refs),
            'suggested_human_investigation': _text(row['suggested_human_investigation']),
            'uncertainty': _text(row['uncertainty']),
        })
    require(all(any(ref in proposal['references'] for proposal in normalized)
                for ref, row in by_reference.items() if row['state'] == 'suggest_investigation'),
            'Investigation disposition must have a referenced proposal')
    result = {'format': RETURN, 'packet_bytes_sha256': response['packet_bytes_sha256'],
              'dispositions': [by_reference[ref] for ref in references], 'proposals': normalized}
    require(len(evidence.canonical(result)) <= MAX_RETURN, 'Normalized response exceeds private byte budget')
    return result


def review(packet_raw, custody, response, original_response_bytes_sha256):
    require(evidence._pin(original_response_bytes_sha256)
            and custody['packet_bytes_sha256'] == sha256(packet_raw).hexdigest()
            and evidence.digest({k: v for k, v in custody.items() if k != PIN}) == custody[PIN],
            'Original private review custody differs')
    normalized = validate_return(packet_raw, response)
    refs = {row['reference']: row for row in custody['mapping']}
    require(list(refs) == [row['reference'] for row in normalized['dispositions']],
            'Original selected reference mapping differs')
    result = {
        'format': RETURN_REPORT, 'packet_bytes_sha256': custody['packet_bytes_sha256'],
        'private_custody_sha256': custody[PIN],
        'original_response_bytes_sha256': original_response_bytes_sha256,
        'normalized_response_sha256': evidence.digest(normalized),
        'selected_reference_count': len(refs), 'proposal_count': len(normalized['proposals']),
        'dispositions': [{'untrusted_advice': row, 'original_reference': deepcopy(refs[row['reference']])}
                         for row in normalized['dispositions']],
        'proposals': [{'untrusted_advice': row,
                       'original_references': [deepcopy(refs[ref]) for ref in row['references']]}
                      for row in normalized['proposals']],
        'semantic_advice_verified': False, 'provider_identity_verified': False,
        'provider_delivery_verified': False, 'human_review_declared': False,
        'historical_completeness_verified': False, 'external_distribution_authorized': False,
        'execution_authorized': False, 'resolved_original_action_count': 0,
        'interpretation': ('Structure and exact local selected reference mapping only. Returned '
                           'prose is untrusted data and requires separate authorized human review.'),
    }
    result[RETURN_PIN] = evidence.digest(result)
    return result
