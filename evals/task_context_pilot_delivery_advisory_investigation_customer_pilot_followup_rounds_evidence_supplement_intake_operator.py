"""Reproduce exact private supplemental evidence and reconcile untrusted citations.

The coordinator reopens the original human-request-bound source selection,
retained supplement and response. No generated text becomes an original
human declaration, evidence grant, approved action or answered question.
"""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_package_inspect_operator as inspector
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_question_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_source_supplement_operator as supplementop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_supplement_response_operator as responseop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_index as index
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_supplement as supplement
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_supplement_response as response
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_supplement_intake as intake
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

require = matrix.require
canonical = matrix.canonical


@replay.unchanged_sources
def _material(args, question_drilldown_pin, packet_pin, spec_path, spec_pin,
            supplement_path, supplement_pin, response_path, response_pin, *,
            extras=(), include_sources=False):
    raw, spec = source._read_canonical(spec_path, spec_pin, supplement.MAX_SPEC_BYTES)
    extra_raw = storage._private_bytes(Path(supplement_path), supplement.MAX_BYTES)
    extra = inspector._json(extra_raw, supplement.MAX_BYTES)
    protected = [spec_path, supplement_path, response_path, *extras]
    context, question_drilldown = supplementop._context_full(args, question_drilldown_pin, packet_pin, protected)
    packet, source_index, mapping, allowed = context
    rebuilt = supplementop._project(*context, spec, spec_pin)
    require(rebuilt == extra and rebuilt[supplement.PIN] == supplement_pin,
            'Original retained human-request-bound supplement changed')
    returned_raw, returned = responseop.read_report(response_path, response_pin, packet, packet_pin,
                                                     extra, supplement_pin)
    result = intake.project(packet, packet_pin, source_index, source_index[index.PIN], mapping,
                            spec, spec_pin, extra, supplement_pin, returned, response_pin)
    require(storage._private_bytes(Path(spec_path), supplement.MAX_SPEC_BYTES) == raw
            and storage._private_bytes(Path(supplement_path), supplement.MAX_BYTES) == extra_raw
            and storage._private_bytes(Path(response_path), response.MAX_BYTES) == returned_raw,
            'Original retained incremental selection or clarification response changed')
    if include_sources:
        return result, question_drilldown, spec
    return result


def preview(*args, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private incremental clarification intake required')
    return _material(*args, extras=[target] if target is not None else [])


def retain(*args, target, expected, verify=False, confirmed=False):
    result = preview(*args, target=target, confirmed=confirmed)
    return source._saved(result, intake.PIN, target, expected, intake.MAX_BYTES, verify)


def _flags(p):
    reviewop._flags(p)
    p.add_argument('--declaration', type=Path, required=True)
    p.add_argument('--declaration-sha256', required=True)
    p.add_argument('--reason-index', type=Path, required=True)
    p.add_argument('--reason-index-sha256', required=True)
    p.add_argument('--question-review-sha256', required=True)
    p.add_argument('--question-drilldown-specification', type=Path, required=True)
    p.add_argument('--question-drilldown-specification-sha256', required=True)
    p.add_argument('--question-drilldown-sha256', required=True)
    p.add_argument('--packet-sha256', required=True)
    p.add_argument('--supplement-specification', type=Path, required=True)
    p.add_argument('--supplement-specification-sha256', required=True)
    p.add_argument('--supplement', type=Path, required=True)
    p.add_argument('--supplement-sha256', required=True)
    p.add_argument('--response', type=Path, required=True)
    p.add_argument('--response-sha256', required=True)


def _args(a):
    review_args = (reviewop._args(a), a.intake_sha256, a.declaration, a.declaration_sha256,
                   a.reason_index, a.reason_index_sha256)
    context = (review_args, a.question_review_sha256, a.question_drilldown_specification,
               a.question_drilldown_specification_sha256)
    args = (context, a.question_drilldown_sha256, a.packet_sha256,
            a.supplement_specification, a.supplement_specification_sha256,
            a.supplement, a.supplement_sha256, a.response, a.response_sha256)
    return args


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('preview', 'export', 'verify'):
        p = sub.add_parser(name, allow_abbrev=False)
        _flags(p)
        if name != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = _args(a)
        if a.operation == 'preview':
            result = preview(*args, confirmed=True)
        else:
            result = retain(*args, target=a.output, expected=a.expected_sha256,
                            verify=a.operation == 'verify', confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[intake.PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private incremental clarification intake refused; inspect exact human review and retained sources.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
