"""Record explicit private human dispositions of selected quotation contexts.

A disposition records a person's assertion about a specific locally
retained context occurrence. It is not proof of actual inspection,
source authenticity, semantic support, reviewer identity, permission
or a workflow action. The original source and context package are
reproduced; private reasons remain in the choices file.
"""
from collections import Counter
from pathlib import Path
from hashlib import sha256

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_quote_context_operator as context
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_quote_inspection_operator as inspection
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_quote_provenance_operator as provenance
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_operator as review
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

PREFIX = context.PREFIX + '-human-review'
ROSTER = PREFIX + '-roster.v1'
ROSTER_PIN = 'branch_quote_context_review_roster_sha256'
CHOICES = PREFIX + '-choices.v1'
FORMAT = PREFIX + '-summary.v1'
PIN = 'branch_quote_context_review_sha256'
PAGE = PREFIX + '-page.v1'
PAGE_PIN = 'branch_quote_context_review_page_sha256'
STATES = ('unreviewed', 'no_further_check_requested', 'requires_separate_source_check',
          'requires_separate_claim_review', 'declined')
MAX_REASON_BYTES = 1000
MAX_CHOICES_BYTES = 2 * 1024 * 1024
MAX_BYTES = 4 * 1024 * 1024
FALSE_FIELDS = (*context.FALSE_FIELDS,
                'reviewer_identity_authenticated',
                'human_disposition_truth_verified',
                'no_further_check_is_semantic_approval',
                'separate_source_check_authorized',
                'separate_claim_review_completed',
                'human_review_is_workflow_completion')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _seal(value, key):
    value[key] = digest(value)
    require(len(canonical(value)) <= MAX_BYTES, 'Private context review exceeds byte budget')
    return value


def _check(value, expected, key, format_name):
    require(type(value) is dict and matrix.pin(expected),
            'Exact private context review object and independently retained digest required')
    body = dict(value)
    actual = body.pop(key, None)
    require(actual == expected and digest(body) == expected
            and body.get('format') == format_name
            and all(body.get(field) is False for field in FALSE_FIELDS)
            and len(canonical(value)) <= MAX_BYTES,
            'Exact nonauthorizing private context review object required')
    return value


def roster(receipt, receipt_pin, files):
    rows = context.check_packet(receipt, receipt_pin, files)
    metadata = [{
        'inspection_reference': row['inspection_reference'],
        'private_context_row_sha256': digest(row),
        'citation_reference': row['citation_reference'],
        'claim_reference': row['claim_reference'],
        'portable_reference': row['portable_reference'],
        'selected_occurrence_ordinal': row['selected_occurrence_ordinal'],
        'kind': row['kind'],
        'copied_quote_byte_count': row['copied_quote_byte_count'],
        'inserted_marker_quote_byte_count': row['inserted_marker_quote_byte_count'],
        'before_byte_count': row['before_byte_count'],
        'quote_byte_count': row['quote_byte_count'],
        'after_byte_count': row['after_byte_count'],
        'context_left_truncated_by_budget': row['context_left_truncated_by_budget'],
        'context_right_truncated_by_budget': row['context_right_truncated_by_budget'],
        'private_occurrence_row_sha256': info['private_occurrence_row_sha256'],
        'default_disposition': None,
    } for row, info in zip(rows, receipt['contexts'])]
    return _seal({
        'format': ROSTER,
        'branch_quote_inspection_packet_sha256': receipt_pin,
        'branch_quote_inspection_sha256': receipt['branch_quote_inspection_sha256'],
        'branch_analysis_quote_provenance_sha256': receipt['branch_analysis_quote_provenance_sha256'],
        'branch_followup_analysis_return_sha256': receipt['branch_followup_analysis_return_sha256'],
        'portable_request_bytes_sha256': receipt['portable_request_bytes_sha256'],
        'context_packet_bytes_sha256': sha256(files[context.PACKET_FILE]).hexdigest(),
        'context_budget_bytes_per_side': receipt['context_budget_bytes_per_side'],
        'claim_count': receipt['claim_count'],
        'citation_count': receipt['citation_count'],
        'selected_candidate_count': receipt['selected_candidate_count'],
        'omitted_candidate_count': receipt['omitted_candidate_count'],
        'literal_occurrence_count': receipt['literal_occurrence_count'],
        'retained_occurrence_count': receipt['retained_occurrence_count'],
        'unretained_occurrence_count': receipt['unretained_occurrence_count'],
        'retained_unselected_occurrence_count': receipt['retained_unselected_occurrence_count'],
        'original_context_count': len(metadata),
        'original_material_byte_count': receipt['original_material_byte_count'],
        'inspection_selected_distinct_source_byte_count': receipt['inspection_selected_distinct_source_byte_count'],
        'context_text_byte_count_with_repetitions': receipt['context_text_byte_count_with_repetitions'],
        'rows': metadata,
        'all_contexts_initially_without_disposition': True,
        'private_context_and_claim_text_excluded': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }, ROSTER_PIN)


def _reason(state, reason):
    require(type(state) is str and state in STATES, 'Explicit private human context disposition required')
    if state == 'unreviewed':
        require(reason is None, 'Explicitly unreviewed context must not contain a reason')
        return None
    require(type(reason) is str and 0 < len(reason.encode('utf-8')) <= MAX_REASON_BYTES
            and reason == reason.strip() and all(char.isprintable() for char in reason),
            'Bounded single-line private human context reason required')
    return reason


def choices_value(value, expected, entries):
    _check(value, expected, ROSTER_PIN, ROSTER)
    rows = value['rows']
    require(isinstance(entries, (tuple, list)) and 0 < len(entries) == len(rows)
            <= inspection.MAX_SELECTED_OCCURRENCES,
            'One explicit disposition for every exact original context required')
    choices = []
    for row, entry in zip(rows, entries):
        require(isinstance(entry, (tuple, list)) and len(entry) == 4,
                'Exact context reference, row digest, disposition and private reason required')
        ref, pin, state, reason = entry
        require(ref == row['inspection_reference'] and pin == row['private_context_row_sha256'],
                'Exact ordered original private context occurrence required')
        choices.append({'inspection_reference': ref, 'private_context_row_sha256': pin,
                        'state': state, 'private_reason': _reason(state, reason)})
    result = {'format': CHOICES, 'branch_quote_context_review_roster_sha256': expected,
              'choices': choices}
    require(len(canonical(result)) <= MAX_CHOICES_BYTES,
            'Private context review choices exceed byte budget')
    return result


def validate_choices(value, roster_pin, choices, expected):
    require(matrix.pin(expected) and digest(choices) == expected
            and len(canonical(choices)) <= MAX_CHOICES_BYTES,
            'Independently retained private context review choices digest required')
    matrix.exact(choices, ('format', 'branch_quote_context_review_roster_sha256', 'choices'))
    require(choices['format'] == CHOICES
            and choices['branch_quote_context_review_roster_sha256'] == roster_pin
            and isinstance(choices['choices'], list),
            'Exact original private context review roster binding required')
    entries = []
    for row in choices['choices']:
        matrix.exact(row, ('inspection_reference', 'private_context_row_sha256', 'state', 'private_reason'))
        entries.append((row['inspection_reference'], row['private_context_row_sha256'],
                        row['state'], row['private_reason']))
    require(choices_value(value, roster_pin, entries) == choices,
            'Exact ordered complete private context dispositions required')
    return choices


def _group(population, family, key, rows):
    counts = {}
    for original in population:
        ref = original[key]
        require(ref not in counts, 'Distinct original group population required')
        counts[ref] = Counter()
    for row in rows:
        require(row[key] in counts, 'Context disposition references unknown original group')
        counts[row[key]][row['state']] += 1
    result = []
    for original in population:
        ref = original[key]
        states = counts[ref]
        total = sum(states.values())
        require(total == original['selected_context_count'],
                'Exact original selected context group denominator required')
        value = {
            key: ref,
            'selected_context_count': total,
            'explicitly_unreviewed_context_count': states['unreviewed'],
            'disposition_recorded_count': total - states['unreviewed'],
            'disposition_counts': {state: states[state] for state in STATES},
            'all_selected_contexts_have_recorded_dispositions': (
                None if not total else not states['unreviewed']),
            'no_selected_contexts_is_not_completed_review': not total,
            'semantic_support_verified': False,
        }
        if family == 'claims':
            value.update(kind=original['kind'], citation_count=original['citation_count'],
                         claim_truth_verified=False)
        elif family == 'citations':
            value.update(claim_reference=original['claim_reference'],
                         literal_occurrence_count=original['literal_occurrence_count'],
                         retained_occurrence_count=original['retained_occurrence_count'],
                         citation_semantic_support_verified=False)
        else:
            value.update(citation_count=original['citation_count'],
                         semantic_relevance_verified=False)
        result.append(value)
    return result


def project(receipt, receipt_pin, files, value, roster_pin, choices, choices_pin):
    _check(value, roster_pin, ROSTER_PIN, ROSTER)
    require(roster(receipt, receipt_pin, files) == value, 'Original exact context review roster changed')
    validate_choices(value, roster_pin, choices, choices_pin)
    states = Counter(row['state'] for row in choices['choices'])
    rows = [{
        'inspection_reference': original['inspection_reference'],
        'private_context_row_sha256': original['private_context_row_sha256'],
        'citation_reference': original['citation_reference'],
        'claim_reference': original['claim_reference'],
        'portable_reference': original['portable_reference'],
        'selected_occurrence_ordinal': original['selected_occurrence_ordinal'],
        'kind': original['kind'],
        'copied_quote_byte_count': original['copied_quote_byte_count'],
        'inserted_marker_quote_byte_count': original['inserted_marker_quote_byte_count'],
        'state': choice['state'],
        'private_reason_recorded': choice['private_reason'] is not None,
        'semantic_support_verified': False,
        'human_inspection_completion_verified': False,
    } for original, choice in zip(value['rows'], choices['choices'])]
    groups = {family: _group(receipt[family], family, key, rows)
              for family, key in (
                  ('claims', 'claim_reference'), ('citations', 'citation_reference'),
                  ('evidence', 'portable_reference'))}
    by_kind = []
    for kind in provenance.KINDS:
        subset = [row for row in rows if row['kind'] == kind]
        count = Counter(row['state'] for row in subset)
        by_kind.append({
            'kind': kind,
            'selected_context_count': len(subset),
            'disposition_counts': {state: count[state] for state in STATES},
        })
    return _seal({
        'format': FORMAT,
        'branch_quote_inspection_packet_sha256': receipt_pin,
        'branch_quote_context_review_roster_sha256': roster_pin,
        'private_context_review_choices_bytes_sha256': choices_pin,
        'branch_quote_inspection_sha256': value['branch_quote_inspection_sha256'],
        'branch_analysis_quote_provenance_sha256': value['branch_analysis_quote_provenance_sha256'],
        'branch_followup_analysis_return_sha256': value['branch_followup_analysis_return_sha256'],
        'portable_request_bytes_sha256': value['portable_request_bytes_sha256'],
        'context_packet_bytes_sha256': value['context_packet_bytes_sha256'],
        'claim_count': value['claim_count'],
        'citation_count': value['citation_count'],
        'selected_candidate_count': value['selected_candidate_count'],
        'omitted_candidate_count': value['omitted_candidate_count'],
        'literal_occurrence_count': value['literal_occurrence_count'],
        'retained_occurrence_count': value['retained_occurrence_count'],
        'unretained_occurrence_count': value['unretained_occurrence_count'],
        'retained_unselected_occurrence_count': value['retained_unselected_occurrence_count'],
        'original_context_count': len(rows),
        'original_material_byte_count': value['original_material_byte_count'],
        'inspection_selected_distinct_source_byte_count': value['inspection_selected_distinct_source_byte_count'],
        'context_text_byte_count_with_repetitions': value['context_text_byte_count_with_repetitions'],
        'context_budget_bytes_per_side': value['context_budget_bytes_per_side'],
        'explicitly_unreviewed_context_count': states['unreviewed'],
        'disposition_recorded_count': len(rows) - states['unreviewed'],
        'disposition_counts': {state: states[state] for state in STATES},
        'claims_without_selected_context_count': sum(not row['selected_context_count'] for row in groups['claims']),
        'citations_without_selected_context_count': sum(not row['selected_context_count'] for row in groups['citations']),
        'evidence_without_selected_context_count': sum(not row['selected_context_count'] for row in groups['evidence']),
        'context_kinds': by_kind,
        **groups,
        'rows': rows,
        'every_original_context_has_explicit_disposition': True,
        'every_original_context_has_recorded_disposition': not states['unreviewed'],
        'private_context_claim_and_reason_text_excluded': True,
        'disposition_is_human_assertion_not_verified_inspection': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }, PIN)


@replay.unchanged_sources
def _material(args, packet_root, receipt_pin, extras=()):
    require(isinstance(args, (tuple, list)) and len(args) == 5 and matrix.pin(receipt_pin),
            'Complete original retained context packet bindings required')
    root = clientop._root(Path(packet_root), verify=True)
    files, receipt = context._material(*args, extras=[root, *extras])
    require(receipt[context.PIN] == receipt_pin, 'Original exact retained context packet changed')
    handoffop._write(root, files, context.LIMITS, True)
    context.check_packet(receipt, receipt_pin, files)
    return root, files, receipt


def roster_preview(*args, confirmed=False, target=None):
    require(confirmed is True, 'Explicit private local context review confirmation required')
    root, files, receipt = _material(*args, extras=[target] if target is not None else [])
    result = roster(receipt, receipt[context.PIN], files)
    handoffop._write(root, files, context.LIMITS, True)
    return result


def result_preview(args, packet_root, receipt_pin, choices_path, choices_pin, *,
                   confirmed=False, target=None, extras=()):
    require(confirmed is True, 'Explicit private local context disposition confirmation required')
    choices_path = review._path(choices_path)
    choices_raw, choices = reviewop._read(choices_path, choices_pin, MAX_CHOICES_BYTES)
    protected = [choices_path, *map(review._path, extras)] + ([target] if target is not None else [])
    root, files, receipt = _material(args, packet_root, receipt_pin, extras=protected)
    value = roster(receipt, receipt_pin, files)
    result = project(receipt, receipt_pin, files, value, value[ROSTER_PIN], choices, choices_pin)
    handoffop._write(root, files, context.LIMITS, True)
    reviewop._repeat(choices_path, choices_raw, MAX_CHOICES_BYTES)
    return result


def retain(function, args, key, *, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected),
            'Explicit local context review and independent preview digest required')
    target = review._path(target)
    result = function(*args, confirmed=True, target=target)
    require(result[key] == expected, 'Original exact context review preview changed')
    raw = canonical(result)
    if not verify:
        operator._save(target, raw, MAX_BYTES)
    reviewop._repeat(target, raw, MAX_BYTES)
    return result


def page(value, expected, family, offset, limit):
    if family == 'roster':
        _check(value, expected, ROSTER_PIN, ROSTER)
        rows = value['rows']
    else:
        _check(value, expected, PIN, FORMAT)
        require(family in ('claims', 'citations', 'evidence', 'rows', 'context_kinds'),
                'Explicit private context review page family required')
        rows = value[family]
    require(isinstance(rows, list) and len(rows) <= inspection.MAX_SELECTED_OCCURRENCES,
            'Exact bounded private context review metadata population required')
    matrix.integer(offset, 0, len(rows))
    matrix.integer(limit, 1, 100)
    end = min(offset + limit, len(rows))
    return _seal({
        'format': PAGE,
        'review_family': family, 'review_sha256': expected,
        'branch_quote_inspection_packet_sha256': value['branch_quote_inspection_packet_sha256'],
        'branch_quote_inspection_sha256': value['branch_quote_inspection_sha256'],
        'offset': offset, 'limit': limit,
        'original_row_count': len(rows), 'returned_row_count': end - offset,
        'remaining_row_count': len(rows) - end,
        'next_offset': end if end < len(rows) else None,
        'claim_count': value['claim_count'],
        'citation_count': value['citation_count'],
        'literal_occurrence_count': value['literal_occurrence_count'],
        'retained_occurrence_count': value['retained_occurrence_count'],
        'unretained_occurrence_count': value['unretained_occurrence_count'],
        'retained_unselected_occurrence_count': value['retained_unselected_occurrence_count'],
        'original_context_count': value['original_context_count'],
        'explicitly_unreviewed_context_count': value.get('explicitly_unreviewed_context_count'),
        'disposition_recorded_count': value.get('disposition_recorded_count'),
        'original_material_byte_count': value['original_material_byte_count'],
        'inspection_selected_distinct_source_byte_count': value[
            'inspection_selected_distinct_source_byte_count'],
        'rows': rows[offset:end],
        **dict.fromkeys(FALSE_FIELDS, False),
    }, PAGE_PIN)


def _flags(p, family):
    context._flags(p)
    p.add_argument('--retained-quote-context-packet', type=Path, required=True)
    p.add_argument('--quote-context-packet-sha256', required=True)
    p.add_argument('--confirm-local-quote-context-review', action='store_true', required=True)
    if family == 'result':
        p.add_argument('--quote-context-review-choices', type=Path, required=True)
        p.add_argument('--quote-context-review-choices-sha256', required=True)


def _arguments(a, family):
    args = (context._arguments(a), a.retained_quote_context_packet, a.quote_context_packet_sha256)
    if family == 'result':
        args = (*args, a.quote_context_review_choices, a.quote_context_review_choices_sha256)
    return args


def main(argv=None):
    parser = profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=profile._Parser)
    functions = {'roster': (roster_preview, ROSTER_PIN), 'result': (result_preview, PIN)}
    for family in functions:
        for operation in ('preview', 'export', 'verify', 'page'):
            p = sub.add_parser(family + '-' + operation, allow_abbrev=False)
            _flags(p, family)
            if operation in ('export', 'verify'):
                p.add_argument('--output', type=Path, required=True)
                p.add_argument('--expected-sha256', required=True)
            if operation == 'page':
                p.add_argument('--context-review-sha256', required=True)
                p.add_argument('--offset', type=int, default=0)
                p.add_argument('--limit', type=int, default=20)
                if family == 'result':
                    p.add_argument('--family', choices=('claims', 'citations', 'evidence',
                                                       'rows', 'context_kinds'), required=True)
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
            require(a.show_private_json, 'Explicit private context review metadata disclosure required')
            value = page(value, a.context_review_sha256, 'roster' if family == 'roster' else a.family,
                         a.offset, a.limit)
            key = PAGE_PIN
        print(canonical(value).decode('ascii') if a.show_private_json else value[key])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private context review refused; inspect exact context package and human choices.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
