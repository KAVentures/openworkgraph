"""Import explicit locally supplied material for exact human follow-up returns.

The existing follow-up route records human statements, not evidence. This
separate opt-in operation verifies local file bytes against an independently
retained artifact index and retains them under neutral names. It does not
inspect semantics, access the original source system, authenticate a person,
approve disclosure to an AI, or modify any source profile.

The caller must separately ensure that the private files are permitted to be
retained. A matching digest does not establish that the material is accurate,
complete, safe, redacted, or authorized for any other purpose.
"""
from collections import Counter
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_followup_operator as followup
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_operator as review
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_batch as storage
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_replay as replay

PREFIX = followup.PREFIX + '-material'
INDEX = PREFIX + '-index.v1'
FORMAT = PREFIX + '-package.v1'
PIN = 'branch_followup_material_package_sha256'
PAGE = PREFIX + '-page.v1'
PAGE_PIN = 'branch_followup_material_page_sha256'
RECEIPT = 'private-followup-material-receipt.json'
MAX_ARTIFACTS = 128
MAX_PER_REQUEST = 8
MAX_ARTIFACT_BYTES = 4 * 1024 * 1024
MAX_INDEX_BYTES = 1024 * 1024
MAX_RECEIPT_BYTES = 512 * 1024
MAX_PACKAGE_BYTES = 32 * 1024 * 1024
MATERIAL_STATE = 'material_supplied_unverified'
KINDS = ('private_text', 'private_document', 'private_image',
         'private_structured_data', 'private_other')
FIELDS = ('ordinal', 'reference', 'request_row_sha256', 'artifact_path',
          'artifact_bytes_sha256', 'artifact_byte_count', 'declared_kind')
FALSE_FIELDS = (
    'source_material_semantically_inspected', 'source_material_authenticity_verified',
    'source_system_accessed', 'source_truth_verified', 'source_redaction_verified',
    'material_safe_for_model_disclosure_verified', 'human_identity_authenticated',
    'permission_to_retain_independently_verified', 'external_distribution_authorized',
    'evidence_sufficiency_verified', 'human_question_answered',
    'return_statement_verified', 'profile_modified', 'workflow_completion_verified',
    'execution_authorized', 'original_paths_copied_into_package',
    'artifact_contents_executed', 'atomic_source_snapshot_verified',
)
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _path(path):
    return review._path(path)


def _eligible(summary, expected):
    followup._check(summary, expected, followup.SUMMARY_PIN, followup.SUMMARY)
    rows = summary['rows']
    require(isinstance(rows, list) and 0 < len(rows) <= followup.MAX_SELECTED,
            'Exact bounded selected return population required')
    refs = [row['reference'] for row in rows]
    require(refs == sorted(set(refs)), 'Exact ordered selected return roster required')
    eligible = {row['reference']: row['request_row_sha256'] for row in rows
                if row['return_state'] == MATERIAL_STATE}
    return eligible


def index(summary, summary_pin, entries):
    """Author a private explicit index; does not open or infer any source."""
    eligible = _eligible(summary, summary_pin)
    require(isinstance(entries, (tuple, list)) and 0 < len(entries) <= MAX_ARTIFACTS,
            'Explicit bounded locally supplied material required')
    rows = []
    for ordinal, entry in enumerate(entries, 1):
        require(isinstance(entry, (tuple, list)) and len(entry) == 6,
                'Reference, request digest, exact path, byte digest, byte count and declared kind required')
        ref, pin, path, byte_pin, size, kind = entry
        rows.append(dict(zip(FIELDS, (ordinal, ref, pin, str(path), byte_pin, size, kind))))
    value = {'format': INDEX, 'branch_followup_return_summary_sha256': summary_pin,
             'artifacts': rows}
    validate_index(value, digest(value), summary, summary_pin)
    require(eligible, 'No explicitly supplied material return exists')
    return value


def validate_index(value, expected, summary, summary_pin):
    eligible = _eligible(summary, summary_pin)
    matrix.exact(value, ('format', 'branch_followup_return_summary_sha256', 'artifacts'))
    require(matrix.pin(expected) and digest(value) == expected
            and value['format'] == INDEX
            and value['branch_followup_return_summary_sha256'] == summary_pin
            and isinstance(value['artifacts'], list)
            and 0 < len(value['artifacts']) <= MAX_ARTIFACTS
            and len(canonical(value)) <= MAX_INDEX_BYTES,
            'Exact bounded private material index and independent pin required')
    paths, descriptors, counts = [], [], Counter()
    seen_pins = set()
    total = 0
    previous = ''
    for ordinal, row in enumerate(value['artifacts'], 1):
        matrix.exact(row, FIELDS)
        ref = row['reference']
        require(matrix.integer(row['ordinal'], 1, MAX_ARTIFACTS) == ordinal
                and type(ref) is str and ref in eligible and ref >= previous
                and row['request_row_sha256'] == eligible[ref]
                and matrix.pin(row['artifact_bytes_sha256'])
                and row['artifact_bytes_sha256'] not in seen_pins
                and type(row['declared_kind']) is str and row['declared_kind'] in KINDS,
                'Exact ordered distinct material must bind an eligible returned request')
        previous = ref
        counts[ref] += 1
        require(counts[ref] <= MAX_PER_REQUEST, 'Per-request material limit exceeded')
        seen_pins.add(row['artifact_bytes_sha256'])
        size = matrix.integer(row['artifact_byte_count'], 1, MAX_ARTIFACT_BYTES)
        total += size
        require(total <= MAX_PACKAGE_BYTES, 'Aggregate material byte limit exceeded')
        paths.append(_path(row['artifact_path']))
        descriptors.append({key: row[key] for key in FIELDS if key != 'artifact_path'})
    require(set(counts) == set(eligible),
            'Each explicitly supplied-material return requires at least one exact artifact')
    operator._separate(paths)
    return descriptors, paths


def _name(ordinal):
    return 'private-material-%03d.bin' % matrix.integer(ordinal, 1, MAX_ARTIFACTS)


def _limits(count):
    return {**{_name(i): MAX_ARTIFACT_BYTES for i in range(1, count + 1)},
            RECEIPT: MAX_RECEIPT_BYTES}


def _verify_descriptor(row, ordinal, eligible, seen):
    matrix.exact(row, tuple(key for key in FIELDS if key != 'artifact_path'))
    ref = row['reference']
    require(matrix.integer(row['ordinal'], 1, MAX_ARTIFACTS) == ordinal
            and type(ref) is str and ref in eligible
            and row['request_row_sha256'] == eligible[ref]
            and matrix.pin(row['artifact_bytes_sha256'])
            and row['artifact_bytes_sha256'] not in seen
            and type(row['declared_kind']) is str and row['declared_kind'] in KINDS,
            'Exact distinct material descriptor required')
    matrix.integer(row['artifact_byte_count'], 1, MAX_ARTIFACT_BYTES)


def project(summary, summary_pin, index_pin, descriptors, raw, maximum):
    """Retain exact local bytes, not a semantic or permission assertion."""
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    eligible = _eligible(summary, summary_pin)
    require(matrix.pin(index_pin) and isinstance(descriptors, (tuple, list))
            and isinstance(raw, (tuple, list))
            and 0 < len(descriptors) == len(raw) <= MAX_ARTIFACTS,
            'Exact material population and independent private index pin required')
    files, rows, counts, kinds = {}, [], Counter(), Counter()
    seen = set()
    previous = ''
    byte_count = 0
    for ordinal, (descriptor, material) in enumerate(zip(descriptors, raw), 1):
        _verify_descriptor(descriptor, ordinal, eligible, seen)
        ref = descriptor['reference']
        require(ref >= previous, 'Material must retain explicit request order')
        previous = ref
        counts[ref] += 1
        require(counts[ref] <= MAX_PER_REQUEST, 'Per-request material limit exceeded')
        seen.add(descriptor['artifact_bytes_sha256'])
        require(type(material) is bytes and len(material) == descriptor['artifact_byte_count']
                and sha256(material).hexdigest() == descriptor['artifact_bytes_sha256'],
                'Exact supplied material bytes differ from independent descriptor')
        byte_count += len(material)
        require(byte_count <= maximum, 'Supplied material exceeds requested byte budget')
        name = _name(ordinal)
        files[name] = material
        kinds[descriptor['declared_kind']] += 1
        rows.append({
            **descriptor, 'retained_filename': name,
            'byte_digest_verified': True,
            'declared_kind_verified': False,
            'source_material_semantically_inspected': False,
            'external_distribution_authorized': False,
        })
    require(set(counts) == set(eligible),
            'Every material-supplied return must bind exact local artifacts')
    request_rows = [{
        'reference': row['reference'], 'request_row_sha256': row['request_row_sha256'],
        'prior_return_state': row['return_state'],
        'retained_artifact_count': counts[row['reference']],
        'retained_material_byte_count': sum(item['artifact_byte_count'] for item in rows
                                            if item['reference'] == row['reference']),
        'exact_artifact_ordinals': [item['ordinal'] for item in rows
                                    if item['reference'] == row['reference']],
        'source_truth_verified': False,
    } for row in summary['rows']]
    receipt = {
        'format': FORMAT,
        'branch_followup_return_summary_sha256': summary_pin,
        'branch_followup_plan_sha256': summary['branch_followup_plan_sha256'],
        'branch_review_result_sha256': summary['branch_review_result_sha256'],
        'branch_comparison_sha256': summary['branch_comparison_sha256'],
        'private_material_index_sha256': index_pin,
        'original_difference_row_count': summary['original_difference_row_count'],
        'review_selected_row_count': summary['review_selected_row_count'],
        'review_omitted_row_count': summary['review_omitted_row_count'],
        'eligible_followup_count': summary['eligible_followup_count'],
        'selected_followup_count': summary['selected_followup_count'],
        'omitted_eligible_followup_count': summary['omitted_eligible_followup_count'],
        'return_state_counts': summary['return_state_counts'],
        'material_supplied_request_count': len(eligible),
        'retained_artifact_count': len(rows),
        'retained_material_byte_count': byte_count,
        'declared_kind_counts': {kind: kinds[kind] for kind in KINDS},
        'maximum_package_bytes': maximum,
        'requests': request_rows, 'artifacts': rows,
        'files': handoffop._manifest(files),
        'all_material_supplied_rows_have_exact_local_bytes': True,
        'matching_bytes_do_not_establish_source_truth': True,
        'material_remains_private_and_untrusted': True,
        'separate_human_authorization_required_for_any_disclosure': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    handoffop._bounded(files, _limits(len(rows)), maximum)
    return files, receipt


@replay.unchanged_sources
def _material(return_args, summary_path, summary_pin, index_path, index_pin, maximum, extras=()):
    require(isinstance(return_args, (tuple, list)) and len(return_args) == 5
            and matrix.pin(summary_pin) and matrix.pin(index_pin),
            'Complete exact original follow-up return and private material index bindings required')
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    summary_path, index_path = map(_path, (summary_path, index_path))
    # Retain exact canonical summary bytes first, but independently reproduce
    # every originating source profile and human return before trusting rows.
    raw_index, index_value = reviewop._read(index_path, index_pin, MAX_INDEX_BYTES)
    # Index paths are untrusted; only extract a strictly bounded syntactic
    # population for disjointness checks before replaying the source chain.
    matrix.exact(index_value, ('format', 'branch_followup_return_summary_sha256', 'artifacts'))
    require(isinstance(index_value['artifacts'], list)
            and 0 < len(index_value['artifacts']) <= MAX_ARTIFACTS,
            'Bounded private index roster required')
    paths = []
    for row in index_value['artifacts']:
        matrix.exact(row, FIELDS)
        paths.append(_path(row['artifact_path']))
    protected = [summary_path, index_path, *paths, *map(_path, extras)]
    operator._separate(protected)
    summary = followup.return_preview(*return_args, confirmed=True, extras=protected)
    require(summary[followup.SUMMARY_PIN] == summary_pin,
            'Original exact retained return summary changed')
    summary_raw = canonical(summary)
    reviewop._repeat(summary_path, summary_raw, followup.MAX_BYTES)
    descriptors, verified_paths = validate_index(index_value, index_pin, summary, summary_pin)
    require(verified_paths == paths, 'Exact private material path population changed')
    require(sum(row['artifact_byte_count'] for row in descriptors) <= maximum,
            'Declared supplied material exceeds requested aggregate byte budget')
    raw = []
    for path, row in zip(paths, descriptors):
        ws.private_dir(path.parent)
        value = storage._private_bytes(path, row['artifact_byte_count'])
        require(len(value) == row['artifact_byte_count']
                and sha256(value).hexdigest() == row['artifact_bytes_sha256'],
                'Exact local material byte count or digest changed')
        raw.append(value)
    files, receipt = project(summary, summary_pin, index_pin, descriptors, raw, maximum)
    for path, row, material in zip(paths, descriptors, raw):
        reviewop._repeat(path, material, row['artifact_byte_count'])
    reviewop._repeat(summary_path, summary_raw, followup.MAX_BYTES)
    reviewop._repeat(index_path, raw_index, MAX_INDEX_BYTES)
    return files, receipt


def preview(*args, confirmed=False, material_retention_confirmed=False):
    require(confirmed is True and material_retention_confirmed is True,
            'Explicit private local material retention confirmation required')
    return _material(*args)[1]


def retain(*args, target, expected, verify=False, confirmed=False,
           material_retention_confirmed=False):
    require(confirmed is True and material_retention_confirmed is True and matrix.pin(expected),
            'Explicit private local material retention and independent preview pin required')
    root = clientop._root(Path(target), verify=verify)
    files, receipt = _material(*args, extras=[root])
    require(receipt[PIN] == expected, 'Original exact private material preview changed')
    handoffop._write(root, files, _limits(receipt['retained_artifact_count']), verify)
    return receipt


def page(receipt, expected, family, offset, limit):
    body = dict(receipt)
    actual = body.pop(PIN, None)
    require(matrix.pin(expected) and actual == expected and digest(body) == expected
            and body.get('format') == FORMAT
            and all(body.get(field) is False for field in FALSE_FIELDS),
            'Exact nonauthorizing material receipt required')
    require(family in ('requests', 'artifacts'), 'Explicit private material page family required')
    rows = receipt[family]
    require(isinstance(rows, list) and len(rows) <= MAX_ARTIFACTS,
            'Exact bounded private material page population required')
    matrix.integer(offset, 0, len(rows))
    matrix.integer(limit, 1, 100)
    end = min(offset + limit, len(rows))
    result = {
        'format': PAGE,
        'branch_followup_material_package_sha256': expected,
        'branch_followup_return_summary_sha256': receipt['branch_followup_return_summary_sha256'],
        'family': family, 'offset': offset, 'limit': limit,
        'original_row_count': len(rows), 'returned_row_count': end - offset,
        'remaining_row_count': len(rows) - end,
        'next_offset': end if end < len(rows) else None,
        'original_difference_row_count': receipt['original_difference_row_count'],
        'selected_followup_count': receipt['selected_followup_count'],
        'material_supplied_request_count': receipt['material_supplied_request_count'],
        'retained_artifact_count': receipt['retained_artifact_count'],
        'retained_material_byte_count': receipt['retained_material_byte_count'],
        'rows': rows[offset:end],
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PAGE_PIN] = digest(result)
    require(len(canonical(result)) <= MAX_RECEIPT_BYTES, 'Private material page exceeds byte budget')
    return result


def _flags(p):
    followup._flags(p)
    p.add_argument('--followup-scope', type=Path, required=True)
    p.add_argument('--followup-scope-bytes-sha256', required=True)
    p.add_argument('--followup-requests', type=Path, required=True)
    p.add_argument('--followup-requests-sha256', required=True)
    p.add_argument('--retained-followup-plan', type=Path, required=True)
    p.add_argument('--followup-plan-sha256', required=True)
    p.add_argument('--followup-returns', type=Path, required=True)
    p.add_argument('--followup-returns-sha256', required=True)
    p.add_argument('--retained-return-summary', type=Path, required=True)
    p.add_argument('--return-summary-sha256', required=True)
    p.add_argument('--material-index', type=Path, required=True)
    p.add_argument('--material-index-sha256', required=True)
    p.add_argument('--max-material-package-bytes', type=int, required=True)
    p.add_argument('--confirm-private-material-retention', action='store_true', required=True)


def _arguments(a):
    return (followup._arguments(a, 'return'), a.retained_return_summary, a.return_summary_sha256,
            a.material_index, a.material_index_sha256, a.max_material_package_bytes)


def main(argv=None):
    parser = profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=profile._Parser)
    for operation in ('preview', 'export', 'verify', 'page'):
        p = sub.add_parser(operation, allow_abbrev=False)
        _flags(p)
        if operation in ('export', 'verify'):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
        if operation == 'page':
            p.add_argument('--material-package-sha256', required=True)
            p.add_argument('--family', choices=('requests', 'artifacts'), required=True)
            p.add_argument('--offset', type=int, default=0)
            p.add_argument('--limit', type=int, default=20)
    a = parser.parse_args(argv)
    try:
        args = _arguments(a)
        controls = {'confirmed': True, 'material_retention_confirmed': True}
        if a.operation in ('export', 'verify'):
            value = retain(*args, target=a.output, expected=a.expected_sha256,
                           verify=a.operation == 'verify', **controls)
        else:
            value = preview(*args, **controls)
        key = PIN
        if a.operation == 'page':
            require(a.show_private_json, 'Explicit private material page disclosure required')
            value = page(value, a.material_package_sha256, a.family, a.offset, a.limit)
            key = PAGE_PIN
        print(canonical(value).decode('ascii') if a.show_private_json else value[key])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private material intake refused; inspect exact return, index and retained bytes.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
