"""Independently reproduce an agreement and retain explicit discrepancy resolution.

The resolver receives no inferred consensus. The original reviewer roster,
preparation, and retained trials are reproduced using the existing agreement
operator. All declarations and outputs remain private; no provider is contacted.
"""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_trial_agreement_operator as retained
from . import task_context_pilot_delivery_advisory_trial_agreement as agree
from . import task_context_pilot_delivery_advisory_trial_resolution as resolve
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

require = resolve.require
canonical = resolve.canonical


def _original(source, selection_path, selection_pin, root, preparation_pin,
              index_path, index_pin, report_path, report_pin, additional=()):
    require(matrix.pin(report_pin), 'Independent retained original agreement digest required')
    report_path = Path(report_path)
    # Protect every additional output/declaration through the same inventory
    # as the original agreement report, rather than only testing top-level paths.
    raw = batch._private_bytes(report_path, agree.MAX_REPORT_BYTES)
    result = retained._values(source, selection_path, selection_pin, root, preparation_pin,
                              index_path, index_pin, target=report_path, additional=additional)
    require(result[agree.PIN] == report_pin and canonical(result) == raw
            and batch._private_bytes(report_path, agree.MAX_REPORT_BYTES) == raw,
            'Original retained agreement differs from exact reviewer reproduction')
    return result


def _template(args, resolver, additional=()):
    report = _original(*args, additional=additional)
    return resolve.template(report, args[-1], resolver)


def preview_template(*args, confirmed=False):
    require(confirmed is True, 'Explicit private discrepancy resolution preparation required')
    return _template(args[:-1], args[-1])


def export_template(*args, confirmed=False):
    require(confirmed is True and matrix.pin(args[-1]), 'Independent discrepancy template preview required')
    params, resolver, target, expected = args[:-3], args[-3], Path(args[-2]), args[-1]
    result = _template(params, resolver, (target,))
    require(result['declaration_bytes_sha256'] == expected, 'Original discrepancy template preview changed')
    operator._save(target, canonical(result['declaration']), resolve.MAX_DECLARATION_BYTES)
    return expected


def _values(args, declaration_path, declaration_pin, target=None):
    raw, value = operator._canonical_file(declaration_path, declaration_pin, resolve.MAX_DECLARATION_BYTES)
    additional = (Path(declaration_path), *((Path(target),) if target is not None else ()))
    report = _original(*args, additional=additional)
    result = resolve.project(report, args[-1], value, declaration_pin)
    require(operator._canonical_file(declaration_path, declaration_pin, resolve.MAX_DECLARATION_BYTES)[0] == raw,
            'Original discrepancy declaration changed during inspection')
    return result


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private discrepancy resolution inspection required')
    return _values(args[:-2], *args[-2:])


def export(*args, confirmed=False):
    require(confirmed is True and matrix.pin(args[-1]), 'Independent discrepancy resolution preview required')
    params, declaration, pin, target, expected = args[:-4], *args[-4:]
    result = _values(params, declaration, pin, target)
    require(result[resolve.PIN] == expected, 'Original discrepancy resolution preview changed')
    operator._save(target, canonical(result), resolve.MAX_REPORT_BYTES)
    return result


def verify(*args, confirmed=False):
    require(confirmed is True and matrix.pin(args[-1]), 'Independent retained discrepancy resolution digest required')
    params, declaration, pin, target, expected = args[:-4], *args[-4:]
    result = _values(params, declaration, pin, target)
    require(result[resolve.PIN] == expected
            and batch._private_bytes(target, resolve.MAX_REPORT_BYTES) == canonical(result),
            'Retained discrepancy resolution differs from exact original sources')
    return result


def _pair(p, flag):
    p.add_argument('--' + flag, type=Path, required=True)
    p.add_argument('--' + flag + '-sha256', required=True)


def _parser():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('preview-template', 'export-template', 'preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        for flag in ('source-index', 'specification', 'attempt-index', 'trial-report',
                     'selection', 'preparation-root', 'reviewer-index', 'agreement-report'):
            _pair(p, flag)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation.endswith('-template'):
            p.add_argument('--resolver-label', required=True)
        else:
            _pair(p, 'declaration')
        if operation.startswith(('export', 'verify')):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    return parser


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    source = (a.source_index, a.source_index_sha256, a.specification, a.specification_sha256,
              a.attempt_index, a.attempt_index_sha256, a.trial_report, a.trial_report_sha256)
    args = (source, a.selection, a.selection_sha256, a.preparation_root, a.preparation_root_sha256,
            a.reviewer_index, a.reviewer_index_sha256, a.agreement_report, a.agreement_report_sha256)
    try:
        if a.operation == 'preview-template':
            result = preview_template(*args, a.resolver_label, confirmed=True)
            pin = result['declaration_bytes_sha256']
        elif a.operation == 'export-template':
            pin = export_template(*args, a.resolver_label, a.output, a.expected_sha256, confirmed=True)
            result = {'declaration_bytes_sha256': pin}
        else:
            args = (*args, a.declaration, a.declaration_sha256)
            if a.operation == 'preview':
                result = preview(*args, confirmed=True)
            else:
                action = export if a.operation == 'export' else verify
                result = action(*args, a.output, a.expected_sha256, confirmed=True)
            pin = result[resolve.PIN]
        print(canonical(result).decode('ascii') if a.show_private_json else pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Discrepancy resolution refused; inspect exact original agreement and declaration custody.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
