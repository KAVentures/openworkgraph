"""Lossless row normalization for a private checkpoint evidence context.

The input rows must already have been validated by the evidence bundle
integrity checker. This dependency-free codec preserves every original
row field while factoring repeated population denominators and packet
lineage into explicit tables. It does not interpret measurements, infer
missing facts, or authenticate the source. It never uses compression
that would make the evidence unreadable to an external AI.
"""
import json
import re
from copy import deepcopy

MAX_ROWS = 3200
MAX_POPULATIONS = 128
MAX_PACKETS = 8
MAX_QUERIES = 8
MAX_CONTEXT_BYTES = 16 * 1024 * 1024
MAX_EXPANDED_BYTES = 32 * 1024 * 1024
MAX_MEASUREMENT_BYTES = 512 * 1024
MAX_PREDICATE_BYTES = 32 * 1024
MAX_COUNT = 128 * 1024 * 1024
MAX_REQUESTS = 512

POPULATION_COLUMNS = (
    'population_id', 'population_scope', 'population_kind',
    'population_retained_distinct_byte_count',
    'population_original_coordinate_space_bytes',
    'population_original_membership_group_count',
)
PACKET_COLUMNS = (
    'packet_ordinal', 'compact_packet_sha256', 'origin',
    'stage_ordinal', 'stage_request_ordinal',
)
MEASUREMENT_COLUMNS = (
    'target_scope_ordinal', 'population_id', 'query_ordinals',
    'measurement_mode', 'status', 'measurement',
    'supplying_packet_ordinals', 'remaining_request_ordinal',
)
PREDICATE_COLUMNS = (
    'query_ordinal', 'status', 'predicate', 'supplying_packet_ordinals',
)
ROW_FIELDS = (
    *POPULATION_COLUMNS, 'target_scope_ordinal', 'query_ordinals',
    'measurement_mode', 'status', 'measurement', 'supplying_packet_count',
    'supplying_packets', 'first_supplied_in_retained_order',
    'remaining_request_ordinal',
)
PREDICATE_FIELDS = (
    'query_ordinal', 'status', 'predicate', 'supplying_packet_count', 'supplying_packets',
)
TABLE_FIELDS = (
    'population_columns', 'populations', 'packet_columns', 'packets',
    'measurement_columns', 'measurements', 'predicate_columns', 'predicates',
)


def canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True,
                      separators=(',', ':'), allow_nan=False).encode('ascii')


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _exact(value, fields):
    _require(type(value) is dict and set(value) == set(fields),
             'Unexpected normalized evidence fields')


def _int(value, minimum, maximum):
    _require(type(value) is int and minimum <= value <= maximum,
             'Invalid bounded normalized evidence integer')
    return value


def _equal(left, right, message):
    _require(canonical(left) == canonical(right), message)


def _entries(value, maximum):
    _require(type(value) is list and len(value) <= maximum,
             'Invalid bounded normalized evidence table')
    return value


def _record(row, columns):
    _require(type(row) is list and len(row) == len(columns),
             'Unexpected normalized evidence row width')
    return dict(zip(columns, row))


def _values(row, columns):
    return [row[key] for key in columns]


def _add(table, key, values):
    if key in table:
        _equal(table[key], values, 'Conflicting repeated normalized evidence metadata')
    else:
        table[key] = values



def _population(row):
    identity = row['population_id']
    _require(type(identity) is str and 0 < len(identity) <= 64,
             'Invalid normalized population identity')
    scope, kind = row['population_scope'], row['population_kind']
    kinds = ('source', 'candidate', 'copied_candidate', 'marker_candidate')
    _require((scope == 'global' and kind in kinds and identity == 'global-'+kind)
             or (scope == 'artifact' and kind == 'source'
                 and re.fullmatch(r'source-[0-9]{3}', identity) is not None
                 and 1 <= int(identity[-3:]) <= 128)
             or (scope == 'candidate' and kind in kinds[1:]
                 and re.fullmatch(r'candidate-[0-9]{3}-'+kind, identity) is not None
                 and 1 <= int(identity.split('-')[1]) <= 64),
             'Invalid normalized population alias or coordinate kind')
    retained = row['population_retained_distinct_byte_count']
    coordinates = row['population_original_coordinate_space_bytes']
    groups = row['population_original_membership_group_count']
    if retained is None:
        _require(coordinates is None and groups is None,
                 'Unavailable population denominators must remain null')
    else:
        _int(retained, 0, MAX_COUNT)
        _int(groups, int(retained > 0), retained)
        if scope == 'global':
            _require(coordinates is None, 'Global coordinate size is unavailable')
        else:
            _int(coordinates, retained, MAX_COUNT)


def _packet(row):
    ordinal = _int(row['packet_ordinal'], 1, MAX_PACKETS)
    pin = row['compact_packet_sha256']
    _require(type(pin) is str and re.fullmatch(r'[0-9a-f]{64}', pin) is not None,
             'Invalid normalized packet digest')
    origin = row['origin']
    if origin == 'original':
        _require(row['stage_ordinal'] is None and row['stage_request_ordinal'] is None,
                 'Original packet cannot carry invented stage lineage')
    else:
        _require(origin in ('selected_stage', 'appended_stage'),
                 'Invalid normalized packet origin')
        _int(row['stage_ordinal'], 1, MAX_PACKETS-2)
        _int(row['stage_request_ordinal'], 1, MAX_REQUESTS)
    return ordinal


def _measurement(row, suppliers):
    mode = row['measurement_mode']
    _require(mode in ('counts', 'pairs', 'joint'), 'Invalid normalized measurement mode')
    scope = _entries(row['query_ordinals'], MAX_QUERIES)
    _require(bool(scope) and all(type(n) is int and 1 <= n <= MAX_QUERIES for n in scope)
             and scope == sorted(set(scope))
             and (mode != 'counts' or len(scope) == 1)
             and (mode != 'pairs' or len(scope) == 2),
             'Invalid normalized measurement query scope')
    status = row['status']
    value = row['measurement']
    if suppliers:
        _require(status == 'supplied' and type(value) is dict
                 and len(canonical(value)) <= MAX_MEASUREMENT_BYTES
                 and row['remaining_request_ordinal'] is None
                 and row['population_retained_distinct_byte_count'] is not None,
                 'Invalid normalized supplied measurement')
    else:
        _require(status in ('population_not_supplied', 'query_not_supplied_for_population',
                            'queries_not_jointly_supplied_for_population')
                 and value is None
                 and (status == 'population_not_supplied') is
                     (row['population_retained_distinct_byte_count'] is None)
                 and (mode != 'counts' or status != 'queries_not_jointly_supplied_for_population'),
                 'Invalid normalized unavailable measurement')
        _int(row['remaining_request_ordinal'], 1, MAX_REQUESTS)


def _predicate(row, suppliers):
    if suppliers:
        _require(row['status'] == 'supplied' and type(row['predicate']) is dict
                 and len(canonical(row['predicate'])) <= MAX_PREDICATE_BYTES
                 and type(row['predicate'].get('query_ordinal')) is int
                 and row['predicate']['query_ordinal'] == row['query_ordinal'],
                 'Invalid normalized supplied predicate')
    else:
        _require(row['status'] == 'unavailable' and row['predicate'] is None,
                 'Invalid normalized unavailable predicate')


def _charge(row, current):
    current += len(canonical(row))+1
    _require(current <= MAX_EXPANDED_BYTES,
             'Expanded evidence rows exceed byte budget')
    return current


def _supplier_ordinals(row, packets):
    suppliers = _entries(row['supplying_packets'], MAX_PACKETS)
    _int(row['supplying_packet_count'], len(suppliers), len(suppliers))
    ordinals = []
    for packet in suppliers:
        _exact(packet, PACKET_COLUMNS)
        ordinal = _packet(packet)
        _require(not ordinals or ordinal > ordinals[-1],
                 'Supplying packet ordinals must be distinct and increasing')
        _add(packets, ordinal, _values(packet, PACKET_COLUMNS))
        ordinals.append(ordinal)
    return ordinals


def pack(rows, predicate_rows=None):
    """Factor exactly the supplied verified rows, without dropping fields.

    None means the predicate catalog was not disclosed; an empty list
    means an explicitly included but empty predicate row population.
    """
    _entries(rows, MAX_ROWS)
    populations, packets = {}, {}
    measurements = []
    expanded_size = 64
    previous = 0
    for row in rows:
        _exact(row, ROW_FIELDS)
        ordinal = _int(row['target_scope_ordinal'], previous+1, 1000000)
        previous = ordinal
        identity = row['population_id']
        _population(row)
        _add(populations, identity, _values(row, POPULATION_COLUMNS))
        suppliers = _supplier_ordinals(row, packets)
        _measurement(row, suppliers)
        expanded_size = _charge(row, expanded_size)
        first = row['supplying_packets'][0] if suppliers else None
        _equal(row['first_supplied_in_retained_order'], first,
               'First supplier differs from exact retained order')
        measurements.append(deepcopy(_values(dict(row, supplying_packet_ordinals=suppliers),
                                             MEASUREMENT_COLUMNS)))
    predicates = None
    if predicate_rows is not None:
        _entries(predicate_rows, MAX_QUERIES)
        predicates = []
        previous = 0
        for row in predicate_rows:
            _exact(row, PREDICATE_FIELDS)
            ordinal = _int(row['query_ordinal'], previous+1, MAX_QUERIES)
            previous = ordinal
            suppliers = _supplier_ordinals(row, packets)
            _predicate(row, suppliers)
            expanded_size = _charge(row, expanded_size)
            predicates.append(deepcopy(_values(dict(row, supplying_packet_ordinals=suppliers),
                                               PREDICATE_COLUMNS)))
    _require(len(populations) <= MAX_POPULATIONS and len(packets) <= MAX_PACKETS,
             'Normalized evidence dictionary exceeds bounded population')
    result = {
        'population_columns': list(POPULATION_COLUMNS),
        'populations': list(populations.values()),
        'packet_columns': list(PACKET_COLUMNS),
        'packets': [packets[n] for n in sorted(packets)],
        'measurement_columns': list(MEASUREMENT_COLUMNS),
        'measurements': measurements,
        'predicate_columns': list(PREDICATE_COLUMNS),
        'predicates': predicates,
    }
    _require(len(canonical(result)) <= MAX_CONTEXT_BYTES,
             'Normalized evidence exceeds byte budget')
    return result


def _dictionary(rows, columns, key, maximum):
    result = {}
    for raw in _entries(rows, maximum):
        row = _record(raw, columns)
        identity = row[key]
        if key == 'packet_ordinal':
            _packet(row)
        else:
            _population(row)
        _require(identity not in result, 'Repeated normalized dictionary entry')
        result[identity] = row
    return result


def _suppliers(ordinals, packets):
    result = []
    previous = 0
    for ordinal in _entries(ordinals, MAX_PACKETS):
        _int(ordinal, previous+1, MAX_PACKETS)
        _require(ordinal in packets, 'Unresolved normalized packet reference')
        result.append(dict(packets[ordinal]))
        previous = ordinal
    return result


def expand(value):
    """Recover exactly the original measurement and optional predicate rows.

    Reject alternate encodings, unused dictionary entries, invalid
    references and unexpected fields. Numeric semantics and source
    correspondence are the caller's separate verification responsibility.
    """
    _exact(value, TABLE_FIELDS)
    _require(len(canonical(value)) <= MAX_CONTEXT_BYTES,
             'Normalized evidence exceeds byte budget')
    for field, columns in (
        ('population_columns', POPULATION_COLUMNS), ('packet_columns', PACKET_COLUMNS),
        ('measurement_columns', MEASUREMENT_COLUMNS), ('predicate_columns', PREDICATE_COLUMNS),
    ):
        _equal(value[field], list(columns), 'Unexpected normalized column schema')
    populations = _dictionary(value['populations'], POPULATION_COLUMNS,
                              'population_id', MAX_POPULATIONS)
    packets = _dictionary(value['packets'], PACKET_COLUMNS, 'packet_ordinal', MAX_PACKETS)
    rows = []
    expanded_size = 64
    for raw in _entries(value['measurements'], MAX_ROWS):
        row = _record(raw, MEASUREMENT_COLUMNS)
        identity = row['population_id']
        _require(type(identity) is str and identity in populations,
                 'Unresolved normalized population reference')
        suppliers = _suppliers(row.pop('supplying_packet_ordinals'), packets)
        expanded = {
            **populations[identity], **deepcopy(row),
            'supplying_packet_count': len(suppliers), 'supplying_packets': suppliers,
            'first_supplied_in_retained_order': suppliers[0] if suppliers else None,
        }
        expanded_size = _charge(expanded, expanded_size)
        rows.append(expanded)
    predicates = None
    if value['predicates'] is not None:
        predicates = []
        for raw in _entries(value['predicates'], MAX_QUERIES):
            row = _record(raw, PREDICATE_COLUMNS)
            suppliers = _suppliers(row.pop('supplying_packet_ordinals'), packets)
            expanded = dict(deepcopy(row), supplying_packet_count=len(suppliers),
                            supplying_packets=suppliers)
            expanded_size = _charge(expanded, expanded_size)
            predicates.append(expanded)
    _equal(pack(rows, predicates), value, 'Noncanonical or unused normalized evidence metadata')
    return rows, predicates
