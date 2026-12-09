"""Inspect a bounded telemetry page from exact original private sources."""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_operator as local
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_telemetry_operator as imported
from . import task_context_pilot_delivery_advisory_customer_pilot_telemetry as telemetry
from . import task_context_pilot_delivery_advisory_customer_pilot_telemetry_query as query
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

MAX_CURSOR_BYTES = 4096
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _values(spec_path, spec_pin, index_path, index_pin, value,
            selection_path=None, selection_pin=None, cursor_path=None, cursor_pin=None, target=None):
    protected = tuple(Path(p) for p in (selection_path, cursor_path, target) if p is not None)
    material = imported._material(spec_path, spec_pin, index_path, index_pin, protected)
    spec, catalog = material[1], material[-1]
    selected_raw, declaration = local._optional(selection_path, selection_pin, telemetry.MAX_BYTES)
    cursor_raw, cursor = local._optional(cursor_path, cursor_pin, MAX_CURSOR_BYTES)
    result = query.page(spec, spec_pin, index_pin, catalog, catalog[telemetry.CATALOG_PIN], value,
                        declaration=declaration, declaration_pin=selection_pin, cursor=cursor)
    imported._recheck(spec_path, spec_pin, index_path, index_pin, material)
    require(local._optional(selection_path, selection_pin, telemetry.MAX_BYTES)[0] == selected_raw
            and local._optional(cursor_path, cursor_pin, MAX_CURSOR_BYTES)[0] == cursor_raw,
            'Original telemetry selection or continuation changed')
    return result


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private telemetry query required')
    return _values(*args)


def export(*args, target, expected, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private telemetry page preview required')
    result = _values(*args, target=target)
    require(result[query.PIN] == expected, 'Original telemetry page preview changed')
    operator._save(target, canonical(result), query.MAX_BYTES)
    return result


def verify(*args, target, expected, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent retained telemetry page digest required')
    result = _values(*args, target=target)
    require(result[query.PIN] == expected and batch._private_bytes(target, query.MAX_BYTES) == canonical(result),
            'Retained telemetry page differs from exact reproduction')
    return result


def _cursor_source(page_path, expected, target=None):
    if target is not None:
        operator._separate([Path(page_path), Path(target)])
    from . import task_context_pilot_delivery_advisory_review_client as client
    raw = batch._private_bytes(page_path, query.MAX_BYTES)
    value = client.decode(raw, query.MAX_BYTES)
    require(canonical(value) == raw and value['format'] == query.FORMAT
            and matrix.pin(expected) and value[query.PIN] == expected
            and digest({key: item for key, item in value.items() if key != query.PIN}) == expected,
            'Exact retained telemetry page required')
    cursor = value['next_cursor']
    require(isinstance(cursor, dict), 'Retained page has no continuation')
    require(batch._private_bytes(page_path, query.MAX_BYTES) == raw,
            'Original telemetry page changed during cursor authoring')
    return {'cursor': cursor, 'cursor_bytes_sha256': digest(cursor), 'execution_authorized': False}


def cursor_template(page_path, expected, *, confirmed=False):
    require(confirmed is True, 'Explicit private continuation authoring required')
    return _cursor_source(page_path, expected)


def export_cursor(page_path, expected, target, cursor_pin, *, confirmed=False):
    require(confirmed is True and matrix.pin(cursor_pin), 'Independent private continuation preview required')
    result = _cursor_source(page_path, expected, target)
    require(result['cursor_bytes_sha256'] == cursor_pin, 'Original continuation preview changed')
    operator._save(target, canonical(result['cursor']), MAX_CURSOR_BYTES)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('preview', 'export', 'verify', 'cursor-template', 'export-cursor'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation in ('cursor-template', 'export-cursor'):
            p.add_argument('--page', type=Path, required=True)
            p.add_argument('--page-sha256', required=True)
        else:
            for role in ('specification', 'source-index', 'selection', 'cursor'):
                required = role in ('specification', 'source-index')
                p.add_argument('--' + role, type=Path, required=required)
                p.add_argument('--' + role + '-sha256', required=required)
            p.add_argument('--view', choices=query.VIEWS, default='fields')
            for name in ('occurrence', 'case', 'arm', 'role', 'state', 'source'):
                p.add_argument('--' + name, action='append', default=[])
            p.add_argument('--critical-only', action='store_true')
            p.add_argument('--max-rows', type=int, default=20)
            p.add_argument('--max-bytes', type=int, default=16384)
        if operation in ('export', 'verify', 'export-cursor'):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        if a.operation == 'cursor-template':
            result = cursor_template(a.page, a.page_sha256, confirmed=True)
            pin = result['cursor_bytes_sha256']
        elif a.operation == 'export-cursor':
            result = export_cursor(a.page, a.page_sha256, a.output, a.expected_sha256, confirmed=True)
            pin = result['cursor_bytes_sha256']
        else:
            value = query.query(a.view, occurrences=a.occurrence, cases=a.case, arms=a.arm,
                                roles=a.role, states=a.state, sources=a.source,
                                critical_only=a.critical_only, max_rows=a.max_rows, max_bytes=a.max_bytes)
            args = (a.specification, a.specification_sha256, a.source_index, a.source_index_sha256,
                    value, a.selection, a.selection_sha256, a.cursor, a.cursor_sha256)
            if a.operation == 'preview':
                result = preview(*args, confirmed=True)
            else:
                action = export if a.operation == 'export' else verify
                result = action(*args, target=a.output, expected=a.expected_sha256, confirmed=True)
            pin = result[query.PIN]
        print(canonical(result).decode('ascii') if a.show_private_json else pin)
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Telemetry query refused; inspect exact normalized sources, selection and continuation.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
