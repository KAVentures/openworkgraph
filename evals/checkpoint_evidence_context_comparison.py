"""Compare exact disclosed rows of two verified normalized evidence contexts.

Only identical target contracts and asserted original full-query identities
can be compared. A forward append requires an exact packet roster prefix.
Neither relation authenticates checkpoint history or source truth. Omitted
rows never establish deletion, revocation, unavailability or completion.
"""
from hashlib import sha256

from . import checkpoint_evidence_context as codec
from . import checkpoint_evidence_references as refs

RELATIONS = ('same_checkpoint', 'appended_packet_prefix')
FILTERS = ('all', 'common', 'changed_common', 'left_only', 'right_only')
STATES = ('common_exact', 'common_metadata_changed', 'common_newly_supplied',
          'left_only_disclosed', 'right_only_disclosed')
MAX_ROWS = 100
MAX_BYTES = 512 * 1024
COLUMNS = ('ordinal', 'comparison_state', 'left_status', 'right_status',
           'left_row_sha256', 'right_row_sha256')
STATUS_RANK = {
    'population_not_supplied': 0,
    'query_not_supplied_for_population': 1,
    'queries_not_jointly_supplied_for_population': 2,
    'supplied': 3,
    'unavailable': 0,
}
IDENTITIES = ('full_query_sha256', 'target', 'target_population_count',
              'target_query_count', 'target_measurement_scope_count')
CHECKPOINT_IDENTITIES = (
    'checkpoint_sha256', 'checkpoint_structural_verification_sha256',
    'final_coverage_sha256', 'final_gap_requests_sha256',
    'final_packet_sha256s', 'remaining_packet_capacity',
    'target_supplied_measurement_scope_count', 'target_unavailable_measurement_scope_count',
)
POPULATION_FIELDS = (
    'population_retained_distinct_byte_count', 'population_original_coordinate_space_bytes',
    'population_original_membership_group_count',
)
SCOPE_FIELDS = ('target_scope_ordinal', 'population_id', 'population_scope',
                'population_kind', 'query_ordinals', 'measurement_mode')


def _equal(left, right):
    return codec.canonical(left) == codec.canonical(right)


def _require(condition, message):
    refs._require(condition, message)


def _compatibility(left, right, relation):
    _require(relation in RELATIONS, 'Explicit normalized context comparison relation required')
    _require(all(_equal(left[key], right[key]) for key in IDENTITIES),
             'Contexts must bind the same original full query and exact target contract')
    old, new = left['final_packet_sha256s'], right['final_packet_sha256s']
    for pins in (old, new):
        _require(type(pins) is list and 4 <= len(pins) <= codec.MAX_PACKETS
                 and all(refs._pin(pin) for pin in pins) and len(pins) == len(set(pins)),
                 'Exact distinct asserted checkpoint packet roster required')
    if relation == 'same_checkpoint':
        _require(all(_equal(left[key], right[key]) for key in CHECKPOINT_IDENTITIES),
                 'Same-checkpoint contexts must agree on every checkpoint identity and denominator')
    else:
        _require(left['checkpoint_sha256'] != right['checkpoint_sha256']
                 and len(new) > len(old) and new[:len(old)] == old,
                 'Forward append requires distinct checkpoints and exact ordered packet prefix')
        _require(right['target_supplied_measurement_scope_count'] >= left['target_supplied_measurement_scope_count']
                 and right['target_unavailable_measurement_scope_count'] <= left['target_unavailable_measurement_scope_count'],
                 'Asserted supplied target availability cannot regress under packet append')
    if left['predicate_catalog_included'] and right['predicate_catalog_included']:
        a, b = left['catalog_scope'], right['catalog_scope']
        for field in ('original_query_count', 'supplied_selection_snapshot_ordinals',
                      'missing_selection_snapshot_ordinals', 'target_predicate_definition_count'):
            _require(_equal(a[field], b[field]), 'Common original predicate catalog scope differs')
        if relation == 'same_checkpoint':
            _require(_equal(a, b) and left['predicate_catalog_sha256'] == right['predicate_catalog_sha256'],
                     'Same-checkpoint predicate catalogs must agree')
        else:
            _require(b['supplied_target_predicate_definition_count'] >=
                     a['supplied_target_predicate_definition_count'],
                     'Asserted supplied predicate availability cannot regress under packet append')
    return len(old), len(new)


def _row_digest(row):
    return sha256(codec.canonical(row)).hexdigest() if row is not None else None


def _supplier_prefix(left, right, old_packet_count):
    before, after = left['supplying_packets'], right['supplying_packets']
    _require(len(after) >= len(before) and _equal(before, after[:len(before)]),
             'Common retained supplier provenance cannot change under packet append')
    _require(all(packet['packet_ordinal'] > old_packet_count for packet in after[len(before):]),
             'New supplier must belong to appended packet suffix')


def _common(kind, left, right, relation, old_packet_count):
    if relation == 'same_checkpoint':
        _require(_equal(left, right), 'Common row differs within the same asserted checkpoint')
        return 'common_exact'
    old_status, new_status = left['status'], right['status']
    _require(old_status in STATUS_RANK and new_status in STATUS_RANK
             and STATUS_RANK[old_status] <= STATUS_RANK[new_status],
             'Common row availability cannot regress under packet append')
    if kind == 'measurement':
        _require(all(_equal(left[field], right[field]) for field in SCOPE_FIELDS),
                 'Common measurement scope identity differs')
        if old_status != 'population_not_supplied':
            _require(all(_equal(left[field], right[field]) for field in POPULATION_FIELDS),
                     'Previously supplied population denominator cannot change under packet append')
        field = 'measurement'
    else:
        _require(left['query_ordinal'] == right['query_ordinal'], 'Common predicate identity differs')
        field = 'predicate'
    _supplier_prefix(left, right, old_packet_count)
    if old_status == 'supplied':
        _require(new_status == 'supplied' and _equal(left[field], right[field]),
                 'Previously supplied exact observation cannot change under packet append')
    if _equal(left, right):
        return 'common_exact'
    if old_status != 'supplied' and new_status == 'supplied':
        return 'common_newly_supplied'
    return 'common_metadata_changed'


def _index(rows, predicates, context, kind):
    target = context['target']['target_query_ordinals']
    count = context['target_measurement_scope_count']
    refs.selection([('measurement', 1, None)], count, target)
    if kind == 'measurement':
        return refs._index(rows, 'target_scope_ordinal', range(1, count+1)), count
    _require((predicates is not None) is context['predicate_catalog_included'],
             'Exact predicate catalog disclosure state required')
    if predicates is None:
        return {}, len(target)
    result = refs._index(predicates, 'query_ordinal', target)
    _require(set(result) == set(target), 'Included catalog must cover exact target predicates')
    return result, len(target)



def _known_packet_metadata(rows, known):
    for row in rows.values():
        for packet in row['supplying_packets']:
            ordinal = packet['packet_ordinal']
            _require(ordinal not in known or _equal(known[ordinal], packet),
                     'Common asserted packet provenance differs across disclosed rows')
            known[ordinal] = packet


def _population_denominators(rows):
    result = {}
    for row in rows.values():
        identity = row['population_id']
        value = [row[field] for field in POPULATION_FIELDS]
        _require(identity not in result or _equal(result[identity], value),
                 'Conflicting population denominator within one disclosure')
        result[identity] = value
    return result


def _combined(kind, before, after, left, right, relation, counts):
    """Check necessary cross-disclosure consistency, including disjoint rows."""
    known = {}
    _known_packet_metadata(before, known)
    _known_packet_metadata(after, known)
    if kind == 'measurement':
        a, b = _population_denominators(before), _population_denominators(after)
        for identity in a.keys() & b.keys():
            if relation == 'same_checkpoint' or a[identity][0] is not None:
                _require(_equal(a[identity], b[identity]),
                         'Common population denominators differ across disclosed rows')
        old_supplied = left['target_supplied_measurement_scope_count']
        new_supplied = right['target_supplied_measurement_scope_count']
        old_unavailable = left['target_unavailable_measurement_scope_count']
        new_unavailable = right['target_unavailable_measurement_scope_count']
    else:
        if not (left['predicate_catalog_included'] and right['predicate_catalog_included']):
            return
        a, b = left['catalog_scope'], right['catalog_scope']
        old_supplied = a['supplied_target_predicate_definition_count']
        new_supplied = b['supplied_target_predicate_definition_count']
        old_unavailable = a['unavailable_target_predicate_definition_count']
        new_unavailable = b['unavailable_target_predicate_definition_count']
    supplied_before = {n for n, row in before.items() if row['status'] == 'supplied'}
    supplied_after = {n for n, row in after.items() if row['status'] == 'supplied'}
    missing_before = set(before)-supplied_before
    missing_after = set(after)-supplied_after
    # Under a same checkpoint or a forward append, a previously
    # supplied scope remains supplied and a later unavailable scope
    # was also unavailable before. The disclosed union must fit both
    # denominators even when either side omitted some rows.
    _require(len(supplied_before | supplied_after) <= new_supplied
             and len(missing_before | missing_after) <= old_unavailable
             and counts['common_newly_supplied'] <= new_supplied-old_supplied,
             'Combined disclosed rows exceed compatible target availability denominators')
    if relation == 'same_checkpoint':
        _require(old_supplied == new_supplied and old_unavailable == new_unavailable,
                 'Same checkpoint availability denominators differ')


def _selected(state, filter_name):
    if filter_name == 'all':
        return True
    if filter_name == 'common':
        return state.startswith('common_')
    if filter_name == 'changed_common':
        return state in ('common_metadata_changed', 'common_newly_supplied')
    return state == filter_name+'_disclosed'


def project(left, left_rows, left_predicates, right, right_rows, right_predicates,
            relation, kind, filter_name, offset, limit, maximum=MAX_BYTES):
    """Compare every common disclosed row before returning a bounded page.

    The caller must independently verify each context and its retained
    integrity receipt. This function checks necessary compatibility and
    common-row consistency only; it does not prove a real append occurred.
    """
    refs._integer(maximum, 1, MAX_BYTES)
    refs._integer(limit, 1, MAX_ROWS)
    _require(kind in refs.KINDS and filter_name in FILTERS,
             'Explicit comparison reference kind and filter required')
    old_count, new_count = _compatibility(left, right, relation)
    before, total = _index(left_rows, left_predicates, left, kind)
    after, right_total = _index(right_rows, right_predicates, right, kind)
    _require(total == right_total, 'Exact target reference denominator differs')
    counts = dict.fromkeys(STATES, 0)
    filtered = []
    for ordinal in sorted(set(before) | set(after)):
        a, b = before.get(ordinal), after.get(ordinal)
        state = ('right_only_disclosed' if a is None else 'left_only_disclosed' if b is None
                 else _common(kind, a, b, relation, old_count))
        counts[state] += 1
        if _selected(state, filter_name):
            filtered.append((ordinal, state, a, b))
    _combined(kind, before, after, left, right, relation, counts)
    refs._integer(offset, 0, len(filtered))
    end = min(offset+limit, len(filtered))
    result = {
        'relation': relation, 'reference_kind': kind, 'comparison_filter': filter_name,
        'target_reference_count': total,
        'left_retained_reference_count': len(before), 'right_retained_reference_count': len(after),
        'left_predicate_catalog_included': left['predicate_catalog_included'],
        'right_predicate_catalog_included': right['predicate_catalog_included'],
        'left_packet_count': old_count, 'right_packet_count': new_count,
        'comparison_state_counts': counts,
        'not_disclosed_in_either_context_count': total-len(set(before) | set(after)),
        'filtered_reference_count': len(filtered),
        'offset': offset, 'limit': limit, 'returned_reference_count': end-offset,
        'next_offset': end if end < len(filtered) else None,
        'columns': list(COLUMNS),
        'references': [[ordinal, state, a['status'] if a is not None else None,
                        b['status'] if b is not None else None, _row_digest(a), _row_digest(b)]
                       for ordinal, state, a, b in filtered[offset:end]],
    }
    _require(len(codec.canonical(result)) <= maximum, 'Exact context comparison page exceeds byte budget')
    return result
