"""Private comparison index authoring: explicit bindings and exact file custody."""
from copy import deepcopy
from hashlib import sha256
import json

import pytest

from evals import advisory_investigation as cli
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_index_operator as author
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_operator as comparison
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_operator as ledger
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_quote_context_operator as context
from test_advisory_manual_evidence_profile_branch import pin, save
from test_advisory_manual_evidence_profile_branch_review_ledger_comparison import synthetic_index


def arguments(row, report_pin):
    return ((report_pin, row['mode'], row['ledger_path'], row['ledger_sha256']),
            {name: row[name] for name in ('claim', 'selection', 'contexts') if row[name] is not None})


@pytest.fixture
def descriptors(tmp_path):
    value = synthetic_index(tmp_path, tuple(ledger.MODES))
    report_pin = value['branch_analysis_quote_provenance_sha256']
    rows = []
    for row in value['snapshots']:
        args, kwargs = arguments(row, report_pin)
        descriptor = author.descriptor(*args, **kwargs)
        rows.append((descriptor, author.digest(descriptor)))
    return report_pin, value, rows


@pytest.mark.parametrize('mode', ledger.MODES)
def test_exact_snapshot_binding_and_text_free_receipt_for_every_mode(descriptors, mode, tmp_path):
    report_pin, index, rows = descriptors
    row = next(row for row in index['snapshots'] if row['mode'] == mode)
    value, expected = next((value, digest) for value, digest in rows if value['mode'] == mode)
    args, kwargs = arguments(row, report_pin)
    with pytest.raises(ValueError):
        author.snapshot_preview(*args, **kwargs)
    actual, receipt = author.snapshot_preview(*args, **kwargs, confirmed=True)
    assert actual == value
    assert author.validate_descriptor(value, expected, report_pin) == value
    assert value['format'] == author.DESCRIPTOR
    assert 'ordinal' not in value
    assert receipt['mode'] == mode
    assert receipt['ledger_sha256'] == row['ledger_sha256']
    assert receipt['private_snapshot_descriptor_bytes_sha256'] == expected
    assert expected == sha256(author.canonical(actual)).hexdigest()
    assert receipt['bound_input_count'] == len(comparison._paths(row))
    assert receipt['bound_roles'] == [role for _, role, _ in comparison._paths(row)]
    assert receipt['fresh_additional_confirmation_flags_for_comparison'] == author._controls(mode)
    assert receipt['descriptor_does_not_assign_snapshot_ordinal']
    assert receipt['underlying_source_replay_still_required']
    assert all(receipt[key] is False for key in author.FALSE_FIELDS)
    assert author.canonical(str(tmp_path)).strip()[1:-1] in author.canonical(actual)
    assert author.canonical(str(tmp_path)).strip()[1:-1] not in author.canonical(receipt)
    # No bound artifact needs to exist to author its binding.
    from pathlib import Path
    assert not any(Path(path).exists() for path, _, _ in comparison._paths(row))


@pytest.mark.parametrize('mode,count', zip(ledger.MODES, (1, 3, 3, 5, 6, 8)))
def test_snapshot_bound_role_denominator(mode, count, descriptors):
    report_pin, _, rows = descriptors
    value, expected = next(row for row in rows if row[0]['mode'] == mode)
    assert author.describe_descriptor(value, expected, report_pin)['bound_input_count'] == count


def test_assemble_reproduces_existing_index_schema_without_new_authority(descriptors, tmp_path):
    report_pin, original, supplied = descriptors
    result, receipt = author.assemble(report_pin, supplied)
    assert result == original
    assert result['format'] == comparison.INDEX
    assert receipt['private_ledger_comparison_index_bytes_sha256'] == comparison.digest(original)
    assert receipt['snapshot_count'] == 6
    assert receipt['distinct_bound_input_count'] == 13
    assert receipt['fresh_additional_confirmation_flags_for_comparison'] == list(comparison.CONFIRMATIONS)
    assert [row['descriptor_bytes_sha256'] for row in receipt['snapshots']] == [
        expected for _, expected in supplied]
    assert [row['snapshot_ordinal'] for row in receipt['snapshots']] == list(range(1, 7))
    assert receipt['descriptor_order_is_supplied_order_not_chronology']
    assert all(receipt[key] is False for key in author.FALSE_FIELDS)
    assert author.canonical(str(tmp_path)).strip()[1:-1] not in author.canonical(receipt)
    assert comparison.validate_index(result, comparison.digest(result), report_pin) == original


def test_reversing_explicit_descriptor_order_changes_index_not_descriptor_identity(descriptors):
    report_pin, original, supplied = descriptors
    result, receipt = author.assemble(report_pin, list(reversed(supplied)))
    assert result != original
    assert [row['mode'] for row in result['snapshots']] == list(reversed(ledger.MODES))
    assert [row['ordinal'] for row in result['snapshots']] == list(range(1, 7))
    assert [row['descriptor_bytes_sha256'] for row in receipt['snapshots']] == [
        expected for _, expected in reversed(supplied)]
    assert receipt['snapshot_chronology_verified'] is False
    assert receipt['independent_reviewers_verified'] is False


@pytest.mark.parametrize('mutation', [
    lambda v: v.update(ordinal=1),
    lambda v: v.update(execution_authorized=True),
    lambda v: v.update(ledger_sha256='bad'),
    lambda v: v.update(ledger_path='relative.json'),
    lambda v: v.update(mode='baseline'),
    lambda v: v.update(branch_analysis_quote_provenance_sha256='0'*64),
    lambda v: v.update(contexts=None),
    lambda v: v['contexts'].__setitem__(0, True),
    lambda v: v['contexts'].__setitem__(1, context.MAX_PACKAGE_BYTES+1),
    lambda v: v['claim'].__setitem__(0, v['ledger_path']),
    lambda v: v['selection'].__setitem__(0, v['contexts'][2]+'/nested'),
    lambda v: v.update(format='different'),
])
def test_descriptor_rejects_resealed_invalid_modes_role_aliases_and_authority(descriptors, mutation):
    report_pin, _, supplied = descriptors
    value = deepcopy(supplied[-1][0])
    mutation(value)
    with pytest.raises(ValueError):
        author.validate_descriptor(value, author.digest(value), report_pin)


def test_descriptor_rejects_digest_mismatch_and_wrong_common_lineage(descriptors):
    report_pin, _, supplied = descriptors
    value, expected = supplied[0]
    with pytest.raises(ValueError):
        author.validate_descriptor(value, '0'*64, report_pin)
    with pytest.raises(ValueError):
        author.validate_descriptor(value, expected, '0'*64)


def test_assemble_rejects_repeated_descriptor_and_distinct_descriptors_with_same_ledger_pin(descriptors):
    report_pin, _, supplied = descriptors
    for items in (supplied[:1], supplied[:1]*2, supplied+supplied[:1]):
        with pytest.raises(ValueError):
            author.assemble(report_pin, items)
    changed = deepcopy(supplied[-1][0])
    changed['ledger_sha256'] = supplied[0][0]['ledger_sha256']
    with pytest.raises(ValueError):
        author.assemble(report_pin, [supplied[0], (changed, author.digest(changed))])


def test_assemble_rejects_conflicting_shared_path_digest(descriptors):
    report_pin, _, supplied = descriptors
    changed = deepcopy(supplied[-1][0])
    changed['claim'][1] = '0'*64
    author.validate_descriptor(changed, author.digest(changed), report_pin)
    with pytest.raises(ValueError):
        author.assemble(report_pin, [supplied[1], (changed, author.digest(changed))])


@pytest.fixture
def retained_descriptors(descriptors, tmp_path):
    report_pin, original, supplied = descriptors
    bindings = []
    for i, (value, expected) in enumerate(supplied):
        row = original['snapshots'][i]
        args, kwargs = arguments(row, report_pin)
        target = tmp_path / ('snapshot-descriptor-%d.json' % i)
        receipt = author.retain_snapshot(*args, **kwargs, target=target,
                                         expected=expected, confirmed=True)
        assert target.read_bytes() == author.canonical(value)
        assert receipt['private_snapshot_descriptor_bytes_sha256'] == expected
        bindings.append((target, expected))
    return report_pin, original, supplied, bindings


def test_snapshot_retention_requires_independent_preview_exclusive_destination_and_exact_bytes(
        descriptors, tmp_path):
    report_pin, original, rows = descriptors
    args, kwargs = arguments(original['snapshots'][-1], report_pin)
    value, expected = rows[-1]
    target = tmp_path / 'exact-private-snapshot.json'
    for controls in ({'confirmed': False, 'expected': expected},
                     {'confirmed': True, 'expected': '0'*64}):
        with pytest.raises(ValueError):
            author.retain_snapshot(*args, **kwargs, target=target, **controls)
    assert not target.exists()
    result = author.retain_snapshot(*args, **kwargs, target=target,
                                    expected=expected, confirmed=True)
    assert target.read_bytes() == author.canonical(value)
    assert author.retain_snapshot(*args, **kwargs, target=target,
                                  expected=expected, confirmed=True, verify=True) == result
    with pytest.raises(ValueError):
        author.retain_snapshot(*args, **kwargs, target=target,
                              expected=expected, confirmed=True)
    with pytest.raises(ValueError):
        author.retain_snapshot(*args, **kwargs, target=value['ledger_path'],
                              expected=expected, confirmed=True)
    target.write_bytes(b'changed')
    with pytest.raises(ValueError):
        author.retain_snapshot(*args, **kwargs, target=target,
                              expected=expected, confirmed=True, verify=True)


def test_index_retention_reads_only_exact_descriptor_files_and_uses_existing_schema(
        retained_descriptors, tmp_path):
    report_pin, original, _, bindings = retained_descriptors
    with pytest.raises(ValueError):
        author.index_preview(report_pin, bindings)
    value, receipt = author.index_preview(report_pin, bindings, confirmed=True)
    assert value == original
    target = tmp_path / 'exact-private-comparison-index.json'
    expected = receipt['private_ledger_comparison_index_bytes_sha256']
    with pytest.raises(ValueError):
        author.retain_index(report_pin, bindings, target=target, expected='0'*64, confirmed=True)
    assert not target.exists()
    assert author.retain_index(report_pin, bindings, target=target, expected=expected,
                               confirmed=True) == receipt
    assert target.read_bytes() == author.canonical(original)
    assert author.retain_index(report_pin, bindings, target=target, expected=expected,
                               confirmed=True, verify=True) == receipt
    description = comparison.index_preview(target, expected, report_pin, confirmed=True)
    assert description['distinct_bound_input_count'] == receipt['distinct_bound_input_count']
    assert description['fresh_additional_confirmation_flags'] == receipt[
        'fresh_additional_confirmation_flags_for_comparison']
    with pytest.raises(ValueError):
        author.retain_index(report_pin, bindings, target=target, expected=expected, confirmed=True)
    with pytest.raises(ValueError):
        author.retain_index(report_pin, bindings, target=bindings[0][0], expected=expected, confirmed=True)
    with pytest.raises(ValueError):
        author.retain_index(report_pin, bindings, target=original['snapshots'][0]['ledger_path'],
                            expected=expected, confirmed=True)
    target.write_bytes(b'changed')
    with pytest.raises(ValueError):
        author.retain_index(report_pin, bindings, target=target, expected=expected,
                            confirmed=True, verify=True)


def test_index_rejects_changed_descriptor_even_when_other_inputs_still_valid(retained_descriptors):
    report_pin, _, _, bindings = retained_descriptors
    bindings[-1][0].write_bytes(b'changed')
    with pytest.raises(ValueError):
        author.index_preview(report_pin, bindings, confirmed=True)


def test_index_rejects_noncanonical_descriptor_even_with_matching_file_digest(
        retained_descriptors):
    report_pin, _, supplied, bindings = retained_descriptors
    raw = json.dumps(supplied[0][0], indent=2).encode()
    bindings[0][0].write_bytes(raw)
    bindings[0] = bindings[0][0], sha256(raw).hexdigest()
    with pytest.raises(ValueError):
        author.index_preview(report_pin, bindings, confirmed=True)


def test_index_refuses_descriptor_file_itself_as_bound_input(tmp_path):
    report_pin = pin('report')
    descriptor_path = tmp_path/'descriptor-first.json'
    first = author.descriptor(report_pin, 'baseline', descriptor_path, pin('first ledger'))
    first_path, first_pin = save(descriptor_path, first)
    second = author.descriptor(report_pin, 'baseline', tmp_path/'second-ledger.json', pin('second ledger'))
    second_path, second_pin = save(tmp_path/'descriptor-second.json', second)
    with pytest.raises(ValueError):
        author.index_preview(report_pin, [(first_path, first_pin), (second_path, second_pin)], confirmed=True)


def test_cli_baseline_snapshot_and_index_assembly_exact_digest_and_private_receipt(tmp_path, capsys):
    route = 'manual-evidence-profile-branch-review-ledger-comparison-index'
    report_pin = pin('report')
    bindings = []
    for ordinal in range(2):
        args = ['--quote-provenance-sha256', report_pin,
                '--retained-review-ledger', str(tmp_path/('bound-ledger-%d.json' % ordinal)),
                '--review-ledger-sha256', pin('ledger-%d' % ordinal),
                '--confirm-local-index-authoring']
        assert cli.main([route, 'snapshot-baseline-preview', *args]) == 0
        expected = capsys.readouterr().out.strip()
        assert comparison.matrix.pin(expected)
        target = tmp_path/('bound-descriptor-%d.json' % ordinal)
        extra = ['--output', str(target), '--expected-bytes-sha256', expected]
        assert cli.main([route, 'snapshot-baseline-export', *args, *extra]) == 0
        assert capsys.readouterr().out.strip() == expected
        assert cli.main([route, 'snapshot-baseline-verify', *args, *extra, '--show-private-json']) == 0
        receipt = json.loads(capsys.readouterr().out)
        assert receipt['private_snapshot_descriptor_bytes_sha256'] == expected
        assert receipt['underlying_bound_artifacts_opened'] is False
        assert str(tmp_path) not in json.dumps(receipt)
        bindings.append((target, expected))
    args = ['--quote-provenance-sha256', report_pin, '--confirm-local-index-authoring']
    for path, expected in bindings:
        args.extend(('--snapshot-descriptor', str(path), expected))
    assert cli.main([route, 'index-preview', *args]) == 0
    expected = capsys.readouterr().out.strip()
    target = tmp_path/'assembled-index.json'
    extra = ['--output', str(target), '--expected-bytes-sha256', expected]
    assert cli.main([route, 'index-export', *args, *extra]) == 0
    assert capsys.readouterr().out.strip() == expected
    assert cli.main([route, 'index-verify', *args, *extra, '--show-private-json']) == 0
    receipt = json.loads(capsys.readouterr().out)
    assert receipt['snapshot_count'] == 2
    assert receipt['fresh_additional_confirmation_flags_for_comparison'] == [
        '--confirm-local-review-ledger']
    assert str(tmp_path) not in json.dumps(receipt)
    assert comparison.index_preview(target, expected, report_pin, confirmed=True)['snapshot_count'] == 2
