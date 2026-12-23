"""Record explicit human dispositions of untrusted returned analysis claims.

This is not a semantic adjudicator. A human disposition does not establish
source truth, evidence sufficiency, independent reviewer identity, approval
or execution authority. The original model output and exact candidate
chain are replayed; private reasons are retained only in the choices input.
"""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_analysis_return_operator as returned
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_analysis_handoff_operator as handoff
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_operator as review
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

PREFIX = handoff.PREFIX + '-human-review'
ROSTER = PREFIX + '-roster.v1'
ROSTER_PIN = 'branch_analysis_claim_roster_sha256'
CHOICES = PREFIX + '-choices.v1'
FORMAT = PREFIX + '-summary.v1'
PIN = 'branch_analysis_human_review_sha256'
PAGE = PREFIX + '-page.v1'
PAGE_PIN = 'branch_analysis_human_review_page_sha256'
STATES = ('unreviewed', 'declined', 'requires_independent_verification',
          'candidate_for_separate_human_evaluation')
MAX_CHOICES_BYTES = 128 * 1024
MAX_BYTES = 256 * 1024
MAX_REASON_BYTES = 2000
FALSE_FIELDS = (*returned.FALSE_FIELDS, 'reviewer_identity_authenticated',
                'semantic_adjudication_performed', 'disposition_is_approval',
                'candidate_is_authorized_action', 'independent_verification_completed',
                'review_is_workflow_completion', 'source_profiles_modified',
                'human_reason_truth_verified')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _seal(value, key):
    value[key] = digest(value)
    require(len(canonical(value)) <= MAX_BYTES, 'Private analysis review exceeds byte budget')
    return value


def _check(value, expected, key, format_name):
    require(type(value) is dict and matrix.pin(expected),
            'Exact private analysis review object and independently retained digest required')
    body = dict(value)
    actual = body.pop(key, None)
    require(actual == expected and digest(body) == expected
            and body.get('format') == format_name
            and all(body.get(field) is False for field in FALSE_FIELDS)
            and len(canonical(value)) <= MAX_BYTES,
            'Exact nonauthorizing private analysis review object required')
    return value


def _normalized(receipt, receipt_pin, files):
    require(type(receipt) is dict and matrix.pin(receipt_pin),
            'Exact private returned analysis receipt required')
    body = dict(receipt)
    actual = body.pop(returned.PIN, None)
    require(actual == receipt_pin and digest(body) == receipt_pin
            and body.get('format') == returned.FORMAT
            and all(body.get(key) is False for key in returned.FALSE_FIELDS),
            'Exact nonauthorizing return receipt required')
    require(type(files) is dict and set(files) == set(returned.LIMITS)
            and all(type(raw) is bytes and 0 < len(raw) <= returned.LIMITS[name]
                    for name, raw in files.items())
            and files[returned.RECEIPT] == canonical(receipt),
            'Exact retained untrusted response package required')
    raw = files[returned.RESPONSE_FILE]
    require(len(raw) == receipt['normalized_response_byte_count']
            and sha256(raw).hexdigest() == receipt['normalized_response_bytes_sha256']
            and handoffop._manifest({returned.RESPONSE_FILE: raw}) == receipt['files'],
            'Exact normalized untrusted response bytes required')
    value = json.loads(raw)
    require(canonical(value) == raw
            and value['format'] == handoff.PREFIX + '-normalized-untrusted-response.v1'
            and value['request_bytes_sha256'] == receipt['portable_request_bytes_sha256']
            and value['original_response_bytes_sha256'] == receipt['original_response_bytes_sha256']
            and value['outcome'] == receipt['response_outcome']
            and value['all_text_is_untrusted_model_output'] is True
            and value['separate_human_review_required'] is True
            and all(value.get(key) is False for key in returned.FALSE_FIELDS),
            'Exact normalized nonauthorizing response required')
    claims = value['claims']
    require(isinstance(claims, list) and len(claims) == receipt['claim_count']
            and len(claims) <= handoff.MAX_OUTPUT_CLAIMS
            and len(receipt['claims']) == len(claims),
            'Exact bounded returned claim population required')
    for ordinal, (claim, row) in enumerate(zip(claims, receipt['claims']), 1):
        require(claim['claim_reference'] == row['claim_reference'] == 'R%03d' % ordinal
                and claim['kind'] == row['kind'] and claim['kind'] in returned.KINDS
                and len(claim['citations']) == row['citation_count']
                and claim['untrusted_model_output'] is True
                and claim['claim_truth_verified'] is False
                and claim['semantic_support_verified'] is False,
                'Exact nonauthorizing claim identity required')
    return value


def roster(receipt, receipt_pin, files):
    normalized = _normalized(receipt, receipt_pin, files)
    rows = [{
        'claim_reference': claim['claim_reference'],
        'private_claim_row_sha256': digest(claim),
        'kind': claim['kind'],
        'citation_count': row['citation_count'],
        'cited_references': row['cited_references'],
        'limitation_count': row['limitation_count'],
        'all_supplied_quotes_present': row['all_supplied_quotes_present'],
        'semantic_support_verified': False,
    } for claim, row in zip(normalized['claims'], receipt['claims'])]
    return _seal({
        'format': ROSTER,
        'branch_followup_analysis_return_sha256': receipt_pin,
        'normalized_response_bytes_sha256': receipt['normalized_response_bytes_sha256'],
        'portable_request_bytes_sha256': receipt['portable_request_bytes_sha256'],
        'response_outcome': receipt['response_outcome'],
        'original_candidate_count': receipt['original_candidate_count'],
        'selected_candidate_count': receipt['selected_candidate_count'],
        'omitted_candidate_count': receipt['omitted_candidate_count'],
        'original_claim_count': len(rows),
        'citation_count': receipt['citation_count'],
        'cited_evidence_count': receipt['cited_evidence_count'],
        'uncited_evidence_count': receipt['uncited_evidence_count'],
        'rows': rows,
        'private_claim_text_excluded': True,
        'exact_quote_presence_not_semantic_support': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }, ROSTER_PIN)


def _reason(state, reason):
    require(type(state) is str and state in STATES, 'Explicit human claim disposition required')
    if state == 'unreviewed':
        require(reason is None, 'Explicitly unreviewed claims must not contain a reason')
        return None
    require(type(reason) is str and 0 < len(reason.encode('utf-8')) <= MAX_REASON_BYTES
            and reason == reason.strip() and all(char.isprintable() for char in reason),
            'Bounded single-line private human reason required')
    return reason


def choices_value(value, expected, choices):
    _check(value, expected, ROSTER_PIN, ROSTER)
    rows = value['rows']
    require(isinstance(choices, (tuple, list)) and len(choices) == len(rows) and rows,
            'Every nonempty original claim roster requires one explicit human disposition')
    result = []
    for row, choice in zip(rows, choices):
        require(isinstance(choice, (tuple, list)) and len(choice) == 4,
                'Exact claim reference, private row digest, disposition and private reason required')
        ref, pin, state, reason = choice
        require(ref == row['claim_reference'] and pin == row['private_claim_row_sha256'],
                'Exact original ordered claim occurrence required')
        result.append({'claim_reference': ref, 'private_claim_row_sha256': pin,
                       'state': state, 'private_reason': _reason(state, reason)})
    value = {'format': CHOICES, 'branch_analysis_claim_roster_sha256': expected, 'choices': result}
    require(len(canonical(value)) <= MAX_CHOICES_BYTES, 'Private human review choices exceed byte budget')
    return value


def validate_choices(roster_value, roster_pin, value, expected):
    require(matrix.pin(expected) and digest(value) == expected
            and len(canonical(value)) <= MAX_CHOICES_BYTES,
            'Independently retained private human choices digest required')
    matrix.exact(value, ('format', 'branch_analysis_claim_roster_sha256', 'choices'))
    require(value['format'] == CHOICES and value['branch_analysis_claim_roster_sha256'] == roster_pin
            and isinstance(value['choices'], list), 'Exact original claim roster binding required')
    records = []
    for row in value['choices']:
        matrix.exact(row, ('claim_reference', 'private_claim_row_sha256', 'state', 'private_reason'))
        records.append((row['claim_reference'], row['private_claim_row_sha256'],
                        row['state'], row['private_reason']))
    require(choices_value(roster_value, roster_pin, records) == value,
            'Exact original complete claim disposition population required')
    return value


def project(value, expected, choices, choices_pin):
    _check(value, expected, ROSTER_PIN, ROSTER)
    validate_choices(value, expected, choices, choices_pin)
    states = Counter(row['state'] for row in choices['choices'])
    rows = [{
        'claim_reference': original['claim_reference'],
        'private_claim_row_sha256': original['private_claim_row_sha256'],
        'kind': original['kind'],
        'state': choice['state'],
        'citation_count': original['citation_count'],
        'all_supplied_quotes_present': original['all_supplied_quotes_present'],
        'private_reason_recorded': choice['private_reason'] is not None,
        'semantic_support_verified': False,
        'claim_truth_verified': False,
        'candidate_is_authorized_action': False,
    } for original, choice in zip(value['rows'], choices['choices'])]
    kind_rows = []
    for kind in returned.KINDS:
        subset = [row for row in rows if row['kind'] == kind]
        counts = Counter(row['state'] for row in subset)
        kind_rows.append({'kind': kind, 'original_claim_count': len(subset),
                          'disposition_counts': {state: counts[state] for state in STATES}})
    return _seal({
        'format': FORMAT,
        'branch_followup_analysis_return_sha256': value['branch_followup_analysis_return_sha256'],
        'branch_analysis_claim_roster_sha256': expected,
        'private_human_choices_bytes_sha256': choices_pin,
        'normalized_response_bytes_sha256': value['normalized_response_bytes_sha256'],
        'portable_request_bytes_sha256': value['portable_request_bytes_sha256'],
        'response_outcome': value['response_outcome'],
        'original_candidate_count': value['original_candidate_count'],
        'selected_candidate_count': value['selected_candidate_count'],
        'omitted_candidate_count': value['omitted_candidate_count'],
        'original_claim_count': value['original_claim_count'],
        'citation_count': value['citation_count'],
        'cited_evidence_count': value['cited_evidence_count'],
        'uncited_evidence_count': value['uncited_evidence_count'],
        'explicitly_unreviewed_claim_count': states['unreviewed'],
        'disposition_recorded_count': len(rows) - states['unreviewed'],
        'disposition_counts': {state: states[state] for state in STATES},
        'claim_kinds': kind_rows,
        'all_original_claims_have_explicit_dispositions': True,
        'all_original_claims_have_recorded_review': not states['unreviewed'],
        'private_claim_and_reason_text_excluded': True,
        'rows': rows,
        **dict.fromkeys(FALSE_FIELDS, False),
    }, PIN)


@replay.unchanged_sources
def _material(args, return_root, receipt_pin, extras=()):
    require(isinstance(args, (tuple, list)) and len(args) == 6 and matrix.pin(receipt_pin),
            'Complete original retained analysis return bindings required')
    root = clientop._root(Path(return_root), verify=True)
    files, receipt = returned._material(*args, extras=[root, *extras])
    require(receipt[returned.PIN] == receipt_pin, 'Original exact retained return changed')
    handoffop._write(root, files, returned.LIMITS, True)
    value = roster(receipt, receipt_pin, files)
    handoffop._write(root, files, returned.LIMITS, True)
    return value


def roster_preview(*args, confirmed=False, target=None):
    require(confirmed is True, 'Explicit local human analysis review confirmation required')
    return _material(*args, extras=[target] if target is not None else [])


def result_preview(args, return_root, receipt_pin, choices_path, choices_pin, *,
                   confirmed=False, target=None):
    require(confirmed is True, 'Explicit local human analysis review confirmation required')
    choices_path = review._path(choices_path)
    raw, choices = reviewop._read(choices_path, choices_pin, MAX_CHOICES_BYTES)
    extras = [choices_path] + ([target] if target is not None else [])
    value = _material(args, return_root, receipt_pin, extras=extras)
    result = project(value, value[ROSTER_PIN], choices, choices_pin)
    reviewop._repeat(choices_path, raw, MAX_CHOICES_BYTES)
    return result


def retain(function, args, key, *, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected),
            'Explicit local review and independently retained preview required')
    target = review._path(target)
    result = function(*args, confirmed=True, target=target)
    require(result[key] == expected, 'Original exact human analysis review preview changed')
    raw = canonical(result)
    if not verify:
        operator._save(target, raw, MAX_BYTES)
    reviewop._repeat(target, raw, MAX_BYTES)
    return result


def page(value, expected, family, offset, limit):
    formats = {'roster': (ROSTER_PIN, ROSTER), 'result': (PIN, FORMAT)}
    require(family in formats, 'Explicit human analysis review page family required')
    key, fmt = formats[family]
    _check(value, expected, key, fmt)
    rows = value['rows']
    require(isinstance(rows, list) and len(rows) <= handoff.MAX_OUTPUT_CLAIMS,
            'Exact bounded claim metadata population required')
    matrix.integer(offset, 0, len(rows))
    matrix.integer(limit, 1, 100)
    end = min(offset + limit, len(rows))
    return _seal({
        'format': PAGE,
        'review_family': family, 'review_sha256': expected,
        'branch_followup_analysis_return_sha256': value['branch_followup_analysis_return_sha256'],
        'offset': offset, 'limit': limit,
        'original_row_count': len(rows), 'returned_row_count': end - offset,
        'remaining_row_count': len(rows) - end,
        'next_offset': end if end < len(rows) else None,
        'response_outcome': value['response_outcome'],
        'original_claim_count': value['original_claim_count'],
        'citation_count': value['citation_count'],
        'selected_candidate_count': value['selected_candidate_count'],
        'omitted_candidate_count': value['omitted_candidate_count'],
        'cited_evidence_count': value['cited_evidence_count'],
        'uncited_evidence_count': value['uncited_evidence_count'],
        'rows': rows[offset:end],
        **dict.fromkeys(FALSE_FIELDS, False),
    }, PAGE_PIN)


def main(argv=None):
    parser = profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=profile._Parser)
    functions = {'roster': (roster_preview, ROSTER_PIN), 'result': (result_preview, PIN)}
    for family in functions:
        for operation in ('preview', 'export', 'verify', 'page'):
            p = sub.add_parser(family + '-' + operation, allow_abbrev=False)
            returned._flags(p)
            p.add_argument('--retained-analysis-return', type=Path, required=True)
            p.add_argument('--analysis-return-sha256', required=True)
            p.add_argument('--confirm-local-human-analysis-review', action='store_true', required=True)
            if family == 'result':
                p.add_argument('--human-analysis-choices', type=Path, required=True)
                p.add_argument('--human-analysis-choices-sha256', required=True)
            if operation in ('export', 'verify'):
                p.add_argument('--output', type=Path, required=True)
                p.add_argument('--expected-sha256', required=True)
            if operation == 'page':
                p.add_argument('--review-sha256', required=True)
                p.add_argument('--offset', type=int, default=0)
                p.add_argument('--limit', type=int, default=20)
    a = parser.parse_args(argv)
    family, operation = a.operation.split('-')
    function, key = functions[family]
    try:
        args = (returned._arguments(a), a.retained_analysis_return, a.analysis_return_sha256)
        if family == 'result':
            args = (*args, a.human_analysis_choices, a.human_analysis_choices_sha256)
        if operation in ('export', 'verify'):
            value = retain(function, args, key, target=a.output, expected=a.expected_sha256,
                           verify=operation == 'verify', confirmed=True)
        else:
            value = function(*args, confirmed=True)
        if operation == 'page':
            require(a.show_private_json, 'Explicit private human review page disclosure required')
            value = page(value, a.review_sha256, family, a.offset, a.limit)
            key = PAGE_PIN
        print(canonical(value).decode('ascii') if a.show_private_json else value[key])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private human analysis review refused; inspect exact returned claims and choices.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
