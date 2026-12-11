"""Create a complete private customer pilot package without external requests.

The package reuses existing measurement, acceptance, cost ledger and review
operators. Exact private inputs are manifest-bound; original source bytes
are not copied. The package receipt is written last in an exclusive root.
An interrupted or altered package is not silently repaired or overwritten.
"""
import argparse
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_operator as local
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_acceptance_operator as accepted
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_cost_ledger_operator as costop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_joint_economics_operator as jointop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_joint_evidence_operator as evidenceop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_package_evidence as evidence_session
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_telemetry_binding_operator as telemetryop
from . import task_context_pilot_delivery_advisory_customer_pilot_package_manifest as manifest
from . import task_context_pilot_delivery_advisory_customer_pilot as pilot
from . import task_context_pilot_delivery_advisory_customer_pilot_review as review
from . import task_context_pilot_delivery_advisory_customer_pilot_review_html as html
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-package.v1'
FORMAT_V2 = 'openworkgraph.delivery-advisory-customer-pilot-package.v2'
PIN = 'advisory_customer_pilot_package_sha256'
MEASUREMENT = 'measurement.json'
ACCEPTANCE = 'acceptance.json'
REVIEW = 'review.json'
HTML = 'review.html'
LEDGER = 'cost-ledger.json'
JOINT = 'joint-economics.json'
EVIDENCE = 'joint-evidence.json'
TELEMETRY = 'telemetry-binding.json'
RECEIPT = 'package-receipt.json'
BASE_FILES = (MEASUREMENT, ACCEPTANCE, REVIEW, HTML)
LIMITS = {MEASUREMENT: local.MAX_REPORT_BYTES, ACCEPTANCE: accepted.MAX_BYTES,
          REVIEW: review.MAX_BYTES, HTML: html.MAX_HTML_BYTES,
          LEDGER: costop.MAX_BYTES, JOINT: jointop.MAX_BYTES, EVIDENCE: evidenceop.MAX_BYTES, TELEMETRY: telemetryop.MAX_BYTES, RECEIPT: 64 * 1024}
FALSE_FIELDS = ('provider_contacted', 'source_system_outcomes_independently_verified',
                'actual_total_billing_verified', 'commercial_readiness_established',
                'roi_established', 'deployment_approved', 'execution_authorized', 'external_distribution_authorized')
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _roles(value):
    present = value['sources']
    return (*BASE_FILES, *((LEDGER,) if present['cost_ledger'] is not None else ()),
            *((JOINT, EVIDENCE) if present['cost_ledger'] is not None and present['assessment'] is not None else ()),
            *((TELEMETRY,) if present.get('telemetry_binding') is not None else ()))


def _values(manifest_path, manifest_pin, root=None, additional=()):
    manifest_path = Path(manifest_path)
    raw, value = operator._canonical_file(manifest_path, manifest_pin, manifest.MAX_BYTES)
    manifest.validate(value, manifest_pin)
    protected = (manifest_path, *((Path(root),) if root is not None else ()), *(Path(p) for p in additional))
    operator._separate([*manifest.paths(value), *protected])
    reader = evidence_session.EvidenceReadSession((*manifest.paths(value), *protected))
    source = manifest.arguments(value, manifest.MEASUREMENT)
    criteria = manifest.pair(value, 'criteria')
    matched = manifest.arguments(value, manifest.MATCHED) if value['sources']['cohort_report'] is not None else None
    acceptance_roles = (*manifest.MEASUREMENT, 'criteria', *manifest.MATCHED)
    measurement, acceptance = accepted._values(
        source, *criteria, matched,
        additional=(*protected, *manifest.paths(value, exclude=acceptance_roles)), include_measurement=True, artifact_reader=reader)
    spec = local._material(*source[:2])[0]
    view = review.project(spec, source[1], measurement, measurement[local.PIN], acceptance, acceptance[accepted.PIN])
    reports = {MEASUREMENT: measurement, ACCEPTANCE: acceptance, REVIEW: view}
    files = {name: canonical(report) for name, report in reports.items()}
    files[HTML] = html.render(view, view[review.PIN])
    if value['sources']['cost_ledger'] is not None:
        cost_source = manifest.arguments(value, manifest.LEDGER)
        cost = costop._values(*cost_source, additional=(*protected, *manifest.paths(value, exclude=manifest.LEDGER)),
                              artifact_reader=reader)
        reports[LEDGER] = cost
        files[LEDGER] = canonical(cost)
        if value['sources']['assessment'] is not None:
            joint_roles = ('specification', 'observations', 'assessment', 'cost_ledger', 'evidence_index')
            joined = jointop._values(*manifest.arguments(value, joint_roles),
                                     additional=(*protected, *manifest.paths(value, exclude=joint_roles)),
                                     artifact_reader=reader)
            nested = joined['joint_economics']
            require(nested['assessment_report_sha256'] == measurement['assessment'][
                    jointop.joint.assess.PIN]
                    and nested['cost_ledger_report_sha256'] == cost['ledger'][costop.ledger.PIN]
                    and nested['evidence_custody_sha256'] == (measurement['evidence_custody'][
                        jointop.custody.PIN] if measurement['evidence_custody'] is not None else None),
                    'Joint economics differs from exact reproduced measurement or cost ledger')
            reports[JOINT] = joined
            files[JOINT] = canonical(joined)
            evidence_roles = (*joint_roles, 'cost_ledger_evidence_index')
            checked = evidenceop._values(*manifest.arguments(value, evidence_roles),
                                         additional=(*protected, *manifest.paths(value, exclude=evidence_roles)),
                                         artifact_reader=reader)
            require(checked['joint_economics_sha256'] == nested[jointop.joint.PIN],
                    'Joint evidence differs from exact reproduced economics')
            reports[EVIDENCE] = checked
            files[EVIDENCE] = canonical(checked)
    if value['sources'].get('telemetry_binding') is not None:
        roles = ('specification', 'telemetry_binding', 'observations', 'evidence_index')
        telemetry = telemetryop._values(*manifest.arguments(value, roles),
                                         additional=(*protected, *manifest.paths(value, exclude=roles)))
        reports[TELEMETRY] = telemetry
        files[TELEMETRY] = canonical(telemetry)
    reader.close()
    require(tuple(files) == _roles(value), 'Private package output roster differs')
    pins = {MEASUREMENT: measurement[local.PIN], ACCEPTANCE: acceptance[accepted.PIN],
            REVIEW: view[review.PIN], HTML: None,
            LEDGER: reports[LEDGER][costop.PIN] if LEDGER in reports else None,
            JOINT: reports[JOINT][jointop.PIN] if JOINT in reports else None,
            EVIDENCE: reports[EVIDENCE][evidenceop.PIN] if EVIDENCE in reports else None,
            TELEMETRY: reports[TELEMETRY][telemetryop.PIN] if TELEMETRY in reports else None}
    receipt = {'format': FORMAT_V2 if TELEMETRY in reports else FORMAT, 'manifest_bytes_sha256': manifest_pin,
               'manifest_id': value['manifest_id'], 'source_identities': manifest.identities(value),
               'frozen_specification_sha256': source[1], 'observations_bytes_sha256': source[3],
               'files': [{'name': name, 'byte_count': len(data), 'bytes_sha256': sha256(data).hexdigest(),
                          'logical_sha256': pins[name]} for name, data in files.items()],
               'original_customer_declarations_reproduced': True,
               'matched_cohort_snapshot_checked': matched is not None,
               'matched_cohort_original_sources_reproduced': False,
               'original_observation_assessment_evidence_index_checked': value['sources']['evidence_index'] is not None,
               'original_cost_ledger_evidence_index_checked': value['sources']['cost_ledger_evidence_index'] is not None,
               **dict.fromkeys(FALSE_FIELDS, False)}
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    require(all(0 < len(data) <= LIMITS[name] for name, data in files.items()),
            'Private customer package exceeds artifact byte budget')
    require(operator._canonical_file(manifest_path, manifest_pin, manifest.MAX_BYTES)[0] == raw,
            'Original customer package manifest changed')
    return files, receipt


def preview(path, expected, *, confirmed=False):
    require(confirmed is True, 'Explicit private customer package preview required')
    return _values(path, expected)[1]


def export(path, expected, root, receipt_pin, *, confirmed=False):
    require(confirmed is True and matrix.pin(receipt_pin), 'Independent private customer package preview required')
    root = clientop._root(root)
    files, receipt = _values(path, expected, root)
    require(receipt[PIN] == receipt_pin, 'Original customer package preview changed')
    root.mkdir(mode=0o700)
    for name, data in files.items():
        operator._save(root / name, data, LIMITS[name])
    clientop.ws.exact_names(root, tuple(files))
    require(all(batch._private_bytes(root / name, LIMITS[name]) == data for name, data in files.items()),
            'Exported package differs from exact reproduction')
    return receipt


def verify(path, expected, root, receipt_pin, *, confirmed=False):
    require(confirmed is True and matrix.pin(receipt_pin), 'Independent retained customer package digest required')
    root = clientop._root(root, verify=True)
    files, receipt = _values(path, expected, root)
    require(receipt[PIN] == receipt_pin, 'Original retained customer package identity differs')
    clientop.ws.exact_names(root, tuple(files))
    require(all(batch._private_bytes(root / name, LIMITS[name]) == data for name, data in files.items()),
            'Retained customer package differs from exact source reproduction')
    clientop.ws.exact_names(root, tuple(files))
    return receipt


def author(manifest_id, sources, *, confirmed=False):
    require(confirmed is True, 'Explicit private customer manifest authoring required')
    value = manifest.specification(manifest_id, sources)
    return {'manifest': value, 'manifest_bytes_sha256': digest(value),
            'source_artifacts_reproduced': False, 'execution_authorized': False}


def export_manifest(manifest_id, sources, target, expected, *, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private manifest preview required')
    result = author(manifest_id, sources, confirmed=True)
    require(result['manifest_bytes_sha256'] == expected, 'Original manifest preview changed')
    operator._separate([Path(target), *manifest.paths(result['manifest'])])
    operator._save(target, canonical(result['manifest']), manifest.MAX_BYTES)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('author', 'export-manifest', 'preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation in ('author', 'export-manifest'):
            p.add_argument('--manifest-id', required=True)
            for role in manifest.FIELDS:
                p.add_argument('--' + role.replace('_', '-'), nargs=2, metavar=('PATH', 'SHA256'),
                               required=role in manifest.REQUIRED)
            if operation == 'export-manifest':
                p.add_argument('--output', type=Path, required=True)
                p.add_argument('--expected-sha256', required=True)
        else:
            p.add_argument('--manifest', type=Path, required=True)
            p.add_argument('--manifest-sha256', required=True)
            if operation != 'preview':
                p.add_argument('--output-root', type=Path, required=True)
                p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        if a.operation in ('author', 'export-manifest'):
            sources = {role: manifest.binding(role, *getattr(a, role)) if getattr(a, role) is not None else None
                       for role in manifest.FIELDS}
            if a.operation == 'author':
                result = author(a.manifest_id, sources, confirmed=True)
            else:
                result = export_manifest(a.manifest_id, sources, a.output, a.expected_sha256, confirmed=True)
            pin = result['manifest_bytes_sha256']
        else:
            args = (a.manifest, a.manifest_sha256)
            if a.operation == 'preview':
                result = preview(*args, confirmed=True)
            else:
                action = export if a.operation == 'export' else verify
                result = action(*args, a.output_root, a.expected_sha256, confirmed=True)
            pin = result[PIN]
        print(canonical(result).decode('ascii') if a.show_private_json else pin)
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Customer package refused; inspect exact private manifest, sources and output custody.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
