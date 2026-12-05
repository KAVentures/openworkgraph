"""Artifact-only integrity inspection of private portfolio append packages.

This is deliberately not a replacement for the source-bound operators.
Verify an independently recorded outer receipt digest, complete canonical
file roster, nested receipts, and internally consistent retained evidence
identities without opening any source paths contained in the package.
A positive result establishes byte integrity and checked structural joins
only; it does not prove source truth or independently reproduce a human
decision or business outcome.
"""
import argparse
import json
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio_operator as portfolioop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_reconcile_operator as reconcileop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_operator as lineageop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_append_operator as decisionop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_refresh_append_operator as refreshop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review as view
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_append as decision
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_refresh as refresh
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_refresh_append as refresh_audit
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-lineage-append-integrity.v1'
PIN = 'advisory_customer_pilot_clarification_lineage_append_integrity_sha256'
KINDS = ('ordinary_lineage', 'human_decision', 'refreshed_human_decision')
MODES = {
    KINDS[0]: (lineageop, None),
    KINDS[1]: (decisionop, decision),
    KINDS[2]: (refreshop, refresh_audit),
}
MAX_BYTES = 64 * 1024
MAX_INPUT_BYTES = 256 * 1024 * 1024
FALSE_FIELDS = (*lineage.FALSE_FIELDS, 'source_paths_followed', 'source_inputs_reproduced',
                'original_human_decision_independently_reproduced', 'prior_session_prefix_independently_reproduced',
                'human_author_identity_authenticated', 'external_outcomes_verified', 'source_paths_included',
                'private_stable_source_identifiers_included', 'private_artifact_contents_included',
                'current_portfolio_is_independently_latest_verified', 'atomic_source_snapshot_established')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical
coverage, portfolio, coverageop = portfolioop.coverage, portfolioop.portfolio, portfolioop.coverageop


def _sealed(value, expected, field, format_name):
    lineage._sealed(value, field, expected, format_name)


def _json(raw):
    require(type(raw) is bytes and bool(raw), 'Bounded canonical retained package bytes required')
    value = json.loads(raw)
    require(isinstance(value, dict) and canonical(value) == raw,
            'Every retained append package file must contain one canonical JSON object')
    return value


def _load(kind, files, expected, maximum):
    require(kind in MODES and matrix.pin(expected), 'Explicit package kind and independent outer receipt digest required')
    module, _ = MODES[kind]
    matrix.integer(maximum, 1, MAX_INPUT_BYTES)
    require(isinstance(files, dict) and set(files) == set(module.LIMITS)
            and all(type(raw) is bytes and 0 < len(raw) <= module.LIMITS[name] for name, raw in files.items())
            and sum(map(len, files.values())) <= maximum,
            'Exact complete bounded retained append package file roster required')
    values = {name: _json(raw) for name, raw in files.items()}
    outer = values[module.RECEIPT]
    _sealed(outer, expected, module.PIN, module.FORMAT)
    return module, values, outer


def _index(index, expected, count):
    """Check index structure only; deliberately do not normalize or open its paths."""
    matrix.exact(index, ('format', 'sessions'))
    require(index['format'] == coverageop.SPEC and digest(index) == expected
            and isinstance(index['sessions'], list) and len(index['sessions']) == count
            and 2 <= count <= coverage.MAX_SESSIONS, 'Exact retained next coverage index structure required')
    identities = {key: set() for key in ('session_bytes_sha256', 'clarification_review_sha256', 'trace_sha256')}
    seen_paths = set()
    for row in index['sessions']:
        matrix.exact(row, coverageop.FIELDS)
        for key in coverageop.FIELDS:
            value = row[key]
            if key in coverageop.PATH_FIELDS:
                require(type(value) is str and 0 < len(value) <= 32768
                        and '\x00' not in value and value not in seen_paths,
                        'Distinct bounded retained source path strings required')
                seen_paths.add(value)
            else:
                require(matrix.pin(value), 'Exact retained source identity required')
        for key, seen in identities.items():
            require(row[key] not in seen, 'Repeated retained session, review or trace identity')
            seen.add(row[key])
    return index['sessions']


def _standard(files, values):
    status = values[lineageop.STATUS]
    selection = values[lineageop.SELECTION]
    receipt = values[lineageop.RECEIPT]
    status_pin, selection_pin = status[lineage.PIN], digest(selection)
    _, jobs, _ = view.validate_report(status, status_pin)
    require(all(matrix.pin(receipt[key]) for key in ('source_history_reproduction_sha256',
                                                    'trace_package_index_sha256')),
            'Exact retained source-history and trace-index digest required')
    index, combined, next_portfolio, transition = (
        values[name] for name in (portfolioop.INDEX, portfolioop.COVERAGE,
                                  portfolioop.PORTFOLIO, portfolioop.TRANSITION))
    _sealed(combined, combined[coverage.PIN], coverage.PIN, coverage.FORMAT)
    _sealed(next_portfolio, next_portfolio[portfolio.PIN], portfolio.PIN, portfolio.FORMAT)
    _sealed(transition, transition[portfolio.TRANSITION_PIN], portfolio.TRANSITION_PIN, portfolio.TRANSITION_FORMAT)
    require(all(combined.get(key) is False for key in coverage.FALSE_FIELDS)
            and next_portfolio['execution_authorized'] is False
            and next_portfolio['external_distribution_authorized'] is False
            and transition['execution_authorized'] is False
            and transition['external_distribution_authorized'] is False
            and transition['question_answered'] is False
            and transition['source_truth_verified'] is False
            and transition['atomic_source_snapshot_established'] is False,
            'Exact retained append artifacts must remain nonauthorizing')
    count = matrix.integer(combined['session_count'], 2, coverage.MAX_SESSIONS)
    before = matrix.integer(transition['previous_session_count'], 2, count)
    chosen = lineage.validate_transition(status, selection, selection_pin, next_portfolio, transition)
    require(count == transition['current_session_count'] == before + len(chosen)
            and combined[coverage.PIN] == transition['current_coverage_sha256']
            and combined[coverage.PIN] == next_portfolio['current_coverage_sha256']
            and status['baseline_coverage_sha256'] == next_portfolio['baseline_coverage_sha256']
            and status['baseline_coverage_sha256'] == transition['baseline_coverage_sha256']
            and status['remaining_session_capacity'] == coverage.MAX_SESSIONS - before
            and next_portfolio['remaining_session_capacity'] == coverage.MAX_SESSIONS - count,
            'Exact retained coverage, transition and capacity arithmetic differs')
    index_rows = _index(index, values[portfolioop.RECEIPT]['next_coverage_index_bytes_sha256'], count)
    sessions = combined['sessions']
    require(isinstance(sessions, list) and len(sessions) == count,
            'Exact retained coverage session roster required')
    for ordinal, (binding, row) in enumerate(zip(index_rows, sessions), 1):
        require(row['session_ordinal'] == ordinal
                and all(row[key] == binding[key] for key in ('clarification_review_sha256', 'trace_sha256'))
                and row['execution_authorized'] is False and row['question_answered'] is False
                and row['original_gate_resolved'] is False and row['source_truth_verified'] is False,
                'Exact retained coverage session identity or ordering differs')
    chosen_by_job = {row['job_ordinal']: row for row in chosen}
    for ordinal, (occurrence, change) in enumerate(zip(chosen, transition['newly_retained_sessions']), before + 1):
        binding, session = index_rows[ordinal - 1], sessions[ordinal - 1]
        require(change['combined_session_ordinal'] == ordinal
                and all(binding[key] == occurrence[key] for key in ('session_bytes_sha256',
                    'clarification_review_sha256', 'trace_sha256', 'trace_specification_bytes_sha256'))
                and all(session[key] == occurrence[key] for key in ('packet_sha256', 'supplement_sha256',
                    'clarification_intake_sha256', 'response_sha256', 'clarification_review_sha256',
                    'trace_sha256', 'selected_source_membership_count')),
                'Exact newly retained coverage and selected occurrence identities differ')
        # The coverage row's selection identity is the underlying selected
        # supplement identity, not the ordinary trace-selection file digest.
    material = index, combined, next_portfolio, transition
    rebuilt, rebuilt_receipt = lineageop._package(status, selection, selection_pin, material,
                                                   receipt['source_history_reproduction_sha256'],
                                                   receipt['trace_package_index_sha256'],
                                                   receipt['maximum_package_bytes'])
    require(rebuilt_receipt == receipt and set(rebuilt) == set(lineageop.LIMITS)
            and all(files[name] == raw for name, raw in rebuilt.items()),
            'Retained nested lineage and portfolio receipts do not reproduce byte-for-byte')
    return status, selection, selection_pin, next_portfolio, transition, receipt, jobs, chosen, chosen_by_job


def _audit_rows(report, current, selection, selection_pin, next_portfolio, transition, jobs, chosen, chosen_by_job):
    rows = report['jobs']
    require(isinstance(rows, list) and [row['job_ordinal'] for row in rows] == list(jobs),
            'Exact retained audit frozen job roster required')
    outcomes = {}
    for row in rows:
        number = row['job_ordinal']
        require(row['state'] in decision.STATES, 'Exact retained audit job state required')
        if row['state'] == decision.STATES[2]:
            require(row['human_outcome_row_sha256'] is None, 'Outside-scope job cannot bind human decision row')
        else:
            require(matrix.pin(row['human_outcome_row_sha256']),
                    'Retained selected or deferred audit job requires exact human decision identity')
            # Only presence can be checked without the original decision;
            # never claim that the original human outcome was reproduced.
            outcomes[number] = {}
        require((number in chosen_by_job) is (row['state'] == decision.STATES[0]),
                'Exact retained selected job roster differs from ordinary selection')
    rebuilt, counts = decision._transition_rows(current, selection, selection_pin, next_portfolio,
                                                transition, jobs, outcomes, chosen, chosen_by_job)
    for actual, expected in zip(rows, rebuilt):
        require(all(actual[key] == value for key, value in expected.items() if key != 'human_outcome_row_sha256'),
                'Exact retained audit job transition differs')
    require(report['prepared_job_count'] == len(jobs)
            and report['job_state_counts'] == {state: counts[state] for state in decision.STATES}
            and report['new_session_count'] == len(chosen)
            and report['explicitly_deferred_job_count'] == counts[decision.STATES[1]],
            'Exact retained audit job denominator differs')
    return counts


def _outer(kind, module, files, values, outer, standard):
    status, selection, selection_pin, next_portfolio, transition, receipt, jobs, chosen, chosen_by_job = standard
    if kind == KINDS[0]:
        require(outer == receipt, 'Exact ordinary outer receipt differs from reproduced nested receipt')
        return None, None
    audit_module = MODES[kind][1]
    report = values[module.AUDIT]
    _sealed(report, report[audit_module.PIN], audit_module.PIN, audit_module.FORMAT)
    require(all(report.get(key) is False for key in audit_module.FALSE_FIELDS)
            and all(outer.get(key) is False for key in audit_module.FALSE_FIELDS),
            'Exact retained custody artifacts must remain nonauthorizing')
    require(outer['ordinary_lineage_append_package_sha256'] == receipt[lineageop.PIN]
            and outer['ordinary_lineage_selection_bytes_sha256'] == selection_pin
            and report['ordinary_lineage_selection_bytes_sha256'] == selection_pin
            and outer['next_coverage_index_bytes_sha256'] == receipt['next_coverage_index_bytes_sha256']
            and outer['maximum_append_bytes'] == receipt['maximum_package_bytes']
            and outer['portfolio_transition_sha256'] == transition[portfolio.TRANSITION_PIN]
            and report['portfolio_transition_sha256'] == transition[portfolio.TRANSITION_PIN]
            and outer['previous_portfolio_sha256'] == report['previous_portfolio_sha256'] == status['current_portfolio_sha256']
            and outer['next_portfolio_sha256'] == report['next_portfolio_sha256'] == next_portfolio[portfolio.PIN]
            and outer['next_coverage_sha256'] == report['next_coverage_sha256'] == next_portfolio['current_coverage_sha256']
            and report['previous_coverage_sha256'] == status['current_coverage_sha256']
            and report['declared_arrival_job_ordinals'] == [row['job_ordinal'] for row in chosen]
            and report['previous_session_capacity'] == status['remaining_session_capacity']
            and report['next_session_capacity'] == next_portfolio['remaining_session_capacity']
            and outer['new_session_count'] == len(chosen)
            and report['nonselected_job_retention_preserved'] is True
            and report['previous_session_prefix_preserved'] is True,
            'Exact retained custody and nested append identities differ')
    counts = _audit_rows(report, status, selection, selection_pin, next_portfolio, transition, jobs, chosen, chosen_by_job)
    require(outer['explicitly_deferred_job_count'] == counts[decision.STATES[1]],
            'Exact retained outer deferral count differs')
    if kind == KINDS[1]:
        require(outer['decision_append_audit_sha256'] == report[decision.PIN]
                and report['trace_lineage_sha256'] == status[lineage.PIN]
                and outer['decision_provenance_kind'] == report['decision_provenance_kind'] in decision.KINDS
                and outer['original_decision_package_sha256'] == report['original_decision_package_sha256']
                and outer['original_decision_result_sha256'] == report['original_decision_result_sha256']
                and outer['outside_decision_scope_count'] == report['outside_decision_scope_count']
                    == counts[decision.STATES[2]],
                'Exact retained human decision custody identity differs')
    else:
        require(outer['refresh_append_audit_sha256'] == report[refresh_audit.PIN]
                and outer['current_trace_lineage_sha256'] == report['current_trace_lineage_sha256'] == status[lineage.PIN]
                and outer['previous_trace_lineage_sha256'] == report['previous_trace_lineage_sha256']
                and outer['original_decision_package_sha256'] == report['original_decision_package_sha256']
                and outer['original_refresh_package_sha256'] == report['original_refresh_package_sha256']
                and outer['decision_refresh_sha256'] == report['decision_refresh_sha256']
                and outer['refresh_selection_bytes_sha256'] == report['refresh_selection_bytes_sha256']
                and outer['refresh_result_sha256'] == report['refresh_result_sha256']
                and outer['outside_previous_scope_count'] == report['outside_previous_scope_count']
                    == counts[decision.STATES[2]],
                'Exact retained refreshed decision custody identity differs')
        relation_counts = dict.fromkeys(refresh.SELECTION_RELATIONS, 0)
        for row in report['jobs']:
            relation = row['refreshed_selection_relation']
            if row['state'] == decision.STATES[2]:
                require(relation is None, 'Outside-scope audit job cannot carry refresh relation')
            else:
                require(relation in relation_counts and (relation == refresh.SELECTION_RELATIONS[0])
                        is (row['state'] == decision.STATES[1]),
                        'Exact retained refresh selection relation differs')
                relation_counts[relation] += 1
        require(outer['selection_relation_counts'] == report['selection_relation_counts'] == relation_counts,
                'Exact retained refreshed selection relation counts differ')
    payload = {name: raw for name, raw in files.items() if name != module.RECEIPT}
    require(outer['files'] == [{'name': name, 'byte_count': len(raw), 'bytes_sha256': sha256(raw).hexdigest()}
                               for name, raw in sorted(payload.items())]
            and outer['payload_byte_count'] == sum(map(len, payload.values()))
            and sum(map(len, files.values())) <= matrix.integer(outer['maximum_package_bytes'], 1, module.MAX_PACKAGE_BYTES),
            'Exact retained custody file manifest and byte budget differ')
    return report, counts


def project(kind, files, expected, maximum):
    module, values, outer = _load(kind, files, expected, maximum)
    standard = _standard(files, values)
    report, counts = _outer(kind, module, files, values, outer, standard)
    status, _, selection_pin, next_portfolio, transition, receipt, jobs, chosen, _ = standard
    result = {
        'format': FORMAT, 'package_kind': kind, 'outer_receipt_sha256': expected,
        'ordinary_lineage_receipt_sha256': receipt[lineageop.PIN],
        'portfolio_receipt_sha256': values[portfolioop.RECEIPT][portfolioop.PIN],
        'ordinary_lineage_selection_bytes_sha256': selection_pin,
        'previous_portfolio_sha256': status['current_portfolio_sha256'],
        'next_portfolio_sha256': next_portfolio[portfolio.PIN],
        'portfolio_transition_sha256': transition[portfolio.TRANSITION_PIN],
        'file_count': len(files), 'verified_byte_count': sum(map(len, files.values())),
        'maximum_inspection_bytes': maximum, 'prepared_job_count': len(jobs),
        'new_session_count': len(chosen), 'previous_session_count': transition['previous_session_count'],
        'next_session_count': transition['current_session_count'],
        'remaining_session_capacity': next_portfolio['remaining_session_capacity'],
        'retained_human_decision_audit_present': report is not None,
        'explicitly_deferred_job_count': counts[decision.STATES[1]] if counts is not None else None,
        'outside_decision_scope_count': counts[decision.STATES[2]] if counts is not None else None,
        'independent_outer_receipt_digest_matched': True,
        'complete_canonical_file_roster_verified': True,
        'nested_receipts_recomputed_from_retained_artifacts': True,
        'retained_selected_session_identities_cross_checked': True,
        'artifact_only_integrity_verified': True,
        'retained_receipt_assertions_not_independent_source_proof': True,
        'private_artifact_digests_included': True, **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private artifact integrity result exceeds byte budget')
    return result


def _read(kind, root, maximum):
    require(kind in MODES, 'Explicit supported append package kind required')
    matrix.integer(maximum, 1, MAX_INPUT_BYTES)
    module, _ = MODES[kind]
    root = clientop._root(Path(root), verify=True)
    clientop.ws.exact_names(root, tuple(module.LIMITS))
    files = {}
    total = 0
    for name, limit in module.LIMITS.items():
        remaining = maximum - total
        require(remaining > 0, 'Complete retained package exceeds inspection byte budget')
        raw = storage._private_bytes(root / name, min(limit, remaining))
        files[name] = raw
        total += len(raw)
    clientop.ws.exact_names(root, tuple(files))
    return root, files, module.LIMITS


def preview(kind, root, expected, maximum, *, confirmed=False, target=None):
    require(confirmed is True, 'Explicit private artifact-only inspection required')
    root, files, limits = _read(kind, root, maximum)
    if target is not None:
        operator._separate([root, Path(target)])
    result = project(kind, files, expected, maximum)
    reconcileop._repeat(root, files, limits)
    return result


def retain(kind, root, expected, maximum, *, target, result_pin, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(result_pin), 'Independent exact artifact integrity preview required')
    result = preview(kind, root, expected, maximum, confirmed=True, target=target)
    require(result[PIN] == result_pin, 'Original exact artifact integrity preview changed')
    raw = canonical(result)
    if not verify:
        operator._save(Path(target), raw, MAX_BYTES)
    require(storage._private_bytes(Path(target), MAX_BYTES) == raw,
            'Retained artifact integrity result differs from exact reproduction')
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('preview', 'export', 'verify'):
        p = sub.add_parser(name, allow_abbrev=False)
        p.add_argument('--kind', choices=KINDS, required=True)
        p.add_argument('--package', type=Path, required=True)
        p.add_argument('--package-sha256', required=True)
        p.add_argument('--max-inspection-bytes', type=int, required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if name != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = a.kind, a.package, a.package_sha256, a.max_inspection_bytes
        result = (preview(*args, confirmed=True) if a.operation == 'preview'
                  else retain(*args, target=a.output, result_pin=a.expected_sha256,
                              verify=a.operation == 'verify', confirmed=True))
        print(canonical(result).decode('ascii') if a.show_private_json else result[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private artifact-only integrity inspection refused; inspect exact package kind, files and independently recorded digest.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
