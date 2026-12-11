"""Author and preflight a private source-only pilot manifest.

This intentionally separates shallow role and binding checks from full
original-source reproduction. Failed prerequisites are reported by fixed
role and state, never by echoing private paths or exception text.
"""
import argparse
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_worklist_trial_operator as trialop
from . import task_context_pilot_delivery_advisory_investigation_worklist_trial_adjudication_operator as reviewop
from . import task_context_pilot_delivery_advisory_investigation_worklist_trial_agreement_operator as agreeop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_delivery_advisory_trial_query as query
from . import task_context_pilot_delivery_advisory_trial_adjudication as review
from . import task_context_pilot_delivery_advisory_trial_agreement as agree
from . import task_context_pilot_delivery_advisory_trial_resolution as resolve
from . import task_context_pilot_delivery_advisory_trial_policy as policy
from . import task_context_pilot_delivery_advisory_trial_economics as economics
from . import task_context_pilot_delivery_advisory_trial_brief as brief
from . import task_context_pilot_delivery_advisory_trial_review_manifest as manifest
from . import task_context_pilot_delivery_advisory_review_client as client

FORMAT = 'openworkgraph.delivery-advisory-pilot-manifest-preflight.v1'
PIN = 'advisory_pilot_manifest_preflight_sha256'
MAX_BYTES = 64 * 1024
STATES = ('verified_shallow', 'omitted_optional', 'missing', 'invalid_or_unreadable')
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest

ROLE_FORMATS = {
    'source_index': (trialop.SOURCE, trialop.MAX_INDEX_BYTES, None),
    'specification': (matrix.SPEC, matrix.MAX_SPEC_BYTES, None),
    'attempt_index': (trialop.ATTEMPTS, trialop.MAX_INDEX_BYTES, None),
    'trial_report': (matrix.FORMAT, matrix.MAX_REPORT_BYTES, matrix.PIN),
    'selection': (review.SELECTION, review.MAX_SELECTION_BYTES, None),
    'reviewer_index': (agreeop.INDEX, agreeop.MAX_INDEX_BYTES, None),
    'agreement_report': (agree.FORMAT, agree.MAX_REPORT_BYTES, agree.PIN),
    'criteria': (policy.SPEC, policy.MAX_SPEC_BYTES, None),
    'tariff_roster': (economics.SPEC, economics.MAX_SPEC_BYTES, None),
    'resolution_declaration': (resolve.DECLARATION, resolve.MAX_DECLARATION_BYTES, None),
    'disposition_declaration': (brief.DECLARATION, brief.MAX_DECLARATION_BYTES, None),
}


def _json(raw, limit):
    value = client.decode(raw, limit)
    require(isinstance(value, dict) and canonical(value) == raw, 'Canonical source object required')
    return value


def _preparation(path, expected):
    root = clientop._root(path, verify=True)
    clientop.ws.exact_names(root, reviewop.FILES)
    raw = batch._private_bytes(root / reviewop.RECEIPT, reviewop.MAX_RECEIPT_BYTES)
    receipt = _json(raw, reviewop.MAX_RECEIPT_BYTES)
    client._pinned(receipt, expected, reviewop.PIN, reviewop.FORMAT)
    packet_raw = batch._private_bytes(root / reviewop.PACKET, review.MAX_PACKET_BYTES)
    custody_raw = batch._private_bytes(root / reviewop.CUSTODY, review.MAX_PACKET_BYTES)
    require(sha256(packet_raw).hexdigest() == receipt['review_packet_bytes_sha256']
            and sha256(custody_raw).hexdigest() == receipt['private_custody_bytes_sha256'],
            'Retained preparation artifact bytes differ')
    packet = _json(packet_raw, review.MAX_PACKET_BYTES)
    custody = _json(custody_raw, review.MAX_PACKET_BYTES)
    mapping = review._bindings(packet, custody, receipt['private_custody_sha256'])
    require(len(mapping) == receipt['selected_review_unit_count']
            and receipt['declared_model_labels_omitted_from_packet'] is True
            and all(receipt[key] is False for key in ('reviewer_blinding_independently_verified',
                'network_request_attempted', 'execution_authorized', 'external_distribution_authorized')),
            'Retained preparation receipt differs')
    clientop.ws.exact_names(root, reviewop.FILES)
    return receipt, (raw, packet_raw, custody_raw)


def _read(name, binding):
    path = Path(binding['path'])
    expected = binding['sha256']
    if name == 'preparation_root':
        return _preparation(path, expected)
    fmt, limit, field = ROLE_FORMATS[name]
    raw = batch._private_bytes(path, limit)
    value = _json(raw, limit)
    require(value.get('format') == fmt, 'Private role format differs')
    if field is None:
        require(sha256(raw).hexdigest() == expected, 'Private role canonical byte digest differs')
    else:
        client._pinned(value, expected, field, fmt)
    return value, (raw,)


def _matches(values, roles, predicate):
    if any(name not in values for name in roles):
        return 'not_checked_missing_or_invalid_role'
    try:
        predicate(*(values[name] for name in roles))
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        return 'mismatch'
    return 'matched'


def _cross_checks(values, source):
    pins = {name: binding['sha256'] if binding else None for name, binding in source['sources'].items()}
    checks = []

    def check(name, roles, predicate):
        checks.append({'check': name, 'roles': list(roles), 'state': _matches(values, roles, predicate)})

    def validate_spec(spec):
        matrix.validate(spec, pins['specification'])

    def source_spec(index, spec):
        trialop._source(index)
        require(index['declared_study_id'] == spec['declared_study_id'] and index['arms'] == spec['arms']
                and index['replicates'] == spec['replicates']
                and [(row['case_id'], row['scope']['sha256'], row['exchange']['sha256']) for row in index['cases']]
                == [(row['case_id'], row['scope_sha256'], row['retained_exchange_sha256']) for row in spec['cases']],
                'Source index and frozen study differ')

    def attempt_spec(spec, index):
        trialop._attempts(index, spec, pins['specification'], {})

    def trial_report(spec, report):
        query.source(spec, pins['specification'], report, pins['trial_report'])

    def selection(value):
        review.validate_selection(value, pins['selection'])
        require(value['frozen_specification_sha256'] == pins['specification']
                and value['trial_report_sha256'] == pins['trial_report'], 'Selection source differs')

    def preparation(value):
        require(value['frozen_specification_sha256'] == pins['specification']
                and value['trial_report_sha256'] == pins['trial_report']
                and value['selection_sha256'] == pins['selection'], 'Preparation source differs')

    def agreement(value, preparation_receipt):
        resolve._source(value, pins['agreement_report'])
        require(value['frozen_specification_sha256'] == pins['specification']
                and value['trial_report_sha256'] == pins['trial_report']
                and value['selection_sha256'] == pins['selection']
                and value['review_packet_bytes_sha256'] == preparation_receipt['review_packet_bytes_sha256']
                and value['private_custody_sha256'] == preparation_receipt['private_custody_sha256'],
                'Agreement source differs')

    def reviewer_index(index, agreement_report):
        agreeop._index(index, pins['preparation_root'])
        require([row['sha256'] for row in index['declarations']] ==
                [row['declaration_bytes_sha256'] for row in agreement_report['reviewers']],
                'Reviewer roster and agreement declarations differ')

    check('frozen_specification_schema', ('specification',), validate_spec)
    check('source_index_frozen_study', ('source_index', 'specification'), source_spec)
    check('attempt_index_frozen_study', ('specification', 'attempt_index'), attempt_spec)
    check('trial_report_roster_arithmetic', ('specification', 'trial_report'), trial_report)
    check('selection_original_trial_report', ('selection', 'specification', 'trial_report'),
          lambda value, *_: selection(value))
    check('preparation_original_selection', ('preparation_root', 'selection', 'trial_report'),
          lambda value, *_: preparation(value))
    check('agreement_original_preparation', ('agreement_report', 'preparation_root'), agreement)
    check('reviewer_roster_agreement', ('reviewer_index', 'agreement_report'), reviewer_index)
    check('criteria_frozen_study', ('specification', 'criteria'),
          lambda spec, value: policy.validate(spec, pins['specification'], value, pins['criteria']))
    check('tariff_roster_frozen_study', ('specification', 'tariff_roster'),
          lambda spec, value: economics.validate(spec, pins['specification'], value, pins['tariff_roster']))
    if pins['resolution_declaration'] is not None:
        check('resolution_original_agreement', ('agreement_report', 'resolution_declaration'),
              lambda value, declaration: resolve.project(value, pins['agreement_report'], declaration,
                                                        pins['resolution_declaration']))
    if pins['disposition_declaration'] is not None:
        # Exact brief binding can only be checked after complete reproduction.
        # Do not generate or infer a new brief here.
        checks.append({'check': 'disposition_original_brief', 'roles': ['disposition_declaration'],
                       'state': 'requires_full_package_reproduction'})
    return checks


def _pass(value, expected):
    manifest.validate(value, expected)
    rows, values, raws = [], {}, {}
    for name in manifest.FIELDS:
        item = value['sources'][name]
        row = {'role': name, 'source_sha256': item['sha256'] if item else None,
               'digest_kind': item['digest_kind'] if item else None}
        if item is None:
            row['state'] = STATES[1]
        elif not Path(item['path']).exists():
            row['state'] = STATES[2]
        else:
            try:
                values[name], raws[name] = _read(name, item)
                row['state'] = STATES[0]
            except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
                row['state'] = STATES[3]
        rows.append(row)
    checks = _cross_checks(values, value)
    counts = {state: sum(row['state'] == state for row in rows) for state in STATES}
    result = {'format': FORMAT, 'manifest_bytes_sha256': expected,
              'declared_manifest_id': value['declared_manifest_id'], 'roles': rows,
              'role_state_counts': counts, 'cross_checks': checks,
              'all_declared_role_bytes_shallow_verified': counts[STATES[2]] == counts[STATES[3]] == 0,
              'all_performed_cross_checks_matched': all(row['state'] in (
                  'matched', 'requires_full_package_reproduction') for row in checks),
              'full_source_reproduction_required': True, 'retained_attempt_sources_reproduced': False,
              'provider_contacted': False, 'deployment_approved': False,
              'execution_authorized': False, 'external_distribution_authorized': False}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private manifest preflight exceeds byte budget')
    return result, raws


def preflight_value(value, expected, *, confirmed=False):
    require(confirmed is True, 'Explicit private manifest preflight required')
    first = _pass(value, expected)
    require(_pass(value, expected) == first, 'Private role artifacts changed during shallow preflight')
    return first[0]


def preflight(path, expected, *, confirmed=False):
    require(confirmed is True, 'Explicit private manifest preflight required')
    raw, value = operator._canonical_file(path, expected, manifest.MAX_BYTES)
    operator._separate([Path(path), *manifest.paths(value, expected)])
    result = preflight_value(value, expected, confirmed=True)
    require(operator._canonical_file(path, expected, manifest.MAX_BYTES)[0] == raw,
            'Original manifest changed during shallow preflight')
    return result


def author(manifest_id, sources, *, confirmed=False):
    require(confirmed is True, 'Explicit private manifest authoring required')
    value = manifest.specification(manifest_id, sources)
    expected = digest(value)
    return {'manifest': value, 'manifest_bytes_sha256': expected,
            'preflight': preflight_value(value, expected, confirmed=True)}


def export_manifest(manifest_id, sources, target, expected, *, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private manifest preview required')
    result = author(manifest_id, sources, confirmed=True)
    require(result['manifest_bytes_sha256'] == expected, 'Original private manifest preview changed')
    operator._separate([Path(target), *manifest.paths(result['manifest'], expected)])
    # A missing source may be intentionally retained for diagnostics;
    # export never implies that the manifest is ready for package creation.
    operator._save(target, canonical(result['manifest']), manifest.MAX_BYTES)
    return result['preflight']


def _parser():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('author', 'export', 'preflight'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation == 'preflight':
            p.add_argument('--manifest', type=Path, required=True)
            p.add_argument('--manifest-sha256', required=True)
        else:
            p.add_argument('--manifest-id', required=True)
            for role in manifest.FIELDS:
                flag = role.replace('_', '-')
                p.add_argument('--' + flag, nargs=2, metavar=('PATH', 'SHA256'),
                               required=role not in manifest.OPTIONAL_FIELDS)
            if operation == 'export':
                p.add_argument('--output', type=Path, required=True)
                p.add_argument('--expected-sha256', required=True)
    return parser


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    try:
        if a.operation == 'preflight':
            result = preflight(a.manifest, a.manifest_sha256, confirmed=True)
            pin = result[PIN]
        else:
            sources = {role: manifest.binding(role, *getattr(a, role)) if getattr(a, role) is not None else None
                       for role in manifest.FIELDS}
            if a.operation == 'author':
                result = author(a.manifest_id, sources, confirmed=True)
                pin = result['manifest_bytes_sha256']
            else:
                result = export_manifest(a.manifest_id, sources, a.output, a.expected_sha256, confirmed=True)
                pin = a.expected_sha256
        print(canonical(result).decode('ascii') if a.show_private_json else pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Manifest authoring or preflight refused; inspect exact private source roles.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
