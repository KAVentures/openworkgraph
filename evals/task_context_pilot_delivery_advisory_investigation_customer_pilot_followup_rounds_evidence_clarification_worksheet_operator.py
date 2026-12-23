"""Source-bound export of a private offline clarification authoring worksheet."""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_worksheet as worksheet
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

LIMITS = {worksheet.HTML: worksheet.MAX_HTML_BYTES, worksheet.RECEIPT: worksheet.MAX_RECEIPT_BYTES}
require = matrix.require
canonical = matrix.canonical


@replay.unchanged_sources
def _material(args, intake_pin, declaration_path, declaration_pin, target=None, extras=()):
    value, declared = reviewop._declaration(args, intake_pin, declaration_path, declaration_pin,
                                           [*extras, *([target] if target is not None else [])])
    return worksheet.project(value, intake_pin, declared, declaration_pin)


def preview(*args, extras=(), confirmed=False):
    require(confirmed is True, 'Explicit private offline clarification worksheet required')
    return _material(*args, extras=extras)[1]


def retain(*args, target, expected, extras=(), verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private worksheet preview required')
    root = clientop._root(Path(target), verify=verify)
    files, receipt = _material(*args, target=root, extras=extras)
    require(receipt[worksheet.PIN] == expected, 'Original offline worksheet preview changed')
    if not verify:
        root.mkdir(mode=0o700)
        for name, raw in files.items():
            operator._save(root / name, raw, LIMITS[name])
    clientop.ws.exact_names(root, tuple(files))
    require(all(storage._private_bytes(root / name, LIMITS[name]) == raw for name, raw in files.items()),
            'Retained private worksheet differs from exact reproduction')
    clientop.ws.exact_names(root, tuple(files))
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('preview', 'export', 'verify'):
        p = sub.add_parser(name, allow_abbrev=False)
        reviewop._flags(p)
        p.add_argument('--clarification-declaration', type=Path, required=True)
        p.add_argument('--clarification-declaration-sha256', required=True)
        if name != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (*reviewop._args(a), a.clarification_declaration, a.clarification_declaration_sha256)
        if a.operation == 'preview':
            result = preview(*args, confirmed=True)
        else:
            result = retain(*args, target=a.output, expected=a.expected_sha256,
                            verify=a.operation == 'verify', confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[worksheet.PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private offline clarification worksheet refused; inspect exact retained declaration.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
