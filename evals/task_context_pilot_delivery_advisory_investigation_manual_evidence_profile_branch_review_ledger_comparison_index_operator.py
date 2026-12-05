"""Author private comparison snapshot bindings without reading evidence.

A snapshot descriptor records only the operator's explicit retained paths,
independent digests, mode and bounded context budget. It is not a ledger,
review, source replay, proof of availability or authorization. Multiple
exact descriptors can be assembled in explicitly supplied order into the
existing comparison index. Neither operation opens any bound artifact;
only the separate comparison operation reproduces the underlying chain.

The descriptors and index contain private paths. Preview returns a
text-free receipt by default; export writes canonical private bytes to
a new exclusive destination. Every input and destination is checked for
overlap. No inference of file identities, permissions or chronology.
"""
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_operator as comparison
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_operator as ledger
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_operator as review
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

PREFIX = comparison.PREFIX + '-index-authoring'
DESCRIPTOR = PREFIX + '-snapshot.v1'
DESCRIPTOR_RECEIPT = PREFIX + '-snapshot-receipt.v1'
DESCRIPTOR_RECEIPT_PIN = 'branch_analysis_review_ledger_snapshot_descriptor_receipt_sha256'
INDEX_RECEIPT = PREFIX + '-receipt.v1'
INDEX_RECEIPT_PIN = 'branch_analysis_review_ledger_index_authoring_receipt_sha256'
MAX_DESCRIPTOR_BYTES = 64 * 1024
MAX_INDEX_BYTES = comparison.MAX_INDEX_BYTES
MAX_RECEIPT_BYTES = 128 * 1024
FIELDS = comparison.INDEX_FIELDS[1:]
FALSE_FIELDS = (
    'underlying_bound_artifacts_opened', 'underlying_source_chain_replayed',
    'underlying_bound_artifact_availability_verified', 'private_paths_disclosed_in_receipt',
    'snapshot_chronology_verified', 'independent_reviewers_verified',
    'review_dispositions_combined', 'source_truth_verified',
    'confirmation_supplied_by_descriptor', 'confirmation_supplied_by_index',
    'external_distribution_authorized', 'execution_authorized',
)
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _seal(value, key):
    value[key] = digest(value)
    require(len(canonical(value)) <= MAX_RECEIPT_BYTES,
            'Private index authoring receipt exceeds byte budget')
    return value


def descriptor(report_pin, mode, path, pin, *, claim=None, selection=None, contexts=None):
    """Build an explicit canonical private descriptor, independent of order."""
    require(matrix.pin(report_pin), 'Independent common provenance digest required')
    row = comparison._entry(1, mode, path, pin, claim, selection, contexts)
    row.pop('ordinal')
    value = {'format': DESCRIPTOR, 'branch_analysis_quote_provenance_sha256': report_pin,
             **row}
    validate_descriptor(value, digest(value), report_pin)
    return value


def validate_descriptor(value, expected, report_pin):
    matrix.exact(value, ('format', 'branch_analysis_quote_provenance_sha256', *FIELDS))
    require(matrix.pin(expected) and matrix.pin(report_pin) and digest(value) == expected
            and value['format'] == DESCRIPTOR
            and value['branch_analysis_quote_provenance_sha256'] == report_pin
            and 0 < len(canonical(value)) <= MAX_DESCRIPTOR_BYTES,
            'Exact bounded private snapshot descriptor required')
    row = comparison._entry(1, *(value[field] for field in FIELDS))
    require(all(row[field] == value[field] for field in FIELDS),
            'Exact canonical snapshot binding fields required')
    paths = [review._path(path) for path, _, _ in comparison._paths(row)]
    operator._separate(paths)
    return value


def _descriptor_paths(value):
    return [review._path(path) for path, _, _ in comparison._paths(value)]


def _controls(mode):
    claimed, selected, reviewed = ledger.MODES[mode]
    flags = [comparison.CONFIRMATIONS[0]]
    if claimed:
        flags.append(comparison.CONFIRMATIONS[1])
    if selected:
        flags.append(comparison.CONFIRMATIONS[2])
    if reviewed:
        flags.extend(comparison.CONFIRMATIONS[3:])
    return flags


def describe_descriptor(value, expected, report_pin):
    validate_descriptor(value, expected, report_pin)
    return _seal({
        'format': DESCRIPTOR_RECEIPT,
        'private_snapshot_descriptor_bytes_sha256': expected,
        'branch_analysis_quote_provenance_sha256': report_pin,
        'ledger_sha256': value['ledger_sha256'],
        'mode': value['mode'],
        'bound_input_count': len(_descriptor_paths(value)),
        'bound_roles': [role for _, role, _ in comparison._paths(value)],
        'fresh_additional_confirmation_flags_for_comparison': _controls(value['mode']),
        'descriptor_records_explicit_bindings_only': True,
        'descriptor_does_not_assign_snapshot_ordinal': True,
        'underlying_source_replay_still_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }, DESCRIPTOR_RECEIPT_PIN)


def snapshot_preview(report_pin, mode, path, pin, *, claim=None, selection=None, contexts=None,
                     confirmed=False, target=None):
    require(confirmed is True, 'Explicit private local snapshot binding authoring confirmation required')
    value = descriptor(report_pin, mode, path, pin, claim=claim,
                       selection=selection, contexts=contexts)
    if target is not None:
        operator._separate([review._path(target), *_descriptor_paths(value)])
    return value, describe_descriptor(value, digest(value), report_pin)


def retain_snapshot(report_pin, mode, path, pin, *, claim=None, selection=None, contexts=None,
                    target, expected, verify=False, confirmed=False):
    """Retain a descriptor only against its independently recorded whole-file digest."""
    require(confirmed is True and matrix.pin(expected),
            'Explicit private descriptor retention and independent preview digest required')
    target = review._path(target)
    value, receipt = snapshot_preview(report_pin, mode, path, pin, claim=claim,
                                      selection=selection, contexts=contexts,
                                      confirmed=True, target=target)
    require(receipt['private_snapshot_descriptor_bytes_sha256'] == expected,
            'Original exact private snapshot descriptor preview changed')
    raw = canonical(value)
    if not verify:
        operator._save(target, raw, MAX_DESCRIPTOR_BYTES)
    reviewop._repeat(target, raw, MAX_DESCRIPTOR_BYTES)
    return receipt


def _entry(value):
    return tuple(value[field] for field in FIELDS)


def assemble(report_pin, descriptors):
    """Use explicit supplied order. Reproduce the existing canonical index format."""
    require(matrix.pin(report_pin) and isinstance(descriptors, (list, tuple))
            and 2 <= len(descriptors) <= comparison.MAX_SNAPSHOTS,
            'Explicit bounded ordered snapshot descriptor population required')
    entries, pins, rows = [], set(), []
    for ordinal, item in enumerate(descriptors, 1):
        require(isinstance(item, (list, tuple)) and len(item) == 2,
                'Exact descriptor and independent whole-file digest required')
        value, expected = item
        validate_descriptor(value, expected, report_pin)
        require(expected not in pins, 'Repeated private snapshot descriptor identity refused')
        pins.add(expected)
        entries.append(_entry(value))
        rows.append({
            'snapshot_ordinal': ordinal,
            'descriptor_bytes_sha256': expected,
            'mode': value['mode'],
            'ledger_sha256': value['ledger_sha256'],
            'bound_input_count': len(_descriptor_paths(value)),
        })
    result = comparison.index(report_pin, entries)
    expected = digest(result)
    description = comparison.describe_index(result, expected, report_pin)
    receipt = _seal({
        'format': INDEX_RECEIPT,
        'private_ledger_comparison_index_bytes_sha256': expected,
        'branch_analysis_quote_provenance_sha256': report_pin,
        'snapshot_count': len(rows),
        'snapshots': rows,
        'distinct_bound_input_count': description['distinct_bound_input_count'],
        'distinct_bound_input_counts_by_role': description['distinct_bound_input_counts_by_role'],
        'fresh_additional_confirmation_flags_for_comparison': description['fresh_additional_confirmation_flags'],
        'base_provenance_confirmations_also_required': True,
        'comparison_confirmation_also_required': True,
        'descriptor_order_is_supplied_order_not_chronology': True,
        'underlying_source_replay_still_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }, INDEX_RECEIPT_PIN)
    return result, receipt


def _read_descriptors(report_pin, bindings, target=None):
    require(matrix.pin(report_pin) and isinstance(bindings, (list, tuple))
            and 2 <= len(bindings) <= comparison.MAX_SNAPSHOTS,
            'Explicit bounded descriptor paths and independent pins required')
    normalized = []
    for binding in bindings:
        require(isinstance(binding, (list, tuple)) and len(binding) == 2
                and matrix.pin(binding[1]), 'Exact private descriptor path and digest required')
        normalized.append((review._path(binding[0]), binding[1]))
    paths = [path for path, _ in normalized]
    extra = [] if target is None else [review._path(target)]
    operator._separate([*paths, *extra])
    supplied, repeat, bound = [], [], set()
    for path, expected in normalized:
        raw, value = reviewop._read(path, expected, MAX_DESCRIPTOR_BYTES)
        validate_descriptor(value, expected, report_pin)
        bound.update(_descriptor_paths(value))
        supplied.append((value, expected))
        repeat.append((path, raw))
    # No descriptor or output may reside inside a bound private input
    # or alias a bound input. Exact shared bound inputs are validated
    # for consistent roles and digests by comparison.index().
    operator._separate([*paths, *extra, *sorted(bound)])
    return supplied, repeat


def index_preview(report_pin, bindings, *, confirmed=False, target=None):
    require(confirmed is True, 'Explicit private local comparison index authoring confirmation required')
    supplied, repeat = _read_descriptors(report_pin, bindings, target)
    result, receipt = assemble(report_pin, supplied)
    for path, raw in repeat:
        reviewop._repeat(path, raw, MAX_DESCRIPTOR_BYTES)
    return result, receipt


def retain_index(report_pin, bindings, *, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected),
            'Explicit private index retention and independent preview digest required')
    target = review._path(target)
    result, receipt = index_preview(report_pin, bindings, confirmed=True, target=target)
    require(receipt['private_ledger_comparison_index_bytes_sha256'] == expected,
            'Original exact private comparison index preview changed')
    raw = canonical(result)
    if not verify:
        operator._save(target, raw, MAX_INDEX_BYTES)
    reviewop._repeat(target, raw, MAX_INDEX_BYTES)
    return receipt


def _binding_flags(p, mode):
    claim, selection, contexts = ledger.MODES[mode]
    p.add_argument('--quote-provenance-sha256', required=True)
    ledger._path_pair(p, '--retained-review-ledger', '--review-ledger-sha256')
    if claim:
        ledger._path_pair(p, '--human-analysis-choices', '--human-analysis-choices-sha256')
        ledger._path_pair(p, '--retained-human-analysis-review', '--human-analysis-review-sha256')
    if selection:
        ledger._path_pair(p, '--quote-inspection-choices', '--quote-inspection-choices-sha256')
        ledger._path_pair(p, '--retained-quote-inspection-result', '--quote-inspection-result-sha256')
    if contexts:
        p.add_argument('--candidate-context-bytes-per-side', type=int, required=True)
        p.add_argument('--max-quote-inspection-packet-bytes', type=int, required=True)
        ledger._path_pair(p, '--retained-quote-context-packet', '--quote-context-packet-sha256')
        ledger._path_pair(p, '--quote-context-review-choices', '--quote-context-review-choices-sha256')
        ledger._path_pair(p, '--retained-quote-context-review', '--quote-context-review-sha256')


def _bindings(a, mode):
    has_claim, has_selection, has_context = ledger.MODES[mode]
    args = (a.quote_provenance_sha256, mode, a.retained_review_ledger, a.review_ledger_sha256)
    kwargs = {}
    if has_claim:
        kwargs['claim'] = (a.human_analysis_choices, a.human_analysis_choices_sha256,
                           a.retained_human_analysis_review, a.human_analysis_review_sha256)
    if has_selection:
        kwargs['selection'] = (a.quote_inspection_choices, a.quote_inspection_choices_sha256,
                               a.retained_quote_inspection_result, a.quote_inspection_result_sha256)
    if has_context:
        kwargs['contexts'] = (a.candidate_context_bytes_per_side, a.max_quote_inspection_packet_bytes,
                              a.retained_quote_context_packet, a.quote_context_packet_sha256,
                              a.quote_context_review_choices, a.quote_context_review_choices_sha256,
                              a.retained_quote_context_review, a.quote_context_review_sha256)
    return args, kwargs


def _authoring_flags(p, operation):
    p.add_argument('--confirm-local-index-authoring', action='store_true', required=True)
    p.add_argument('--show-private-json', action='store_true')
    if operation != 'preview':
        p.add_argument('--output', type=Path, required=True)
        p.add_argument('--expected-bytes-sha256', required=True)


def main(argv=None):
    parser = profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=profile._Parser)
    for mode in ledger.MODES:
        for operation in ('preview', 'export', 'verify'):
            p = sub.add_parser('snapshot-' + mode + '-' + operation, allow_abbrev=False)
            _binding_flags(p, mode)
            _authoring_flags(p, operation)
    for operation in ('preview', 'export', 'verify'):
        p = sub.add_parser('index-' + operation, allow_abbrev=False)
        p.add_argument('--quote-provenance-sha256', required=True)
        # One repeated path/digest pair preserves explicit pairing and order.
        p.add_argument('--snapshot-descriptor', nargs=2, action='append', required=True,
                       metavar=('PATH', 'SHA256'))
        _authoring_flags(p, operation)
    a = parser.parse_args(argv)
    try:
        stage, operation = a.operation.rsplit('-', 1)
        if stage == 'index':
            args = (a.quote_provenance_sha256, a.snapshot_descriptor)
            kwargs = {}
            preview, retain = index_preview, retain_index
            key = 'private_ledger_comparison_index_bytes_sha256'
        else:
            args, kwargs = _bindings(a, stage.removeprefix('snapshot-'))
            preview, retain = snapshot_preview, retain_snapshot
            key = 'private_snapshot_descriptor_bytes_sha256'
        if operation == 'preview':
            _, result = preview(*args, **kwargs, confirmed=True)
        else:
            result = retain(*args, **kwargs, target=a.output, expected=a.expected_bytes_sha256,
                            verify=operation == 'verify', confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[key])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private index authoring refused; inspect explicit bindings and exact retained digests.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
