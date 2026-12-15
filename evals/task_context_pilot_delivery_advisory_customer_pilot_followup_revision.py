"""Compare follow-up inventories across an exact append-only pilot history.

Original item IDs bind to the exact review snapshot, so they are not reused as
authority in a later review. The only cross-revision correspondence here is an
exact categorical subject match. Original history is reproduced and retained.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_customer_pilot_continuity as continuity
from . import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from . import task_context_pilot_delivery_advisory_customer_pilot_acceptance as acceptance
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-followup-revision.v1'
PIN = 'advisory_customer_pilot_followup_revision_sha256'
MAX_BYTES = 32 * 1024 * 1024
STATES = ('retained_unchanged_detail', 'retained_changed_detail', 'earlier_only', 'later_only')
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _identity(item):
    return digest({'kind': item['kind'], 'subject': item['subject']})


def _by_identity(value):
    rows = {}
    for item in value['items']:
        key = _identity(item)
        require(key not in rows, 'Repeated exact categorical subject')
        rows[key] = item
    return rows


def _prefix(earlier, later):
    require(isinstance(earlier, list) and isinstance(later, list)
            and 2 <= len(earlier) < len(later) <= continuity.MAX_SNAPSHOTS,
            'Exact proper extension of an existing retained history required')
    require(earlier == later[:len(earlier)], 'Earlier retained history is not the exact later prefix')
    return len(earlier)


def _history_check(before, after):
    require(before['frozen_population_sha256'] == after['frozen_population_sha256']
            and before['frozen_specification_sha256'] == after['frozen_specification_sha256']
            and before['criteria_specification_bytes_sha256'] == after['criteria_specification_bytes_sha256'],
            'Follow-up revision must retain exact frozen population and acceptance rules')


def _historical_check(old, new):
    # Recomputed history must retain the original adverse ordinals. Later
    # snapshots may add findings but may never delete earlier ones.
    require(new is not None, 'Original historical adverse subject disappeared')
    detail, later = old['detail'], new['detail']
    previous = detail['original_adverse_snapshot_ordinals']
    current = later['original_adverse_snapshot_ordinals']
    require(current[:len(previous)] == previous,
            'Original adverse snapshot identities disappeared')
    return current[len(previous):]


def _transition(key, old, new):
    original = old if old is not None else new
    require(original is not None and _identity(original) == key,
            'Exact categorical subject identity required')
    if old is not None and new is not None:
        require(old['subject'] == new['subject'] and old['kind'] == new['kind'],
                'Exact categorical subject changed')
        same = old['detail'] == new['detail'] and old['priority'] == new['priority']
        state = STATES[0] if same else STATES[1]
    elif old is not None:
        state = STATES[2]
    else:
        state = STATES[3]
    new_adverse = None
    if old is not None and old['kind'] == 'historical_adverse':
        new_adverse = _historical_check(old, new)
    # Removal from the later inventory can reflect observed information or a
    # changed declaration, never an authenticated clearance of an old review.
    return {'subject_sha256': key, 'kind': original['kind'], 'subject': deepcopy(original['subject']),
            'state': state, 'earlier_item_id': old['item_id'] if old is not None else None,
            'later_item_id': new['item_id'] if new is not None else None,
            'earlier_priority': old['priority'] if old is not None else None,
            'later_priority': new['priority'] if new is not None else None,
            'earlier_detail': deepcopy(old['detail']) if old is not None else None,
            'later_detail': deepcopy(new['detail']) if new is not None else None,
            'new_adverse_snapshot_ordinals': new_adverse,
            'earlier_only_requires_explicit_review': state == STATES[2],
            'earlier_review_transferred': False, 'original_gate_resolved': False}


def project(earlier, later):
    prefix = _prefix(earlier, later)
    before, after = followup.project(earlier), followup.project(later)
    _history_check(before, after)
    old, new = _by_identity(before), _by_identity(after)
    rows = [_transition(key, old.get(key), new.get(key)) for key in sorted(set(old) | set(new))]
    counts = Counter(row['state'] for row in rows)
    # Reconcile both sides separately; a changed subject is never silently
    # treated as the same item by array position or fuzzy matching.
    retained = counts[STATES[0]] + counts[STATES[1]]
    require(retained + counts[STATES[2]] == before['item_count']
            and retained + counts[STATES[3]] == after['item_count'],
            'Revision inventory population reconciliation differs')
    by_kind = []
    for kind in followup.KINDS:
        subset = [row for row in rows if row['kind'] == kind]
        totals = Counter(row['state'] for row in subset)
        by_kind.append({'kind': kind, 'states': {state: totals[state] for state in STATES}})
    gate_deltas = []
    for state in acceptance.STATES:
        a = before['current_gate_state_counts'][state]
        b = after['current_gate_state_counts'][state]
        gate_deltas.append({'state': state, 'earlier_count': a, 'later_count': b, 'declared_count_delta': b - a})
    result = {'format': FORMAT, 'frozen_population_sha256': before['frozen_population_sha256'],
              'frozen_specification_sha256': before['frozen_specification_sha256'],
              'criteria_specification_bytes_sha256': before['criteria_specification_bytes_sha256'],
              'earlier_followup_sha256': before[followup.PIN], 'later_followup_sha256': after[followup.PIN],
              'earlier_continuity_sha256': before['continuity_sha256'],
              'later_continuity_sha256': after['continuity_sha256'],
              'earlier_snapshot_count': prefix, 'later_snapshot_count': len(later),
              'appended_package_sha256s': [row['package_sha256'] for row in later[prefix:]],
              'earlier_item_count': before['item_count'], 'later_item_count': after['item_count'],
              'exact_subject_count': len(rows), 'state_counts': {state: counts[state] for state in STATES},
              'kind_state_counts': by_kind, 'gate_state_count_deltas': gate_deltas,
              'earlier_historical_adverse_no_longer_declared_count':
                  before['historical_adverse_no_longer_declared_count'],
              'later_historical_adverse_no_longer_declared_count':
                  after['historical_adverse_no_longer_declared_count'],
              'rows': rows, 'exact_earlier_history_prefix_checked': True,
              'semantic_subject_match_established': False,
              'original_review_transferred': False, 'original_gate_resolved': False,
              'original_business_outcomes_verified': False, 'authenticated_chronology': False,
              'deployment_approved': False, 'execution_authorized': False,
              'external_distribution_authorized': False}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private follow-up revision exceeds byte budget')
    return result


def _state_row(row):
    require(row['state'] in STATES and row['kind'] in followup.KINDS,
            'Unexpected exact revision category')
    require(row['subject_sha256'] == digest({'kind': row['kind'], 'subject': row['subject']}),
            'Exact categorical subject digest differs')
    a, b = row['earlier_item_id'], row['later_item_id']
    require((a is None or matrix.pin(a)) and (b is None or matrix.pin(b)),
            'Invalid original item identities')
    expected_state = (STATES[3] if a is None else STATES[2] if b is None else
                      STATES[0] if row['earlier_detail'] == row['later_detail']
                      and row['earlier_priority'] == row['later_priority'] else STATES[1])
    require((a is not None or b is not None) and row['state'] == expected_state,
            'Original item correspondence differs')
    for prefix, item in (('earlier', a), ('later', b)):
        priority = row[prefix + '_priority']
        detail = row[prefix + '_detail']
        require((item is None and priority is None and detail is None)
                or (item is not None and priority in followup.PRIORITIES and isinstance(detail, dict)),
                'Original item detail presence differs')
    require(row['earlier_only_requires_explicit_review'] is (expected_state == STATES[2])
            and row['earlier_review_transferred'] is False
            and row['original_gate_resolved'] is False,
            'Original review authority differs')
    if a is not None and row['kind'] == 'historical_adverse':
        require(b is not None, 'Historical adverse item may not disappear')
        prior = row['earlier_detail']['original_adverse_snapshot_ordinals']
        current = row['later_detail']['original_adverse_snapshot_ordinals']
        require(current[:len(prior)] == prior and row['new_adverse_snapshot_ordinals'] == current[len(prior):],
                'Original historical adverse ordinals differ')
    else:
        require(row['new_adverse_snapshot_ordinals'] is None, 'Unexpected historical ordinal delta')


def validate(value, expected):
    """Check retained report shape and counts; not original source reproduction."""
    continuity._pinned(value, expected, PIN, FORMAT)
    rows = value['rows']
    require(isinstance(rows, list) and len(rows) == value['exact_subject_count'] <= 2 * followup.MAX_ITEMS
            and len(canonical(value)) <= MAX_BYTES, 'Invalid private revision population')
    identities = [row['subject_sha256'] for row in rows]
    require(identities == sorted(set(identities)), 'Revision subject order or uniqueness differs')
    for row in rows:
        _state_row(row)
    counts = Counter(row['state'] for row in rows)
    require(value['state_counts'] == {state: counts[state] for state in STATES},
            'Revision state count arithmetic differs')
    retained = counts[STATES[0]] + counts[STATES[1]]
    require(retained + counts[STATES[2]] == value['earlier_item_count']
            and retained + counts[STATES[3]] == value['later_item_count'],
            'Revision original inventory counts differ')
    for prefix in ('earlier', 'later'):
        pins = [row[prefix + '_item_id'] for row in rows if row[prefix + '_item_id'] is not None]
        require(len(set(pins)) == len(pins), 'Repeated original follow-up item identity')
    require(value['kind_state_counts'] == [
        {'kind': kind, 'states': {state: sum(row['kind'] == kind and row['state'] == state for row in rows)
                                  for state in STATES}} for kind in followup.KINDS],
        'Revision kind count arithmetic differs')
    gate_rows = value['gate_state_count_deltas']
    require([row['state'] for row in gate_rows] == list(acceptance.STATES),
            'Original criterion state roster differs')
    for row in gate_rows:
        a = matrix.integer(row['earlier_count'], 0, 3 * len(acceptance.METRICS))
        b = matrix.integer(row['later_count'], 0, 3 * len(acceptance.METRICS))
        require(row['declared_count_delta'] == b - a, 'Original gate delta arithmetic differs')
    require(sum(row['earlier_count'] for row in gate_rows) == sum(row['later_count'] for row in gate_rows),
            'Original gate denominator differs')
    n = matrix.integer(value['earlier_snapshot_count'], 2, continuity.MAX_SNAPSHOTS - 1)
    m = matrix.integer(value['later_snapshot_count'], n + 1, continuity.MAX_SNAPSHOTS)
    appended = value['appended_package_sha256s']
    require(len(appended) == m - n and len(set(appended)) == len(appended)
            and all(matrix.pin(pin) for pin in appended),
            'Invalid appended package roster')
    require(value['original_review_transferred'] is False and value['original_gate_resolved'] is False
            and value['semantic_subject_match_established'] is False
            and value['authenticated_chronology'] is False,
            'Private revision cannot transfer original review authority')
    return value
