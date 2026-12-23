"""Retain explicit private human follow-up requests for exact review differences.

The queue contains only rows the human previously marked as needing a
source check or clarification. A separate bounded selection and human
authored question are required. No source binding, command, credential,
provider invocation, or permission to collect a source is inferred.
"""
from pathlib import Path
from collections import Counter

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_operator as review
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_operator as comparison
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

PREFIX = review.PREFIX + '-followup'
QUEUE = PREFIX + '-queue.v1'
QUEUE_PIN = 'branch_followup_queue_sha256'
SCOPE = PREFIX + '-scope.v1'
SCOPE_PIN = 'branch_followup_scope_sha256'
REQUESTS = PREFIX + '-requests.v1'
PLAN = PREFIX + '-plan.v1'
PLAN_PIN = 'branch_followup_plan_sha256'
RETURN = PREFIX + '-return.v1'
SUMMARY = PREFIX + '-return-summary.v1'
SUMMARY_PIN = 'branch_followup_return_summary_sha256'
PAGE = PREFIX + '-page.v1'
PAGE_PIN = 'branch_followup_page_sha256'
MAX_SELECTED = 64
MAX_TEXT = 1000
MAX_BYTES = 2 * 1024 * 1024
ELIGIBLE = ('needs_independent_source_check', 'needs_separate_human_clarification')
RETURN_STATES = ('not_collected', 'material_supplied_unverified', 'unavailable', 'withdrawn')
FALSE_FIELDS = (*review.FALSE_FIELDS, 'followup_request_is_collection_permission',
                'source_material_inspected', 'source_material_authenticity_verified',
                'human_question_answered', 'return_statement_verified',
                'profile_modified', 'automatic_followup_sent')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _seal(value, key):
    value[key] = digest(value)
    require(len(canonical(value)) <= MAX_BYTES, 'Private follow-up exceeds byte budget')
    return value


def _check(value, expected, key, format_name):
    body = dict(value)
    actual = body.pop(key, None)
    require(matrix.pin(expected) and actual == expected and digest(body) == expected
            and body.get('format') == format_name
            and all(body.get(field) is False for field in FALSE_FIELDS)
            and len(canonical(value)) <= MAX_BYTES,
            'Exact nonauthorizing private follow-up object required')
    return value


def queue(result, expected):
    review._check(result, expected, review.RESULT_PIN, review.RESULT)
    rows = []
    for row in result['reviewed_rows']:
        state = row['state']
        if state not in ELIGIBLE:
            continue
        rows.append({
            'reference': row['reference'],
            'comparison_row_sha256': row['comparison_row_sha256'],
            'reviewed_row_sha256': digest(row),
            'kind': row['kind'],
            'prior_disposition': state,
            'request_ordinal': len(rows) + 1,
            'source_binding_selected': False,
        })
    counts = Counter(row['prior_disposition'] for row in rows)
    return _seal({
        'format': QUEUE, 'branch_review_result_sha256': expected,
        'branch_comparison_sha256': result['branch_comparison_sha256'],
        'original_difference_row_count': result['original_difference_row_count'],
        'review_selected_row_count': result['selected_difference_row_count'],
        'review_omitted_row_count': result['omitted_difference_row_count'],
        'review_explicitly_unreviewed_count': result['explicitly_unreviewed_count'],
        'eligible_followup_count': len(rows),
        'eligible_disposition_counts': {state: counts[state] for state in ELIGIBLE},
        'rows': rows,
        'eligibility_is_descriptive_not_a_collection_instruction': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }, QUEUE_PIN)


def scope(value, expected, references):
    _check(value, expected, QUEUE_PIN, QUEUE)
    require(isinstance(references, (list, tuple)) and 1 <= len(references) <= MAX_SELECTED,
            'Explicit bounded follow-up selection required')
    available = {row['reference']: row for row in value['rows']}
    require(all(type(ref) is str and ref in available for ref in references)
            and list(references) == sorted(set(references)),
            'Distinct explicit eligible follow-up references in retained order required')
    rows = [available[ref] for ref in references]
    return _seal({
        'format': SCOPE, 'branch_followup_queue_sha256': expected,
        'branch_review_result_sha256': value['branch_review_result_sha256'],
        'branch_comparison_sha256': value['branch_comparison_sha256'],
        'original_difference_row_count': value['original_difference_row_count'],
        'review_selected_row_count': value['review_selected_row_count'],
        'review_omitted_row_count': value['review_omitted_row_count'],
        'eligible_followup_count': value['eligible_followup_count'],
        'selected_followup_count': len(rows),
        'omitted_eligible_followup_count': value['eligible_followup_count'] - len(rows),
        'selected_references': list(references),
        'rows': rows,
        **dict.fromkeys(FALSE_FIELDS, False),
    }, SCOPE_PIN)


def _text(value):
    require(type(value) is str and 0 < len(value) <= MAX_TEXT
            and value == value.strip() and all(char.isprintable() for char in value),
            'Bounded nonempty private single-line human text required')
    return value


def requests_value(scope_value, scope_pin, entries):
    _check(scope_value, scope_pin, SCOPE_PIN, SCOPE)
    rows = scope_value['rows']
    require(isinstance(entries, (tuple, list)) and len(entries) == len(rows),
            'Explicit human question and evidence need required per selected row')
    requests = []
    for row, entry in zip(rows, entries):
        require(isinstance(entry, (tuple, list)) and len(entry) == 4,
                'Reference, reviewed row digest, question and requested evidence description required')
        ref, pin, question, evidence = entry
        require(ref == row['reference'] and pin == row['reviewed_row_sha256'],
                'Exact selected reviewed occurrence required')
        requests.append({
            'reference': ref,
            'reviewed_row_sha256': pin,
            'private_human_question': _text(question),
            'private_requested_evidence_description': _text(evidence),
        })
    result = {'format': REQUESTS, 'branch_followup_scope_sha256': scope_pin, 'requests': requests}
    require(len(canonical(result)) <= MAX_BYTES, 'Private follow-up requests exceed byte budget')
    return result


def _requests(scope_value, scope_pin, value, expected):
    require(matrix.pin(expected) and digest(value) == expected,
            'Independent private request file digest required')
    matrix.exact(value, ('format', 'branch_followup_scope_sha256', 'requests'))
    require(value['format'] == REQUESTS and value['branch_followup_scope_sha256'] == scope_pin
            and isinstance(value['requests'], list), 'Exact scope-bound human requests required')
    records = []
    for row in value['requests']:
        matrix.exact(row, ('reference', 'reviewed_row_sha256', 'private_human_question',
                           'private_requested_evidence_description'))
        records.append((row['reference'], row['reviewed_row_sha256'], row['private_human_question'],
                        row['private_requested_evidence_description']))
    require(requests_value(scope_value, scope_pin, records) == value,
            'Exact ordered selected request population required')
    return value


def plan(queue_value, queue_pin, scope_value, scope_pin, requests, requests_pin):
    _check(queue_value, queue_pin, QUEUE_PIN, QUEUE)
    _check(scope_value, scope_pin, SCOPE_PIN, SCOPE)
    require(scope(queue_value, queue_pin, scope_value['selected_references']) == scope_value,
            'Exact follow-up scope must reproduce from original queue')
    _requests(scope_value, scope_pin, requests, requests_pin)
    rows = [{
        'reference': row['reference'],
        'reviewed_row_sha256': row['reviewed_row_sha256'],
        'comparison_row_sha256': row['comparison_row_sha256'],
        'prior_disposition': row['prior_disposition'],
        'request_row_sha256': digest(request),
        'human_question_recorded': True,
        'requested_evidence_description_recorded': True,
        'collection_permission_granted': False,
    } for row, request in zip(scope_value['rows'], requests['requests'])]
    return _seal({
        'format': PLAN,
        'branch_review_result_sha256': queue_value['branch_review_result_sha256'],
        'branch_comparison_sha256': queue_value['branch_comparison_sha256'],
        'branch_followup_queue_sha256': queue_pin,
        'branch_followup_scope_sha256': scope_pin,
        'private_requests_bytes_sha256': requests_pin,
        'original_difference_row_count': queue_value['original_difference_row_count'],
        'review_selected_row_count': queue_value['review_selected_row_count'],
        'review_omitted_row_count': queue_value['review_omitted_row_count'],
        'eligible_followup_count': queue_value['eligible_followup_count'],
        'selected_followup_count': len(rows),
        'omitted_eligible_followup_count': queue_value['eligible_followup_count'] - len(rows),
        'rows': rows,
        'private_human_questions_disclosed': False,
        'separate_source_authorization_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }, PLAN_PIN)


def returns_value(plan_value, plan_pin, entries):
    _check(plan_value, plan_pin, PLAN_PIN, PLAN)
    rows = plan_value['rows']
    require(isinstance(entries, (tuple, list)) and len(entries) == len(rows),
            'Each selected human follow-up requires one explicit return statement')
    result = []
    for row, entry in zip(rows, entries):
        require(isinstance(entry, (tuple, list)) and len(entry) == 4,
                'Reference, exact request digest, return state and private note required')
        ref, pin, state, note = entry
        require(ref == row['reference'] and pin == row['request_row_sha256']
                and type(state) is str and state in RETURN_STATES,
                'Exact selected request and allowed descriptive return state required')
        if state == 'not_collected':
            require(note is None, 'Not-collected return must not contain a note')
        else:
            _text(note)
        result.append({'reference': ref, 'request_row_sha256': pin,
                       'state': state, 'private_human_note': note})
    value = {'format': RETURN, 'branch_followup_plan_sha256': plan_pin, 'returns': result}
    require(len(canonical(value)) <= MAX_BYTES, 'Private return statements exceed byte budget')
    return value


def return_summary(plan_value, plan_pin, returns, returns_pin):
    _check(plan_value, plan_pin, PLAN_PIN, PLAN)
    require(matrix.pin(returns_pin) and digest(returns) == returns_pin,
            'Independent private return statement digest required')
    matrix.exact(returns, ('format', 'branch_followup_plan_sha256', 'returns'))
    require(returns['format'] == RETURN and returns['branch_followup_plan_sha256'] == plan_pin
            and isinstance(returns['returns'], list), 'Exact plan-bound human return statements required')
    entries = []
    for row in returns['returns']:
        matrix.exact(row, ('reference', 'request_row_sha256', 'state', 'private_human_note'))
        entries.append((row['reference'], row['request_row_sha256'], row['state'], row['private_human_note']))
    require(returns_value(plan_value, plan_pin, entries) == returns,
            'Exact ordered follow-up return statements required')
    states = Counter(row['state'] for row in returns['returns'])
    rows = [{
        'reference': row['reference'], 'request_row_sha256': row['request_row_sha256'],
        'prior_disposition': planned['prior_disposition'], 'return_state': row['state'],
        'private_note_recorded': row['private_human_note'] is not None,
        'statement_independently_verified': False,
    } for planned, row in zip(plan_value['rows'], returns['returns'])]
    return _seal({
        'format': SUMMARY, 'branch_followup_plan_sha256': plan_pin,
        'branch_review_result_sha256': plan_value['branch_review_result_sha256'],
        'branch_comparison_sha256': plan_value['branch_comparison_sha256'],
        'private_return_bytes_sha256': returns_pin,
        'original_difference_row_count': plan_value['original_difference_row_count'],
        'review_selected_row_count': plan_value['review_selected_row_count'],
        'review_omitted_row_count': plan_value['review_omitted_row_count'],
        'eligible_followup_count': plan_value['eligible_followup_count'],
        'selected_followup_count': len(rows),
        'omitted_eligible_followup_count': plan_value['omitted_eligible_followup_count'],
        'return_state_counts': {state: states[state] for state in RETURN_STATES},
        'rows': rows,
        'private_return_notes_disclosed': False,
        'material_supplied_is_unverified_human_statement': True,
        'not_collected_is_not_omitted_or_withdrawn': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }, SUMMARY_PIN)


def page(value, expected, family, offset, limit):
    formats = {'queue': (QUEUE_PIN, QUEUE), 'scope': (SCOPE_PIN, SCOPE),
               'plan': (PLAN_PIN, PLAN), 'return': (SUMMARY_PIN, SUMMARY)}
    require(family in formats, 'Explicit private follow-up family required')
    key, fmt = formats[family]
    _check(value, expected, key, fmt)
    rows = value['rows']
    require(isinstance(rows, list) and len(rows) <= review.MAX_SELECTED,
            'Exact bounded follow-up roster required')
    matrix.integer(offset, 0, len(rows))
    matrix.integer(limit, 1, 100)
    end = min(offset + limit, len(rows))
    return _seal({
        'format': PAGE, 'followup_family': family, 'followup_sha256': expected,
        'branch_review_result_sha256': value['branch_review_result_sha256'],
        'offset': offset, 'limit': limit, 'original_row_count': len(rows),
        'returned_row_count': end - offset, 'remaining_row_count': len(rows) - end,
        'next_offset': end if end < len(rows) else None,
        'original_difference_row_count': value['original_difference_row_count'],
        'eligible_followup_count': value['eligible_followup_count'],
        'rows': rows[offset:end],
        **dict.fromkeys(FALSE_FIELDS, False),
    }, PAGE_PIN)


def _read(path, pin):
    return reviewop._read(review._path(path), pin, MAX_BYTES)


def _original(args, retained_result, result_pin, extras):
    require(isinstance(args, (list, tuple)) and len(args) == 7
            and matrix.pin(result_pin), 'Complete original review bindings required')
    tree_args, comparison_path, comparison_pin, scope_path, scope_pin, choices_path, choices_pin = args
    scope_path, choices_path, retained_result = map(review._path, (scope_path, choices_path, retained_result))
    scope_raw, retained_scope = review._read(scope_path, scope_pin)
    choices_raw, choices = review._read(choices_path, choices_pin)
    exact = review._base(tree_args, comparison_path, comparison_pin,
                         [scope_path, choices_path, retained_result, *extras])
    roster = review.roster(exact, comparison_pin)
    result = review.result(roster, roster[review.ROSTER_PIN], retained_scope,
                           retained_scope[review.SCOPE_PIN], choices, choices_pin)
    require(result[review.RESULT_PIN] == result_pin, 'Original exact review result changed')
    reviewop._repeat(retained_result, canonical(result), review.MAX_BYTES)
    reviewop._repeat(scope_path, scope_raw, review.MAX_BYTES)
    reviewop._repeat(choices_path, choices_raw, review.MAX_BYTES)
    reviewop._repeat(review._path(comparison_path), canonical(exact), comparison.MAX_BYTES)
    return result


def queue_preview(args, retained_result, result_pin, *, confirmed=False, target=None):
    require(confirmed is True, 'Explicit private local follow-up confirmation required')
    exact = _original(args, retained_result, result_pin, [target] if target is not None else [])
    return queue(exact, result_pin)


def scope_preview(args, retained_result, result_pin, references, *, confirmed=False, target=None):
    value = queue_preview(args, retained_result, result_pin, confirmed=confirmed, target=target)
    return scope(value, value[QUEUE_PIN], references)


def _plan_material(args, retained_result, result_pin, scope_path, scope_pin,
                   requests_path, requests_pin, extras):
    scope_path, requests_path = map(review._path, (scope_path, requests_path))
    raw_scope, retained_scope = _read(scope_path, scope_pin)
    raw_requests, retained_requests = _read(requests_path, requests_pin)
    result = _original(args, retained_result, result_pin, [scope_path, requests_path, *extras])
    value = queue(result, result_pin)
    exact = scope(value, value[QUEUE_PIN], retained_scope['selected_references'])
    require(exact == retained_scope, 'Original exact follow-up scope changed')
    planned = plan(value, value[QUEUE_PIN], exact, exact[SCOPE_PIN], retained_requests, requests_pin)
    reviewop._repeat(scope_path, raw_scope, MAX_BYTES)
    reviewop._repeat(requests_path, raw_requests, MAX_BYTES)
    return planned


def plan_preview(*args, confirmed=False, target=None):
    require(confirmed is True, 'Explicit private local follow-up confirmation required')
    return _plan_material(*args, extras=[target] if target is not None else [])


def return_preview(plan_args, plan_path, plan_pin, returns_path, returns_pin, *,
                   confirmed=False, target=None, extras=()):
    require(confirmed is True and matrix.pin(plan_pin),
            'Explicit private local return and independent plan digest required')
    plan_path, returns_path = map(review._path, (plan_path, returns_path))
    raw_returns, retained_returns = _read(returns_path, returns_pin)
    extras = [plan_path, returns_path, *extras] + ([target] if target is not None else [])
    planned = _plan_material(*plan_args, extras=extras)
    require(planned[PLAN_PIN] == plan_pin, 'Original exact retained plan changed')
    reviewop._repeat(plan_path, canonical(planned), MAX_BYTES)
    result = return_summary(planned, plan_pin, retained_returns, returns_pin)
    reviewop._repeat(returns_path, raw_returns, MAX_BYTES)
    reviewop._repeat(plan_path, canonical(planned), MAX_BYTES)
    return result


def retain(function, args, key, *, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private follow-up preview pin required')
    target = review._path(target)
    result = function(*args, confirmed=True, target=target)
    require(result[key] == expected, 'Original exact private follow-up preview changed')
    raw = canonical(result)
    if not verify:
        operator._save(target, raw, MAX_BYTES)
    reviewop._repeat(target, raw, MAX_BYTES)
    return result


def _flags(p):
    review._flags(p)
    p.add_argument('--review-scope', type=Path, required=True)
    p.add_argument('--review-scope-bytes-sha256', required=True)
    p.add_argument('--review-choices', type=Path, required=True)
    p.add_argument('--review-choices-sha256', required=True)
    p.add_argument('--retained-review-result', type=Path, required=True)
    p.add_argument('--review-result-sha256', required=True)


def _arguments(a, family):
    common = ((*review._arguments(a, 'roster'), a.review_scope, a.review_scope_bytes_sha256,
               a.review_choices, a.review_choices_sha256), a.retained_review_result, a.review_result_sha256)
    if family == 'scope':
        return (*common, a.difference)
    if family in ('plan', 'return'):
        plan_args = (*common, a.followup_scope, a.followup_scope_bytes_sha256,
                     a.followup_requests, a.followup_requests_sha256)
        if family == 'return':
            return (plan_args, a.retained_followup_plan, a.followup_plan_sha256,
                    a.followup_returns, a.followup_returns_sha256)
        return plan_args
    return common


def main(argv=None):
    parser = profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=profile._Parser)
    functions = {'queue': (queue_preview, QUEUE_PIN), 'scope': (scope_preview, SCOPE_PIN),
                 'plan': (plan_preview, PLAN_PIN), 'return': (return_preview, SUMMARY_PIN)}
    for family in functions:
        for operation in ('preview', 'export', 'verify', 'page'):
            p = sub.add_parser(family + '-' + operation, allow_abbrev=False)
            _flags(p)
            if family == 'scope':
                p.add_argument('--difference', action='append', required=True)
            if family in ('plan', 'return'):
                p.add_argument('--followup-scope', type=Path, required=True)
                p.add_argument('--followup-scope-bytes-sha256', required=True)
                p.add_argument('--followup-requests', type=Path, required=True)
                p.add_argument('--followup-requests-sha256', required=True)
            if family == 'return':
                p.add_argument('--retained-followup-plan', type=Path, required=True)
                p.add_argument('--followup-plan-sha256', required=True)
                p.add_argument('--followup-returns', type=Path, required=True)
                p.add_argument('--followup-returns-sha256', required=True)
            if operation in ('export', 'verify'):
                p.add_argument('--output', type=Path, required=True)
                p.add_argument('--expected-sha256', required=True)
            if operation == 'page':
                p.add_argument('--followup-sha256', required=True)
                p.add_argument('--offset', type=int, default=0)
                p.add_argument('--limit', type=int, default=20)
    a = parser.parse_args(argv)
    family, operation = a.operation.split('-')
    function, key = functions[family]
    try:
        args = _arguments(a, family)
        if operation in ('export', 'verify'):
            value = retain(function, args, key, target=a.output, expected=a.expected_sha256,
                           verify=operation == 'verify', confirmed=True)
        else:
            value = function(*args, confirmed=True)
        if operation == 'page':
            require(a.show_private_json, 'Explicit private follow-up page disclosure required')
            value = page(value, a.followup_sha256, family, a.offset, a.limit)
            key = PAGE_PIN
        print(canonical(value).decode('ascii') if a.show_private_json else value[key])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private follow-up refused; inspect exact original review and retained inputs.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
