"""Explicit human review of differences in a reproduced private profile tree.

A review records a person's disposition of a descriptive comparison row.
It never chooses a source binding, changes a profile or asserts that a
source is correct. Missing and divergent rows retain independent review
identities; all omitted rows remain visible in aggregate denominators.
"""
from pathlib import Path
from collections import Counter

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_operator as comparison
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

PREFIX = 'openworkgraph.delivery-advisory-profile-branch-review'
ROSTER = PREFIX + '-roster.v1'
SCOPE = PREFIX + '-scope.v1'
CHOICES = PREFIX + '-choices.v1'
RESULT = PREFIX + '-result.v1'
PAGE = PREFIX + '-page.v1'
ROSTER_PIN = 'branch_review_roster_sha256'
SCOPE_PIN = 'branch_review_scope_sha256'
RESULT_PIN = 'branch_review_result_sha256'
PAGE_PIN = 'branch_review_page_sha256'
MAX_ROWS = 1920
MAX_SELECTED = 128
MAX_REASON_CHARS = 500
MAX_BYTES = 2 * 1024 * 1024
STATES = ('unreviewed', 'difference_noted', 'needs_independent_source_check',
          'needs_separate_human_clarification')
KINDS = ('different_and_absent', 'different', 'absent')
FALSE_FIELDS = (*comparison.FALSE_FIELDS, 'reviewer_identity_authenticated',
                'source_truth_verified_by_disposition', 'binding_change_authorized',
                'review_is_workflow_completion', 'missing_binding_inferred')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _seal(value, key):
    value[key] = digest(value)
    require(len(canonical(value)) <= MAX_BYTES, 'Private review exceeds byte budget')
    return value


def _check(value, expected, key, format_name):
    require(type(value) is dict and matrix.pin(expected),
            'Exact private review object and independently retained digest required')
    body = dict(value)
    actual = body.pop(key, None)
    require(actual == expected and digest(body) == expected
            and body.get('format') == format_name
            and all(body.get(field) is False for field in FALSE_FIELDS)
            and len(canonical(value)) <= MAX_BYTES,
            'Exact nonauthorizing private review object required')
    return value


def _kind(row):
    different = row['different_exact_bindings_present']
    absent = bool(row['absent_profile_ordinals'])
    if different and absent:
        return 'different_and_absent'
    if different:
        return 'different'
    if absent:
        return 'absent'
    return None


def roster(report, expected):
    # Reuse the comparison's digest and nonauthorization checks. The CLI
    # additionally reproduces the full original tree, not just this pin.
    comparison.page(report, expected, 'field_comparison', 0, 1)
    all_rows = report['field_comparison']
    require(len(all_rows) <= MAX_ROWS, 'Bounded comparison field population required')
    rows = []
    for row in all_rows:
        kind = _kind(row)
        if kind is None:
            continue
        require(not row['inherited_from_common_ancestor'],
                'Inherited field cannot become a review difference')
        rows.append({
            'reference': 'D%04d' % (len(rows) + 1),
            'comparison_row_sha256': digest(row),
            'flag': row['flag'],
            'kind': kind,
            'present_profile_ordinals': row['present_profile_ordinals'],
            'absent_profile_ordinals': row['absent_profile_ordinals'],
            'exact_binding_groups': row['exact_binding_groups'],
            'binding_kinds': row['binding_kinds'],
        })
    counts = Counter(row['kind'] for row in rows)
    return _seal({
        'format': ROSTER,
        'branch_comparison_sha256': expected,
        'profile_tree_sha256': report['profile_tree_sha256'],
        'selected_profile_ordinals': [row['profile_ordinal'] for row in report['selected_profiles']],
        'comparison_field_count': len(all_rows),
        'difference_row_count': len(rows),
        'identical_field_count': len(all_rows) - len(rows),
        'difference_kind_counts': {kind: counts[kind] for kind in KINDS},
        'rows': rows,
        'identical_fields_are_not_source_verification': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }, ROSTER_PIN)


def _references(values, rows):
    require(isinstance(values, (list, tuple)) and 1 <= len(values) <= MAX_SELECTED,
            'Explicit bounded difference row selection required')
    available = {row['reference']: row for row in rows}
    require(all(type(value) is str and value in available for value in values),
            'Unknown comparison difference reference')
    require(list(values) == sorted(set(values)),
            'Distinct explicit references in retained order required')
    return [available[value] for value in values]


def scope(value, expected, references):
    _check(value, expected, ROSTER_PIN, ROSTER)
    rows = _references(references, value['rows'])
    return _seal({
        'format': SCOPE,
        'branch_review_roster_sha256': expected,
        'branch_comparison_sha256': value['branch_comparison_sha256'],
        'profile_tree_sha256': value['profile_tree_sha256'],
        'selected_profile_ordinals': value['selected_profile_ordinals'],
        'comparison_field_count': value['comparison_field_count'],
        'original_difference_row_count': value['difference_row_count'],
        'selected_difference_row_count': len(rows),
        'omitted_difference_row_count': value['difference_row_count'] - len(rows),
        'selected_references': list(references),
        'rows': rows,
        'explicit_selection_is_not_approval': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }, SCOPE_PIN)


def _reason(state, reason):
    require(type(state) is str and state in STATES, 'Unknown human review disposition')
    if state == 'unreviewed':
        require(reason is None, 'Unreviewed row must not contain a reason')
        return None
    require(type(reason) is str and 0 < len(reason) <= MAX_REASON_CHARS
            and reason == reason.strip() and all(char.isprintable() for char in reason),
            'Reviewed row requires bounded private single-line reason')
    return reason


def choices_value(scope_value, scope_pin, choices):
    _check(scope_value, scope_pin, SCOPE_PIN, SCOPE)
    rows = scope_value['rows']
    require(isinstance(choices, (list, tuple)) and len(choices) == len(rows),
            'Every selected row requires one explicit human disposition')
    result = []
    for row, choice in zip(rows, choices):
        require(isinstance(choice, (list, tuple)) and len(choice) == 4,
                'Reference, exact row digest, disposition and private reason required')
        reference, row_pin, state, reason = choice
        require(reference == row['reference'] and row_pin == row['comparison_row_sha256'],
                'Human choice does not bind exact selected difference row')
        result.append({
            'reference': reference,
            'comparison_row_sha256': row_pin,
            'state': state,
            'private_reason': _reason(state, reason),
        })
    value = {'format': CHOICES, 'branch_review_scope_sha256': scope_pin, 'choices': result}
    require(len(canonical(value)) <= MAX_BYTES, 'Private choices exceed byte budget')
    return value


def validate_choices(scope_value, scope_pin, value, expected):
    require(matrix.pin(expected) and digest(value) == expected,
            'Independently retained private human choices digest required')
    matrix.exact(value, ('format', 'branch_review_scope_sha256', 'choices'))
    require(value['format'] == CHOICES and value['branch_review_scope_sha256'] == scope_pin
            and isinstance(value['choices'], list),
            'Choices must bind exact original scope')
    records = []
    for row in value['choices']:
        matrix.exact(row, ('reference', 'comparison_row_sha256', 'state', 'private_reason'))
        records.append((row['reference'], row['comparison_row_sha256'], row['state'], row['private_reason']))
    require(choices_value(scope_value, scope_pin, records) == value,
            'Exact ordered selected row choices required')
    return value


def result(value, expected, scope_value, scope_pin, choices, choices_pin):
    _check(value, expected, ROSTER_PIN, ROSTER)
    _check(scope_value, scope_pin, SCOPE_PIN, SCOPE)
    require(scope(value, expected, scope_value['selected_references']) == scope_value,
            'Exact review scope must reproduce from original roster')
    validate_choices(scope_value, scope_pin, choices, choices_pin)
    states = Counter(row['state'] for row in choices['choices'])
    selected = []
    for original, choice in zip(scope_value['rows'], choices['choices']):
        selected.append({
            'reference': original['reference'],
            'comparison_row_sha256': original['comparison_row_sha256'],
            'kind': original['kind'],
            'state': choice['state'],
            'private_reason_recorded': choice['private_reason'] is not None,
            'source_binding_selected': False,
        })
    by_kind = []
    for kind in KINDS:
        original_count = value['difference_kind_counts'][kind]
        subset = [row for row in selected if row['kind'] == kind]
        count = Counter(row['state'] for row in subset)
        by_kind.append({
            'kind': kind,
            'original_count': original_count,
            'selected_count': len(subset),
            'omitted_count': original_count - len(subset),
            'disposition_counts': {state: count[state] for state in STATES},
        })
    return _seal({
        'format': RESULT,
        'branch_comparison_sha256': value['branch_comparison_sha256'],
        'branch_review_roster_sha256': expected,
        'branch_review_scope_sha256': scope_pin,
        'private_choices_sha256': choices_pin,
        'profile_tree_sha256': value['profile_tree_sha256'],
        'selected_profile_ordinals': value['selected_profile_ordinals'],
        'comparison_field_count': value['comparison_field_count'],
        'original_difference_row_count': value['difference_row_count'],
        'selected_difference_row_count': len(selected),
        'omitted_difference_row_count': value['difference_row_count'] - len(selected),
        'explicitly_unreviewed_count': states['unreviewed'],
        'disposition_recorded_count': len(selected) - states['unreviewed'],
        'disposition_counts': {state: states[state] for state in STATES},
        'all_original_differences_have_dispositions': (
            len(selected) == value['difference_row_count'] and not states['unreviewed']),
        'reviewed_rows': selected,
        'difference_kinds': by_kind,
        'private_reasons_disclosed': False,
        **dict.fromkeys(FALSE_FIELDS, False),
    }, RESULT_PIN)


def page(value, expected, family, offset, limit):
    options = {
        'roster': (ROSTER_PIN, ROSTER, 'rows'),
        'scope': (SCOPE_PIN, SCOPE, 'rows'),
        'result': (RESULT_PIN, RESULT, 'reviewed_rows'),
    }
    require(family in options, 'Explicit private review page family required')
    key, fmt, field = options[family]
    _check(value, expected, key, fmt)
    rows = value[field]
    require(isinstance(rows, list) and len(rows) <= MAX_ROWS,
            'Exact bounded review roster required')
    matrix.integer(offset, 0, len(rows))
    matrix.integer(limit, 1, 100)
    end = min(offset + limit, len(rows))
    return _seal({
        'format': PAGE,
        'review_family': family,
        'review_sha256': expected,
        'branch_comparison_sha256': value['branch_comparison_sha256'],
        'comparison_field_count': value['comparison_field_count'],
        'original_difference_row_count': (value['difference_row_count'] if family == 'roster'
                                          else value['original_difference_row_count']),
        'selected_difference_row_count': (None if family == 'roster'
                                          else value['selected_difference_row_count']),
        'omitted_difference_row_count': (None if family == 'roster'
                                         else value['omitted_difference_row_count']),
        'offset': offset, 'limit': limit,
        'original_row_count': len(rows),
        'returned_row_count': end - offset,
        'remaining_row_count': len(rows) - end,
        'next_offset': end if end < len(rows) else None,
        'rows': rows[offset:end],
        **dict.fromkeys(FALSE_FIELDS, False),
    }, PAGE_PIN)


def _path(path):
    return Path(profile._path(str(path)))


def _read(path, pin):
    return reviewop._read(_path(path), pin, MAX_BYTES)


def _base(args, comparison_path, comparison_pin, extras):
    require(isinstance(args, (list, tuple)) and len(args) == 4
            and matrix.pin(comparison_pin), 'Exact branch comparison bindings required')
    comparison_path = _path(comparison_path)
    report = comparison.preview(*args, confirmed=True, extras=[comparison_path, *extras])
    require(report[comparison.PIN] == comparison_pin, 'Original comparison changed')
    reviewop._repeat(comparison_path, canonical(report), comparison.MAX_BYTES)
    return report


def roster_preview(args, comparison_path, comparison_pin, *, confirmed=False, target=None):
    require(confirmed is True, 'Explicit private local review confirmation required')
    report = _base(args, comparison_path, comparison_pin, [target] if target is not None else [])
    return roster(report, comparison_pin)


def scope_preview(args, comparison_path, comparison_pin, references, *,
                  confirmed=False, target=None):
    value = roster_preview(args, comparison_path, comparison_pin, confirmed=confirmed, target=target)
    return scope(value, value[ROSTER_PIN], references)


def result_preview(args, comparison_path, comparison_pin, scope_path, scope_pin,
                   choices_path, choices_pin, *, confirmed=False, target=None):
    require(confirmed is True and matrix.pin(scope_pin) and matrix.pin(choices_pin),
            'Explicit private local review and independently pinned inputs required')
    scope_path, choices_path = _path(scope_path), _path(choices_path)
    extras = [scope_path, choices_path] + ([target] if target is not None else [])
    raw_scope, retained_scope = _read(scope_path, scope_pin)
    raw_choices, retained_choices = _read(choices_path, choices_pin)
    report = _base(args, comparison_path, comparison_pin, extras)
    value = roster(report, comparison_pin)
    # Scope stores an internal body digest, while the file read verifies
    # its complete canonical byte digest. Both must reproduce.
    internal_pin = retained_scope[SCOPE_PIN]
    exact_scope = scope(value, value[ROSTER_PIN], retained_scope['selected_references'])
    require(exact_scope == retained_scope, 'Original retained scope changed')
    final = result(value, value[ROSTER_PIN], exact_scope, internal_pin,
                   retained_choices, choices_pin)
    reviewop._repeat(scope_path, raw_scope, MAX_BYTES)
    reviewop._repeat(choices_path, raw_choices, MAX_BYTES)
    reviewop._repeat(_path(comparison_path), canonical(report), comparison.MAX_BYTES)
    return final


def retain(function, args, key, *, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private preview pin required')
    target = _path(target)
    value = function(*args, confirmed=True, target=target)
    require(value[key] == expected, 'Exact original private preview changed')
    raw = canonical(value)
    if not verify:
        operator._save(target, raw, MAX_BYTES)
    reviewop._repeat(target, raw, MAX_BYTES)
    return value


def _flags(p):
    p.add_argument('--index', type=Path, required=True)
    p.add_argument('--index-sha256', required=True)
    p.add_argument('--tree-sha256', required=True)
    p.add_argument('--profile-ordinal', action='append', type=int, required=True)
    p.add_argument('--comparison', type=Path, required=True)
    p.add_argument('--comparison-sha256', required=True)
    p.add_argument('--confirm-local', action='store_true', required=True)
    p.add_argument('--show-private-json', action='store_true')


def _arguments(a, family):
    common = ((a.index, a.index_sha256, a.tree_sha256, a.profile_ordinal),
              a.comparison, a.comparison_sha256)
    if family == 'scope':
        return (*common, a.difference)
    if family == 'result':
        return (*common, a.scope, a.scope_bytes_sha256, a.choices, a.choices_sha256)
    return common


def main(argv=None):
    parser = profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=profile._Parser)
    functions = {'roster': (roster_preview, ROSTER_PIN),
                 'scope': (scope_preview, SCOPE_PIN),
                 'result': (result_preview, RESULT_PIN)}
    for family in functions:
        for operation in ('preview', 'export', 'verify', 'page'):
            p = sub.add_parser(family + '-' + operation, allow_abbrev=False)
            _flags(p)
            if family == 'scope':
                p.add_argument('--difference', action='append', required=True)
            if family == 'result':
                p.add_argument('--scope', type=Path, required=True)
                p.add_argument('--scope-bytes-sha256', required=True)
                p.add_argument('--choices', type=Path, required=True)
                p.add_argument('--choices-sha256', required=True)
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
        args = _arguments(a, family)
        if operation in ('export', 'verify'):
            value = retain(function, args, key, target=a.output, expected=a.expected_sha256,
                           verify=operation == 'verify', confirmed=True)
        else:
            value = function(*args, confirmed=True)
        if operation == 'page':
            require(a.show_private_json, 'Explicit private page disclosure required')
            value = page(value, a.review_sha256, family, a.offset, a.limit)
            key = PAGE_PIN
        print(canonical(value).decode('ascii') if a.show_private_json else value[key])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private branch review refused; inspect exact comparison, scope and choices.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
