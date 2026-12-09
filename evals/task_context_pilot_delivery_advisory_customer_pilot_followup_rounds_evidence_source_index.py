"""Local exact source-reference index for bounded drilldown reports.

The index deduplicates identical source references without dropping any
item membership or observation. The index is not evidence completeness,
a semantic match, source truth, or a permission grant.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_customer_pilot_acceptance as acceptance
from . import task_context_pilot_delivery_advisory_customer_pilot_continuity as continuity
from . import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_drilldown as drill
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-source-reference-index.v1'
PIN = 'advisory_customer_pilot_source_reference_index_sha256'
MAX_BYTES = 24 * 1024 * 1024
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _reference(row, maximum):
    matrix.exact(row, ('source_reference_sha256', 'snapshot_ordinal', 'package_sha256',
                      'package_inspection_sha256', 'source_kind', 'source_report_sha256',
                      'source_row_sha256', 'locator', 'declared_projection'))
    require(row['source_reference_sha256'] == digest(
        {key: value for key, value in row.items() if key != 'source_reference_sha256'}),
        'Exact retained source reference digest differs')
    matrix.integer(row['snapshot_ordinal'], 1, maximum)
    for field in ('package_sha256', 'package_inspection_sha256', 'source_report_sha256'):
        require(matrix.pin(row[field]), 'Invalid retained source identity')
    require(row['source_kind'] in drill.SOURCE_KINDS and isinstance(row['locator'], dict)
            and isinstance(row['declared_projection'], dict), 'Invalid retained source reference shape')
    projected = row['declared_projection']
    locator = row['locator']
    kind = row['source_kind']
    if kind == drill.SOURCE_KINDS[0]:
        matrix.exact(locator, ('occurrence_id', 'case_id', 'arm_id', 'criterion'))
        require(all(isinstance(locator[key], str) and 1 <= len(locator[key]) <= 128
                    for key in ('occurrence_id', 'case_id', 'arm_id'))
                and locator['criterion'] in acceptance.METRICS,
                'Invalid exact occurrence criterion locator')
        matrix.exact(projected, ('observation', 'disposition'))
        states = {'yes': True, 'no': False, 'unknown': None}
        require(projected['observation'] in states and
                projected['disposition'] == continuity._disposition(states[projected['observation']],
                                                                    locator['criterion'])
                and matrix.pin(row['source_row_sha256']),
                'Exact occurrence declaration state or source identity differs')
    elif kind == drill.SOURCE_KINDS[1]:
        matrix.exact(locator, ('arm_id', 'criterion'))
        matrix.label(locator['arm_id'])
        criterion = locator['criterion']
        require(criterion in acceptance.METRICS and matrix.pin(row['source_row_sha256']),
                'Exact arm gate source identity required')
        n = matrix.integer(projected['frozen_occurrence_count'], 1, 192)
        yes = matrix.integer(projected['observed_yes_count'], 0, n)
        no = matrix.integer(projected['observed_no_count'], 0, n)
        missing = matrix.integer(projected['unresolved_count'], 0, n)
        threshold = matrix.integer(projected['threshold_basis_points'], 0, 10000)
        require(yes + no + missing == n
                and projected == acceptance._gate([True] * yes + [False] * no + [None] * missing,
                                                  criterion, threshold)
                and digest(projected) == row['source_row_sha256'],
                'Exact retained arm criterion arithmetic differs')
    else:
        matrix.exact(locator, ('code', 'arm_id'))
        matrix.label(locator['code'])
        if kind == drill.SOURCE_KINDS[2]:
            matrix.label(locator['arm_id'])
        else:
            require(locator['arm_id'] is None, 'Study gap cannot bind an arm')
        matrix.exact(projected, ('state', 'affected_occurrence_or_source_count',
                                 'complete_retained_gap_roster_sha256'))
        state = projected['state']
        require(state in drill.GAP_STATES and matrix.pin(projected['complete_retained_gap_roster_sha256']),
                'Exact retained gap presence or absence identity differs')
        affected = projected['affected_occurrence_or_source_count']
        if state == drill.GAP_STATES[0]:
            require(matrix.pin(row['source_row_sha256']) and row['source_row_sha256'] ==
                    digest({'code': locator['code'], 'affected_occurrence_or_source_count': affected}),
                    'Exact retained gap row identity differs')
            if affected is not None:
                matrix.integer(affected, 0, 1000000)
        else:
            require(row['source_row_sha256'] is None and affected is None,
                    'Absent retained gap cannot claim an original row or affected count')


def _report(value, expected):
    require(isinstance(value, dict) and value.get('format') == drill.FORMAT and matrix.pin(expected)
            and value.get(drill.PIN) == expected
            and digest({key: row for key, row in value.items() if key != drill.PIN}) == expected
            and all(value.get(key) is False for key in drill.FALSE_FIELDS)
            and value['retained_structured_declarations_only'] is True
            and value['raw_note_bytes_included'] is False,
            'Exact nonauthorizing retained source drilldown required')
    snapshots = matrix.integer(value['snapshot_count'], 2, continuity.MAX_SNAPSHOTS)
    population = matrix.integer(value['frozen_inventory_count'], 1, followup.MAX_ITEMS)
    selected = matrix.integer(value['selected_item_count'], 1, min(population, drill.MAX_SELECTED))
    require(value['unselected_item_count'] == population - selected
            and isinstance(value['items'], list) and len(value['items']) == selected
            and len(canonical(value)) <= matrix.integer(value['max_report_bytes'], drill.MIN_REPORT_BYTES, drill.MAX_BYTES),
            'Original source drilldown population differs')
    original_ids = set()
    observed = 0
    references = set()
    kinds = Counter()
    snapshot_identities = {}
    for item in value['items']:
        matrix.exact(item, ('item_id', 'kind', 'priority', 'subject', 'original_detail',
                            'original_item_row_sha256', 'snapshot_observation_count',
                            'declared_state_change_count', 'observations', 'original_item_retained',
                            'original_gate_resolved', 'action_authorized'))
        ident = item['item_id']
        require(matrix.pin(ident) and ident not in original_ids and item['kind'] in followup.KINDS
                and item['priority'] in followup.PRIORITIES and matrix.pin(item['original_item_row_sha256'])
                and item['original_item_retained'] is True and item['original_gate_resolved'] is False
                and item['action_authorized'] is False, 'Invalid original source drilldown item')
        original_ids.add(ident)
        kinds[item['kind']] += 1
        rows = item['observations']
        require(isinstance(rows, list) and len(rows) == snapshots == item['snapshot_observation_count']
                and [row['snapshot_ordinal'] for row in rows] == list(range(1, snapshots + 1)),
                'Original source snapshot denominator differs')
        for row in rows:
            _reference(row, snapshots)
            require(row['locator'] == item['subject'], 'Source reference subject differs from original item')
            kind = (drill.SOURCE_KINDS[0] if item['kind'] in followup.KINDS[:3] else
                    drill.SOURCE_KINDS[1] if item['kind'] == 'criterion_gate' else
                    drill.SOURCE_KINDS[2] if item['kind'] == 'arm_review_gap' else drill.SOURCE_KINDS[3])
            require(row['source_kind'] == kind, 'Source role differs from original item kind')
            key = row['snapshot_ordinal']
            identity = (row['package_sha256'], row['package_inspection_sha256'])
            require(key not in snapshot_identities or snapshot_identities[key] == identity,
                    'Source snapshot identity differs across retained items')
            snapshot_identities[key] = identity
            references.add(row['source_reference_sha256'])
            observed += 1
        states = [row['declared_projection'].get('disposition', row['declared_projection'].get('state')) for row in rows]
        require(item['declared_state_change_count'] == sum(a != b for a, b in zip(states, states[1:])),
                'Declared source state transitions differ')
        drill._check_latest({'kind': item['kind'], 'detail': item['original_detail']}, rows)
    require(value['selected_item_kind_counts'] == {key: kinds[key] for key in followup.KINDS}
            and value['source_observation_count'] == observed
            and value['distinct_source_reference_count'] == len(references),
            'Original source observation arithmetic differs')
    return value


def project(value, expected):
    _report(value, expected)
    references = {}
    memberships = []
    for item in value['items']:
        roster = []
        for row in item['observations']:
            pin = row['source_reference_sha256']
            if pin not in references:
                references[pin] = {'source': deepcopy(row), 'original_item_ids': []}
            require(references[pin]['source'] == row, 'Repeated source digest with different exact content')
            references[pin]['original_item_ids'].append(item['item_id'])
            roster.append(pin)
        memberships.append({'item_id': item['item_id'], 'original_item_row_sha256': item['original_item_row_sha256'],
                            'source_reference_sha256s': roster})
    ordered = [references[key] for key in sorted(references)]
    kinds = Counter(row['source']['source_kind'] for row in ordered)
    result = {'format': FORMAT, 'drilldown_sha256': expected, 'followup_sha256': value['followup_sha256'],
              'continuity_sha256': value['continuity_sha256'], 'snapshot_count': value['snapshot_count'],
              'frozen_inventory_count': value['frozen_inventory_count'], 'selected_item_count': value['selected_item_count'],
              'unselected_item_count': value['unselected_item_count'],
              'original_source_observation_count': value['source_observation_count'],
              'distinct_source_reference_count': len(ordered),
              'repeated_reference_membership_count': value['source_observation_count'] - len(ordered),
              'source_kind_counts': {kind: kinds[kind] for kind in drill.SOURCE_KINDS},
              'item_memberships': memberships, 'references': ordered,
              'original_gate_state_counts': deepcopy(value['original_gate_state_counts']),
              'retained_structured_declarations_only': True, 'original_source_system_bytes_read': False,
              'source_truth_verified': False, 'semantic_correctness_verified': False,
              'original_gate_resolved': False, 'execution_authorized': False,
              'external_distribution_authorized': False}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private source reference index exceeds byte budget')
    return result


def validate_report(value, expected, result, result_pin):
    require(matrix.pin(result_pin) and result.get(PIN) == result_pin
            and project(value, expected) == result,
            'Exact retained source-reference index differs from reproduction')
    return result
