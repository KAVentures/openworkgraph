"""Compare exact pinned customer pilot and cohort snapshots offline."""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_operator as local
from . import task_context_pilot_delivery_advisory_investigation_cohort as cohort
from . import task_context_pilot_delivery_advisory_customer_pilot_outcome_bridge as bridge
from . import task_context_pilot_delivery_advisory_review_client as client
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

require = matrix.require
canonical = matrix.canonical


def _read_report(path, expected):
    raw = batch._private_bytes(path, cohort.MAX_REPORT_BYTES)
    value = client.decode(raw, cohort.MAX_REPORT_BYTES)
    require(canonical(value) == raw and value[cohort.PIN] == expected, 'Exact retained cohort report required')
    return raw, value


def _values(spec_path, spec_pin, observations_path, observations_pin, cohort_spec_path, cohort_spec_pin,
            cohort_report_path, cohort_report_pin, index_path, index_pin, target=None):
    operator._separate([Path(p) for p in (spec_path, observations_path, cohort_spec_path, cohort_report_path,
                                        index_path, target) if p is not None])
    spec, observations, _, raw = local._material(spec_path, spec_pin, observations_path, observations_pin)
    cs_raw, cs = operator._canonical_file(cohort_spec_path, cohort_spec_pin, cohort.MAX_SPEC_BYTES)
    report_raw, report = _read_report(cohort_report_path, cohort_report_pin)
    index_raw, value = operator._canonical_file(index_path, index_pin, bridge.MAX_BYTES)
    result = bridge.project(spec, spec_pin, observations, observations_pin, cs, cohort_spec_pin,
                            report, cohort_report_pin, value, index_pin)
    require(local._material(spec_path, spec_pin, observations_path, observations_pin)[3] == raw
            and operator._canonical_file(cohort_spec_path, cohort_spec_pin, cohort.MAX_SPEC_BYTES)[0] == cs_raw
            and _read_report(cohort_report_path, cohort_report_pin)[0] == report_raw
            and operator._canonical_file(index_path, index_pin, bridge.MAX_BYTES)[0] == index_raw,
            'Original customer pilot outcome bridge sources changed')
    return result


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private retained outcome bridge inspection required')
    return _values(*args)


def export(*args, target, expected, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private outcome bridge preview required')
    result = _values(*args, target=target)
    require(result[bridge.PIN] == expected, 'Original outcome bridge preview changed')
    operator._save(target, canonical(result), bridge.MAX_BYTES)
    return result


def verify(*args, target, expected, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private retained outcome bridge digest required')
    result = _values(*args, target=target)
    require(result[bridge.PIN] == expected and batch._private_bytes(target, bridge.MAX_BYTES) == canonical(result),
            'Retained outcome bridge differs from exact pinned snapshot comparison')
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        for flag in ('specification', 'observations', 'cohort-specification', 'cohort-report', 'bridge-index'):
            p.add_argument('--' + flag, type=Path, required=True)
            p.add_argument('--' + flag + '-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    args = (a.specification, a.specification_sha256, a.observations, a.observations_sha256,
            a.cohort_specification, a.cohort_specification_sha256, a.cohort_report, a.cohort_report_sha256,
            a.bridge_index, a.bridge_index_sha256)
    try:
        if a.operation == 'preview':
            result = preview(*args, confirmed=True)
        else:
            action = export if a.operation == 'export' else verify
            result = action(*args, target=a.output, expected=a.expected_sha256, confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[bridge.PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Outcome bridge refused; inspect exact frozen customer and cohort snapshot custody.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
