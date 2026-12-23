"""Source-bound inspection and append-only reconciliation of disjoint plans.

Each plan is independently retained against the exact common baseline.
The current index is optional before any returns, otherwise it must
retain the baseline prefix. Appending returns produces a new index and
private package, never edits the baseline or previous current index.

All source material is reproduced locally, with all plan specifications
and output paths in the custody guard. No external service is contacted.
"""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_session_operator as session
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_coverage_operator as coverageop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_continuation_append_operator as appendop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_source_supplement_operator as supplementop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_coverage as coverage
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation as continuation
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio as portfolio
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio_render as dashboard
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_supplement as supplement
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence as evidence
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-continuation-portfolio-package.v1'
PIN = 'advisory_customer_pilot_clarification_continuation_portfolio_package_sha256'
INDEX = 'private-next-coverage-index.json'
COVERAGE = 'private-next-coverage.json'
PORTFOLIO = 'private-continuation-portfolio.json'
TRANSITION = 'private-continuation-portfolio-transition.json'
RECEIPT = 'private-continuation-portfolio-receipt.json'
MAX_RECEIPT_BYTES = 64 * 1024
LIMITS = {INDEX: coverageop.MAX_INDEX_BYTES, COVERAGE: coverage.MAX_BYTES,
          PORTFOLIO: portfolio.MAX_BYTES, TRANSITION: portfolio.MAX_BYTES, RECEIPT: MAX_RECEIPT_BYTES}
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _specifications(bindings):
    require(isinstance(bindings, list) and 2 <= len(bindings) <= portfolio.MAX_PLANS,
            'Explicit bounded independent continuation specification bindings required')
    specifications, files = [], []
    for row in bindings:
        require(isinstance(row, (tuple, list)) and len(row) == 3,
                'Complete exact continuation specification binding required')
        path, spec_pin, plan_pin = row
        path = Path(path)
        require(matrix.pin(plan_pin), 'Independent exact original continuation plan digest required')
        raw, value = source._read_canonical(path, spec_pin, continuation.MAX_SPEC_BYTES)
        specifications.append({'specification': value, 'specification_bytes_sha256': spec_pin,
                               'continuation_sha256': plan_pin})
        files.append((path, raw))
    operator._separate([path for path, _ in files])
    return specifications, files


@replay.unchanged_sources
def _material(base_path, base_index_pin, base_pin, plans, current=None, new_bindings=None, extras=(), *, pending=None, handoff_material=False, review_material=False):
    raw_base, baseline_index = source._read_canonical(base_path, base_index_pin, coverageop.MAX_INDEX_BYTES)
    base_rows, _ = coverageop._index(baseline_index, base_index_pin)
    specifications, plan_files = _specifications(plans)
    protected = [base_path, *[path for path, _ in plan_files], *extras]
    if current is None:
        current_index, current_index_pin, current_pin = baseline_index, base_index_pin, base_pin
    else:
        current_path, current_index_pin, current_pin = current
        raw_current, current_index = source._read_canonical(current_path, current_index_pin, coverageop.MAX_INDEX_BYTES)
        protected.append(current_path)
    current_rows, _ = coverageop._index(current_index, current_index_pin)
    require(current_rows[:len(base_rows)] == base_rows,
            'Current portfolio index must retain the exact baseline binding prefix')
    if new_bindings is None:
        final_index, final_index_pin = current_index, current_index_pin
    else:
        final_index = appendop._combined_index(current_index, new_bindings)
        final_index_pin = digest(final_index)
    operator._separate([Path(path) for path in protected])
    final_report, sources = coverageop._project(final_index, final_index_pin, protected, include_sources=True)
    base_n, current_n = len(base_rows), len(current_rows)
    base_sources = sources[:base_n]
    retained_sources = sources[base_n:current_n]
    new_sources = sources[current_n:]
    baseline = coverage.project(base_sources) if base_n < len(sources) else final_report
    before = coverage.project(sources[:current_n]) if current_n < len(sources) else final_report
    require(baseline[coverage.PIN] == base_pin and before[coverage.PIN] == current_pin,
            'Original portfolio baseline or current coverage digest changed')
    anchor = base_rows[0]
    path, session_raw, _, session_args, _ = session._load(Path(anchor['session_path']), anchor['session_bytes_sha256'])
    question_args, question_pin, _, supplement_spec, _, supplement_path, _, response_path, _ = session_args
    material, requested = supplementop._batch_context(
        question_args, question_pin, [path, supplement_spec, supplement_path, response_path, *protected])
    require(not (handoff_material and review_material), 'Choose one private material projection')
    require(not (handoff_material or review_material) or (pending is None and new_bindings is None),
            'Handoff material cannot append or select a single pending supplement')
    previous = portfolio._project(base_sources, retained_sources, requested, question_pin, material, specifications,
                                  baseline=baseline, current=before,
                                  include_products=pending is not None or handoff_material or review_material)
    if handoff_material or review_material:
        previous, handoff_products = previous
    if pending is not None:
        require(new_bindings is None, 'Pending export cannot append a new session')
        previous, products = previous
        plan_ordinal, supplement_ordinal, expected_portfolio = pending
        require(matrix.pin(expected_portfolio) and previous[portfolio.PIN] == expected_portfolio,
                'Original retained portfolio changed before pending supplement export')
        chosen = portfolio._pending(previous, products, plan_ordinal, supplement_ordinal)
    transition = None
    if new_bindings is None:
        result = previous
    else:
        result = portfolio._project(base_sources, retained_sources + new_sources, requested, question_pin,
                                    material, specifications, baseline=baseline, current=final_report)
        transition = portfolio._transition(previous, result, before, final_report)
    session._repeat(path, session_raw)
    require(storage._private_bytes(Path(base_path), coverageop.MAX_INDEX_BYTES) == raw_base
            and all(storage._private_bytes(p, continuation.MAX_SPEC_BYTES) == raw for p, raw in plan_files),
            'Original baseline coverage index or continuation plans changed')
    if current is not None:
        require(storage._private_bytes(Path(current_path), coverageop.MAX_INDEX_BYTES) == raw_current,
                'Original current coverage index changed')
    if pending is not None:
        return chosen
    if handoff_material or review_material:
        packets = {packet[evidence.PIN]: packet for packet in material[-1]}
        if review_material:
            return previous, handoff_products, packets, material, requested, session_args
        return previous, handoff_products, packets
    return final_index, final_report, result, transition


def preview(*args, current=None, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private continuation portfolio inspection required')
    return _material(*args, current=current, extras=[target] if target is not None else [])[2]


def retain(*args, current=None, target, expected, verify=False, confirmed=False):
    result = preview(*args, current=current, target=target, confirmed=confirmed)
    return source._saved(result, portfolio.PIN, target, expected, portfolio.MAX_BYTES, verify)


def pending_preview(args, portfolio_pin, plan_ordinal, supplement_ordinal, *,
                    current=None, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private pending supplement selection required')
    return _material(*args, current=current, extras=[target] if target is not None else [],
                     pending=(plan_ordinal, supplement_ordinal, portfolio_pin))


def pending_retain(args, portfolio_pin, plan_ordinal, supplement_ordinal, *,
                   current=None, target, expected, private_selection=False, verify=False, confirmed=False):
    selection, result, row = pending_preview(
        args, portfolio_pin, plan_ordinal, supplement_ordinal, current=current,
        target=target, confirmed=confirmed)
    if private_selection:
        require(expected == row['selection_bytes_sha256'], 'Independent exact pending private selection required')
        reviewop._save_value(selection, target, expected, supplement.MAX_SPEC_BYTES, verify)
        return selection
    return source._saved(result, supplement.PIN, target, expected, supplement.MAX_BYTES, verify)


def dashboard_preview(*args, current=None, maximum, confirmed=False):
    require(confirmed is True, 'Explicit private portfolio dashboard inspection required')
    result = _material(*args, current=current)[2]
    return dashboard.project(result, maximum)[1]


def dashboard_retain(*args, current=None, maximum, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private portfolio dashboard preview required')
    root = clientop._root(Path(target), verify=verify)
    result = _material(*args, current=current, extras=[root])[2]
    files, receipt = dashboard.project(result, maximum)
    require(receipt[dashboard.PIN] == expected, 'Original private portfolio dashboard preview changed')
    if not verify:
        root.mkdir(mode=0o700)
        for name, raw in files.items():
            operator._save(root / name, raw, dashboard.LIMITS[name])
    clientop.ws.exact_names(root, tuple(files))
    require(all(storage._private_bytes(root / name, dashboard.LIMITS[name]) == raw for name, raw in files.items()),
            'Retained private portfolio dashboard differs from exact reproduction')
    clientop.ws.exact_names(root, tuple(files))
    return receipt


def _package(index, combined, result, transition):
    require(transition is not None and transition['current_portfolio_sha256'] == result[portfolio.PIN]
            and result['current_coverage_sha256'] == combined[coverage.PIN],
            'Exact private portfolio transition required for package')
    values = {INDEX: index, COVERAGE: combined, PORTFOLIO: result, TRANSITION: transition}
    files = {name: canonical(value) for name, value in values.items()}
    receipt = {'format': FORMAT, 'baseline_coverage_sha256': result['baseline_coverage_sha256'],
               'previous_coverage_sha256': transition['previous_coverage_sha256'],
               'current_coverage_sha256': combined[coverage.PIN],
               'previous_portfolio_sha256': transition['previous_portfolio_sha256'],
               'current_portfolio_sha256': result[portfolio.PIN],
               'transition_sha256': transition[portfolio.TRANSITION_PIN],
               'next_coverage_index_bytes_sha256': digest(index),
               'plan_count': result['plan_count'], 'new_session_count': transition['new_session_count'],
               'newly_retained_source_membership_count': transition['newly_retained_source_membership_count'],
               'remaining_pending_supplement_count': result['pending_supplement_count'],
               'remaining_pending_source_membership_count': result['pending_source_membership_count'],
               'files': [{'name': name, 'byte_count': len(files[name]), 'bytes_sha256': digest(value)}
                         for name, value in values.items()],
               'private_source_paths_included_in_index': True,
               'previous_index_modified': False, 'retained_arrival_order_preserved': True,
               'atomic_source_snapshot_established': False, 'source_truth_verified': False,
               'question_answered': False, 'original_gate_resolved': False,
               'execution_authorized': False, 'external_distribution_authorized': False}
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    require(all(0 < len(raw) <= LIMITS[name] for name, raw in files.items()),
            'Private portfolio transition package exceeds artifact byte limit')
    return files, receipt


def _append_material(args, bindings, previous_pin, current=None, extras=()):
    require(matrix.pin(previous_pin), 'Independent exact prior portfolio report digest required')
    material = _material(*args, current=current, new_bindings=bindings, extras=extras)
    require(material[-1]['previous_portfolio_sha256'] == previous_pin,
            'Original retained previous portfolio changed')
    return material


def append_preview(args, bindings, previous_pin, *, current=None, confirmed=False):
    require(confirmed is True, 'Explicit private portfolio append preview required')
    return _package(*_append_material(args, bindings, previous_pin, current))[1]


def append_retain(args, bindings, previous_pin, *, current=None, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private portfolio append preview required')
    root = clientop._root(Path(target), verify=verify)
    files, receipt = _package(*_append_material(args, bindings, previous_pin, current, [root]))
    require(receipt[PIN] == expected, 'Original private portfolio append preview changed')
    if not verify:
        root.mkdir(mode=0o700)
        for name, raw in files.items():
            operator._save(root / name, raw, LIMITS[name])
    clientop.ws.exact_names(root, tuple(files))
    require(all(storage._private_bytes(root / name, LIMITS[name]) == raw for name, raw in files.items()),
            'Retained private portfolio append package differs from exact reproduction')
    clientop.ws.exact_names(root, tuple(files))
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('preview', 'export', 'verify', 'append-preview', 'append-export', 'append-verify',
                 'pending-preview', 'pending-export', 'pending-verify',
                 'pending-selection-preview', 'pending-selection-export', 'pending-selection-verify',
                 'dashboard-preview', 'dashboard-export', 'dashboard-verify'):
        p = sub.add_parser(name, allow_abbrev=False)
        p.add_argument('--baseline-coverage-index', type=Path, required=True)
        p.add_argument('--baseline-coverage-index-sha256', required=True)
        p.add_argument('--baseline-coverage-sha256', required=True)
        p.add_argument('--current-coverage-index', type=Path)
        p.add_argument('--current-coverage-index-sha256')
        p.add_argument('--current-coverage-sha256')
        p.add_argument('--plan', nargs=3, action='append', required=True,
                       metavar=('SPECIFICATION', 'SPECIFICATION_SHA256', 'CONTINUATION_SHA256'))
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if name.startswith('dashboard-'):
            p.add_argument('--max-package-bytes', type=int, required=True)
        if name.startswith('pending-'):
            p.add_argument('--portfolio-sha256', required=True)
            p.add_argument('--plan-ordinal', type=int, required=True)
            p.add_argument('--supplement-ordinal', type=int, required=True)
        if name.startswith('append-'):
            p.add_argument('--previous-portfolio-sha256', required=True)
            p.add_argument('--session-binding', nargs=len(coverageop.FIELDS), action='append', required=True,
                           metavar=('SESSION', 'SESSION_SHA256', 'DECLARATION', 'DECLARATION_SHA256',
                                    'REASON_INDEX', 'REASON_INDEX_SHA256', 'REVIEW_SHA256',
                                    'TRACE_SPEC', 'TRACE_SPEC_SHA256', 'TRACE_SHA256'))
        if name.endswith(('export', 'verify')):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (a.baseline_coverage_index, a.baseline_coverage_index_sha256, a.baseline_coverage_sha256, a.plan)
        current = (a.current_coverage_index, a.current_coverage_index_sha256, a.current_coverage_sha256)
        require(all(value is None for value in current) or all(value is not None for value in current),
                'Supply all current portfolio coverage bindings or none')
        current = current if current[0] is not None else None
        if a.operation.startswith('dashboard-'):
            field = dashboard.PIN
            if a.operation == 'dashboard-preview':
                result = dashboard_preview(*args, current=current, maximum=a.max_package_bytes, confirmed=True)
            else:
                result = dashboard_retain(*args, current=current, maximum=a.max_package_bytes,
                                          target=a.output, expected=a.expected_sha256,
                                          verify=a.operation == 'dashboard-verify', confirmed=True)
            print(canonical(result).decode('ascii') if a.show_private_json else result[field])
            return 0
        if a.operation.startswith('pending-'):
            private_selection = a.operation.startswith('pending-selection-')
            params = (args, a.portfolio_sha256, a.plan_ordinal, a.supplement_ordinal)
            if a.operation.endswith('preview'):
                selection, payload, row = pending_preview(*params, current=current, confirmed=True)
                result = selection if private_selection else payload
            else:
                result = pending_retain(*params, current=current, target=a.output, expected=a.expected_sha256,
                                        private_selection=private_selection,
                                        verify=a.operation.endswith('verify'), confirmed=True)
            print(canonical(result).decode('ascii') if a.show_private_json
                  else digest(result) if private_selection else result[supplement.PIN])
            return 0
        if a.operation.startswith('append-'):
            field = PIN
            if a.operation == 'append-preview':
                result = append_preview(args, a.session_binding, a.previous_portfolio_sha256,
                                        current=current, confirmed=True)
            else:
                result = append_retain(args, a.session_binding, a.previous_portfolio_sha256,
                                       current=current, target=a.output, expected=a.expected_sha256,
                                       verify=a.operation == 'append-verify', confirmed=True)
        else:
            field = portfolio.PIN
            if a.operation == 'preview':
                result = preview(*args, current=current, confirmed=True)
            else:
                result = retain(*args, current=current, target=a.output, expected=a.expected_sha256,
                                verify=a.operation == 'verify', confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[field])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private continuation portfolio refused; inspect exact baseline, plan and session bindings.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
