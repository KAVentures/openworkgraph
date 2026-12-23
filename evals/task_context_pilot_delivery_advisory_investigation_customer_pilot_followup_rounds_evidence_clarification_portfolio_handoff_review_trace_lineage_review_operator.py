"""Source-reproduced offline review and explicit decision import.

All review exports and imports revalidate the independently current
lineage. Review files are immutable; the human declaration is separate.
The result may contain an ordinary lineage selection for later
independent append, but never modifies the previous coverage index.
"""
import argparse
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_source_history_operator as historyop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_operator as lineageop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_reconcile_operator as reconcileop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review as review
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_render as render
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision as decision
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-lineage-decision-package.v1'
PIN = 'advisory_customer_pilot_clarification_lineage_decision_package_sha256'
RESULT = 'private-lineage-decision-result.json'
SELECTION = 'private-lineage-append-selection.json'
RECEIPT = 'private-lineage-decision-receipt.json'
MAX_RECEIPT_BYTES = 64 * 1024
MAX_PACKAGE_BYTES = 4 * 1024 * 1024
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _read(path, pin, maximum):
    path = Path(path)
    raw, value = source._read_canonical(path, pin, maximum)
    require(raw == canonical(value), 'Exact canonical private review input required')
    return raw, value


def _repeat(path, raw, maximum):
    require(storage._private_bytes(Path(path), maximum) == raw,
            'Retained private review input changed during reproduction')


def _lineage(args, current, latest, extras):
    history, history_pin, index, index_pin, portfolio_pin = args
    status, _, _, _, _, inputs = lineageop._context(
        history, current, history_pin, index, index_pin, latest, portfolio_pin, extras)
    return status, inputs


def scope_preview(args, lineage_pin, jobs, mode, *, current=None, latest=None, confirmed=False, target=None):
    require(confirmed is True, 'Explicit private scoped lineage review required')
    status, inputs = _lineage(args, current, latest, [Path(target)] if target is not None else [])
    spec = review.scope(status, lineage_pin, jobs, mode)
    pin = digest(spec)
    result = review.project(status, lineage_pin, spec, pin)
    lineageop._repeat(*inputs)
    return spec, {'scope_bytes_sha256': pin, 'trace_lineage_sha256': lineage_pin,
                  'scoped_view_sha256': result[review.PIN], 'disclosure_mode': mode,
                  'selected_prepared_job_count': result['selected']['prepared_job_count'],
                  'omitted_prepared_job_count': result['omitted']['prepared_job_count'],
                  'execution_authorized': False, 'external_distribution_authorized': False}


def scope_retain(*args, current=None, latest=None, target, expected, verify=False, confirmed=False):
    spec, receipt = scope_preview(*args, current=current, latest=latest, target=target, confirmed=confirmed)
    require(matrix.pin(expected) and receipt['scope_bytes_sha256'] == expected,
            'Original exact private review scope preview changed')
    raw = canonical(spec)
    if not verify:
        operator._save(Path(target), raw, review.MAX_SCOPE_BYTES)
    _repeat(target, raw, review.MAX_SCOPE_BYTES)
    return receipt


@replay.unchanged_sources
def _review(args, current, latest, scope_path, scope_pin, maximum, extras=()):
    path = Path(scope_path)
    raw, scope = _read(path, scope_pin, review.MAX_SCOPE_BYTES)
    status, inputs = _lineage(args, current, latest, [path, *extras])
    files, limits, receipt = render.package(status, status[lineage.PIN], scope, scope_pin, maximum)
    _repeat(path, raw, review.MAX_SCOPE_BYTES)
    lineageop._repeat(*inputs)
    return files, limits, receipt, status, scope, (path, raw, inputs)


def review_preview(args, scope_path, scope_pin, maximum, *, current=None, latest=None, confirmed=False):
    require(confirmed is True, 'Explicit private offline lineage review required')
    return _review(args, current, latest, scope_path, scope_pin, maximum)[2]


def review_retain(args, scope_path, scope_pin, maximum, *, current=None, latest=None, target,
                  expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact review package preview required')
    root = clientop._root(Path(target), verify=verify)
    files, limits, receipt, _, _, _ = _review(args, current, latest, scope_path, scope_pin, maximum, [root])
    require(receipt[render.PIN] == expected, 'Original exact review package preview changed')
    if not verify:
        root.mkdir(mode=0o700)
        for name, raw in files.items():
            operator._save(root / name, raw, limits[name])
    reconcileop._repeat(root, files, limits)
    return receipt


def _decision_package(result, selection, declaration_pin, review_pin, maximum):
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    require(result['append_selection_available'] is (selection is not None),
            'Exact private decision selection availability differs')
    files = {RESULT: canonical(result)}
    limits = {RESULT: decision.MAX_BYTES, RECEIPT: MAX_RECEIPT_BYTES}
    if selection is not None:
        require(digest(selection) == result['ordinary_lineage_selection_bytes_sha256'],
                'Exact ordinary lineage selection identity differs')
        files[SELECTION] = canonical(selection)
        limits[SELECTION] = lineage.MAX_SPEC_BYTES
    receipt = {
        'format': FORMAT, 'review_package_sha256': review_pin,
        'human_declaration_bytes_sha256': declaration_pin,
        'decision_result_sha256': result[decision.PIN],
        'ordinary_lineage_selection_bytes_sha256': result['ordinary_lineage_selection_bytes_sha256'],
        'append_selection_available': selection is not None,
        'selected_job_count': result['selected_job_count'],
        'explicitly_deferred_job_count': result['explicitly_deferred_job_count'],
        'omitted_prepared_job_count': result['omitted_prepared_job_count'],
        'maximum_package_bytes': maximum, 'payload_byte_count': sum(map(len, files.values())),
        'files': [{'name': name, 'byte_count': len(raw), 'bytes_sha256': sha256(raw).hexdigest()}
                  for name, raw in sorted(files.items())],
        'source_lineage_reproduced': True, 'original_review_package_reproduced': True,
        'atomic_source_snapshot_established': False,
        **dict.fromkeys(decision.FALSE_FIELDS, False),
    }
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    require(set(files) == set(limits) and all(0 < len(raw) <= limits[name] for name, raw in files.items())
            and sum(map(len, files.values())) <= maximum,
            'Complete private decision package exceeds byte budget')
    return files, limits, receipt


def _decision(args, current, latest, scope_path, scope_pin, review_root, review_pin, review_maximum,
              declaration_path, declaration_pin, maximum, extras=()):
    require(matrix.pin(review_pin), 'Independent exact retained review package digest required')
    review_root = clientop._root(Path(review_root), verify=True)
    declaration_path = Path(declaration_path)
    raw, value = _read(declaration_path, declaration_pin, decision.MAX_DECLARATION_BYTES)
    files, limits, receipt, status, scope, inputs = _review(
        args, current, latest, scope_path, scope_pin, review_maximum,
        [review_root, declaration_path, *extras])
    require(receipt[render.PIN] == review_pin and receipt['blank_decision_template_included'] is True
            and render.TEMPLATE in files,
            'Exact identity review package with independently retained blank template required')
    reconcileop._repeat(review_root, files, limits)
    template_pin = receipt['decision_template_bytes_sha256']
    require(sha256(files[render.TEMPLATE]).hexdigest() == template_pin,
            'Original blank decision template bytes differ')
    result, selection = decision.project(status, status[lineage.PIN], scope, scope_pin,
                                         template_pin, value, declaration_pin)
    package = _decision_package(result, selection, declaration_pin, review_pin, maximum)
    _repeat(declaration_path, raw, decision.MAX_DECLARATION_BYTES)
    _repeat(inputs[0], inputs[1], review.MAX_SCOPE_BYTES)
    lineageop._repeat(*inputs[2])
    reconcileop._repeat(review_root, files, limits)
    return package


def decision_preview(args, scope_path, scope_pin, review_root, review_pin, review_maximum,
                     declaration_path, declaration_pin, maximum, *, current=None, latest=None, confirmed=False):
    require(confirmed is True, 'Explicit private human decision import required')
    return _decision(args, current, latest, scope_path, scope_pin, review_root, review_pin, review_maximum,
                     declaration_path, declaration_pin, maximum)[2]


def decision_retain(args, scope_path, scope_pin, review_root, review_pin, review_maximum,
                    declaration_path, declaration_pin, maximum, *, current=None, latest=None, target,
                    expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact private decision preview required')
    root = clientop._root(Path(target), verify=verify)
    files, limits, receipt = _decision(
        args, current, latest, scope_path, scope_pin, review_root, review_pin, review_maximum,
        declaration_path, declaration_pin, maximum, [root])
    require(receipt[PIN] == expected, 'Original exact private decision preview changed')
    if not verify:
        root.mkdir(mode=0o700)
        for name, raw in files.items():
            operator._save(root / name, raw, limits[name])
    reconcileop._repeat(root, files, limits)
    return receipt


def _flags(parser):
    historyop._flags(parser)
    parser.add_argument('--reproduction-sha256', required=True)
    parser.add_argument('--trace-package-index', type=Path, required=True)
    parser.add_argument('--trace-package-index-sha256', required=True)
    parser.add_argument('--latest-coverage-index', type=Path)
    parser.add_argument('--latest-coverage-index-sha256')
    parser.add_argument('--latest-coverage-sha256')
    parser.add_argument('--latest-portfolio-sha256', required=True)


def _arguments(a):
    history, current = historyop._arguments(a)
    latest = (a.latest_coverage_index, a.latest_coverage_index_sha256, a.latest_coverage_sha256)
    require(all(value is None for value in latest) or all(value is not None for value in latest),
            'Supply all latest coverage bindings or none')
    return ((history, a.reproduction_sha256, a.trace_package_index,
             a.trace_package_index_sha256, a.latest_portfolio_sha256),
            current, latest if latest[0] is not None else None)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for family in ('scope', 'review', 'decision'):
        for operation in ('preview', 'export', 'verify'):
            p = sub.add_parser(family + '-' + operation, allow_abbrev=False)
            _flags(p)
            if family == 'scope':
                p.add_argument('--lineage-sha256', required=True)
                p.add_argument('--job', type=int, action='append', required=True)
                p.add_argument('--mode', choices=review.MODES, required=True)
            else:
                p.add_argument('--scope', type=Path, required=True)
                p.add_argument('--scope-sha256', required=True)
                p.add_argument('--max-review-bytes', type=int, required=True)
            if family == 'decision':
                p.add_argument('--review-package', type=Path, required=True)
                p.add_argument('--review-package-sha256', required=True)
                p.add_argument('--declaration', type=Path, required=True)
                p.add_argument('--declaration-sha256', required=True)
                p.add_argument('--max-decision-bytes', type=int, required=True)
            if operation != 'preview':
                p.add_argument('--output', type=Path, required=True)
                p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args, current, latest = _arguments(a)
        family, operation = a.operation.split('-')
        common = {'current': current, 'latest': latest, 'confirmed': True}
        retention = ({'target': a.output, 'expected': a.expected_sha256, 'verify': operation == 'verify'}
                     if operation != 'preview' else {})
        if family == 'scope':
            params = (args, a.lineage_sha256, a.job, a.mode)
            field = 'scope_bytes_sha256'
            if operation == 'preview':
                _, result = scope_preview(*params, **common)
            else:
                result = scope_retain(*params, **common, **retention)
        elif family == 'review':
            params = (args, a.scope, a.scope_sha256, a.max_review_bytes)
            field = render.PIN
            result = (review_preview(*params, **common) if operation == 'preview'
                      else review_retain(*params, **common, **retention))
        else:
            params = (args, a.scope, a.scope_sha256, a.review_package, a.review_package_sha256,
                      a.max_review_bytes, a.declaration, a.declaration_sha256, a.max_decision_bytes)
            field = PIN
            result = (decision_preview(*params, **common) if operation == 'preview'
                      else decision_retain(*params, **common, **retention))
        print(canonical(result).decode('ascii') if a.show_private_json else result[field])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private scoped lineage review refused; inspect exact source, scope, review and decision bindings.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
