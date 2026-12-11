"""Apply explicit frozen pilot criteria to independently reproduced private evidence.

This is a local descriptive decision aid. It never approves deployment,
chooses a provider, contacts a provider, or changes the original review.
"""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_trial_query_operator as trial_query
from . import task_context_pilot_delivery_advisory_investigation_worklist_trial_resolution_operator as retained
from . import task_context_pilot_delivery_advisory_trial_policy as policy
from . import task_context_pilot_delivery_advisory_trial_resolution as resolve
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

require = policy.require
canonical = policy.canonical


def _optional_declaration(path, expected):
    require((path is None) == (expected is None), 'Complete optional resolution declaration custody required')
    if path is None:
        return None, None
    return operator._canonical_file(Path(path), expected, resolve.MAX_DECLARATION_BYTES)


def _values(source, selection_path, selection_pin, root, preparation_pin, reviewer_index, reviewer_index_pin,
            agreement_path, agreement_pin, policy_path, policy_pin,
            resolution_path=None, resolution_pin=None, target=None, additional=()):
    require(isinstance(source, (tuple, list)) and len(source) == 8,
            'Exact trial source, specification, attempt index and trial report required')
    require(all(matrix.pin(pin) for pin in source[1::2]), 'Independent exact original trial source digests required')
    spec_path, spec_pin, report_path, report_pin = source[2], source[3], source[6], source[7]
    spec_raw, spec, report_raw, report = trial_query._report(spec_path, spec_pin, report_path, report_pin)
    raw, declared = operator._canonical_file(policy_path, policy_pin, policy.MAX_SPEC_BYTES)
    policy.validate(spec, spec_pin, declared, policy_pin)
    resolution_raw, resolution = _optional_declaration(resolution_path, resolution_pin)
    protected = (Path(policy_path), *((Path(resolution_path),) if resolution_path is not None else ()),
                 *((Path(target),) if target is not None else ()), *(Path(path) for path in additional))
    agreement = retained._original(source, selection_path, selection_pin, root, preparation_pin,
                                   reviewer_index, reviewer_index_pin, agreement_path, agreement_pin,
                                   additional=protected)
    result = policy.project(spec, spec_pin, report, report_pin, agreement, agreement_pin,
                            resolution, resolution_pin, declared, policy_pin)
    require(trial_query._report(spec_path, spec_pin, report_path, report_pin) == (spec_raw, spec, report_raw, report)
            and operator._canonical_file(policy_path, policy_pin, policy.MAX_SPEC_BYTES)[0] == raw
            and _optional_declaration(resolution_path, resolution_pin) == (resolution_raw, resolution),
            'Original policy, trial report or resolution declaration changed during inspection')
    return result


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private pilot criteria inspection required')
    return _values(*args)


def export(*args, confirmed=False):
    require(confirmed is True and matrix.pin(args[-1]), 'Independent pilot criteria preview required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[policy.PIN] == expected, 'Original pilot criteria preview changed')
    operator._save(target, canonical(result), policy.MAX_REPORT_BYTES)
    return result


def verify(*args, confirmed=False):
    require(confirmed is True and matrix.pin(args[-1]), 'Independent retained pilot criteria digest required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[policy.PIN] == expected
            and batch._private_bytes(target, policy.MAX_REPORT_BYTES) == canonical(result),
            'Retained pilot criteria differs from exact original sources')
    return result


def _pair(p, flag, required=True):
    p.add_argument('--' + flag, type=Path, required=required)
    p.add_argument('--' + flag + '-sha256', required=required)


def _parser():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        for flag in ('source-index', 'specification', 'attempt-index', 'trial-report',
                     'selection', 'preparation-root', 'reviewer-index', 'agreement-report', 'criteria'):
            _pair(p, flag)
        _pair(p, 'resolution-declaration', required=False)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    return parser


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    source = (a.source_index, a.source_index_sha256, a.specification, a.specification_sha256,
              a.attempt_index, a.attempt_index_sha256, a.trial_report, a.trial_report_sha256)
    args = (source, a.selection, a.selection_sha256, a.preparation_root, a.preparation_root_sha256,
            a.reviewer_index, a.reviewer_index_sha256, a.agreement_report, a.agreement_report_sha256,
            a.criteria, a.criteria_sha256, a.resolution_declaration, a.resolution_declaration_sha256)
    try:
        if a.operation == 'preview':
            result = preview(*args, confirmed=True)
        else:
            action = export if a.operation == 'export' else verify
            result = action(*args, a.output, a.expected_sha256, confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[policy.PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Pilot criteria refused; inspect exact frozen trial, agreement and policy custody.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
