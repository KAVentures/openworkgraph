"""Inspect declared cost source lines and optional exact private byte custody.

This operator never queries billing systems or contacts providers. A source
artifact's exact bytes do not establish that its contents are authentic.
"""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_operator as local
from . import task_context_pilot_delivery_advisory_customer_pilot_cost_ledger as ledger
from . import task_context_pilot_delivery_advisory_customer_pilot_custody as custody
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

INDEX = 'openworkgraph.delivery-advisory-customer-pilot-cost-ledger-evidence-index.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-cost-ledger-local-report.v1'
PIN = 'advisory_customer_pilot_cost_ledger_local_sha256'
MAX_BYTES = 8 * 1024 * 1024
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _index(spec, spec_pin, value, ledger_pin, index, expected):
    matrix.exact(index, ('format', 'frozen_specification_sha256', 'ledger_bytes_sha256', 'artifacts'))
    require(index['format'] == INDEX and index['frozen_specification_sha256'] == spec_pin
            and index['ledger_bytes_sha256'] == ledger_pin
            and matrix.pin(expected) and digest(index) == expected
            and len(canonical(index)) <= custody.MAX_INDEX_BYTES, 'Exact cost ledger evidence index required')
    pins = ledger.source_pins(spec, spec_pin, value, ledger_pin)
    rows = index['artifacts']
    require(isinstance(rows, list) and len(rows) == len(pins)
            and [row['evidence_bytes_sha256'] for row in rows] == pins,
            'Every distinct declared ledger source requires one ordered path or explicit null')
    paths = []
    for row in rows:
        matrix.exact(row, ('evidence_bytes_sha256', 'path'))
        custody.artifact(row['evidence_bytes_sha256'], row['path'])
        if row['path'] is not None:
            path = Path(row['path'])
            require(path.resolve() == path and not path.is_symlink(),
                    'Canonical nonsymlink private ledger source required')
            paths.append(path)
    operator._separate(paths)
    return rows


def _template(kind, spec_path, spec_pin, ledger_id=None, ledger_path=None, ledger_pin=None, target=None):
    require(kind in ('ledger', 'evidence-index'), 'Supported cost ledger template required')
    operator._separate([Path(p) for p in (spec_path, ledger_path, target) if p is not None])
    spec, _, _, raw = local._material(spec_path, spec_pin)
    if kind == 'ledger':
        require(ledger_path is ledger_pin is None, 'Unexpected retained ledger for authoring template')
        value = ledger.template(spec, spec_pin, ledger_id)
    else:
        require(ledger_id is None and ledger_path is not None and matrix.pin(ledger_pin),
                'Exact existing ledger required for evidence index')
        source_raw, source = operator._canonical_file(ledger_path, ledger_pin, ledger.MAX_BYTES)
        value = {'format': INDEX, 'frozen_specification_sha256': spec_pin, 'ledger_bytes_sha256': ledger_pin,
                 'artifacts': [custody.artifact(pin) for pin in ledger.source_pins(spec, spec_pin, source, ledger_pin)]}
        _index(spec, spec_pin, source, ledger_pin, value, digest(value))
        require(operator._canonical_file(ledger_path, ledger_pin, ledger.MAX_BYTES)[0] == source_raw,
                'Original ledger changed during evidence template authoring')
    require(local._material(spec_path, spec_pin)[3] == raw, 'Original frozen customer specification changed')
    return {'template': value, 'template_bytes_sha256': digest(value), 'execution_authorized': False}


def template(*args, confirmed=False):
    require(confirmed is True, 'Explicit private cost ledger template required')
    return _template(*args)


def export_template(*args, target, expected, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private cost ledger template preview required')
    value = _template(*args, target=target)
    require(value['template_bytes_sha256'] == expected, 'Original ledger template preview changed')
    operator._save(target, canonical(value['template']), ledger.MAX_BYTES)
    return expected


def _values(spec_path, spec_pin, observations_path, observations_pin, ledger_path, ledger_pin,
            index_path=None, index_pin=None, target=None, *, additional=(), artifact_reader=None):
    reader = local._artifact_sizes if artifact_reader is None else artifact_reader
    protected = [Path(p) for p in (spec_path, observations_path, ledger_path, index_path, target, *additional) if p is not None]
    operator._separate(protected)
    spec, observations, _, raw = local._material(spec_path, spec_pin, observations_path, observations_pin)
    ledger_raw, value = operator._canonical_file(ledger_path, ledger_pin, ledger.MAX_BYTES)
    report = ledger.project(spec, spec_pin, observations, observations_pin, value, ledger_pin)
    index_raw, index = local._optional(index_path, index_pin, custody.MAX_INDEX_BYTES)
    evidence = None
    if index is not None:
        rows = _index(spec, spec_pin, value, ledger_pin, index, index_pin)
        sizes = reader(index, protected)
        require(reader(index, protected) == sizes, 'Original ledger evidence inventory changed')
        evidence = {'declared_distinct_source_count': len(rows), 'verified_byte_source_count': len(sizes),
                    'declared_unavailable_source_count': len(rows) - len(sizes),
                    'verified_byte_count': sum(sizes.values()),
                    'sources': [{'evidence_bytes_sha256': row['evidence_bytes_sha256'],
                                 'state': 'verified_bytes' if row['evidence_bytes_sha256'] in sizes else 'declared_unavailable',
                                 'byte_count': sizes.get(row['evidence_bytes_sha256'])} for row in rows],
                    'source_authenticity_verified': False}
    require(local._material(spec_path, spec_pin, observations_path, observations_pin)[3] == raw
            and operator._canonical_file(ledger_path, ledger_pin, ledger.MAX_BYTES)[0] == ledger_raw
            and local._optional(index_path, index_pin, custody.MAX_INDEX_BYTES)[0] == index_raw,
            'Original cost ledger sources changed')
    result = {'format': FORMAT, 'frozen_specification_sha256': spec_pin,
              'observations_bytes_sha256': observations_pin, 'ledger_bytes_sha256': ledger_pin,
              'evidence_index_bytes_sha256': index_pin, 'ledger': report, 'evidence_custody': evidence,
              'original_declared_ledger_reproduced': True, 'billing_system_queried': False,
              'invoice_authenticity_verified': False, 'actual_total_billing_verified': False,
              'provider_contacted': False, 'roi_established': False, 'deployment_approved': False,
              'execution_authorized': False, 'external_distribution_authorized': False}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private local cost ledger report exceeds byte budget')
    return result


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private declared cost ledger reproduction required')
    return _values(*args)


def export(*args, target, expected, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private cost ledger preview required')
    result = _values(*args, target=target)
    require(result[PIN] == expected, 'Original cost ledger preview changed')
    operator._save(target, canonical(result), MAX_BYTES)
    return result


def verify(*args, target, expected, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent retained cost ledger digest required')
    result = _values(*args, target=target)
    require(result[PIN] == expected and batch._private_bytes(target, MAX_BYTES) == canonical(result),
            'Retained cost ledger differs from exact reproduction')
    return result


def _pair(p, flag, required=False):
    p.add_argument('--' + flag, type=Path, required=required)
    p.add_argument('--' + flag + '-sha256', required=required)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('template', 'export-template', 'preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        _pair(p, 'specification', True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation.endswith('template'):
            p.add_argument('--kind', required=True, choices=('ledger', 'evidence-index'))
            p.add_argument('--ledger-id')
            _pair(p, 'ledger')
        else:
            _pair(p, 'observations', True)
            _pair(p, 'ledger', True)
            _pair(p, 'evidence-index')
        if operation.startswith(('export', 'verify')):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        if a.operation.endswith('template'):
            args = (a.kind, a.specification, a.specification_sha256, a.ledger_id, a.ledger, a.ledger_sha256)
            if a.operation == 'template':
                result = template(*args, confirmed=True)
                pin = result['template_bytes_sha256']
            else:
                pin = export_template(*args, target=a.output, expected=a.expected_sha256, confirmed=True)
                result = {'template_bytes_sha256': pin}
        else:
            args = (a.specification, a.specification_sha256, a.observations, a.observations_sha256,
                    a.ledger, a.ledger_sha256, a.evidence_index, a.evidence_index_sha256)
            if a.operation == 'preview':
                result = preview(*args, confirmed=True)
            else:
                action = export if a.operation == 'export' else verify
                result = action(*args, target=a.output, expected=a.expected_sha256, confirmed=True)
            pin = result[PIN]
        print(canonical(result).decode('ascii') if a.show_private_json else pin)
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Cost ledger refused; inspect exact declared source lines and allocation custody.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
