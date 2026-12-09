"""Bounded item-level evidence over a verified advisory workbench timeline.

Pure projection only. The caller must independently verify original custody.
Packet-level agreement can conceal individual exceptions; this projection
keeps original item references, explicit missingness and categorical advice
counts without exporting response prose, member identities or private paths.
"""
from collections import Counter

from . import task_context_pilot_delivery_advisory_evidence_projection as evidence

FORMAT = 'openworkgraph.delivery-advisory-item-page.v1'
QUERY = 'openworkgraph.delivery-advisory-item-query.v1'
CURSOR = 'openworkgraph.delivery-advisory-item-cursor.v1'
PIN = 'advisory_item_page_sha256'
KINDS = ('original_item', 'snapshot_item', 'round_item')
FLAGS = ('present_in_current_review', 'reappeared_after_absence',
         'retained_original_failure_present', 'retained_adverse_feedback_present',
         'retained_blocked_feedback_present', 'retained_withdrawal_present',
         'retained_date_reversal_present')
STATES = ('no_returned_advice', 'single_return_only', 'returned_advice_disagrees',
          'returned_advice_agrees_incomplete_population', 'all_declared_returns_agree')
FILTERS = ('all', 'not_declared', *STATES)
MAX_ITEMS = 100
MAX_ROUNDS = 8
MAX_SELECTORS = 100
MAX_ORIGINAL_ACTIONS = 48000
QUERY_KEYS = ('format', 'kind', 'packet_numbers', 'item_selectors',
              'required_flags', 'flag_match', 'comparison_state',
              'first_snapshot', 'last_snapshot', 'max_rows', 'max_bytes')
CURSOR_KEYS = ('format', 'timeline_sha256', 'query_sha256', 'offset')
require = evidence._require
integer = evidence._integer
pin = evidence._pin


def query(kind, *, packet_numbers=(), item_selectors=(), required_flags=(),
          flag_match='all', comparison_state='all', first_snapshot=None,
          last_snapshot=None, max_rows=20, max_bytes=16384):
    """Make an explicit query. An item selector is the exact (packet, item) pair."""
    require(isinstance(packet_numbers, (list, tuple))
            and isinstance(item_selectors, (list, tuple))
            and isinstance(required_flags, (list, tuple)),
            'Explicit packet, item and flag selections required')
    require(all(isinstance(pair, (list, tuple)) for pair in item_selectors),
            'Each item selector must be a packet and item pair')
    result = {
        'format': QUERY, 'kind': kind, 'packet_numbers': list(packet_numbers),
        'item_selectors': [list(pair) for pair in item_selectors],
        'required_flags': list(required_flags), 'flag_match': flag_match,
        'comparison_state': comparison_state,
        'first_snapshot': first_snapshot, 'last_snapshot': last_snapshot,
        'max_rows': max_rows, 'max_bytes': max_bytes,
    }
    validate(result)
    return result


def validate(value):
    evidence._exact(value, QUERY_KEYS, 'Unexpected item evidence query fields')
    require(value['format'] == QUERY and value['kind'] in KINDS,
            'Explicit item query kind required')
    numbers = value['packet_numbers']
    require(isinstance(numbers, list) and len(numbers) <= evidence.MAX_PACKETS
            and all(integer(n, 1, evidence.MAX_PACKETS) for n in numbers)
            and len(set(numbers)) == len(numbers), 'Distinct valid packet numbers required')
    selectors = value['item_selectors']
    require(isinstance(selectors, list) and len(selectors) <= MAX_SELECTORS
            and all(isinstance(pair, list) and len(pair) == 2
                    and integer(pair[0], 1, evidence.MAX_PACKETS)
                    and integer(pair[1], 1, MAX_ITEMS) for pair in selectors)
            and len({tuple(pair) for pair in selectors}) == len(selectors),
            'Distinct explicit packet and item pairs required')
    require(not numbers or all(pair[0] in numbers for pair in selectors),
            'Item selectors must fall within the requested packet filter')
    flags = value['required_flags']
    require(isinstance(flags, list) and all(f in FLAGS for f in flags)
            and len(set(flags)) == len(flags)
            and value['flag_match'] in ('all', 'any'),
            'Unexpected original item flag filter')
    state = value['comparison_state']
    require(state in FILTERS, 'Unexpected comparison state filter')
    first, last = value['first_snapshot'], value['last_snapshot']
    require(all(x is None or integer(x, 1, evidence.MAX_SNAPSHOTS)
                for x in (first, last))
            and (first is None or last is None or first <= last),
            'Invalid original snapshot window')
    if value['kind'] == 'original_item':
        require(state == 'all' and first is None and last is None,
                'Original items have no intake snapshot or comparison state')
    if value['kind'] == 'round_item':
        require(state != 'not_declared',
                'Missing retained rounds are visible in snapshot-item queries')
    require(integer(value['max_rows'], 1, evidence.MAX_ROWS)
            and integer(value['max_bytes'], evidence.MIN_BYTES, evidence.MAX_BYTES),
            'Item page budget outside supported limits')
    return value


def _original(packet, item, mapping):
    require(item['item'] == mapping['item'] and integer(item['item'], 1, MAX_ITEMS)
            and integer(mapping['original_ordinal'], 1, MAX_ORIGINAL_ACTIONS)
            and pin(mapping['exact_action_payload_sha256']),
            'Original item custody correspondence differs')
    flags = item['flags']
    evidence._exact(flags, FLAGS, 'Unexpected original item flags')
    require(all(type(flag) is bool for flag in flags.values()),
            'Original item flags must be booleans')
    require(isinstance(item['allowed_review_steps'], list)
            and bool(item['allowed_review_steps'])
            and len(set(item['allowed_review_steps'])) == len(item['allowed_review_steps']),
            'Original item review step population differs')
    observations = []
    for obs in item['observations']:
        require(type(obs['present']) is bool, 'Invalid original presence observation')
        observations.append({key: obs[key] for key in
                             ('transition', 'present', 'assignment_status', 'feedback_state')})
    require(2 <= len(observations) <= evidence.MAX_SNAPSHOTS,
            'Original item observation population differs')
    return {
        'packet_number': packet['packet_number'],
        'item_number': item['item'],
        'packet_bytes_sha256': packet['packet_sha256'],
        'packet_custody_sha256': packet['custody_sha256'],
        'original_action_ordinal': mapping['original_ordinal'],
        'original_action_payload_sha256': mapping['exact_action_payload_sha256'],
        'source': item['source'], 'action_type': item['action_type'],
        'continuity_state': item['continuity_state'],
        'flags': {key: flags[key] for key in FLAGS},
        'original_observations': observations,
        'allowed_review_steps': list(item['allowed_review_steps']),
    }


def original_packet(header, packet, custody):
    """Reduce original independently verified packet/custody to categorical items."""
    require(pin(header['packet_sha256']) and pin(header['custody_sha256'])
            and custody['packet_sha256'] == header['packet_sha256']
            and custody['advisory_custody_sha256'] == header['custody_sha256'],
            'Original packet or custody digest differs')
    items, mapping = packet['items'], custody['mapping']
    require(integer(header['packet_number'], 1, evidence.MAX_PACKETS)
            and len(items) == len(mapping) == header['item_count']
            and 1 <= len(items) <= MAX_ITEMS
            and custody['selected_action_count'] == len(items),
            'Original packet item population differs')
    require([i['item'] for i in items] == list(range(1, len(items) + 1)),
            'Original item order differs')
    rows = [_original(header, item, link) for item, link in zip(items, mapping)]
    require(len({row['original_action_ordinal'] for row in rows}) == len(rows),
            'Duplicate original action in packet')
    return rows


def _comparison_item(original, row, member_counts):
    require(original['item_number'] == row['item']
            and all(original[key] == row[key] for key in
                    ('source', 'action_type', 'continuity_state', 'flags', 'allowed_review_steps')),
            'Comparison item differs from original packet')
    returned = member_counts['returned']
    declared = sum(member_counts.values())
    require(row['returned_count'] == returned and row['declared_count'] == declared
            and row['missing_or_failed_count'] == declared - returned,
            'Comparison item member population differs')
    counts = row['categorical_advice_counts']
    keys = [('insufficient_context', None)] + [
        ('suggest_review_step', step) for step in original['allowed_review_steps']]
    require(isinstance(counts, list) and len(counts) == len(keys),
            'Comparison advice category population differs')
    values = []
    for (state, step), count in zip(keys, counts):
        require(count['state'] == state and count['suggested_step'] == step
                and type(count['count']) is int and count['count'] >= 0,
                'Comparison advice category differs')
        values.append({'state': state, 'suggested_step': step, 'count': count['count']})
    require(sum(c['count'] for c in values) == returned, 'Comparison counts do not reconcile')
    distinct = sum(c['count'] > 0 for c in values)
    expected = (STATES[0] if returned == 0 else STATES[1] if returned == 1
                else STATES[2] if distinct > 1 else STATES[3] if returned < declared
                else STATES[4])
    require(row['comparison_state'] == expected, 'Original categorical comparison state differs')
    order = row['declared_review_order_range']
    require((order is None and returned == 0)
            or (returned > 0 and isinstance(order, list) and len(order) == 2
                and all(integer(n, 1, MAX_ITEMS) for n in order) and order[0] <= order[1]),
            'Original declared review order range differs')
    return {
        'comparison_state': expected, 'declared_member_count': declared,
        'returned_count': returned, 'missing_or_failed_count': declared - returned,
        'categorical_advice_counts': values,
        'declared_review_order_range': order,
    }


def comparison_round(original, report, intake_pin, comparison_pin):
    """Normalize exact comparison items, omitting all untrusted advice text."""
    require(bool(original) and pin(intake_pin) and pin(comparison_pin)
            and report['packet_sha256'] == original[0]['packet_bytes_sha256']
            and pin(report['advisory_comparison_sha256']),
            'Original comparison custody differs')
    counts = evidence._counts(report['member_state_counts'])
    require(counts is not None and 2 <= sum(counts.values()) <= 8
            and report['declared_member_count'] == sum(counts.values()),
            'Original comparison member population differs')
    require(len(original) == report['selected_item_count'] == len(report['items']),
            'Original comparison item population differs')
    items = [_comparison_item(item, row, counts)
             for item, row in zip(original, report['items'])]
    actual = dict.fromkeys(STATES, 0)
    actual.update(Counter(row['comparison_state'] for row in items))
    require(actual == report['comparison_state_counts'],
            'Comparison categorical population differs')
    return {
        'packet_number': original[0]['packet_number'],
        'intake_bundle_sha256': intake_pin, 'comparison_bundle_sha256': comparison_pin,
        'comparison_report_sha256': report['advisory_comparison_sha256'],
        'member_state_counts': counts, 'items': items,
    }


def _corpus(timeline, reports, originals, rounds):
    require(integer(timeline['snapshot_count'], 2, evidence.MAX_SNAPSHOTS)
            and len(reports) == timeline['snapshot_count']
            and integer(timeline['packet_count'], 1, evidence.MAX_PACKETS),
            'Original timeline population differs')
    headers = timeline['packets']
    require([p['packet_number'] for p in headers] == list(range(1, timeline['packet_count'] + 1)),
            'Original packet scope differs')
    selected = {p['packet_number']: p for p in headers if p['workbench_selected']}
    require(set(originals) == set(selected)
            and len(selected) == timeline['selected_packet_count'],
            'Original selected packet population differs')
    ordinals = set()
    for number, items in originals.items():
        require(len(items) == selected[number]['item_count']
                and [item['item_number'] for item in items] == list(range(1, len(items) + 1))
                and all(item['packet_number'] == number for item in items),
                'Original selected item population differs')
        for item in items:
            ordinal = item['original_action_ordinal']
            require(ordinal not in ordinals and ordinal <= timeline['original_action_count'],
                    'Original action appears in more than one selected packet')
            ordinals.add(ordinal)
    observed = set()
    for index, report in enumerate(reports):
        require(report['advisory_workbench_status_sha256']
                == timeline['snapshots'][index]['status_report_sha256']
                and report['workbench_sha256'] == timeline['workbench_sha256']
                and report['packet_plan_sha256'] == timeline['packet_plan_sha256']
                and len(report['packets']) == len(headers),
                'Original status report correspondence differs')
        for header, packet in zip(headers, report['packets']):
            require(all(header[k] == packet[k] for k in
                        ('packet_number', 'item_count', 'workbench_selected')),
                    'Original status packet correspondence differs')
            retained = packet['retained_rounds']
            if not header['workbench_selected']:
                require(not retained and packet['retained_intake_round_count'] is None,
                        'Unselected packet has declared intake')
                continue
            require(len(retained) == packet['retained_intake_round_count']
                    and len(retained) <= MAX_ROUNDS, 'Original retained round population differs')
            for n, row in enumerate(retained, 1):
                key = row['intake_bundle_sha256']
                require(row['round_number'] == n and key in rounds,
                        'Original retained round is absent from comparison custody')
                comp = rounds[key]
                require(comp['packet_number'] == packet['packet_number']
                        and comp['intake_bundle_sha256'] == key
                        and comp['comparison_bundle_sha256'] == row['comparison_bundle_sha256']
                        and comp['member_state_counts'] == row['member_state_counts']
                        and len(comp['items']) == header['item_count'],
                        'Retained comparison correspondence differs')
                observed.add(key)
            latest = retained[-1]['member_state_counts'] if retained else None
            require(packet['latest_declared_member_state_counts'] == latest,
                    'Original latest retained round observation differs')
    require(observed == set(rounds), 'Unexpected retained comparison population')
    require(len(ordinals) <= timeline['original_action_count'], 'Selected action population differs')
    return selected, len(ordinals)


def _scope(value, timeline, originals):
    numbers = set(value['packet_numbers'])
    selectors = {tuple(pair) for pair in value['item_selectors']}
    require(numbers <= set(originals), 'Requested packet not selected in original workbench')
    require(all(p in originals and 1 <= i <= len(originals[p]) for p, i in selectors),
            'Requested item not in original selected packet')
    first = value['first_snapshot'] or 1
    last = value['last_snapshot'] or timeline['snapshot_count']
    require(first <= last <= timeline['snapshot_count'], 'Requested snapshot outside verified timeline')
    return numbers, selectors, first, last


def _snapshot_ref(timeline, ordinal):
    header = timeline['snapshots'][ordinal - 1]
    require(header['snapshot_number'] == ordinal and pin(header['status_bundle_sha256'])
            and pin(header['status_report_sha256']), 'Original snapshot reference differs')
    return {
        'snapshot_number': ordinal,
        'status_bundle_sha256': header['status_bundle_sha256'],
        'status_report_sha256': header['status_report_sha256'],
    }


def _comparison_ref(original, retained, round_data):
    if retained is None:
        return {
            'round_number': None, 'intake_bundle_sha256': None,
            'comparison_bundle_sha256': None, 'comparison_report_sha256': None,
            'declared_member_state_counts': None, 'comparison': None,
        }
    return {
        'round_number': retained['round_number'],
        'intake_bundle_sha256': retained['intake_bundle_sha256'],
        'comparison_bundle_sha256': retained['comparison_bundle_sha256'],
        'comparison_report_sha256': round_data['comparison_report_sha256'],
        'declared_member_state_counts': round_data['member_state_counts'],
        'comparison': round_data['items'][original['item_number'] - 1],
    }


def _identity(original):
    return {key: original[key] for key in (
        'packet_number', 'item_number', 'packet_bytes_sha256', 'packet_custody_sha256',
        'original_action_ordinal', 'original_action_payload_sha256')}


def _rows(kind, timeline, reports, originals, rounds):
    if kind == 'original_item':
        for number in sorted(originals):
            for item in originals[number]:
                yield item, item
        return
    for ordinal, report in enumerate(reports, 1):
        header = _snapshot_ref(timeline, ordinal)
        for packet in report['packets']:
            number = packet['packet_number']
            if number not in originals:
                continue
            retained = packet['retained_rounds']
            selected_rounds = (([retained[-1]] if retained else [None])
                               if kind == 'snapshot_item' else retained)
            for round_row in selected_rounds:
                comp = rounds[round_row['intake_bundle_sha256']] if round_row is not None else None
                for item in originals[number]:
                    row = {
                        **header, **_identity(item),
                        'original_flags': item['flags'],
                        'portfolio_state': packet['portfolio_state'],
                        'retained_round_count': len(retained),
                        **_comparison_ref(item, round_row, comp),
                    }
                    yield item, row


def _matches(original, row, value, numbers, selectors, first, last):
    if numbers and original['packet_number'] not in numbers:
        return False
    if selectors and (original['packet_number'], original['item_number']) not in selectors:
        return False
    flags = value['required_flags']
    if flags:
        checked = [original['flags'][flag] for flag in flags]
        if not (all(checked) if value['flag_match'] == 'all' else any(checked)):
            return False
    if value['kind'] != 'original_item':
        if not first <= row['snapshot_number'] <= last:
            return False
        state = ('not_declared' if row['comparison'] is None
                 else row['comparison']['comparison_state'])
        if value['comparison_state'] not in ('all', state):
            return False
    return True


def _cursor(timeline_pin, query_pin, offset):
    return {'format': CURSOR, 'timeline_sha256': timeline_pin,
            'query_sha256': query_pin, 'offset': offset}


def _offset(cursor, timeline_pin, query_pin):
    if cursor is None:
        return 0
    evidence._exact(cursor, CURSOR_KEYS, 'Unexpected item cursor fields')
    require(cursor['format'] == CURSOR and cursor['timeline_sha256'] == timeline_pin
            and cursor['query_sha256'] == query_pin
            and type(cursor['offset']) is int and cursor['offset'] > 0,
            'Cursor does not refer to this exact verified item query')
    return cursor['offset']


def page(timeline, reports, originals, rounds, timeline_pin, report_pin, value, cursor=None):
    """Bound memory to the requested row window; count the entire declared population."""
    validate(value)
    require(pin(timeline_pin) and pin(report_pin), 'Independent verified timeline pins required')
    selected, selected_count = _corpus(timeline, reports, originals, rounds)
    numbers, selectors, first, last = _scope(value, timeline, originals)
    query_pin = evidence.digest(value)
    offset = _offset(cursor, timeline_pin, query_pin)
    population = matching = 0
    candidates = []
    for original, row in _rows(value['kind'], timeline, reports, originals, rounds):
        population += 1
        if _matches(original, row, value, numbers, selectors, first, last):
            if offset <= matching < offset + value['max_rows']:
                candidates.append(row)
            matching += 1
    require(cursor is None or offset < matching, 'Item cursor outside matching population')
    planned = sum(row['item_count'] for row in timeline['packets'])
    total = timeline['original_action_count']
    require(0 <= selected_count <= planned <= total, 'Original action scope does not reconcile')

    def body(rows):
        end = offset + len(rows)
        result = {
            'format': FORMAT, 'timeline_bundle_sha256': timeline_pin,
            'timeline_report_sha256': report_pin,
            'workbench_sha256': timeline['workbench_sha256'],
            'packet_plan_sha256': timeline['packet_plan_sha256'],
            'query_sha256': query_pin, 'query': value,
            'effective_snapshot_range': None if value['kind'] == 'original_item' else [first, last],
            'coverage': {
                'original_action_count': total,
                'planned_action_count': planned,
                'selected_workbench_action_count': selected_count,
                'outside_workbench_planned_action_count': planned - selected_count,
                'outside_plan_action_count': total - planned,
                'verified_snapshot_count': timeline['snapshot_count'],
                'distinct_retained_intake_pin_count': len(rounds),
                'total_rows_before_filters': population,
                'matching_rows': matching, 'excluded_by_filters': population - matching,
                'rows_before_page': offset, 'returned_rows': len(rows),
                'remaining_matching_rows': matching - end,
                'all_matching_rows_on_this_page': offset == 0 and end == matching,
            },
            'rows': rows,
            'next_cursor': _cursor(timeline_pin, query_pin, end) if end < matching else None,
            'historical_completeness_verified': False,
            'representative_selection_verified': False,
            'provider_delivery_verified': False, 'semantic_advice_verified': False,
            'external_distribution_authorized': False, 'execution_authorized': False,
            'resolved_original_action_count': 0,
            'interpretation': ('Categorical original items and explicitly retained advice observations. '
                               'Missing intake is not failed delivery; agreement is not truth. '
                               'Repeated round observations are not distinct provider attempts.'),
        }
        result[PIN] = evidence.digest(result)
        return result

    result = body([])
    require(len(evidence.canonical(result)) <= value['max_bytes'],
            'Item page metadata exceeds byte budget')
    for candidate in candidates:
        proposed = body([*result['rows'], candidate])
        if len(evidence.canonical(proposed)) > value['max_bytes']:
            break
        result = proposed
    require(result['rows'] or not candidates, 'Next complete item row exceeds byte budget')
    return result
