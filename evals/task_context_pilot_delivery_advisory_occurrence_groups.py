"""Group exact categorical item observations without erasing occurrences.

This pure helper accepts already verified, normalized item rows for one
original item. It does not read artifacts, validate provider identity or
establish that a declared round corresponds to a real provider attempt.
"""
from copy import deepcopy

IDENTITY_FIELDS = (
    'packet_number', 'item_number', 'packet_bytes_sha256', 'packet_custody_sha256',
    'original_action_ordinal', 'original_action_payload_sha256', 'original_flags',
)
GROUP_FIELDS = (
    'intake_bundle_sha256', 'comparison_bundle_sha256', 'comparison_report_sha256',
    'declared_member_state_counts', 'comparison',
)
OCCURRENCE_FIELDS = (
    'snapshot_number', 'status_bundle_sha256', 'status_report_sha256', 'round_number',
    'portfolio_state', 'retained_round_count',
)
MAX_SNAPSHOTS = 12
MAX_ROUNDS = 8
MAX_OBSERVATIONS = MAX_SNAPSHOTS * MAX_ROUNDS


def require(condition, message):
    if not condition:
        raise ValueError(message)


def _pin(value):
    return (isinstance(value, str) and len(value) == 64
            and all(char in '0123456789abcdef' for char in value))


def _integer(value, low, high):
    return type(value) is int and low <= value <= high


def _fields(row, names):
    return {name: deepcopy(row[name]) for name in names}


def _identity(row):
    require(isinstance(row, dict), 'Expected one normalized item observation')
    value = _fields(row, IDENTITY_FIELDS)
    require(_integer(value['packet_number'], 1, 12)
            and _integer(value['item_number'], 1, 100)
            and _integer(value['original_action_ordinal'], 1, 48000)
            and all(_pin(value[key]) for key in ('packet_bytes_sha256',
                'packet_custody_sha256', 'original_action_payload_sha256')),
            'Original item identity differs')
    require(isinstance(value['original_flags'], dict)
            and all(type(flag) is bool for flag in value['original_flags'].values()),
            'Expected categorical original flags')
    return value


def _occurrence(row):
    value = _fields(row, OCCURRENCE_FIELDS)
    require(_integer(value['snapshot_number'], 1, MAX_SNAPSHOTS)
            and _integer(value['retained_round_count'], 0, MAX_ROUNDS)
            and _pin(value['status_bundle_sha256'])
            and _pin(value['status_report_sha256']),
            'Invalid original snapshot occurrence')
    ordinal = value['round_number']
    if ordinal is None:
        require(value['retained_round_count'] == 0, 'Missing round has retained declarations')
    else:
        require(_integer(ordinal, 1, value['retained_round_count']),
                'Round ordinal outside original declaration population')
    return value


def _group(row, occurrence):
    value = _fields(row, GROUP_FIELDS)
    if occurrence['round_number'] is None:
        require(all(v is None for v in value.values()),
                'Missing retained round cannot contain comparison evidence')
    else:
        require(all(_pin(value[key]) for key in ('intake_bundle_sha256',
                    'comparison_bundle_sha256', 'comparison_report_sha256'))
                and isinstance(value['declared_member_state_counts'], dict)
                and isinstance(value['comparison'], dict),
                'Declared retained round requires comparison evidence')
    return value


def group(rows, include):
    """Return stable first-occurrence groups with explicit filtered coverage.

    All rows must describe exactly one original item and be ordered by
    snapshot, then declared round ordinal. Equal advice contents with
    different intake digests remain separate. The same intake digest may
    appear in more than one snapshot, but never twice in one snapshot.
    Missing-round observations form a separate group and are never
    confused with a declared intake that returned zero responses.

    The predicate controls which occurrences are included in each group.
    Unmatched groups remain in the returned population with zero included
    occurrences, allowing the caller to compute both denominators. Only
    fixed categorical fields are copied; unknown fields are omitted.
    """
    require(callable(include), 'Explicit occurrence filter required')
    identity = None
    groups = {}
    prior = None
    snapshot_meta = {}
    observed = set()
    count = 0
    for row in rows:
        count += 1
        require(count <= MAX_OBSERVATIONS, 'Original item occurrence budget exceeded')
        current_identity = _identity(row)
        if identity is None:
            identity = current_identity
        require(identity == current_identity, 'Cannot group different original items')
        occurrence = _occurrence(row)
        content = _group(row, occurrence)
        snapshot = occurrence['snapshot_number']
        ordinal = occurrence['round_number'] or 0
        position = (snapshot, ordinal)
        require(prior is None or prior < position, 'Original occurrence order differs')
        prior = position
        meta = {key: occurrence[key] for key in OCCURRENCE_FIELDS if key != 'round_number'}
        require(snapshot not in snapshot_meta or snapshot_meta[snapshot] == meta,
                'Same snapshot has inconsistent original occurrence metadata')
        snapshot_meta[snapshot] = meta
        key = content['intake_bundle_sha256']
        require((snapshot, key) not in observed, 'Intake occurs twice in one original snapshot')
        observed.add((snapshot, key))
        if key not in groups:
            groups[key] = {
                **deepcopy(identity), **content,
                'total_occurrences_before_filters': 0, 'occurrences': [],
            }
        current = groups[key]
        require(all(current[field] == content[field] for field in GROUP_FIELDS),
                'Same intake digest has inconsistent categorical comparison')
        current['total_occurrences_before_filters'] += 1
        matched = include(row)
        require(type(matched) is bool, 'Occurrence filter must return a boolean')
        if matched:
            current['occurrences'].append(occurrence)
    result = list(groups.values())
    require(sum(row['total_occurrences_before_filters'] for row in result) == count,
            'Original occurrence grouping population differs')
    return result
