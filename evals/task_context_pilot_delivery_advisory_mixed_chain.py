"""Independently verify and reconcile private mixed context continuation bundles."""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_comparison as comparison
from . import task_context_pilot_delivery_advisory_mixed_context as bundle
from . import task_context_pilot_delivery_advisory_mixed_context_projection as packing
from . import task_context_pilot_delivery_advisory_evidence_bundle_projection as limits
from . import task_context_pilot_delivery_advisory_mixed_chain_projection as chain
from . import task_context_pilot_delivery_advisory_evidence_projection as evidence
from . import task_context_pilot_delivery_advisory_item_query as query
from . import task_context_pilot_delivery_advisory_status_timeline as timeline
from . import task_context_pilot_gate as gate
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

INDEX = 'openworkgraph.delivery-advisory-mixed-context-chain-index.v1'
MAX_INDEX = 128 * 1024
MAX_REPORT = 512 * 1024
ENTRY_KEYS = ('plan', 'plan_sha256', 'bundle', 'bundle_sha256')
require = ab.require


def entry(plan, plan_pin, context, context_pin):
    require(ab.pin(plan_pin) and ab.pin(context_pin), 'Independent context artifact pins required')
    return {
        'plan': str(comparison._path(str(plan))),
        'plan_sha256': plan_pin,
        'bundle': str(comparison._path(str(context))),
        'bundle_sha256': context_pin,
    }


def _rows(rows):
    require(isinstance(rows, list) and 1 <= len(rows) <= chain.MAX_STAGES,
            'Explicit bounded context stage population required')
    paths, pins = set(), set()
    for row in rows:
        gate.exact(row, ENTRY_KEYS, 'retained context stage declaration')
        require(ab.pin(row['plan_sha256']) and ab.pin(row['bundle_sha256']),
                'Independent context stage digest required')
        require(row['bundle_sha256'] not in pins, 'Distinct context stage digests required')
        pins.add(row['bundle_sha256'])
        for key in ('plan', 'bundle'):
            path = comparison._path(row[key])
            require(path not in paths, 'Distinct context stage artifact paths required')
            paths.add(path)
    ordered = sorted(paths)
    for position, path in enumerate(ordered):
        output.disjoint_outputs([path], ordered[position + 1:])
    return rows


def _paths(rows):
    return [comparison._path(row[key]) for row in rows for key in ('plan', 'bundle')]


def _index(path, pin, source_pin):
    require(ab.pin(pin) and ab.pin(source_pin), 'Independent context chain and source pins required')
    raw = batch._private_bytes(path, MAX_INDEX)
    require(collector.sha(raw) == pin, 'Original context chain index bytes changed')
    value = collector.decode(raw)
    require(evidence.canonical(value) == raw, 'Context chain index must use canonical compact JSON')
    gate.exact(value, ('format', 'timeline_bundle_sha256', 'stages'),
               'context chain declaration')
    require(value['format'] == INDEX and value['timeline_bundle_sha256'] == source_pin,
            'Context chain declaration refers to another verified timeline')
    return raw, _rows(value['stages'])


def declaration(source_pin, rows):
    require(ab.pin(source_pin), 'Independent timeline bundle pin required')
    return {'format': INDEX, 'timeline_bundle_sha256': source_pin, 'stages': _rows(rows)}


def _stage(row, corpus, source_pin, report_pin):
    raw, plan = bundle._plan(comparison._path(row['plan']), row['plan_sha256'])
    context = comparison._path(row['bundle'])
    require(not context.is_symlink(), 'Context stage cannot be a symbolic link')
    ws.private_dir(context)
    files, receipt = packing.build(corpus, source_pin, report_pin, plan)
    require(receipt[packing.PIN] == row['bundle_sha256'],
            'Original context stage digest differs')
    ws.exact_names(context, files)
    require(all(batch._private_bytes(context / name, limits.MAX_TOTAL_BYTES) == saved
                for name, saved in files.items()),
            'Original context stage differs from recomputed bytes')
    require(bundle._plan(row['plan'], row['plan_sha256'])[0] == raw,
            'Original context stage plan changed during inspection')
    return plan, files, receipt


def _collect(common, index, index_pin, source_bundle, source_pin, rows, target=None):
    rows = _rows(rows)
    paths = _paths(rows)
    output.disjoint_outputs([index, source_bundle], paths)
    if target is not None:
        output.disjoint_outputs([target], [index, source_bundle, *paths])
    source, reports, originals, rounds, source_receipt = query._load(
        common, index, index_pin, source_bundle, source_pin, target)
    report_pin = source_receipt[timeline.REPORT_PIN]
    # Source report sizes use the exact serialization from status verification.
    # No filesystem traversal or arbitrary raw evidence collection is performed.
    sizes = [len(ws.json_bytes(report)) for report in reports]
    corpus = (source, reports, originals, rounds)
    stages = [_stage(row, corpus, source_pin, report_pin) for row in rows]
    result = chain.project(stages, source_pin, report_pin, sizes)
    # Recheck the retained source and stage bytes; repeated reads are not atomic.
    require(query._load(common, index, index_pin, source_bundle, source_pin, target)
            == (*corpus, source_receipt),
            'Original source timeline changed during context chain inspection')
    require([_stage(row, corpus, source_pin, report_pin) for row in rows] == stages,
            'Original context stages changed during inspection')
    return result


def preview_index(common, index, index_pin, source_bundle, source_pin, rows, *, confirmed=False):
    require(confirmed is True, 'Explicit private context chain authoring required')
    value = declaration(source_pin, rows)
    raw = evidence.canonical(value)
    require(len(raw) <= MAX_INDEX, 'Context chain declaration exceeds private byte budget')
    _collect(common, index, index_pin, source_bundle, source_pin, rows)
    return collector.sha(raw)


def export_index(common, index, index_pin, source_bundle, source_pin,
                 rows, target, expected, *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent chain declaration preview required')
    target = Path(target)
    ws.private_dir(target.parent)
    require(not target.exists() and not target.is_symlink(),
            'Use a new exclusive chain declaration path')
    value = declaration(source_pin, rows)
    raw = evidence.canonical(value)
    require(len(raw) <= MAX_INDEX and collector.sha(raw) == expected,
            'Original context chain declaration preview changed')
    _collect(common, index, index_pin, source_bundle, source_pin, rows, target)
    collector.save(target, raw)
    require(_index(target, expected, source_pin)[0] == raw,
            'Saved context chain declaration differs')
    return expected


def _values(common, index, index_pin, source_bundle, source_pin,
            chain_index, chain_pin, target=None):
    raw, rows = _index(chain_index, chain_pin, source_pin)
    output.disjoint_outputs([chain_index], [index, source_bundle, *_paths(rows)])
    if target is not None:
        output.disjoint_outputs([target], [chain_index])
    projected = _collect(common, index, index_pin, source_bundle, source_pin, rows, target)
    require(_index(chain_index, chain_pin, source_pin)[0] == raw,
            'Original context chain declaration changed during inspection')
    result = {key: value for key, value in projected.items() if key != chain.PIN}
    result['chain_index_bytes_sha256'] = chain_pin
    result[chain.PIN] = evidence.digest(result)
    require(len(evidence.canonical(result)) <= MAX_REPORT,
            'Context chain report exceeds private byte budget')
    return result


def preview(common, index, index_pin, source_bundle, source_pin,
            chain_index, chain_pin, *, confirmed=False):
    require(confirmed is True, 'Explicit private context chain inspection required')
    return _values(common, index, index_pin, source_bundle, source_pin, chain_index, chain_pin)


def export(common, index, index_pin, source_bundle, source_pin,
           chain_index, chain_pin, target, expected, *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent context chain preview required')
    target = Path(target)
    ws.private_dir(target.parent)
    require(not target.exists() and not target.is_symlink(),
            'Use a new exclusive context chain report path')
    result = _values(common, index, index_pin, source_bundle, source_pin,
                     chain_index, chain_pin, target)
    require(result[chain.PIN] == expected, 'Original context chain preview changed')
    raw = evidence.canonical(result)
    collector.save(target, raw)
    require(batch._private_bytes(target, MAX_REPORT) == raw,
            'Saved context chain report differs')
    return result


def verify(common, index, index_pin, source_bundle, source_pin,
           chain_index, chain_pin, target, expected, *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent context chain report pin required')
    target = Path(target)
    result = _values(common, index, index_pin, source_bundle, source_pin,
                     chain_index, chain_pin, target)
    require(result[chain.PIN] == expected
            and batch._private_bytes(target, MAX_REPORT) == evidence.canonical(result),
            'Saved context chain report differs from original recomputation')
    return result


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('preview-index', 'export-index', 'preview', 'export', 'verify'):
        p = sub.add_parser(name)
        p.add_argument('--descriptor', type=Path, action='append', required=True)
        p.add_argument('--descriptor-sha256', action='append', required=True)
        for flag in ('source', 'plan', 'batch', 'workbench', 'timeline-index', 'timeline-bundle'):
            p.add_argument('--' + flag, type=Path, required=True)
            p.add_argument('--' + flag + '-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name.endswith('-index'):
            p.add_argument('--stage', nargs=4, action='append', required=True,
                           help='Context plan path/pin and context bundle path/pin in retained order')
            if name == 'export-index':
                p.add_argument('--output', type=Path, required=True)
                p.add_argument('--index-sha256', required=True)
        else:
            p.add_argument('--chain-index', type=Path, required=True)
            p.add_argument('--chain-index-sha256', required=True)
            if name == 'preview':
                p.add_argument('--show-private-json', action='store_true')
            else:
                p.add_argument('--output', type=Path, required=True)
                p.add_argument('--report-sha256', required=True)
    return parser


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    common = ((a.descriptor, a.descriptor_sha256, a.source, a.source_sha256,
               a.plan, a.plan_sha256), a.batch, a.batch_sha256,
              a.workbench, a.workbench_sha256)
    args = (common, a.timeline_index, a.timeline_index_sha256,
            a.timeline_bundle, a.timeline_bundle_sha256)
    try:
        if a.command.endswith('-index'):
            rows = [entry(*row) for row in a.stage]
            if a.command == 'preview-index':
                digest = preview_index(*args, rows, confirmed=True)
            else:
                digest = export_index(*args, rows, a.output, a.index_sha256, confirmed=True)
        else:
            args = (*args, a.chain_index, a.chain_index_sha256)
            if a.command == 'preview':
                result = preview(*args, confirmed=True)
                if a.show_private_json:
                    print(evidence.canonical(result).decode('ascii'))
                    return 0
            else:
                operation = export if a.command == 'export' else verify
                result = operation(*args, a.output, a.report_sha256, confirmed=True)
            digest = result[chain.PIN]
        print(digest)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Context chain refused; inspect exact source and retained stage pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
