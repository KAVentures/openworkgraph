"""Deterministic private tabular membership export, synthetic inputs only."""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
from io import StringIO
import csv
import json

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_operator as tabular
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_operator as membership
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_operator as comparison
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_operator as ledger
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_quote_provenance_operator as provenance
from test_advisory_manual_evidence_profile_branch import population, retained, pin, save
from test_advisory_manual_evidence_profile_branch_review import (
    roster_value, followup_queue, material_summary, retained_review, retained_followup,
    retained_material, retained_excerpt, retained_mask, retained_analysis_handoff,
    retained_human_analysis_review,
)
from test_advisory_manual_evidence_profile_branch_provenance import (
    journey, make_journey, trace, context_projection, reviewed_context_projection,
    retained_context_packet,
)
from test_advisory_manual_evidence_profile_branch_review_ledger import (
    complete, inputs, claim_binding, selection_binding, retained_ledger_inputs,
)
from test_advisory_manual_evidence_profile_branch_review_ledger_comparison import (
    compare, ledger_for, snapshot, alternate, retained_comparison,
)
from test_advisory_manual_evidence_profile_branch_review_ledger_comparison_membership import (
    report_for, populations,
)


def parsed(files):
    return {name: list(csv.DictReader(StringIO(files[name].decode('ascii'))))
            for name in tabular.FIELDS}


def population_key(kind):
    return 'global-' + kind


def read_group(label):
    return () if label == 'none' else tuple(int(value[1:]) for value in label.split('_'))


def nullable_int(value):
    return None if value == '' else int(value)


def group_counter(rows, identity):
    return Counter({read_group(row['selected_snapshot_ordinals']): int(row['distinct_byte_count'])
                    for row in rows if row['population_id'] == identity})


@pytest.mark.parametrize('modes,supplied', [
    (('baseline', 'claims'), []),
    (('baseline', 'selection'), [2]),
    (('claims', 'contexts'), [2]),
    (('claim-selection', 'combined'), [1, 2]),
    (tuple(ledger.MODES), [3, 4, 5, 6]),
])
def test_exact_package_preserves_original_populations_and_null_versus_zero(complete, modes, supplied):
    value = report_for(complete, modes)
    expected = value[membership.PIN]
    files, receipt = tabular.project(value, expected, tabular.MAX_PACKAGE_BYTES)
    assert set(files) == set(tabular.LIMITS)
    assert receipt['snapshot_count'] == len(modes)
    assert receipt['supplied_selection_snapshot_count'] == len(supplied)
    assert receipt['population_count'] == 4 + 3 + 3*2
    assert receipt['membership_report_bytes_sha256'] == sha256(membership.canonical(value)).hexdigest()
    assert receipt['branch_analysis_review_selection_membership_sha256'] == expected
    assert all(receipt[key] is False for key in tabular.FALSE_FIELDS)
    assert tabular.project(value, expected, tabular.MAX_PACKAGE_BYTES) == (files, receipt)
    assert receipt[tabular.PIN] == tabular.digest(
        {key: item for key, item in receipt.items() if key != tabular.PIN})
    by_file = {row['name']: row for row in receipt['files']}
    assert set(by_file) == set(files) - {tabular.RECEIPT}
    for name, metadata in by_file.items():
        assert metadata['byte_count'] == len(files[name])
        assert metadata['bytes_sha256'] == sha256(files[name]).hexdigest()
    rows = parsed(files)
    assert len(rows[tabular.SNAPSHOTS]) == len(modes)
    assert len(rows[tabular.POPULATIONS]) == receipt['population_count']
    assert len(rows[tabular.BY_SNAPSHOT]) == receipt['population_count'] * len(modes)
    assert len(rows[tabular.HISTOGRAMS]) == (
        receipt['population_count'] * (len(supplied)+1) if supplied else 0)
    assert {row['mode'] for row in rows[tabular.SNAPSHOTS]} == set(modes)
    for row in rows[tabular.SNAPSHOTS]:
        active = int(row['snapshot_ordinal']) in supplied
        assert row['selection_artifact_supplied'] == ('true' if active else 'false')
        if active:
            assert tabular.matrix.pin(row['selection_artifact_sha256'])
            assert int(row['selected_occurrence_count']) == 4
        else:
            assert row['selection_artifact_sha256'] == row['selected_occurrence_count'] == ''
            assert all(row['selected_'+kind+'_bytes'] == '' for kind in membership.KINDS)
    for population in rows[tabular.POPULATIONS]:
        if not supplied:
            assert population['selected_at_least_once_distinct_byte_count'] == ''
            assert population['selected_in_every_supplied_selection_distinct_byte_count'] == ''
            assert population['selected_in_no_supplied_selection_distinct_byte_count'] == ''
        else:
            assert int(population['selected_at_least_once_distinct_byte_count']) >= 0
            assert int(population['selected_in_no_supplied_selection_distinct_byte_count']) >= 0
        if population['scope'] == 'global':
            assert population['artifact_ordinal'] == population['portable_reference'] == ''
            assert population['original_coordinate_space_bytes'] == ''
        elif population['scope'] == 'artifact':
            assert int(population['artifact_ordinal']) in (1, 2, 3)
            assert population['portable_reference'] == ''
        else:
            assert population['artifact_ordinal'] == ''
            assert population['portable_reference'] in ('A001', 'A002')


def test_every_global_table_population_can_be_reconstructed_from_groups_and_histograms(complete):
    value = report_for(complete, tuple(ledger.MODES))
    files, _ = tabular.project(value, value[membership.PIN], tabular.MAX_PACKAGE_BYTES)
    rows = parsed(files)
    source = populations(value)
    for kind in membership.KINDS:
        identity = population_key(kind)
        expected = source[kind]
        groups = group_counter(rows[tabular.GROUPS], identity)
        assert groups == membership._counter(expected)
        assert sum(groups.values()) == expected['retained_distinct_byte_count']
        hist = {int(row['selected_snapshot_count']): int(row['distinct_byte_count'])
                for row in rows[tabular.HISTOGRAMS] if row['population_id'] == identity}
        assert hist == {row['selected_snapshot_count']: row['distinct_byte_count']
                        for row in expected['selected_snapshot_count_histogram']}
        assert set(hist) == set(range(5))
        by_snapshot = {int(row['snapshot_ordinal']): nullable_int(row['selected_distinct_byte_count'])
                       for row in rows[tabular.BY_SNAPSHOT] if row['population_id'] == identity}
        assert set(by_snapshot) == set(range(1, 7))
        for ordinal in range(1, 7):
            assert by_snapshot[ordinal] == (None if ordinal <= 2 else
                sum(size for group, size in groups.items() if ordinal in group))
        assert set(groups) <= {(), (3, 4, 5, 6)}
    for row in rows[tabular.GROUPS]:
        assert row['selected_snapshot_ordinals'] in ('none', 's3_s4_s5_s6')
        assert int(row['selected_snapshot_count']) == len(read_group(row['selected_snapshot_ordinals']))


def test_row_population_totals_reconcile_with_global_without_double_counting(complete):
    value = report_for(complete, tuple(ledger.MODES))
    files, _ = tabular.project(value, value[membership.PIN], tabular.MAX_PACKAGE_BYTES)
    rows = parsed(files)
    for kind in membership.KINDS:
        global_id = population_key(kind)
        global_groups = group_counter(rows[tabular.GROUPS], global_id)
        row_groups = Counter()
        for row in rows[tabular.POPULATIONS]:
            if row['scope'] != 'global' and row['population_kind'] == kind:
                row_groups.update(group_counter(rows[tabular.GROUPS], row['population_id']))
        assert global_groups == row_groups
    assert group_counter(rows[tabular.GROUPS], 'global-candidate') == (
        group_counter(rows[tabular.GROUPS], 'global-copied_candidate') +
        group_counter(rows[tabular.GROUPS], 'global-marker_candidate'))
    for i in (1, 2):
        prefix = 'candidate-%03d-' % i
        assert group_counter(rows[tabular.GROUPS], prefix+'candidate') == (
            group_counter(rows[tabular.GROUPS], prefix+'copied_candidate') +
            group_counter(rows[tabular.GROUPS], prefix+'marker_candidate'))


def test_no_supplied_selection_has_header_only_groups_and_histograms(complete):
    value = report_for(complete, ('baseline', 'claims'))
    files, receipt = tabular.project(value, value[membership.PIN], tabular.MAX_PACKAGE_BYTES)
    rows = parsed(files)
    assert rows[tabular.GROUPS] == rows[tabular.HISTOGRAMS] == []
    assert files[tabular.GROUPS].count(b'\n') == files[tabular.HISTOGRAMS].count(b'\n') == 1
    assert all(row['selected_distinct_byte_count'] == '' for row in rows[tabular.BY_SNAPSHOT])
    assert receipt['supplied_selection_snapshot_count'] == 0


def test_explicit_empty_selection_has_observed_zero_and_none_membership(journey):
    report = trace(journey)
    report_pin = report[provenance.PIN]
    source = journey[0][3]
    base = ledger.project('baseline', report, report_pin, source)
    empty = ledger.project('selection', report, report_pin, source,
                           selection_binding=selection_binding(report, [[], [], [], []]))
    compared = comparison.project(report, report_pin, pin('index'), [snapshot(base), snapshot(empty)])
    value = membership.project(report, report_pin, compared, compared[comparison.PIN])
    files, _ = tabular.project(value, value[membership.PIN], tabular.MAX_PACKAGE_BYTES)
    rows = parsed(files)
    assert rows[tabular.SNAPSHOTS][0]['selected_source_bytes'] == ''
    assert rows[tabular.SNAPSHOTS][1]['selected_source_bytes'] == '0'
    assert all(row['selected_snapshot_ordinals'] == 'none' for row in rows[tabular.GROUPS])
    assert all(row['selected_snapshot_count'] == '0' for row in rows[tabular.GROUPS])
    for row in rows[tabular.HISTOGRAMS]:
        if row['selected_snapshot_count'] == '1':
            assert row['distinct_byte_count'] == '0'


def test_data_dictionary_declares_every_table_type_primary_key_and_relationship(complete):
    value = report_for(complete, tuple(ledger.MODES))
    files, _ = tabular.project(value, value[membership.PIN], tabular.MAX_PACKAGE_BYTES)
    schema = json.loads(files[tabular.SCHEMA])
    rows = parsed(files)
    assert schema['format'] == tabular.DICTIONARY
    assert schema['nullable_blank_means_unavailable_only']
    assert schema['numeric_zero_means_observed_zero']
    assert schema['empty_membership_ordinal_set_label'] == 'none'
    assert schema['nonempty_membership_ordinal_prefix'] == 's'
    assert schema['global_and_row_populations_must_not_be_added_together']
    assert schema['retained_denominator_excludes_unretained_matches_and_context_expansion']
    assert schema['global_denominators']['literal_occurrence_count'] == 7
    assert schema['global_denominators']['supplied_selection_snapshot_count'] == 4
    for table in schema['tables']:
        name = table['name']
        columns = table['columns']
        assert table['row_count_excluding_header'] == len(rows[name])
        assert table['primary_key'] == list(tabular.KEYS[name])
        assert [(column['name'], column['type'], column['nullable']) for column in columns] == list(tabular.FIELDS[name])
        seen = set()
        for row in rows[name]:
            identity = tuple(row[key] for key in table['primary_key'])
            assert identity not in seen
            seen.add(identity)
            for column in columns:
                if not column['nullable']:
                    assert row[column['name']] != ''
    for relation in schema['relations']:
        allowed = {row[relation['parent_field']] for row in rows[relation['parent_table']]}
        assert all(row[relation['field']] in allowed for row in rows[relation['table']])
    assert all(schema[key] is False for key in tabular.FALSE_FIELDS)


@pytest.mark.parametrize('value,kind,nullable', [
    ('=1+1', 'mode', False), ('+SUM(A1)', 'mode', False), ('-1', 'mode', False),
    ('@command', 'mode', False), ('\tcommand', 'mode', False), ('baseline\n', 'mode', False),
    ('../../private', 'population_id', False), ('A001,private', 'portable_reference', False),
    ('unrecognized', 'kind', False), ('unknown', 'scope', False),
    ('0'*63, 'digest', False), ('G'*64, 'digest', False),
    (True, 'count', False), (-1, 'count', False), (1.0, 'count', False),
    (0, 'ordinal', False), (129, 'artifact_ordinal', False),
    ([1, 1], 'ordinal_set', False), ([2, 1], 'ordinal_set', False),
    ([0], 'ordinal_set', False), (None, 'count', False), ('true', 'boolean', False),
])
def test_fixed_cell_contract_refuses_arbitrary_text_invalid_identifiers_and_noninteger_counts(value, kind, nullable):
    with pytest.raises(ValueError):
        tabular._cell(value, kind, nullable)


def test_csv_rejects_duplicate_primary_key_and_unexpected_cell_fields(complete):
    value = report_for(complete, tuple(ledger.MODES))
    tables = tabular.tables(value, value[membership.PIN])
    with pytest.raises(ValueError, match='Duplicate'):
        tabular._csv(tabular.SNAPSHOTS, [tables[tabular.SNAPSHOTS][0]]*2)
    row = dict(tables[tabular.SNAPSHOTS][0], private_text='sensitive')
    with pytest.raises(ValueError, match='Unexpected object fields'):
        tabular._csv(tabular.SNAPSHOTS, [row])


@pytest.mark.parametrize('mutate', [
    lambda v: v['populations'][0]['membership_groups'][0].update(distinct_byte_count=99),
    lambda v: v['populations'][0]['selected_snapshot_count_histogram'][0].update(distinct_byte_count=99),
    lambda v: v['sources'][1]['source_membership'].update(retained_distinct_byte_count=99),
    lambda v: v['sources'][1].update(original_artifact_byte_count=1),
    lambda v: v['candidates'][0].update(portable_reference='=1+1'),
    lambda v: v['snapshots'][2].update(selection_artifact_supplied=False),
    lambda v: v['snapshots'][2]['selected_distinct_byte_counts'].update(source=999),
    lambda v: v['snapshots'][0].update(selected_occurrence_count=0),
    lambda v: v.update(original_material_byte_count=0),
    lambda v: v.update(unretained_occurrence_count=99),
    lambda v: v.update(execution_authorized=True),
])
def test_resealed_inconsistent_membership_cannot_enter_tabular_export(complete, mutate):
    changed = deepcopy(report_for(complete, tuple(ledger.MODES)))
    mutate(changed)
    changed.pop(membership.PIN)
    changed[membership.PIN] = membership.digest(changed)
    with pytest.raises(ValueError):
        tabular.project(changed, changed[membership.PIN], tabular.MAX_PACKAGE_BYTES)


def test_exact_digest_and_package_budget_required(complete):
    value = report_for(complete, tuple(ledger.MODES))
    expected = value[membership.PIN]
    with pytest.raises(ValueError):
        tabular.project(value, '0'*64, tabular.MAX_PACKAGE_BYTES)
    with pytest.raises(ValueError):
        tabular.project(value, expected, 1)
    with pytest.raises(ValueError):
        tabular.project(value, expected, tabular.MAX_PACKAGE_BYTES+1)
    files, _ = tabular.project(value, expected, tabular.MAX_PACKAGE_BYTES)
    for raw in files.values():
        for prohibited in (b'SECRET', b'Private claim review reason', b'Private context review reason',
                           b'An unverified statement', b'before [MASKED] after',
                           b'Entirely omitted private artifact', b'Second retained candidate',
                           b'private suffix', b'[MASKED]', b'start_byte', b'end_byte_exclusive'):
            assert prohibited not in raw
        assert b'\x00' not in raw
    for name in tabular.FIELDS:
        for row in parsed(files)[name]:
            assert all(not cell.startswith(('=', '+', '-', '@', '\t', '\r')) for cell in row.values())


@pytest.fixture
def retained_membership_for_tables(retained_comparison, tmp_path):
    args, confirmations, _ = retained_comparison
    compared = comparison.preview(*args, confirmed=True, confirmations=confirmations)
    comparison_path = tmp_path / 'exact-private-comparison-for-tables.json'
    comparison.retain(*args, target=comparison_path, expected=compared[comparison.PIN],
                      confirmed=True, confirmations=confirmations)
    bound = (args, comparison_path, compared[comparison.PIN])
    value = membership.preview(*bound, confirmed=True, confirmations=confirmations)
    membership_path = tmp_path/'exact-private-membership-for-tables.json'
    membership.retain(*bound, target=membership_path, expected=value[membership.PIN],
                      confirmed=True, confirmations=confirmations)
    return (*bound, membership_path, value[membership.PIN], tabular.MAX_PACKAGE_BYTES), confirmations


def test_retained_tables_replay_exact_chain_and_verify_every_file(retained_membership_for_tables, tmp_path):
    args, controls = retained_membership_for_tables
    with pytest.raises(ValueError):
        tabular.preview(*args, confirmations=controls)
    result = tabular.preview(*args, confirmed=True, confirmations=controls)
    root = tmp_path/'exact-private-membership-tables'
    with pytest.raises(ValueError):
        tabular.retain(*args, target=root, expected='0'*64, confirmed=True, confirmations=controls)
    assert not root.exists()
    assert tabular.retain(*args, target=root, expected=result[tabular.PIN],
                          confirmed=True, confirmations=controls) == result
    assert tabular.retain(*args, target=root, expected=result[tabular.PIN],
                          confirmed=True, confirmations=controls, verify=True) == result
    assert {path.name for path in root.iterdir()} == set(tabular.LIMITS)
    assert all(str(tmp_path).encode() not in path.read_bytes() for path in root.iterdir())
    with pytest.raises(ValueError):
        tabular.retain(*args, target=root.parent, expected=result[tabular.PIN],
                        confirmed=True, confirmations=controls, verify=True)
    (root/tabular.GROUPS).write_bytes(b'changed')
    with pytest.raises(ValueError):
        tabular.retain(*args, target=root, expected=result[tabular.PIN],
                        confirmed=True, confirmations=controls, verify=True)
    args[3].write_bytes(b'changed')
    with pytest.raises(ValueError):
        tabular.preview(*args, confirmed=True, confirmations=controls)
