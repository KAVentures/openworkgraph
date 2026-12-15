"""Reproduce human evidence requests and drill down to exact retained declarations.

No untrusted question text is interpreted as an instruction. Only explicit
human request_source_evidence dispositions may select original review items.
The result is a private inspection artifact, not new evidence from a source
system or authority to retrieve/distribute data.
"""
import argparse
from copy import deepcopy
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_question_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_source_drilldown_operator as drillop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_question_review as review
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_drilldown as drill
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_index as index
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-question-source-drilldown-spec.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-question-source-drilldown.v1'
PIN = 'advisory_customer_pilot_question_source_drilldown_sha256'
MAX_SPEC_BYTES = 32 * 1024
MAX_BYTES = 40 * 1024 * 1024
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _spec(value, expected, review_pin, intake_pin):
    matrix.exact(value, ('format', 'question_review_sha256', 'intake_sha256',
                        'selected_question_sha256s', 'max_drilldown_bytes'))
    require(value['format'] == SPEC and matrix.pin(expected) and digest(value) == expected
            and value['question_review_sha256'] == review_pin and value['intake_sha256'] == intake_pin
            and len(canonical(value)) <= MAX_SPEC_BYTES, 'Independent exact question drilldown specification required')
    require(matrix.pin(review_pin) and matrix.pin(intake_pin), 'Exact human review and intake identities required')
    ids = value['selected_question_sha256s']
    require(isinstance(ids, list) and 1 <= len(ids) <= drill.MAX_SELECTED
            and all(matrix.pin(pin) for pin in ids) and len(ids) == len(set(ids)),
            'Bounded distinct explicit question roster required')
    matrix.integer(value['max_drilldown_bytes'], drill.MIN_REPORT_BYTES, drill.MAX_BYTES)
    return value


def specification(review_pin, intake_pin, question_ids, maximum):
    value = {'format': SPEC, 'question_review_sha256': review_pin, 'intake_sha256': intake_pin,
             'selected_question_sha256s': list(question_ids), 'max_drilldown_bytes': maximum}
    return _spec(value, digest(value), review_pin, intake_pin)


def project(snapshots, original, original_pin, intake, intake_pin, reviewed, review_pin, spec, spec_pin):
    _spec(spec, spec_pin, review_pin, intake_pin)
    selected, links = drill.select_from_review(original, original_pin, intake, intake_pin, reviewed, review_pin,
                                               spec['selected_question_sha256s'])
    drill_spec = drill.specification(original, original_pin, selected, spec['max_drilldown_bytes'])
    result = drill.project(snapshots, original, original_pin, drill_spec, digest(drill_spec))
    references = index.project(result, result[drill.PIN])
    by_item = {row['item_id']: row['source_reference_sha256s'] for row in references['item_memberships']}
    question_rows = [{**link, 'source_reference_sha256s': deepcopy(by_item[link['item_id']]),
                      'question_answered': False, 'source_evidence_granted': False}
                     for link in links]
    value = {'format': FORMAT, 'specification_bytes_sha256': spec_pin,
             'question_review_sha256': review_pin, 'intake_sha256': intake_pin,
             'followup_sha256': original_pin, 'drilldown_sha256': result[drill.PIN],
             'source_index_sha256': references[index.PIN], 'frozen_inventory_count': original['item_count'],
             'selected_question_count': len(question_rows), 'selected_original_item_count': len(selected),
             'source_observation_count': result['source_observation_count'],
             'distinct_source_reference_count': references['distinct_source_reference_count'],
             'question_links': question_rows, 'drilldown': result, 'source_index': references,
             'proposal_text_included': False, 'reason_text_included': False,
             'original_source_system_bytes_read': False, 'source_truth_verified': False,
             'question_answered': False, 'original_declaration_modified': False, 'original_gate_resolved': False,
             'access_authorized': False, 'execution_authorized': False, 'deployment_approved': False,
             'external_distribution_authorized': False}
    value[PIN] = digest(value)
    require(len(canonical(value)) <= MAX_BYTES, 'Private question source drilldown exceeds total byte budget')
    return value


def _project_with_material(review_args, review_pin, spec, spec_pin, extras=(), *, include_batch=False):
    # review_args = (intake_args, intake_pin, declaration_path, declaration_pin,
    #                reason_index_path, reason_index_pin). The history index
    # already belongs to intake_args and must not be added as an alias.
    intake_args, intake_pin, *_ = review_args
    _spec(spec, spec_pin, review_pin, intake_pin)
    reviewed, intake, declared, reasons = reviewop._material(*review_args, extras=extras)
    require(reviewed[review.PIN] == review_pin, 'Original human question review preview changed')
    batch_args = intake_args[0]
    base = batch_args[0]
    history_path, history_pin, followup_pin = base
    # All extra paths are already checked against the original retained
    # package paths by reviewop; this direct drilldown never opens a new
    # path derived from untrusted question content.
    retained = drillop._read(history_path, history_pin, extras)
    original = followup.project(retained[-1])
    require(original[followup.PIN] == followup_pin, 'Original retained follow-up preview changed')
    value = project(retained[-1], original, followup_pin, intake, intake_pin,
                    reviewed, review_pin, spec, spec_pin)
    drillop._repeat(history_path, retained)
    # Reproduce original reason bytes, question response and selection after
    # source inspection. No cross-operation cache or atomic isolation claim.
    retained_review = (reviewed, intake, declared, reasons)
    if include_batch:
        repeated, batch_material = reviewop._material(*review_args, extras=extras, include_batch=True)
        require(repeated == retained_review, 'Original human question review changed during source drilldown')
        return value, retained_review, batch_material
    require(reviewop._material(*review_args, extras=extras) == retained_review,
            'Original human question review changed during source drilldown')
    return value, retained_review


def _project(review_args, review_pin, spec, spec_pin, extras=()):
    return _project_with_material(review_args, review_pin, spec, spec_pin, extras)[0]


def spec_preview(review_args, review_pin, question_ids, maximum, *, target=None, confirmed=False):
    require(confirmed is True, 'Explicit human question source selection required')
    spec = specification(review_pin, review_args[1], question_ids, maximum)
    pin = digest(spec)
    result = _project(review_args, review_pin, spec, pin, [target] if target is not None else [])
    return spec, {'specification_bytes_sha256': pin, 'question_drilldown_sha256': result[PIN],
                  'selected_question_count': result['selected_question_count'],
                  'selected_original_item_count': result['selected_original_item_count'],
                  'distinct_source_reference_count': result['distinct_source_reference_count'],
                  'question_answered': False, 'execution_authorized': False}


def spec_retain(review_args, review_pin, question_ids, maximum, target, expected, *, verify=False, confirmed=False):
    spec, receipt = spec_preview(review_args, review_pin, question_ids, maximum,
                                 target=target, confirmed=confirmed)
    require(matrix.pin(expected) and receipt['specification_bytes_sha256'] == expected,
            'Original question drilldown specification preview changed')
    raw = canonical(spec)
    if not verify:
        operator._save(Path(target), raw, MAX_SPEC_BYTES)
    require(storage._private_bytes(Path(target), MAX_SPEC_BYTES) == raw,
            'Retained question source selection differs')
    return receipt


def preview(review_args, review_pin, spec_path, spec_pin, *, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private question source drilldown required')
    raw, spec = source._read_canonical(spec_path, spec_pin, MAX_SPEC_BYTES)
    result = _project(review_args, review_pin, spec, spec_pin,
                      [spec_path, *([target] if target is not None else [])])
    require(storage._private_bytes(Path(spec_path), MAX_SPEC_BYTES) == raw,
            'Original question source selection changed')
    return result


def retain(review_args, review_pin, spec_path, spec_pin, target, expected, *, verify=False, confirmed=False):
    value = preview(review_args, review_pin, spec_path, spec_pin, target=target, confirmed=confirmed)
    return source._saved(value, PIN, target, expected, MAX_BYTES, verify)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('spec-preview', 'spec-export', 'spec-verify', 'preview', 'export', 'verify'):
        p = sub.add_parser(name, allow_abbrev=False)
        reviewop._flags(p)
        p.add_argument('--declaration', type=Path, required=True)
        p.add_argument('--declaration-sha256', required=True)
        p.add_argument('--reason-index', type=Path, required=True)
        p.add_argument('--reason-index-sha256', required=True)
        p.add_argument('--question-review-sha256', required=True)
        if name.startswith('spec-'):
            p.add_argument('--question-sha256', action='append', required=True)
            p.add_argument('--max-drilldown-bytes', type=int, required=True)
        else:
            p.add_argument('--specification', type=Path, required=True)
            p.add_argument('--specification-sha256', required=True)
        if name.endswith(('export', 'verify')):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        review_args = (reviewop._args(a), a.intake_sha256, a.declaration, a.declaration_sha256,
                       a.reason_index, a.reason_index_sha256)
        args = (review_args, a.question_review_sha256)
        if a.operation.startswith('spec-'):
            field = 'specification_bytes_sha256'
            args += (a.question_sha256, a.max_drilldown_bytes)
            if a.operation == 'spec-preview':
                _, result = spec_preview(*args, confirmed=True)
            else:
                result = spec_retain(*args, a.output, a.expected_sha256,
                                     verify=a.operation == 'spec-verify', confirmed=True)
        else:
            field = PIN
            args += (a.specification, a.specification_sha256)
            if a.operation == 'preview':
                result = preview(*args, confirmed=True)
            else:
                result = retain(*args, a.output, a.expected_sha256,
                                verify=a.operation == 'verify', confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[field])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private question source drilldown refused; inspect exact human review and retained pilot sources.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
