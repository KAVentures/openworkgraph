"""Deterministic comparisons of exact declared investigation artifact slots.

A missing report is not a declaration that an artifact was removed. Exact
byte identity is not proof of authenticity, chronological order, or outcome.
"""
from collections import Counter

ARTIFACT_CHANGES = (
    'unobserved_both', 'report_became_unobserved', 'observed_missing_after_gap',
    'observed_retained_after_gap', 'missing_both', 'first_retained',
    'previously_retained_reappeared', 'removed_declared', 'same_retained_bytes',
    'replaced_with_new_bytes', 'replaced_with_previously_retained_bytes',
)
MAX_BYTES = 2 * 1024 * 1024


def require(condition, message):
    if not condition:
        raise ValueError(message)


def pin(value):
    return isinstance(value, str) and len(value) == 64 and all(c in '0123456789abcdef' for c in value)


def identity(slot):
    if slot is None:
        return None
    require(isinstance(slot, dict) and slot.get('state') in ('retained', 'not_retained'),
            'Explicit original artifact slot state required')
    if slot['state'] == 'not_retained':
        require(slot.get('bytes_sha256') is None and slot.get('byte_count') is None
                and slot.get('exact_retained_bytes_verified') is False,
                'Declared missing slot cannot retain bytes')
        return None
    digest, size = slot.get('bytes_sha256'), slot.get('byte_count')
    require(pin(digest) and type(size) is int and 1 <= size <= MAX_BYTES
            and slot.get('exact_retained_bytes_verified') is True,
            'Exact retained artifact identity required')
    return digest, size


def _reference(slot):
    if slot is None:
        return None
    retained = identity(slot)
    return {'state': slot['state'], 'bytes_sha256': retained[0] if retained else None,
            'byte_count': retained[1] if retained else None}


def compare(before, after, seen):
    """Classify one adjacent declaration transition without inferring missing history.

    ``seen`` maps all previously observed digests in this exact slot to their
    sizes and must include the before identity, if retained. The caller owns
    the accumulator and updates it only after this comparison.
    """
    require(isinstance(seen, dict) and all(pin(key) and type(size) is int
            and 1 <= size <= MAX_BYTES for key, size in seen.items()),
            'Explicit valid previously retained artifact inventory required')
    left, right = identity(before), identity(after)
    if left is not None:
        require(seen.get(left[0]) == left[1], 'Before identity absent from previous retained inventory')
    if right is not None and right[0] in seen:
        require(seen[right[0]] == right[1], 'Repeated digest has different retained byte count')
    previously = right is not None and right[0] in seen
    if before is None and after is None:
        state = ARTIFACT_CHANGES[0]
    elif after is None:
        state = ARTIFACT_CHANGES[1]
    elif before is None:
        state = ARTIFACT_CHANGES[3] if right else ARTIFACT_CHANGES[2]
    elif left is None and right is None:
        state = ARTIFACT_CHANGES[4]
    elif left is None:
        state = ARTIFACT_CHANGES[6] if previously else ARTIFACT_CHANGES[5]
    elif right is None:
        state = ARTIFACT_CHANGES[7]
    elif left == right:
        state = ARTIFACT_CHANGES[8]
    else:
        state = ARTIFACT_CHANGES[10] if previously else ARTIFACT_CHANGES[9]
    return {
        'change': state, 'before': _reference(before), 'after': _reference(after),
        'after_digest_previously_observed_in_slot': previously if right else None,
        'after_digest_first_observed_in_slot': not previously if right else None,
        'actual_artifact_creation_verified': False,
        'actual_artifact_deletion_verified': False,
    }


def observe(seen, slot):
    """Retain exact previously observed byte identity, never mutable slot content."""
    value = identity(slot)
    if value is not None:
        digest, size = value
        require(digest not in seen or seen[digest] == size,
                'Repeated digest has different retained byte count')
        seen[digest] = size


def counts(rows):
    result = dict.fromkeys(ARTIFACT_CHANGES, 0)
    for row in rows:
        require(row['change'] in result, 'Unknown artifact transition category')
    result.update(Counter(row['change'] for row in rows))
    return result
