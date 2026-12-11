"""Measure matched categorical serialization from exact verified item custody."""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_evidence_projection as evidence
from . import task_context_pilot_delivery_advisory_item_encoding_benchmark as benchmark
from . import task_context_pilot_delivery_advisory_item_query as source
from . import task_context_pilot_delivery_advisory_status_timeline as timeline
from . import task_context_pilot_workspace as ws

MAX_REPORT = 512 * 1024
require = ab.require


def _values(common, index, index_pin, bundle, bundle_pin, value, max_pages,
            max_total_bytes, target=None):
    original = source._load(common, index, index_pin, bundle, bundle_pin, target)
    receipt = original[-1]
    result = benchmark.compare(original[:4], receipt[timeline.PIN],
                               receipt[timeline.REPORT_PIN], value,
                               max_pages=max_pages, max_total_bytes=max_total_bytes)
    require(source._load(common, index, index_pin, bundle, bundle_pin, target) == original,
            'Original item evidence changed during encoding comparison')
    require(len(evidence.canonical(result)) <= MAX_REPORT,
            'Encoding report exceeds private byte budget')
    return result


def preview(common, index, index_pin, bundle, bundle_pin, value, max_pages,
            max_total_bytes, *, confirmed=False):
    require(confirmed is True, 'Explicit private encoding experiment required')
    return _values(common, index, index_pin, bundle, bundle_pin, value, max_pages, max_total_bytes)


def export(common, index, index_pin, bundle, bundle_pin, value, max_pages,
           max_total_bytes, target, expected, *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent encoding preview required')
    target = Path(target)
    ws.private_dir(target.parent)
    require(not target.exists() and not target.is_symlink(),
            'Use a new exclusive encoding report path')
    result = _values(common, index, index_pin, bundle, bundle_pin, value, max_pages,
                     max_total_bytes, target)
    require(result[benchmark.PIN] == expected, 'Original encoding preview changed')
    raw = evidence.canonical(result)
    collector.save(target, raw)
    require(batch._private_bytes(target, MAX_REPORT) == raw, 'Saved encoding report differs')
    return result


def verify(common, index, index_pin, bundle, bundle_pin, value, max_pages,
           max_total_bytes, target, expected, *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent encoding report digest required')
    result = _values(common, index, index_pin, bundle, bundle_pin, value, max_pages,
                     max_total_bytes, Path(target))
    require(result[benchmark.PIN] == expected
            and batch._private_bytes(target, MAX_REPORT) == evidence.canonical(result),
            'Saved encoding report differs from original recomputation')
    return result


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('preview', 'export', 'verify'):
        p = commands.add_parser(name)
        source._scope_flags(p)
        p.add_argument('--max-pages-per-arm', type=int, default=32)
        p.add_argument('--max-total-bytes-per-arm', type=int, default=1024 * 1024)
        if name == 'preview':
            p.add_argument('--show-private-json', action='store_true')
        else:
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--report-sha256', required=True)
    return parser


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    try:
        args, value, cursor = source._args(a)
        require(cursor is None, 'Matched encoding scans must begin at their original starts')
        args = (*args, value, a.max_pages_per_arm, a.max_total_bytes_per_arm)
        if a.command == 'preview':
            result = preview(*args, confirmed=True)
            if a.show_private_json:
                print(evidence.canonical(result).decode('ascii'))
                return 0
        else:
            operation = export if a.command == 'export' else verify
            result = operation(*args, a.output, a.report_sha256, confirmed=True)
        print(result[benchmark.PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Encoding comparison refused; inspect exact source, query and budgets.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
