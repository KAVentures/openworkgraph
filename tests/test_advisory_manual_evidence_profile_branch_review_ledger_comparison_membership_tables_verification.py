"""Independent retained private table verification, with synthetic fixtures only."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import json
import os

import pytest

from evals import advisory_investigation as cli
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_verification_operator as verifier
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


def package(complete, modes=tuple(ledger.MODES)):
    value = report_for(complete, modes)
    files, receipt = tabular.project(value, value[membership.PIN], tabular.MAX_PACKAGE_BYTES)
    return value, files, receipt


def reseal(files, receipt):
    """Test adversarially re-pinned package: internal consistency still matters."""
    value = deepcopy(receipt)
    value['files'] = verifier.handoffop._manifest(
        {name: raw for name, raw in files.items() if name != tabular.RECEIPT})
    value.pop(tabular.PIN)
    value[tabular.PIN] = tabular.digest(value)
    files[tabular.RECEIPT] = tabular.canonical(value)
    return files, value[tabular.PIN]


def rewrite_rows(files, receipt, rows):
    changed = dict(files)
    for name, values in rows.items():
        changed[name] = tabular._csv(name, values)
    return reseal(changed, receipt)


@pytest.mark.parametrize('modes,supplied', [
    (('baseline', 'claims'), []),
    (('baseline', 'selection'), [2]),
    (('claims', 'contexts'), [2]),
    (('claim-selection', 'combined'), [1, 2]),
    (tuple(ledger.MODES), [3, 4, 5, 6]),
])
def test_exact_downstream_verification_reproduces_typed_tables_and_membership_populations(
        complete, modes, supplied):
    value, files, receipt = package(complete, modes)
    expected = receipt[tabular.PIN]
    rows, result = verifier.verify_files(files, expected)
    assert rows == tabular.tables(value, value[membership.PIN])
    assert result['format'] == verifier.FORMAT
    assert result['branch_analysis_review_selection_membership_tables_sha256'] == expected
    assert result['global_membership_populations'] == value['populations']
    assert result['global_denominators'] == json.loads(files[tabular.SCHEMA])['global_denominators']
    assert result['supplied_selection_snapshot_ordinals'] == supplied
    assert result['missing_selection_snapshot_ordinals'] == [
        n for n in range(1, len(modes)+1) if n not in supplied]
    assert result['population_count'] == 13
    assert result['package_file_count'] == len(files) == 7
    assert result['package_byte_count'] == sum(map(len, files.values()))
    assert result['files'] == verifier.handoffop._manifest(files)
    assert result['table_row_counts'] == receipt['table_row_counts']
    assert result['independent_retained_package_receipt_digest_checked']
    assert result['all_fixed_package_file_bytes_checked']
    assert result['primary_keys_relations_and_group_denominators_checked']
    assert result['authoritative_original_source_replay_still_required']
    assert all(result[field] is False for field in verifier.FALSE_FIELDS)
    assert verifier.verify_files(files, expected) == (rows, result)


def test_missing_selection_preserves_null_and_header_only_tables(complete):
    _, files, receipt = package(complete, ('baseline', 'claims'))
    rows, result = verifier.verify_files(files, receipt[tabular.PIN])
    assert rows[tabular.GROUPS] == rows[tabular.HISTOGRAMS] == []
    assert all(row['selected_distinct_byte_count'] is None for row in rows[tabular.BY_SNAPSHOT])
    assert all(row['membership_groups'] is None for row in result['global_membership_populations'])
    assert result['supplied_selection_snapshot_ordinals'] == []


def test_explicit_empty_selection_remains_observed_zero_after_typed_decode(journey):
    report = trace(journey)
    report_pin = report[provenance.PIN]
    source = journey[0][3]
    base = ledger.project('baseline', report, report_pin, source)
    empty = ledger.project('selection', report, report_pin, source,
                           selection_binding=selection_binding(report, [[], [], [], []]))
    compared = comparison.project(report, report_pin, pin('index'), [snapshot(base), snapshot(empty)])
    value = membership.project(report, report_pin, compared, compared[comparison.PIN])
    files, receipt = tabular.project(value, value[membership.PIN], tabular.MAX_PACKAGE_BYTES)
    rows, result = verifier.verify_files(files, receipt[tabular.PIN])
    assert rows[tabular.SNAPSHOTS][0]['selected_source_bytes'] is None
    assert rows[tabular.SNAPSHOTS][1]['selected_source_bytes'] == 0
    assert all(row['selected_snapshot_ordinals'] == [] for row in rows[tabular.GROUPS])
    assert all(row['selected_snapshot_count'] == 0 for row in rows[tabular.GROUPS])
    assert all(row['selected_at_least_once_distinct_byte_count'] == 0
               for row in result['global_membership_populations'])


@pytest.mark.parametrize('cell,kind,nullable', [
    ('00', 'count', False), ('01', 'ordinal', False), ('-1', 'count', False),
    ('1.0', 'count', False), ('1e2', 'count', False), (' 1', 'count', False),
    ('999999999', 'count', False), ('1', 'boolean', False),
    ('True', 'boolean', False), ('FALSE', 'boolean', False),
    ('s2_s1', 'ordinal_set', False), ('s1_s1', 'ordinal_set', False),
    ('s7', 'ordinal_set', False), ('1-2', 'ordinal_set', False),
    ('', 'ordinal_set', False), ('=1+1', 'mode', False),
    ('+1', 'population_id', False), ('A001,secret', 'portable_reference', False),
    ('a'*65, 'digest', False), ('', 'count', False), ('a'*129, 'digest', False),
])
def test_typed_decoder_refuses_noncanonical_cells_and_arbitrary_text(cell, kind, nullable):
    with pytest.raises(ValueError):
        verifier._decode_cell(cell, kind, nullable)


def test_typed_decoder_distinguishes_empty_ordinal_group_blank_and_zero():
    assert verifier._decode_cell('none', 'ordinal_set', False) == []
    assert verifier._decode_cell('s1_s3_s6', 'ordinal_set', False) == [1, 3, 6]
    assert verifier._decode_cell('', 'count', True) is None
    assert verifier._decode_cell('0', 'count', True) == 0
    assert verifier._decode_cell('false', 'boolean', False) is False


@pytest.mark.parametrize('mutate', [
    lambda raw: raw.replace(b'snapshot_ordinal,', b'"snapshot_ordinal",', 1),
    lambda raw: raw.replace(b'\n', b'\r\n'),
    lambda raw: raw + b'\n',
    lambda raw: raw[:-1],
    lambda raw: raw.replace(b'baseline', b'"baseline"', 1),
    lambda raw: raw.replace(b'baseline', b'=1+1', 1),
    lambda raw: raw + b'\x00',
])
def test_resealed_alternate_or_noncanonical_csv_bytes_refused(complete, mutate):
    _, files, receipt = package(complete)
    files[tabular.SNAPSHOTS] = mutate(files[tabular.SNAPSHOTS])
    changed, expected = reseal(files, receipt)
    with pytest.raises(ValueError):
        verifier.verify_files(changed, expected)


def test_independent_receipt_digest_and_exact_file_population_required(complete):
    _, files, receipt = package(complete)
    expected = receipt[tabular.PIN]
    with pytest.raises(ValueError):
        verifier.verify_files(files, '0'*64)
    changed = dict(files)
    changed[tabular.GROUPS] += b'\n'
    with pytest.raises(ValueError, match='manifest'):
        verifier.verify_files(changed, expected)
    with pytest.raises(ValueError):
        verifier.verify_files(dict(files, unknown=b'private'), expected)
    changed = dict(files)
    changed.pop(tabular.SCHEMA)
    with pytest.raises(ValueError):
        verifier.verify_files(changed, expected)


@pytest.mark.parametrize('mutate', [
    lambda v: v.update(execution_authorized=True),
    lambda v: v.update(private_paths_exported=True),
    lambda v: v.update(authoritative_original_source_replay_still_required=False),
    lambda v: v.update(extra='private'),
    lambda v: v.update(maximum_package_bytes=1),
    lambda v: v.update(population_count=4),
    lambda v: v['table_row_counts'][0].update(row_count_excluding_header=0),
])
def test_resealed_invalid_receipt_contract_refused(complete, mutate):
    _, files, receipt = package(complete)
    mutate(receipt)
    changed, expected = reseal(files, receipt)
    with pytest.raises(ValueError):
        verifier.verify_files(changed, expected)


@pytest.mark.parametrize('mutate', [
    lambda v: v.update(csv_encoding='UTF-8'),
    lambda v: v.update(numeric_zero_means_observed_zero=False),
    lambda v: v.update(extra='private text'),
    lambda v: v['relations'][0].update(parent_table='arbitrary'),
    lambda v: v['tables'][0]['columns'][0].update(nullable=True),
    lambda v: v['global_denominators'].update(original_material_byte_count=0),
    lambda v: v['global_denominators'].update(retained_occurrence_count=99),
])
def test_resealed_dictionary_changes_refused(complete, mutate):
    _, files, receipt = package(complete)
    schema = json.loads(files[tabular.SCHEMA])
    mutate(schema)
    files[tabular.SCHEMA] = tabular.canonical(schema)
    changed, expected = reseal(files, receipt)
    with pytest.raises(ValueError):
        verifier.verify_files(changed, expected)


@pytest.mark.parametrize('name,mutate', [
    (tabular.SNAPSHOTS, lambda rows: rows[0].update(selected_source_bytes=0)),
    (tabular.SNAPSHOTS, lambda rows: rows[2].update(selected_source_bytes=99)),
    (tabular.SNAPSHOTS, lambda rows: rows[2].update(selection_artifact_supplied=False)),
    (tabular.SNAPSHOTS, lambda rows: rows[2].update(ledger_sha256=rows[0]['ledger_sha256'])),
    (tabular.POPULATIONS, lambda rows: rows[0].update(selected_at_least_once_distinct_byte_count=99)),
    (tabular.POPULATIONS, lambda rows: rows[4].update(original_coordinate_space_bytes=0)),
    (tabular.POPULATIONS, lambda rows: rows[7].update(original_coordinate_space_bytes=999)),
    (tabular.GROUPS, lambda rows: rows[0].update(distinct_byte_count=99)),
    (tabular.GROUPS, lambda rows: rows[0].update(selected_snapshot_count=99)),
    (tabular.HISTOGRAMS, lambda rows: rows[0].update(distinct_byte_count=99)),
    (tabular.BY_SNAPSHOT, lambda rows: rows[0].update(selected_distinct_byte_count=0)),
    (tabular.BY_SNAPSHOT, lambda rows: rows[0].update(selection_artifact_supplied=True)),
    (tabular.BY_SNAPSHOT, lambda rows: rows[0].update(population_id='source-999')),
])
def test_resealed_canonical_but_inconsistent_relational_table_rows_refused(complete, name, mutate):
    value, files, receipt = package(complete)
    rows = tabular.tables(value, value[membership.PIN])
    mutate(rows[name])
    changed, expected = rewrite_rows(files, receipt, rows)
    with pytest.raises(ValueError):
        verifier.verify_files(changed, expected)


def test_resealed_row_order_changes_refused(complete):
    value, files, receipt = package(complete)
    rows = tabular.tables(value, value[membership.PIN])
    for name in tabular.FIELDS:
        changed = deepcopy(rows)
        changed[name] = list(reversed(changed[name]))
        assert changed[name] != rows[name]
        package_files, expected = rewrite_rows(files, receipt, changed)
        with pytest.raises(ValueError):
            verifier.verify_files(package_files, expected)


def test_canonical_json_requires_unique_keys_and_exact_encoding():
    for raw in (b'{"x":1,"x":1}', b'{ "x":1}', b'{"x":NaN}', b'[]', b'{"x":1}\n'):
        with pytest.raises(ValueError):
            verifier._json(raw, 128)
    assert verifier._json(b'{"x":1}', 128) == {'x': 1}


@pytest.fixture
def retained_table_package(complete, tmp_path):
    value, files, receipt = package(complete)
    root = tmp_path/'standalone-private-table-package'
    root.mkdir(mode=0o700)
    for name, raw in files.items():
        path = root/name
        path.write_bytes(raw)
        path.chmod(0o600)
    return root, receipt[tabular.PIN], value, files


def test_standalone_retained_package_needs_no_original_evidence_paths(retained_table_package, tmp_path):
    root, expected, value, files = retained_table_package
    with pytest.raises(ValueError):
        verifier.preview(root, expected)
    result = verifier.preview(root, expected, confirmed=True)
    assert result['global_membership_populations'] == value['populations']
    assert result['underlying_source_artifacts_opened'] is False
    assert result['authoritative_original_source_replayed'] is False
    assert str(tmp_path).encode() not in verifier.canonical(result)
    target = tmp_path/'standalone-verification.json'
    with pytest.raises(ValueError):
        verifier.retain(root, expected, target=target, verification_pin='0'*64, confirmed=True)
    assert not target.exists()
    assert verifier.retain(root, expected, target=target,
                           verification_pin=result[verifier.PIN], confirmed=True) == result
    assert verifier.retain(root, expected, target=target,
                           verification_pin=result[verifier.PIN], confirmed=True, verify=True) == result
    assert target.read_bytes() == verifier.canonical(result)
    with pytest.raises(ValueError):
        verifier.retain(root, expected, target=root/'nested.json',
                        verification_pin=result[verifier.PIN], confirmed=True)
    target.write_bytes(b'changed')
    with pytest.raises(ValueError):
        verifier.retain(root, expected, target=target,
                        verification_pin=result[verifier.PIN], confirmed=True, verify=True)


@pytest.mark.parametrize('family', verifier.FAMILIES)
def test_typed_pages_preserve_exact_original_rows_and_global_denominators(retained_table_package, family):
    root, expected, value, files = retained_table_package
    result = verifier.preview(root, expected, confirmed=True)
    rows = tabular.tables(value, value[membership.PIN])[verifier.FAMILIES[family]]
    offset, collected = 0, []
    while True:
        page = verifier.page(root, expected, result[verifier.PIN], family, offset, 13, confirmed=True)
        assert page['original_row_count'] == len(rows)
        assert page['global_denominators'] == result['global_denominators']
        assert page['supplied_selection_snapshot_ordinals'] == [3, 4, 5, 6]
        assert page['missing_selection_snapshot_ordinals'] == [1, 2]
        assert all(page[key] is False for key in verifier.FALSE_FIELDS)
        collected.extend(page['rows'])
        if page['next_offset'] is None:
            break
        offset = page['next_offset']
    assert collected == rows
    with pytest.raises(ValueError):
        verifier.page(root, expected, '0'*64, family, 0, 20, confirmed=True)
    with pytest.raises(ValueError):
        verifier.page(root, expected, result[verifier.PIN], family, len(rows)+1, 20, confirmed=True)


@pytest.mark.parametrize('name', tabular.LIMITS)
def test_retained_package_refuses_changed_individual_file(retained_table_package, name):
    root, expected, _, _ = retained_table_package
    (root/name).write_bytes(b'changed')
    with pytest.raises(ValueError):
        verifier.preview(root, expected, confirmed=True)


def test_package_refuses_extra_file_and_symlink(retained_table_package, tmp_path):
    root, expected, _, files = retained_table_package
    extra = root/'unexpected-private.json'
    extra.write_bytes(b'{}')
    with pytest.raises(ValueError):
        verifier.preview(root, expected, confirmed=True)
    extra.unlink()
    outside = tmp_path/'outside-table.csv'
    outside.write_bytes(files[tabular.SNAPSHOTS])
    outside.chmod(0o600)
    (root/tabular.SNAPSHOTS).unlink()
    (root/tabular.SNAPSHOTS).symlink_to(outside)
    with pytest.raises(ValueError):
        verifier.preview(root, expected, confirmed=True)


@pytest.mark.skipif(os.name != 'posix', reason='POSIX private file permissions')
def test_package_refuses_world_readable_input(retained_table_package):
    root, expected, _, _ = retained_table_package
    (root/tabular.SNAPSHOTS).chmod(0o644)
    with pytest.raises(ValueError):
        verifier.preview(root, expected, confirmed=True)


def test_cli_standalone_package_verification_and_private_typed_page(retained_table_package, capsys):
    root, expected, _, _ = retained_table_package
    route = 'manual-evidence-profile-branch-review-ledger-comparison-membership-tables-verify'
    args = ['--retained-selection-membership-tables', str(root),
            '--selection-membership-tables-sha256', expected,
            '--confirm-local-membership-table-verification']
    assert cli.main([route, 'preview', *args]) == 0
    pin_value = capsys.readouterr().out.strip()
    assert verifier.matrix.pin(pin_value)
    assert cli.main([route, 'preview', *args, '--show-private-json']) == 0
    result = json.loads(capsys.readouterr().out)
    assert result[verifier.PIN] == pin_value
    assert cli.main([route, 'page', *args, '--verification-sha256', pin_value,
                     '--family', 'snapshots', '--limit', '1', '--show-private-json']) == 0
    page = json.loads(capsys.readouterr().out)
    assert page['rows'][0]['selection_artifact_supplied'] is False
    assert page['rows'][0]['selected_source_bytes'] is None
    assert page['next_offset'] == 1
