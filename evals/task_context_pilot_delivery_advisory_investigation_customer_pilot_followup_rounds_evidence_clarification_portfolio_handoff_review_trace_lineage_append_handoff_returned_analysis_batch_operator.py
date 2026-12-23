"""Import several explicit returned analyses with one common question replay.

This is a local batch of the existing exact single-response import
format, not a new model client. Every response is independently pinned,
parsed, validated and retained; duplicate raw content is refused.
A separate local operation reproduces the batch and authors the existing
comparison index. No source path is copied into the retained batch.
"""
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_analysis_operator as analysisop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_questions_operator as questionop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_comparison_operator as compareop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_reconcile_operator as reconcileop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_questions as questions
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_comparison as compare
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

INDEX = 'openworkgraph.delivery-advisory-returned-analysis-batch-index.v1'
FORMAT = 'openworkgraph.delivery-advisory-returned-analysis-batch.v1'
PIN = 'advisory_returned_analysis_batch_sha256'
RECEIPT = 'private-returned-analysis-batch-receipt.json'
MAX_INDEX_BYTES = 256 * 1024
MAX_RECEIPT_BYTES = 128 * 1024
MAX_BATCH_BYTES = compare.MAX_RESPONSES * analysisop.MAX_PACKAGE_BYTES + MAX_RECEIPT_BYTES
FIELDS = ('ordinal', 'raw_response_path', 'raw_response_bytes_sha256', 'maximum_import_bytes')
FALSE_FIELDS = (
    'provider_identity_authenticated', 'independent_model_generation_verified',
    'model_claim_semantically_verified', 'claim_entailment_verified',
    'source_truth_verified', 'evidence_sufficiency_verified',
    'preferred_response_selected', 'duplicate_canonical_response_discarded',
    'atomic_source_snapshot_verified', 'source_paths_copied_into_batch',
    'external_distribution_authorized', 'execution_authorized',
)
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def index(question_pin, entries):
    require(matrix.pin(question_pin) and isinstance(entries, (tuple, list))
            and 2 <= len(entries) <= compare.MAX_RESPONSES,
            'Explicit bounded raw returned-analysis population required')
    rows = []
    for ordinal, entry in enumerate(entries, 1):
        require(isinstance(entry, (tuple, list)) and len(entry) == 3,
                'Exact raw response path, independent digest and original import budget required')
        path, pin, maximum = entry
        rows.append(dict(zip(FIELDS, (ordinal, str(path), pin, maximum))))
    value = {'format': INDEX, 'original_question_package_sha256': question_pin, 'raw_responses': rows}
    validate_index(value, digest(value), question_pin)
    return value


def validate_index(value, expected, question_pin):
    matrix.exact(value, ('format', 'original_question_package_sha256', 'raw_responses'))
    require(matrix.pin(expected) and digest(value) == expected and value['format'] == INDEX
            and matrix.pin(question_pin) and value['original_question_package_sha256'] == question_pin
            and isinstance(value['raw_responses'], list)
            and 2 <= len(value['raw_responses']) <= compare.MAX_RESPONSES
            and len(canonical(value)) <= MAX_INDEX_BYTES,
            'Independent exact bounded private raw response index required')
    rows, paths, pins = [], [], set()
    for ordinal, row in enumerate(value['raw_responses'], 1):
        matrix.exact(row, FIELDS)
        pin = row['raw_response_bytes_sha256']
        require(matrix.integer(row['ordinal'], 1, compare.MAX_RESPONSES) == ordinal
                and matrix.pin(pin) and pin not in pins,
                'Exact ordered distinct raw response roster required')
        pins.add(pin)
        path = Path(profile._path(row['raw_response_path']))
        budget = matrix.integer(row['maximum_import_bytes'], 1, analysisop.MAX_PACKAGE_BYTES)
        paths.append(path)
        rows.append((path, pin, budget))
    operator._separate(paths)
    return rows, paths


def _name(ordinal):
    return 'private-analysis-%03d' % matrix.integer(ordinal, 1, compare.MAX_RESPONSES)


def project(value, expected, question_pin, schema_pin, blank_pin, index_pin, entries, maximum):
    """Build the existing exact import package for every supplied raw response."""
    matrix.integer(maximum, 1, MAX_BATCH_BYTES)
    require(matrix.pin(index_pin) and isinstance(entries, (tuple, list))
            and 2 <= len(entries) <= compare.MAX_RESPONSES,
            'Explicit bounded exact raw response population and independent index pin required')
    packages, rows, raw_pins, canonical_groups = {}, [], set(), {}
    total = 0
    for ordinal, entry in enumerate(entries, 1):
        require(isinstance(entry, (tuple, list)) and len(entry) == 3,
                'Exact raw response bytes, digest and independent import budget required')
        raw, raw_pin, budget = entry
        require(type(raw) is bytes and matrix.pin(raw_pin) and raw_pin not in raw_pins
                and sha256(raw).hexdigest() == raw_pin,
                'Exact distinct original raw response bytes required')
        raw_pins.add(raw_pin)
        files, receipt, validation = analysisop.project(
            value, expected, question_pin, schema_pin, blank_pin, raw, raw_pin, budget)
        name = _name(ordinal)
        packages[name] = files
        count = sum(map(len, files.values()))
        total += count
        require(total <= maximum, 'Nested imports exceed aggregate batch byte budget')
        canonical_pin = receipt['canonical_model_response_bytes_sha256']
        canonical_groups.setdefault(canonical_pin, []).append(ordinal)
        rows.append({
            'ordinal': ordinal, 'relative_import_directory': name,
            'raw_response_bytes_sha256': raw_pin,
            'canonical_response_sha256': canonical_pin,
            'import_package_sha256': receipt[analysisop.PIN],
            'validation_sha256': receipt['returned_analysis_validation_sha256'],
            'maximum_import_bytes': budget, 'retained_import_byte_count': count,
            'untrusted_claim_count': validation['untrusted_claim_count'],
            'exact_quote_occurrence_count': validation['exact_quote_occurrence_count'],
            'quote_byte_membership_count': validation['exact_quote_byte_membership_count'],
            'files': handoffop._manifest(files),
            'provider_identity_authenticated': False,
        })
    groups = [{
        'canonical_response_sha256': pin, 'import_ordinals': ordinals,
        'response_occurrence_count': len(ordinals),
        'independent_generation_verified': False,
    } for pin, ordinals in canonical_groups.items()]
    receipt = {
        'format': FORMAT, 'original_question_package_sha256': question_pin,
        'question_context_sha256': expected, 'response_schema_bytes_sha256': schema_pin,
        'blank_response_bytes_sha256': blank_pin, 'private_raw_response_index_sha256': index_pin,
        'supplied_raw_response_count': len(rows), 'distinct_canonical_response_count': len(groups),
        'repeated_canonical_response_group_count': sum(len(row['import_ordinals']) > 1 for row in groups),
        'selected_human_question_count': value['question_count'],
        'untrusted_claim_occurrence_count': sum(row['untrusted_claim_count'] for row in rows),
        'quote_occurrence_count': sum(row['exact_quote_occurrence_count'] for row in rows),
        'quote_byte_membership_count': sum(row['quote_byte_membership_count'] for row in rows),
        'maximum_batch_bytes': maximum, 'nested_import_byte_count': total,
        'imports': rows, 'exact_canonical_response_groups': groups,
        'all_imports_use_existing_exact_single_response_format': True,
        'every_supplied_response_independently_validated': True,
        'all_canonical_duplicates_preserved_as_occurrences': True,
        'separate_human_review_and_source_verification_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    receipt[PIN] = digest(receipt)
    raw_receipt = canonical(receipt)
    require(0 < len(raw_receipt) <= MAX_RECEIPT_BYTES and total + len(raw_receipt) <= maximum,
            'Complete batch including receipt exceeds byte budget')
    return packages, receipt


@replay.unchanged_sources
def _material(args, question_root, question_pin, index_path, index_pin, maximum, extras=()):
    require(isinstance(args, (tuple, list)) and len(args) == 6 and matrix.pin(question_pin),
            'Exact complete original question package bindings required')
    root = clientop._root(Path(question_root), verify=True)
    index_path = Path(profile._path(str(index_path)))
    raw_index, value_index = reviewop._read(index_path, index_pin, MAX_INDEX_BYTES)
    entries, paths = validate_index(value_index, index_pin, question_pin)
    protected = [root, index_path, *paths, *map(Path, extras)]
    operator._separate(protected)
    question_files, question_receipt, value = questionop._package(*args, extras=protected)
    require(question_receipt[questionop.PIN] == question_pin,
            'Original exact retained question package changed')
    reconcileop._repeat(root, question_files, questionop.LIMITS)
    supplied = []
    for path, pin, budget in entries:
        ws.private_dir(path.parent)
        raw = storage._private_bytes(path, analysisop.MAX_RAW_BYTES)
        require(sha256(raw).hexdigest() == pin, 'Original exact raw response changed')
        supplied.append((raw, pin, budget))
    packages, receipt = project(
        value, value[questions.PIN], question_pin, question_receipt['response_schema_bytes_sha256'],
        question_receipt['blank_response_bytes_sha256'], index_pin, supplied, maximum)
    for (path, _, _), (raw, _, _) in zip(entries, supplied):
        require(storage._private_bytes(path, analysisop.MAX_RAW_BYTES) == raw,
                'Original raw response bytes changed during batch import')
    reconcileop._repeat(root, question_files, questionop.LIMITS)
    reviewop._repeat(index_path, raw_index, MAX_INDEX_BYTES)
    return packages, receipt, entries


def _repeat(root, packages, receipt):
    root = clientop._root(Path(root), verify=True)
    ws.exact_names(root, [RECEIPT, *packages])
    for name, files in packages.items():
        child = clientop._root(root/name, verify=True)
        reconcileop._repeat(child, files, analysisop.LIMITS)
    reviewop._repeat(root/RECEIPT, canonical(receipt), MAX_RECEIPT_BYTES)
    ws.exact_names(root, [RECEIPT, *packages])


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private local batch import preview required')
    return _material(*args)[1]


def retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact batch import preview required')
    root = clientop._root(Path(target), verify=verify)
    packages, receipt, _ = _material(*args, extras=[root])
    require(receipt[PIN] == expected, 'Original exact batch import preview changed')
    if not verify:
        root.mkdir(mode=0o700)
        for name, files in packages.items():
            handoffop._write(root/name, files, analysisop.LIMITS, False)
        # Receipt written last. A failed/interrupted export has no
        # complete retained receipt and cannot pass verification.
        operator._save(root/RECEIPT, canonical(receipt), MAX_RECEIPT_BYTES)
    _repeat(root, packages, receipt)
    return receipt


def comparison_index_preview(args, batch_root, batch_pin, *, confirmed=False, target=None):
    require(confirmed is True and isinstance(args, (tuple, list)) and len(args) == 6
            and matrix.pin(batch_pin), 'Explicit exact retained batch required for local comparison index')
    root = clientop._root(Path(batch_root), verify=True)
    extras = [root, *([Path(target)] if target is not None else [])]
    packages, receipt, entries = _material(*args, extras=extras)
    require(receipt[PIN] == batch_pin, 'Original exact retained batch import changed')
    _repeat(root, packages, receipt)
    rows = []
    for (path, pin, budget), row in zip(entries, receipt['imports']):
        require(row['raw_response_bytes_sha256'] == pin and row['maximum_import_bytes'] == budget,
                'Exact batch import and original raw response index differ')
        rows.append((path, pin, root/row['relative_import_directory'], row['import_package_sha256'], budget))
    value = compareop.index(receipt['original_question_package_sha256'], rows)
    _repeat(root, packages, receipt)
    return value


def comparison_index_retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected),
            'Independent exact comparison index preview required')
    target = Path(profile._path(str(target)))
    value = comparison_index_preview(*args, confirmed=True, target=target)
    require(digest(value) == expected, 'Original exact comparison index changed')
    raw = canonical(value)
    if not verify:
        operator._save(target, raw, compareop.MAX_INDEX_BYTES)
    reviewop._repeat(target, raw, compareop.MAX_INDEX_BYTES)
    return value


def _binding_flags(p):
    questionop._package_flags(p)
    p.add_argument('--question-package', type=Path, required=True)
    p.add_argument('--question-package-sha256', required=True)
    p.add_argument('--raw-response-index', type=Path, required=True)
    p.add_argument('--raw-response-index-sha256', required=True)
    p.add_argument('--max-analysis-batch-bytes', type=int, required=True)


def _binding_arguments(a):
    return (questionop._package_arguments(a), a.question_package, a.question_package_sha256,
            a.raw_response_index, a.raw_response_index_sha256, a.max_analysis_batch_bytes)


def main(argv=None):
    parser = profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=profile._Parser)
    for family in ('batch', 'index'):
        for operation in ('preview', 'export', 'verify'):
            p = sub.add_parser(family+'-'+operation, allow_abbrev=False)
            _binding_flags(p)
            if family == 'index':
                p.add_argument('--retained-analysis-batch', type=Path, required=True)
                p.add_argument('--retained-analysis-batch-sha256', required=True)
            if operation != 'preview':
                p.add_argument('--output', type=Path, required=True)
                p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        family, operation = a.operation.split('-')
        require(not (family == 'index' and a.show_private_json),
                'Private comparison index paths must not be printed')
        args = _binding_arguments(a)
        retention = ({'target': a.output, 'expected': a.expected_sha256, 'verify': operation == 'verify'}
                     if operation != 'preview' else {})
        if family == 'batch':
            function = preview if operation == 'preview' else retain
        else:
            args = (args, a.retained_analysis_batch, a.retained_analysis_batch_sha256)
            function = comparison_index_preview if operation == 'preview' else comparison_index_retain
        result = function(*args, confirmed=True, **retention)
        field = result[PIN] if family == 'batch' else digest(result)
        print(canonical(result).decode('ascii') if a.show_private_json else field)
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private returned analysis batch refused; inspect exact raw index, question package and retained bytes.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
