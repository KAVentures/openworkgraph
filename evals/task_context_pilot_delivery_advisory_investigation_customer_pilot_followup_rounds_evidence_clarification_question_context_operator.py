"""Inspect original human request text and reasons locally using a private session.

Only the original question-review and source-drilldown inputs are opened
for this operation, not the later supplemental clarification response.
All session top-level path roles and actual source paths remain protected.
The receipt cannot claim later clarification intake verification.
"""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_session_operator as session
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_question_drilldown_operator as questionop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_question_context as context
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


@replay.unchanged_sources
def _material(path, pin, extras=()):
    path, session_raw, descriptor, args, intake_pin = session._load(path, pin)
    question_args, question_pin, packet_pin, supplement_spec, supplement_spec_pin, supplement_path, supplement_pin, response_path, response_pin = args
    review_args, review_pin, question_spec, question_spec_pin = question_args
    raw, spec = source._read_canonical(question_spec, question_spec_pin, questionop.MAX_SPEC_BYTES)
    # Later input paths are protected, but their contents are deliberately
    # not inspected or asserted as verified by this original-question view.
    protected = [path, question_spec, supplement_spec, supplement_path, response_path, *extras]
    requested, material = questionop._project_with_material(review_args, review_pin, spec, question_spec_pin, protected)
    require(requested[questionop.PIN] == question_pin
            and storage._private_bytes(Path(question_spec), questionop.MAX_SPEC_BYTES) == raw,
            'Original retained human evidence-request source selection changed')
    session._repeat(path, session_raw)
    return requested, question_pin, material


def inventory(path, pin, *, confirmed=False):
    require(confirmed is True, 'Explicit private original question context inspection required')
    return context.inventory(*_material(path, pin))


def spec_preview(path, pin, ids, question_mode, reason_mode, maximum, *, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private original question and reason selection required')
    args = _material(path, pin, [target] if target is not None else [])
    spec = context.specification(*args, ids, question_mode, reason_mode, maximum)
    expected = digest(spec)
    result = context.project(*args, spec, expected)
    return spec, {'specification_bytes_sha256': expected, 'question_context_sha256': result[context.PIN],
                  'included_question_count': result['included_question_count'],
                  'included_distinct_reason_count': result['included_distinct_reason_count'],
                  'question_text_included': result['question_text_included'],
                  'reason_text_included': result['reason_text_included'],
                  'later_clarification_intake_reproduced': False, 'execution_authorized': False,
                  'external_distribution_authorized': False}


def spec_retain(*args, target, expected, verify=False, confirmed=False):
    spec, receipt = spec_preview(*args, target=target, confirmed=confirmed)
    reviewop._save_value(spec, target, expected, context.MAX_SPEC_BYTES, verify)
    return receipt


def preview(path, pin, spec_path, spec_pin, *, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private original question context required')
    raw, spec = source._read_canonical(spec_path, spec_pin, context.MAX_SPEC_BYTES)
    material = _material(path, pin, [spec_path, *([target] if target is not None else [])])
    result = context.project(*material, spec, spec_pin)
    require(storage._private_bytes(Path(spec_path), context.MAX_SPEC_BYTES) == raw,
            'Original retained private question selection changed')
    return result


def retain(*args, target, expected, verify=False, confirmed=False):
    result = preview(*args, target=target, confirmed=confirmed)
    return source._saved(result, context.PIN, target, expected, context.MAX_BYTES, verify)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('inventory', 'spec-preview', 'spec-export', 'spec-verify', 'preview', 'export', 'verify'):
        p = sub.add_parser(name, allow_abbrev=False)
        p.add_argument('--session', type=Path, required=True)
        p.add_argument('--session-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if name.startswith('spec-'):
            p.add_argument('--question-sha256', action='append', required=True)
            p.add_argument('--question-text-mode', choices=context.QUESTION_MODES, required=True)
            p.add_argument('--reason-text-mode', choices=context.REASON_MODES, required=True)
            p.add_argument('--max-context-bytes', type=int, required=True)
        elif name != 'inventory':
            p.add_argument('--specification', type=Path, required=True)
            p.add_argument('--specification-sha256', required=True)
        if name.endswith(('export', 'verify')):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (a.session, a.session_sha256)
        if a.operation == 'inventory':
            require(a.show_private_json, 'Explicit private question context roster disclosure required')
            result = inventory(*args, confirmed=True)
            field = 'question_drilldown_sha256'
        elif a.operation.startswith('spec-'):
            field = 'specification_bytes_sha256'
            args += (a.question_sha256, a.question_text_mode, a.reason_text_mode, a.max_context_bytes)
            if a.operation == 'spec-preview':
                _, result = spec_preview(*args, confirmed=True)
            else:
                result = spec_retain(*args, target=a.output, expected=a.expected_sha256,
                                     verify=a.operation == 'spec-verify', confirmed=True)
        else:
            field = context.PIN
            args += (a.specification, a.specification_sha256)
            if a.operation == 'preview':
                result = preview(*args, confirmed=True)
            else:
                result = retain(*args, target=a.output, expected=a.expected_sha256,
                                verify=a.operation == 'verify', confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[field])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private original question context refused; inspect exact source and disclosure bindings.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
