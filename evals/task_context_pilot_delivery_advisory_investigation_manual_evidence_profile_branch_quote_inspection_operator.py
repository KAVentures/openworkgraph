"""Record explicit selection of private literal-quote occurrences.

A selection is a person's choice of intervals for local inspection,
not a claim that the model intended the chosen occurrence or that
the quote supports any statement. A unique literal occurrence is
never selected automatically. Unretained occurrences cannot be
selected; their exact original counts remain visible.
"""
from collections import Counter, defaultdict
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_quote_provenance_operator as provenance
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_analysis_handoff_operator as handoff
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_analysis_return_operator as returned
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_operator as review
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

PREFIX = provenance.PREFIX + '-inspection'
ROSTER = PREFIX + '-roster.v1'
ROSTER_PIN = 'branch_quote_inspection_roster_sha256'
CHOICES = PREFIX + '-choices.v1'
FORMAT = PREFIX + '-summary.v1'
PIN = 'branch_quote_inspection_sha256'
PAGE = PREFIX + '-page.v1'
PAGE_PIN = 'branch_quote_inspection_page_sha256'
STATES = ('not_selected', 'selected_for_local_inspection')
MAX_CHOICES_BYTES = 512 * 1024
MAX_BYTES = 4 * 1024 * 1024
MAX_SELECTED_OCCURRENCES = 256
FALSE_FIELDS = (*provenance.FALSE_FIELDS,
                'human_inspection_completion_verified',
                'selection_is_human_semantic_approval',
                'selected_occurrence_is_model_intention',
                'selected_source_bytes_independently_reviewed',
                'source_disclosure_authorized')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _seal(value, key):
    value[key] = digest(value)
    require(len(canonical(value)) <= MAX_BYTES, 'Private quote inspection exceeds byte budget')
    return value


def _check(value, expected, key, format_name):
    require(type(value) is dict and matrix.pin(expected),
            'Exact private quote inspection and independently retained digest required')
    body = dict(value)
    actual = body.pop(key, None)
    require(actual == expected and digest(body) == expected
            and body.get('format') == format_name
            and all(body.get(field) is False for field in FALSE_FIELDS)
            and len(canonical(value)) <= MAX_BYTES,
            'Exact nonauthorizing private quote inspection object required')
    return value


def roster(report, report_pin):
    provenance._check(report, report_pin, provenance.PIN, provenance.FORMAT)
    rows = []
    population = report['citations']
    require(isinstance(population, list)
            and len(population) == report['citation_count']
            and len(population) <= handoff.MAX_OUTPUT_CLAIMS * returned.MAX_CITATIONS,
            'Exact bounded citation occurrence roster required')
    for ordinal, row in enumerate(population, 1):
        require(row['citation_reference'] == 'T%04d' % ordinal
                and row['model_intended_occurrence_inferred'] is False
                and row['citation_semantic_support_verified'] is False,
                'Exact nonauthorizing citation identity required')
        occurrences = row['occurrences']
        require(isinstance(occurrences, list)
                and 0 < len(occurrences) == row['retained_occurrence_count'] <= provenance.MAX_PER_CITATION
                and row['literal_occurrence_count'] == len(occurrences) + row['omitted_occurrence_count'],
                'Exact bounded retained occurrence population required')
        occurrence_rows = []
        for i, occurrence in enumerate(occurrences, 1):
            require(occurrence['occurrence_ordinal'] == i
                    and occurrence['kind'] in provenance.KINDS
                    and occurrence['model_intended_occurrence_inferred'] is False
                    and occurrence['citation_semantic_support_verified'] is False,
                    'Exact nonauthorizing retained occurrence required')
            occurrence_rows.append({
                'occurrence_ordinal': i,
                'private_occurrence_row_sha256': digest(occurrence),
                'candidate_start_byte': occurrence['candidate_start_byte'],
                'candidate_end_byte_exclusive': occurrence['candidate_end_byte_exclusive'],
                'kind': occurrence['kind'],
                'copied_source_byte_count': occurrence['copied_source_byte_count'],
                'inserted_marker_byte_count': occurrence['inserted_marker_byte_count'],
                'default_selected': False,
            })
        rows.append({
            'citation_reference': row['citation_reference'],
            'private_citation_row_sha256': digest(row),
            'claim_reference': row['claim_reference'],
            'portable_reference': row['portable_reference'],
            'candidate_reference': row['candidate_reference'],
            'original_excerpt_reference': row['original_excerpt_reference'],
            'original_artifact_ordinal': row['original_artifact_ordinal'],
            'literal_occurrence_count': row['literal_occurrence_count'],
            'retained_occurrence_count': len(occurrence_rows),
            'unretained_occurrence_count': row['omitted_occurrence_count'],
            'unique_literal_occurrence': row['unique_literal_occurrence'],
            'occurrences': occurrence_rows,
        })
    return _seal({
        'format': ROSTER,
        'branch_analysis_quote_provenance_sha256': report_pin,
        'branch_followup_analysis_return_sha256': report['branch_followup_analysis_return_sha256'],
        'portable_request_bytes_sha256': report['portable_request_bytes_sha256'],
        'response_outcome': report['response_outcome'],
        'claim_count': report['claim_count'],
        'citation_count': len(rows),
        'literal_occurrence_count': report['literal_occurrence_count'],
        'retained_occurrence_count': report['retained_occurrence_count'],
        'unretained_occurrence_count': report['omitted_occurrence_count'],
        'original_artifact_count': report['original_artifact_count'],
        'original_material_byte_count': report['original_material_byte_count'],
        'selected_candidate_count': report['selected_candidate_count'],
        'omitted_candidate_count': report['omitted_candidate_count'],
        'rows': rows,
        'every_occurrence_initially_unselected': True,
        'private_quote_and_claim_text_excluded': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }, ROSTER_PIN)


def choices_value(value, expected, entries):
    _check(value, expected, ROSTER_PIN, ROSTER)
    require(isinstance(entries, (tuple, list)) and len(entries) == len(value['rows'])
            and bool(entries), 'One explicit choice per original citation required')
    records = []
    selected_total = 0
    for row, entry in zip(value['rows'], entries):
        require(isinstance(entry, (tuple, list)) and len(entry) == 4,
                'Exact citation reference, private row digest, state and occurrence selections required')
        ref, pin, state, selected = entry
        require(ref == row['citation_reference'] and pin == row['private_citation_row_sha256']
                and type(state) is str and state in STATES
                and isinstance(selected, (tuple, list))
                and len(selected) <= row['retained_occurrence_count'],
                'Exact ordered original citation choice required')
        require(bool(selected) == (state == 'selected_for_local_inspection'),
                'Explicit selection state must agree with selected occurrence population')
        occurrences = []
        previous = 0
        for item in selected:
            require(isinstance(item, (list, tuple)) and len(item) == 2,
                    'Explicit occurrence ordinal and exact private row digest required')
            ordinal, occurrence_pin = item
            ordinal = matrix.integer(ordinal, 1, row['retained_occurrence_count'])
            require(ordinal > previous
                    and occurrence_pin == row['occurrences'][ordinal - 1]['private_occurrence_row_sha256'],
                    'Distinct ordered exact retained occurrence identities required')
            previous = ordinal
            occurrences.append({'occurrence_ordinal': ordinal,
                                'private_occurrence_row_sha256': occurrence_pin})
        selected_total += len(occurrences)
        require(selected_total <= MAX_SELECTED_OCCURRENCES,
                'Explicit selected occurrence population exceeds inspection budget')
        records.append({'citation_reference': ref, 'private_citation_row_sha256': pin,
                        'state': state, 'selected_occurrences': occurrences})
    result = {'format': CHOICES, 'branch_quote_inspection_roster_sha256': expected,
              'choices': records}
    require(len(canonical(result)) <= MAX_CHOICES_BYTES, 'Private inspection choices exceed byte budget')
    return result


def validate_choices(value, roster_pin, choices, expected):
    require(matrix.pin(expected) and digest(choices) == expected
            and len(canonical(choices)) <= MAX_CHOICES_BYTES,
            'Independently retained private inspection choices digest required')
    matrix.exact(choices, ('format', 'branch_quote_inspection_roster_sha256', 'choices'))
    require(choices['format'] == CHOICES
            and choices['branch_quote_inspection_roster_sha256'] == roster_pin
            and isinstance(choices['choices'], list),
            'Exact private citation roster binding required')
    entries = []
    for row in choices['choices']:
        matrix.exact(row, ('citation_reference', 'private_citation_row_sha256',
                           'state', 'selected_occurrences'))
        require(isinstance(row['selected_occurrences'], list), 'Explicit occurrence choices required')
        selected = []
        for occurrence in row['selected_occurrences']:
            matrix.exact(occurrence, ('occurrence_ordinal', 'private_occurrence_row_sha256'))
            selected.append((occurrence['occurrence_ordinal'], occurrence['private_occurrence_row_sha256']))
        entries.append((row['citation_reference'], row['private_citation_row_sha256'],
                        row['state'], selected))
    require(choices_value(value, roster_pin, entries) == choices,
            'Exact ordered complete private inspection choices required')
    return choices


def _bounds(rows):
    return [(row['start_byte'], row['end_byte_exclusive']) for row in rows]


def _interval_rows(intervals):
    return [{'start_byte': start, 'end_byte_exclusive': end} for start, end in intervals]


def _coverage(report, selected):
    source_intervals = defaultdict(list)
    candidate_intervals = defaultdict(list)
    copied_candidate_intervals = defaultdict(list)
    marker_candidate_intervals = defaultdict(list)
    for citation, occurrence in selected:
        artifact = citation['original_artifact_ordinal']
        ref = citation['portable_reference']
        candidate_intervals[ref].append((occurrence['candidate_start_byte'],
                                         occurrence['candidate_end_byte_exclusive']))
        for segment in occurrence['segments']:
            pair = (segment['candidate_start_byte'], segment['candidate_end_byte_exclusive'])
            if segment['kind'] == 'copied_source_bytes':
                source_intervals[artifact].append((segment['source_start_byte'],
                                                   segment['source_end_byte_exclusive']))
                copied_candidate_intervals[ref].append(pair)
            else:
                require(segment['kind'] == 'inserted_mask_marker'
                        and segment['source_start_byte'] is None
                        and segment['source_end_byte_exclusive'] is None,
                        'Inserted marker must never acquire original source coordinates')
                marker_candidate_intervals[ref].append(pair)
    source_rows = []
    for row in report['source_coverage']:
        ordinal = row['artifact_ordinal']
        selected_ranges = provenance.interval_union(source_intervals[ordinal])
        prior_ranges = _bounds(row['retained_quote_copied_source_intervals'])
        require(provenance._contains(prior_ranges, selected_ranges),
                'Explicit selected source intervals must be contained in retained quote union')
        size = provenance.interval_bytes(selected_ranges)
        source_rows.append({
            'artifact_ordinal': ordinal,
            'request_reference': row['request_reference'],
            'original_artifact_byte_count': row['original_artifact_byte_count'],
            'selected_excerpt_source_byte_count': row['selected_excerpt_source_byte_count'],
            'portable_copied_source_byte_count': row['portable_copied_source_byte_count'],
            'retained_quote_distinct_copied_source_byte_count': row['retained_quote_distinct_copied_source_byte_count'],
            'inspection_selected_distinct_source_byte_count': size,
            'retained_quote_source_bytes_outside_inspection_selection':
                row['retained_quote_distinct_copied_source_byte_count'] - size,
            'original_source_bytes_outside_inspection_selection': row['original_artifact_byte_count'] - size,
            'inspection_selected_source_intervals': _interval_rows(selected_ranges),
            'source_truth_verified': False,
        })
    candidate_rows = []
    for row in report['candidate_coverage']:
        ref = row['portable_reference']
        all_ranges = provenance.interval_union(candidate_intervals[ref])
        copied = provenance.interval_union(copied_candidate_intervals[ref])
        markers = provenance.interval_union(marker_candidate_intervals[ref])
        size = provenance.interval_bytes(all_ranges)
        copied_size, marker_size = provenance.interval_bytes(copied), provenance.interval_bytes(markers)
        require(provenance._contains(_bounds(row['retained_quote_candidate_intervals']), all_ranges)
                and size == copied_size + marker_size,
                'Explicit candidate inspection union must preserve copied/marker coverage')
        candidate_rows.append({
            'portable_reference': ref,
            'candidate_reference': row['candidate_reference'],
            'original_excerpt_reference': row['original_excerpt_reference'],
            'candidate_text_byte_count': row['candidate_text_byte_count'],
            'retained_quote_distinct_candidate_byte_count': row['retained_quote_distinct_candidate_byte_count'],
            'inspection_selected_distinct_candidate_byte_count': size,
            'inspection_selected_distinct_copied_byte_count': copied_size,
            'inspection_selected_distinct_marker_byte_count': marker_size,
            'retained_quote_candidate_bytes_outside_inspection_selection':
                row['retained_quote_distinct_candidate_byte_count'] - size,
            'candidate_bytes_outside_inspection_selection': row['candidate_text_byte_count'] - size,
            'inspection_selected_candidate_intervals': _interval_rows(all_ranges),
            'semantic_relevance_verified': False,
        })
    return source_rows, candidate_rows


def project(report, report_pin, value, roster_pin, choices, choices_pin):
    provenance._check(report, report_pin, provenance.PIN, provenance.FORMAT)
    _check(value, roster_pin, ROSTER_PIN, ROSTER)
    require(roster(report, report_pin) == value, 'Original exact inspection roster changed')
    validate_choices(value, roster_pin, choices, choices_pin)
    states = Counter(row['state'] for row in choices['choices'])
    selected = []
    rows = []
    kind_counts = Counter()
    claim_counts = Counter()
    candidate_counts = Counter()
    for citation, choice in zip(report['citations'], choices['choices']):
        chosen = []
        for item in choice['selected_occurrences']:
            occurrence = citation['occurrences'][item['occurrence_ordinal'] - 1]
            require(digest(occurrence) == item['private_occurrence_row_sha256'],
                    'Exact chosen original occurrence changed')
            selected.append((citation, occurrence))
            chosen.append(occurrence)
            kind_counts[occurrence['kind']] += 1
            claim_counts[citation['claim_reference']] += 1
            candidate_counts[citation['portable_reference']] += 1
        rows.append({
            'citation_reference': citation['citation_reference'],
            'claim_reference': citation['claim_reference'],
            'portable_reference': citation['portable_reference'],
            'original_artifact_ordinal': citation['original_artifact_ordinal'],
            'state': choice['state'],
            'literal_occurrence_count': citation['literal_occurrence_count'],
            'retained_occurrence_count': citation['retained_occurrence_count'],
            'unretained_occurrence_count': citation['omitted_occurrence_count'],
            'inspection_selected_occurrence_count': len(chosen),
            'retained_unselected_occurrence_count': citation['retained_occurrence_count'] - len(chosen),
            'selected_occurrence_ordinals': [item['occurrence_ordinal'] for item in chosen],
            'selected_occurrence_kind_counts': {
                kind: sum(item['kind'] == kind for item in chosen) for kind in provenance.KINDS},
            'model_intended_occurrence_inferred': False,
            'citation_semantic_support_verified': False,
        })
    source_coverage, candidate_coverage = _coverage(report, selected)
    selected_count = len(selected)
    require(selected_count == sum(row['inspection_selected_occurrence_count'] for row in rows)
            and selected_count <= report['retained_occurrence_count']
            and len(rows) == report['citation_count'],
            'Exact complete inspection selection denominators required')
    return _seal({
        'format': FORMAT,
        'branch_analysis_quote_provenance_sha256': report_pin,
        'branch_quote_inspection_roster_sha256': roster_pin,
        'private_inspection_choices_bytes_sha256': choices_pin,
        'branch_followup_analysis_return_sha256': report['branch_followup_analysis_return_sha256'],
        'portable_request_bytes_sha256': report['portable_request_bytes_sha256'],
        'response_outcome': report['response_outcome'],
        'claim_count': report['claim_count'],
        'citation_count': report['citation_count'],
        'selected_candidate_count': report['selected_candidate_count'],
        'omitted_candidate_count': report['omitted_candidate_count'],
        'literal_occurrence_count': report['literal_occurrence_count'],
        'retained_occurrence_count': report['retained_occurrence_count'],
        'unretained_occurrence_count': report['omitted_occurrence_count'],
        'inspection_selected_occurrence_count': selected_count,
        'retained_unselected_occurrence_count': report['retained_occurrence_count'] - selected_count,
        'citations_selected_for_inspection_count': states['selected_for_local_inspection'],
        'citations_not_selected_count': states['not_selected'],
        'selected_occurrence_kind_counts': {kind: kind_counts[kind] for kind in provenance.KINDS},
        'original_material_byte_count': report['original_material_byte_count'],
        'retained_quote_distinct_copied_source_byte_count': report['retained_quote_distinct_copied_source_byte_count'],
        'inspection_selected_distinct_source_byte_count': sum(
            row['inspection_selected_distinct_source_byte_count'] for row in source_coverage),
        'inspection_selected_distinct_candidate_byte_count': sum(
            row['inspection_selected_distinct_candidate_byte_count'] for row in candidate_coverage),
        'inspection_selected_distinct_marker_byte_count': sum(
            row['inspection_selected_distinct_marker_byte_count'] for row in candidate_coverage),
        'citations': rows,
        'claims': [{
            'claim_reference': row['claim_reference'],
            'kind': row['kind'],
            'citation_count': row['citation_count'],
            'inspection_selected_occurrence_count': claim_counts[row['claim_reference']],
            'claim_truth_verified': False,
        } for row in report['claims']],
        'evidence': [{
            'portable_reference': row['portable_reference'],
            'citation_count': row['citation_count'],
            'inspection_selected_occurrence_count': candidate_counts[row['portable_reference']],
            'semantic_relevance_verified': False,
        } for row in report['evidence']],
        'source_coverage': source_coverage,
        'candidate_coverage': candidate_coverage,
        'every_citation_has_explicit_selection_state': True,
        'selection_is_not_inspection_completion': True,
        'selected_intervals_are_distinct_unions_not_semantic_coverage': True,
        'private_quote_claim_and_original_text_excluded': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }, PIN)


@replay.unchanged_sources
def _material(args, report_path, report_pin, extras=()):
    require(isinstance(args, (tuple, list)) and len(args) == 4 and matrix.pin(report_pin),
            'Exact retained quote provenance bindings required')
    report_path = review._path(report_path)
    protected = [report_path, *map(review._path, extras)]
    operator._separate(protected)
    report = provenance.preview(*args, confirmed=True, extras=protected)
    require(report[provenance.PIN] == report_pin, 'Original exact retained quote provenance changed')
    raw = canonical(report)
    reviewop._repeat(report_path, raw, provenance.MAX_BYTES)
    return report, report_path, raw


def roster_preview(*args, confirmed=False, target=None):
    require(confirmed is True, 'Explicit local quote inspection confirmation required')
    report, path, raw = _material(*args, extras=[target] if target is not None else [])
    result = roster(report, report[provenance.PIN])
    reviewop._repeat(path, raw, provenance.MAX_BYTES)
    return result


def result_preview(args, report_path, report_pin, choices_path, choices_pin, *,
                   confirmed=False, target=None, extras=()):
    require(confirmed is True, 'Explicit local quote inspection choice confirmation required')
    choices_path = review._path(choices_path)
    choices_raw, choices = reviewop._read(choices_path, choices_pin, MAX_CHOICES_BYTES)
    extras = [choices_path, *map(review._path, extras)] + ([target] if target is not None else [])
    report, path, raw = _material(args, report_path, report_pin, extras=extras)
    value = roster(report, report_pin)
    result = project(report, report_pin, value, value[ROSTER_PIN], choices, choices_pin)
    reviewop._repeat(path, raw, provenance.MAX_BYTES)
    reviewop._repeat(choices_path, choices_raw, MAX_CHOICES_BYTES)
    return result


def retain(function, args, key, *, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected),
            'Explicit local quote inspection and independently retained preview required')
    target = review._path(target)
    result = function(*args, confirmed=True, target=target)
    require(result[key] == expected, 'Original exact quote inspection preview changed')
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
        require(family in ('claims', 'citations', 'evidence', 'source_coverage', 'candidate_coverage'),
                'Explicit private inspection page family required')
        rows = value[family]
    require(isinstance(rows, list) and len(rows) <= handoff.MAX_OUTPUT_CLAIMS * returned.MAX_CITATIONS,
            'Exact bounded private inspection population required')
    matrix.integer(offset, 0, len(rows))
    matrix.integer(limit, 1, 100)
    end = min(offset + limit, len(rows))
    return _seal({
        'format': PAGE,
        'inspection_family': family, 'inspection_sha256': expected,
        'branch_analysis_quote_provenance_sha256': value['branch_analysis_quote_provenance_sha256'],
        'branch_followup_analysis_return_sha256': value['branch_followup_analysis_return_sha256'],
        'offset': offset, 'limit': limit,
        'original_row_count': len(rows), 'returned_row_count': end - offset,
        'remaining_row_count': len(rows) - end,
        'next_offset': end if end < len(rows) else None,
        'claim_count': value['claim_count'],
        'citation_count': value['citation_count'],
        'literal_occurrence_count': value['literal_occurrence_count'],
        'retained_occurrence_count': value['retained_occurrence_count'],
        'unretained_occurrence_count': value['unretained_occurrence_count'],
        'inspection_selected_occurrence_count': value.get('inspection_selected_occurrence_count'),
        'retained_unselected_occurrence_count': value.get('retained_unselected_occurrence_count'),
        'original_material_byte_count': value['original_material_byte_count'],
        'inspection_selected_distinct_source_byte_count': value.get('inspection_selected_distinct_source_byte_count'),
        'rows': rows[offset:end],
        **dict.fromkeys(FALSE_FIELDS, False),
    }, PAGE_PIN)


def _flags(p, family):
    provenance._flags(p)
    p.add_argument('--retained-quote-provenance', type=Path, required=True)
    p.add_argument('--quote-provenance-sha256', required=True)
    p.add_argument('--confirm-local-quote-inspection', action='store_true', required=True)
    if family == 'result':
        p.add_argument('--quote-inspection-choices', type=Path, required=True)
        p.add_argument('--quote-inspection-choices-sha256', required=True)


def _arguments(a, family):
    args = (provenance._arguments(a), a.retained_quote_provenance, a.quote_provenance_sha256)
    if family == 'result':
        args = (*args, a.quote_inspection_choices, a.quote_inspection_choices_sha256)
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
                p.add_argument('--inspection-sha256', required=True)
                p.add_argument('--offset', type=int, default=0)
                p.add_argument('--limit', type=int, default=10)
                if family == 'result':
                    p.add_argument('--family', choices=('claims', 'citations', 'evidence',
                                                       'source_coverage', 'candidate_coverage'), required=True)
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
            require(a.show_private_json, 'Explicit private quote inspection page disclosure required')
            value = page(value, a.inspection_sha256, 'roster' if family == 'roster' else a.family,
                         a.offset, a.limit)
            key = PAGE_PIN
        print(canonical(value).decode('ascii') if a.show_private_json else value[key])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private quote inspection refused; inspect exact provenance and explicit choices.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
