"""Reproduce explicit customer-pilot acceptance gates from private local sources.

The measurement and evidence declarations are freshly reproduced. Optional
matched investigation evidence is a pinned snapshot check, not fresh
reproduction of the original investigation history.
"""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_operator as local
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_outcome_bridge_operator as outcome
from . import task_context_pilot_delivery_advisory_customer_pilot as pilot
from . import task_context_pilot_delivery_advisory_customer_pilot_assessment as assess
from . import task_context_pilot_delivery_advisory_customer_pilot_custody as custody
from . import task_context_pilot_delivery_advisory_customer_pilot_outcome_bridge as bridge
from . import task_context_pilot_delivery_advisory_customer_pilot_acceptance as acceptance
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-local-acceptance.v1'
PIN = 'advisory_customer_pilot_local_acceptance_sha256'
MAX_BYTES = 2 * 1024 * 1024
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _template(path, pin, criteria_id, target=None):
    if target is not None:
        operator._separate([Path(path), Path(target)])
    raw, spec = operator._canonical_file(path, pin, pilot.MAX_BYTES)
    pilot.validate(spec, pin)
    value = {'format': acceptance.SPEC, 'frozen_specification_sha256': pin,
             'criteria_id': matrix.label(criteria_id),
             'arms': [{'arm_id': arm['arm_id'], 'threshold_basis_points': dict.fromkeys(acceptance.METRICS)}
                      for arm in spec['arms']]}
    require(operator._canonical_file(path, pin, pilot.MAX_BYTES)[0] == raw, 'Frozen pilot specification changed')
    return {'editable_definition': value, 'definition_bytes_sha256': digest(value),
            'complete_declaration': False, 'execution_authorized': False}


def template(path, pin, criteria_id, *, confirmed=False):
    require(confirmed is True, 'Explicit private acceptance criteria template required')
    return _template(path, pin, criteria_id)


def export_template(path, pin, criteria_id, target, expected, *, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private template preview required')
    result = _template(path, pin, criteria_id, target)
    require(result['definition_bytes_sha256'] == expected, 'Original criteria template preview changed')
    operator._save(target, canonical(result['editable_definition']), acceptance.MAX_BYTES)
    return expected


def _values(sources, criteria_path, criteria_pin, matched_sources=None, target=None, *, additional=(), include_measurement=False, artifact_reader=None):
    require(isinstance(sources, (list, tuple)) and len(sources) == 8,
            'Exact customer pilot source tuple required')
    require(matched_sources is None or isinstance(matched_sources, (list, tuple)) and len(matched_sources) == 6
            and all(value is not None for value in matched_sources), 'Complete optional matched outcome sources required')
    spec_path, spec_pin, observation_path, observation_pin = sources[:4]
    paths = [Path(p) for p in (*sources[::2], criteria_path, target,
                              *(matched_sources[::2] if matched_sources else ()), *additional) if p is not None]
    operator._separate(paths)
    spec, observations, _, source_raw = local._material(*sources[:6])
    raw, criteria = operator._canonical_file(criteria_path, criteria_pin, acceptance.MAX_BYTES)
    acceptance.validate(spec, spec_pin, criteria, criteria_pin)
    protected = (Path(criteria_path), *((Path(target),) if target is not None else ()),
                 *(tuple(Path(p) for p in matched_sources[::2]) if matched_sources else ()),
                 *(Path(p) for p in additional))
    result = local._values(*sources, additional=protected, artifact_reader=artifact_reader)
    assessment, evidence = result['assessment'], result['evidence_custody']
    matched = None if matched_sources is None else outcome._values(*sources[:4], *matched_sources)
    value = acceptance.project(
        spec, spec_pin, observations, observation_pin, criteria, criteria_pin,
        assessment=assessment, assessment_pin=assessment[assess.PIN] if assessment is not None else None,
        evidence=evidence, evidence_pin=evidence[custody.PIN] if evidence is not None else None,
        matched=matched, matched_pin=matched[bridge.PIN] if matched is not None else None)
    require(local._material(*sources[:6])[3] == source_raw
            and operator._canonical_file(criteria_path, criteria_pin, acceptance.MAX_BYTES)[0] == raw,
            'Original customer pilot acceptance sources changed')
    report = {'format': FORMAT, 'frozen_specification_sha256': spec_pin,
              'observations_bytes_sha256': observation_pin, 'criteria_bytes_sha256': criteria_pin,
              'measurement_report_sha256': result[local.PIN],
              'acceptance': value, 'customer_declarations_reproduced': True,
              'declared_available_evidence_bytes_verified': result['declared_available_evidence_bytes_verified'],
              'matched_cohort_snapshot_checked': matched is not None,
              'matched_cohort_original_sources_reproduced': False,
              'source_system_outcomes_independently_verified': False,
              'commercial_readiness_established': False, 'deployment_approved': False,
              'execution_authorized': False, 'external_distribution_authorized': False}
    report[PIN] = digest(report)
    require(len(canonical(report)) <= MAX_BYTES, 'Private customer acceptance exceeds byte budget')
    return (result, report) if include_measurement else report


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private customer acceptance reproduction required')
    return _values(*args)


def export(*args, target, expected, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private customer acceptance preview required')
    result = _values(*args, target=target)
    require(result[PIN] == expected, 'Original acceptance preview changed')
    operator._save(target, canonical(result), MAX_BYTES)
    return result


def verify(*args, target, expected, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent retained customer acceptance digest required')
    result = _values(*args, target=target)
    require(result[PIN] == expected and batch._private_bytes(target, MAX_BYTES) == canonical(result),
            'Retained acceptance differs from exact reproduction')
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
            p.add_argument('--criteria-id', required=True)
        else:
            for flag in ('observations', 'criteria'):
                _pair(p, flag, True)
            for flag in ('assessment', 'evidence-index', 'cohort-specification', 'cohort-report', 'bridge-index'):
                _pair(p, flag)
        if operation.startswith(('export', 'verify')):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        if a.operation.endswith('template'):
            args = (a.specification, a.specification_sha256, a.criteria_id)
            if a.operation == 'template':
                result = template(*args, confirmed=True)
                pin = result['definition_bytes_sha256']
            else:
                pin = export_template(*args, a.output, a.expected_sha256, confirmed=True)
                result = {'definition_bytes_sha256': pin}
        else:
            sources = (a.specification, a.specification_sha256, a.observations, a.observations_sha256,
                       a.assessment, a.assessment_sha256, a.evidence_index, a.evidence_index_sha256)
            matched = (a.cohort_specification, a.cohort_specification_sha256, a.cohort_report,
                       a.cohort_report_sha256, a.bridge_index, a.bridge_index_sha256)
            args = (sources, a.criteria, a.criteria_sha256,
                    None if all(value is None for value in matched) else matched)
            if a.operation == 'preview':
                result = preview(*args, confirmed=True)
            else:
                action = export if a.operation == 'export' else verify
                result = action(*args, target=a.output, expected=a.expected_sha256, confirmed=True)
            pin = result[PIN]
        print(canonical(result).decode('ascii') if a.show_private_json else pin)
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Customer acceptance refused; inspect exact declared sources and criteria.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
