"""Reproduce joint declared economics from exact original private sources."""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_operator as local
from . import task_context_pilot_delivery_advisory_customer_pilot_joint_economics as joint
from . import task_context_pilot_delivery_advisory_customer_pilot_cost_ledger as ledger
from . import task_context_pilot_delivery_advisory_customer_pilot_custody as custody
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-joint-economics-local.v1'
PIN = 'advisory_customer_pilot_joint_economics_local_sha256'
MAX_BYTES = 8 * 1024 * 1024
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _values(spec_path, spec_pin, observations_path, observations_pin, assessment_path, assessment_pin,
            ledger_path, ledger_pin, index_path=None, index_pin=None, target=None, *, additional=(), artifact_reader=None):
    reader = local._artifact_sizes if artifact_reader is None else artifact_reader
    protected = [Path(p) for p in (spec_path, observations_path, assessment_path, ledger_path, index_path, target, *additional)
                 if p is not None]
    operator._separate(protected)
    source = (spec_path, spec_pin, observations_path, observations_pin, assessment_path, assessment_pin)
    spec, observations, assessment, raw = local._material(*source)
    require(assessment is not None, 'Exact separate assessment declaration required')
    ledger_raw, value = operator._canonical_file(ledger_path, ledger_pin, ledger.MAX_BYTES)
    index_raw, index = local._optional(index_path, index_pin, custody.MAX_INDEX_BYTES)
    sizes = None
    if index is not None:
        custody.validate(spec, spec_pin, observations, observations_pin, index, index_pin, assessment, assessment_pin)
        sizes = reader(index, protected)
    result = joint.project(spec, spec_pin, observations, observations_pin, assessment, assessment_pin,
                           value, ledger_pin, evidence_index=index, evidence_index_pin=index_pin, verified_sizes=sizes)
    require(local._material(*source)[3] == raw
            and operator._canonical_file(ledger_path, ledger_pin, ledger.MAX_BYTES)[0] == ledger_raw
            and local._optional(index_path, index_pin, custody.MAX_INDEX_BYTES)[0] == index_raw
            and (index is None or reader(index, protected) == sizes),
            'Original joint economics sources changed during reproduction')
    report = {'format': FORMAT, 'joint_economics': result, 'joint_economics_sha256': result[joint.PIN],
              'original_declarations_reproduced': True,
              'declared_available_observation_assessment_evidence_bytes_verified': sizes is not None,
              'cost_ledger_source_artifact_bytes_verified_in_this_operation': False,
              'actual_total_billing_verified': False, 'source_system_outcomes_independently_verified': False,
              'roi_established': False, 'deployment_approved': False, 'execution_authorized': False,
              'external_distribution_authorized': False}
    report[PIN] = digest(report)
    require(len(canonical(report)) <= MAX_BYTES, 'Private joint economics report exceeds byte budget')
    return report


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private joint economics reproduction required')
    return _values(*args)


def export(*args, target, expected, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private joint economics preview required')
    result = _values(*args, target=target)
    require(result[PIN] == expected, 'Original joint economics preview changed')
    operator._save(target, canonical(result), MAX_BYTES)
    return result


def verify(*args, target, expected, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent retained joint economics digest required')
    result = _values(*args, target=target)
    require(result[PIN] == expected and batch._private_bytes(target, MAX_BYTES) == canonical(result),
            'Retained joint economics differs from exact reproduction')
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        for flag in ('specification', 'observations', 'assessment', 'ledger', 'evidence-index'):
            p.add_argument('--' + flag, type=Path, required=flag != 'evidence-index')
            p.add_argument('--' + flag + '-sha256', required=flag != 'evidence-index')
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    args = (a.specification, a.specification_sha256, a.observations, a.observations_sha256,
            a.assessment, a.assessment_sha256, a.ledger, a.ledger_sha256,
            a.evidence_index, a.evidence_index_sha256)
    try:
        if a.operation == 'preview':
            result = preview(*args, confirmed=True)
        else:
            action = export if a.operation == 'export' else verify
            result = action(*args, target=a.output, expected=a.expected_sha256, confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Joint economics refused; inspect exact declared cost and qualification sources.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
