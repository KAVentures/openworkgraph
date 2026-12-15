"""Immutable explicit revisions of normalized telemetry selection declarations.

A patch binds the exact frozen catalog and original selection declaration.
Every changed field names the original candidate roster and previous
decision digest. No previous decision is implicitly carried into a new
catalog. The original and revised declarations remain separate artifacts.
Critical failure preservation is always delegated to the established
conservative telemetry projection.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_customer_pilot_telemetry as telemetry
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

PATCH = 'openworkgraph.delivery-advisory-customer-pilot-telemetry-selection-patch.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-telemetry-selection-revision.v1'
PIN = 'advisory_customer_pilot_telemetry_selection_revision_sha256'
MAX_CHANGES = 192
MAX_BYTES = 8 * 1024 * 1024
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _reason(value):
    require(isinstance(value, str) and 0 < len(value) <= 2000 and bool(value.strip())
            and all(c in '\n\t' or (ord(c) >= 32 and not 0xD800 <= ord(c) <= 0xDFFF) for c in value),
            'Explicit bounded private revision reason required')
    return value


def change(field, state, candidate, reason):
    require(state in telemetry.CHOICES, 'Explicit normalized selection state required')
    require(matrix.pin(candidate) if state == 'select' else candidate is None,
            'Selection must bind a candidate only when explicitly selected')
    return {'occurrence_id': field['occurrence_id'], 'role': field['role'],
            'candidate_roster_sha256': field['candidate_roster_sha256'],
            'previous_decision_sha256': digest(field), 'state': state,
            'selected_candidate_sha256': candidate, 'private_revision_reason': _reason(reason)}


def specification(spec, spec_pin, catalog, catalog_pin, previous, previous_pin, revision_id, changes):
    telemetry._selections(spec, spec_pin, catalog, catalog_pin, previous, previous_pin)
    require(previous is not None, 'Exact original selection declaration required')
    value = {'format': PATCH, 'frozen_specification_sha256': spec_pin,
             'telemetry_catalog_sha256': catalog_pin, 'previous_selection_bytes_sha256': previous_pin,
             'revision_id': matrix.label(revision_id), 'changes': deepcopy(list(changes))}
    apply(spec, spec_pin, catalog, catalog_pin, previous, previous_pin, value, digest(value))
    return value


def apply(spec, spec_pin, catalog, catalog_pin, previous, previous_pin, value, expected):
    require(previous is not None, 'Exact original selection declaration required')
    originals = telemetry._selections(spec, spec_pin, catalog, catalog_pin, previous, previous_pin)
    matrix.exact(value, ('format', 'frozen_specification_sha256', 'telemetry_catalog_sha256',
                         'previous_selection_bytes_sha256', 'revision_id', 'changes'))
    require(value['format'] == PATCH and value['frozen_specification_sha256'] == spec_pin
            and value['telemetry_catalog_sha256'] == catalog_pin
            and value['previous_selection_bytes_sha256'] == previous_pin
            and matrix.pin(expected) and digest(value) == expected
            and len(canonical(value)) <= MAX_BYTES, 'Exact private telemetry selection patch required')
    matrix.label(value['revision_id'])
    changes = value['changes']
    require(isinstance(changes, list) and 1 <= len(changes) <= MAX_CHANGES,
            'Explicit nonempty bounded selection revision required')
    revised = deepcopy(previous)
    by_key = {(row['occurrence_id'], row['role']): row for row in revised['fields']}
    seen = set()
    for item in changes:
        matrix.exact(item, ('occurrence_id', 'role', 'candidate_roster_sha256',
                            'previous_decision_sha256', 'state', 'selected_candidate_sha256',
                            'private_revision_reason'))
        key = (item['occurrence_id'], item['role'])
        require(key in originals and key not in seen, 'Unknown or repeated ambiguous field revision')
        original = originals[key]
        require(item == change(original, item['state'], item['selected_candidate_sha256'],
                               item['private_revision_reason']),
                'Revision differs from exact original field decision and roster')
        require((original['state'], original['selected_candidate_sha256']) !=
                (item['state'], item['selected_candidate_sha256']),
                'No-op state/candidate revision is not a new decision')
        seen.add(key)
        target = by_key[key]
        target['state'] = item['state']
        target['selected_candidate_sha256'] = item['selected_candidate_sha256']
        # A pending declaration must remain structurally identical to its
        # template. The separate immutable patch retains the private reason.
        target['private_reason'] = None if item['state'] == 'pending' else item['private_revision_reason']
    new_pin = digest(revised)
    require(new_pin != previous_pin, 'Selection revision cannot retain the previous exact identity')
    telemetry._selections(spec, spec_pin, catalog, catalog_pin, revised, new_pin)
    before = telemetry.project(spec, spec_pin, catalog, catalog_pin, previous, previous_pin)
    after = telemetry.project(spec, spec_pin, catalog, catalog_pin, revised, new_pin)
    by_before = {(row['occurrence_id'], row['role']): row for row in before['fields']}
    by_after = {(row['occurrence_id'], row['role']): row for row in after['fields']}
    transitions = []
    for item in changes:
        key = (item['occurrence_id'], item['role'])
        a, b = by_before[key], by_after[key]
        require(a['candidate_roster_sha256'] == b['candidate_roster_sha256']
                and a['original_critical_failure_candidate_present'] == b['original_critical_failure_candidate_present'],
                'Revision changed the immutable original telemetry population')
        if a['original_critical_failure_candidate_present']:
            require(a['effective_candidate_sha256'] == b['effective_candidate_sha256'],
                    'Original critical failure effective candidate cannot change')
        transitions.append({'occurrence_id': key[0], 'role': key[1],
                            'candidate_roster_sha256': a['candidate_roster_sha256'],
                            'previous_decision_sha256': item['previous_decision_sha256'],
                            'revised_decision_sha256': digest(by_key[key]),
                            'previous_state': a['state'], 'revised_state': b['state'],
                            'previous_selected_candidate_sha256': a['selected_candidate_sha256'],
                            'revised_selected_candidate_sha256': b['selected_candidate_sha256'],
                            'previous_effective_candidate_sha256': a['effective_candidate_sha256'],
                            'revised_effective_candidate_sha256': b['effective_candidate_sha256'],
                            'effective_observation_changed': a['effective_candidate_sha256'] != b['effective_candidate_sha256'],
                            'original_critical_failure_candidate_present': a['original_critical_failure_candidate_present'],
                            'private_revision_reason_sha256': digest(item['private_revision_reason'])})
    require(all(by_before[key] == row for key, row in by_after.items() if key not in seen),
            'Unchanged frozen field unexpectedly changed during revision')
    result = {'format': FORMAT, 'frozen_specification_sha256': spec_pin,
              'telemetry_catalog_sha256': catalog_pin, 'previous_selection_bytes_sha256': previous_pin,
              'patch_bytes_sha256': expected, 'revised_selection_bytes_sha256': new_pin,
              'revision_id': value['revision_id'], 'frozen_field_count': before['frozen_field_count'],
              'ambiguous_field_count': len(originals), 'changed_ambiguous_field_count': len(transitions),
              'unchanged_ambiguous_field_count': len(originals) - len(transitions),
              'effective_observation_change_count': sum(row['effective_observation_changed'] for row in transitions),
              'previous_field_state_counts': before['field_state_counts'],
              'revised_field_state_counts': after['field_state_counts'],
              'previous_observations_bytes_sha256': before['observations_bytes_sha256'],
              'revised_observations_bytes_sha256': after['observations_bytes_sha256'],
              'original_critical_failure_candidate_field_count': before['original_critical_failure_candidate_field_count'],
              'transitions': transitions, 'private_revision_reasons_included': False,
              'previous_selection_overwritten': False, 'original_catalog_changed': False,
              'reviewer_identity_verified': False, 'source_truth_verified': False,
              'deployment_approved': False, 'execution_authorized': False,
              'external_distribution_authorized': False}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private selection revision report exceeds byte budget')
    return revised, result
