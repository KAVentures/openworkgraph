"""Author an exact fixed-roster intake round without hand editing JSON.

Every planned member requires an explicit state. Returned members require
the original response path and independent byte digest; missing and failed
members cannot carry synthetic evidence. The roster order is retained.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_comparison as comparison
from . import task_context_pilot_delivery_advisory_intake as intake
from . import task_context_pilot_delivery_advisory_exchange as exchange
from . import task_context_pilot_gate as gate
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

SPEC = 'openworkgraph.delivery-advisory-round-authoring.v1'
require = ab.require


def _path(path):
    require(isinstance(path, (str, Path)), 'Original local response path required')
    candidate = Path(path).absolute()
    require(candidate == candidate.resolve() and not candidate.is_symlink(),
            'Use an original canonical non-symlink file path')
    return comparison._path(str(candidate))


def member(member_id, state, response=None, digest=None):
    require(comparison._member_id(member_id) and state in comparison.STATES,
            'Explicit declared roster member and valid state required')
    if state == 'returned':
        require(ab.pin(digest), 'Independent response byte digest required')
        path = str(_path(response))
    else:
        require(response is None and digest is None, 'Missing or failed member has no response')
        path = None
    return {'member_id': member_id, 'state': state,
            'response_path': path, 'response_bytes_sha256': digest}


def spec(round_id, members):
    require(comparison._member_id(round_id) and isinstance(members, (list, tuple)),
            'Explicit round identifier and complete member declarations required')
    result = {'format': SPEC, 'round_id': round_id, 'members': list(members)}
    _validate(result)
    return result


def _validate(value):
    gate.exact(value, ('format', 'round_id', 'members'), 'round authoring specification')
    require(value['format'] == SPEC and comparison._member_id(value['round_id']),
            'Invalid round authoring specification')
    rows = comparison._validate_index({'format': comparison.INDEX, 'packet_sha256': '0'*64,
                                       'members': value['members']}, '0'*64)
    return rows


def _values(packet, packet_pin, roster, roster_pin, value, target=None):
    packet_raw, original_packet, roster_raw, members = intake._roster(packet, packet_pin,
                                                                     roster, roster_pin)
    declarations = _validate(value)
    by_id = {row['member_id']: row for row in declarations}
    require(set(by_id) == {row['member_id'] for row in members},
            'Every original roster member requires one explicit declaration')
    ordered = [dict(by_id[row['member_id']]) for row in members]
    protected = [Path(packet), Path(roster)]
    for row in ordered:
        if row['state'] == 'returned':
            path = comparison._path(row['response_path'])
            # Validate the exact original bytes, not a normalized copy.
            exchange.preview_return(packet, packet_pin, path, row['response_bytes_sha256'],
                                    confirmed=True)
            protected.append(path)
    require(len({p.resolve() for p in protected}) == len(protected),
            'Distinct original intake input paths required')
    if target is not None:
        output.disjoint_outputs([target], protected)
    inventory, returns = comparison._members(original_packet, packet_pin, ordered)
    require(len(inventory) == len(members)
            and len(returns) == sum(row['state'] == 'returned' for row in ordered),
            'Original returned population differs')
    declaration = {'format': intake.SPEC, 'packet_sha256': packet_pin,
                   'roster_bytes_sha256': roster_pin, 'round_id': value['round_id'],
                   'members': ordered}
    raw = ws.json_bytes(declaration)
    require(len(raw) <= intake.MAX_SPEC, 'Intake declaration exceeds private byte budget')
    require(intake._roster(packet, packet_pin, roster, roster_pin)
            == (packet_raw, original_packet, roster_raw, members)
            and comparison._members(original_packet, packet_pin, ordered) == (inventory, returns),
            'Original round inputs changed during authoring')
    return raw, protected


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private round authoring required')
    return collector.sha(_values(*args)[0])


def export(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent round preview digest required')
    target, expected = Path(args[-2]), args[-1]
    raw, protected = _values(*args[:-2], target=target)
    require(collector.sha(raw) == expected, 'Original round preview changed')
    return intake._save(target, raw, protected, intake.MAX_SPEC)


def verify(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent authored round digest required')
    target, expected = Path(args[-2]), args[-1]
    raw, protected = _values(*args[:-2], target=target)
    require(collector.sha(raw) == expected
            and batch._private_bytes(target, intake.MAX_SPEC) == raw,
            'Saved round differs from original declarations')
    output.disjoint_outputs([target], protected)
    return expected


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('preview', 'export', 'verify'):
        p = sub.add_parser(name)
        for flag in ('packet', 'roster'):
            p.add_argument('--' + flag, type=Path, required=True)
            p.add_argument('--' + flag + '-sha256', required=True)
        p.add_argument('--round-id', required=True)
        p.add_argument('--returned', nargs=3, action='append', metavar=('MEMBER', 'PATH', 'SHA256'),
                       default=[])
        p.add_argument('--failed', action='append', default=[])
        p.add_argument('--not-received', action='append', default=[])
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--declaration-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        rows = [member(mid, 'returned', path, digest) for mid, path, digest in a.returned]
        rows.extend(member(mid, 'declared_failed') for mid in a.failed)
        rows.extend(member(mid, 'not_received') for mid in a.not_received)
        value = spec(a.round_id, rows)
        args = (a.packet, a.packet_sha256, a.roster, a.roster_sha256, value)
        if a.command == 'preview':
            result = preview(*args, confirmed=True)
        else:
            operation = export if a.command == 'export' else verify
            result = operation(*args, a.output, a.declaration_sha256, confirmed=True)
        print(result)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Round authoring refused; inspect exact roster, explicit member states and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
