"""Author and reproduce local customer-pilot measurement, assessment and byte custody.

All paths and independent pins are explicit. This operator reads retained
private artifacts only; it performs no source-system queries or AI requests.
"""
import argparse
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_customer_pilot as pilot
from . import task_context_pilot_delivery_advisory_customer_pilot_assessment as assess
from . import task_context_pilot_delivery_advisory_customer_pilot_custody as custody
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-local-report.v1'
PIN = 'advisory_customer_pilot_local_report_sha256'
MAX_REPORT_BYTES = 8 * 1024 * 1024
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _read(path, expected, limit):
    require(path is not None and matrix.pin(expected), 'Complete exact private source binding required')
    return operator._canonical_file(Path(path), expected, limit)


def _optional(path, expected, limit):
    require((path is None) == (expected is None), 'Complete optional source binding required')
    return (None, None) if path is None else _read(path, expected, limit)


@replay.unchanged_sources
def _material(spec_path, spec_pin, observations_path=None, observations_pin=None,
              declaration_path=None, declaration_pin=None, additional=()):
    paths = [Path(p) for p in (spec_path, observations_path, declaration_path, *additional) if p is not None]
    operator._separate(paths)
    raw, spec = _read(spec_path, spec_pin, pilot.MAX_BYTES)
    pilot.validate(spec, spec_pin)
    observed_raw, observations = _optional(observations_path, observations_pin, pilot.MAX_BYTES)
    assessed_raw, declaration = _optional(declaration_path, declaration_pin, assess.MAX_BYTES)
    if observations is not None:
        pilot.validate_observations(spec, spec_pin, observations, observations_pin)
    require(declaration is None or observations is not None, 'Assessment requires exact observations')
    if declaration is not None:
        assess.validate(spec, spec_pin, observations, observations_pin, declaration, declaration_pin)
    return spec, observations, declaration, (raw, observed_raw, assessed_raw)


def _blank(spec, expected):
    return pilot.observations(spec, expected, [
        pilot.observation(row['occurrence_id'], metrics=dict.fromkeys(pilot.METRICS), costs=dict.fromkeys(pilot.COSTS))
        for row in pilot.slots(spec, expected)])


def _template(kind, spec_path, spec_pin, observations_path=None, observations_pin=None,
              declaration_path=None, declaration_pin=None, collector=None, assessor=None, additional=()):
    spec, observations, declaration, raw = _material(spec_path, spec_pin, observations_path, observations_pin,
                                                      declaration_path, declaration_pin, additional)
    require(kind in ('observations', 'assessment', 'evidence-index'), 'Supported customer pilot template required')
    if kind == 'observations':
        require(observations is declaration is collector is assessor is None, 'Unexpected observation template source')
        result = _blank(spec, spec_pin)
    elif kind == 'assessment':
        require(observations is not None and declaration is None, 'Assessment template requires observations only')
        result = assess.template(spec, spec_pin, observations, observations_pin, collector, assessor)
    else:
        require(observations is not None and collector is assessor is None, 'Evidence index requires observations')
        result = custody.template(spec, spec_pin, observations, observations_pin, declaration, declaration_pin)
    require(_material(spec_path, spec_pin, observations_path, observations_pin, declaration_path,
                      declaration_pin, additional)[3] == raw, 'Original customer pilot template source changed')
    return {'kind': kind, 'template': result, 'template_bytes_sha256': digest(result),
            'deployment_approved': False, 'execution_authorized': False}


def preview_template(*args, confirmed=False):
    require(confirmed is True, 'Explicit private customer pilot template required')
    return _template(*args)


def export_template(*args, target, expected, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private template preview required')
    result = _template(*args, additional=(Path(target),))
    require(result['template_bytes_sha256'] == expected, 'Original private template preview changed')
    operator._save(target, canonical(result['template']), custody.MAX_INDEX_BYTES)
    return expected


def _artifact_sizes(index, protected):
    paths = [Path(row['path']) for row in index['artifacts'] if row['path'] is not None]
    operator._separate([*protected, *paths])
    sizes = {}
    total = 0
    for row in index['artifacts']:
        if row['path'] is None:
            continue
        path = Path(row['path'])
        expected = row['evidence_bytes_sha256']
        require(total < custody.MAX_TOTAL_ARTIFACT_BYTES, 'Private evidence total byte budget exceeded')
        raw = batch._private_bytes(path, min(custody.MAX_ARTIFACT_BYTES,
                                            custody.MAX_TOTAL_ARTIFACT_BYTES - total))
        require(sha256(raw).hexdigest() == expected, 'Original declared evidence bytes differ')
        sizes[expected] = len(raw)
        total += len(raw)
    return sizes


def _values(spec_path, spec_pin, observations_path, observations_pin,
            declaration_path=None, declaration_pin=None, index_path=None, index_pin=None, target=None, additional=(), *, artifact_reader=None):
    reader = _artifact_sizes if artifact_reader is None else artifact_reader
    protected = [Path(p) for p in (spec_path, observations_path, declaration_path, index_path, target, *additional) if p is not None]
    operator._separate(protected)
    spec, observations, declaration, original = _material(spec_path, spec_pin, observations_path, observations_pin,
                                                           declaration_path, declaration_pin)
    require(observations is not None, 'Exact retained observations required')
    index_raw, index = _optional(index_path, index_pin, custody.MAX_INDEX_BYTES)
    measurement = pilot.project(spec, spec_pin, observations, observations_pin)
    assessment = None if declaration is None else assess.project(
        spec, spec_pin, observations, observations_pin, declaration, declaration_pin)
    report = None
    if index is not None:
        custody.validate(spec, spec_pin, observations, observations_pin, index, index_pin, declaration, declaration_pin)
        sizes = reader(index, protected)
        report = custody.project(spec, spec_pin, observations, observations_pin, index, index_pin, sizes,
                                 declaration, declaration_pin)
        require(reader(index, protected) == sizes, 'Original declared evidence inventory changed')
    require(_material(spec_path, spec_pin, observations_path, observations_pin, declaration_path,
                      declaration_pin)[3] == original
            and _optional(index_path, index_pin, custody.MAX_INDEX_BYTES)[0] == index_raw,
            'Original customer pilot declaration changed during reproduction')
    result = {'format': FORMAT, 'frozen_specification_sha256': spec_pin,
              'observations_bytes_sha256': observations_pin, 'assessment_declaration_bytes_sha256': declaration_pin,
              'evidence_index_bytes_sha256': index_pin, 'measurement': measurement, 'assessment': assessment,
              'evidence_custody': report, 'original_declarations_reproduced': True,
              'declared_available_evidence_bytes_verified': report is not None,
              'source_system_outcomes_independently_verified': False, 'provider_contacted': False,
              'roi_established': False, 'deployment_approved': False,
              'execution_authorized': False, 'external_distribution_authorized': False}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_REPORT_BYTES, 'Private customer pilot report exceeds budget')
    return result


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private customer pilot reproduction required')
    return _values(*args)


def export(*args, target, expected, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private customer pilot preview required')
    result = _values(*args, target=target)
    require(result[PIN] == expected, 'Original customer pilot preview changed')
    operator._save(target, canonical(result), MAX_REPORT_BYTES)
    return result


def verify(*args, target, expected, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent retained customer pilot digest required')
    result = _values(*args, target=target)
    require(result[PIN] == expected and batch._private_bytes(target, MAX_REPORT_BYTES) == canonical(result),
            'Retained customer pilot differs from exact original reproduction')
    return result


def _parser():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('template', 'export-template', 'preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        for flag in ('specification', 'observations', 'assessment'):
            p.add_argument('--' + flag, type=Path, required=flag == 'specification')
            p.add_argument('--' + flag + '-sha256', required=flag == 'specification')
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation.endswith('template'):
            p.add_argument('--kind', required=True, choices=('observations', 'assessment', 'evidence-index'))
            p.add_argument('--collector-label')
            p.add_argument('--assessor-label')
        else:
            p.add_argument('--evidence-index', type=Path)
            p.add_argument('--evidence-index-sha256')
        if operation.startswith(('export', 'verify')):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    return parser


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    sources = (a.specification, a.specification_sha256, a.observations, a.observations_sha256,
               a.assessment, a.assessment_sha256)
    try:
        if a.operation.endswith('template'):
            args = (a.kind, *sources, a.collector_label, a.assessor_label)
            if a.operation == 'template':
                result = preview_template(*args, confirmed=True)
                pin = result['template_bytes_sha256']
            else:
                pin = export_template(*args, target=a.output, expected=a.expected_sha256, confirmed=True)
                result = {'template_bytes_sha256': pin}
        else:
            args = (*sources, a.evidence_index, a.evidence_index_sha256)
            if a.operation == 'preview':
                result = preview(*args, confirmed=True)
            else:
                action = export if a.operation == 'export' else verify
                result = action(*args, target=a.output, expected=a.expected_sha256, confirmed=True)
            pin = result[PIN]
        print(canonical(result).decode('ascii') if a.show_private_json else pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Customer pilot refused; inspect exact private declarations and evidence custody.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
