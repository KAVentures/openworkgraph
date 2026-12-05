"""Exact private membership tabular package for local descriptive analysis.

Five fixed CSV tables and a canonical data dictionary retain the entire
membership population without source offsets, source text, claim text,
private reasons, or paths. No arbitrary strings are copied into CSV cells.
Blank means unavailable only in explicitly nullable columns; numeric zero
is an observed count. Empty supplied membership groups use an explicit
'none' label, not a blank. Tables are deterministic and locally replayable.

This is not a public release or a provider integration. No permissions,
semantic agreement, evidence quality, or deployment conclusions are inferred.
The command reproduces the complete authoritative source chain before export.
"""
from collections import Counter
import csv
from hashlib import sha256
from io import StringIO
from pathlib import Path
import re

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_operator as membership
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_operator as comparison
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_operator as ledger
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_operator as review
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

PREFIX = membership.PREFIX + '-local-tables'
FORMAT = PREFIX + '.v1'
DICTIONARY = PREFIX + '-dictionary.v1'
PIN = 'branch_analysis_review_selection_membership_tables_sha256'
SNAPSHOTS = 'private-selection-snapshots.csv'
POPULATIONS = 'private-selection-populations.csv'
GROUPS = 'private-selection-membership-groups.csv'
HISTOGRAMS = 'private-selection-histograms.csv'
BY_SNAPSHOT = 'private-selection-population-by-snapshot.csv'
SCHEMA = 'private-selection-table-dictionary.json'
RECEIPT = 'private-selection-table-receipt.json'
MAX_TABLE_BYTES = 8 * 1024 * 1024
MAX_SCHEMA_BYTES = 128 * 1024
MAX_RECEIPT_BYTES = 128 * 1024
LIMITS = {SNAPSHOTS: MAX_TABLE_BYTES, POPULATIONS: MAX_TABLE_BYTES,
          GROUPS: MAX_TABLE_BYTES, HISTOGRAMS: MAX_TABLE_BYTES,
          BY_SNAPSHOT: MAX_TABLE_BYTES, SCHEMA: MAX_SCHEMA_BYTES,
          RECEIPT: MAX_RECEIPT_BYTES}
MAX_PACKAGE_BYTES = sum(LIMITS.values())
MAX_POPULATIONS = len(membership.KINDS) + membership.MAX_SOURCE_ROWS + 3*membership.MAX_CANDIDATE_ROWS
MAX_ROWS = {
    SNAPSHOTS: membership.MAX_SNAPSHOTS,
    POPULATIONS: MAX_POPULATIONS,
    GROUPS: MAX_POPULATIONS * 2**membership.MAX_SNAPSHOTS,
    HISTOGRAMS: MAX_POPULATIONS * (membership.MAX_SNAPSHOTS+1),
    BY_SNAPSHOT: MAX_POPULATIONS * membership.MAX_SNAPSHOTS,
}
MAX_COUNT = 128 * 1024 * 1024
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical

# Fixed field order is part of the public-in-repository format contract.
# Values are restricted to generated identifiers, fixed enum labels,
# unsigned bounded counts, booleans and exact SHA-256 digests.
# No user-authored cell content is accepted.
FIELDS = {
    SNAPSHOTS: (
        ('snapshot_ordinal', 'ordinal', False),
        ('ledger_sha256', 'digest', False),
        ('mode', 'mode', False),
        ('selection_artifact_supplied', 'boolean', False),
        ('selection_artifact_sha256', 'digest', True),
        ('selected_occurrence_count', 'count', True),
        ('selected_source_bytes', 'count', True),
        ('selected_candidate_bytes', 'count', True),
        ('selected_copied_candidate_bytes', 'count', True),
        ('selected_marker_candidate_bytes', 'count', True),
    ),
    POPULATIONS: (
        ('population_id', 'population_id', False),
        ('scope', 'scope', False),
        ('population_kind', 'kind', False),
        ('artifact_ordinal', 'artifact_ordinal', True),
        ('portable_reference', 'portable_reference', True),
        ('original_coordinate_space_bytes', 'count', True),
        ('retained_distinct_byte_count', 'count', False),
        ('supplied_selection_snapshot_count', 'count', False),
        ('selected_at_least_once_distinct_byte_count', 'count', True),
        ('selected_in_every_supplied_selection_distinct_byte_count', 'count', True),
        ('selected_in_no_supplied_selection_distinct_byte_count', 'count', True),
    ),
    GROUPS: (
        ('population_id', 'population_id', False),
        ('selected_snapshot_ordinals', 'ordinal_set', False),
        ('selected_snapshot_count', 'count', False),
        ('distinct_byte_count', 'count', False),
    ),
    HISTOGRAMS: (
        ('population_id', 'population_id', False),
        ('selected_snapshot_count', 'count', False),
        ('distinct_byte_count', 'count', False),
    ),
    BY_SNAPSHOT: (
        ('population_id', 'population_id', False),
        ('snapshot_ordinal', 'ordinal', False),
        ('selection_artifact_supplied', 'boolean', False),
        ('selected_distinct_byte_count', 'count', True),
    ),
}
KEYS = {
    SNAPSHOTS: ('snapshot_ordinal',),
    POPULATIONS: ('population_id',),
    GROUPS: ('population_id', 'selected_snapshot_ordinals'),
    HISTOGRAMS: ('population_id', 'selected_snapshot_count'),
    BY_SNAPSHOT: ('population_id', 'snapshot_ordinal'),
}
POPULATION_ID = re.compile(
    r'(?:global-(?:source|candidate|copied_candidate|marker_candidate)'
    r'|source-[0-9]{3}|candidate-[0-9]{3}-(?:candidate|copied_candidate|marker_candidate))\Z')
PORTABLE_REFERENCE = re.compile(r'A[0-9]{3}\Z')
SAFE_CELL = re.compile(r'[A-Za-z0-9_-]+\Z')
FALSE_FIELDS = (
    'source_text_exported', 'source_coordinates_exported',
    'claim_or_quote_text_exported', 'private_reason_text_exported',
    'private_paths_exported', 'external_distribution_authorized',
    'execution_authorized', 'semantic_support_verified',
    'reviewer_consensus_inferred', 'selection_frequency_is_priority',
    'review_progress_inferred', 'source_truth_verified',
)


def _count(value, maximum=MAX_COUNT):
    return matrix.integer(value, 0, maximum)


def _cell(value, kind, nullable):
    if value is None:
        require(nullable, 'Required private table cell is unavailable')
        return ''
    if kind == 'boolean':
        require(type(value) is bool, 'Exact private table boolean required')
        return 'true' if value else 'false'
    if kind in ('ordinal', 'artifact_ordinal', 'count'):
        maximum = {'ordinal': membership.MAX_SNAPSHOTS,
                   'artifact_ordinal': membership.MAX_SOURCE_ROWS,
                   'count': MAX_COUNT}[kind]
        low = 1 if kind != 'count' else 0
        return str(matrix.integer(value, low, maximum))
    if kind == 'ordinal_set':
        ordinals = membership._ordinal_population(value)
        return '_'.join('s%d' % ordinal for ordinal in ordinals) if ordinals else 'none'
    require(type(value) is str and SAFE_CELL.fullmatch(value),
            'Only exact restricted private metadata labels may enter table cells')
    if kind == 'digest':
        require(matrix.pin(value), 'Exact private table digest required')
    elif kind == 'mode':
        require(value in ledger.MODES, 'Exact private table mode required')
    elif kind == 'kind':
        require(value in membership.KINDS, 'Exact private population kind required')
    elif kind == 'scope':
        require(value in ('global', 'artifact', 'candidate'), 'Exact private population scope required')
    elif kind == 'population_id':
        require(POPULATION_ID.fullmatch(value), 'Exact generated population identifier required')
    elif kind == 'portable_reference':
        require(PORTABLE_REFERENCE.fullmatch(value), 'Exact portable reference required')
    else:
        raise ValueError('Unknown private table cell kind')
    return value


def _csv(name, rows):
    fields = FIELDS[name]
    header = tuple(field for field, _, _ in fields)
    require(isinstance(rows, list) and len(rows) <= MAX_ROWS[name],
            'Bounded private table row population required')
    stream = StringIO(newline='')
    writer = csv.writer(stream, lineterminator='\n', quoting=csv.QUOTE_MINIMAL)
    writer.writerow(header)
    indexes = tuple(header.index(field) for field in KEYS[name])
    seen = set()
    for row in rows:
        matrix.exact(row, header)
        cells = [_cell(row[field], kind, nullable) for field, kind, nullable in fields]
        identity = tuple(cells[i] for i in indexes)
        require(identity not in seen, 'Duplicate private table primary key refused')
        seen.add(identity)
        writer.writerow(cells)
    raw = stream.getvalue().encode('ascii')
    require(0 < len(raw) <= MAX_TABLE_BYTES, 'Private table exceeds exact byte budget')
    # Only ASCII fixed headers and safe labels/numbers are written. No
    # cell begins with an Excel formula prefix or includes control text.
    require(not any(ch in raw for ch in (b'\r', b'\x00')),
            'Unexpected private table control byte')
    return raw


def _check_description(value, ordinals):
    """Independently verify every histogram, group and snapshot count."""
    fields = ('retained_distinct_byte_count', 'supplied_selection_snapshot_count',
              'membership_groups', 'selected_snapshot_count_histogram',
              'selected_at_least_once_distinct_byte_count',
              'selected_in_every_supplied_selection_distinct_byte_count',
              'selected_in_no_supplied_selection_distinct_byte_count',
              'selected_distinct_byte_count_by_snapshot')
    matrix.exact(value, fields)
    count = _count(value['retained_distinct_byte_count'])
    require(value['supplied_selection_snapshot_count'] == len(ordinals),
            'Exact private membership supplied denominator required')
    rows = value['membership_groups']
    if not ordinals:
        require(rows is None and value == membership._describe(count, None, ordinals),
                'Unavailable selection population cannot invent counts')
        return value
    require(isinstance(rows, list) and len(rows) <= 2**len(ordinals),
            'Bounded exact membership group population required')
    groups = Counter()
    for row in rows:
        matrix.exact(row, ('selected_snapshot_ordinals', 'distinct_byte_count'))
        group = membership._ordinal_population(row['selected_snapshot_ordinals'])
        size = matrix.integer(row['distinct_byte_count'], 1, MAX_COUNT)
        require(group not in groups and set(group) <= set(ordinals),
                'Exact distinct supplied membership group required')
        groups[group] = size
    require(value == membership._describe(count, groups, ordinals),
            'Membership groups, histogram and selected counts must reconcile exactly')
    return value


def _population(identity, kind, scope, description, ordinals, *,
                artifact=None, portable=None, coordinate_bytes=None):
    value = _check_description(description, ordinals)
    if coordinate_bytes is not None:
        require(value['retained_distinct_byte_count'] <= _count(coordinate_bytes),
                'Retained union exceeds its original coordinate population')
    require((scope == 'global' and artifact is None and portable is None and coordinate_bytes is None)
            or (scope == 'artifact' and artifact is not None and portable is None
                and coordinate_bytes is not None and kind == 'source')
            or (scope == 'candidate' and portable is not None and artifact is None
                and coordinate_bytes is not None and kind != 'source'),
            'Exact scope and coordinate population identity required')
    return {
        'population_id': identity, 'scope': scope, 'population_kind': kind,
        'artifact_ordinal': artifact, 'portable_reference': portable,
        'original_coordinate_space_bytes': coordinate_bytes,
        **{field: value[field] for field in (
            'retained_distinct_byte_count', 'supplied_selection_snapshot_count',
            'selected_at_least_once_distinct_byte_count',
            'selected_in_every_supplied_selection_distinct_byte_count',
            'selected_in_no_supplied_selection_distinct_byte_count')},
    }, value


def _populations(value, ordinals):
    global_rows = value['populations']
    require(isinstance(global_rows, list)
            and [row['population'] for row in global_rows] == list(membership.KINDS),
            'Exact complete original global membership population required')
    output, grouped = [], {kind: [] for kind in membership.KINDS}
    for row in global_rows:
        kind = row['population']
        description = {key: item for key, item in row.items() if key != 'population'}
        output.append(_population('global-'+kind, kind, 'global', description, ordinals))
    sources = value['sources']
    require(isinstance(sources, list) and len(sources) == value['original_artifact_count']
            <= membership.MAX_SOURCE_ROWS
            and [row['artifact_ordinal'] for row in sources] == list(range(1, len(sources)+1)),
            'Exact complete ordered original source population required')
    for row in sources:
        matrix.exact(row, ('artifact_ordinal', 'request_reference', 'original_artifact_byte_count',
                           'source_membership'))
        ordinal = row['artifact_ordinal']
        description = row['source_membership']
        output.append(_population('source-%03d' % ordinal, 'source', 'artifact',
                                  description, ordinals, artifact=ordinal,
                                  coordinate_bytes=row['original_artifact_byte_count']))
        grouped['source'].append(description)
    require(sum(_count(row['original_artifact_byte_count']) for row in sources) ==
            value['original_material_byte_count'], 'Exact original material byte denominator required')
    candidates = value['candidates']
    require(isinstance(candidates, list) and len(candidates) == value['selected_candidate_count']
            <= membership.MAX_CANDIDATE_ROWS
            and [row['portable_reference'] for row in candidates] ==
                ['A%03d' % n for n in range(1, len(candidates)+1)],
            'Exact complete ordered portable evidence population required')
    for i, row in enumerate(candidates, 1):
        matrix.exact(row, ('portable_reference', 'candidate_reference', 'original_excerpt_reference',
                           'candidate_text_byte_count', 'candidate_membership',
                           'copied_candidate_membership', 'marker_candidate_membership'))
        for kind in membership.KINDS[1:]:
            description = row[kind+'_membership']
            output.append(_population('candidate-%03d-' % i + kind, kind, 'candidate',
                                      description, ordinals, portable=row['portable_reference'],
                                      coordinate_bytes=row['candidate_text_byte_count']))
            grouped[kind].append(description)
        membership._partition(row['candidate_membership'], row['copied_candidate_membership'],
                              row['marker_candidate_membership'], ordinals)
    require(len(output) <= MAX_POPULATIONS, 'Private tabular population exceeds budget')
    for (row, description), kind in zip(output[:len(membership.KINDS)], membership.KINDS):
        require(row['population_kind'] == kind
                and description == membership._sum_descriptions(grouped[kind], ordinals),
                'Global membership totals must reproduce exact original coordinate populations')
    membership._partition(output[1][1], output[2][1], output[3][1], ordinals)
    return output


def _snapshot_rows(value, populations, ordinals):
    snapshots = value['snapshots']
    count = matrix.integer(value['snapshot_count'], 2, membership.MAX_SNAPSHOTS)
    require(isinstance(snapshots, list) and len(snapshots) == count
            and [row['snapshot_ordinal'] for row in snapshots] == list(range(1, count+1)),
            'Exact ordered original snapshot population required')
    require(value['pair_count'] == count*(count-1)//2
            and value['supplied_selection_snapshot_count'] == len(ordinals)
            and value['missing_selection_snapshot_ordinals'] ==
                [n for n in range(1, count+1) if n not in ordinals],
            'Exact supplied and unavailable snapshot denominator required')
    global_values = {row['population_kind']: description for row, description in populations
                     if row['scope'] == 'global'}
    result, ledger_pins = [], set()
    for row in snapshots:
        matrix.exact(row, ('snapshot_ordinal', 'ledger_sha256', 'mode',
                           'selection_artifact_supplied', 'selection_artifact_sha256',
                           'selected_occurrence_count', 'selected_distinct_byte_counts'))
        ordinal = row['snapshot_ordinal']
        active = ordinal in ordinals
        require(type(row['mode']) is str and row['mode'] in ledger.MODES
                and ledger.MODES[row['mode']][1] == active
                and row['selection_artifact_supplied'] is active
                and matrix.pin(row['ledger_sha256']) and row['ledger_sha256'] not in ledger_pins
                and (matrix.pin(row['selection_artifact_sha256']) if active
                     else row['selection_artifact_sha256'] is None),
                'Exact distinct snapshot and supplied selection identity required')
        ledger_pins.add(row['ledger_sha256'])
        if active:
            _count(row['selected_occurrence_count'], value['retained_occurrence_count'])
        else:
            require(row['selected_occurrence_count'] is None,
                    'Missing selection cannot imply observed zero occurrences')
        counts = row['selected_distinct_byte_counts']
        matrix.exact(counts, membership.KINDS)
        for kind in membership.KINDS:
            by_snapshot = global_values[kind]['selected_distinct_byte_count_by_snapshot']
            expected = None if not active else next(x['distinct_byte_count'] for x in by_snapshot
                                                     if x['snapshot_ordinal'] == ordinal)
            require(counts[kind] == expected, 'Original snapshot byte count differs from population')
        result.append({
            'snapshot_ordinal': ordinal, 'ledger_sha256': row['ledger_sha256'],
            'mode': row['mode'], 'selection_artifact_supplied': active,
            'selection_artifact_sha256': row['selection_artifact_sha256'],
            'selected_occurrence_count': row['selected_occurrence_count'],
            **{'selected_'+kind+'_bytes': counts[kind] for kind in membership.KINDS},
        })
    return result


def tables(value, expected):
    """Pure deterministic table projection of an independently pinned report."""
    membership._check(value, expected, membership.PIN, membership.FORMAT)
    require(value['private_coordinates_and_text_excluded'] is True
            and value['membership_groups_partition_retained_distinct_quote_union'] is True
            and value['zero_membership_distinct_from_missing_selection_population'] is True
            and value['all_original_pair_overlap_denominators_rechecked'] is True,
            'Exact private coordinate-free membership report required')
    for key in ('claim_count', 'citation_count', 'literal_occurrence_count',
                'retained_occurrence_count', 'unretained_occurrence_count',
                'original_artifact_count', 'original_material_byte_count', 'selected_candidate_count'):
        _count(value[key])
    require(value['literal_occurrence_count'] ==
            value['retained_occurrence_count'] + value['unretained_occurrence_count'],
            'Exact original literal occurrence denominator required')
    ordinals = membership._ordinal_population(value['supplied_selection_snapshot_ordinals'])
    populations = _populations(value, ordinals)
    snapshots = _snapshot_rows(value, populations, ordinals)
    rows = {name: [] for name in FIELDS}
    rows[SNAPSHOTS] = snapshots
    for row, description in populations:
        identity = row['population_id']
        rows[POPULATIONS].append(row)
        if ordinals:
            for group in description['membership_groups']:
                selected = group['selected_snapshot_ordinals']
                rows[GROUPS].append({
                    'population_id': identity, 'selected_snapshot_ordinals': selected,
                    'selected_snapshot_count': len(selected),
                    'distinct_byte_count': group['distinct_byte_count'],
                })
            for bucket in description['selected_snapshot_count_histogram']:
                rows[HISTOGRAMS].append({'population_id': identity, **bucket})
        observed = {item['snapshot_ordinal']: item['distinct_byte_count']
                    for item in (description['selected_distinct_byte_count_by_snapshot'] or [])}
        for ordinal in range(1, value['snapshot_count']+1):
            rows[BY_SNAPSHOT].append({
                'population_id': identity, 'snapshot_ordinal': ordinal,
                'selection_artifact_supplied': ordinal in ordinals,
                'selected_distinct_byte_count': observed.get(ordinal),
            })
    require(len(rows[BY_SNAPSHOT]) == len(populations)*len(snapshots)
            and len(rows[HISTOGRAMS]) ==
                (len(populations)*(len(ordinals)+1) if ordinals else 0),
            'Exact complete private table row denominator required')
    return rows


def dictionary(value, expected, rows):
    """Machine-readable fixed local table contracts and denominator semantics."""
    return {
        'format': DICTIONARY,
        'branch_analysis_review_selection_membership_sha256': expected,
        'csv_encoding': 'ASCII',
        'csv_separator': ',',
        'csv_line_ending': 'LF',
        'header_present': True,
        'nullable_blank_means_unavailable_only': True,
        'numeric_zero_means_observed_zero': True,
        'empty_membership_ordinal_set_label': 'none',
        'nonempty_membership_ordinal_set_separator': '_',
        'nonempty_membership_ordinal_prefix': 's',
        'membership_snapshot_ordinals_are_not_reviewers': True,
        'global_and_row_populations_must_not_be_added_together': True,
        'candidate_copied_and_marker_are_a_partition_not_additional_candidates': True,
        'original_coordinate_space_bytes_null_for_global_rows': True,
        'histogram_and_group_tables_empty_when_no_selection_supplied': True,
        'group_table_has_only_positive_counts': True,
        'histogram_includes_zero_counts_for_every_observed_bucket': True,
        'by_snapshot_table_includes_unavailable_snapshot_rows': True,
        'retained_denominator_excludes_unretained_matches_and_context_expansion': True,
        'metadata_is_private_even_without_source_text': True,
        'tables': [{
            'name': name,
            'row_count_excluding_header': len(rows[name]),
            'primary_key': list(KEYS[name]),
            'columns': [{'name': field, 'type': kind, 'nullable': nullable}
                        for field, kind, nullable in fields],
        } for name, fields in FIELDS.items()],
        'relations': [
            {'table': GROUPS, 'field': 'population_id', 'parent_table': POPULATIONS,
             'parent_field': 'population_id'},
            {'table': HISTOGRAMS, 'field': 'population_id', 'parent_table': POPULATIONS,
             'parent_field': 'population_id'},
            {'table': BY_SNAPSHOT, 'field': 'population_id', 'parent_table': POPULATIONS,
             'parent_field': 'population_id'},
            {'table': BY_SNAPSHOT, 'field': 'snapshot_ordinal', 'parent_table': SNAPSHOTS,
             'parent_field': 'snapshot_ordinal'},
        ],
        'global_denominators': {key: value[key] for key in (
            'snapshot_count', 'supplied_selection_snapshot_count', 'pair_count',
            'claim_count', 'citation_count', 'literal_occurrence_count',
            'retained_occurrence_count', 'unretained_occurrence_count',
            'original_artifact_count', 'original_material_byte_count',
            'selected_candidate_count')},
        **dict.fromkeys(FALSE_FIELDS, False),
    }


def project(value, expected, maximum):
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    rows = tables(value, expected)
    files = {name: _csv(name, entries) for name, entries in rows.items()}
    files[SCHEMA] = canonical(dictionary(value, expected, rows))
    result = {
        'format': FORMAT,
        'branch_analysis_review_selection_membership_sha256': expected,
        'branch_analysis_review_ledger_comparison_sha256':
            value['branch_analysis_review_ledger_comparison_sha256'],
        'branch_analysis_quote_provenance_sha256': value['branch_analysis_quote_provenance_sha256'],
        'membership_report_bytes_sha256': digest(value),
        'maximum_package_bytes': maximum,
        'files': handoffop._manifest(files),
        'table_row_counts': [{'name': name, 'row_count_excluding_header': len(entries)}
                             for name, entries in rows.items()],
        'snapshot_count': value['snapshot_count'],
        'supplied_selection_snapshot_count': value['supplied_selection_snapshot_count'],
        'population_count': len(rows[POPULATIONS]),
        'metadata_only_private_local_analysis_package': True,
        'table_primary_keys_checked': True,
        'canonical_membership_denominators_rechecked': True,
        'only_fixed_safe_metadata_cell_types_exported': True,
        'authoritative_original_source_replay_still_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    files[RECEIPT] = canonical(result)
    handoffop._bounded(files, LIMITS, maximum)
    return files, result


def _package(args, retained_comparison_path, compared_pin, retained_membership_path,
             membership_pin, maximum, *, confirmations, extras=()):
    path = review._path(retained_membership_path)
    require(matrix.pin(membership_pin), 'Independent exact retained membership digest required')
    value = membership.preview(args, retained_comparison_path, compared_pin,
                               confirmed=True, confirmations=confirmations,
                               extras=[path, *extras])
    require(value[membership.PIN] == membership_pin, 'Original exact retained membership changed')
    raw = canonical(value)
    reviewop._repeat(path, raw, membership.MAX_BYTES)
    files, result = project(value, membership_pin, maximum)
    reviewop._repeat(path, raw, membership.MAX_BYTES)
    return files, result


def preview(*args, confirmed=False, confirmations=()):
    require(confirmed is True, 'Explicit local private tabular package confirmation required')
    return _package(*args, confirmations=confirmations)[1]


def retain(*args, target, expected, confirmed=False, confirmations=(), verify=False):
    require(confirmed is True and matrix.pin(expected),
            'Explicit local tabular package retention and independent preview digest required')
    root = clientop._root(Path(target), verify=verify)
    files, result = _package(*args, confirmations=confirmations, extras=[root])
    require(result[PIN] == expected, 'Original exact private tabular package preview changed')
    handoffop._write(root, files, LIMITS, verify)
    return result


def main(argv=None):
    parser = profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=profile._Parser)
    for operation in ('preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        comparison._flags(p)
        p.add_argument('--retained-ledger-comparison', type=Path, required=True)
        p.add_argument('--ledger-comparison-sha256', required=True)
        p.add_argument('--confirm-local-selection-membership', action='store_true', required=True)
        p.add_argument('--retained-selection-membership', type=Path, required=True)
        p.add_argument('--selection-membership-sha256', required=True)
        p.add_argument('--max-selection-membership-table-bytes', type=int, required=True)
        p.add_argument('--confirm-local-selection-membership-tables', action='store_true', required=True)
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args, controls = comparison._arguments(a)
        bound = (args, a.retained_ledger_comparison, a.ledger_comparison_sha256,
                 a.retained_selection_membership, a.selection_membership_sha256,
                 a.max_selection_membership_table_bytes)
        value = (preview(*bound, confirmed=True, confirmations=controls)
                 if a.operation == 'preview' else retain(
                     *bound, target=a.output, expected=a.expected_sha256,
                     confirmed=True, confirmations=controls, verify=a.operation == 'verify'))
        print(canonical(value).decode('ascii') if a.show_private_json else value[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private membership tables refused; inspect exact retained bindings and fresh confirmations.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
