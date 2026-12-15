"""Author immutable portfolio progress patches using explicit artifact references.

Resolve original packet custody from an independently verified review
descriptor instead of requiring an operator to copy private paths or
fingerprints between declaration files. The existing progress validator
remains the authority for transitions, exact coverage and retained history.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_comparison as comparison
from . import task_context_pilot_delivery_advisory_intake as intake
from . import task_context_pilot_delivery_advisory_packet_plan as planner
from . import task_context_pilot_delivery_advisory_portfolio as portfolio
from . import task_context_pilot_delivery_advisory_portfolio_progress as progress
from . import task_context_pilot_delivery_advisory_registration as registration
from . import task_context_pilot_delivery_advisory_round_authoring as author
from . import task_context_pilot_gate as gate
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

SPEC = 'openworkgraph.delivery-advisory-progress-authoring.v1'
EXPORTED = 'exported'
REGISTERED = 'review_registered'
FIELDS = ('packet_number', 'state', 'packet_dir', 'review_descriptor',
          'review_descriptor_sha256', 'revision_chain')
require = ab.require


def _number(number):
    require(type(number) is int and number >= 1, 'Explicit positive original packet number required')
    return number


def _path(path):
    return str(author._path(path))


def _pin(value):
    require(ab.pin(value), 'Independent retained artifact digest required')
    return value


def exported(number, packet_dir):
    return {'packet_number': _number(number), 'state': EXPORTED,
            'packet_dir': _path(packet_dir), 'review_descriptor': None,
            'review_descriptor_sha256': None, 'revision_chain': None}


def chain_reference(initial, initial_pin, index, index_pin, bundle, bundle_pin):
    return dict(zip(portfolio.CHAIN_FIELDS,
                    (_path(initial), _pin(initial_pin), _path(index), _pin(index_pin),
                     _path(bundle), _pin(bundle_pin))))


def registered(number, descriptor, descriptor_pin, *, revision_chain=None):
    if revision_chain is not None:
        gate.exact(revision_chain, portfolio.CHAIN_FIELDS, 'explicit retained chain')
    return {'packet_number': _number(number), 'state': REGISTERED,
            'packet_dir': None, 'review_descriptor': _path(descriptor),
            'review_descriptor_sha256': _pin(descriptor_pin), 'revision_chain': revision_chain}


def spec(changes):
    require(isinstance(changes, (list, tuple)) and bool(changes),
            'Explicit nonempty progress changes required')
    value = {'format': SPEC, 'changes': list(changes)}
    _rows(value)
    return value


def _rows(value):
    gate.exact(value, ('format', 'changes'), 'progress authoring specification')
    require(value['format'] == SPEC and isinstance(value['changes'], list) and bool(value['changes']),
            'Invalid progress authoring specification')
    numbers = []
    for row in value['changes']:
        gate.exact(row, FIELDS, 'explicit packet progress change')
        numbers.append(_number(row['packet_number']))
        state = row['state']
        require(state in (EXPORTED, REGISTERED), 'Unsupported authored packet state')
        if state == EXPORTED:
            comparison._path(row['packet_dir'])
            require(all(row[k] is None for k in FIELDS[3:]),
                    'Exported-only packet cannot carry review metadata')
        else:
            require(row['packet_dir'] is None, 'Derive packet custody from exact review descriptor')
            comparison._path(row['review_descriptor'])
            _pin(row['review_descriptor_sha256'])
            declared = row['revision_chain']
            if declared is not None:
                gate.exact(declared, portfolio.CHAIN_FIELDS, 'explicit retained revision chain')
                for key in portfolio.CHAIN_FIELDS[::2]:
                    comparison._path(declared[key])
                for key in portfolio.CHAIN_FIELDS[1::2]:
                    _pin(declared[key])
    require(len(numbers) == len(set(numbers)), 'Duplicate packet progress change')
    return sorted(value['changes'], key=lambda row: row['packet_number'])


def _replacement(row, source_pin):
    if row['state'] == EXPORTED:
        return dict(row)
    descriptor = registration.read_descriptor(comparison._path(row['review_descriptor']),
                                                row['review_descriptor_sha256'], source_pin)
    return {**row, 'packet_dir': descriptor['packet_review']['packet_dir']}


def _validate_revised(args, base_index, result, original, plan, partitions, target):
    packets, observations, retained, protected = [], [], [], []
    for header, part, row in zip(plan['packets'], partitions, result['packets']):
        packet, selected, historical, paths = portfolio._packet(
            original, args[3], header, part, row, target)
        output.disjoint_outputs([base_index, args[4]], paths)
        packets.append(packet)
        observations.extend(selected)
        retained.extend(historical)
        protected.extend(paths)
    raw = ws.json_bytes(result)
    require(len(raw) <= portfolio.MAX_INDEX, 'Revised portfolio index exceeds private byte budget')
    report = portfolio._project(original, plan, collector.sha(raw), packets, observations, retained)
    return report, protected


def _values(args, index, index_pin, value, target=None):
    base = progress._base(args, index, index_pin, target)
    original, plan, partitions, base_raw, rows, before, protected = base
    authored = _rows(value)
    numbers = progress._numbers([row['packet_number'] for row in authored], len(rows))
    changes = [{'packet_number': number, 'expected_row_sha256': ab.digest(rows[number - 1]),
                'replacement': _replacement(row, args[3])}
               for number, row in zip(numbers, authored)]
    patch = {'format': progress.PATCH, 'plan_sha256': plan[planner.PIN],
             'base_index_bytes_sha256': index_pin, 'changes': changes}
    result, changed = progress._apply(rows, patch, plan, args[3])
    require(changed == numbers, 'Original authored change population differs')
    report, new_paths = _validate_revised(args, index, result, original, plan, partitions, target)
    require(report['execution_authorized'] is False
            and report['resolved_original_action_count'] == 0,
            'Progress authoring cannot authorize or resolve an original action')
    protected = [*protected, *new_paths]
    if target is not None:
        output.disjoint_outputs([target], protected)
    raw = ws.json_bytes(patch)
    require(len(raw) <= progress.MAX_PATCH, 'Authored progress patch exceeds private byte budget')
    require(progress._base(args, index, index_pin, target)[:6] == base[:6]
            and [_replacement(row, args[3]) for row in authored]
            == [change['replacement'] for change in changes]
            and progress._apply(rows, patch, plan, args[3]) == (result, changed)
            and _validate_revised(args, index, result, original, plan, partitions, target)[0] == report,
            'Original portfolio artifacts changed during progress authoring')
    return raw, protected


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private progress authoring required')
    return collector.sha(_values(args[:-3], *args[-3:])[0])


def export(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent progress preview digest required')
    target, expected = Path(args[-2]), args[-1]
    raw, protected = _values(args[:-5], *args[-5:-2], target=target)
    require(collector.sha(raw) == expected, 'Original progress authoring preview changed')
    return intake._save(target, raw, protected, progress.MAX_PATCH)


def verify(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent authored progress digest required')
    target, expected = Path(args[-2]), args[-1]
    raw, _, = _values(args[:-5], *args[-5:-2], target=target)
    require(collector.sha(raw) == expected and batch._private_bytes(target, progress.MAX_PATCH) == raw,
            'Saved progress patch differs from original verified artifacts')
    return expected


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('preview', 'export', 'verify'):
        p = sub.add_parser(name)
        p.add_argument('--descriptor', type=Path, action='append', required=True)
        p.add_argument('--descriptor-sha256', action='append', required=True)
        for flag in ('source', 'plan', 'index'):
            p.add_argument('--' + flag, type=Path, required=True)
            p.add_argument('--' + flag + '-sha256', required=True)
        p.add_argument('--exported', nargs=2, action='append', default=[],
                       metavar=('PACKET', 'DIRECTORY'))
        p.add_argument('--registered', nargs=3, action='append', default=[],
                       metavar=('PACKET', 'DESCRIPTOR', 'SHA256'))
        p.add_argument('--revision-chain', nargs=7, action='append', default=[],
                       metavar=('PACKET', 'INITIAL', 'PIN', 'INDEX', 'PIN', 'BUNDLE', 'PIN'))
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--output-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        chains = {}
        for number, *values in a.revision_chain:
            n = _number(int(number))
            require(n not in chains, 'Duplicate declared revision chain')
            chains[n] = chain_reference(*values)
        rows = [exported(int(n), path) for n, path in a.exported]
        for number, descriptor, digest in a.registered:
            n = _number(int(number))
            rows.append(registered(n, descriptor, digest, revision_chain=chains.pop(n, None)))
        require(not chains, 'A declared revision chain must belong to a registered packet')
        value = spec(rows)
        args = (a.descriptor, a.descriptor_sha256, a.source, a.source_sha256,
                a.plan, a.plan_sha256, a.index, a.index_sha256, value)
        if a.command == 'preview':
            digest = preview(*args, confirmed=True)
        else:
            operation = export if a.command == 'export' else verify
            digest = operation(*args, a.output, a.output_sha256, confirmed=True)
        print(digest)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Progress authoring refused; inspect exact plan, base, descriptors and revision chains.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
