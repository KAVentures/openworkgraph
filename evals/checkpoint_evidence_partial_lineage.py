"""Necessary consistency checks for partial checkpoint lineage assertions.

A downstream bundle may expose only a subset of packet provenance and
missing request scopes. We can reject impossible assertions without
choosing or manufacturing the unobserved facts. This dependency-free
module enumerates the small bounded checkpoint stage shape population
and checks only whether at least one valid completion could exist.
"""
from itertools import product

MAX_PACKETS = 8
MAX_REQUESTS = 512


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _integer(value, low, high):
    _require(type(value) is int and low <= value <= high,
             'Invalid bounded partial lineage integer')
    return value


def _stage_shapes(total):
    """Yield every feasible origin boundary and contiguous stage grouping.

    Original prefix has at least two packets, selected and appended
    populations at least one each. Every stage contains at least one
    packet; the selected/appended boundary must be a stage boundary.
    """
    for original_count in range(2, total-1):
        for selected_end in range(original_count+1, total):
            remaining = total-original_count
            for boundaries in product((False, True), repeat=remaining-1):
                if not boundaries[selected_end-original_count-1]:
                    continue
                stage = 1
                origins = ['original']*original_count
                stages = [None]*original_count
                for offset in range(remaining):
                    if offset and boundaries[offset-1]:
                        stage += 1
                    origins.append('selected_stage' if original_count+offset < selected_end
                                   else 'appended_stage')
                    stages.append(stage)
                yield origins, stages


def _requests_feasible(stages, observed, maximum):
    positions = {}
    for i, stage in enumerate(stages, 1):
        if stage is not None:
            positions.setdefault(stage, []).append(i)
    for members in positions.values():
        previous_position, previous_request = 0, 0
        for position, ordinal in enumerate(members, 1):
            if ordinal not in observed:
                continue
            request = observed[ordinal]['stage_request_ordinal']
            # Unobserved request ordinals may occur between retained
            # packets. They must be strictly increasing and fit the
            # explicit bounded request ordinal coordinate space.
            if (request-previous_request < position-previous_position
                    or request > maximum-(len(members)-position)):
                return False
            previous_position, previous_request = position, request
        if len(members) > maximum:
            return False
    return True


def check_packet_lineage(total, observed, maximum=MAX_REQUESTS):
    """Refuse impossible partial packet provenance, return no completion."""
    _integer(total, 4, MAX_PACKETS)
    _integer(maximum, 1, MAX_REQUESTS)
    _require(type(observed) is dict and len(observed) <= total,
             'Invalid bounded partial packet provenance')
    for ordinal, row in observed.items():
        _integer(ordinal, 1, total)
        _integer(row['packet_ordinal'], ordinal, ordinal)
        origin = row['origin']
        if origin == 'original':
            _require(row['stage_ordinal'] is None and row['stage_request_ordinal'] is None,
                     'Original packet cannot carry stage lineage')
        else:
            _require(origin in ('selected_stage', 'appended_stage'),
                     'Invalid asserted packet origin')
            _integer(row['stage_ordinal'], 1, total-2)
            _integer(row['stage_request_ordinal'], 1, maximum)
    for origins, stages in _stage_shapes(total):
        if all(row['origin'] == origins[ordinal-1]
               and row['stage_ordinal'] == stages[ordinal-1]
               for ordinal, row in observed.items()) and _requests_feasible(stages, observed, maximum):
            return
    raise ValueError('Asserted partial packet provenance cannot fit a valid checkpoint lineage')


def check_missing_requests(rows, populations, scopes, per_request, max_requests, *, complete=False):
    """Check only necessary gap grouping/order constraints on disclosed rows.

    The real gap planner groups identical missing query scopes in
    canonical scope order, then chunks original-order populations.
    Omitted rows can change group sizes and request ordinals. Never
    infer omitted request membership. Only when the caller has independently
    reconciled the complete missing-scope denominator may it explicitly
    request exact canonical request ordinal reconstruction.
    """
    _require(type(complete) is bool, 'Explicit complete missing scope flag required')
    _integer(per_request, 1, 32)
    _integer(max_requests, 1, MAX_REQUESTS)
    _require(type(populations) is list and len(set(populations)) == len(populations),
             'Invalid original target population order')
    order = {identity: i for i, identity in enumerate(populations)}
    scope_order = {tuple(scope): i for i, scope in enumerate(sorted(scopes, key=lambda ids: (len(ids), ids)))}
    by_request = {}
    seen = set()
    for row in rows:
        if row['status'] == 'supplied':
            continue
        identity = row['population_id']
        scope = tuple(row['query_ordinals'])
        _require(identity in order and scope in scope_order,
                 'Missing scope differs from explicit target')
        key = identity, scope
        _require(key not in seen, 'Repeated missing target scope')
        seen.add(key)
        ordinal = _integer(row['remaining_request_ordinal'], 1, max_requests)
        if ordinal not in by_request:
            by_request[ordinal] = (scope, [])
        original, members = by_request[ordinal]
        _require(original == scope, 'One missing request cannot contain different query scopes')
        members.append(order[identity])
        _require(len(members) <= per_request and len(set(members)) == len(members),
                 'Asserted missing request exceeds population capacity')
    previous_scope, previous_member = -1, -1
    for ordinal in sorted(by_request):
        scope, members = by_request[ordinal]
        rank = scope_order[scope]
        _require(rank >= previous_scope,
                 'Asserted missing request scope order differs from canonical order')
        if rank == previous_scope:
            _require(min(members) > previous_member,
                     'Asserted missing request population chunks are interleaved')
        previous_scope, previous_member = rank, max(members)

    if complete:
        # The complete set of missing cells determines the exact
        # canonical request grouping; partial disclosures do not.
        expected = {}
        next_ordinal = 0
        for scope in sorted(scope_order, key=scope_order.get):
            members = sorted(order[identity] for identity, cell in seen if cell == scope)
            for offset in range(0, len(members), per_request):
                next_ordinal += 1
                expected[next_ordinal] = (scope, members[offset:offset+per_request])
        actual = {ordinal: (scope, sorted(members))
                  for ordinal, (scope, members) in by_request.items()}
        _require(next_ordinal <= max_requests and actual == expected,
                 'Complete missing scope population must reproduce exact canonical request ordinals')
