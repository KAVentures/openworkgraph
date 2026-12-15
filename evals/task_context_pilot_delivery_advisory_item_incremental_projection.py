"""Retrieve only new adjacent item observations after an exact timeline extension.

An extension preserves the old ordered snapshot prefix. Retained round
membership within a new snapshot may still change. This projection keeps
removals, moved ordinals, first observations and reappearances separate,
without treating any of them as a provider invocation or business outcome.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_evidence_projection as evidence
from . import task_context_pilot_delivery_advisory_item_projection as items

FORMAT = 'openworkgraph.delivery-advisory-item-incremental-page.v1'
QUERY = 'openworkgraph.delivery-advisory-item-incremental-query.v1'
CURSOR = 'openworkgraph.delivery-advisory-item-incremental-cursor.v1'
PIN = 'advisory_item_incremental_page_sha256'
CHANGES = ('all', 'changed', 'unchanged', 'first_observed', 'reappeared',
           'removed', 'moved', 'retained', 'missing_both')
ROUND_CHANGES = ('first_observed', 'reappeared', 'removed', 'moved', 'retained')
QUERY_KEYS = ('format', 'item_filter', 'change')
CURSOR_KEYS = ('format', 'original_timeline_sha256', 'extended_timeline_sha256',
               'query_sha256', 'offset')
require = evidence._require


def query(*, packet_numbers=(), item_selectors=(), required_flags=(), flag_match='all',
          change='all', max_rows=20, max_bytes=32768):
    """Select original item identities and exact incremental change categories."""
    value = {
        'format': QUERY,
        'item_filter': items.query('original_item', packet_numbers=packet_numbers,
                                   item_selectors=item_selectors, required_flags=required_flags,
                                   flag_match=flag_match, max_rows=max_rows, max_bytes=max_bytes),
        'change': change,
    }
    validate(value)
    return value


def validate(value):
    evidence._exact(value, QUERY_KEYS, 'Unexpected incremental item query fields')
    require(value['format'] == QUERY and value['change'] in CHANGES,
            'Unsupported incremental item query')
    base = items.validate(value['item_filter'])
    require(base['kind'] == 'original_item',
            'Incremental item queries require original identity filters')
    return value


def _prefix(before, after):
    """Both corpora are independently verified; require exact retained prefix."""
    old, old_reports, old_items, old_rounds = before
    new, new_reports, new_items, new_rounds = after
    items._corpus(old, old_reports, old_items, old_rounds)
    items._corpus(new, new_reports, new_items, new_rounds)
    count = old['snapshot_count']
    require(new['snapshot_count'] > count and new_items == old_items,
            'Incremental query requires a strict extension of the same original item population')
    for key in ('workbench_sha256', 'packet_plan_sha256', 'packet_count',
                'selected_packet_count', 'original_action_count'):
        require(old[key] == new[key], 'Original timeline extension scope differs')
    require(new['snapshots'][:count] == old['snapshots']
            and new_reports[:count] == old_reports,
            'Exact old snapshot prefix does not survive in extension')
    require(set(old_rounds) <= set(new_rounds)
            and all(new_rounds[pin] == data for pin, data in old_rounds.items()),
            'Original retained comparison corpus differs')
    return count


def _pins(packet):
    rows = packet['retained_rounds']
    result = {row['intake_bundle_sha256']: row for row in rows}
    require(len(rows) == len(result), 'Round intake pin repeated within one snapshot')
    return result


def _reference(item, row, rounds):
    if row is None:
        return None
    data = rounds[row['intake_bundle_sha256']]
    normalized = data['items'][item['item_number'] - 1]
    return {
        'round_number': row['round_number'],
        'comparison_state': normalized['comparison_state'],
        'returned_count': normalized['returned_count'],
        'declared_member_count': normalized['declared_member_count'],
    }


def _round_changes(item, old, new, prior, rounds):
    left, right = _pins(old), _pins(new)
    # First retain the old declaration order; then emit additions in the new order.
    keys = [*left, *(pin for pin in right if pin not in left)]
    result = []
    for pin in keys:
        previous, current = left.get(pin), right.get(pin)
        if previous is None:
            category = 'reappeared' if pin in prior else 'first_observed'
        elif current is None:
            category = 'removed'
        elif previous['round_number'] != current['round_number']:
            category = 'moved'
        else:
            category = 'retained'
        data = rounds[pin]
        result.append({
            'intake_bundle_sha256': pin,
            'comparison_bundle_sha256': data['comparison_bundle_sha256'],
            'comparison_report_sha256': data['comparison_report_sha256'],
            'change': category,
            'before': _reference(item, previous, rounds),
            'after': _reference(item, current, rounds),
        })
    require(sum(row['before'] is not None for row in result) == len(left)
            and sum(row['after'] is not None for row in result) == len(right),
            'Incremental retained observation population differs')
    return result


def _row(timeline, number, item, old, new, prior, rounds):
    before_ref = items._snapshot_ref(timeline, number - 1)
    after_ref = items._snapshot_ref(timeline, number)
    changes = _round_changes(item, old, new, prior, rounds)
    counts = dict.fromkeys(ROUND_CHANGES, 0)
    counts.update(Counter(row['change'] for row in changes))
    left = old['retained_rounds']
    right = new['retained_rounds']
    before_latest = (_reference(item, left[-1], rounds) if left else None)
    after_latest = (_reference(item, right[-1], rounds) if right else None)
    before_pin = left[-1]['intake_bundle_sha256'] if left else None
    after_pin = right[-1]['intake_bundle_sha256'] if right else None
    changed = (any(counts[k] for k in ROUND_CHANGES if k != 'retained')
               or old['portfolio_state'] != new['portfolio_state'])
    return {
        **items._identity(item), 'original_flags': deepcopy(item['flags']),
        'before_snapshot': before_ref, 'after_snapshot': after_ref,
        'before_portfolio_state': old['portfolio_state'],
        'after_portfolio_state': new['portfolio_state'],
        'before_retained_round_count': len(left), 'after_retained_round_count': len(right),
        'before_latest_intake_sha256': before_pin, 'after_latest_intake_sha256': after_pin,
        'before_latest_comparison': before_latest, 'after_latest_comparison': after_latest,
        'latest_intake_changed': before_pin != after_pin,
        'missing_round_both_snapshots': not left and not right,
        'categorical_observation_changed': bool(changed),
        'round_change_counts': counts, 'round_changes': changes,
    }


def _rows(corpus, start):
    timeline, reports, originals, rounds = corpus
    prior = {number: set() for number in originals}
    for report in reports[:start]:
        for number in originals:
            prior[number].update(_pins(report['packets'][number - 1]))
    for number in range(start + 1, len(reports) + 1):
        previous, current = reports[number - 2:number]
        for packet in sorted(originals):
            old, new = previous['packets'][packet - 1], current['packets'][packet - 1]
            for item in originals[packet]:
                yield item, _row(timeline, number, item, old, new, prior[packet], rounds)
            prior[packet].update(_pins(new))


def _matches(item, row, base, mode, numbers, selectors):
    if not items._matches(item, item, base, numbers, selectors, 1, 1):
        return False
    if mode == 'all':
        return True
    if mode == 'changed':
        return row['categorical_observation_changed']
    if mode == 'unchanged':
        return not row['categorical_observation_changed']
    if mode == 'missing_both':
        return row['missing_round_both_snapshots']
    return row['round_change_counts'][mode] > 0


def _cursor(old_pin, new_pin, query_pin, offset):
    return {'format': CURSOR, 'original_timeline_sha256': old_pin,
            'extended_timeline_sha256': new_pin, 'query_sha256': query_pin, 'offset': offset}


def _offset(cursor, old_pin, new_pin, query_pin):
    if cursor is None:
        return 0
    evidence._exact(cursor, CURSOR_KEYS, 'Unexpected incremental cursor fields')
    require(type(cursor['offset']) is int and cursor['offset'] > 0
            and cursor == _cursor(old_pin, new_pin, query_pin, cursor['offset']),
            'Cursor does not refer to this exact verified extension query')
    return cursor['offset']


def page(before, after, old_pin, new_pin, old_report_pin, new_report_pin, value, cursor=None):
    """Emit bounded item transitions for the newly appended snapshots only."""
    validate(value)
    require(all(evidence._pin(pin) for pin in
                (old_pin, new_pin, old_report_pin, new_report_pin)) and old_pin != new_pin,
            'Independent original and extended timeline pins required')
    start = _prefix(before, after)
    timeline, reports, originals, rounds = after
    base = value['item_filter']
    numbers, selectors, _, _ = items._scope(base, timeline, originals)
    query_pin = evidence.digest(value)
    offset = _offset(cursor, old_pin, new_pin, query_pin)
    population = matching = 0
    candidates = []
    total_categories = dict.fromkeys(ROUND_CHANGES, 0)
    matching_categories = dict.fromkeys(ROUND_CHANGES, 0)
    for item, row in _rows(after, start):
        population += 1
        for key in ROUND_CHANGES:
            total_categories[key] += row['round_change_counts'][key]
        if _matches(item, row, base, value['change'], numbers, selectors):
            if offset <= matching < offset + base['max_rows']:
                candidates.append(row)
            matching += 1
            for key in ROUND_CHANGES:
                matching_categories[key] += row['round_change_counts'][key]
    require(cursor is None or offset < matching, 'Incremental cursor outside matching population')
    count = sum(map(len, originals.values()))
    require(population == count * (timeline['snapshot_count'] - start),
            'Incremental item transition population differs')

    def body(rows):
        end = offset + len(rows)
        emitted = dict.fromkeys(ROUND_CHANGES, 0)
        for row in rows:
            for key in ROUND_CHANGES:
                emitted[key] += row['round_change_counts'][key]
        result = {
            'format': FORMAT, 'original_timeline_bundle_sha256': old_pin,
            'extended_timeline_bundle_sha256': new_pin,
            'original_timeline_report_sha256': old_report_pin,
            'extended_timeline_report_sha256': new_report_pin,
            'workbench_sha256': timeline['workbench_sha256'],
            'packet_plan_sha256': timeline['packet_plan_sha256'],
            'query_sha256': query_pin, 'query': value,
            'coverage': {
                'original_snapshot_count': start,
                'extended_snapshot_count': timeline['snapshot_count'],
                'appended_snapshot_count': timeline['snapshot_count'] - start,
                'selected_item_count': count,
                'total_rows_before_filters': population,
                'matching_rows': matching, 'excluded_by_filters': population - matching,
                'rows_before_page': offset, 'returned_rows': len(rows),
                'remaining_matching_rows': matching - end,
                'all_matching_rows_on_this_page': offset == 0 and end == matching,
                'all_item_round_change_counts': total_categories,
                'matching_item_round_change_counts': matching_categories,
                'returned_item_round_change_counts': emitted,
            },
            'rows': rows,
            'next_cursor': _cursor(old_pin, new_pin, query_pin, end) if end < matching else None,
            'exact_original_snapshot_prefix_preserved': True,
            'chronology_independently_verified': False,
            'historical_completeness_verified': False,
            'provider_delivery_verified': False, 'semantic_advice_verified': False,
            'external_distribution_authorized': False, 'execution_authorized': False,
            'resolved_original_action_count': 0,
            'interpretation': ('Only newly appended adjacent local declarations. Counts are item-round '
                               'observations, not distinct intake attempts. Removed or moved declarations '
                               'do not prove failed delivery, and unchanged observations remain explicit.'),
        }
        result[PIN] = evidence.digest(result)
        return result

    result = body([])
    require(len(evidence.canonical(result)) <= base['max_bytes'],
            'Incremental page metadata exceeds byte budget')
    for candidate in candidates:
        proposed = body([*result['rows'], candidate])
        if len(evidence.canonical(proposed)) > base['max_bytes']:
            break
        result = proposed
    require(result['rows'] or not candidates, 'Next complete incremental item row exceeds byte budget')
    return result
