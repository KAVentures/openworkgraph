"""Freeze a canonical customer pilot study from an explicit edited design."""
import argparse
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_customer_pilot_design as design
from . import task_context_pilot_delivery_advisory_review_client as client
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def template(*, confirmed=False):
    require(confirmed is True, 'Explicit private customer design template required')
    value = design.template()
    return {'editable_definition': value, 'definition_bytes_sha256': digest(value),
            'complete_declaration': False, 'execution_authorized': False}


def export_template(target, expected, *, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private design template preview required')
    result = template(confirmed=True)
    require(result['definition_bytes_sha256'] == expected, 'Original design template preview changed')
    operator._save(target, canonical(result['editable_definition']), design.MAX_BYTES)
    return expected


def _read(path, expected):
    require(matrix.pin(expected), 'Exact edited design byte digest required')
    raw = batch._private_bytes(path, design.MAX_BYTES)
    require(sha256(raw).hexdigest() == expected, 'Edited design bytes differ')
    value = client.decode(raw, design.MAX_BYTES)
    require(isinstance(value, dict), 'Explicit edited design object required')
    return raw, value


def _values(path, expected, target=None):
    if target is not None:
        operator._separate([Path(path), Path(target)])
    raw, value = _read(path, expected)
    result = design.project(value, digest(value))
    require(_read(path, expected)[0] == raw, 'Edited design changed during freeze')
    return result


def preview(path, expected, *, confirmed=False):
    require(confirmed is True, 'Explicit private customer design freeze required')
    return _values(path, expected)


def export(path, expected, target, spec_pin, *, confirmed=False):
    require(confirmed is True and matrix.pin(spec_pin), 'Independent frozen pilot specification preview required')
    result = _values(path, expected, target)
    require(result['frozen_specification_sha256'] == spec_pin, 'Original design freeze preview changed')
    operator._save(target, canonical(result['frozen_specification']), design.MAX_BYTES)
    return result


def verify(path, expected, target, spec_pin, *, confirmed=False):
    require(confirmed is True and matrix.pin(spec_pin), 'Independent retained frozen pilot specification required')
    result = _values(path, expected, target)
    require(result['frozen_specification_sha256'] == spec_pin
            and batch._private_bytes(target, design.MAX_BYTES) == canonical(result['frozen_specification']),
            'Retained frozen specification differs from exact declared design')
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('template', 'export-template', 'preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if not operation.endswith('template'):
            p.add_argument('--definition', type=Path, required=True)
            p.add_argument('--definition-sha256', required=True)
        if operation.startswith(('export', 'verify')):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        if a.operation == 'template':
            result = template(confirmed=True)
            pin = result['definition_bytes_sha256']
        elif a.operation == 'export-template':
            pin = export_template(a.output, a.expected_sha256, confirmed=True)
            result = {'definition_bytes_sha256': pin}
        else:
            args = (a.definition, a.definition_sha256)
            if a.operation == 'preview':
                result = preview(*args, confirmed=True)
            else:
                action = export if a.operation == 'export' else verify
                result = action(*args, a.output, a.expected_sha256, confirmed=True)
            pin = result['frozen_specification_sha256']
        print(canonical(result).decode('ascii') if a.show_private_json else pin)
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Customer design refused; inspect exact declared comparison environment.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
