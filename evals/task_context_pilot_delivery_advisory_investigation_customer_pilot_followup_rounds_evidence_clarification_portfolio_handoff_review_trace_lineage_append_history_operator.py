"""Bounded artifact-only history of retained private append packages.

A verified receipt binds one retained package; it does not prove that
other packages extend it. This operator additionally checks an explicit
sequence of independently pinned retained append packages, exact
adjacent portfolio and coverage identities, prior session prefix bytes,
and cumulative capacity and membership arithmetic. It does not infer a
chronology, follow source paths, or establish that this sequence is the
only or latest retained history.
"""
import argparse
from collections import Counter
import json
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_source_history_operator as historyop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_integrity_operator as integrity
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_reconcile_operator as reconcileop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_operator as lineageop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio_operator as portfolioop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-clarification-lineage-append-history-index.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-lineage-append-history.v1'
PIN = 'advisory_customer_pilot_clarification_lineage_append_history_sha256'
PAGE_FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-lineage-append-history-page.v1'
PAGE_PIN = 'advisory_customer_pilot_clarification_lineage_append_history_page_sha256'
MAX_INDEX_BYTES = 64 * 1024
MAX_BYTES = 256 * 1024
MAX_PACKAGES = 10
MAX_INPUT_BYTES = 512 * 1024 * 1024
FIELDS = ('package_ordinal', 'kind', 'package_path', 'package_sha256', 'maximum_inspection_bytes')
FALSE_FIELDS = (*integrity.FALSE_FIELDS, 'history_chronology_independently_verified',
                'unobserved_append_packages_ruled_out', 'original_baseline_source_reproduced',
                'alternative_history_ruled_out', 'original_human_decisions_reproduced',
                'source_system_outcomes_verified')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical
coverage, portfolio = portfolioop.coverage, portfolioop.portfolio


def specification(packages):
    require(isinstance(packages, (tuple, list)) and 2 <= len(packages) <= MAX_PACKAGES,
            'Explicit bounded history of at least two retained append packages required')
    rows = []
    for ordinal, entry in enumerate(packages, 1):
        require(isinstance(entry, (tuple, list)) and len(entry) == len(FIELDS) - 1,
                'Exact package kind, path, receipt digest and inspection limit required')
        row = dict(zip(FIELDS, (ordinal, *entry)))
        if isinstance(row['package_path'], Path):
            row['package_path'] = str(row['package_path'])
        rows.append(row)
    result = {'format': SPEC, 'packages': rows}
    validate_specification(result, digest(result))
    return result


def validate_specification(value, expected):
    matrix.exact(value, ('format', 'packages'))
    require(matrix.pin(expected) and digest(value) == expected
            and value['format'] == SPEC and len(canonical(value)) <= MAX_INDEX_BYTES
            and isinstance(value['packages'], list)
            and 2 <= len(value['packages']) <= MAX_PACKAGES,
            'Independent exact bounded append history index required')
    seen, paths, parsed = set(), [], []
    for ordinal, row in enumerate(value['packages'], 1):
        matrix.exact(row, FIELDS)
        require(matrix.integer(row['package_ordinal'], 1, MAX_PACKAGES) == ordinal
                and row['kind'] in integrity.KINDS and matrix.pin(row['package_sha256'])
                and row['package_sha256'] not in seen,
                'Distinct retained append package receipt in explicit order required')
        seen.add(row['package_sha256'])
        path = historyop._path(row['package_path'])
        maximum = matrix.integer(row['maximum_inspection_bytes'], 1, integrity.MAX_INPUT_BYTES)
        paths.append(path)
        parsed.append((row['kind'], path, row['package_sha256'], maximum))
    operator._separate(paths)
    return parsed


def _read_values(files):
    return {name: json.loads(files[name]) for name in (
        portfolioop.INDEX, portfolioop.COVERAGE, portfolioop.PORTFOLIO,
        portfolioop.TRANSITION, lineageop.STATUS)}


def _adjacent(previous, current):
    """Check exact adjacent artifact identity and retained population prefixes.

    Coverage summaries may accumulate memberships and other counts, so the
    complete coverage report is not a literal prefix. Its ordered session
    roster and the retained coverage index's session bindings must be.
    """
    old_index, new_index = previous[portfolioop.INDEX], current[portfolioop.INDEX]
    old_coverage, new_coverage = previous[portfolioop.COVERAGE], current[portfolioop.COVERAGE]
    old_portfolio, new_portfolio = previous[portfolioop.PORTFOLIO], current[portfolioop.PORTFOLIO]
    old_transition, new_transition = previous[portfolioop.TRANSITION], current[portfolioop.TRANSITION]
    old_status, new_status = previous[lineageop.STATUS], current[lineageop.STATUS]
    require(old_portfolio[portfolio.PIN] == new_transition['previous_portfolio_sha256']
            == new_status['current_portfolio_sha256']
            and old_coverage[coverage.PIN] == new_transition['previous_coverage_sha256']
            == new_status['current_coverage_sha256']
            and old_transition['baseline_coverage_sha256'] == new_transition['baseline_coverage_sha256']
            == old_status['baseline_coverage_sha256'] == new_status['baseline_coverage_sha256'],
            'Adjacent retained append packages do not bind the same portfolio and coverage chain')
    count = old_coverage['session_count']
    require(count == new_transition['previous_session_count']
            and new_coverage['session_count'] == count + new_transition['new_session_count']
            and new_index['sessions'][:count] == old_index['sessions']
            and new_coverage['sessions'][:count] == old_coverage['sessions']
            and old_portfolio['remaining_session_capacity'] == new_status['remaining_session_capacity']
            and new_portfolio['remaining_session_capacity']
                == old_portfolio['remaining_session_capacity'] - new_transition['new_session_count'],
            'Exact preceding retained session prefixes or adjacent capacity arithmetic differs')
    require(old_portfolio['pending_supplement_count'] - new_transition['new_session_count']
            == new_portfolio['pending_supplement_count']
            and old_portfolio['pending_source_membership_count']
                - new_transition['newly_retained_source_membership_count']
                == new_portfolio['pending_source_membership_count'],
            'Adjacent pending supplement or membership arithmetic differs')
    return {
        'previous_portfolio_sha256': old_portfolio[portfolio.PIN],
        'previous_coverage_sha256': old_coverage[coverage.PIN],
        'preserved_session_prefix_count': count,
        'previous_pending_supplement_count': old_portfolio['pending_supplement_count'],
        'next_pending_supplement_count': new_portfolio['pending_supplement_count'],
        'previous_pending_source_membership_count': old_portfolio['pending_source_membership_count'],
        'next_pending_source_membership_count': new_portfolio['pending_source_membership_count'],
        'exact_portfolio_and_coverage_join_verified': True,
        'retained_session_index_prefix_verified': True,
        'retained_coverage_session_prefix_verified': True,
    }


def project(entries, maximum):
    """Inspect explicit (kind, files, outer receipt digest, byte maximum) tuples.

    This compares only independently supplied package artifacts. The
    original pre-first-package baseline is not present and cannot be
    reconstructed from an assertion in the first transition.
    """
    matrix.integer(maximum, 1, MAX_INPUT_BYTES)
    require(isinstance(entries, (tuple, list)) and 2 <= len(entries) <= MAX_PACKAGES,
            'Explicit bounded retained append history required')
    previous = None
    seen_receipts, seen_portfolios, seen_coverages = set(), set(), set()
    rows, adjacency, kinds = [], [], Counter()
    total_bytes = 0
    for ordinal, entry in enumerate(entries, 1):
        require(isinstance(entry, (tuple, list)) and len(entry) == 4,
                'Explicit retained append history package required')
        kind, files, expected, limit = entry
        require(matrix.pin(expected) and expected not in seen_receipts,
                'Repeated append package receipt cannot extend history')
        seen_receipts.add(expected)
        summary = integrity.project(kind, files, expected, limit)
        total_bytes += summary['verified_byte_count']
        require(total_bytes <= maximum, 'Combined retained append history exceeds byte budget')
        current = _read_values(files)
        after = current[portfolioop.PORTFOLIO]
        transition = current[portfolioop.TRANSITION]
        if previous is None:
            seen_portfolios.add(summary['previous_portfolio_sha256'])
            seen_coverages.add(transition['previous_coverage_sha256'])
        else:
            relation = _adjacent(previous, current)
            relation.update(previous_package_ordinal=ordinal - 1, next_package_ordinal=ordinal)
            adjacency.append(relation)
        require(summary['next_portfolio_sha256'] not in seen_portfolios
                and transition['current_coverage_sha256'] not in seen_coverages,
                'Repeated portfolio or coverage identity cannot extend append history')
        seen_portfolios.add(summary['next_portfolio_sha256'])
        seen_coverages.add(transition['current_coverage_sha256'])
        kinds[kind] += 1
        rows.append({
            'package_ordinal': ordinal, 'kind': kind, 'outer_receipt_sha256': expected,
            'artifact_integrity_sha256': summary[integrity.PIN],
            'ordinary_lineage_receipt_sha256': summary['ordinary_lineage_receipt_sha256'],
            'portfolio_transition_sha256': summary['portfolio_transition_sha256'],
            'previous_portfolio_sha256': summary['previous_portfolio_sha256'],
            'next_portfolio_sha256': summary['next_portfolio_sha256'],
            'previous_coverage_sha256': transition['previous_coverage_sha256'],
            'next_coverage_sha256': transition['current_coverage_sha256'],
            'previous_session_count': summary['previous_session_count'],
            'new_session_count': summary['new_session_count'],
            'next_session_count': summary['next_session_count'],
            'next_remaining_session_capacity': summary['remaining_session_capacity'],
            'newly_retained_source_membership_count': transition['newly_retained_source_membership_count'],
            'next_pending_supplement_count': after['pending_supplement_count'],
            'next_pending_source_membership_count': after['pending_source_membership_count'],
            'retained_human_decision_audit_present': summary['retained_human_decision_audit_present'],
            'explicitly_deferred_job_count': summary['explicitly_deferred_job_count'],
            'outside_decision_scope_count': summary['outside_decision_scope_count'],
            'verified_byte_count': summary['verified_byte_count'],
        })
        previous = current
    first, last = rows[0], rows[-1]
    sessions = sum(row['new_session_count'] for row in rows)
    require(first['previous_session_count'] + sessions == last['next_session_count']
            and len(adjacency) == len(rows) - 1
            and last['next_session_count'] + last['next_remaining_session_capacity'] == coverage.MAX_SESSIONS,
            'Exact cumulative append history denominator differs')
    result = {
        'format': FORMAT, 'package_count': len(rows), 'adjacent_transition_count': len(adjacency),
        'package_kind_counts': {kind: kinds[kind] for kind in integrity.KINDS},
        'first_previous_portfolio_sha256': first['previous_portfolio_sha256'],
        'last_next_portfolio_sha256': last['next_portfolio_sha256'],
        'first_previous_coverage_sha256': first['previous_coverage_sha256'],
        'last_next_coverage_sha256': last['next_coverage_sha256'],
        'first_previous_session_count': first['previous_session_count'],
        'cumulative_new_session_count': sessions, 'last_next_session_count': last['next_session_count'],
        'last_remaining_session_capacity': last['next_remaining_session_capacity'],
        'cumulative_newly_retained_source_membership_count':
            sum(row['newly_retained_source_membership_count'] for row in rows),
        'last_pending_supplement_count': last['next_pending_supplement_count'],
        'last_pending_source_membership_count': last['next_pending_source_membership_count'],
        'verified_byte_count': total_bytes, 'maximum_inspection_bytes': maximum,
        'packages': rows, 'adjacent_transitions': adjacency,
        'all_retained_packages_individually_integrity_checked': True,
        'all_adjacent_retained_portfolio_coverage_identities_matched': True,
        'all_adjacent_retained_session_prefixes_matched': True,
        'first_previous_session_prefix_not_independently_reproduced': True,
        'history_order_is_explicit_not_independently_verified_chronology': True,
        'private_artifact_digests_included': True, **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private retained append history exceeds report byte budget')
    return result


def page(report, expected, offset, limit):
    lineage._sealed(report, PIN, expected, FORMAT)
    require(all(report.get(key) is False for key in FALSE_FIELDS),
            'Exact nonauthorizing artifact-only append history required')
    count = matrix.integer(report['package_count'], 2, MAX_PACKAGES)
    matrix.integer(offset, 0, count)
    matrix.integer(limit, 1, MAX_PACKAGES)
    require(isinstance(report['packages'], list) and len(report['packages']) == count
            and [row['package_ordinal'] for row in report['packages']] == list(range(1, count + 1)),
            'Exact retained append history package order required')
    end = min(offset + limit, count)
    result = {
        'format': PAGE_FORMAT, 'append_history_sha256': expected,
        'original_package_count': count, 'offset': offset, 'limit': limit,
        'returned_package_count': end - offset, 'remaining_package_count': count - end,
        'next_offset': end if end < count else None,
        'packages': report['packages'][offset:end],
        'first_previous_session_count': report['first_previous_session_count'],
        'cumulative_new_session_count': report['cumulative_new_session_count'],
        'last_next_session_count': report['last_next_session_count'],
        'private_artifact_digests_included': True, **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PAGE_PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private append history page exceeds byte budget')
    return result


def preview(index_path, index_pin, maximum, *, confirmed=False, target=None):
    require(confirmed is True, 'Explicit private retained append history inspection required')
    matrix.integer(maximum, 1, MAX_INPUT_BYTES)
    index_path = Path(index_path)
    raw, value = reviewop._read(index_path, index_pin, MAX_INDEX_BYTES)
    parsed = validate_specification(value, index_pin)
    operator._separate([index_path, *(path for _, path, _, _ in parsed),
                        *([Path(target)] if target is not None else [])])
    entries, retained = [], []
    total = 0
    for kind, path, pin, limit in parsed:
        remaining = maximum - total
        require(remaining > 0, 'Combined retained append history exceeds byte budget')
        root, files, limits = integrity._read(kind, path, min(remaining, limit))
        total += sum(map(len, files.values()))
        entries.append((kind, files, pin, limit))
        retained.append((root, files, limits))
    result = project(entries, maximum)
    for root, files, limits in retained:
        reconcileop._repeat(root, files, limits)
    reviewop._repeat(index_path, raw, MAX_INDEX_BYTES)
    return result


def retain(index_path, index_pin, maximum, *, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact retained append history preview required')
    result = preview(index_path, index_pin, maximum, confirmed=True, target=target)
    require(result[PIN] == expected, 'Original exact artifact-only append history preview changed')
    raw = canonical(result)
    if not verify:
        operator._save(Path(target), raw, MAX_BYTES)
    require(storage._private_bytes(Path(target), MAX_BYTES) == raw,
            'Retained append history differs from exact reproduction')
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('preview', 'export', 'verify', 'page'):
        p = sub.add_parser(name, allow_abbrev=False)
        p.add_argument('--append-history-index', type=Path, required=True)
        p.add_argument('--append-history-index-sha256', required=True)
        p.add_argument('--max-inspection-bytes', type=int, required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if name in ('export', 'verify'):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
        if name == 'page':
            p.add_argument('--history-sha256', required=True)
            p.add_argument('--offset', type=int, default=0)
            p.add_argument('--limit', type=int, default=10)
    a = parser.parse_args(argv)
    try:
        args = a.append_history_index, a.append_history_index_sha256, a.max_inspection_bytes
        if a.operation == 'page':
            require(a.show_private_json, 'Explicit private append history page disclosure required')
            report = preview(*args, confirmed=True)
            result = page(report, a.history_sha256, a.offset, a.limit)
            field = PAGE_PIN
        elif a.operation == 'preview':
            result = preview(*args, confirmed=True)
            field = PIN
        else:
            result = retain(*args, target=a.output, expected=a.expected_sha256,
                            verify=a.operation == 'verify', confirmed=True)
            field = PIN
        print(canonical(result).decode('ascii') if a.show_private_json else result[field])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private retained append history refused; inspect exact package order, receipts and adjacent portfolio transitions.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
