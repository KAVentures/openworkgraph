"""Export or verify a private clarification inspection package in one reproduction.

Uses the exact session, human review, trace and dossier selection already
defined by the dedicated commands. Source and output populations are
guarded together. The report is local inspection only.
"""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_dossier_operator as dossierop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_inspection as inspection
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

require = matrix.require
canonical = matrix.canonical


@replay.unchanged_sources
def _material(args, maximum, extras=()):
    context, spec, pin = dossierop._material(*args, extras=extras)
    return inspection._package(context, spec, pin, maximum)


def preview(*args, maximum, confirmed=False):
    require(confirmed is True, 'Explicit private clarification inspection package required')
    return _material(args, maximum)[1]


def retain(*args, maximum, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact private inspection preview required')
    root = clientop._root(Path(target), verify=verify)
    files, receipt = _material(args, maximum, [root])
    require(receipt[inspection.PIN] == expected, 'Original private inspection preview changed')
    if not verify:
        root.mkdir(mode=0o700)
        for name, raw in files.items():
            operator._save(root / name, raw, inspection.LIMITS[name])
    clientop.ws.exact_names(root, tuple(files))
    require(all(storage._private_bytes(root / name, inspection.LIMITS[name]) == raw
                for name, raw in files.items()), 'Retained private inspection package differs from exact reproduction')
    clientop.ws.exact_names(root, tuple(files))
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('preview', 'export', 'verify'):
        p = sub.add_parser(name, allow_abbrev=False)
        dossierop._flags(p)
        p.add_argument('--specification', type=Path, required=True)
        p.add_argument('--specification-sha256', required=True)
        p.add_argument('--max-package-bytes', type=int, required=True)
        if name != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (*dossierop._args(a), a.specification, a.specification_sha256)
        if a.operation == 'preview':
            result = preview(*args, maximum=a.max_package_bytes, confirmed=True)
        else:
            result = retain(*args, maximum=a.max_package_bytes, target=a.output, expected=a.expected_sha256,
                            verify=a.operation == 'verify', confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[inspection.PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private clarification inspection package refused; inspect exact source and selection bindings.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
