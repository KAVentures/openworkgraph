"""Compare explicitly retained human review observations of one exact branch report.

Observation order is supplied, not time or reviewer identity. Each result
replays the original private tree and scoped choices. Overlap and changed
dispositions are descriptive; no review is preferred, merged or promoted.
"""
from pathlib import Path
from collections import Counter

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_operator as review
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_operator as comparison
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

INDEX = review.PREFIX + '-observations-index.v1'
FORMAT = review.PREFIX + '-observations.v1'
PIN = 'branch_review_observations_sha256'
PAGE = review.PREFIX + '-observations-page.v1'
PAGE_PIN = 'branch_review_observations_page_sha256'
MAX_OBSERVATIONS = 12
MAX_INDEX_BYTES = 256 * 1024
MAX_BYTES = 4 * 1024 * 1024
FAMILIES = ('observations', 'difference_rows', 'adjacent_pairs')
FIELDS = ('ordinal', 'scope_path', 'scope_bytes_sha256', 'choices_path',
          'choices_bytes_sha256', 'result_path', 'result_sha256')
FALSE_FIELDS = (*review.FALSE_FIELDS, 'chronological_order_verified',
                'independent_reviewers_verified', 'latest_observation_preferred',
                'dispositions_combined', 'human_agreement_is_source_truth',
                'review_progress_inferred', 'atomic_source_snapshot_verified')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def index(comparison_pin, entries):
    require(matrix.pin(comparison_pin) and isinstance(entries, (tuple, list))
            and 2 <= len(entries) <= MAX_OBSERVATIONS,
            'Explicit bounded review observation population required')
    rows = []
    for ordinal, entry in enumerate(entries, 1):
        require(isinstance(entry, (tuple, list)) and len(entry) == 6,
                'Exact scope, choices and result path and independent pins required')
        scope, scope_pin, choices, choices_pin, result, result_pin = entry
        rows.append(dict(zip(FIELDS, (ordinal, str(scope), scope_pin, str(choices),
                                     choices_pin, str(result), result_pin))))
    value = {'format': INDEX, 'branch_comparison_sha256': comparison_pin, 'observations': rows}
    validate_index(value, digest(value), comparison_pin)
    return value


def validate_index(value, expected, comparison_pin):
    matrix.exact(value, ('format', 'branch_comparison_sha256', 'observations'))
    require(matrix.pin(expected) and digest(value) == expected
            and value['format'] == INDEX and matrix.pin(comparison_pin)
            and value['branch_comparison_sha256'] == comparison_pin
            and isinstance(value['observations'], list)
            and 2 <= len(value['observations']) <= MAX_OBSERVATIONS
            and len(canonical(value)) <= MAX_INDEX_BYTES,
            'Exact bounded private observation index required')
    entries, paths, result_pins = [], [], set()
    for ordinal, row in enumerate(value['observations'], 1):
        matrix.exact(row, FIELDS)
        require(matrix.integer(row['ordinal'], 1, MAX_OBSERVATIONS) == ordinal
                and all(matrix.pin(row[field]) for field in
                        ('scope_bytes_sha256', 'choices_bytes_sha256', 'result_sha256'))
                and row['result_sha256'] not in result_pins,
                'Distinct retained exact observation identities required')
        result_pins.add(row['result_sha256'])
        scope = review._path(row['scope_path'])
        choices = review._path(row['choices_path'])
        result = review._path(row['result_path'])
        paths.extend((scope, choices, result))
        entries.append((scope, row['scope_bytes_sha256'], choices,
                        row['choices_bytes_sha256'], result, row['result_sha256']))
    # Distinct retained private inputs per observation avoid inadvertently
    # treating the same submitted file as an independent observation.
    operator._separate(paths)
    return entries, paths


def _population(roster, roster_pin, supplied):
    review._check(roster, roster_pin, review.ROSTER_PIN, review.ROSTER)
    require(isinstance(supplied, (tuple, list)) and 2 <= len(supplied) <= MAX_OBSERVATIONS,
            'Explicit bounded original review population required')
    values, pins = [], set()
    for ordinal, entry in enumerate(supplied, 1):
        require(isinstance(entry, (tuple, list)) and len(entry) == 6,
                'Exact scope, choices and result objects with pins required')
        scope, scope_pin, choices, choices_pin, result, result_pin = entry
        require(matrix.pin(scope_pin) and digest(scope) == scope_pin,
                'Exact full canonical scope bytes digest required')
        review._check(result, result_pin, review.RESULT_PIN, review.RESULT)
        require(result_pin not in pins, 'Repeated retained review identity refused')
        pins.add(result_pin)
        exact = review.result(roster, roster_pin, scope, scope[review.SCOPE_PIN],
                              choices, choices_pin)
        require(exact == result, 'Retained result differs from original exact scoped choices')
        states = {row['reference']: row['state'] for row in result['reviewed_rows']}
        require(len(states) == result['selected_difference_row_count'],
                'Exact result row membership required')
        values.append((ordinal, result, states))
    return values


def _difference_rows(roster, values):
    rows = []
    for row in roster['rows']:
        ref = row['reference']
        memberships = [{'observation_ordinal': ordinal, 'state': states.get(ref)}
                       for ordinal, _, states in values]
        selected = [item for item in memberships if item['state'] is not None]
        recorded = [item for item in selected if item['state'] != 'unreviewed']
        states = Counter(item['state'] for item in selected)
        rows.append({
            'reference': ref,
            'comparison_row_sha256': row['comparison_row_sha256'],
            'kind': row['kind'],
            'observation_memberships': memberships,
            'selected_observation_count': len(selected),
            'omitted_observation_count': len(values) - len(selected),
            'recorded_disposition_observation_count': len(recorded),
            'explicitly_unreviewed_observation_count': states['unreviewed'],
            'disposition_counts': {state: states[state] for state in review.STATES},
            'different_recorded_dispositions': len({item['state'] for item in recorded}) > 1,
            'all_observations_recorded_same_disposition': (
                len(recorded) == len(values) and len({item['state'] for item in recorded}) == 1),
            'preferred_disposition_selected': False,
        })
    return rows


def _pairs(values):
    rows = []
    for left, right in zip(values, values[1:]):
        a, _, astates = left
        b, _, bstates = right
        shared = sorted(set(astates) & set(bstates))
        a_only = sorted(set(astates) - set(bstates))
        b_only = sorted(set(bstates) - set(astates))
        equal, changed, both_unreviewed, newly_recorded, no_longer_recorded = [], [], [], [], []
        for ref in shared:
            x, y = astates[ref], bstates[ref]
            if x == y == 'unreviewed':
                both_unreviewed.append(ref)
            elif x == 'unreviewed':
                newly_recorded.append(ref)
            elif y == 'unreviewed':
                no_longer_recorded.append(ref)
            elif x == y:
                equal.append(ref)
            else:
                changed.append(ref)
        rows.append({
            'left_observation_ordinal': a,
            'right_observation_ordinal': b,
            'shared_selected_row_count': len(shared),
            'left_only_references': a_only,
            'right_only_references': b_only,
            'equal_recorded_references': equal,
            'changed_recorded_references': changed,
            'both_explicitly_unreviewed_references': both_unreviewed,
            'left_unreviewed_right_recorded_references': newly_recorded,
            'left_recorded_right_unreviewed_references': no_longer_recorded,
            'omission_is_not_unreviewed_or_declined': True,
            'chronological_progress_verified': False,
        })
    return rows


def project(roster, roster_pin, index_pin, supplied):
    require(matrix.pin(index_pin), 'Independent private observation index pin required')
    values = _population(roster, roster_pin, supplied)
    differences = _difference_rows(roster, values)
    observations = [{
        'observation_ordinal': ordinal,
        'review_result_sha256': result[review.RESULT_PIN],
        'scope_sha256': result['branch_review_scope_sha256'],
        'selected_row_count': len(states),
        'omitted_row_count': result['omitted_difference_row_count'],
        'disposition_counts': result['disposition_counts'],
        'recorded_disposition_count': result['disposition_recorded_count'],
        'explicitly_unreviewed_count': result['explicitly_unreviewed_count'],
    } for ordinal, result, states in values]
    result = {
        'format': FORMAT,
        'private_observation_index_sha256': index_pin,
        'branch_comparison_sha256': roster['branch_comparison_sha256'],
        'branch_review_roster_sha256': roster_pin,
        'supplied_observation_count': len(values),
        'original_difference_row_count': len(differences),
        'selected_row_membership_count': sum(row['selected_row_count'] for row in observations),
        'recorded_disposition_membership_count': sum(row['recorded_disposition_count'] for row in observations),
        'rows_selected_at_least_once': sum(row['selected_observation_count'] > 0 for row in differences),
        'rows_recorded_at_least_once': sum(row['recorded_disposition_observation_count'] > 0 for row in differences),
        'rows_with_different_recorded_dispositions': sum(row['different_recorded_dispositions'] for row in differences),
        'rows_with_same_recorded_disposition_in_every_observation': sum(
            row['all_observations_recorded_same_disposition'] for row in differences),
        'observations': observations,
        'difference_rows': differences,
        'adjacent_pairs': _pairs(values),
        'all_supplied_review_results_reproduced': True,
        'supplied_order_is_not_chronology': True,
        'private_reasons_disclosed': False,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private review observations exceed byte budget')
    return result


def page(report, expected, family, offset, limit):
    body = dict(report)
    actual = body.pop(PIN, None)
    require(matrix.pin(expected) and actual == expected and digest(body) == expected
            and body['format'] == FORMAT and all(body.get(field) is False for field in FALSE_FIELDS),
            'Exact nonauthorizing observations report required')
    require(family in FAMILIES, 'Explicit observations page family required')
    rows = report[family]
    require(isinstance(rows, list) and len(rows) <= review.MAX_ROWS,
            'Bounded observation report row population required')
    matrix.integer(offset, 0, len(rows))
    matrix.integer(limit, 1, 100)
    end = min(offset + limit, len(rows))
    result = {
        'format': PAGE,
        'branch_review_observations_sha256': expected,
        'branch_comparison_sha256': report['branch_comparison_sha256'],
        'family': family,
        'offset': offset, 'limit': limit,
        'original_row_count': len(rows),
        'returned_row_count': end - offset,
        'remaining_row_count': len(rows) - end,
        'next_offset': end if end < len(rows) else None,
        'supplied_observation_count': report['supplied_observation_count'],
        'original_difference_row_count': report['original_difference_row_count'],
        'rows': rows[offset:end],
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PAGE_PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private observations page exceeds byte budget')
    return result


def preview(args, comparison_path, comparison_pin, index_path, index_pin, *,
            confirmed=False, target=None):
    require(confirmed is True, 'Explicit private local observations confirmation required')
    index_path = review._path(index_path)
    raw_index, value = reviewop._read(index_path, index_pin, MAX_INDEX_BYTES)
    entries, paths = validate_index(value, index_pin, comparison_pin)
    extras = [index_path, *paths] + ([target] if target is not None else [])
    exact_comparison = review._base(args, comparison_path, comparison_pin, extras)
    roster = review.roster(exact_comparison, comparison_pin)
    supplied, originals = [], []
    for scope_path, scope_pin, choices_path, choices_pin, result_path, result_pin in entries:
        scope_raw, scope = review._read(scope_path, scope_pin)
        choices_raw, choices = review._read(choices_path, choices_pin)
        exact = review.result(roster, roster[review.ROSTER_PIN], scope,
                              scope[review.SCOPE_PIN], choices, choices_pin)
        require(exact[review.RESULT_PIN] == result_pin, 'Original review result changed')
        result_raw = canonical(exact)
        reviewop._repeat(result_path, result_raw, review.MAX_BYTES)
        supplied.append((scope, scope_pin, choices, choices_pin, exact, result_pin))
        originals.extend(((scope_path, scope_raw), (choices_path, choices_raw), (result_path, result_raw)))
    report = project(roster, roster[review.ROSTER_PIN], index_pin, supplied)
    for path, raw in originals:
        reviewop._repeat(path, raw, review.MAX_BYTES)
    reviewop._repeat(index_path, raw_index, MAX_INDEX_BYTES)
    reviewop._repeat(review._path(comparison_path), canonical(exact_comparison), comparison.MAX_BYTES)
    return report


def retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent observation preview pin required')
    target = review._path(target)
    report = preview(*args, confirmed=True, target=target)
    require(report[PIN] == expected, 'Original private observation preview changed')
    raw = canonical(report)
    if not verify:
        operator._save(target, raw, MAX_BYTES)
    reviewop._repeat(target, raw, MAX_BYTES)
    return report


def main(argv=None):
    parser = profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=profile._Parser)
    for operation in ('preview', 'export', 'verify', 'page'):
        p = sub.add_parser(operation, allow_abbrev=False)
        review._flags(p)
        p.add_argument('--observation-index', type=Path, required=True)
        p.add_argument('--observation-index-sha256', required=True)
        if operation in ('export', 'verify'):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
        if operation == 'page':
            p.add_argument('--observations-sha256', required=True)
            p.add_argument('--family', choices=FAMILIES, required=True)
            p.add_argument('--offset', type=int, default=0)
            p.add_argument('--limit', type=int, default=20)
    a = parser.parse_args(argv)
    args = (*review._arguments(a, 'roster'), a.observation_index, a.observation_index_sha256)
    try:
        if a.operation in ('export', 'verify'):
            result = retain(*args, target=a.output, expected=a.expected_sha256,
                            verify=a.operation == 'verify', confirmed=True)
        else:
            result = preview(*args, confirmed=True)
        key = PIN
        if a.operation == 'page':
            require(a.show_private_json, 'Explicit private page disclosure required')
            result = page(result, a.observations_sha256, a.family, a.offset, a.limit)
            key = PAGE_PIN
        print(canonical(result).decode('ascii') if a.show_private_json else result[key])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private review observations refused; inspect exact index, scopes and results.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
