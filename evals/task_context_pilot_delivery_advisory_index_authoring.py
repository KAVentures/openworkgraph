"""Author linked retained advisory indices from verified original artifacts.

The operator explicitly supplies every artifact and independent digest in
declared order. No filesystem discovery, invented history or automatic
promotion of local preparation into execution authority is performed.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_campaign as campaign
from . import task_context_pilot_delivery_advisory_comparison as comparison
from . import task_context_pilot_delivery_advisory_declaration_chain as chain
from . import task_context_pilot_delivery_advisory_history as history
from . import task_context_pilot_delivery_advisory_intake as intake
from . import task_context_pilot_delivery_advisory_portfolio_timeline as timeline
from . import task_context_pilot_delivery_advisory_round_authoring as author
from . import task_context_pilot_delivery_advisory_reconciliation as reconciliation
from . import task_context_pilot_gate as gate
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

MODES = ('rounds', 'revisions', 'updates', 'campaign')
require = ab.require


def _identifier(value):
    require(comparison._member_id(value), 'Explicit retained artifact identifier required')
    return value


def _pin(value):
    require(ab.pin(value), 'Independent retained artifact digest required')
    return value


def _path(value):
    return str(author._path(value))


def round_entry(identifier, declaration, declaration_pin, bundle, bundle_pin):
    return {'round_id': _identifier(identifier), 'declaration_path': _path(declaration),
            'declaration_sha256': _pin(declaration_pin), 'intake_bundle': _path(bundle),
            'intake_bundle_sha256': _pin(bundle_pin)}


def linked_entry(kind, identifier, patch, patch_pin, bundle, bundle_pin):
    require(kind in ('revision', 'update'), 'Explicit retained transition kind required')
    return {kind + '_id': _identifier(identifier), 'patch_path': _path(patch),
            'patch_bytes_sha256': _pin(patch_pin), 'bundle_path': _path(bundle),
            'bundle_sha256': _pin(bundle_pin)}


def portfolio_entry(identifier, plan, plan_pin, index, index_pin, bundle, bundle_pin):
    return {'portfolio_id': _identifier(identifier), 'plan_path': _path(plan),
            'plan_sha256': _pin(plan_pin), 'index_path': _path(index),
            'index_sha256': _pin(index_pin), 'bundle_path': _path(bundle),
            'bundle_sha256': _pin(bundle_pin)}


def _population(rows, count, low, id_key, path_keys, pin_keys, unique_pin_keys):
    require(isinstance(rows, (list, tuple)) and low <= len(rows) <= count,
            'Invalid retained artifact population')
    identities, seen_paths = set(), set()
    seen_pins = {key: set() for key in unique_pin_keys}
    for row in rows:
        gate.exact(row, (id_key, *path_keys, *pin_keys), 'retained authored index member')
        rid = _identifier(row[id_key]).casefold()
        require(rid not in identities, 'Duplicate retained artifact identifier')
        identities.add(rid)
        for key in path_keys:
            path = comparison._path(row[key])
            require(path not in seen_paths, 'Distinct retained artifact paths required')
            seen_paths.add(path)
        for key in pin_keys:
            digest = _pin(row[key])
            if key in seen_pins:
                require(digest not in seen_pins[key], 'Duplicate retained artifact digest')
                seen_pins[key].add(digest)
    # Files and bundle directories must remain separate from one another.
    paths = sorted(seen_paths)
    for i, path in enumerate(paths):
        output.disjoint_outputs([path], paths[i + 1:])
    return list(rows)


def _rounds(args, rows, target):
    packet, packet_pin, roster, roster_pin = args
    original = intake._roster(*args)
    rows = _population(rows, history.MAX_ROUNDS, 2, 'round_id',
                       ('declaration_path', 'intake_bundle'),
                       ('declaration_sha256', 'intake_bundle_sha256'),
                       ('intake_bundle_sha256',))
    protected = [packet, roster]
    comparison_pins = set()
    receipts = []
    for row in rows:
        declaration, bundle = comparison._path(row['declaration_path']), comparison._path(row['intake_bundle'])
        receipt, paths = intake._bundle((*args, declaration, row['declaration_sha256']),
                                        bundle, row['intake_bundle_sha256'], True, True)
        require(receipt['round_id'] == row['round_id'], 'Retained intake round identifier differs')
        pin = receipt['comparison_bundle_sha256']
        require(pin not in comparison_pins, 'Identical comparison bundles cannot establish separate rounds')
        comparison_pins.add(pin)
        protected.extend([bundle, *paths])
        receipts.append(receipt)
    require(intake._roster(*args) == original, 'Original roster changed during history authoring')
    for row, receipt in zip(rows, receipts):
        require(intake.verify(*args, Path(row['declaration_path']), row['declaration_sha256'],
                              Path(row['intake_bundle']), row['intake_bundle_sha256'],
                              confirmed=True) == receipt, 'Retained intake changed during authoring')
    value = {'format': intake.HISTORY_SPEC, 'packet_sha256': packet_pin,
             'roster_bytes_sha256': roster_pin, 'rounds': rows}
    return value, protected, intake.MAX_SPEC


def _revisions(args, rows, target):
    rows = _population(rows, chain.MAX_REVISIONS, 1, 'revision_id',
                       ('patch_path', 'bundle_path'), ('patch_bytes_sha256', 'bundle_sha256'),
                       ('bundle_sha256',))
    walked = chain._walk(args, rows, target)
    require(chain._walk(args, rows, target)[:6] == walked[:6],
            'Original retained revisions changed during index authoring')
    value = {'format': chain.INDEX, 'template_sha256': args[7],
             'initial_declaration_bytes_sha256': args[9], 'revisions': rows}
    return value, walked[-1], chain.MAX_INDEX


def _updates(args, rows, target):
    rows = _population(rows, timeline.MAX_UPDATES, 1, 'update_id',
                       ('patch_path', 'bundle_path'), ('patch_bytes_sha256', 'bundle_sha256'),
                       ('bundle_sha256',))
    snapshots, receipts, protected = timeline._walk(args[:6], args[6], args[7], rows, target)
    value = {'format': timeline.INDEX, 'plan_sha256': args[5],
             'initial_index_bytes_sha256': args[7], 'updates': rows}
    # Reuse the full timeline correspondence and aggregate checks.
    timeline._project(snapshots, receipts, rows, collector.sha(ws.json_bytes(value)))
    require(timeline._walk(args[:6], args[6], args[7], rows, target)[:2] == (snapshots, receipts),
            'Original retained portfolio updates changed during index authoring')
    return value, protected, timeline.MAX_INDEX


def _campaign(args, rows, target):
    rows = _population(rows, campaign.MAX_PORTFOLIOS, 2, 'portfolio_id',
                       ('plan_path', 'index_path', 'bundle_path'),
                       ('plan_sha256', 'index_sha256', 'bundle_sha256'),
                       ('plan_sha256', 'bundle_sha256'))
    original = reconciliation._original(*args, target=target)
    reports, protected = [], [args[2]]
    for row in rows:
        report, inputs = campaign._load(args, row, target)
        reports.append(report)
        protected.extend(inputs)
    value = {'format': campaign.INDEX, 'registered_continuity_bundle_sha256': args[3],
             'portfolios': rows}
    campaign._project(original, args[3], rows, reports, collector.sha(ws.json_bytes(value)))
    require(reconciliation._original(*args, target=target) == original
            and [campaign._load(args, row, target)[0] for row in rows] == reports,
            'Original campaign changed during index authoring')
    return value, protected, campaign.MAX_INDEX


def _values(mode, args, rows, target=None):
    require(mode in MODES and isinstance(args, (list, tuple)),
            'Explicit authoring mode and original artifact arguments required')
    expected = dict(zip(MODES, (4, 10, 8, 4)))[mode]
    require(len(args) == expected, 'Original authoring artifact arguments differ')
    operation = {'rounds': _rounds, 'revisions': _revisions,
                 'updates': _updates, 'campaign': _campaign}[mode]
    value, protected, limit = operation(args, rows, target)
    raw = ws.json_bytes(value)
    require(len(raw) <= limit, 'Authored index exceeds private byte budget')
    if target is not None:
        output.disjoint_outputs([target], protected)
    return raw, protected, limit


def preview(mode, args, rows, *, confirmed=False):
    require(confirmed is True, 'Explicit private retained index authoring required')
    return collector.sha(_values(mode, args, rows)[0])


def export(mode, args, rows, target, expected, *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent index preview digest required')
    target = Path(target)
    raw, protected, limit = _values(mode, args, rows, target)
    require(collector.sha(raw) == expected, 'Original authored index preview changed')
    return intake._save(target, raw, protected, limit)


def verify(mode, args, rows, target, expected, *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent authored index digest required')
    target = Path(target)
    raw, _, limit = _values(mode, args, rows, target)
    require(collector.sha(raw) == expected and batch._private_bytes(target, limit) == raw,
            'Saved authored index differs from original retained artifacts')
    return expected


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest='mode', required=True)
    for mode in MODES:
        commands = modes.add_parser(mode).add_subparsers(dest='command', required=True)
        for name in ('preview', 'export', 'verify'):
            p = commands.add_parser(name)
            if mode in ('updates', 'campaign'):
                p.add_argument('--descriptor', type=Path, action='append', required=True)
                p.add_argument('--descriptor-sha256', action='append', required=True)
                flags = ('source', 'plan', 'initial-index') if mode == 'updates' else ('source',)
            elif mode == 'rounds':
                flags = ('packet', 'roster')
            else:
                flags = ('packet', 'index', 'source', 'template', 'base')
            for flag in flags:
                p.add_argument('--' + flag, type=Path, required=True)
                p.add_argument('--' + flag + '-sha256', required=True)
            count = 7 if mode == 'campaign' else 5
            p.add_argument('--entry', nargs=count, action='append', required=True,
                           help='ID followed by each original artifact path and independent digest')
            p.add_argument('--confirm-local', action='store_true', required=True)
            if name != 'preview':
                p.add_argument('--output', type=Path, required=True)
                p.add_argument('--output-sha256', required=True)
    return parser


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    try:
        if a.mode == 'rounds':
            args = (a.packet, a.packet_sha256, a.roster, a.roster_sha256)
            rows = [round_entry(*entry) for entry in a.entry]
        elif a.mode == 'revisions':
            args = (a.packet, a.packet_sha256, a.index, a.index_sha256, a.source, a.source_sha256,
                    a.template, a.template_sha256, a.base, a.base_sha256)
            rows = [linked_entry('revision', *entry) for entry in a.entry]
        else:
            args = (a.descriptor, a.descriptor_sha256, a.source, a.source_sha256)
            if a.mode == 'updates':
                args = (*args, a.plan, a.plan_sha256, a.initial_index, a.initial_index_sha256)
                rows = [linked_entry('update', *entry) for entry in a.entry]
            else:
                rows = [portfolio_entry(*entry) for entry in a.entry]
        if a.command == 'preview':
            digest = preview(a.mode, args, rows, confirmed=True)
        else:
            operation = export if a.command == 'export' else verify
            digest = operation(a.mode, args, rows, a.output, a.output_sha256, confirmed=True)
        print(digest)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Index authoring refused; inspect exact linked artifacts and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
