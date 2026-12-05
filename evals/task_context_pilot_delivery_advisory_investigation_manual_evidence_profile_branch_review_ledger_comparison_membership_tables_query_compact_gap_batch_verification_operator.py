"""Verify a retained gap batch package with its exact original compact packets.

This downstream operation authenticates exact package bytes using an
independently retained batch receipt digest. It verifies all prior and
new compact packets, reproduces the original coverage and gap plan from
their actual scopes, and reconciles the updated coverage and remaining
gap roster. It never opens the retained original full query, the table
package, source evidence, or paths embedded in metadata.

Reproducing the original receipt's asserted full-query replay flag is
not independent verification of that replay. A coordinated fabricated
but consistent set of compact packets is not made truthful by hashing.
"""
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_batch_operator as batch
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_requests_operator as gap
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_coverage_operator as coverage
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_operator as compact
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_verification_operator as verify
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_verification_operator as verifier
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_operator as review
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

PREFIX = batch.PREFIX + '-standalone-verification'
FORMAT = PREFIX + '.v1'
PIN = 'branch_analysis_review_selection_membership_tables_query_compact_gap_batch_verification_sha256'
MAX_RECEIPT_BYTES = 128 * 1024
FALSE_FIELDS = tuple(dict.fromkeys((*coverage.FALSE_FIELDS, *batch.FALSE_FIELDS,
    'original_full_query_opened',
    'original_full_query_independently_replayed',
    'original_table_package_opened',
    'original_prior_packets_reproduced_from_full_query',
    'new_packets_reexecuted_against_full_query',
    'batch_receipt_creator_identity_verified',
    'batch_receipt_freshness_verified',
    'authorization_inferred_from_receipt_digest',
)))
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _receipt(raw, expected):
    value = verifier._json(raw, batch.MAX_RECEIPT_BYTES)
    verifier._check(value, expected, batch.PIN, batch.FORMAT, batch.MAX_RECEIPT_BYTES)
    require(all(value.get(field) is False for field in batch.FALSE_FIELDS)
            and value.get('prior_packets_reproduced_from_original_full_query') is True
            and value.get('only_explicit_selected_original_requests_fulfilled') is True,
            'Exact nonauthorizing original batch receipt required')
    count = matrix.integer(value['original_request_count'], 1, gap.MAX_REQUESTS)
    previous = matrix.integer(value['previous_packet_count'], 2, coverage.MAX_PACKETS-1)
    ordinals = value['selected_original_request_ordinals']
    require(type(ordinals) is list and 1 <= len(ordinals) <= coverage.MAX_PACKETS-previous
            and all(type(n) is int and 1 <= n <= count for n in ordinals)
            and ordinals == sorted(set(ordinals)),
            'Exact increasing original batch request ordinals required')
    matrix.integer(value['maximum_package_bytes'], 1, batch.MAX_BYTES)
    for field in ('branch_analysis_review_selection_membership_tables_query_compact_gap_requests_sha256',
                  'branch_analysis_review_selection_membership_tables_query_sha256',
                  'previous_compact_coverage_sha256', 'updated_compact_coverage_sha256',
                  'remaining_gap_requests_sha256'):
        require(matrix.pin(value[field]), 'Exact original batch lineage digest required')
    prior_pins = value['previous_compact_packet_sha256s']
    require(type(prior_pins) is list and len(prior_pins) == previous
            and all(matrix.pin(pin) for pin in prior_pins) and len(set(prior_pins)) == previous,
            'Exact distinct original prior packet digest population required')
    return value


def _limits(receipt):
    # Derive filenames exclusively from validated original ordinals.
    # Never open arbitrary paths supplied by the retained receipt.
    return {
        **{batch._packet_name(n): compact.MAX_BYTES
           for n in receipt['selected_original_request_ordinals']},
        batch.COVERAGE: coverage.MAX_BYTES,
        batch.REMAINING: gap.MAX_BYTES,
        batch.RECEIPT: batch.MAX_RECEIPT_BYTES,
    }


def _manifest(files, receipt):
    handoffop._bounded(files, _limits(receipt), receipt['maximum_package_bytes'])
    manifest = handoffop._manifest({name: raw for name, raw in files.items() if name != batch.RECEIPT})
    require(canonical(receipt['files']) == canonical(manifest),
            'Exact retained batch file manifest differs')


def _original_plan(receipt, prior, remaining):
    require(isinstance(prior, (list, tuple))
            and len(prior) == receipt['previous_packet_count'],
            'Complete original prior packet population required')
    require(all(isinstance(item, (list, tuple)) and len(item) == 2 for item in prior)
            and [expected for _, expected in prior] == receipt['previous_compact_packet_sha256s'],
            'Exact original ordered prior packet pins required')
    before = coverage.project(prior)
    require(before[coverage.PIN] == receipt['previous_compact_coverage_sha256']
            and before['branch_analysis_review_selection_membership_tables_query_sha256'] ==
                receipt['branch_analysis_review_selection_membership_tables_query_sha256'],
            'Original compact coverage or full-query lineage differs')
    # The remaining roster retains exactly the original target and
    # budget controls. Reconstruct the prior roster rather than trusting
    # a previously asserted missing scope or an arbitrary request.
    plan = gap.project(
        before, before[coverage.PIN], remaining['target_population_ids'],
        remaining['target_query_ordinals'], remaining['target_mode'],
        remaining['max_populations_per_request'], remaining['maximum_request_count'],
        remaining['maximum_compact_packet_bytes'])
    require(plan[gap.PIN] == receipt['branch_analysis_review_selection_membership_tables_query_compact_gap_requests_sha256'],
            'Original gap plan does not reproduce from supplied prior packets')
    return before, plan


def _new_packets(files, receipt):
    rows = receipt['new_packets']
    ordinals = receipt['selected_original_request_ordinals']
    require(type(rows) is list and len(rows) == len(ordinals),
            'Exact selected new packet receipt population required')
    result = []
    for ordinal, row in zip(ordinals, rows):
        require(type(row) is dict and type(row['original_request_ordinal']) is int
                and row['original_request_ordinal'] == ordinal
                and row['name'] == batch._packet_name(ordinal)
                and matrix.pin(row['compact_packet_sha256']),
                'Exact generated new packet name and digest required')
        packet = verifier._json(files[batch._packet_name(ordinal)], compact.MAX_BYTES)
        verify.project(packet, row['compact_packet_sha256'])
        result.append(packet)
    return result


def verify_files(files, expected, prior):
    """Check exact retained bytes, prior scopes and all derivable coverage arithmetic."""
    require(type(files) is dict and batch.RECEIPT in files
            and all(type(raw) is bytes for raw in files.values()),
            'Exact private retained batch files required')
    receipt = _receipt(files[batch.RECEIPT], expected)
    _manifest(files, receipt)
    updated = verifier._json(files[batch.COVERAGE], coverage.MAX_BYTES)
    verifier._check(updated, receipt['updated_compact_coverage_sha256'],
                    coverage.PIN, coverage.FORMAT, coverage.MAX_BYTES)
    remaining = verifier._json(files[batch.REMAINING], gap.MAX_BYTES)
    verifier._check(remaining, receipt['remaining_gap_requests_sha256'], gap.PIN, gap.FORMAT, gap.MAX_BYTES)
    before, plan = _original_plan(receipt, prior, remaining)
    packets = _new_packets(files, receipt)
    # This reconstructs the exact *expected retained receipt* from
    # actually supplied compact packets. It does not execute the full
    # query or newly assert the original replay flag.
    expected_files, limits, original_receipt = batch._assemble_expected(
        plan, plan[gap.PIN], receipt['branch_analysis_review_selection_membership_tables_query_sha256'],
        prior, before, receipt['selected_original_request_ordinals'], packets,
        receipt['maximum_package_bytes'])
    require(original_receipt[batch.PIN] == expected
            and set(files) == set(limits) == set(expected_files)
            and all(files[name] == raw for name, raw in expected_files.items()),
            'Exact batch receipt, new packets or updated coverage do not reproduce')
    result = {
        'format': FORMAT,
        'branch_analysis_review_selection_membership_tables_query_compact_gap_batch_sha256': expected,
        'batch_receipt_bytes_sha256': digest(receipt),
        'branch_analysis_review_selection_membership_tables_query_compact_gap_requests_sha256': plan[gap.PIN],
        'branch_analysis_review_selection_membership_tables_query_sha256':
            receipt['branch_analysis_review_selection_membership_tables_query_sha256'],
        'previous_compact_coverage_sha256': before[coverage.PIN],
        'updated_compact_coverage_sha256': updated[coverage.PIN],
        'remaining_gap_requests_sha256': remaining[gap.PIN],
        'package_file_count': len(files), 'package_byte_count': sum(map(len, files.values())),
        'files': handoffop._manifest(files),
        **{key: receipt[key] for key in (
            'previous_compact_packet_sha256s', 'new_compact_packet_sha256s',
            'updated_compact_packet_sha256s', 'previous_packet_count', 'new_packet_count',
            'updated_packet_count', 'remaining_packet_capacity',
            'selected_original_request_ordinals', 'original_request_count',
            'remaining_request_count', 'original_target_measurement_scope_count',
            'previous_target_missing_measurement_scope_count',
            'fulfilled_target_measurement_scope_count', 'remaining_target_missing_measurement_scope_count',
            'coverage_measurement_delta')},
        'independent_exact_batch_receipt_digest_checked': True,
        'exact_fixed_package_files_and_manifest_checked': True,
        'all_prior_and_new_compact_packets_independently_structurally_verified': True,
        'original_gap_plan_reproduced_from_prior_compact_packet_scopes': True,
        'selected_request_scope_and_actual_compact_packet_budget_checked': True,
        'updated_coverage_and_remaining_gap_roster_reproduced': True,
        'original_full_query_replay_assertion_present_in_retained_receipt': True,
        'original_full_query_replay_assertion_not_independently_reproduced': True,
        'authoritative_original_source_replay_still_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_RECEIPT_BYTES,
            'Private standalone batch verification receipt exceeds byte budget')
    return result


def _paths(root, prior_bindings, extras):
    root = clientop._root(Path(root), verify=True)
    require(isinstance(prior_bindings, (list, tuple))
            and 2 <= len(prior_bindings) < coverage.MAX_PACKETS,
            'Explicit complete prior packet bindings required')
    normalized = []
    for item in prior_bindings:
        require(isinstance(item, (list, tuple)) and len(item) == 2 and matrix.pin(item[1]),
                'Exact prior packet path and independently recorded pin required')
        normalized.append((review._path(item[0]), item[1]))
    operator._separate([root, *[path for path, _ in normalized], *map(review._path, extras)])
    return root, normalized


def preview(root, expected, prior_bindings, *, confirmed=False, extras=()):
    require(confirmed is True, 'Explicit local standalone batch package verification required')
    root, bindings = _paths(root, prior_bindings, extras)
    raw = storage._private_bytes(root/batch.RECEIPT, batch.MAX_RECEIPT_BYTES)
    receipt = _receipt(raw, expected)
    require([pin for _, pin in bindings] == receipt['previous_compact_packet_sha256s'],
            'Exact independently supplied prior packet bindings differ')
    limits = _limits(receipt)
    clientop.ws.exact_names(root, tuple(limits))
    files = {batch.RECEIPT: raw}
    total = len(raw)
    for name, maximum in limits.items():
        if name == batch.RECEIPT:
            continue
        files[name] = storage._private_bytes(root/name, maximum)
        total += len(files[name])
        require(total <= receipt['maximum_package_bytes'], 'Retained batch exceeds original byte budget')
    _manifest(files, receipt)
    prior = []
    for path, pin in bindings:
        packet, _ = verify._read(path, pin)
        prior.append((packet, pin))
    result = verify_files(files, expected, prior)
    clientop.ws.exact_names(root, tuple(limits))
    for name, content in files.items():
        reviewop._repeat(root/name, content, limits[name])
    for (path, _), (packet, _) in zip(bindings, prior):
        reviewop._repeat(path, canonical(packet), compact.MAX_BYTES)
    clientop.ws.exact_names(root, tuple(limits))
    return result


def retain(root, expected, prior_bindings, *, target, verification_pin, confirmed=False,
           verify_existing=False):
    require(confirmed is True and matrix.pin(verification_pin),
            'Explicit private batch verification retention and independent preview digest required')
    target = review._path(target)
    result = preview(root, expected, prior_bindings, confirmed=True, extras=[target])
    require(result[PIN] == verification_pin, 'Original exact standalone batch verification preview changed')
    raw = canonical(result)
    if not verify_existing:
        operator._save(target, raw, MAX_RECEIPT_BYTES)
    reviewop._repeat(target, raw, MAX_RECEIPT_BYTES)
    return result


def main(argv=None):
    parser = profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=profile._Parser)
    for operation in ('preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--retained-gap-batch', type=Path, required=True)
        p.add_argument('--gap-batch-sha256', required=True)
        p.add_argument('--packet', nargs=2, action='append', required=True, metavar=('PATH', 'SHA256'))
        p.add_argument('--confirm-local-gap-batch-verification', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (a.retained_gap_batch, a.gap_batch_sha256, a.packet)
        result = (preview(*args, confirmed=True) if a.operation == 'preview' else retain(
            *args, target=a.output, verification_pin=a.expected_sha256, confirmed=True,
            verify_existing=a.operation == 'verify'))
        print(canonical(result).decode('ascii') if a.show_private_json else result[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private gap batch verification refused; inspect exact package bytes and prior packet pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
