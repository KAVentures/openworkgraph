"""Export a private offline review of exact retained customer-pilot reports."""
import argparse
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_review_client as client
from . import task_context_pilot_delivery_advisory_customer_pilot as pilot
from . import task_context_pilot_delivery_advisory_customer_pilot_review as review
from . import task_context_pilot_delivery_advisory_customer_pilot_review_html as html
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_operator as local
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_acceptance_operator as accepted
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

require = matrix.require
canonical = matrix.canonical


def _read(path, expected, field, limit):
    raw = batch._private_bytes(path, limit)
    value = client.decode(raw, limit)
    require(canonical(value) == raw and value[field] == expected, 'Exact canonical retained report required')
    return raw, value


def _values(spec_path, spec_pin, measurement_path, measurement_pin, acceptance_path, acceptance_pin, target=None):
    operator._separate([Path(p) for p in (spec_path, measurement_path, acceptance_path, target) if p is not None])
    spec_raw, spec = operator._canonical_file(spec_path, spec_pin, pilot.MAX_BYTES)
    m_raw, measurement = _read(measurement_path, measurement_pin, local.PIN, local.MAX_REPORT_BYTES)
    a_raw, acceptance = _read(acceptance_path, acceptance_pin, accepted.PIN, accepted.MAX_BYTES)
    value = review.project(spec, spec_pin, measurement, measurement_pin, acceptance, acceptance_pin)
    raw = html.render(value, value[review.PIN])
    require(operator._canonical_file(spec_path, spec_pin, pilot.MAX_BYTES)[0] == spec_raw
            and _read(measurement_path, measurement_pin, local.PIN, local.MAX_REPORT_BYTES)[0] == m_raw
            and _read(acceptance_path, acceptance_pin, accepted.PIN, accepted.MAX_BYTES)[0] == a_raw,
            'Retained review source changed')
    return value, raw


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private retained review required')
    value, raw = _values(*args)
    return {'review': value, 'html_bytes_sha256': sha256(raw).hexdigest(),
            'html_byte_count': len(raw), 'external_resources_loaded': False}


def export(*args, target, expected, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private HTML preview required')
    value, raw = _values(*args, target=target)
    require(sha256(raw).hexdigest() == expected, 'Original HTML preview changed')
    operator._save(target, raw, html.MAX_HTML_BYTES)
    return {'review': value, 'html_bytes_sha256': expected, 'html_byte_count': len(raw),
            'external_resources_loaded': False}


def verify(*args, target, expected, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private retained HTML digest required')
    value, raw = _values(*args, target=target)
    require(sha256(raw).hexdigest() == expected and batch._private_bytes(target, html.MAX_HTML_BYTES) == raw,
            'Retained offline review HTML differs')
    return {'review': value, 'html_bytes_sha256': expected, 'html_byte_count': len(raw),
            'external_resources_loaded': False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        for flag in ('specification', 'measurement-report', 'acceptance-report'):
            p.add_argument('--' + flag, type=Path, required=True)
            p.add_argument('--' + flag + '-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    args = (a.specification, a.specification_sha256, a.measurement_report, a.measurement_report_sha256,
            a.acceptance_report, a.acceptance_report_sha256)
    try:
        if a.operation == 'preview':
            result = preview(*args, confirmed=True)
        else:
            action = export if a.operation == 'export' else verify
            result = action(*args, target=a.output, expected=a.expected_sha256, confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result['html_bytes_sha256'])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Offline review refused; inspect exact retained source report identities.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
