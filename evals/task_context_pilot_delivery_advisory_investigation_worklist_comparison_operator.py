"""Compare multiple independently retained returns to one exact private worklist exchange.

Manual and client-produced responses use the same return contract. A shared
exchange is independently reproduced once per verification pass rather than
reopening its entire source chain separately for every response. No provider
is contacted; declared source labels do not establish provider identity.
"""
import argparse
from copy import deepcopy
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_lineage_scope as scope
from . import task_context_pilot_delivery_advisory_investigation_worklist_exchange as exchange
from . import task_context_pilot_delivery_advisory_investigation_worklist_exchange_operator as retained
from . import task_context_pilot_delivery_advisory_review_comparison as compare
from . import task_context_pilot_delivery_advisory_review_client as client

INDEX = 'openworkgraph.delivery-advisory-worklist-return-comparison-index.v1'
MAX_INDEX = 128 * 1024
require = compare.require
canonical = compare.canonical


def response_entry(label, response, response_pin, report, report_pin):
    client._label(label)
    return {'declared_source_label': label, 'response': scope.pair(response, response_pin),
            'return_report': scope.pair(report, report_pin)}


def _validate(value):
    client.exact(value, ('format', 'scope', 'exchange', 'responses'))
    require(value['format'] == INDEX, 'Explicit supported response comparison index required')
    scope._pair(value['scope'])
    scope._pair(value['exchange'])
    rows = value['responses']
    require(isinstance(rows, list) and 2 <= len(rows) <= compare.MAX_SOURCES,
            'Explicit bounded comparison response population required')
    labels = set()
    paths = [Path(value['scope']['path']), Path(value['exchange']['path'])]
    for row in rows:
        client.exact(row, ('declared_source_label', 'response', 'return_report'))
        label = client._label(row['declared_source_label'])
        require(label.casefold() not in labels, 'Repeated declared response source label')
        labels.add(label.casefold())
        for name in ('response', 'return_report'):
            scope._pair(row[name])
            paths.append(Path(row[name]['path']))
    operator._separate(paths)
    return paths


def index(scope_path, scope_pin, exchange_root, exchange_pin, responses):
    value = {'format': INDEX, 'scope': scope.pair(scope_path, scope_pin),
             'exchange': scope.pair(exchange_root, exchange_pin), 'responses': deepcopy(list(responses))}
    _validate(value)
    require(len(canonical(value)) <= MAX_INDEX, 'Private comparison index exceeds byte budget')
    return value


def _pass(value, protected):
    scope_path, scope_pin = Path(value['scope']['path']), value['scope']['sha256']
    exchange_root, exchange_pin = Path(value['exchange']['path']), value['exchange']['sha256']
    response_paths = [Path(row[name]['path']) for row in value['responses']
                      for name in ('response', 'return_report')]
    # _retained independently reconstructs the original exact packet and
    # mapping from its source scope, including a retained context selection
    # if present. No private inputs to the exchange are taken from a return.
    files, receipt = retained._retained(scope_path, scope_pin, exchange_root, exchange_pin,
                                        (*protected, *response_paths))
    envelope = client.decode(files[retained.ENVELOPE], client.MAX_HANDOFF)
    custody = client.decode(files[retained.CUSTODY], retained.MAX_CUSTODY)
    require(receipt[retained.PIN] == exchange_pin and receipt['scope_sha256'] == scope_pin
            and receipt['packet_bytes_sha256'] == envelope['packet_bytes_sha256']
            and receipt['private_custody_sha256'] == custody[exchange.CUSTODY_PIN],
            'Original retained comparison exchange differs')
    sources = []
    observed_bytes = []
    for row in value['responses']:
        response_path, response_pin = Path(row['response']['path']), row['response']['sha256']
        report_path, report_pin = Path(row['return_report']['path']), row['return_report']['sha256']
        raw, response = retained._response(response_path, response_pin)
        # This is the same pure return validator used by categorical and
        # context exchanges after exact packet/custody reproduction.
        report = exchange._reconcile(receipt['worklist_sha256'], envelope, custody,
                                     receipt['private_custody_sha256'], response, response_pin)
        report.pop(exchange.PIN)
        report['scope_sha256'] = scope_pin
        report['retained_exchange_sha256'] = exchange_pin
        report[exchange.PIN] = exchange.digest(report)
        saved = batch._private_bytes(report_path, retained.MAX_REPORT)
        require(report[exchange.PIN] == report_pin and saved == canonical(report)
                and len(saved) <= retained.MAX_REPORT,
                'Retained comparison return report differs from exact original response')
        observed_bytes.append((raw, saved))
        sources.append(compare.source(row['declared_source_label'], report, report_pin))
    return files, receipt, observed_bytes, compare.project(sources)


def _values(index_path, index_pin, target=None):
    raw, value = operator._canonical_file(index_path, index_pin, MAX_INDEX)
    paths = _validate(value)
    protected = (Path(index_path), *((Path(target),) if target is not None else ()))
    operator._separate([*paths, *protected])
    original = _pass(value, protected)
    require(operator._canonical_file(index_path, index_pin, MAX_INDEX)[0] == raw
            and _pass(value, protected) == original,
            'Original retained response comparison sources changed during inspection')
    return original[-1]


def preview(index_path, index_pin, *, confirmed=False):
    require(confirmed is True, 'Explicit private retained response comparison required')
    return _values(index_path, index_pin)


def export(index_path, index_pin, target, expected, *, confirmed=False):
    require(confirmed is True and client.pin(expected), 'Independent private comparison preview required')
    result = _values(index_path, index_pin, target)
    require(result[compare.PIN] == expected, 'Original response comparison preview changed')
    operator._save(target, canonical(result), compare.MAX_BYTES)
    return result


def verify(index_path, index_pin, target, expected, *, confirmed=False):
    require(confirmed is True and client.pin(expected), 'Independent retained comparison digest required')
    result = _values(index_path, index_pin, target)
    require(result[compare.PIN] == expected
            and batch._private_bytes(target, compare.MAX_BYTES) == canonical(result),
            'Retained response comparison differs from exact source reproduction')
    return result


def _parser():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--index', type=Path, required=True)
        p.add_argument('--index-sha256', required=True)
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
        args = (a.index, a.index_sha256)
        if a.operation == 'preview':
            result = preview(*args, confirmed=True)
        else:
            action = export if a.operation == 'export' else verify
            result = action(*args, a.output, a.expected_sha256, confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[compare.PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Response comparison refused; inspect exact common exchange and all retained responses.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
