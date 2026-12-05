"""Verify retained private membership tables without opening source evidence.

This is a downstream local package check, not authoritative original
source replay. An independently retained package receipt digest is
mandatory. Every file's bytes, fixed schema, primary keys, row ordering,
foreign keys and descriptive membership denominators are checked. The
operator does not discover paths from package contents, execute SQL,
contact providers, infer source truth, or grant access.

The package and resulting metadata remain private. All five tables can
be inspected through bounded typed pages after the exact package has
been checked. Missing selection is never treated as an observed zero.
"""
from collections import Counter, defaultdict
import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import re

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_operator as tabular
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_operator as membership
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_operator as ledger
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_operator as review
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

PREFIX = tabular.PREFIX + '-local-verification'
FORMAT = PREFIX + '.v1'
PIN = 'branch_analysis_review_selection_membership_tables_verification_sha256'
PAGE = PREFIX + '-page.v1'
PAGE_PIN = 'branch_analysis_review_selection_membership_tables_verification_page_sha256'
MAX_RECEIPT_BYTES = 128 * 1024
MAX_PAGE_BYTES = 512 * 1024
MAX_PAGE_ROWS = 100
FAMILIES = {
    'snapshots': tabular.SNAPSHOTS,
    'populations': tabular.POPULATIONS,
    'groups': tabular.GROUPS,
    'histograms': tabular.HISTOGRAMS,
    'by_snapshot': tabular.BY_SNAPSHOT,
}
DENOMINATORS = (
    'snapshot_count', 'supplied_selection_snapshot_count', 'pair_count',
    'claim_count', 'citation_count', 'literal_occurrence_count',
    'retained_occurrence_count', 'unretained_occurrence_count',
    'original_artifact_count', 'original_material_byte_count', 'selected_candidate_count',
)
RECEIPT_PINS = (
    'branch_analysis_review_selection_membership_sha256',
    'branch_analysis_review_ledger_comparison_sha256',
    'branch_analysis_quote_provenance_sha256',
    'membership_report_bytes_sha256',
)
RECEIPT_TRUE_FIELDS = (
    'metadata_only_private_local_analysis_package', 'table_primary_keys_checked',
    'canonical_membership_denominators_rechecked', 'only_fixed_safe_metadata_cell_types_exported',
    'authoritative_original_source_replay_still_required',
)
RECEIPT_FIELDS = (
    'format', *RECEIPT_PINS, 'maximum_package_bytes', 'files', 'table_row_counts',
    'snapshot_count', 'supplied_selection_snapshot_count', 'population_count',
    *RECEIPT_TRUE_FIELDS, *tabular.FALSE_FIELDS, tabular.PIN,
)
FALSE_FIELDS = tuple(dict.fromkeys((*tabular.FALSE_FIELDS,
    'underlying_source_artifacts_opened', 'authoritative_original_source_replayed',
    'original_coordinate_memberships_independently_reconstructed',
    'package_creator_identity_verified', 'package_freshness_verified',
    'authorization_inferred_from_digest', 'atomic_cross_file_read_verified',
    'metadata_approved_for_external_distribution',
)))
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical
NUMERIC = re.compile(r'(?:0|[1-9][0-9]{0,8})\Z')
ORDINAL_SET = re.compile(r's[1-6](?:_s[1-6]){0,5}\Z')


def _seal(value, key, maximum):
    value[key] = digest(value)
    require(0 < len(canonical(value)) <= maximum, 'Private verification metadata exceeds byte budget')
    return value


def _check(value, expected, key, format_name, maximum):
    require(type(value) is dict and matrix.pin(expected),
            'Exact private verification metadata and independent digest required')
    body = dict(value)
    actual = body.pop(key, None)
    require(actual == expected and digest(body) == expected
            and body.get('format') == format_name
            and all(body.get(field) is False for field in FALSE_FIELDS)
            and len(canonical(value)) <= maximum,
            'Exact nonauthorizing private package verification metadata required')
    return value


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, 'Duplicate canonical private JSON key refused')
        result[key] = value
    return result


def _reject_constant(_):
    raise ValueError('Nonfinite private JSON constant refused')


def _json(raw, maximum):
    require(type(raw) is bytes and 0 < len(raw) <= maximum,
            'Bounded exact private JSON bytes required')
    value = json.loads(raw.decode('ascii'), object_pairs_hook=_unique_pairs,
                       parse_constant=_reject_constant)
    require(type(value) is dict and canonical(value) == raw,
            'Exact canonical private JSON object required')
    return value


def _receipt(raw, expected):
    value = _json(raw, tabular.MAX_RECEIPT_BYTES)
    matrix.exact(value, RECEIPT_FIELDS)
    require(matrix.pin(expected) and value[tabular.PIN] == expected
            and digest({key: item for key, item in value.items() if key != tabular.PIN}) == expected
            and value['format'] == tabular.FORMAT
            and all(matrix.pin(value[key]) for key in RECEIPT_PINS)
            and all(value[key] is True for key in RECEIPT_TRUE_FIELDS)
            and all(value[key] is False for key in tabular.FALSE_FIELDS),
            'Exact independently pinned nonauthorizing private table receipt required')
    matrix.integer(value['maximum_package_bytes'], 1, tabular.MAX_PACKAGE_BYTES)
    matrix.integer(value['snapshot_count'], 2, membership.MAX_SNAPSHOTS)
    matrix.integer(value['supplied_selection_snapshot_count'], 0, value['snapshot_count'])
    matrix.integer(value['population_count'], len(membership.KINDS), tabular.MAX_POPULATIONS)
    return value


def _decode_cell(raw, kind, nullable):
    require(type(raw) is str and len(raw) <= 128,
            'Bounded exact typed private table cell required')
    if not raw:
        require(nullable, 'Required private table cell is unavailable')
        value = None
    elif kind in ('ordinal', 'artifact_ordinal', 'count'):
        require(NUMERIC.fullmatch(raw), 'Exact canonical bounded integer cell required')
        value = int(raw)
    elif kind == 'boolean':
        require(raw in ('true', 'false'), 'Exact canonical private boolean cell required')
        value = raw == 'true'
    elif kind == 'ordinal_set':
        require(raw == 'none' or ORDINAL_SET.fullmatch(raw),
                'Exact canonical private snapshot ordinal set required')
        value = [] if raw == 'none' else [int(part[1:]) for part in raw.split('_')]
    else:
        value = raw
    require(tabular._cell(value, kind, nullable) == raw,
            'Exact canonical typed private table cell required')
    return value


def _decode_table(name, raw):
    require(type(raw) is bytes and 0 < len(raw) <= tabular.MAX_TABLE_BYTES
            and b'\r' not in raw and b'\x00' not in raw and raw.endswith(b'\n'),
            'Exact bounded LF-delimited private table required')
    fields = tabular.FIELDS[name]
    header = [field for field, _, _ in fields]
    reader = csv.reader(StringIO(raw.decode('ascii'), newline=''), strict=True)
    require(next(reader, None) == header, 'Exact private table header required')
    rows = []
    for cells in reader:
        require(len(cells) == len(fields) and len(rows) < tabular.MAX_ROWS[name],
                'Exact bounded private table row shape required')
        rows.append({field: _decode_cell(cell, kind, nullable)
                     for cell, (field, kind, nullable) in zip(cells, fields)})
    # Reject alternate quoting, empty lines, noncanonical numbers,
    # duplicate primary keys and any bytes the original writer could not emit.
    require(tabular._csv(name, rows) == raw, 'Exact canonical private table bytes required')
    return rows


def _denominators(schema, receipt):
    value = schema.get('global_denominators')
    matrix.exact(value, DENOMINATORS)
    for count in value.values():
        matrix.integer(count, 0, tabular.MAX_COUNT)
    snapshots = matrix.integer(value['snapshot_count'], 2, membership.MAX_SNAPSHOTS)
    matrix.integer(value['supplied_selection_snapshot_count'], 0, snapshots)
    matrix.integer(value['original_artifact_count'], 0, membership.MAX_SOURCE_ROWS)
    matrix.integer(value['selected_candidate_count'], 0, membership.MAX_CANDIDATE_ROWS)
    require(value['snapshot_count'] == receipt['snapshot_count']
            and value['supplied_selection_snapshot_count'] == receipt['supplied_selection_snapshot_count']
            and value['pair_count'] == snapshots*(snapshots-1)//2
            and value['literal_occurrence_count'] ==
                value['retained_occurrence_count'] + value['unretained_occurrence_count'],
            'Exact private table global denominators required')
    return value


def _snapshot_population(rows, denominators):
    count = denominators['snapshot_count']
    require(len(rows) == count
            and [row['snapshot_ordinal'] for row in rows] == list(range(1, count+1)),
            'Exact complete ordered private snapshot population required')
    ordinals, ledger_pins = [], set()
    for row in rows:
        active = row['selection_artifact_supplied']
        require(ledger.MODES[row['mode']][1] is active
                and row['ledger_sha256'] not in ledger_pins,
                'Exact distinct snapshot and mode selection identity required')
        ledger_pins.add(row['ledger_sha256'])
        selected = row['selected_occurrence_count']
        counts = [row['selected_'+kind+'_bytes'] for kind in membership.KINDS]
        if active:
            ordinals.append(row['snapshot_ordinal'])
            require(matrix.pin(row['selection_artifact_sha256'])
                    and type(selected) is int
                    and 0 <= selected <= denominators['retained_occurrence_count']
                    and all(type(value) is int for value in counts)
                    and counts[1] == counts[2] + counts[3],
                    'Exact supplied snapshot selected counts required')
        else:
            require(row['selection_artifact_sha256'] is None and selected is None
                    and all(value is None for value in counts),
                    'Unavailable selection artifact must not imply zero counts')
    require(len(ordinals) == denominators['supplied_selection_snapshot_count'],
            'Exact supplied selection snapshot denominator required')
    return tuple(ordinals)


def _identities(denominators):
    identities = [('global-'+kind, 'global', kind, None, None) for kind in membership.KINDS]
    identities.extend(('source-%03d' % i, 'artifact', 'source', i, None)
                      for i in range(1, denominators['original_artifact_count']+1))
    for i in range(1, denominators['selected_candidate_count']+1):
        identities.extend(('candidate-%03d-' % i+kind, 'candidate', kind, None, 'A%03d' % i)
                          for kind in membership.KINDS[1:])
    return identities


def _population_rows(rows, denominators, ordinals, receipt):
    identities = _identities(denominators)
    require(len(rows) == len(identities) == receipt['population_count'],
            'Exact complete original coordinate population required')
    source_bytes = 0
    candidate_sizes = {}
    for row, identity in zip(rows, identities):
        name, scope, kind, artifact, portable = identity
        require((row['population_id'], row['scope'], row['population_kind'],
                 row['artifact_ordinal'], row['portable_reference']) == identity
                and row['supplied_selection_snapshot_count'] == len(ordinals),
                'Exact ordered private coordinate population identity required')
        size = row['original_coordinate_space_bytes']
        retained = row['retained_distinct_byte_count']
        if scope == 'global':
            require(size is None, 'Global coordinate size must remain unavailable')
        else:
            require(type(size) is int and retained <= size,
                    'Retained union exceeds exact coordinate population')
            if scope == 'artifact':
                source_bytes += size
            else:
                require(portable not in candidate_sizes or candidate_sizes[portable] == size,
                        'Candidate coordinate sizes must agree across copied and marker partitions')
                candidate_sizes[portable] = size
    require(source_bytes == denominators['original_material_byte_count'],
            'Exact original material byte denominator required')
    return {row['population_id']: row for row in rows}


def _related(rows, population_rows):
    result = defaultdict(list)
    for row in rows:
        identity = row['population_id']
        require(identity in population_rows, 'Unknown private population foreign key')
        result[identity].append(row)
    return result


def _descriptions(rows, population_rows, snapshots, ordinals):
    groups = _related(rows[tabular.GROUPS], population_rows)
    histograms = _related(rows[tabular.HISTOGRAMS], population_rows)
    by_snapshot = _related(rows[tabular.BY_SNAPSHOT], population_rows)
    result = {}
    expected_group_rows, expected_hist_rows, expected_by_rows = [], [], []
    for identity, row in population_rows.items():
        counts = Counter() if ordinals else None
        if ordinals:
            for group in groups[identity]:
                selected = membership._ordinal_population(group['selected_snapshot_ordinals'])
                size = matrix.integer(group['distinct_byte_count'], 1, tabular.MAX_COUNT)
                require(set(selected) <= set(ordinals) and selected not in counts
                        and len(selected) == group['selected_snapshot_count'],
                        'Exact distinct supplied selection membership group required')
                counts[selected] = size
        else:
            require(not groups[identity] and not histograms[identity],
                    'Unavailable selection population cannot invent groups or histogram')
        description = membership._describe(row['retained_distinct_byte_count'], counts, ordinals)
        for key in ('selected_at_least_once_distinct_byte_count',
                    'selected_in_every_supplied_selection_distinct_byte_count',
                    'selected_in_no_supplied_selection_distinct_byte_count'):
            require(row[key] == description[key], 'Private population selected denominator differs')
        result[identity] = description
        for group in description['membership_groups'] or []:
            selected = group['selected_snapshot_ordinals']
            expected_group_rows.append({
                'population_id': identity, 'selected_snapshot_ordinals': selected,
                'selected_snapshot_count': len(selected), 'distinct_byte_count': group['distinct_byte_count'],
            })
        for bucket in description['selected_snapshot_count_histogram'] or []:
            expected_hist_rows.append({'population_id': identity, **bucket})
        observed = {item['snapshot_ordinal']: item['distinct_byte_count']
                    for item in description['selected_distinct_byte_count_by_snapshot'] or []}
        for snapshot in snapshots:
            n = snapshot['snapshot_ordinal']
            expected_by_rows.append({
                'population_id': identity, 'snapshot_ordinal': n,
                'selection_artifact_supplied': n in ordinals,
                'selected_distinct_byte_count': observed.get(n),
            })
    require(rows[tabular.GROUPS] == expected_group_rows
            and rows[tabular.HISTOGRAMS] == expected_hist_rows
            and rows[tabular.BY_SNAPSHOT] == expected_by_rows,
            'Exact complete canonical group, histogram and snapshot relation required')
    return result


def _reconcile(rows, denominators, receipt):
    snapshots = rows[tabular.SNAPSHOTS]
    ordinals = _snapshot_population(snapshots, denominators)
    population_rows = _population_rows(rows[tabular.POPULATIONS], denominators, ordinals, receipt)
    descriptions = _descriptions(rows, population_rows, snapshots, ordinals)
    globals_by_kind = {}
    for kind in membership.KINDS:
        identity = 'global-'+kind
        global_description = descriptions[identity]
        rows_of_kind = [descriptions[name] for name, row in population_rows.items()
                        if row['scope'] != 'global' and row['population_kind'] == kind]
        require(global_description == membership._sum_descriptions(rows_of_kind, ordinals),
                'Global membership totals differ from original row populations')
        globals_by_kind[kind] = global_description
    membership._partition(globals_by_kind['candidate'], globals_by_kind['copied_candidate'],
                          globals_by_kind['marker_candidate'], ordinals)
    for i in range(1, denominators['selected_candidate_count']+1):
        prefix = 'candidate-%03d-' % i
        membership._partition(descriptions[prefix+'candidate'], descriptions[prefix+'copied_candidate'],
                              descriptions[prefix+'marker_candidate'], ordinals)
    for snapshot in snapshots:
        n = snapshot['snapshot_ordinal']
        for kind, description in globals_by_kind.items():
            value = None if n not in ordinals else next(
                row['distinct_byte_count'] for row in description['selected_distinct_byte_count_by_snapshot']
                if row['snapshot_ordinal'] == n)
            require(snapshot['selected_'+kind+'_bytes'] == value,
                    'Snapshot selected byte count differs from global population')
    return ordinals, globals_by_kind


def verify_files(files, expected):
    """Check exact package bytes and relationships; return typed rows and receipt."""
    require(type(files) is dict and set(files) == set(tabular.LIMITS)
            and all(type(raw) is bytes for raw in files.values()),
            'Exact fixed private table file population required')
    receipt = _receipt(files[tabular.RECEIPT], expected)
    handoffop._bounded(files, tabular.LIMITS, receipt['maximum_package_bytes'])
    manifest = handoffop._manifest({name: raw for name, raw in files.items() if name != tabular.RECEIPT})
    require(receipt['files'] == manifest, 'Exact retained private table file manifest differs')
    rows = {name: _decode_table(name, files[name]) for name in tabular.FIELDS}
    require(receipt['table_row_counts'] == [
        {'name': name, 'row_count_excluding_header': len(entries)} for name, entries in rows.items()],
        'Exact retained private table row counts differ')
    schema = _json(files[tabular.SCHEMA], tabular.MAX_SCHEMA_BYTES)
    denominators = _denominators(schema, receipt)
    # Regenerate the full fixed dictionary: no arbitrary schema text,
    # path references, hidden extra fields or altered interpretation flags.
    require(schema == tabular.dictionary(denominators,
                                         receipt['branch_analysis_review_selection_membership_sha256'], rows),
            'Exact fixed private table dictionary differs')
    ordinals, populations = _reconcile(rows, denominators, receipt)
    result = _seal({
        'format': FORMAT, 'branch_analysis_review_selection_membership_tables_sha256': expected,
        **{key: receipt[key] for key in RECEIPT_PINS},
        'package_file_count': len(files), 'package_byte_count': sum(map(len, files.values())),
        'files': handoffop._manifest(files),
        'table_row_counts': receipt['table_row_counts'],
        'population_count': receipt['population_count'],
        'global_denominators': denominators,
        'supplied_selection_snapshot_ordinals': list(ordinals),
        'missing_selection_snapshot_ordinals': [
            n for n in range(1, denominators['snapshot_count']+1) if n not in ordinals],
        'global_membership_populations': [
            {'population': kind, **populations[kind]} for kind in membership.KINDS],
        'independent_retained_package_receipt_digest_checked': True,
        'all_fixed_package_file_bytes_checked': True,
        'fixed_dictionary_and_typed_rows_checked': True,
        'primary_keys_relations_and_group_denominators_checked': True,
        'global_and_row_populations_reconciled': True,
        'metadata_only_private_package_verification': True,
        'authoritative_original_source_replay_still_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }, PIN, MAX_RECEIPT_BYTES)
    return rows, result


def _read_package(root, expected, extras=()):
    root = clientop._root(Path(root), verify=True)
    operator._separate([root, *map(review._path, extras)])
    clientop.ws.exact_names(root, tuple(tabular.LIMITS))
    # Authenticate the receipt before reading the other fixed files.
    raw = storage._private_bytes(root/tabular.RECEIPT, tabular.MAX_RECEIPT_BYTES)
    receipt = _receipt(raw, expected)
    files = {tabular.RECEIPT: raw}
    total = len(raw)
    for name, limit in tabular.LIMITS.items():
        if name == tabular.RECEIPT:
            continue
        files[name] = storage._private_bytes(root/name, limit)
        total += len(files[name])
        require(total <= receipt['maximum_package_bytes'], 'Private package exceeds original budget')
    rows, result = verify_files(files, expected)
    clientop.ws.exact_names(root, tuple(tabular.LIMITS))
    for name, content in files.items():
        reviewop._repeat(root/name, content, tabular.LIMITS[name])
    clientop.ws.exact_names(root, tuple(tabular.LIMITS))
    return rows, result


def preview(root, expected, *, confirmed=False, extras=()):
    require(confirmed is True, 'Explicit local private table package verification required')
    return _read_package(root, expected, extras)[1]


def retain(root, expected, *, target, verification_pin, confirmed=False, verify=False):
    require(confirmed is True and matrix.pin(verification_pin),
            'Explicit local verification retention and independent preview digest required')
    target = review._path(target)
    result = preview(root, expected, confirmed=True, extras=[target])
    require(result[PIN] == verification_pin, 'Original exact private verification preview changed')
    raw = canonical(result)
    if not verify:
        operator._save(target, raw, MAX_RECEIPT_BYTES)
    reviewop._repeat(target, raw, MAX_RECEIPT_BYTES)
    return result


def page(root, expected, verification_pin, family, offset, limit, *, confirmed=False):
    require(confirmed is True and family in FAMILIES,
            'Explicit local private package table page required')
    rows, value = _read_package(root, expected)
    _check(value, verification_pin, PIN, FORMAT, MAX_RECEIPT_BYTES)
    population = rows[FAMILIES[family]]
    matrix.integer(offset, 0, len(population))
    matrix.integer(limit, 1, MAX_PAGE_ROWS)
    end = min(offset+limit, len(population))
    return _seal({
        'format': PAGE, 'branch_analysis_review_selection_membership_tables_verification_sha256': verification_pin,
        'branch_analysis_review_selection_membership_tables_sha256': expected,
        'family': family, 'offset': offset, 'limit': limit,
        'original_row_count': len(population), 'returned_row_count': end-offset,
        'remaining_row_count': len(population)-end,
        'next_offset': end if end < len(population) else None,
        'global_denominators': value['global_denominators'],
        'supplied_selection_snapshot_ordinals': value['supplied_selection_snapshot_ordinals'],
        'missing_selection_snapshot_ordinals': value['missing_selection_snapshot_ordinals'],
        'rows': population[offset:end],
        'authoritative_original_source_replay_still_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }, PAGE_PIN, MAX_PAGE_BYTES)


def main(argv=None):
    parser = profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=profile._Parser)
    for operation in ('preview', 'export', 'verify', 'page'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--retained-selection-membership-tables', type=Path, required=True)
        p.add_argument('--selection-membership-tables-sha256', required=True)
        p.add_argument('--confirm-local-membership-table-verification', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation in ('export', 'verify'):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
        if operation == 'page':
            p.add_argument('--verification-sha256', required=True)
            p.add_argument('--family', choices=tuple(FAMILIES), required=True)
            p.add_argument('--offset', type=int, default=0)
            p.add_argument('--limit', type=int, default=20)
    a = parser.parse_args(argv)
    try:
        args = (a.retained_selection_membership_tables, a.selection_membership_tables_sha256)
        if a.operation == 'page':
            require(a.show_private_json, 'Explicit private typed table page disclosure required')
            result = page(*args, a.verification_sha256, a.family, a.offset, a.limit, confirmed=True)
            key = PAGE_PIN
        elif a.operation == 'preview':
            result = preview(*args, confirmed=True)
            key = PIN
        else:
            result = retain(*args, target=a.output, verification_pin=a.expected_sha256,
                            confirmed=True, verify=a.operation == 'verify')
            key = PIN
        print(canonical(result).decode('ascii') if a.show_private_json else result[key])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError, csv.Error):
        parser.exit(2, 'Private table package verification refused; inspect exact package bytes and independent digest.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
