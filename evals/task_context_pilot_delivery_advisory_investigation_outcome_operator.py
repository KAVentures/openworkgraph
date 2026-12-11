"""Operate exact matched investigation comparisons from retained history custody."""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_history as history
from . import task_context_pilot_delivery_advisory_investigation_history_operator as archive
from . import task_context_pilot_delivery_advisory_investigation_outcome as outcome
from . import task_context_pilot_delivery_advisory_investigation_pair_delta as pair
from . import task_context_pilot_workspace_review as output

require = ab.require
canonical = outcome.canonical


def _paths(source):
    require(len(source) == 4 and ab.pin(source[1]) and ab.pin(source[3]),
            'Exact retained history index and report custody required')
    return [Path(source[0]), Path(source[2])]


def _history(base, source, additional=()):
    index, index_pin, report_path, report_pin = source
    paths = _paths(source)
    operator._separate([*paths, *additional])
    candidates = output.OutputTargets(report_path, *additional)
    raw, index_value = operator._canonical_file(index, index_pin, archive.MAX_INDEX)
    report = archive._retained(base, index, index_pin, candidates)
    require(report[history.PIN] == report_pin
            and batch._private_bytes(report_path, archive.MAX_REPORT) == canonical(report)
            and operator._canonical_file(index, index_pin, archive.MAX_INDEX)[0] == raw,
            'Original retained investigation history differs from exact recomputation')
    return report, index_value


def _protocol(base, source, selectors, followup_id, followup_number, target=None):
    original, _ = _history(base, source, (target,) if target is not None else ())
    value = outcome.protocol(original, source[-1], selectors, followup_id,
                             followup_snapshot_number=followup_number)
    return value


def preview_protocol(base, source, selectors, followup_id, followup_number=None, *, confirmed=False):
    require(confirmed is True, 'Explicit private matched comparison protocol required')
    value = _protocol(base, source, selectors, followup_id, followup_number)
    return {'protocol': value, 'protocol_bytes_sha256': collector.sha(canonical(value)),
            'protocol_creation_time_independently_verified': False,
            'execution_authorized': False}


def export_protocol(base, source, selectors, followup_id, followup_number,
                    target, expected, *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent comparison protocol preview required')
    value = _protocol(base, source, selectors, followup_id, followup_number, Path(target))
    raw = canonical(value)
    require(collector.sha(raw) == expected, 'Original matched comparison protocol preview changed')
    operator._save(target, raw, outcome.MAX_PROTOCOL)
    return expected


def _values(base, baseline, extended, protocol_path, protocol_pin, target=None, *, additional=()):
    before_paths, after_paths = _paths(baseline), _paths(extended)
    other = [Path(protocol_path), *((Path(target),) if target is not None else ()),
             *(Path(path) for path in additional)]
    operator._separate([*before_paths, *after_paths, *other])
    raw, value = operator._canonical_file(protocol_path, protocol_pin, outcome.MAX_PROTOCOL)
    before, before_index = _history(base, baseline, [*after_paths, *other])
    after, after_index = _history(base, extended, [*before_paths, *other])
    count = before['snapshot_count']
    require(after_index['snapshots'][:count] == before_index['snapshots']
            and len(after_index['snapshots']) > count,
            'Extended history index must preserve the exact original retained source roster')
    result = outcome.compare(before, baseline[-1], after, extended[-1], value, protocol_pin)
    require(operator._canonical_file(protocol_path, protocol_pin, outcome.MAX_PROTOCOL)[0] == raw
            and batch._private_bytes(baseline[2], archive.MAX_REPORT) == canonical(before)
            and batch._private_bytes(extended[2], archive.MAX_REPORT) == canonical(after)
            and operator._canonical_file(baseline[0], baseline[1], archive.MAX_INDEX)[1] == before_index
            and operator._canonical_file(extended[0], extended[1], archive.MAX_INDEX)[1] == after_index,
            'Original retained matched comparison inputs changed during inspection')
    return result


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private matched comparison inspection required')
    return _values(*args)


def export(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent matched comparison preview required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[outcome.PIN] == expected, 'Original matched comparison preview changed')
    operator._save(target, canonical(result), outcome.MAX_REPORT)
    return result


def verify(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent matched comparison report digest required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[outcome.PIN] == expected
            and batch._private_bytes(target, outcome.MAX_REPORT) == canonical(result),
            'Retained matched comparison differs from exact recomputation')
    return result


def _source_flags(parser, prefix):
    for suffix in ('index', 'report'):
        name = prefix + '-history-' + suffix
        parser.add_argument('--' + name, type=Path, required=True)
        parser.add_argument('--' + name + '-sha256', required=True)


def _source(a, prefix):
    return tuple(getattr(a, prefix + '_history_' + suffix)
                 for suffix in ('index', 'index_sha256', 'report', 'report_sha256'))


def _selector(values):
    task, criterion, direction, minimum, required = values
    require(direction in pair.DIRECTIONS and required in ('yes', 'no')
            and minimum.isascii() and minimum.isdecimal(),
            'Explicit TASK CRITERION DIRECTION MINIMUM YES/NO required')
    return outcome.selector(task, criterion, direction, int(minimum),
                            require_followup_threshold_met=required == 'yes')


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('preview-protocol', 'export-protocol', 'preview', 'export', 'verify'):
        p = sub.add_parser(name)
        archive._flags(p)
        _source_flags(p, 'baseline')
        if name.endswith('-protocol'):
            p.add_argument('--criterion', nargs=5, action='append', required=True,
                           metavar='FIELD', help='TASK CRITERION DIRECTION MINIMUM YES/NO')
            p.add_argument('--followup-id', required=True)
            p.add_argument('--followup-number', type=int)
        else:
            _source_flags(p, 'extended')
            p.add_argument('--protocol', type=Path, required=True)
            p.add_argument('--protocol-sha256', required=True)
        if name.startswith('preview'):
            p.add_argument('--show-private-json', action='store_true')
        else:
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    return parser


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    try:
        base = archive._base(a)
        baseline = _source(a, 'baseline')
        if a.command.endswith('-protocol'):
            args = (base, baseline, [_selector(row) for row in a.criterion],
                    a.followup_id, a.followup_number)
            if a.command == 'preview-protocol':
                result = preview_protocol(*args, confirmed=True)
                digest = result['protocol_bytes_sha256']
            else:
                digest = export_protocol(*args, a.output, a.expected_sha256, confirmed=True)
        else:
            args = (base, baseline, _source(a, 'extended'), a.protocol, a.protocol_sha256)
            if a.command == 'preview':
                result = preview(*args, confirmed=True)
            else:
                operation = export if a.command == 'export' else verify
                result = operation(*args, a.output, a.expected_sha256, confirmed=True)
            digest = result[outcome.PIN]
        if a.command.startswith('preview') and a.show_private_json:
            print(canonical(result).decode('ascii'))
        else:
            print(digest)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Matched comparison refused; inspect exact history and protocol custody.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
