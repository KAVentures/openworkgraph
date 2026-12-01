"""Reproduce local advisory client metrics without contacting the provider.

A completed attempt must independently reproduce against the original scope,
exchange, request, disclosure declaration, response and return report. Optional
declared rates are exact local input, not a provider pricing lookup or invoice.
"""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as retained
from . import task_context_pilot_delivery_advisory_review_client as client
from . import task_context_pilot_delivery_advisory_review_client_metrics as metrics
from . import task_context_pilot_delivery_advisory_review_handoff as handoff

require = metrics.require
canonical = metrics.canonical


def _price(path, expected):
    require((path is None) == (expected is None), 'Complete optional declared tariff custody required')
    if path is None:
        return None, None
    raw, value = operator._canonical_file(path, expected, metrics.MAX_TARIFF_BYTES)
    return raw, metrics.validate_tariff(value, expected)


def _pass(source, request_root, request_pin, max_handoff_bytes, approval_path, approval_pin,
          root, result_pin, price, price_pin, protected):
    result = retained.verify(source, request_root, request_pin, max_handoff_bytes, approval_path,
                             approval_pin, root, result_pin, confirmed=True, additional=protected)
    _, request = retained._json(Path(request_root) / retained.REQUEST_RECEIPT, retained.MAX_RECEIPT)
    _, transport = retained._json(Path(root) / retained.TRANSPORT_RECEIPT, retained.MAX_RECEIPT)
    response = batch._private_bytes(Path(root) / retained.RESPONSE, client.MAX_CONTENT)
    value = metrics.project(request, request_pin, approval_pin, transport, result['transport_receipt_sha256'],
                            result, result_pin, response, price, price_pin)
    return request, transport, response, result, value


def _values(source, request_root, request_pin, max_handoff_bytes, approval_path, approval_pin,
            root, result_pin, tariff_path=None, tariff_pin=None, target=None):
    protected = tuple(Path(path) for path in (tariff_path, target) if path is not None)
    operator._separate([Path(source[0]), Path(source[2]), Path(request_root),
                        Path(approval_path), Path(root), *protected])
    raw, price = _price(tariff_path, tariff_pin)
    args = (source, request_root, request_pin, max_handoff_bytes, approval_path, approval_pin,
            root, result_pin, price, tariff_pin, protected)
    original = _pass(*args)
    require(_price(tariff_path, tariff_pin) == (raw, price) and _pass(*args) == original,
            'Original retained client metrics sources changed during inspection')
    return original[-1]


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private retained client metrics inspection required')
    return _values(*args)


def export(*args, confirmed=False):
    require(confirmed is True and client.pin(args[-1]), 'Independent client metrics preview required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[metrics.PIN] == expected, 'Original client metrics preview changed')
    operator._save(target, canonical(result), metrics.MAX_REPORT_BYTES)
    return result


def verify(*args, confirmed=False):
    require(confirmed is True and client.pin(args[-1]), 'Independent retained client metrics digest required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[metrics.PIN] == expected and batch._private_bytes(target, metrics.MAX_REPORT_BYTES) == canonical(result),
            'Retained client metrics differs from exact local recomputation')
    return result


def _pair(p, flag):
    p.add_argument('--' + flag, type=Path, required=True)
    p.add_argument('--' + flag + '-sha256', required=True)


def _parser():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        for flag in ('scope', 'exchange-root', 'request-root', 'disclosure-declaration', 'result-root'):
            _pair(p, flag)
        p.add_argument('--max-handoff-bytes', type=int, default=handoff.MAX_HANDOFF)
        p.add_argument('--tariff', type=Path)
        p.add_argument('--tariff-sha256')
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    return parser


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    try:
        source = (a.scope, a.scope_sha256, a.exchange_root, a.exchange_root_sha256)
        args = (source, a.request_root, a.request_root_sha256, a.max_handoff_bytes,
                a.disclosure_declaration, a.disclosure_declaration_sha256,
                a.result_root, a.result_root_sha256, a.tariff, a.tariff_sha256)
        if a.operation == 'preview':
            value = preview(*args, confirmed=True)
        else:
            action = export if a.operation == 'export' else verify
            value = action(*args, a.output, a.expected_sha256, confirmed=True)
        print(canonical(value).decode('ascii') if a.show_private_json else value[metrics.PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Client metrics refused; inspect exact completed attempt and optional declared tariff custody.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
