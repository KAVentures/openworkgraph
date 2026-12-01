"""Byte custody for declared customer pilot measurement and assessment sources.

All digest fields used here identify declared evidence bytes, not a verified
semantic claim. The study's scope/configuration/contract digests are retained
as logical identities and are not incorrectly treated as raw file hashes.
A shared evidence artifact may support several claims, but byte identity
alone never establishes independent sources or correct measurements.
"""
from collections import Counter
from copy import deepcopy
from pathlib import Path

from . import task_context_pilot_delivery_advisory_customer_pilot as pilot
from . import task_context_pilot_delivery_advisory_customer_pilot_assessment as assess
from . import task_context_pilot_delivery_advisory_investigation_lineage_scope as scope
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

INDEX = 'openworkgraph.delivery-advisory-customer-pilot-evidence-index.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-evidence-custody.v1'
PIN = 'advisory_customer_pilot_evidence_custody_sha256'
MAX_INDEX_BYTES = 2 * 1024 * 1024
MAX_REPORT_BYTES = 4 * 1024 * 1024
MAX_ARTIFACT_BYTES = 8 * 1024 * 1024
MAX_TOTAL_ARTIFACT_BYTES = 128 * 1024 * 1024
MAX_ARTIFACTS = 4096
STATES = ('verified_bytes', 'declared_unavailable')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def references(spec, spec_pin, observations, observations_pin, declaration=None, declaration_pin=None):
    pilot.validate_observations(spec, spec_pin, observations, observations_pin)
    require((declaration is None) == (declaration_pin is None), 'Complete optional assessment binding required')
    if declaration is not None:
        assess.validate(spec, spec_pin, observations, observations_pin, declaration, declaration_pin)
    refs = []
    for slot, row in zip(pilot.slots(spec, spec_pin), observations['occurrences']):
        def add(role, pin):
            if pin is not None:
                refs.append({**slot, 'role': role, 'evidence_bytes_sha256': pilot._pin(pin)})
        for category, names in (('metrics', pilot.METRICS), ('costs_microunits', pilot.COSTS)):
            for name in names:
                item = row[category][name]
                if item is not None:
                    add(category + '.' + name, item['source_sha256'])
        for name in ('outcome', 'safety'):
            if row[name] is not None:
                add('reported.' + name, row[name]['source_sha256'])
        add('implementation_artifact', row['implementation_artifact_sha256'])
        if declaration is not None:
            assessed = declaration['occurrences'][int(slot['occurrence_id'][1:]) - 1]
            for name in ('outcome', 'quality', 'safety'):
                if assessed[name] is not None:
                    add('assessment.' + name, assessed[name]['evidence_sha256'])
    require(len(refs) <= MAX_ARTIFACTS, 'Declared evidence reference population exceeds budget')
    return refs


def artifact(expected, path=None):
    pilot._pin(expected)
    if path is not None:
        path = scope._path(str(path))
    return {'evidence_bytes_sha256': expected, 'path': path}


def index(spec, spec_pin, observations, observations_pin, artifacts, declaration=None, declaration_pin=None):
    value = {'format': INDEX, 'frozen_specification_sha256': spec_pin,
             'observations_bytes_sha256': observations_pin,
             'assessment_declaration_bytes_sha256': declaration_pin,
             'artifacts': deepcopy(list(artifacts))}
    validate(spec, spec_pin, observations, observations_pin, value, digest(value), declaration, declaration_pin)
    return value


def validate(spec, spec_pin, observations, observations_pin, value, expected, declaration=None, declaration_pin=None):
    refs = references(spec, spec_pin, observations, observations_pin, declaration, declaration_pin)
    matrix.exact(value, ('format', 'frozen_specification_sha256', 'observations_bytes_sha256',
                         'assessment_declaration_bytes_sha256', 'artifacts'))
    require(value['format'] == INDEX and value['frozen_specification_sha256'] == spec_pin
            and value['observations_bytes_sha256'] == observations_pin
            and value['assessment_declaration_bytes_sha256'] == declaration_pin
            and matrix.pin(expected) and digest(value) == expected
            and len(canonical(value)) <= MAX_INDEX_BYTES, 'Exact evidence artifact index required')
    rows = value['artifacts']
    expected_pins = sorted({row['evidence_bytes_sha256'] for row in refs})
    require(isinstance(rows, list) and len(rows) == len(expected_pins)
            and [row['evidence_bytes_sha256'] for row in rows] == expected_pins,
            'Every distinct declared evidence digest requires one exact ordered path or explicit null')
    paths = []
    for row in rows:
        matrix.exact(row, ('evidence_bytes_sha256', 'path'))
        artifact(**{'expected': row['evidence_bytes_sha256'], 'path': row['path']})
        if row['path'] is not None:
            path = Path(row['path'])
            require(path.resolve() == path and not path.is_symlink(),
                    'Canonical nonsymlink private evidence file required')
            paths.append(path)
    operator._separate(paths)
    return refs, paths


def template(spec, spec_pin, observations, observations_pin, declaration=None, declaration_pin=None):
    refs = references(spec, spec_pin, observations, observations_pin, declaration, declaration_pin)
    return index(spec, spec_pin, observations, observations_pin,
                 [artifact(pin) for pin in sorted({row['evidence_bytes_sha256'] for row in refs})],
                 declaration, declaration_pin)


def project(spec, spec_pin, observations, observations_pin, value, index_pin, verified_sizes,
            declaration=None, declaration_pin=None):
    refs, _ = validate(spec, spec_pin, observations, observations_pin, value, index_pin, declaration, declaration_pin)
    available = {row['evidence_bytes_sha256'] for row in value['artifacts'] if row['path'] is not None}
    require(isinstance(verified_sizes, dict) and set(verified_sizes) == available,
            'Exact verified byte inventory required for all declared available artifacts')
    for count in verified_sizes.values():
        matrix.integer(count, 1, MAX_ARTIFACT_BYTES)
    require(sum(verified_sizes.values()) <= MAX_TOTAL_ARTIFACT_BYTES, 'Verified evidence bytes exceed total budget')
    rows = []
    counts = Counter(row['evidence_bytes_sha256'] for row in refs)
    for row in value['artifacts']:
        pin = row['evidence_bytes_sha256']
        rows.append({'evidence_bytes_sha256': pin, 'state': STATES[0] if pin in available else STATES[1],
                     'byte_count': verified_sizes.get(pin), 'declared_reference_count': counts[pin]})
    references_rows = [{**row, 'artifact_state': STATES[0] if row['evidence_bytes_sha256'] in available else STATES[1]}
                       for row in refs]
    by_role = []
    for role in sorted({row['role'] for row in refs}):
        selected = [row for row in references_rows if row['role'] == role]
        by_role.append({'role': role, 'declared_reference_count': len(selected),
                        'verified_byte_reference_count': sum(row['artifact_state'] == STATES[0] for row in selected),
                        'unavailable_reference_count': sum(row['artifact_state'] == STATES[1] for row in selected)})
    occurrences = []
    for slot in pilot.slots(spec, spec_pin):
        selected = [row for row in references_rows if row['occurrence_id'] == slot['occurrence_id']]
        occurrences.append({**slot, 'declared_reference_count': len(selected),
                            'verified_byte_reference_count': sum(row['artifact_state'] == STATES[0] for row in selected),
                            'unavailable_reference_count': sum(row['artifact_state'] == STATES[1] for row in selected),
                            'has_declared_evidence': bool(selected),
                            'all_declared_reference_bytes_available': bool(selected) and all(
                                row['artifact_state'] == STATES[0] for row in selected)})
    result = {'format': FORMAT, 'frozen_specification_sha256': spec_pin,
              'observations_bytes_sha256': observations_pin, 'assessment_declaration_bytes_sha256': declaration_pin,
              'evidence_index_bytes_sha256': index_pin, 'distinct_declared_artifact_count': len(rows),
              'verified_artifact_count': len(available), 'declared_unavailable_artifact_count': len(rows) - len(available),
              'verified_artifact_byte_count': sum(verified_sizes.values()),
              'declared_reference_count': len(refs),
              'verified_byte_reference_count': sum(row['artifact_state'] == STATES[0] for row in references_rows),
              'reused_reference_count': len(refs) - len(rows),
              'artifacts': rows, 'references': references_rows, 'roles': by_role, 'occurrences': occurrences,
              'source_scope_logical_identity_reproduced': False, 'source_system_truth_verified': False,
              'measurement_correctness_verified': False, 'assessor_independence_verified': False,
              'independent_source_count_established': False, 'actual_total_billing_verified': False,
              'deployment_approved': False, 'execution_authorized': False, 'external_distribution_authorized': False}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_REPORT_BYTES, 'Evidence custody report exceeds private byte budget')
    return result
