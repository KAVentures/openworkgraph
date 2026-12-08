"""Reusable exact local source session for human clarification review.

This private descriptor is a convenience binding of fixed path roles and
independently retained digests, not executable command text or a cache.
Every operation reproduces the original sources using the same custody
guard, including the session descriptor itself and all operation paths.
"""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_comparison_operator as compareop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_worksheet_operator as worksheetop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_review as review
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_comparison as compare
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_worksheet as worksheet
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-clarification-session.v1'
MAX_BYTES = 128 * 1024
PATHS = ('pilot_history_index', 'round_index', 'batch_specification', 'batch_root',
         'response_index', 'question_declaration', 'question_reason_index',
         'question_drilldown_specification', 'supplement_specification', 'supplement', 'clarification_response')
PINS = ('pilot_history_index_bytes_sha256', 'followup_sha256', 'round_index_bytes_sha256',
        'rounds_sha256', 'queue_sha256', 'batch_specification_bytes_sha256', 'batch_package_sha256',
        'response_index_bytes_sha256', 'batch_intake_sha256', 'question_declaration_bytes_sha256',
        'question_reason_index_bytes_sha256', 'question_review_sha256',
        'question_drilldown_specification_bytes_sha256', 'question_drilldown_sha256',
        'packet_sha256', 'supplement_specification_bytes_sha256', 'supplement_sha256',
        'clarification_response_sha256', 'clarification_intake_sha256')
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _validate(value, expected):
    matrix.exact(value, ('format', 'paths', 'pins'))
    require(value['format'] == SPEC and matrix.pin(expected) and digest(value) == expected
            and len(canonical(value)) <= MAX_BYTES, 'Independent exact local clarification session required')
    matrix.exact(value['paths'], PATHS)
    matrix.exact(value['pins'], PINS)
    paths = {key: reviewop._path(value['paths'][key]) for key in PATHS}
    pins = value['pins']
    require(all(matrix.pin(pins[key]) for key in PINS), 'Exact independent session source digests required')
    operator._separate(list(paths.values()))
    return paths, pins


def specification(args, intake_pin):
    (context, question_drilldown_pin, packet_pin, supplement_spec, supplement_spec_pin,
     extra_path, extra_pin, response_path, response_pin) = args
    review_args, review_pin, question_spec, question_spec_pin = context
    intake_args, batch_intake_pin, question_declaration, question_declaration_pin, question_index, question_index_pin = review_args
    batch_args, batch_root, batch_pin, response_index, response_index_pin = intake_args
    base, round_index, round_index_pin, rounds_pin, queue_pin, batch_spec, batch_spec_pin = batch_args
    history_index, history_index_pin, followup_pin = base
    paths = (history_index, round_index, batch_spec, batch_root, response_index, question_declaration,
             question_index, question_spec, supplement_spec, extra_path, response_path)
    pins = (history_index_pin, followup_pin, round_index_pin, rounds_pin, queue_pin, batch_spec_pin,
            batch_pin, response_index_pin, batch_intake_pin, question_declaration_pin, question_index_pin,
            review_pin, question_spec_pin, question_drilldown_pin, packet_pin, supplement_spec_pin,
            extra_pin, response_pin, intake_pin)
    value = {'format': SPEC, 'paths': dict(zip(PATHS, map(str, paths))), 'pins': dict(zip(PINS, pins))}
    _validate(value, digest(value))
    return value


def arguments(value, expected):
    paths, pins = _validate(value, expected)
    base = (paths['pilot_history_index'], pins['pilot_history_index_bytes_sha256'], pins['followup_sha256'])
    batch_args = (base, paths['round_index'], pins['round_index_bytes_sha256'], pins['rounds_sha256'],
                  pins['queue_sha256'], paths['batch_specification'], pins['batch_specification_bytes_sha256'])
    intake_args = (batch_args, paths['batch_root'], pins['batch_package_sha256'],
                   paths['response_index'], pins['response_index_bytes_sha256'])
    review_args = (intake_args, pins['batch_intake_sha256'], paths['question_declaration'],
                   pins['question_declaration_bytes_sha256'], paths['question_reason_index'],
                   pins['question_reason_index_bytes_sha256'])
    context = (review_args, pins['question_review_sha256'], paths['question_drilldown_specification'],
               pins['question_drilldown_specification_bytes_sha256'])
    args = (context, pins['question_drilldown_sha256'], pins['packet_sha256'],
            paths['supplement_specification'], pins['supplement_specification_bytes_sha256'],
            paths['supplement'], pins['supplement_sha256'], paths['clarification_response'],
            pins['clarification_response_sha256'])
    return args, pins['clarification_intake_sha256']


def _summary(value, expected, intake):
    return {'session_bytes_sha256': expected, 'clarification_intake_sha256': value['pins']['clarification_intake_sha256'],
            'original_packet_item_count': intake['original_packet_item_count'],
            'frozen_inventory_count': intake['frozen_inventory_count'], 'claim_count': intake['claim_count'],
            'citation_count': intake['citation_count'], 'private_path_role_count': len(PATHS),
            'source_binding_count': len(PINS), 'original_sources_reproduced': True,
            'source_truth_verified': False, 'original_gate_resolved': False, 'execution_authorized': False}


def init_preview(args, intake_pin, *, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private local clarification session required')
    value = specification(args, intake_pin)
    expected = digest(value)
    rebuilt_args, rebuilt_pin = arguments(value, expected)
    result = reviewop._context(rebuilt_args, rebuilt_pin, [target] if target is not None else [])
    return value, _summary(value, expected, result)


def init_retain(args, intake_pin, target, expected, *, verify=False, confirmed=False):
    value, receipt = init_preview(args, intake_pin, target=target, confirmed=confirmed)
    reviewop._save_value(value, target, expected, MAX_BYTES, verify)
    return receipt


def _load(path, expected):
    path = reviewop._path(str(path))
    raw, value = source._read_canonical(path, expected, MAX_BYTES)
    paths, _ = _validate(value, expected)
    operator._separate([path, *paths.values()])
    args, pin = arguments(value, expected)
    return path, raw, value, args, pin


def _repeat(path, raw):
    require(storage._private_bytes(path, MAX_BYTES) == raw,
            'Original retained local clarification session changed')


def inspect(path, expected, *, confirmed=False):
    require(confirmed is True, 'Explicit private local clarification session inspection required')
    path, raw, value, args, pin = _load(path, expected)
    result = reviewop._context(args, pin, [path])
    _repeat(path, raw)
    return _summary(value, expected, result)


def execute(path, expected, action, params=(), *, target=None, output_pin=None, verify=False, confirmed=False):
    """Call only fixed local review operations; no arbitrary commands or paths from proposals."""
    require(confirmed is True, 'Explicit private local clarification session operation required')
    path, raw, value, args, pin = _load(path, expected)
    common = {'extras': [path], 'confirmed': True}
    require((target is None) == (output_pin is None), 'Complete optional exact output identity required')
    require(not verify or target is not None, 'Verification requires an existing exact output')
    if target is not None:
        require(matrix.pin(output_pin), 'Independent exact local output digest required')
        operator._separate([path, Path(target)])
    base = (args, pin, *params)
    if action == 'template':
        if target is None:
            _, result = reviewop.template_preview(*base, **common)
        else:
            result = reviewop.template_retain(*base, target=target, expected=output_pin, verify=verify, **common)
    elif action == 'worklist':
        require(target is None, 'Private worklist is preview only')
        result = reviewop.worklist(*base, **common)
    elif action == 'amendment':
        if target is None:
            _, result = reviewop.amendment_preview(*base, **common)
        else:
            result = reviewop.amendment_retain(*base, target=target, expected=output_pin, verify=verify, **common)
    elif action == 'reason-index':
        if target is None:
            _, result = reviewop.reason_index_preview(*base, **common)
        else:
            result = reviewop.reason_index_retain(*base, target=target, expected=output_pin, verify=verify, **common)
    elif action == 'review':
        if target is None:
            result = reviewop.preview(*base, **common)
        else:
            result = reviewop.retain(*base, target=target, expected=output_pin, verify=verify, **common)
    elif action == 'worksheet':
        if target is None:
            result = worksheetop.preview(*base, **common)
        else:
            result = worksheetop.retain(*base, target=target, expected=output_pin, verify=verify, **common)
    elif action == 'comparison-index':
        if target is None:
            _, result = compareop.index_preview(*base, **common)
        else:
            result = compareop.index_retain(*base, target, output_pin, verify=verify, **common)
    elif action == 'comparison':
        if target is None:
            result = compareop.preview(*base, **common)
        else:
            result = compareop.retain(*base, target, output_pin, verify=verify, **common)
    else:
        raise ValueError('Unsupported local clarification session operation')
    _repeat(path, raw)
    return result


ACTION_PINS = {'template': 'declaration_bytes_sha256', 'worklist': 'declaration_bytes_sha256',
               'amendment': 'declaration_bytes_sha256', 'reason-index': 'reason_index_bytes_sha256',
               'review': review.PIN, 'worksheet': worksheet.PIN,
               'comparison-index': 'comparison_index_bytes_sha256', 'comparison': compare.PIN}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    names = ('init-preview', 'init-export', 'init-verify', 'inspect', 'worklist',
             *(action + '-' + stage for action in ACTION_PINS if action != 'worklist'
               for stage in ('preview', 'export', 'verify')))
    for name in names:
        p = sub.add_parser(name, allow_abbrev=False)
        if name.startswith('init-'):
            reviewop._flags(p)
        else:
            p.add_argument('--session', type=Path, required=True)
            p.add_argument('--session-sha256', required=True)
            p.add_argument('--confirm-local', action='store_true', required=True)
            p.add_argument('--show-private-json', action='store_true')
        if name.startswith('template-'):
            p.add_argument('--review-id', required=True)
            p.add_argument('--reviewer-label', required=True)
            p.add_argument('--declared-review-date', required=True)
        if name == 'worklist' or name.startswith(('amendment-', 'reason-index-', 'review-', 'worksheet-')):
            p.add_argument('--clarification-declaration', type=Path, required=True)
            p.add_argument('--clarification-declaration-sha256', required=True)
        if name.startswith('amendment-'):
            p.add_argument('--amendment', type=Path, required=True)
            p.add_argument('--amendment-sha256', required=True)
        if name.startswith(('amendment-', 'reason-index-')):
            p.add_argument('--reason', nargs=2, action='append', default=[],
                           metavar=('REASON_SHA256', 'PRIVATE_PATH'))
        if name.startswith('review-'):
            p.add_argument('--clarification-reason-index', type=Path, required=True)
            p.add_argument('--clarification-reason-index-sha256', required=True)
        if name.startswith('comparison-index-'):
            p.add_argument('--review', nargs=5, action='append', required=True,
                           metavar=('DECLARATION', 'DECLARATION_SHA256', 'REASON_INDEX',
                                    'REASON_INDEX_SHA256', 'REVIEW_SHA256'))
        elif name.startswith('comparison-'):
            p.add_argument('--comparison-index', type=Path, required=True)
            p.add_argument('--comparison-index-sha256', required=True)
        if name.endswith(('export', 'verify')):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        if a.operation.startswith('init-'):
            args = reviewop._args(a)
            field = 'session_bytes_sha256'
            if a.operation == 'init-preview':
                _, result = init_preview(*args, confirmed=True)
            else:
                result = init_retain(*args, a.output, a.expected_sha256,
                                     verify=a.operation == 'init-verify', confirmed=True)
        elif a.operation == 'inspect':
            field = 'session_bytes_sha256'
            result = inspect(a.session, a.session_sha256, confirmed=True)
        else:
            action = a.operation if a.operation == 'worklist' else a.operation.rsplit('-', 1)[0]
            field = ACTION_PINS[action]
            params = ()
            if action == 'template':
                params = (a.review_id, a.reviewer_label, a.declared_review_date)
            elif action in ('worklist', 'amendment', 'reason-index', 'review', 'worksheet'):
                params = (a.clarification_declaration, a.clarification_declaration_sha256)
                if action == 'worklist':
                    require(a.show_private_json, 'Explicit private JSON disclosure required for untrusted worklist')
                elif action == 'amendment':
                    params += (a.amendment, a.amendment_sha256, a.reason)
                elif action == 'reason-index':
                    params += (a.reason,)
                elif action == 'review':
                    params += (a.clarification_reason_index, a.clarification_reason_index_sha256)
            elif action == 'comparison-index':
                params = (a.review,)
            elif action == 'comparison':
                params = (a.comparison_index, a.comparison_index_sha256)
            result = execute(a.session, a.session_sha256, action, params,
                             target=getattr(a, 'output', None), output_pin=getattr(a, 'expected_sha256', None),
                             verify=a.operation.endswith('verify'), confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[field])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private clarification session refused; inspect exact local source bindings and operation.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
