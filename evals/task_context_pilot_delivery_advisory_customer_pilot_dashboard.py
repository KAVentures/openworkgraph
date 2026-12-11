"""Private retained-package customer decision dashboard projection.

This is a convenience view over a successfully inspected retained package.
It distinguishes explicit acceptance gates from cost and evidence coverage
and lists unresolved work. It does not regrade, infer policy or authorize
deployment. Exact original declarations must be verified separately.
"""
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_delivery_advisory_customer_pilot_joint_economics as joint
from . import task_context_pilot_delivery_advisory_customer_pilot_acceptance as acceptance

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-dashboard.v1'
PIN = 'advisory_customer_pilot_dashboard_sha256'
MAX_BYTES = 2 * 1024 * 1024
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _index(rows, expected):
    require(isinstance(rows, list) and [row['arm_id'] for row in rows] == expected,
            'Retained dashboard arm order differs')
    return {row['arm_id']: row for row in rows}


def _count(value, maximum):
    return matrix.integer(value, 0, maximum)


def _cost(value, maximum=10 ** 18):
    return None if value is None else matrix.integer(value, 0, maximum)


def _ratio(value):
    if value is not None:
        matrix.exact(value, ('numerator', 'denominator'))
        matrix.integer(value['numerator'], 0, 10 ** 18)
        matrix.integer(value['denominator'], 1, 10 ** 18)
    return deepcopy(value)


def _counts(value, expected, total):
    matrix.exact(value, expected)
    require(sum(_count(value[key], total) for key in expected) == total,
            'Retained dashboard occurrence population differs')
    return deepcopy(value)


def _add(blockers, code, count=None):
    if count is None or count:
        blockers.append({'code': code, 'affected_occurrence_or_source_count': count})


def project(inspection, inspection_pin, view, costs=None, economics=None, strict=None, imported=None):
    # This function is a projection of already inspected artifacts. A
    # caller-provided digest is not equivalent to independent source reads.
    from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_package_inspect_operator as inspector
    from . import task_context_pilot_delivery_advisory_customer_pilot_review as review
    from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_cost_ledger_operator as costop
    from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_joint_economics_operator as jointop
    from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_joint_evidence_operator as evidenceop
    from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_telemetry_binding_operator as telemetryop
    from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_package_operator as package

    inspector._pinned(inspection, inspection_pin, inspector.PIN, inspector.FORMAT)
    require(inspection['retained_receipt_and_artifact_bytes_verified'] is True
            and inspection['original_source_bytes_read_in_this_operation'] is False,
            'Retained package inspection identity required')
    source_files = {row['name']: row['logical_sha256'] for row in inspection['verified_files']}
    for name, value, field, kind in (
            (package.REVIEW, view, review.PIN, review.FORMAT),
            (package.LEDGER, costs, costop.PIN, costop.FORMAT),
            (package.JOINT, economics, jointop.PIN, jointop.FORMAT),
            (package.EVIDENCE, strict, evidenceop.PIN, evidenceop.FORMAT),
            (package.TELEMETRY, imported, telemetryop.PIN, telemetryop.FORMAT)):
        require((name in source_files) == (value is not None), 'Retained dashboard optional report presence differs')
        if value is not None:
            inspector._pinned(value, source_files[name], field, kind)
    require((economics is None) == (strict is None) and (economics is None or costs is not None),
            'Retained joint dashboard reports are incomplete')
    require(view['frozen_specification_sha256'] == inspection['frozen_specification_sha256'],
            'Retained dashboard frozen specification differs')
    arm_ids = [row['arm_id'] for row in view['arms']]
    require(len(arm_ids) == len(set(arm_ids)) and 2 <= len(arm_ids) <= 3,
            'Invalid retained dashboard arm roster')
    ledger = costs['ledger'] if costs is not None else None
    joined = economics['joint_economics'] if economics is not None else None
    coverage = strict['coverage'] if strict is not None else None
    by_ledger = _index(ledger['arms'], arm_ids) if ledger is not None else {}
    by_joint = _index(joined['arms'], arm_ids) if joined is not None else {}
    by_strict = _index(coverage['arms'], arm_ids) if coverage is not None else {}
    if joined is not None:
        require(joined['cost_ledger_report_sha256'] == ledger[costop.ledger.PIN]
                and strict['joint_economics_sha256'] == joined[joint.PIN]
                and coverage['joint_economics_sha256'] == joined[joint.PIN],
                'Retained dashboard economics and evidence links differ')
    blockers = []
    if ledger is None:
        _add(blockers, 'cost_ledger_not_retained')
        ledger_summary = None
    else:
        source = ledger['pool_summary']
        ledger_summary = {'known_declared_source_total_microunits': _cost(source['known_declared_source_total_microunits']),
                          'known_allocated_microunits': _cost(source['known_allocated_microunits']),
                          'known_unallocated_microunits': _cost(source['known_unallocated_microunits']),
                          'unknown_total_pool_count': matrix.integer(source['unknown_total_pool_count'], 0, 1024),
                          'all_declared_source_pools_reconciled': ledger['all_declared_source_pools_reconciled'],
                          'cost_ledger_evidence_index_retained': costs['evidence_custody'] is not None,
                          'declared_distinct_source_count': costs['evidence_custody']['declared_distinct_source_count']
                              if costs['evidence_custody'] is not None else None,
                          'verified_byte_source_count': costs['evidence_custody']['verified_byte_source_count']
                              if costs['evidence_custody'] is not None else None}
        total = ledger_summary['known_declared_source_total_microunits']
        if total is not None:
            require(total == ledger_summary['known_allocated_microunits'] + ledger_summary['known_unallocated_microunits'],
                    'Retained declared source allocation arithmetic differs')
        _add(blockers, 'declared_source_pool_total_unknown', ledger_summary['unknown_total_pool_count'])
        if ledger_summary['known_unallocated_microunits']:
            _add(blockers, 'declared_source_cost_unallocated')
        if not ledger_summary['cost_ledger_evidence_index_retained']:
            _add(blockers, 'cost_ledger_evidence_index_not_retained')
        else:
            _add(blockers, 'declared_cost_source_bytes_unavailable',
                 ledger_summary['declared_distinct_source_count'] - ledger_summary['verified_byte_source_count'])
    if view['evidence_coverage'] is None:
        _add(blockers, 'observation_evidence_index_not_retained')
    else:
        _add(blockers, 'declared_observation_evidence_bytes_unavailable',
             view['evidence_coverage']['declared_unavailable_artifact_count'])
    if imported is None:
        _add(blockers, 'normalized_telemetry_provenance_not_retained')
        provenance = None
    else:
        provenance = {'telemetry_package_sha256': imported['telemetry_package_sha256'],
                      'telemetry_import_sha256': imported['telemetry_import_sha256'],
                      'original_imported_evidence_path_count': imported['original_imported_evidence_path_count'],
                      'declared_trial_usage_derivation_count': imported.get('reproduced_trial_usage_derivative_count'),
                      'distinct_emitted_original_trial_result_count': imported.get('distinct_emitted_original_trial_result_count'),
                      'selection_revision_count': imported.get('reproduced_selection_revision_count'),
                      'selection_history_sha256': imported.get('selection_history_sha256'),
                      'original_normalized_sources_reproduced_at_package_creation': imported[
                          'original_normalized_sources_reproduced']}
    rows = []
    for arm in view['arms']:
        ident = arm['arm_id']
        n = matrix.integer(arm['frozen_occurrence_count'], 1, 192)
        adverse = _count(arm['either_critical_failure_declared_count'], n)
        pending = []
        criteria = []
        for gate in arm['criteria']:
            require(gate['state'] in acceptance.STATES and
                    sum(_count(gate[key], n) for key in ('observed_yes_count', 'observed_no_count', 'unresolved_count')) == n,
                    'Retained criterion population differs')
            criteria.append({'criterion': gate['criterion'], 'state': gate['state'],
                             'observed_yes_count': gate['observed_yes_count'],
                             'observed_no_count': gate['observed_no_count'], 'unresolved_count': gate['unresolved_count']})
            if gate['state'] != acceptance.STATES[0]:
                pending.append({'code': 'acceptance_criterion_' + gate['state'], 'criterion': gate['criterion'],
                                'affected_occurrence_or_source_count': (gate['unresolved_count'] if gate['state'] == acceptance.STATES[2]
                                                                      else None)})
        _add(pending, 'critical_failure_declared', adverse)
        assessed = arm['assessor_qualification_counts']
        if assessed is None:
            _add(pending, 'separate_assessment_not_retained')
        else:
            _add(pending, 'assessor_qualification_unresolved', _count(assessed['unresolved'], n))
        current = by_ledger.get(ident)
        if current is None:
            economics_row = None
        else:
            require(current['frozen_occurrence_count'] == n, 'Retained cost ledger denominator differs')
            reconciled = _count(current['reconciled_occurrence_count'], n)
            _add(pending, 'occurrence_cost_components_not_reconciled', n - reconciled)
            economics_row = {'known_allocated_subtotal_microunits': _cost(current['known_allocated_subtotal_microunits']),
                             'reconciled_occurrence_count': reconciled,
                             'fully_reconciled_declared_allocation_microunits':
                                 _cost(current['fully_reconciled_declared_allocation_microunits']),
                             'joint_qualification_counts': None,
                             'declared_cost_per_joint_qualified_outcome_microunits': None,
                             'strict_declared_cost_per_joint_qualified_outcome_microunits': None,
                             'strict_full_population_evidence_and_reconciliation_gate_met': None,
                             'all_cost_source_bytes_available_count': None,
                             'all_judgment_source_bytes_available_count': None}
        if ident in by_joint:
            a, b = by_joint[ident], by_strict[ident]
            require(a['frozen_occurrence_count'] == b['frozen_occurrence_count'] == n,
                    'Retained joint economics denominator differs')
            states = _counts(a['joint_qualification_counts'], joint.STATES, n)
            cost_count = _count(b['all_cost_source_bytes_available_count'], n)
            judgment_count = _count(b['all_judgment_source_bytes_available_count'], n)
            _add(pending, 'joint_qualification_unresolved', states[joint.STATES[2]])
            _add(pending, 'cost_source_bytes_unavailable', n - cost_count)
            _add(pending, 'judgment_source_bytes_unavailable', n - judgment_count)
            if not b['strict_full_population_evidence_and_reconciliation_gate_met']:
                _add(pending, 'strict_joint_evidence_gate_not_met')
            elif b['no_qualified_outcome_denominator']:
                _add(pending, 'no_qualified_outcome_denominator')
            economics_row.update(joint_qualification_counts=states,
                                 declared_cost_per_joint_qualified_outcome_microunits=
                                     _ratio(a['declared_cost_per_joint_qualified_outcome_microunits']),
                                 strict_declared_cost_per_joint_qualified_outcome_microunits=
                                     _ratio(b['strict_declared_cost_per_joint_qualified_outcome_microunits']),
                                 strict_full_population_evidence_and_reconciliation_gate_met=
                                     b['strict_full_population_evidence_and_reconciliation_gate_met'],
                                 all_cost_source_bytes_available_count=cost_count,
                                 all_judgment_source_bytes_available_count=judgment_count)
        rows.append({'arm_id': ident, 'mode': arm['mode'], 'frozen_occurrence_count': n,
                     'critical_failure_declaration_count': adverse,
                     'all_declared_acceptance_criteria_met': arm['all_declared_criteria_met'],
                     'criteria': criteria, 'economics': economics_row, 'review_items': pending})
    result = {'format': FORMAT, 'package_sha256': inspection['package_sha256'],
              'package_inspection_sha256': inspection_pin,
              'frozen_specification_sha256': inspection['frozen_specification_sha256'],
              'observations_bytes_sha256': inspection['observations_bytes_sha256'],
              'study_id': view['study_id'], 'currency': view['currency'],
              'frozen_case_count': view['frozen_case_count'], 'frozen_occurrence_count': view['frozen_occurrence_count'],
              'study_cost_ledger': ledger_summary, 'telemetry_provenance': provenance,
              'study_review_items': blockers, 'arms': rows,
              'total_review_item_count': len(blockers) + sum(len(row['review_items']) for row in rows),
              'retained_package_identity_links_checked': True,
              'original_source_bytes_read_in_this_view': False,
              'original_outcomes_independently_verified': False,
              'actual_total_billing_verified': False, 'commercial_readiness_established': False,
              'provider_ranking_established': False, 'roi_established': False,
              'deployment_approved': False, 'execution_authorized': False,
              'external_distribution_authorized': False}
    require(sum(row['frozen_occurrence_count'] for row in rows) == result['frozen_occurrence_count'],
            'Retained dashboard full occurrence population differs')
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private customer dashboard exceeds byte budget')
    return result
