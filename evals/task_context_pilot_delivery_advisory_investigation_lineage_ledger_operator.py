"""Independently reproduce an explicitly ordered private transition ledger.

A ledger index identifies a baseline scope and ordered retained revision
sessions or plan extensions. No directory discovery, task execution,
automatic retry, source mutation or historical completeness is inferred.
"""
import argparse
from copy import deepcopy
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_lineage_scope as scope
from . import task_context_pilot_delivery_advisory_investigation_lineage_scope_operator as scoped
from . import task_context_pilot_delivery_advisory_investigation_lineage_scope_extension as extension
from . import task_context_pilot_delivery_advisory_investigation_lineage_scope_extension_operator as extend
from . import task_context_pilot_delivery_advisory_investigation_lineage_revision_session as session
from . import task_context_pilot_delivery_advisory_investigation_lineage_revision_session_operator as revise
from . import task_context_pilot_delivery_advisory_investigation_lineage_ledger as ledger
from . import task_context_pilot_replay as replay

INDEX = 'openworkgraph.delivery-advisory-investigation-lineage-ledger-index.v1'
MAX_INDEX_BYTES = 512 * 1024
require = ab.require
canonical = ledger.canonical


def _pair(value):
    scope._pair(value)
    return Path(value['path']), value['sha256']


def _root(value):
    path = Path(scope._path(value))
    require(path != path.parent and path.resolve() == path and not path.is_symlink(),
            'Explicit canonical retained transition root required')
    return path


def revision_entry(kind, intent, intent_pin, root, preflight_pin, receipt_pin):
    require(kind in scope.REVISIONS and ab.pin(preflight_pin) and ab.pin(receipt_pin),
            'Exact retained revision session kind and independent digests required')
    return {'kind': kind, 'intent': scope.pair(intent, intent_pin), 'root': str(_root(str(root))),
            'preflight_sha256': preflight_pin, 'receipt_sha256': receipt_pin}


def extension_entry(plan, amendment, root, receipt_pin):
    extension._entry(extension.PLAN_FIELDS, plan)
    extension._entry(extension.AMENDMENT_FIELDS, amendment)
    require(ab.pin(receipt_pin), 'Independent retained extension receipt digest required')
    return {'kind': ledger.KINDS[-1], 'plan': deepcopy(plan), 'amendment': deepcopy(amendment),
            'root': str(_root(str(root))), 'receipt_sha256': receipt_pin}


def _validate(value):
    ledger.exact(value, ('format', 'initial_scope', 'transitions'))
    require(value['format'] == INDEX, 'Explicit supported transition ledger index required')
    initial = _pair(value['initial_scope'])
    rows = value['transitions']
    require(isinstance(rows, list) and len(rows) <= ledger.MAX_TRANSITIONS,
            'Explicit bounded ordered transition sources required')
    roots, inputs = [], [initial[0]]
    receipts = set()
    for row in rows:
        require(isinstance(row, dict) and row.get('kind') in ledger.KINDS,
                'Explicit supported retained transition source required')
        kind = row['kind']
        if kind in scope.REVISIONS:
            ledger.exact(row, ('kind', 'intent', 'root', 'preflight_sha256', 'receipt_sha256'))
            intent, pin = _pair(row['intent'])
            require(row == revision_entry(kind, intent, pin, row['root'],
                                          row['preflight_sha256'], row['receipt_sha256']),
                    'Noncanonical retained revision source')
            inputs.append(intent)
        else:
            ledger.exact(row, ('kind', 'plan', 'amendment', 'root', 'receipt_sha256'))
            require(row == extension_entry(row['plan'], row['amendment'], row['root'], row['receipt_sha256']),
                    'Noncanonical retained plan extension source')
            for name in ('plan', 'amendment'):
                fields = extension.PLAN_FIELDS if name == 'plan' else extension.AMENDMENT_FIELDS
                inputs.extend(Path(row[name][key]) for key in fields if not key.endswith('_sha256'))
        root = _root(row['root'])
        require(row['receipt_sha256'] not in receipts, 'Repeated retained transition receipt')
        receipts.add(row['receipt_sha256'])
        roots.append(root)
    # A later intent or new plan can be stored in an earlier transition
    # directory only if the earlier verifier permits extra files (it does
    # not). Refuse that ambiguous layout before opening any stage.
    operator._separate([*roots, *inputs])
    return initial, rows, [*roots, *inputs]


def index(initial_scope, initial_pin, rows):
    value = {'format': INDEX, 'initial_scope': scope.pair(initial_scope, initial_pin),
             'transitions': deepcopy(list(rows))}
    _validate(value)
    require(len(canonical(value)) <= MAX_INDEX_BYTES, 'Private transition ledger index exceeds byte budget')
    return value


def _snapshot(path, pin, protected):
    # Protect the report and index against all original retained scope
    # sources, including nested plan and evidence custody.
    value, (_, _, _, report, _, _) = scoped._load(path, pin, additional=protected)
    summary = scoped._summary(report, pin)
    require(scoped._manifest(path, pin)[1] == value, 'Original scope changed during ledger inspection')
    return ledger.snapshot(value, pin, summary, summary[scoped.SUMMARY_PIN])


@replay.unchanged_sources
def _walk(value, protected):
    (path, pin), rows, _ = _validate(value)
    initial = _snapshot(path, pin, protected)
    transitions = []
    for row in rows:
        root = _root(row['root'])
        kind = row['kind']
        expected = row['receipt_sha256']
        if kind in scope.REVISIONS:
            intent, intent_pin = _pair(row['intent'])
            receipt = revise.verify(path, pin, intent, intent_pin, root, row['preflight_sha256'],
                                    expected, confirmed=True)
            require(receipt[session.PIN] == expected and receipt['kind'] == kind,
                    'Retained revision session differs from ledger source')
            next_path = root / session.SCOPE_FILE
        else:
            receipt = extend.verify(path, pin, row['plan'], row['amendment'], root, expected, confirmed=True)
            require(receipt[extend.PIN] == expected, 'Retained scope extension differs from ledger source')
            next_path = root / extend.SCOPE
        next_pin = receipt['updated_scope_sha256']
        require(ab.pin(next_pin), 'Exact adopted scope digest required')
        current = _snapshot(next_path, next_pin, protected)
        transitions.append(ledger.transition(kind, receipt, expected, current))
        path, pin = next_path, next_pin
    return ledger.project(initial, transitions)


@replay.unchanged_sources
def _values(index_path, index_pin, target=None, additional=()):
    raw, value = operator._canonical_file(index_path, index_pin, MAX_INDEX_BYTES)
    _, _, paths = _validate(value)
    protected = [Path(index_path), *((Path(target),) if target is not None else ()),
                 *(Path(path) for path in additional)]
    operator._separate([*paths, *protected])
    # Each retained transition independently reproduces its exact inputs
    # and outputs. A second full walk detects changes across transitions,
    # including changes to older roots during a later verification.
    result = _walk(value, protected)
    require(operator._canonical_file(index_path, index_pin, MAX_INDEX_BYTES)[0] == raw
            and _walk(value, protected) == result,
            'Original retained transition sources changed during ledger verification')
    return result


def preview(index_path, index_pin, *, confirmed=False):
    require(confirmed is True, 'Explicit private transition ledger inspection required')
    return _values(index_path, index_pin)


def export(index_path, index_pin, target, expected, *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent retained ledger preview required')
    result = _values(index_path, index_pin, target)
    require(result[ledger.PIN] == expected, 'Original transition ledger preview changed')
    operator._save(target, canonical(result), ledger.MAX_REPORT_BYTES)
    return result


def verify(index_path, index_pin, target, expected, *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent retained ledger digest required')
    result = _values(index_path, index_pin, target)
    require(result[ledger.PIN] == expected
            and batch._private_bytes(target, ledger.MAX_REPORT_BYTES) == canonical(result),
            'Retained transition ledger differs from exact recomputation')
    return result


def _parser():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--index', type=Path, required=True)
        p.add_argument('--index-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    return parser


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    try:
        args = (a.index, a.index_sha256)
        if a.operation == 'preview':
            value = preview(*args, confirmed=True)
        else:
            action = export if a.operation == 'export' else verify
            value = action(*args, a.output, a.expected_sha256, confirmed=True)
        print(canonical(value).decode('ascii') if a.show_private_json else value[ledger.PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Transition ledger refused; inspect exact ordered retained source custody.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
