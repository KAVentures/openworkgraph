"""Source-reproduced offline review package for explicitly selected history scope."""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_source_history_operator as historyop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_source_history_render as render
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-source-history-review-reproduction.v1'
PIN = 'advisory_customer_pilot_clarification_source_history_review_reproduction_sha256'
RECEIPT = 'private-source-history-review-reproduction.json'
MAX_RECEIPT_BYTES = 64 * 1024
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _reproduce(args, current, expected, extras=()):
    require(matrix.pin(expected), 'Independent exact source history reproduction digest required')
    result = historyop._material(args[0], current, *args[1:], extras)
    require(result[historyop.PIN] == expected, 'Original source history reproduction changed')
    return result


def scope_preview(args, expected, transitions, jobs, mode, *, current=None, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private history review scope selection required')
    value = _reproduce(args, current, expected, [Path(target)] if target is not None else [])
    spec = render.specification(value['source_history'], value['source_history_sha256'], transitions, jobs, mode)
    receipt = {'scope_bytes_sha256': digest(spec), 'source_history_reproduction_sha256': expected,
               'selected_transition_count': len(spec['transition_ordinals']),
               'selected_job_count': len(spec['job_ordinals']), 'disclosure_mode': mode,
               'execution_authorized': False, 'external_distribution_authorized': False}
    return spec, receipt


def scope_retain(args, expected, transitions, jobs, mode, *, current=None, target,
                 expected_scope, verify=False, confirmed=False):
    spec, receipt = scope_preview(args, expected, transitions, jobs, mode, current=current,
                                  target=target, confirmed=confirmed)
    require(matrix.pin(expected_scope) and receipt['scope_bytes_sha256'] == expected_scope,
            'Original explicit history review scope preview changed')
    raw = canonical(spec)
    if not verify:
        operator._save(Path(target), raw, render.MAX_SPEC_BYTES)
    require(storage._private_bytes(Path(target), render.MAX_SPEC_BYTES) == raw,
            'Retained history review scope differs from exact reproduction')
    return receipt


@replay.unchanged_sources
def _material(args, current, expected, scope_path, scope_pin, maximum, extras=()):
    path = Path(scope_path)
    raw, spec = source._read_canonical(path, scope_pin, render.MAX_SPEC_BYTES)
    require(raw == canonical(spec), 'Exact canonical private history review scope bytes required')
    value = _reproduce(args, current, expected, [path, *extras])
    files, rendered = render.project(value['source_history'], value['source_history_sha256'],
                                     spec, scope_pin, maximum)
    require(storage._private_bytes(path, render.MAX_SPEC_BYTES) == raw,
            'Original private history review scope changed during reproduction')
    receipt = {
        'format': FORMAT, 'source_history_reproduction_sha256': expected,
        'source_history_sha256': value['source_history_sha256'], 'scope_bytes_sha256': scope_pin,
        'rendered_package_sha256': rendered[render.PIN],
        'observation_index_bytes_sha256': value['observation_index_bytes_sha256'],
        'disclosure_mode': rendered['disclosure_mode'],
        'rendered_file_count': len(files), 'rendered_total_bytes': sum(map(len, files.values())),
        'source_bound_progress_reproduced_for_each_observation': True,
        'cross_observation_atomic_snapshot_established': False,
        'source_truth_verified': False, 'question_answered': False,
        'original_gate_resolved': False, 'execution_authorized': False,
        'external_distribution_authorized': False,
    }
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    limits = {name: render.LIMITS[name] for name in files if name != RECEIPT}
    limits[RECEIPT] = MAX_RECEIPT_BYTES
    require(all(0 < len(raw) <= limits[name] for name, raw in files.items())
            and sum(map(len, files.values())) <= maximum,
            'Complete source-reproduced private history package exceeds byte budget')
    return files, limits, receipt


def package_preview(args, expected, scope_path, scope_pin, maximum, *, current=None, confirmed=False):
    require(confirmed is True, 'Explicit private source history review package preview required')
    return _material(args, current, expected, scope_path, scope_pin, maximum)[2]


def package_retain(args, expected, scope_path, scope_pin, maximum, *, current=None,
                   target, output_pin, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(output_pin),
            'Independent exact source history review package preview required')
    root = clientop._root(Path(target), verify=verify)
    files, limits, receipt = _material(args, current, expected, scope_path, scope_pin, maximum, [root])
    require(receipt[PIN] == output_pin, 'Original exact source history review package preview changed')
    if not verify:
        root.mkdir(mode=0o700)
        for name, raw in files.items():
            operator._save(root / name, raw, limits[name])
    # Never follow names supplied by a retained receipt. Reconstruct the
    # exact fixed name roster from the independently reproduced source.
    clientop.ws.exact_names(root, tuple(files))
    require(all(storage._private_bytes(root / name, limits[name]) == raw for name, raw in files.items()),
            'Retained private source history review package differs from exact reproduction')
    clientop.ws.exact_names(root, tuple(files))
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('scope-preview', 'scope-export', 'scope-verify',
                 'package-preview', 'package-export', 'package-verify'):
        p = sub.add_parser(name, allow_abbrev=False)
        historyop._flags(p)
        p.add_argument('--reproduction-sha256', required=True)
        if name.startswith('scope-'):
            p.add_argument('--transition', type=int, action='append', required=True)
            p.add_argument('--job', type=int, action='append', required=True)
            p.add_argument('--disclosure-mode', choices=render.MODES, required=True)
        else:
            p.add_argument('--scope', type=Path, required=True)
            p.add_argument('--scope-sha256', required=True)
            p.add_argument('--max-package-bytes', type=int, required=True)
        if name.endswith(('export', 'verify')):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args, current = historyop._arguments(a)
        common = {'current': current, 'confirmed': True}
        expected = a.reproduction_sha256
        if a.operation.startswith('scope-'):
            params = (args, expected, a.transition, a.job, a.disclosure_mode)
            field = 'scope_bytes_sha256'
            if a.operation == 'scope-preview':
                _, result = scope_preview(*params, **common)
            else:
                result = scope_retain(*params, target=a.output, expected_scope=a.expected_sha256,
                                      verify=a.operation == 'scope-verify', **common)
        else:
            params = (args, expected, a.scope, a.scope_sha256, a.max_package_bytes)
            field = PIN
            if a.operation == 'package-preview':
                result = package_preview(*params, **common)
            else:
                result = package_retain(*params, target=a.output, output_pin=a.expected_sha256,
                                        verify=a.operation == 'package-verify', **common)
        print(canonical(result).decode('ascii') if a.show_private_json else result[field])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private history review package refused; inspect exact source history, scope and output bindings.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
