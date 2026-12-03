"""Source-reproduced bounded navigation of retained pilot evidence references."""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_source_drilldown_operator as drillop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_drilldown as drill
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_index as index
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_query as query
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _context(args, index_pin, extras=()):
    base, spec_path, spec_pin, drill_pin = args
    result = drillop._material(base, spec_path, spec_pin, extras)
    require(result[drill.PIN] == drill_pin, 'Original retained drilldown preview changed')
    value = index.project(result, drill_pin)
    require(value[index.PIN] == index_pin, 'Original retained source index preview changed')
    return value


def spec_preview(args, index_pin, filters, *, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private retained source query required')
    value = _context(args, index_pin, [target] if target is not None else [])
    spec = query.specification(value, index_pin, **filters)
    return spec, {'query_bytes_sha256': digest(spec), 'source_index_sha256': index_pin,
                  'first_page_sha256': query.page(value, index_pin, spec, digest(spec))[query.PIN],
                  'original_gate_resolved': False, 'execution_authorized': False}


def spec_retain(args, index_pin, filters, target, expected, *, verify=False, confirmed=False):
    spec, receipt = spec_preview(args, index_pin, filters, target=target, confirmed=confirmed)
    require(matrix.pin(expected) and receipt['query_bytes_sha256'] == expected,
            'Original source query specification preview changed')
    raw = canonical(spec)
    if not verify:
        operator._save(Path(target), raw, query.SPEC_BYTES)
    require(storage._private_bytes(Path(target), query.SPEC_BYTES) == raw,
            'Retained source query specification differs')
    return receipt


def preview(args, index_pin, spec_path, spec_pin, *, cursor_path=None, cursor_pin=None,
            target=None, confirmed=False):
    require(confirmed is True, 'Explicit private source query page required')
    require((cursor_path is None) == (cursor_pin is None), 'Complete optional exact cursor binding required')
    raw, spec = source._read_canonical(spec_path, spec_pin, query.SPEC_BYTES)
    extras = [spec_path, *([target] if target is not None else [])]
    cursor_raw = cursor = None
    if cursor_path is not None:
        cursor_raw, cursor = source._read_canonical(cursor_path, cursor_pin, query.SPEC_BYTES)
        extras.append(cursor_path)
    value = _context(args, index_pin, extras)
    result = query.page(value, index_pin, spec, spec_pin, cursor, cursor_pin)
    require(storage._private_bytes(Path(spec_path), query.SPEC_BYTES) == raw,
            'Original retained source query changed')
    if cursor_path is not None:
        require(storage._private_bytes(Path(cursor_path), query.SPEC_BYTES) == cursor_raw,
                'Original retained source query cursor changed')
    return result


def retain(args, index_pin, spec_path, spec_pin, target, expected, *, cursor_path=None, cursor_pin=None,
           verify=False, confirmed=False):
    result = preview(args, index_pin, spec_path, spec_pin, cursor_path=cursor_path,
                     cursor_pin=cursor_pin, target=target, confirmed=confirmed)
    return source._saved(result, query.PIN, target, expected, query.MAX_BYTES, verify)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('spec-preview', 'spec-export', 'spec-verify', 'preview', 'export', 'verify'):
        p = sub.add_parser(name, allow_abbrev=False)
        drillop._flags(p)
        p.add_argument('--drilldown-specification', type=Path, required=True)
        p.add_argument('--drilldown-specification-sha256', required=True)
        p.add_argument('--drilldown-sha256', required=True)
        p.add_argument('--source-index-sha256', required=True)
        if name.startswith('spec-'):
            p.add_argument('--source-kind', action='append', default=[])
            p.add_argument('--state', action='append', default=[])
            p.add_argument('--snapshot-ordinal', type=int, action='append', default=[])
            p.add_argument('--item-id', action='append', default=[])
            p.add_argument('--detail-mode', choices=query.MODES, default=query.MODES[0])
            p.add_argument('--limit', type=int, default=32)
        else:
            p.add_argument('--query', type=Path, required=True)
            p.add_argument('--query-sha256', required=True)
            p.add_argument('--cursor', type=Path)
            p.add_argument('--cursor-sha256')
        if name.endswith(('export', 'verify')):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (drillop._base(a), a.drilldown_specification, a.drilldown_specification_sha256, a.drilldown_sha256)
        if a.operation.startswith('spec-'):
            field = 'query_bytes_sha256'
            filters = {'source_kinds': a.source_kind, 'states': a.state,
                       'snapshot_ordinals': a.snapshot_ordinal, 'original_item_ids': a.item_id,
                       'detail_mode': a.detail_mode, 'limit': a.limit}
            if a.operation == 'spec-preview':
                _, result = spec_preview(args, a.source_index_sha256, filters, confirmed=True)
            else:
                result = spec_retain(args, a.source_index_sha256, filters, a.output, a.expected_sha256,
                                     verify=a.operation == 'spec-verify', confirmed=True)
        else:
            field = query.PIN
            params = (args, a.source_index_sha256, a.query, a.query_sha256)
            cursor = {'cursor_path': a.cursor, 'cursor_pin': a.cursor_sha256, 'confirmed': True}
            if a.operation == 'preview':
                result = preview(*params, **cursor)
            else:
                result = retain(*params, a.output, a.expected_sha256,
                                verify=a.operation == 'verify', **cursor)
        print(canonical(result).decode('ascii') if a.show_private_json else result[field])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private source query refused; inspect exact retained source index and filters.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
