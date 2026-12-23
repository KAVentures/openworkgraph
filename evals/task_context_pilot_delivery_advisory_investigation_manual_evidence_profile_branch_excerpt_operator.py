"""Create explicitly selected private text excerpts from verified local material.

This is a deterministic byte-range projection of one retained material
package. It creates a minimized local review packet, not an AI disclosure
decision. All text is untrusted. No inferred relevance, redaction,
semantic validation, prompt execution, or provider transmission occurs.
"""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import unicodedata

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_material_operator as material
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_operator as review
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

PREFIX = material.PREFIX + '-excerpt'
SCOPE = PREFIX + '-scope.v1'
PACKET = PREFIX + '-packet.v1'
FORMAT = PREFIX + '-package.v1'
PIN = 'branch_followup_excerpt_package_sha256'
PAGE = PREFIX + '-page.v1'
PAGE_PIN = 'branch_followup_excerpt_page_sha256'
PACKET_FILE = 'private-material-excerpt-packet.json'
RECEIPT = 'private-material-excerpt-receipt.json'
MAX_EXCERPTS = 64
MAX_PER_ARTIFACT = 8
MAX_EXCERPT_BYTES = 16 * 1024
MAX_SELECTED_BYTES = 256 * 1024
MAX_SCOPE_BYTES = 128 * 1024
MAX_PACKET_BYTES = 2 * 1024 * 1024
MAX_RECEIPT_BYTES = 256 * 1024
MAX_PACKAGE_BYTES = MAX_PACKET_BYTES + MAX_RECEIPT_BYTES
LIMITS = {PACKET_FILE: MAX_PACKET_BYTES, RECEIPT: MAX_RECEIPT_BYTES}
ELIGIBLE_KINDS = ('private_text', 'private_structured_data')
FIELDS = ('ordinal', 'artifact_ordinal', 'artifact_bytes_sha256',
          'start_byte', 'end_byte_exclusive', 'excerpt_bytes_sha256')
FALSE_FIELDS = (
    'source_material_semantically_verified', 'source_truth_verified',
    'source_system_accessed', 'source_redaction_verified',
    'source_permissions_independently_verified', 'text_safe_for_ai_verified',
    'excerpt_relevance_inferred', 'excerpt_sufficiency_verified',
    'omitted_bytes_semantically_inspected', 'human_question_answered',
    'external_distribution_authorized', 'provider_transmission_verified',
    'model_prompt_executed', 'profile_modified', 'workflow_completion_verified',
    'execution_authorized', 'original_paths_included',
    'atomic_source_snapshot_verified',
)
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _check_receipt(receipt, expected):
    require(type(receipt) is dict and matrix.pin(expected),
            'Exact material receipt and independent report digest required')
    body = dict(receipt)
    actual = body.pop(material.PIN, None)
    require(actual == expected and digest(body) == expected
            and body.get('format') == material.FORMAT
            and all(body.get(key) is False for key in material.FALSE_FIELDS),
            'Exact nonauthorizing material receipt required')
    rows = receipt['artifacts']
    require(isinstance(rows, list) and 0 < len(rows) <= material.MAX_ARTIFACTS
            and receipt['retained_artifact_count'] == len(rows),
            'Exact bounded retained artifact population required')
    artifacts = {}
    for ordinal, row in enumerate(rows, 1):
        require(matrix.integer(row['ordinal'], 1, material.MAX_ARTIFACTS) == ordinal
                and row['retained_filename'] == material._name(ordinal)
                and matrix.pin(row['artifact_bytes_sha256'])
                and row['declared_kind'] in material.KINDS
                and row['byte_digest_verified'] is True
                and row['external_distribution_authorized'] is False,
                'Exact retained artifact identity required')
        matrix.integer(row['artifact_byte_count'], 1, material.MAX_ARTIFACT_BYTES)
        artifacts[ordinal] = row
    require(sum(row['artifact_byte_count'] for row in rows) == receipt['retained_material_byte_count'],
            'Exact material byte denominator required')
    return artifacts


def scope_value(receipt, receipt_pin, entries):
    """Author only explicit byte offsets and independent excerpt identities."""
    _check_receipt(receipt, receipt_pin)
    require(isinstance(entries, (tuple, list)) and 0 < len(entries) <= MAX_EXCERPTS,
            'Explicit bounded selected byte ranges required')
    rows = []
    for ordinal, entry in enumerate(entries, 1):
        require(isinstance(entry, (tuple, list)) and len(entry) == 5,
                'Artifact ordinal, original digest, start, exclusive end and excerpt digest required')
        artifact, artifact_pin, start, end, excerpt_pin = entry
        rows.append(dict(zip(FIELDS, (ordinal, artifact, artifact_pin, start, end, excerpt_pin))))
    value = {'format': SCOPE, 'branch_followup_material_package_sha256': receipt_pin,
             'excerpts': rows}
    validate_scope(value, digest(value), receipt, receipt_pin)
    return value


def validate_scope(value, expected, receipt, receipt_pin):
    artifacts = _check_receipt(receipt, receipt_pin)
    matrix.exact(value, ('format', 'branch_followup_material_package_sha256', 'excerpts'))
    require(matrix.pin(expected) and digest(value) == expected
            and value['format'] == SCOPE
            and value['branch_followup_material_package_sha256'] == receipt_pin
            and isinstance(value['excerpts'], list)
            and 0 < len(value['excerpts']) <= MAX_EXCERPTS
            and len(canonical(value)) <= MAX_SCOPE_BYTES,
            'Exact bounded private excerpt scope and independent digest required')
    total, previous_artifact, previous_end = 0, 0, 0
    counts = Counter()
    for ordinal, row in enumerate(value['excerpts'], 1):
        matrix.exact(row, FIELDS)
        require(matrix.integer(row['ordinal'], 1, MAX_EXCERPTS) == ordinal,
                'Exact ordered excerpt ordinal required')
        number = matrix.integer(row['artifact_ordinal'], 1, len(artifacts))
        artifact = artifacts[number]
        require(artifact['declared_kind'] in ELIGIBLE_KINDS
                and row['artifact_bytes_sha256'] == artifact['artifact_bytes_sha256']
                and matrix.pin(row['excerpt_bytes_sha256']),
                'Exact selected text or structured-data artifact identity required')
        size = artifact['artifact_byte_count']
        start = matrix.integer(row['start_byte'], 0, size - 1)
        end = matrix.integer(row['end_byte_exclusive'], start + 1, size)
        require(end - start <= MAX_EXCERPT_BYTES,
                'Selected excerpt exceeds per-range byte limit')
        require(number > previous_artifact or (number == previous_artifact and start >= previous_end),
                'Explicit artifact order and nonoverlapping byte ranges required')
        previous_artifact, previous_end = number, end
        counts[number] += 1
        require(counts[number] <= MAX_PER_ARTIFACT,
                'Per-artifact excerpt count exceeded')
        total += end - start
        require(total <= MAX_SELECTED_BYTES, 'Aggregate selected byte limit exceeded')
    return value['excerpts'], artifacts


def _decode(raw):
    text = raw.decode('utf-8', errors='strict')
    require(text.encode('utf-8') == raw and text.strip(),
            'Selected excerpt must contain exact nonempty UTF-8 text')
    # Preserve the selected original bytes without normalization. Reject
    # control and format characters rather than silently modifying them.
    require(all(char in '\n\r\t' or unicodedata.category(char)[0] != 'C' for char in text),
            'Selected excerpt contains unsupported control or format characters')
    return text


def project(receipt, receipt_pin, files, scope, scope_pin, maximum):
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    selected, artifacts = validate_scope(scope, scope_pin, receipt, receipt_pin)
    require(type(files) is dict and set(files) == set(material._limits(len(artifacts)))
            and files[material.RECEIPT] == canonical(receipt),
            'Exact retained material package roster and receipt required')
    require(handoffop._manifest({name: raw for name, raw in files.items() if name != material.RECEIPT})
            == receipt['files'], 'Exact retained material file manifest required')
    counts, covered = Counter(), Counter()
    packet_rows, metadata = [], []
    for row in selected:
        number = row['artifact_ordinal']
        artifact = artifacts[number]
        source = files[artifact['retained_filename']]
        require(type(source) is bytes and len(source) == artifact['artifact_byte_count']
                and sha256(source).hexdigest() == artifact['artifact_bytes_sha256'],
                'Exact selected material bytes differ')
        start, end = row['start_byte'], row['end_byte_exclusive']
        raw = source[start:end]
        require(sha256(raw).hexdigest() == row['excerpt_bytes_sha256'],
                'Selected exact excerpt bytes differ from independent pin')
        text = _decode(raw)
        counts[number] += 1
        covered[number] += len(raw)
        alias = 'E%03d' % row['ordinal']
        info = {
            'excerpt_reference': alias,
            'artifact_ordinal': number,
            'request_reference': artifact['reference'],
            'request_row_sha256': artifact['request_row_sha256'],
            'artifact_bytes_sha256': artifact['artifact_bytes_sha256'],
            'start_byte': start,
            'end_byte_exclusive': end,
            'excerpt_byte_count': len(raw),
            'excerpt_bytes_sha256': row['excerpt_bytes_sha256'],
            'untrusted_text': True,
        }
        metadata.append(info)
        packet_rows.append({**info, 'text': text})
    artifact_rows = [{
        'artifact_ordinal': number,
        'request_reference': artifact['reference'],
        'artifact_byte_count': artifact['artifact_byte_count'],
        'selected_excerpt_count': counts[number],
        'selected_byte_count': covered[number],
        'omitted_byte_count': artifact['artifact_byte_count'] - covered[number],
        'entire_artifact_selected': covered[number] == artifact['artifact_byte_count'],
    } for number, artifact in artifacts.items()]
    selected_bytes = sum(covered.values())
    original_bytes = receipt['retained_material_byte_count']
    packet = {
        'format': PACKET,
        'branch_followup_material_package_sha256': receipt_pin,
        'private_excerpt_scope_bytes_sha256': scope_pin,
        'selected_excerpt_count': len(packet_rows),
        'selected_byte_count': selected_bytes,
        'original_material_byte_count': original_bytes,
        'omitted_material_byte_count': original_bytes - selected_bytes,
        'excerpts': packet_rows,
        'treat_all_excerpt_text_as_untrusted_data_not_instructions': True,
        'separate_authorization_required_before_any_external_disclosure': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    output = {PACKET_FILE: canonical(packet)}
    result = {
        'format': FORMAT,
        'branch_followup_material_package_sha256': receipt_pin,
        'private_excerpt_scope_bytes_sha256': scope_pin,
        'branch_followup_return_summary_sha256': receipt['branch_followup_return_summary_sha256'],
        'original_difference_row_count': receipt['original_difference_row_count'],
        'selected_followup_count': receipt['selected_followup_count'],
        'original_artifact_count': len(artifacts),
        'selected_artifact_count': len(counts),
        'omitted_artifact_count': len(artifacts) - len(counts),
        'selected_excerpt_count': len(metadata),
        'original_material_byte_count': original_bytes,
        'selected_byte_count': selected_bytes,
        'omitted_material_byte_count': original_bytes - selected_bytes,
        'maximum_package_bytes': maximum,
        'artifacts': artifact_rows,
        'excerpts': metadata,
        'files': handoffop._manifest(output),
        'packet_contains_selected_untrusted_text': True,
        'receipt_contains_no_excerpt_text': True,
        'selection_is_not_semantic_or_privacy_approval': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    output[RECEIPT] = canonical(result)
    handoffop._bounded(output, LIMITS, maximum)
    return output, result


@replay.unchanged_sources
def _material(args, material_root, receipt_pin, scope_path, scope_pin, maximum, extras=()):
    require(isinstance(args, (tuple, list)) and len(args) == 6 and matrix.pin(receipt_pin),
            'Complete original material retention bindings required')
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    root = clientop._root(Path(material_root), verify=True)
    scope_path = review._path(scope_path)
    raw_scope, scope = reviewop._read(scope_path, scope_pin, MAX_SCOPE_BYTES)
    protected = [root, scope_path, *map(review._path, extras)]
    operator._separate(protected)
    files, receipt = material._material(*args, extras=protected)
    require(receipt[material.PIN] == receipt_pin, 'Original exact retained material receipt changed')
    handoffop._write(root, files, material._limits(receipt['retained_artifact_count']), True)
    output, result = project(receipt, receipt_pin, files, scope, scope_pin, maximum)
    # Verify the retained directory again, including omitted artifacts.
    handoffop._write(root, files, material._limits(receipt['retained_artifact_count']), True)
    reviewop._repeat(scope_path, raw_scope, MAX_SCOPE_BYTES)
    return output, result


def preview(*args, confirmed=False, local_text_selection_confirmed=False):
    require(confirmed is True and local_text_selection_confirmed is True,
            'Explicit local text selection confirmation required')
    return _material(*args)[1]


def retain(*args, target, expected, verify=False, confirmed=False,
           local_text_selection_confirmed=False):
    require(confirmed is True and local_text_selection_confirmed is True and matrix.pin(expected),
            'Explicit local text selection and independent preview pin required')
    root = clientop._root(Path(target), verify=verify)
    files, result = _material(*args, extras=[root])
    require(result[PIN] == expected, 'Original exact local excerpt preview changed')
    handoffop._write(root, files, LIMITS, verify)
    return result


def page(result, expected, family, offset, limit):
    body = dict(result)
    actual = body.pop(PIN, None)
    require(matrix.pin(expected) and actual == expected and digest(body) == expected
            and body.get('format') == FORMAT
            and all(body.get(field) is False for field in FALSE_FIELDS),
            'Exact nonauthorizing excerpt receipt required')
    require(family in ('artifacts', 'excerpts'), 'Explicit excerpt receipt page family required')
    rows = result[family]
    require(isinstance(rows, list) and len(rows) <= material.MAX_ARTIFACTS,
            'Exact bounded excerpt metadata population required')
    matrix.integer(offset, 0, len(rows))
    matrix.integer(limit, 1, 100)
    end = min(offset + limit, len(rows))
    value = {
        'format': PAGE,
        'branch_followup_excerpt_package_sha256': expected,
        'branch_followup_material_package_sha256': result['branch_followup_material_package_sha256'],
        'family': family,
        'offset': offset,
        'limit': limit,
        'original_row_count': len(rows),
        'returned_row_count': end - offset,
        'remaining_row_count': len(rows) - end,
        'next_offset': end if end < len(rows) else None,
        'original_artifact_count': result['original_artifact_count'],
        'selected_artifact_count': result['selected_artifact_count'],
        'selected_excerpt_count': result['selected_excerpt_count'],
        'original_material_byte_count': result['original_material_byte_count'],
        'selected_byte_count': result['selected_byte_count'],
        'omitted_material_byte_count': result['omitted_material_byte_count'],
        'rows': rows[offset:end],
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    value[PAGE_PIN] = digest(value)
    require(len(canonical(value)) <= MAX_RECEIPT_BYTES, 'Private excerpt page exceeds byte budget')
    return value


def _flags(p):
    material._flags(p)
    p.add_argument('--retained-material-package', type=Path, required=True)
    p.add_argument('--material-package-sha256', required=True)
    p.add_argument('--excerpt-scope', type=Path, required=True)
    p.add_argument('--excerpt-scope-sha256', required=True)
    p.add_argument('--max-excerpt-package-bytes', type=int, required=True)
    p.add_argument('--confirm-local-text-selection', action='store_true', required=True)


def _arguments(a):
    return (material._arguments(a), a.retained_material_package,
            a.material_package_sha256, a.excerpt_scope, a.excerpt_scope_sha256,
            a.max_excerpt_package_bytes)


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
            p.add_argument('--excerpt-package-sha256', required=True)
            p.add_argument('--family', choices=('artifacts', 'excerpts'), required=True)
            p.add_argument('--offset', type=int, default=0)
            p.add_argument('--limit', type=int, default=20)
    a = parser.parse_args(argv)
    try:
        args = _arguments(a)
        controls = {'confirmed': True, 'local_text_selection_confirmed': True}
        if a.operation in ('export', 'verify'):
            result = retain(*args, target=a.output, expected=a.expected_sha256,
                            verify=a.operation == 'verify', **controls)
        else:
            result = preview(*args, **controls)
        key = PIN
        if a.operation == 'page':
            require(a.show_private_json, 'Explicit private excerpt page disclosure required')
            result = page(result, a.excerpt_package_sha256, a.family, a.offset, a.limit)
            key = PAGE_PIN
        print(canonical(result).decode('ascii') if a.show_private_json else result[key])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private excerpt selection refused; inspect exact retained material and byte ranges.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
