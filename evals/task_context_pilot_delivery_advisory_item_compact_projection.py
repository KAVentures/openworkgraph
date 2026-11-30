"""Lossless categorical occurrence grouping for bounded item evidence queries.

One item and one exact intake digest form a group; an absent retained
round is a separate null group. Every matching occurrence retains its
snapshot and round ordinal and status pins. This is not semantic
deduplication or an estimate of provider invocations.
"""
from . import task_context_pilot_delivery_advisory_evidence_projection as evidence
from . import task_context_pilot_delivery_advisory_item_projection as items
from . import task_context_pilot_delivery_advisory_occurrence_groups as grouping

FORMAT = 'openworkgraph.delivery-advisory-item-compact-page.v1'
QUERY = 'openworkgraph.delivery-advisory-item-compact-query.v1'
CURSOR = 'openworkgraph.delivery-advisory-item-compact-cursor.v1'
PIN = 'advisory_item_compact_page_sha256'
KINDS = ('snapshot_item', 'round_item')
QUERY_KEYS = ('format', 'item_query')
CURSOR_KEYS = ('format', 'timeline_sha256', 'query_sha256', 'offset')
require = evidence._require


def query(value):
    """Wrap the exact original item query; no hidden filter or budget change."""
    from copy import deepcopy
    result = {'format': QUERY, 'item_query': deepcopy(value)}
    validate(result)
    return result


def validate(value):
    evidence._exact(value, QUERY_KEYS, 'Unexpected compact item query fields')
    require(value['format'] == QUERY, 'Unsupported compact item query format')
    base = items.validate(value['item_query'])
    require(base['kind'] in KINDS,
            'Compact grouping requires snapshot-item or round-item observations')
    return value


def _observations(kind, timeline, reports, original, rounds):
    number = original['packet_number']
    for ordinal, report in enumerate(reports, 1):
        packet = report['packets'][number - 1]
        retained = packet['retained_rounds']
        selected = (([retained[-1]] if retained else [None])
                    if kind == 'snapshot_item' else retained)
        for declaration in selected:
            comp = rounds[declaration['intake_bundle_sha256']] if declaration is not None else None
            yield {
                **items._snapshot_ref(timeline, ordinal), **items._identity(original),
                'original_flags': original['flags'],
                'portfolio_state': packet['portfolio_state'],
                'retained_round_count': len(retained),
                **items._comparison_ref(original, declaration, comp),
            }


def _groups(timeline, reports, originals, rounds, base, numbers, selectors, first, last):
    # Work on one original item at a time; at most 96 observation rows
    # are grouped at once even when the complete query population is large.
    for number in sorted(originals):
        for original in originals[number]:
            def include(row):
                return items._matches(original, row, base, numbers, selectors, first, last)
            rows = _observations(base['kind'], timeline, reports, original, rounds)
            yield from grouping.group(rows, include)


def expand(group):
    """Reconstruct exact normalized rows from one compact group.

    Expansion restores the original categorical row shape, not private
    original action bodies or untrusted advice text. Groups are ordered
    by item and first occurrence; sorting expanded rows by snapshot,
    packet, round and item reproduces the ungrouped query order.
    """
    fields = (*grouping.IDENTITY_FIELDS, *grouping.GROUP_FIELDS)
    evidence._exact(group, (*fields, 'total_occurrences_before_filters', 'occurrences'),
                    'Unexpected compact item group fields')
    require(type(group['total_occurrences_before_filters']) is int
            and 1 <= group['total_occurrences_before_filters'] <= grouping.MAX_OBSERVATIONS
            and isinstance(group['occurrences'], list)
            and 1 <= len(group['occurrences']) <= group['total_occurrences_before_filters'],
            'Compact group occurrence population differs')
    shared = {key: group[key] for key in fields}
    result = []
    for occurrence in group['occurrences']:
        evidence._exact(occurrence, grouping.OCCURRENCE_FIELDS,
                        'Unexpected compact occurrence fields')
        result.append({**shared, **occurrence})
    rebuilt = grouping.group(result, lambda row: True)
    require(len(rebuilt) == 1
            and all(rebuilt[0][key] == group[key] for key in (*fields, 'occurrences')),
            'Compact occurrence group cannot reproduce original normalized rows')
    return result


def _cursor(timeline_pin, query_pin, offset):
    return {'format': CURSOR, 'timeline_sha256': timeline_pin,
            'query_sha256': query_pin, 'offset': offset}


def _offset(cursor, timeline_pin, query_pin):
    if cursor is None:
        return 0
    evidence._exact(cursor, CURSOR_KEYS, 'Unexpected compact item cursor fields')
    require(cursor['format'] == CURSOR and cursor['timeline_sha256'] == timeline_pin
            and cursor['query_sha256'] == query_pin
            and type(cursor['offset']) is int and cursor['offset'] >= 1,
            'Cursor does not refer to this exact compact item query')
    return cursor['offset']


def _measure(rows):
    expanded = [observation for row in rows for observation in expand(row)]
    return {
        'returned_group_count': len(rows),
        'returned_occurrence_count': len(expanded),
        'compact_row_array_bytes': len(evidence.canonical(rows)),
        'expanded_row_array_bytes': len(evidence.canonical(expanded)),
        'token_usage_measured': False,
        'provider_cost_measured': False,
    }


def page(timeline, reports, originals, rounds, timeline_pin, report_pin, value, cursor=None):
    """Count groups and original observations; emit complete bounded groups."""
    validate(value)
    require(evidence._pin(timeline_pin) and evidence._pin(report_pin),
            'Independent verified timeline pins required')
    base = value['item_query']
    _, selected_count = items._corpus(timeline, reports, originals, rounds)
    numbers, selectors, first, last = items._scope(base, timeline, originals)
    query_pin = evidence.digest(value)
    offset = _offset(cursor, timeline_pin, query_pin)
    population = matching = all_occurrences = matched_occurrences = omitted_prefix = 0
    candidates = []
    for row in _groups(timeline, reports, originals, rounds, base, numbers, selectors, first, last):
        population += 1
        all_occurrences += row['total_occurrences_before_filters']
        count = len(row['occurrences'])
        if count == 0:
            continue
        matched_occurrences += count
        if matching < offset:
            omitted_prefix += count
        elif matching < offset + base['max_rows']:
            candidates.append(row)
        matching += 1
    require(cursor is None or offset < matching, 'Compact cursor outside matching population')
    planned = sum(row['item_count'] for row in timeline['packets'])
    total = timeline['original_action_count']
    require(0 <= selected_count <= planned <= total, 'Original action scope does not reconcile')

    def body(rows):
        end = offset + len(rows)
        count = sum(len(row['occurrences']) for row in rows)
        result = {
            'format': FORMAT, 'timeline_bundle_sha256': timeline_pin,
            'timeline_report_sha256': report_pin,
            'workbench_sha256': timeline['workbench_sha256'],
            'packet_plan_sha256': timeline['packet_plan_sha256'],
            'query_sha256': query_pin, 'query': value,
            'effective_snapshot_range': [first, last],
            'coverage': {
                'original_action_count': total,
                'planned_action_count': planned,
                'selected_workbench_action_count': selected_count,
                'outside_workbench_planned_action_count': planned - selected_count,
                'outside_plan_action_count': total - planned,
                'verified_snapshot_count': timeline['snapshot_count'],
                'distinct_retained_intake_pin_count': len(rounds),
                'total_groups_before_filters': population,
                'matching_groups': matching,
                'excluded_groups': population - matching,
                'groups_before_page': offset,
                'returned_groups': len(rows),
                'remaining_matching_groups': matching - end,
                'total_occurrences_before_filters': all_occurrences,
                'matching_occurrences': matched_occurrences,
                'excluded_occurrences': all_occurrences - matched_occurrences,
                'occurrences_before_page': omitted_prefix,
                'returned_occurrences': count,
                'remaining_matching_occurrences': matched_occurrences - omitted_prefix - count,
                'all_matching_groups_on_this_page': offset == 0 and end == matching,
            },
            'rows': rows,
            'serialization_measurement': _measure(rows),
            'next_cursor': _cursor(timeline_pin, query_pin, end) if end < matching else None,
            'historical_completeness_verified': False,
            'representative_selection_verified': False,
            'provider_delivery_verified': False, 'semantic_advice_verified': False,
            'external_distribution_authorized': False, 'execution_authorized': False,
            'resolved_original_action_count': 0,
            'interpretation': ('Exact intake identity grouping preserves each matching categorical '
                               'occurrence. Missing declarations are a distinct null group. '
                               'Byte measurements compare row arrays only, not provider tokens or costs.'),
        }
        result[PIN] = evidence.digest(result)
        return result

    result = body([])
    require(len(evidence.canonical(result)) <= base['max_bytes'],
            'Compact page metadata exceeds byte budget')
    for candidate in candidates:
        proposed = body([*result['rows'], candidate])
        if len(evidence.canonical(proposed)) > base['max_bytes']:
            break
        result = proposed
    require(result['rows'] or not candidates,
            'Next complete compact group exceeds byte budget; narrow scope or increase budget')
    return result
