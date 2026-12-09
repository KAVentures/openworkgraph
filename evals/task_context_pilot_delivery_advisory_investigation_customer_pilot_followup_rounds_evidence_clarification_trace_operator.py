"""Source-reproduced local request trace using an exact clarification session.

Candidate associations are exact same-item citation overlap only, never
semantic suggestions. Explicit associations retain a human's chosen state.
No question is closed or original review changed by these operations.
"""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_question_drilldown_operator as questionop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_supplement_intake_operator as intakeop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_session_operator as session
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_review as review
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_trace as trace
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _context(session_path, session_pin, declaration_path, declaration_pin, reason_index_path, reason_index_pin,
             review_pin, extras=()):
    path, raw, descriptor, args, intake_pin = session._load(session_path, session_pin)
    declaration_raw, declared = source._read_canonical(declaration_path, declaration_pin, review.MAX_BYTES)
    index_raw, index = source._read_canonical(reason_index_path, reason_index_pin, reviewop.INDEX_LIMIT)
    notes = reviewop._index(index, reason_index_pin, declaration_pin, review.reasons_required(declared))
    protected = [path, declaration_path, reason_index_path, *notes.values(), *extras]
    value, requested, selection = intakeop._material(*args, extras=protected, include_sources=True)
    review._intake(value, intake_pin)
    reasons = reviewop._read_reasons(notes)
    report = review.project(value, intake_pin, declared, declaration_pin, reasons)
    require(report[review.PIN] == review_pin, 'Original retained human clarification review changed')
    require(storage._private_bytes(Path(declaration_path), review.MAX_BYTES) == declaration_raw
            and storage._private_bytes(Path(reason_index_path), reviewop.INDEX_LIMIT) == index_raw
            and reviewop._read_reasons(notes) == reasons, 'Original retained clarification trace source changed')
    session._repeat(path, raw)
    return (value, intake_pin, requested, requested[questionop.PIN], selection,
            digest(selection), declared, declaration_pin, reasons)


def candidates(*args, confirmed=False):
    require(confirmed is True, 'Explicit private exact-overlap candidate inspection required')
    result = trace.candidates(*_context(*args))
    return result


def _association_rows(rows):
    return [{'question_sha256': question, 'question_link_row_sha256': question_row,
             'claim_sha256': claim, 'reviewed_claim_row_sha256': claim_row,
             'declared_association_state': state}
            for question, question_row, claim, claim_row, state in rows]


def spec_preview(args, associations, *, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private clarification association authoring required')
    context = _context(*args, extras=[target] if target is not None else [])
    spec = trace.specification(*context, associations)
    pin = digest(spec)
    result = trace.project(*context, spec, pin)
    return spec, {'specification_bytes_sha256': pin, 'trace_sha256': result[trace.PIN],
                  'selected_question_count': result['selected_question_count'],
                  'explicit_association_count': result['explicit_association_count'],
                  'questions_without_explicit_association_count': result['questions_without_explicit_association_count'],
                  'question_answered': False, 'execution_authorized': False}


def spec_retain(args, associations, target, expected, *, verify=False, confirmed=False):
    spec, receipt = spec_preview(args, associations, target=target, confirmed=confirmed)
    reviewop._save_value(spec, target, expected, trace.MAX_SPEC_BYTES, verify)
    return receipt


def preview(args, spec_path, spec_pin, *, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private clarification request trace required')
    raw, spec = source._read_canonical(spec_path, spec_pin, trace.MAX_SPEC_BYTES)
    context = _context(*args, extras=[spec_path, *([target] if target is not None else [])])
    result = trace.project(*context, spec, spec_pin)
    require(storage._private_bytes(Path(spec_path), trace.MAX_SPEC_BYTES) == raw,
            'Original retained clarification association specification changed')
    return result


def retain(args, spec_path, spec_pin, target, expected, *, verify=False, confirmed=False):
    result = preview(args, spec_path, spec_pin, target=target, confirmed=confirmed)
    return source._saved(result, trace.PIN, target, expected, trace.MAX_BYTES, verify)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('candidates', 'spec-preview', 'spec-export', 'spec-verify', 'preview', 'export', 'verify'):
        p = sub.add_parser(name, allow_abbrev=False)
        p.add_argument('--session', type=Path, required=True)
        p.add_argument('--session-sha256', required=True)
        p.add_argument('--clarification-declaration', type=Path, required=True)
        p.add_argument('--clarification-declaration-sha256', required=True)
        p.add_argument('--clarification-reason-index', type=Path, required=True)
        p.add_argument('--clarification-reason-index-sha256', required=True)
        p.add_argument('--clarification-review-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if name.startswith('spec-'):
            p.add_argument('--association', nargs=5, action='append', default=[],
                           metavar=('QUESTION', 'QUESTION_ROW', 'CLAIM', 'REVIEWED_CLAIM_ROW', 'STATE'))
        elif name != 'candidates':
            p.add_argument('--specification', type=Path, required=True)
            p.add_argument('--specification-sha256', required=True)
        if name.endswith(('export', 'verify')):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (a.session, a.session_sha256, a.clarification_declaration, a.clarification_declaration_sha256,
                a.clarification_reason_index, a.clarification_reason_index_sha256, a.clarification_review_sha256)
        if a.operation == 'candidates':
            require(a.show_private_json, 'Explicit private candidate JSON disclosure required')
            result = candidates(*args, confirmed=True)
            field = 'clarification_review_sha256'
        elif a.operation.startswith('spec-'):
            field = 'specification_bytes_sha256'
            associations = _association_rows(a.association)
            if a.operation == 'spec-preview':
                _, result = spec_preview(args, associations, confirmed=True)
            else:
                result = spec_retain(args, associations, a.output, a.expected_sha256,
                                     verify=a.operation == 'spec-verify', confirmed=True)
        else:
            field = trace.PIN
            params = (args, a.specification, a.specification_sha256)
            if a.operation == 'preview':
                result = preview(*params, confirmed=True)
            else:
                result = retain(*params, a.output, a.expected_sha256,
                                verify=a.operation == 'verify', confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[field])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private clarification request trace refused; inspect exact session and human association sources.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
