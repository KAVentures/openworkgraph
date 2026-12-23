"""Local exact reviewer packet authoring and export from original pilot sources."""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_view_operator as views
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_package_inspect_operator as inspector
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_exchange as exchange
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


@replay.unchanged_sources
def _material(index_path, index_pin, expected, review_args, selection_path, selection_pin, extras=()):
    raw, selection = source._read_canonical(selection_path, selection_pin, exchange.MAX_BYTES)
    value, reviewed, review_pin = views._material(index_path, index_pin, expected,
                                                  review_args, [selection_path, *extras])
    require(reviewed is not None, 'Original assigned review required for reviewer handoff')
    result = exchange.project(value, expected, reviewed, review_pin, selection, selection_pin)
    require(batch._private_bytes(Path(selection_path), exchange.MAX_BYTES) == raw,
            'Original exchange selection changed during inspection')
    return value, reviewed, selection, result


def selection_preview(index_path, index_pin, expected, review_args, exchange_id, mode,
                      selected_ids, *, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private local reviewer selection required')
    value, reviewed, review_pin = views._material(index_path, index_pin, expected, review_args,
                                                  [target] if target is not None else [])
    require(reviewed is not None, 'Original assigned review required for reviewer handoff')
    selection = exchange.specification(value, expected, reviewed, review_pin, exchange_id, mode, selected_ids)
    pin = digest(selection)
    result = exchange.project(value, expected, reviewed, review_pin, selection, pin)
    return selection, {'selection_bytes_sha256': pin, **exchange.summary(result)}


def selection_retain(*args, target, expected, verify=False, confirmed=False):
    selection, receipt = selection_preview(*args, target=target, confirmed=confirmed)
    require(matrix.pin(expected) and receipt['selection_bytes_sha256'] == expected,
            'Original private selection preview changed')
    raw = canonical(selection)
    if not verify:
        operator._save(Path(target), raw, exchange.MAX_BYTES)
    require(batch._private_bytes(Path(target), exchange.MAX_BYTES) == raw,
            'Retained exchange selection differs from reproduction')
    return receipt


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private reviewer packet preview required')
    return exchange.summary(_material(*args)[3])


def packet_preview(*args, ordinal, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private local packet preview required')
    result = _material(*args, extras=[target] if target is not None else [])[3]
    return exchange.packet_for(result, ordinal)


def packet_retain(*args, ordinal, target, expected, verify=False, confirmed=False):
    packet = packet_preview(*args, ordinal=ordinal, target=target, confirmed=confirmed)
    return source._saved(packet, exchange.PIN, target, expected, exchange.MAX_BYTES, verify)


def read_packet(path, pin):
    raw = batch._private_bytes(Path(path), exchange.MAX_BYTES)
    value = inspector._json(raw, exchange.MAX_BYTES)
    exchange.validate_packet(value, pin)
    return raw, value


def review_flags(p):
    p.add_argument('--index', type=Path, required=True)
    p.add_argument('--index-sha256', required=True)
    p.add_argument('--followup-sha256', required=True)
    p.add_argument('--declaration', type=Path, required=True)
    p.add_argument('--declaration-sha256', required=True)
    p.add_argument('--note-index', type=Path, required=True)
    p.add_argument('--note-index-sha256', required=True)
    p.add_argument('--inspection-date', required=True)
    p.add_argument('--review-sha256', required=True)


def review_args(a):
    return (a.index, a.index_sha256, a.followup_sha256,
            (a.declaration, a.declaration_sha256, a.note_index, a.note_index_sha256,
             a.inspection_date, a.review_sha256))


def selection_flags(p):
    p.add_argument('--selection', type=Path, required=True)
    p.add_argument('--selection-sha256', required=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    names = ('selection-preview', 'selection-export', 'selection-verify',
             'preview', 'packet-preview', 'packet-export', 'packet-verify')
    for name in names:
        p = sub.add_parser(name, allow_abbrev=False)
        review_flags(p)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if name.startswith('selection-'):
            p.add_argument('--exchange-id', required=True)
            p.add_argument('--mode', choices=exchange.MODES, required=True)
            p.add_argument('--item-id', action='append', required=True)
        else:
            selection_flags(p)
        if name.startswith('packet-'):
            p.add_argument('--ordinal', type=int, required=True)
        if name.endswith(('export', 'verify')):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = review_args(a)
        if a.operation.startswith('selection-'):
            args += (a.exchange_id, a.mode, a.item_id)
            field = 'selection_bytes_sha256'
            if a.operation == 'selection-preview':
                _, result = selection_preview(*args, confirmed=True)
            else:
                result = selection_retain(*args, target=a.output, expected=a.expected_sha256,
                                          verify=a.operation == 'selection-verify', confirmed=True)
        else:
            args += (a.selection, a.selection_sha256)
            field = exchange.PIN
            if a.operation == 'preview':
                result = preview(*args, confirmed=True)
                # Preview is a minimized digest/ordinal summary, never a packet
                # for all recipients in one combined exported file.
                field = 'selection_sha256'
            elif a.operation == 'packet-preview':
                result = packet_preview(*args, ordinal=a.ordinal, confirmed=True)
            else:
                result = packet_retain(*args, ordinal=a.ordinal, target=a.output, expected=a.expected_sha256,
                                       verify=a.operation == 'packet-verify', confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[field])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private reviewer exchange refused; inspect exact local sources.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
