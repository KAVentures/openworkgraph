"""Lossless row normalization for a private checkpoint evidence context.

The input rows must already have been validated by the evidence bundle
integrity checker. This dependency-free codec preserves every original
row field while factoring repeated population denominators and packet
lineage into explicit tables. It does not interpret measurements, infer
missing facts, or authenticate the source. It never uses compression
that would make the evidence unreadable to an external AI.
"""
import json

MAX_ROWS = 3200
MAX_POPULATIONS = 128
MAX_PACKETS = 8
MAX_QUERIES = 8
MAX_CONTEXT_BYTES = 16 * 1024 * 1024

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


def _supplier_ordinals(row, packets):
    suppliers = _entries(row['supplying_packets'], MAX_PACKETS)
    _int(row['supplying_packet_count'], len(suppliers), len(suppliers))
    ordinals = []
    for packet in suppliers:
        _exact(packet, PACKET_COLUMNS)
        ordinal = _int(packet['packet_ordinal'], 1, MAX_PACKETS)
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
    previous = 0
    for row in rows:
        _exact(row, ROW_FIELDS)
        ordinal = _int(row['target_scope_ordinal'], previous+1, 1000000)
        previous = ordinal
        identity = row['population_id']
        _require(type(identity) is str and 0 < len(identity) <= 64,
                 'Invalid normalized population identity')
        _add(populations, identity, _values(row, POPULATION_COLUMNS))
        suppliers = _supplier_ordinals(row, packets)
        first = row['supplying_packets'][0] if suppliers else None
        _equal(row['first_supplied_in_retained_order'], first,
               'First supplier differs from exact retained order')
        measurements.append(_values(dict(row, supplying_packet_ordinals=suppliers),
                                    MEASUREMENT_COLUMNS))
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
            predicates.append(_values(dict(row, supplying_packet_ordinals=suppliers),
                                      PREDICATE_COLUMNS))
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
            _int(identity, 1, MAX_PACKETS)
        else:
            _require(type(identity) is str and 0 < len(identity) <= 64,
                     'Invalid normalized population identity')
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
    for raw in _entries(value['measurements'], MAX_ROWS):
        row = _record(raw, MEASUREMENT_COLUMNS)
        identity = row['population_id']
        _require(type(identity) is str and identity in populations,
                 'Unresolved normalized population reference')
        suppliers = _suppliers(row.pop('supplying_packet_ordinals'), packets)
        rows.append({
            **populations[identity], **row,
            'supplying_packet_count': len(suppliers), 'supplying_packets': suppliers,
            'first_supplied_in_retained_order': suppliers[0] if suppliers else None,
        })
    predicates = None
    if value['predicates'] is not None:
        predicates = []
        for raw in _entries(value['predicates'], MAX_QUERIES):
            row = _record(raw, PREDICATE_COLUMNS)
            suppliers = _suppliers(row.pop('supplying_packet_ordinals'), packets)
            predicates.append(dict(row, supplying_packet_count=len(suppliers),
                                   supplying_packets=suppliers))
    _equal(pack(rows, predicates), value, 'Noncanonical or unused normalized evidence metadata')
    return rows, predicates
