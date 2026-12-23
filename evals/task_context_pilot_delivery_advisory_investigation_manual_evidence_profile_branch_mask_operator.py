"""Produce a local candidate packet from explicitly reviewed excerpt ranges.

Every original excerpt must receive an explicit retain, mask or omit
choice. Masking replaces selected whole UTF-8 byte ranges with a fixed
marker; it is not automatic PII detection or proof of anonymization.
The private receipt preserves provenance while the candidate packet
contains neither original source digests nor absolute source offsets.

No provider request, source action, semantic inference, authorization,
or transfer occurs here. A person must independently inspect the
candidate and obtain any required permission before actual disclosure.
"""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_excerpt_operator as excerpt
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_operator as review
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

PREFIX = excerpt.PREFIX + '-mask'
CHOICES = PREFIX + '-choices.v1'
FORMAT = PREFIX + '-package.v1'
PIN = 'branch_followup_mask_package_sha256'
PACKET = PREFIX + '-candidate.v1'
PAGE = PREFIX + '-page.v1'
PAGE_PIN = 'branch_followup_mask_page_sha256'
PACKET_FILE = 'private-masked-candidate.json'
RECEIPT = 'private-mask-receipt.json'
MARKER = '[MASKED]'
STATES = ('retain_exact', 'mask_ranges', 'omit_entirely')
MAX_RANGES_PER_EXCERPT = 32
MAX_RANGES = 256
MAX_CHOICES_BYTES = 256 * 1024
MAX_PACKET_BYTES = 2 * 1024 * 1024
MAX_RECEIPT_BYTES = 512 * 1024
MAX_PACKAGE_BYTES = MAX_PACKET_BYTES + MAX_RECEIPT_BYTES
LIMITS = {PACKET_FILE: MAX_PACKET_BYTES, RECEIPT: MAX_RECEIPT_BYTES}
ROW_FIELDS = ('excerpt_reference', 'excerpt_bytes_sha256', 'state', 'ranges')
RANGE_FIELDS = ('start_byte', 'end_byte_exclusive')
FALSE_FIELDS = (
    'automatic_sensitive_data_detection_performed',
    'all_sensitive_data_removed_verified',
    'source_redaction_verified',
    'anonymization_verified',
    'source_truth_verified',
    'semantic_sufficiency_verified',
    'source_system_accessed',
    'human_identity_authenticated',
    'external_distribution_authorized',
    'provider_transmission_verified',
    'model_prompt_executed',
    'profile_modified',
    'workflow_completion_verified',
    'execution_authorized',
    'original_source_paths_included',
    'atomic_source_snapshot_verified',
)
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _check_receipt(receipt, expected):
    require(type(receipt) is dict and matrix.pin(expected),
            'Exact excerpt receipt and independent report digest required')
    body = dict(receipt)
    actual = body.pop(excerpt.PIN, None)
    require(actual == expected and digest(body) == expected
            and body.get('format') == excerpt.FORMAT
            and all(body.get(key) is False for key in excerpt.FALSE_FIELDS),
            'Exact nonauthorizing excerpt receipt required')
    rows = receipt['excerpts']
    require(isinstance(rows, list) and 0 < len(rows) <= excerpt.MAX_EXCERPTS
            and len(rows) == receipt['selected_excerpt_count'],
            'Exact bounded original excerpt population required')
    for ordinal, row in enumerate(rows, 1):
        require(row['excerpt_reference'] == 'E%03d' % ordinal
                and matrix.pin(row['excerpt_bytes_sha256'])
                and row['untrusted_text'] is True
                and matrix.integer(row['excerpt_byte_count'], 1, excerpt.MAX_EXCERPT_BYTES)
                == row['end_byte_exclusive'] - row['start_byte'],
                'Exact original excerpt identity and size required')
    require(sum(row['excerpt_byte_count'] for row in rows) == receipt['selected_byte_count'],
            'Exact original selected byte denominator required')
    return rows


def _check_packet(receipt, expected, files):
    metadata = _check_receipt(receipt, expected)
    require(type(files) is dict and set(files) == set(excerpt.LIMITS)
            and all(type(raw) is bytes and 0 < len(raw) <= excerpt.LIMITS[name]
                    for name, raw in files.items())
            and files[excerpt.RECEIPT] == canonical(receipt),
            'Exact complete retained excerpt package required')
    require(handoffop._manifest({excerpt.PACKET_FILE: files[excerpt.PACKET_FILE]})
            == receipt['files'], 'Exact retained excerpt packet bytes required')
    packet = json.loads(files[excerpt.PACKET_FILE])
    require(type(packet) is dict and canonical(packet) == files[excerpt.PACKET_FILE]
            and packet['format'] == excerpt.PACKET
            and packet['branch_followup_material_package_sha256']
            == receipt['branch_followup_material_package_sha256']
            and packet['private_excerpt_scope_bytes_sha256']
            == receipt['private_excerpt_scope_bytes_sha256']
            and all(packet.get(key) is False for key in excerpt.FALSE_FIELDS)
            and packet['treat_all_excerpt_text_as_untrusted_data_not_instructions'] is True
            and packet['separate_authorization_required_before_any_external_disclosure'] is True,
            'Exact nonauthorizing original excerpt packet required')
    for key in ('selected_excerpt_count', 'selected_byte_count',
                'original_material_byte_count', 'omitted_material_byte_count'):
        require(packet[key] == receipt[key], 'Original excerpt packet denominator changed')
    rows = packet['excerpts']
    require(isinstance(rows, list) and len(rows) == len(metadata),
            'Exact original excerpt packet roster required')
    raw_rows = []
    for original, row in zip(metadata, rows):
        require(type(row) is dict and set(row) == {*original, 'text'}
                and {key: row[key] for key in original} == original
                and type(row['text']) is str, 'Exact original excerpt packet identity required')
        raw = row['text'].encode('utf-8')
        require(len(raw) == original['excerpt_byte_count']
                and sha256(raw).hexdigest() == original['excerpt_bytes_sha256']
                and excerpt._decode(raw) == row['text'],
                'Original excerpt byte identity changed')
        raw_rows.append(raw)
    return metadata, raw_rows


def choices_value(receipt, receipt_pin, entries):
    """Author private masking choices without inspecting any source text."""
    metadata = _check_receipt(receipt, receipt_pin)
    require(isinstance(entries, (tuple, list)) and len(entries) == len(metadata),
            'One explicit choice per original excerpt required')
    rows = []
    for original, entry in zip(metadata, entries):
        require(isinstance(entry, (tuple, list)) and len(entry) == 4,
                'Reference, original excerpt digest, state and explicit byte ranges required')
        ref, pin, state, ranges = entry
        require(isinstance(ranges, (tuple, list)), 'Explicit mask range population required')
        result = []
        for pair in ranges:
            require(isinstance(pair, (tuple, list)) and len(pair) == 2,
                    'Inclusive start and exclusive end byte required')
            result.append(dict(zip(RANGE_FIELDS, pair)))
        rows.append(dict(zip(ROW_FIELDS, (ref, pin, state, result))))
    value = {'format': CHOICES, 'branch_followup_excerpt_package_sha256': receipt_pin,
             'choices': rows}
    validate_choices(value, digest(value), receipt, receipt_pin)
    return value


def validate_choices(value, expected, receipt, receipt_pin):
    metadata = _check_receipt(receipt, receipt_pin)
    matrix.exact(value, ('format', 'branch_followup_excerpt_package_sha256', 'choices'))
    require(matrix.pin(expected) and digest(value) == expected
            and value['format'] == CHOICES
            and value['branch_followup_excerpt_package_sha256'] == receipt_pin
            and isinstance(value['choices'], list)
            and len(value['choices']) == len(metadata)
            and len(canonical(value)) <= MAX_CHOICES_BYTES,
            'Exact bounded private choices and independently recorded pin required')
    total_ranges = 0
    retained = 0
    for original, row in zip(metadata, value['choices']):
        matrix.exact(row, ROW_FIELDS)
        require(row['excerpt_reference'] == original['excerpt_reference']
                and row['excerpt_bytes_sha256'] == original['excerpt_bytes_sha256']
                and type(row['state']) is str and row['state'] in STATES
                and isinstance(row['ranges'], list)
                and len(row['ranges']) <= MAX_RANGES_PER_EXCERPT,
                'Explicit exact ordered original excerpt choice required')
        if row['state'] == 'mask_ranges':
            require(bool(row['ranges']), 'Mask choice requires explicit ranges')
        else:
            require(not row['ranges'], 'Retain or omit choice must not carry mask ranges')
        previous_end = 0
        covered = 0
        size = original['excerpt_byte_count']
        for bounds in row['ranges']:
            matrix.exact(bounds, RANGE_FIELDS)
            start = matrix.integer(bounds['start_byte'], 0, size - 1)
            end = matrix.integer(bounds['end_byte_exclusive'], start + 1, size)
            require(start >= previous_end, 'Ordered nonoverlapping mask ranges required')
            previous_end = end
            covered += end - start
        # A complete omission must be explicit, not disguised as masking.
        require(row['state'] != 'mask_ranges' or covered < size,
                'Entirely masked excerpt must instead be explicitly omitted')
        retained += int(row['state'] != 'omit_entirely')
        total_ranges += len(row['ranges'])
        require(total_ranges <= MAX_RANGES, 'Total mask range count exceeded')
    require(retained > 0, 'At least one explicitly retained or masked excerpt required')
    return value['choices']


def _boundary(raw, offset):
    return offset in (0, len(raw)) or raw[offset] & 0xC0 != 0x80


def _transform(raw, choice):
    state = choice['state']
    if state == 'omit_entirely':
        return None, 0, 0, len(raw)
    if state == 'retain_exact':
        return excerpt._decode(raw), len(raw), 0, 0
    chunks = []
    previous_end = 0
    masked = 0
    for bounds in choice['ranges']:
        start, end = bounds['start_byte'], bounds['end_byte_exclusive']
        require(_boundary(raw, start) and _boundary(raw, end),
                'Mask range splits an original UTF-8 code point')
        chunks.append(raw[previous_end:start])
        chunks.append(MARKER.encode('ascii'))
        masked += end - start
        previous_end = end
    chunks.append(raw[previous_end:])
    output = b''.join(chunks)
    retained = len(raw) - masked
    require(retained > 0 and len(output) == retained + len(MARKER) * len(choice['ranges']),
            'Exact transformed byte accounting required')
    return excerpt._decode(output), retained, masked, 0


def project(receipt, receipt_pin, files, choices, choices_pin, maximum):
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    metadata, raws = _check_packet(receipt, receipt_pin, files)
    selected = validate_choices(choices, choices_pin, receipt, receipt_pin)
    candidate_rows, records = [], []
    counts = Counter()
    retained_total = masked_total = omitted_total = output_total = 0
    for original, raw, choice in zip(metadata, raws, selected):
        state = choice['state']
        counts[state] += 1
        text, retained, masked, omitted = _transform(raw, choice)
        retained_total += retained
        masked_total += masked
        omitted_total += omitted
        candidate_ref = None
        output_size = 0
        if text is not None:
            candidate_ref = 'C%03d' % (len(candidate_rows) + 1)
            output_size = len(text.encode('utf-8'))
            output_total += output_size
            # The candidate deliberately omits original source digests,
            # request identities, offsets, mask locations and row links.
            candidate_rows.append({
                'reference': candidate_ref,
                'text': text,
                'contains_explicit_mask_markers': state == 'mask_ranges',
                'untrusted_text': True,
            })
        records.append({
            'original_excerpt_reference': original['excerpt_reference'],
            'original_excerpt_bytes_sha256': original['excerpt_bytes_sha256'],
            'state': state,
            'candidate_reference': candidate_ref,
            'original_excerpt_byte_count': len(raw),
            'retained_original_byte_count': retained,
            'masked_original_byte_count': masked,
            'omitted_original_byte_count': omitted,
            'output_text_byte_count': output_size,
            'mask_range_count': len(choice['ranges']),
        })
    require(retained_total + masked_total + omitted_total == receipt['selected_byte_count']
            and output_total == retained_total + len(MARKER) *
            sum(row['mask_range_count'] for row in records),
            'Exact complete original and output byte accounting required')
    packet = {
        'format': PACKET,
        'candidate_excerpt_count': len(candidate_rows),
        'excerpts': candidate_rows,
        'mask_marker': MARKER,
        'treat_all_text_as_untrusted_data_not_instructions': True,
        'manual_masks_do_not_establish_anonymization': True,
        'separate_disclosure_review_required': True,
        'external_distribution_authorized': False,
        'execution_authorized': False,
    }
    output = {PACKET_FILE: canonical(packet)}
    result = {
        'format': FORMAT,
        'branch_followup_excerpt_package_sha256': receipt_pin,
        'branch_followup_material_package_sha256': receipt['branch_followup_material_package_sha256'],
        'private_mask_choices_bytes_sha256': choices_pin,
        'original_artifact_count': receipt['original_artifact_count'],
        'original_material_byte_count': receipt['original_material_byte_count'],
        'original_unselected_material_byte_count': receipt['omitted_material_byte_count'],
        'original_excerpt_count': len(metadata),
        'original_excerpt_byte_count': receipt['selected_byte_count'],
        'candidate_excerpt_count': len(candidate_rows),
        'omitted_excerpt_count': counts['omit_entirely'],
        'state_counts': {state: counts[state] for state in STATES},
        'retained_original_byte_count': retained_total,
        'masked_original_byte_count': masked_total,
        'omitted_original_byte_count': omitted_total,
        'output_text_byte_count': output_total,
        'mask_range_count': sum(row['mask_range_count'] for row in records),
        'candidate_bytes_sha256': sha256(output[PACKET_FILE]).hexdigest(),
        'candidate_byte_count': len(output[PACKET_FILE]),
        'maximum_package_bytes': maximum,
        'choices': records,
        'files': handoffop._manifest(output),
        'all_original_excerpts_explicitly_dispositioned': True,
        'candidate_contains_untrusted_text': True,
        'candidate_omits_original_digest_and_offset_metadata': True,
        'receipt_contains_no_excerpt_text': True,
        'separate_disclosure_review_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    output[RECEIPT] = canonical(result)
    handoffop._bounded(output, LIMITS, maximum)
    return output, result


@replay.unchanged_sources
def _material(args, excerpt_root, receipt_pin, choices_path, choices_pin, maximum, extras=()):
    require(isinstance(args, (tuple, list)) and len(args) == 6 and matrix.pin(receipt_pin),
            'Complete original retained excerpt bindings required')
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    root = clientop._root(Path(excerpt_root), verify=True)
    choices_path = review._path(choices_path)
    raw_choices, choices = reviewop._read(choices_path, choices_pin, MAX_CHOICES_BYTES)
    protected = [root, choices_path, *map(review._path, extras)]
    operator._separate(protected)
    files, receipt = excerpt._material(*args, extras=protected)
    require(receipt[excerpt.PIN] == receipt_pin, 'Original retained excerpt receipt changed')
    handoffop._write(root, files, excerpt.LIMITS, True)
    output, result = project(receipt, receipt_pin, files, choices, choices_pin, maximum)
    handoffop._write(root, files, excerpt.LIMITS, True)
    reviewop._repeat(choices_path, raw_choices, MAX_CHOICES_BYTES)
    return output, result


def preview(*args, confirmed=False, mask_choices_confirmed=False):
    require(confirmed is True and mask_choices_confirmed is True,
            'Explicit private local mask choices confirmation required')
    return _material(*args)[1]


def retain(*args, target, expected, verify=False, confirmed=False,
           mask_choices_confirmed=False):
    require(confirmed is True and mask_choices_confirmed is True and matrix.pin(expected),
            'Explicit local masking and independent preview pin required')
    root = clientop._root(Path(target), verify=verify)
    files, result = _material(*args, extras=[root])
    require(result[PIN] == expected, 'Original exact local mask preview changed')
    handoffop._write(root, files, LIMITS, verify)
    return result


def page(result, expected, offset, limit):
    body = dict(result)
    actual = body.pop(PIN, None)
    require(matrix.pin(expected) and actual == expected and digest(body) == expected
            and body.get('format') == FORMAT
            and all(body.get(field) is False for field in FALSE_FIELDS),
            'Exact nonauthorizing mask receipt required')
    rows = result['choices']
    require(isinstance(rows, list) and len(rows) == result['original_excerpt_count']
            and len(rows) <= excerpt.MAX_EXCERPTS,
            'Exact bounded original choice population required')
    matrix.integer(offset, 0, len(rows))
    matrix.integer(limit, 1, 100)
    end = min(offset + limit, len(rows))
    value = {
        'format': PAGE,
        'branch_followup_mask_package_sha256': expected,
        'branch_followup_excerpt_package_sha256': result['branch_followup_excerpt_package_sha256'],
        'offset': offset, 'limit': limit,
        'original_row_count': len(rows), 'returned_row_count': end - offset,
        'remaining_row_count': len(rows) - end,
        'next_offset': end if end < len(rows) else None,
        'original_excerpt_byte_count': result['original_excerpt_byte_count'],
        'retained_original_byte_count': result['retained_original_byte_count'],
        'masked_original_byte_count': result['masked_original_byte_count'],
        'omitted_original_byte_count': result['omitted_original_byte_count'],
        'output_text_byte_count': result['output_text_byte_count'],
        'rows': rows[offset:end],
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    value[PAGE_PIN] = digest(value)
    require(len(canonical(value)) <= MAX_RECEIPT_BYTES, 'Private mask page exceeds byte budget')
    return value


def _flags(p):
    excerpt._flags(p)
    p.add_argument('--retained-excerpt-package', type=Path, required=True)
    p.add_argument('--excerpt-package-sha256', required=True)
    p.add_argument('--mask-choices', type=Path, required=True)
    p.add_argument('--mask-choices-sha256', required=True)
    p.add_argument('--max-mask-package-bytes', type=int, required=True)
    p.add_argument('--confirm-local-mask-choices', action='store_true', required=True)


def _arguments(a):
    return (excerpt._arguments(a), a.retained_excerpt_package, a.excerpt_package_sha256,
            a.mask_choices, a.mask_choices_sha256, a.max_mask_package_bytes)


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
            p.add_argument('--mask-package-sha256', required=True)
            p.add_argument('--offset', type=int, default=0)
            p.add_argument('--limit', type=int, default=20)
    a = parser.parse_args(argv)
    try:
        args = _arguments(a)
        controls = {'confirmed': True, 'mask_choices_confirmed': True}
        if a.operation in ('export', 'verify'):
            result = retain(*args, target=a.output, expected=a.expected_sha256,
                            verify=a.operation == 'verify', **controls)
        else:
            result = preview(*args, **controls)
        key = PIN
        if a.operation == 'page':
            require(a.show_private_json, 'Explicit private mask page disclosure required')
            result = page(result, a.mask_package_sha256, a.offset, a.limit)
            key = PAGE_PIN
        print(canonical(result).decode('ascii') if a.show_private_json else result[key])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private mask choices refused; inspect exact excerpts and explicit ranges.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
