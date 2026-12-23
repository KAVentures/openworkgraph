"""Reproduce exact append-only follow-up revision from two private history indexes."""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_continuity_operator as historyop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_revision as revision
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

require = matrix.require
canonical = matrix.canonical


@replay.unchanged_sources
def _material(earlier_index, earlier_pin, later_index, later_pin, earlier_followup_pin,
              later_followup_pin, target=None):
    raw_before, before = source._read_canonical(earlier_index, earlier_pin, historyop.MAX_INDEX_BYTES)
    raw_after, after = source._read_canonical(later_index, later_pin, historyop.MAX_INDEX_BYTES)
    earlier_roots = historyop._index(before, earlier_pin)
    later_roots = historyop._index(after, later_pin)
    n = len(earlier_roots)
    require(n < len(later_roots) and before['snapshots'] == after['snapshots'][:n],
            'Later history must extend exact earlier retained root and pin bindings')
    protected = [Path(earlier_index), Path(later_index), *later_roots]
    if target is not None:
        protected.append(Path(target))
    operator._separate(protected)
    inputs = [historyop._load(root, row['package_sha256']) for root, row in zip(later_roots, after['snapshots'])]
    result = revision.project(inputs[:n], inputs)
    require(result['earlier_followup_sha256'] == earlier_followup_pin
            and result['later_followup_sha256'] == later_followup_pin,
            'Original follow-up previews changed')
    revision.validate(result, result[revision.PIN])
    require(batch._private_bytes(Path(earlier_index), historyop.MAX_INDEX_BYTES) == raw_before
            and batch._private_bytes(Path(later_index), historyop.MAX_INDEX_BYTES) == raw_after,
            'Original retained index changed during review')
    for root, row, original in zip(later_roots, after['snapshots'], inputs):
        require(historyop._load(root, row['package_sha256']) == original,
                'Original retained package changed during revision review')
    return result


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private local revision review required')
    return _material(*args)


def retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True, 'Explicit private revision retention required')
    result = _material(*args, target=target)
    return source._saved(result, revision.PIN, target, expected, revision.MAX_BYTES, verify)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('preview', 'export', 'verify'):
        p = sub.add_parser(name, allow_abbrev=False)
        p.add_argument('--earlier-index', type=Path, required=True)
        p.add_argument('--earlier-index-sha256', required=True)
        p.add_argument('--later-index', type=Path, required=True)
        p.add_argument('--later-index-sha256', required=True)
        p.add_argument('--earlier-followup-sha256', required=True)
        p.add_argument('--later-followup-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if name != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (a.earlier_index, a.earlier_index_sha256, a.later_index, a.later_index_sha256,
                a.earlier_followup_sha256, a.later_followup_sha256)
        if a.operation == 'preview':
            result = preview(*args, confirmed=True)
        else:
            result = retain(*args, target=a.output, expected=a.expected_sha256,
                            verify=a.operation == 'verify', confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[revision.PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private follow-up revision refused; inspect exact retained history sources.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
