"""Exact multi-snapshot retained-byte membership, not agreement.

Partition retained original quote coordinates into disjoint byte groups
according to the explicit selection artifacts supplied in a private
comparison. This extends pairwise overlap without inferring reviewer
identity, independent votes, chronology, completion or semantic support.

The denominator is the retained literal quote union, not the entire
original artifact or unretained matches. Missing selection artifacts are
not counted as empty selections. Inserted marker candidate bytes remain
separate from copied source bytes. No coordinates or text are exported.

The CLI first reproduces the full original comparison and each ledger.
"""
from collections import Counter, defaultdict
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_operator as comparison
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_quote_provenance_operator as provenance
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_quote_context_operator as context
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_operator as review
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

PREFIX = comparison.PREFIX + '-selection-membership'
FORMAT = PREFIX + '.v1'
PIN = 'branch_analysis_review_selection_membership_sha256'
PAGE = PREFIX + '-page.v1'
PAGE_PIN = 'branch_analysis_review_selection_membership_page_sha256'
MAX_BYTES = 16 * 1024 * 1024
MAX_SNAPSHOTS = comparison.MAX_SNAPSHOTS
MAX_SOURCE_ROWS = 128
MAX_CANDIDATE_ROWS = 64
FAMILIES = ('snapshots', 'sources', 'candidates', 'populations')
KINDS = ('source', 'candidate', 'copied_candidate', 'marker_candidate')
FALSE_FIELDS = tuple(dict.fromkeys((*comparison.FALSE_FIELDS,
    'selection_frequency_is_reviewer_agreement',
    'selection_frequency_is_semantic_support',
    'missing_selection_counted_as_empty',
    'unretained_matches_assigned_coordinates',
    'retained_byte_membership_is_workflow_completion',
    'selection_frequency_is_priority',
    'membership_report_is_approval',
)))
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _seal(value, key):
    value[key] = digest(value)
    require(0 < len(canonical(value)) <= MAX_BYTES, 'Private membership report exceeds byte budget')
    return value


def _check(value, expected, key, format_name):
    require(type(value) is dict and matrix.pin(expected),
            'Exact private membership report and independent digest required')
    body = dict(value)
    actual = body.pop(key, None)
    require(actual == expected and digest(body) == expected
            and body.get('format') == format_name
            and all(body.get(field) is False for field in FALSE_FIELDS)
            and len(canonical(value)) <= MAX_BYTES,
            'Exact nonauthorizing private membership report required')
    return value


def _ordinal_population(ordinals):
    require(isinstance(ordinals, (list, tuple))
            and len(ordinals) <= MAX_SNAPSHOTS
            and all(type(n) is int and 1 <= n <= MAX_SNAPSHOTS for n in ordinals)
            and list(ordinals) == sorted(set(ordinals)),
            'Exact bounded ordered supplied selection ordinals required')
    return tuple(ordinals)


def _events(intervals, bit, events):
    for start, end in intervals:
        events[start][0] |= bit
        events[end][1] |= bit


def membership(retained, selections, supplied_ordinals):
    """Return exact membership counts for canonical retained/selected intervals.

    Bit zero is reserved for retained population membership. Other bits
    represent the actual explicitly supplied snapshot ordinals. Sweep
    events process end boundaries before start boundaries at equal
    coordinates. Intervals are canonicalized before event construction.
    Returned membership keys contain only snapshot ordinals, not offsets.
    """
    ordinals = _ordinal_population(supplied_ordinals)
    require(type(selections) is dict and set(selections) == set(ordinals),
            'Exact supplied selection interval population required')
    original = provenance.interval_union(retained)
    values = {}
    events = defaultdict(lambda: [0, 0])
    _events(original, 1, events)
    for ordinal in ordinals:
        selected = provenance.interval_union(selections[ordinal])
        require(provenance._contains(original, selected),
                'Selected intervals must remain inside exact retained quote union')
        values[ordinal] = selected
        _events(selected, 1 << ordinal, events)
    require(len(events) <= 2 * provenance.MAX_INTERVALS * (MAX_SNAPSHOTS + 1),
            'Bounded exact membership event population required')
    active, previous, counts = 0, None, Counter()
    for position in sorted(events):
        if previous is not None and position > previous and active:
            require(active & 1, 'Selection interval escaped retained original population')
            group = tuple(n for n in ordinals if active & (1 << n))
            counts[group] += position - previous
        starts, ends = events[position]
        require(active & ends == ends and (active & ~ends) & starts == 0,
                'Invalid canonical retained selection interval event')
        active = (active & ~ends) | starts
        previous = position
    require(active == 0 and sum(counts.values()) == provenance.interval_bytes(original),
            'Exact retained interval membership partition required')
    for ordinal in ordinals:
        require(sum(size for group, size in counts.items() if ordinal in group)
                == provenance.interval_bytes(values[ordinal]),
                'Exact selected snapshot byte membership denominator required')
    # No supplied selection does not mean an observed empty selection.
    return counts if ordinals else None


def _describe(retained_count, counts, ordinals):
    ordinals = _ordinal_population(ordinals)
    matrix.integer(retained_count, 0, 128 * 1024 * 1024)
    if not ordinals:
        require(counts is None, 'Missing selection population cannot produce observed membership')
        return {
            'retained_distinct_byte_count': retained_count,
            'supplied_selection_snapshot_count': 0,
            'membership_groups': None,
            'selected_snapshot_count_histogram': None,
            'selected_at_least_once_distinct_byte_count': None,
            'selected_in_every_supplied_selection_distinct_byte_count': None,
            'selected_in_no_supplied_selection_distinct_byte_count': None,
            'selected_distinct_byte_count_by_snapshot': None,
        }
    require(isinstance(counts, Counter)
            and all(type(group) is tuple and list(group) == sorted(set(group))
                    and set(group) <= set(ordinals) and type(size) is int and size > 0
                    for group, size in counts.items())
            and sum(counts.values()) == retained_count
            and len(counts) <= 2 ** len(ordinals),
            'Exact bounded positive retained byte membership groups required')
    hist = Counter()
    for group, size in counts.items():
        hist[len(group)] += size
    return {
        'retained_distinct_byte_count': retained_count,
        'supplied_selection_snapshot_count': len(ordinals),
        'membership_groups': [
            {'selected_snapshot_ordinals': list(group), 'distinct_byte_count': counts[group]}
            for group in sorted(counts, key=lambda group: (len(group), group))],
        'selected_snapshot_count_histogram': [
            {'selected_snapshot_count': k, 'distinct_byte_count': hist[k]}
            for k in range(len(ordinals) + 1)],
        'selected_at_least_once_distinct_byte_count': retained_count - hist[0],
        'selected_in_every_supplied_selection_distinct_byte_count': hist[len(ordinals)],
        'selected_in_no_supplied_selection_distinct_byte_count': hist[0],
        'selected_distinct_byte_count_by_snapshot': [
            {'snapshot_ordinal': ordinal,
             'distinct_byte_count': sum(size for group, size in counts.items() if ordinal in group)}
            for ordinal in ordinals],
    }


def _counter(description):
    groups = description['membership_groups']
    if groups is None:
        return None
    return Counter({tuple(row['selected_snapshot_ordinals']): row['distinct_byte_count']
                    for row in groups})


def _sum_descriptions(descriptions, ordinals):
    total = sum(row['retained_distinct_byte_count'] for row in descriptions)
    counts = Counter() if ordinals else None
    if counts is not None:
        for row in descriptions:
            counts.update(_counter(row))
    else:
        require(all(row['membership_groups'] is None for row in descriptions),
                'Missing selection population must remain unavailable')
    return _describe(total, counts, ordinals)


def _partition(total, copied, marker, ordinals):
    require(total['retained_distinct_byte_count'] ==
            copied['retained_distinct_byte_count'] + marker['retained_distinct_byte_count'],
            'Exact copied and marker retained byte partition required')
    if ordinals:
        require(_counter(total) == _counter(copied) + _counter(marker),
                'Exact copied and marker membership partition required')


def _original_intervals(report):
    """Reconstruct exact retained coordinate unions and verify all denominators."""
    maps = {kind: defaultdict(list) for kind in KINDS}
    for citation in report['citations']:
        artifact = citation['original_artifact_ordinal']
        ref = citation['portable_reference']
        for occurrence in citation['occurrences']:
            maps['candidate'][ref].append((occurrence['candidate_start_byte'],
                                           occurrence['candidate_end_byte_exclusive']))
            for segment in occurrence['segments']:
                interval = (segment['candidate_start_byte'], segment['candidate_end_byte_exclusive'])
                if segment['kind'] == 'copied_source_bytes':
                    maps['source'][artifact].append((segment['source_start_byte'],
                                                     segment['source_end_byte_exclusive']))
                    maps['copied_candidate'][ref].append(interval)
                else:
                    require(segment['kind'] == 'inserted_mask_marker'
                            and segment['source_start_byte'] is None
                            and segment['source_end_byte_exclusive'] is None,
                            'Inserted marker must not acquire original source coordinates')
                    maps['marker_candidate'][ref].append(interval)
    result = {kind: {} for kind in KINDS}
    for row in report['source_coverage']:
        ordinal = row['artifact_ordinal']
        union = provenance.interval_union(maps['source'][ordinal])
        require(union == [[r['start_byte'], r['end_byte_exclusive']]
                          for r in row['retained_quote_copied_source_intervals']]
                and provenance.interval_bytes(union) == row['retained_quote_distinct_copied_source_byte_count'],
                'Exact original retained source union changed')
        result['source'][ordinal] = union
    for row in report['candidate_coverage']:
        ref = row['portable_reference']
        for kind, field in (
            ('candidate', 'retained_quote_distinct_candidate_byte_count'),
            ('copied_candidate', 'retained_quote_distinct_copied_byte_count'),
            ('marker_candidate', 'retained_quote_distinct_marker_byte_count'),
        ):
            union = provenance.interval_union(maps[kind][ref])
            require(provenance.interval_bytes(union) == row[field],
                    'Exact original retained candidate union changed')
            result[kind][ref] = union
        require(result['candidate'][ref] == [[r['start_byte'], r['end_byte_exclusive']]
                                             for r in row['retained_quote_candidate_intervals']]
                and provenance.interval_bytes(result['candidate'][ref]) ==
                provenance.interval_bytes(result['copied_candidate'][ref]) +
                provenance.interval_bytes(result['marker_candidate'][ref])
                and provenance._contains(result['candidate'][ref], result['copied_candidate'][ref])
                and provenance._contains(result['candidate'][ref], result['marker_candidate'][ref]),
                'Exact original candidate copied and marker union partition required')
    return result


def _snapshot_intervals(report, compared):
    """Rebuild exact explicit selection unions from original occurrence ordinals."""
    snapshots = compared['snapshots']
    require(isinstance(snapshots, list) and 2 <= len(snapshots) <= MAX_SNAPSHOTS
            and len(snapshots) == compared['snapshot_count']
            and [row['snapshot_ordinal'] for row in snapshots] == list(range(1, len(snapshots)+1))
            and all(type(row['occurrence_selection_artifact_supplied']) is bool for row in snapshots),
            'Exact bounded original comparison snapshot population required')
    ordinals = tuple(row['snapshot_ordinal'] for row in snapshots
                     if row['occurrence_selection_artifact_supplied'])
    _ordinal_population(ordinals)
    original = report['citations']
    rows = compared['citations']
    require(isinstance(rows, list) and len(rows) == len(original)
            and [row['citation_reference'] for row in rows] ==
                [row['citation_reference'] for row in original],
            'Exact common ordered citation population required')
    snapshots_maps = {n: {kind: defaultdict(list) for kind in KINDS} for n in ordinals}
    counts = Counter()
    for citation, row in zip(original, rows):
        require(row['retained_occurrence_count'] == citation['retained_occurrence_count']
                and row['literal_occurrence_count'] == citation['literal_occurrence_count']
                and row['unretained_occurrence_count'] == citation['omitted_occurrence_count'],
                'Exact original occurrence denominator changed')
        chosen = row['snapshot_selected_occurrence_ordinals']
        require(isinstance(chosen, list) and len(chosen) == len(snapshots),
                'Exact snapshot selection population required')
        artifact, ref = citation['original_artifact_ordinal'], citation['portable_reference']
        for ordinal, selected in enumerate(chosen, 1):
            if ordinal not in snapshots_maps:
                require(selected is None, 'Unavailable selection must remain null')
                continue
            require(isinstance(selected, list) and selected == sorted(set(selected))
                    and all(type(n) is int and 1 <= n <= citation['retained_occurrence_count'] for n in selected),
                    'Exact explicitly selected retained occurrence ordinals required')
            counts[ordinal] += len(selected)
            maps = snapshots_maps[ordinal]
            for n in selected:
                occurrence = citation['occurrences'][n-1]
                maps['candidate'][ref].append((occurrence['candidate_start_byte'],
                                               occurrence['candidate_end_byte_exclusive']))
                for segment in occurrence['segments']:
                    interval = (segment['candidate_start_byte'], segment['candidate_end_byte_exclusive'])
                    if segment['kind'] == 'copied_source_bytes':
                        maps['source'][artifact].append((segment['source_start_byte'],
                                                         segment['source_end_byte_exclusive']))
                        maps['copied_candidate'][ref].append(interval)
                    else:
                        require(segment['kind'] == 'inserted_mask_marker'
                                and segment['source_start_byte'] is None
                                and segment['source_end_byte_exclusive'] is None,
                                'Inserted marker must not acquire source offsets')
                        maps['marker_candidate'][ref].append(interval)
    for row in snapshots:
        ordinal = row['snapshot_ordinal']
        require(row['inspection_selected_occurrence_count'] ==
                (counts[ordinal] if ordinal in snapshots_maps else None),
                'Exact original selected occurrence count changed')
    return ordinals, snapshots_maps


def _membership_for(kind, identity, retained, snapshots, ordinals):
    values = {ordinal: snapshots[ordinal][kind][identity] for ordinal in ordinals}
    counts = membership(retained, values, ordinals)
    return _describe(provenance.interval_bytes(retained), counts, ordinals)


def _pair_from_membership(description, left, right, ordinals):
    """Recompute pair overlap using membership groups without original offsets."""
    counts = _counter(description)
    active_left, active_right = left in ordinals, right in ordinals
    a = None if not active_left else sum(n for group, n in counts.items() if left in group)
    b = None if not active_right else sum(n for group, n in counts.items() if right in group)
    if not (active_left and active_right):
        return {
            'left_distinct_byte_count': a, 'right_distinct_byte_count': b,
            'shared_distinct_byte_count': None, 'left_only_distinct_byte_count': None,
            'right_only_distinct_byte_count': None, 'union_distinct_byte_count': None,
            'right_minus_left_distinct_byte_count': None, 'exact_interval_sets_equal': None,
        }
    shared = sum(n for group, n in counts.items() if left in group and right in group)
    return {
        'left_distinct_byte_count': a, 'right_distinct_byte_count': b,
        'shared_distinct_byte_count': shared, 'left_only_distinct_byte_count': a-shared,
        'right_only_distinct_byte_count': b-shared, 'union_distinct_byte_count': a+b-shared,
        'right_minus_left_distinct_byte_count': b-a,
        'exact_interval_sets_equal': a == b == shared,
    }


def _verify_pairs(compared, sources, candidates, populations, ordinals):
    n = compared['snapshot_count']
    from itertools import combinations
    identities = list(combinations(range(1, n+1), 2))
    pairs = compared['pairs']
    require(isinstance(pairs, list) and len(pairs) == compared['pair_count']
            and [(row['left_snapshot_ordinal'], row['right_snapshot_ordinal']) for row in pairs] == identities,
            'Exact original pair population required')
    source_rows = compared['pair_source_coverage']
    candidate_rows = compared['pair_candidate_coverage']
    require(len(source_rows) == len(pairs)*len(sources)
            and len(candidate_rows) == len(pairs)*len(candidates),
            'Exact original pair coverage population required')
    for i, (left, right) in enumerate(identities):
        pair = pairs[i]
        for kind, field in (
            ('source', 'selected_source_overlap'),
            ('candidate', 'selected_candidate_overlap'),
            ('copied_candidate', 'selected_copied_overlap'),
            ('marker_candidate', 'selected_marker_overlap'),
        ):
            require(_pair_from_membership(populations[kind], left, right, ordinals) == pair[field],
                    'Membership population differs from exact original pair overlap')
        for original, row in zip(sources, source_rows[i*len(sources):(i+1)*len(sources)]):
            require(row['left_snapshot_ordinal'] == left and row['right_snapshot_ordinal'] == right
                    and row['artifact_ordinal'] == original['artifact_ordinal']
                    and _pair_from_membership(original['source_membership'], left, right, ordinals)
                    == row['selected_source_overlap'],
                    'Original source pair coverage differs from membership partition')
        for original, row in zip(candidates, candidate_rows[i*len(candidates):(i+1)*len(candidates)]):
            require(row['left_snapshot_ordinal'] == left and row['right_snapshot_ordinal'] == right
                    and row['portable_reference'] == original['portable_reference'],
                    'Exact original candidate pair coverage identity required')
            for key, field in (
                ('candidate_membership', 'selected_candidate_overlap'),
                ('copied_candidate_membership', 'selected_copied_overlap'),
                ('marker_candidate_membership', 'selected_marker_overlap'),
            ):
                require(_pair_from_membership(original[key], left, right, ordinals) == row[field],
                        'Original candidate pair coverage differs from membership partition')


def project(report, report_pin, compared, compared_pin):
    """Project exact private metadata; CLI replay authenticates the retained inputs."""
    provenance._check(report, report_pin, provenance.PIN, provenance.FORMAT)
    comparison._check(compared, compared_pin, comparison.PIN, comparison.FORMAT)
    require(compared['branch_analysis_quote_provenance_sha256'] == report_pin
            and compared['branch_followup_analysis_return_sha256'] == report['branch_followup_analysis_return_sha256']
            and compared['portable_request_bytes_sha256'] == report['portable_request_bytes_sha256'],
            'Exact common retained provenance and comparison lineage required')
    comparison._same(compared, report, comparison.COMMON_GLOBAL)
    require(compared['unretained_occurrence_count'] == report['omitted_occurrence_count']
            and len(report['source_coverage']) == report['original_artifact_count'] <= MAX_SOURCE_ROWS
            and len(report['candidate_coverage']) == report['selected_candidate_count'] <= MAX_CANDIDATE_ROWS,
            'Exact bounded original retained population required')
    original = _original_intervals(report)
    ordinals, selections = _snapshot_intervals(report, compared)
    sources, candidates = [], []
    for row in report['source_coverage']:
        identity = row['artifact_ordinal']
        sources.append({
            'artifact_ordinal': identity,
            'request_reference': row['request_reference'],
            'original_artifact_byte_count': row['original_artifact_byte_count'],
            'source_membership': _membership_for('source', identity, original['source'][identity],
                                                 selections, ordinals),
        })
    for row in report['candidate_coverage']:
        identity = row['portable_reference']
        result = {
            'portable_reference': identity,
            'candidate_reference': row['candidate_reference'],
            'original_excerpt_reference': row['original_excerpt_reference'],
            'candidate_text_byte_count': row['candidate_text_byte_count'],
        }
        for kind in KINDS[1:]:
            result[kind+'_membership'] = _membership_for(kind, identity, original[kind][identity],
                                                         selections, ordinals)
        _partition(result['candidate_membership'], result['copied_candidate_membership'],
                   result['marker_candidate_membership'], ordinals)
        candidates.append(result)
    populations = {'source': _sum_descriptions([row['source_membership'] for row in sources], ordinals)}
    for kind in KINDS[1:]:
        populations[kind] = _sum_descriptions([row[kind+'_membership'] for row in candidates], ordinals)
    _partition(populations['candidate'], populations['copied_candidate'],
               populations['marker_candidate'], ordinals)
    require(populations['source']['retained_distinct_byte_count'] ==
            report['retained_quote_distinct_copied_source_byte_count']
            and populations['candidate']['retained_distinct_byte_count'] ==
            report['retained_quote_distinct_candidate_byte_count']
            and populations['marker_candidate']['retained_distinct_byte_count'] ==
            report['retained_quote_distinct_candidate_marker_byte_count'],
            'Exact complete retained source and candidate byte denominator required')
    _verify_pairs(compared, sources, candidates, populations, ordinals)
    snapshot_rows = []
    for snapshot in compared['snapshots']:
        ordinal = snapshot['snapshot_ordinal']
        active = ordinal in ordinals
        counts = {kind: None if not active else next(
            row['distinct_byte_count'] for row in populations[kind]['selected_distinct_byte_count_by_snapshot']
            if row['snapshot_ordinal'] == ordinal) for kind in KINDS}
        require(counts['source'] == snapshot['inspection_selected_distinct_source_byte_count'],
                'Exact original snapshot selected source byte denominator required')
        snapshot_rows.append({
            'snapshot_ordinal': ordinal, 'ledger_sha256': snapshot['ledger_sha256'],
            'mode': snapshot['mode'], 'selection_artifact_supplied': active,
            'selection_artifact_sha256': snapshot['branch_quote_inspection_sha256'],
            'selected_occurrence_count': snapshot['inspection_selected_occurrence_count'],
            'selected_distinct_byte_counts': counts,
        })
    return _seal({
        'format': FORMAT, 'branch_analysis_review_ledger_comparison_sha256': compared_pin,
        'branch_analysis_quote_provenance_sha256': report_pin,
        'branch_followup_analysis_return_sha256': report['branch_followup_analysis_return_sha256'],
        'snapshot_count': compared['snapshot_count'], 'pair_count': compared['pair_count'],
        'supplied_selection_snapshot_ordinals': list(ordinals),
        'missing_selection_snapshot_ordinals': [n for n in range(1, compared['snapshot_count']+1)
                                                if n not in ordinals],
        'supplied_selection_snapshot_count': len(ordinals),
        'claim_count': report['claim_count'], 'citation_count': report['citation_count'],
        'literal_occurrence_count': report['literal_occurrence_count'],
        'retained_occurrence_count': report['retained_occurrence_count'],
        'unretained_occurrence_count': report['omitted_occurrence_count'],
        'original_artifact_count': report['original_artifact_count'],
        'original_material_byte_count': report['original_material_byte_count'],
        'selected_candidate_count': report['selected_candidate_count'],
        'snapshots': snapshot_rows, 'sources': sources, 'candidates': candidates,
        'populations': [{'population': kind, **populations[kind]} for kind in KINDS],
        'all_original_pair_overlap_denominators_rechecked': True,
        'membership_groups_partition_retained_distinct_quote_union': True,
        'membership_ordinals_refer_to_supplied_artifacts_not_reviewers': True,
        'zero_membership_distinct_from_missing_selection_population': True,
        'context_expansion_bytes_excluded': True,
        'private_coordinates_and_text_excluded': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }, PIN)


def preview(args, retained_comparison_path, compared_pin, *, confirmed=False, confirmations=(),
            target=None, extras=()):
    require(confirmed is True and matrix.pin(compared_pin),
            'Explicit private local membership confirmation and independent comparison digest required')
    require(isinstance(args, (tuple, list)) and len(args) == 5,
            'Complete original comparison replay arguments required')
    path = review._path(retained_comparison_path)
    extras = [path, *map(review._path, extras)] + ([] if target is None else [review._path(target)])
    compared = comparison.preview(*args, confirmed=True, confirmations=confirmations, extras=extras)
    require(compared[comparison.PIN] == compared_pin, 'Original exact retained comparison changed')
    raw = canonical(compared)
    reviewop._repeat(path, raw, comparison.MAX_BYTES)
    _, report_path, report_pin, _, _ = args
    report_path, report_raw, report = context._read_report(
        report_path, report_pin, provenance.MAX_BYTES, provenance._check, provenance.PIN, provenance.FORMAT)
    result = project(report, report_pin, compared, compared_pin)
    reviewop._repeat(report_path, report_raw, provenance.MAX_BYTES)
    reviewop._repeat(path, raw, comparison.MAX_BYTES)
    return result


def retain(*args, target, expected, confirmed=False, confirmations=(), verify=False):
    require(confirmed is True and matrix.pin(expected),
            'Explicit local membership retention and independent preview digest required')
    target = review._path(target)
    result = preview(*args, confirmed=True, confirmations=confirmations, target=target)
    require(result[PIN] == expected, 'Original exact membership preview changed')
    raw = canonical(result)
    if not verify:
        operator._save(target, raw, MAX_BYTES)
    reviewop._repeat(target, raw, MAX_BYTES)
    return result


def page(value, expected, family, offset, limit):
    _check(value, expected, PIN, FORMAT)
    require(family in FAMILIES, 'Explicit private membership page family required')
    rows = value[family]
    require(isinstance(rows, list) and len(rows) <= MAX_SOURCE_ROWS,
            'Exact bounded membership row population required')
    matrix.integer(offset, 0, len(rows))
    matrix.integer(limit, 1, 100)
    end = min(offset+limit, len(rows))
    return _seal({
        'format': PAGE, 'branch_analysis_review_selection_membership_sha256': expected,
        'branch_analysis_review_ledger_comparison_sha256': value['branch_analysis_review_ledger_comparison_sha256'],
        'family': family, 'offset': offset, 'limit': limit,
        'original_row_count': len(rows), 'returned_row_count': end-offset,
        'remaining_row_count': len(rows)-end, 'next_offset': end if end < len(rows) else None,
        **{key: value[key] for key in ('snapshot_count', 'pair_count', 'supplied_selection_snapshot_count',
                                      'supplied_selection_snapshot_ordinals', 'missing_selection_snapshot_ordinals',
                                      'claim_count', 'citation_count', 'literal_occurrence_count',
                                      'retained_occurrence_count', 'unretained_occurrence_count',
                                      'original_artifact_count', 'original_material_byte_count',
                                      'selected_candidate_count')},
        'rows': rows[offset:end],
        **dict.fromkeys(FALSE_FIELDS, False),
    }, PAGE_PIN)


def main(argv=None):
    parser = profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=profile._Parser)
    for operation in ('preview', 'export', 'verify', 'page'):
        p = sub.add_parser(operation, allow_abbrev=False)
        comparison._flags(p)
        p.add_argument('--retained-ledger-comparison', type=Path, required=True)
        p.add_argument('--ledger-comparison-sha256', required=True)
        p.add_argument('--confirm-local-selection-membership', action='store_true', required=True)
        if operation in ('export', 'verify'):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
        if operation == 'page':
            p.add_argument('--selection-membership-sha256', required=True)
            p.add_argument('--family', choices=FAMILIES, required=True)
            p.add_argument('--offset', type=int, default=0)
            p.add_argument('--limit', type=int, default=20)
    a = parser.parse_args(argv)
    try:
        args, controls = comparison._arguments(a)
        args = (args, a.retained_ledger_comparison, a.ledger_comparison_sha256)
        if a.operation in ('export', 'verify'):
            value = retain(*args, target=a.output, expected=a.expected_sha256,
                           confirmed=True, confirmations=controls, verify=a.operation == 'verify')
        else:
            value = preview(*args, confirmed=True, confirmations=controls)
        key = PIN
        if a.operation == 'page':
            require(a.show_private_json, 'Explicit private membership metadata disclosure required')
            value = page(value, a.selection_membership_sha256, a.family, a.offset, a.limit)
            key = PAGE_PIN
        print(canonical(value).decode('ascii') if a.show_private_json else value[key])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private selection membership refused; inspect exact retained comparison and original provenance.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
