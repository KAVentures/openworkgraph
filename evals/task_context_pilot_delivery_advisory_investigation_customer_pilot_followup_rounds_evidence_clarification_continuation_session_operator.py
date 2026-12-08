"""Initialize an exact new private session for a returned continuation supplement.

The new session inherits only the immutable original question-request
and batch sources from the retained prior coverage anchor. The selected
continuation ordinal and exact prepared supplement determine the new
packet and source selection. A separately retained untrusted response
must reproduce against that packet and supplement. No prior human
review or association is copied into the new session.
"""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_session_operator as session
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_continuation_operator as continuationop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_supplement_response_operator as responseop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation as continuation
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_supplement as supplement
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_index as index
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_supplement_response as response
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_supplement_intake as intake
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _prepared(args, spec_path, spec_pin, expected_plan, ordinal, selection_path,
              supplement_path, response_path, response_pin, extras=()):
    spec_raw, spec = source._read_canonical(spec_path, spec_pin, continuation.MAX_SPEC_BYTES)
    protected = [spec_path, selection_path, supplement_path, response_path, *extras]
    context, anchor_args = continuationop._context(*args, extras=protected, include_anchor=True)
    plan, products = continuation._project(context, spec, spec_pin)
    require(matrix.pin(expected_plan) and plan[continuation.PIN] == expected_plan,
            'Independent exact original continuation plan required')
    chosen = matrix.integer(ordinal, 1, plan['supplement_count']) - 1
    selection, extra = products[chosen]
    row = plan['supplements'][chosen]
    packet_pin, selection_pin, supplement_pin = (row[key] for key in
        ('packet_sha256', 'selection_bytes_sha256', 'supplement_sha256'))
    raw_selection, retained_selection = source._read_canonical(selection_path, selection_pin, supplement.MAX_SPEC_BYTES)
    raw_extra = storage._private_bytes(Path(supplement_path), supplement.MAX_BYTES)
    require(retained_selection == selection and raw_extra == canonical(extra),
            'New retained selection or supplement differs from exact continuation preparation')
    entry, packet = context['packet_material'][packet_pin]
    returned_raw, returned = responseop.read_report(response_path, response_pin, packet, packet_pin,
                                                     extra, supplement_pin)
    source_index = context['source_index']
    value = intake.project(packet, packet_pin, source_index, source_index[index.PIN], entry['mapping'],
                           selection, selection_pin, extra, supplement_pin, returned, response_pin)
    require(storage._private_bytes(Path(spec_path), continuation.MAX_SPEC_BYTES) == spec_raw
            and storage._private_bytes(Path(selection_path), supplement.MAX_SPEC_BYTES) == raw_selection
            and storage._private_bytes(Path(supplement_path), supplement.MAX_BYTES) == raw_extra
            and storage._private_bytes(Path(response_path), response.MAX_BYTES) == returned_raw,
            'Retained continuation or returned clarification changed during session authoring')
    # Only the immutable common source bindings are inherited. Every
    # later supplement/response binding comes from the explicit new files.
    new_args = (anchor_args[0], anchor_args[1], packet_pin, Path(selection_path), selection_pin,
                Path(supplement_path), supplement_pin, Path(response_path), response_pin)
    descriptor = session.specification(new_args, value[intake.PIN])
    descriptor_pin = digest(descriptor)
    require(session.arguments(descriptor, descriptor_pin) == (new_args, value[intake.PIN]),
            'New exact continuation session binding failed round trip')
    return descriptor, value, plan, row


def preview(*args, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private new continuation session required')
    descriptor, value, plan, row = _prepared(*args, extras=[target] if target is not None else [])
    expected = digest(descriptor)
    receipt = {**session._summary(descriptor, expected, value),
               'continuation_sha256': plan[continuation.PIN], 'continuation_ordinal': row['ordinal'],
               'packet_sha256': row['packet_sha256'], 'supplement_sha256': row['supplement_sha256'],
               'selection_bytes_sha256': row['selection_bytes_sha256'],
               'response_sha256': value['response_sha256'],
               'original_coverage_sha256': plan['coverage_sha256'],
               'prior_human_review_transferred': False, 'human_clarification_review_completed': False,
               'coverage_reconciled_after_export': False, 'question_answered': False,
               'external_distribution_authorized': False}
    return descriptor, receipt


def retain(*args, target, expected, verify=False, confirmed=False):
    descriptor, receipt = preview(*args, target=target, confirmed=confirmed)
    reviewop._save_value(descriptor, target, expected, session.MAX_BYTES, verify)
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('preview', 'export', 'verify'):
        p = sub.add_parser(name, allow_abbrev=False)
        p.add_argument('--coverage-index', type=Path, required=True)
        p.add_argument('--coverage-index-sha256', required=True)
        p.add_argument('--coverage-sha256', required=True)
        p.add_argument('--continuation-specification', type=Path, required=True)
        p.add_argument('--continuation-specification-sha256', required=True)
        p.add_argument('--continuation-sha256', required=True)
        p.add_argument('--ordinal', type=int, required=True)
        p.add_argument('--new-supplement-specification', type=Path, required=True)
        p.add_argument('--new-supplement', type=Path, required=True)
        p.add_argument('--new-clarification-response', type=Path, required=True)
        p.add_argument('--new-clarification-response-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if name != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = ((a.coverage_index, a.coverage_index_sha256, a.coverage_sha256),
                a.continuation_specification, a.continuation_specification_sha256, a.continuation_sha256,
                a.ordinal, a.new_supplement_specification, a.new_supplement,
                a.new_clarification_response, a.new_clarification_response_sha256)
        if a.operation == 'preview':
            _, result = preview(*args, confirmed=True)
        else:
            result = retain(*args, target=a.output, expected=a.expected_sha256,
                            verify=a.operation == 'verify', confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result['session_bytes_sha256'])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private continuation session refused; inspect exact prepared supplement and returned clarification.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
