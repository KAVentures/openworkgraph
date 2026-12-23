"""Source-bound append from a retained fresh human decision package.

Independently reproduce the previous decision, both lineages, fresh
decision selection, and complete refresh package. The ordinary append
uses the current lineage only. Every original input remains unchanged;
the output preserves the standard append artifacts plus an exact audit
linking both observations and the explicit fresh decision.
"""
import argparse
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio_operator as portfolioop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_reconcile_operator as reconcileop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_operator as lineageop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_append_operator as originop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_refresh_operator as refreshop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_refresh as refresh
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_refresh_append as audit
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-lineage-refresh-append-package.v1'
PIN = 'advisory_customer_pilot_clarification_lineage_refresh_append_package_sha256'
AUDIT = 'private-lineage-refresh-append-audit.json'
RECEIPT = 'private-lineage-refresh-append-receipt.json'
MAX_RECEIPT_BYTES = 128 * 1024
MAX_PACKAGE_BYTES = 256 * 1024 * 1024
LIMITS = {**lineageop.LIMITS, AUDIT: audit.MAX_BYTES, RECEIPT: MAX_RECEIPT_BYTES}
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _assemble(status, selection, selection_pin, result, refresh_receipt,
              current, ordinary, ordinary_pin, material, new_args, append_maximum, maximum):
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    require(refresh_receipt['append_selection_available'] is True
            and refresh_receipt['selected_job_count'] > 0
            and refresh_receipt['decision_refresh_sha256'] == status[refresh.PIN]
            and refresh_receipt['refresh_selection_bytes_sha256'] == selection_pin
            and refresh_receipt['refresh_result_sha256'] == result[refresh.RESULT_PIN]
            and refresh_receipt['ordinary_lineage_selection_bytes_sha256'] == ordinary_pin,
            'Exact retained refresh receipt with explicit nonempty append selection required')
    standard, standard_receipt = lineageop._package(current, ordinary, ordinary_pin, material,
                                                     new_args[1], new_args[3], append_maximum)
    _, _, next_portfolio, transition = material
    report = audit.project(status, status[refresh.PIN], selection, selection_pin, result,
                           result[refresh.RESULT_PIN], refresh_receipt[refreshop.PIN],
                           current, current[lineage.PIN], ordinary, ordinary_pin, next_portfolio, transition)
    require(report['new_session_count'] == standard_receipt['new_session_count']
            and report['previous_portfolio_sha256'] == standard_receipt['previous_portfolio_sha256']
            and report['next_portfolio_sha256'] == standard_receipt['current_portfolio_sha256'],
            'Exact refresh custody audit and ordinary append receipt differ')
    files = {**standard, AUDIT: canonical(report)}
    receipt = {
        'format': FORMAT, 'original_decision_source_bytes_sha256':
            refresh_receipt['original_decision_source_bytes_sha256'],
        'original_decision_package_sha256': report['original_decision_package_sha256'],
        'original_refresh_package_sha256': refresh_receipt[refreshop.PIN],
        'previous_trace_lineage_sha256': report['previous_trace_lineage_sha256'],
        'current_trace_lineage_sha256': report['current_trace_lineage_sha256'],
        'decision_refresh_sha256': report['decision_refresh_sha256'],
        'refresh_selection_bytes_sha256': selection_pin, 'refresh_result_sha256': result[refresh.RESULT_PIN],
        'ordinary_lineage_selection_bytes_sha256': ordinary_pin,
        'ordinary_lineage_append_package_sha256': standard_receipt[lineageop.PIN],
        'refresh_append_audit_sha256': report[audit.PIN],
        'previous_portfolio_sha256': report['previous_portfolio_sha256'],
        'next_portfolio_sha256': report['next_portfolio_sha256'],
        'next_coverage_index_bytes_sha256': standard_receipt['next_coverage_index_bytes_sha256'],
        'next_coverage_sha256': report['next_coverage_sha256'],
        'portfolio_transition_sha256': report['portfolio_transition_sha256'],
        'new_session_count': report['new_session_count'],
        'explicitly_deferred_job_count': report['explicitly_deferred_job_count'],
        'outside_previous_scope_count': report['outside_previous_scope_count'],
        'selection_relation_counts': report['selection_relation_counts'],
        'maximum_append_bytes': append_maximum, 'maximum_package_bytes': maximum,
        'payload_byte_count': sum(map(len, files.values())),
        'files': [{'name': name, 'byte_count': len(raw), 'bytes_sha256': sha256(raw).hexdigest()}
                  for name, raw in sorted(files.items())],
        'original_decision_and_refresh_source_reproduced': True,
        'authoritative_portfolio_transition_reproduced': True,
        'ordinary_append_artifacts_preserved': True,
        **dict.fromkeys(audit.FALSE_FIELDS, False),
    }
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    require(set(files) == set(LIMITS) and all(0 < len(raw) <= LIMITS[name] for name, raw in files.items())
            and sum(map(len, files.values())) <= maximum,
            'Complete private refresh append package exceeds byte budget')
    return files, receipt


@replay.unchanged_sources
def _material(old_args, new_args, current, old_latest, new_latest, source_path, source_pin,
              refresh_root, refresh_package_pin, selection_path, selection_pin, refresh_maximum,
              append_maximum, maximum, extras=()):
    require(matrix.pin(refresh_package_pin), 'Independent exact original retained refresh package digest required')
    source_path, selection_path = Path(source_path), Path(selection_path)
    root = clientop._root(Path(refresh_root), verify=True)
    protected = [root, selection_path, *extras]
    operator._separate([source_path, *protected])
    source_raw, descriptor = reviewop._read(source_path, source_pin, originop.MAX_SPEC_BYTES)
    _, _, _, _, _, original_paths = originop.validate_specification(descriptor, source_pin)
    operator._separate([source_path, *original_paths, *protected])
    selection_raw, selection = reviewop._read(selection_path, selection_pin, refresh.MAX_SPEC_BYTES)
    next_lineage, status, repeated = refreshop._context(
        old_args, new_args, current, old_latest, new_latest, source_path, source_pin, protected)
    result, ordinary = refresh.resolve(status, status[refresh.PIN], next_lineage,
                                       next_lineage[lineage.PIN], selection, selection_pin)
    require(ordinary is not None, 'Deferred-only refresh cannot produce an append')
    ordinary_pin = digest(ordinary)
    refresh_files, refresh_limits, refresh_receipt = refreshop._package(
        status, selection, selection_pin, result, ordinary, source_pin, refresh_maximum)
    require(refresh_receipt[refreshop.PIN] == refresh_package_pin
            and refresh_receipt['ordinary_lineage_selection_bytes_sha256'] == ordinary_pin,
            'Original retained refresh package differs from exact reproduction')
    reconcileop._repeat(root, refresh_files, refresh_limits)
    history, history_pin, index, index_pin, portfolio_pin = new_args
    lineage_status, bindings, _, portfolio_args, latest_current, lineage_inputs = lineageop._context(
        history, current, history_pin, index, index_pin, new_latest, portfolio_pin,
        [source_path, *original_paths, *protected])
    require(lineage_status == next_lineage,
            'Current source lineage changed after original refresh package reproduction')
    chosen = lineage.validate_selection(lineage_status, lineage_status[lineage.PIN], ordinary, ordinary_pin)
    selected = [bindings[row['package_ordinal'], row['job_ordinal']] for row in chosen]
    material = portfolioop._append_material(portfolio_args, selected, portfolio_pin, latest_current,
                                            [Path(index), Path(history[6]), source_path,
                                             *original_paths, *protected])
    files, receipt = _assemble(status, selection, selection_pin, result, refresh_receipt,
                               lineage_status, ordinary, ordinary_pin, material, new_args,
                               append_maximum, maximum)
    lineageop._repeat(*lineage_inputs)
    refreshop._repeat(*repeated)
    reconcileop._repeat(root, refresh_files, refresh_limits)
    reviewop._repeat(source_path, source_raw, originop.MAX_SPEC_BYTES)
    reviewop._repeat(selection_path, selection_raw, refresh.MAX_SPEC_BYTES)
    return files, receipt


def preview(old_args, new_args, source_path, source_pin, refresh_root, refresh_package_pin,
            selection_path, selection_pin, refresh_maximum, append_maximum, maximum, *,
            current=None, old_latest=None, new_latest=None, confirmed=False):
    require(confirmed is True, 'Explicit private refreshed human decision append preview required')
    return _material(old_args, new_args, current, old_latest, new_latest, source_path, source_pin,
                     refresh_root, refresh_package_pin, selection_path, selection_pin,
                     refresh_maximum, append_maximum, maximum)[1]


def retain(old_args, new_args, source_path, source_pin, refresh_root, refresh_package_pin,
           selection_path, selection_pin, refresh_maximum, append_maximum, maximum, *,
           current=None, old_latest=None, new_latest=None, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected),
            'Independent exact private refreshed decision append preview required')
    root = clientop._root(Path(target), verify=verify)
    files, receipt = _material(old_args, new_args, current, old_latest, new_latest, source_path,
                               source_pin, refresh_root, refresh_package_pin, selection_path, selection_pin,
                               refresh_maximum, append_maximum, maximum, [root])
    require(receipt[PIN] == expected, 'Original exact refresh append custody preview changed')
    if not verify:
        root.mkdir(mode=0o700)
        for name, raw in files.items():
            operator._save(root / name, raw, LIMITS[name])
    reconcileop._repeat(root, files, LIMITS)
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('preview', 'export', 'verify'):
        p = sub.add_parser(name, allow_abbrev=False)
        refreshop._flags(p)
        p.add_argument('--refresh-package', type=Path, required=True)
        p.add_argument('--refresh-package-sha256', required=True)
        p.add_argument('--refresh-selection', type=Path, required=True)
        p.add_argument('--refresh-selection-sha256', required=True)
        p.add_argument('--max-refresh-package-bytes', type=int, required=True)
        p.add_argument('--max-append-bytes', type=int, required=True)
        p.add_argument('--max-package-bytes', type=int, required=True)
        if name != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        old, new, current, old_latest, new_latest = refreshop._arguments(a)
        params = (old, new, a.decision_source, a.decision_source_sha256,
                  a.refresh_package, a.refresh_package_sha256, a.refresh_selection,
                  a.refresh_selection_sha256, a.max_refresh_package_bytes,
                  a.max_append_bytes, a.max_package_bytes)
        common = {'current': current, 'old_latest': old_latest, 'new_latest': new_latest, 'confirmed': True}
        result = (preview(*params, **common) if a.operation == 'preview'
                  else retain(*params, target=a.output, expected=a.expected_sha256,
                              verify=a.operation == 'verify', **common))
        print(canonical(result).decode('ascii') if a.show_private_json else result[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private refresh append refused; inspect exact previous decision, refresh and current lineage.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
