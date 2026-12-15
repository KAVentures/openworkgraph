"""Round trip selected trial adjudication using only mocked retained responses."""
from copy import deepcopy
import json
from pathlib import Path

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_worklist_trial_operator as trials
from evals import task_context_pilot_delivery_advisory_investigation_worklist_trial_adjudication_operator as operator
from evals import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as retained
from evals import task_context_pilot_delivery_advisory_trial_matrix as matrix
from evals import task_context_pilot_delivery_advisory_trial_adjudication as review
from test_task_context_pilot_delivery_advisory_investigation_worklist_trial_operator import observed_trial, frozen_trial
from test_task_context_pilot_delivery_advisory_investigation_worklist_exchange_operator import prepared
from test_task_context_pilot_delivery_advisory_investigation_lineage_scope_operator import scope_source
from test_task_context_pilot_delivery_advisory_investigation_lineage_query_operator import query_source
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_progress_operator import retained_progress
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_operator import retained_chain, save


@pytest.fixture
def selection_source(observed_trial, tmp_path):
    args, roster, artifact, calls, third = observed_trial
    roster = deepcopy(roster)
    roster['trials'][2]['attempt']['client_result_sha256'] = third[retained.PIN]
    path, pin = save(tmp_path / 'pinned-attempts.json', roster)
    args = (*args[:4], path, pin)
    result = trials.preview(*args, confirmed=True)
    path = tmp_path / 'pinned-trial-report.json'
    trials.export(*args, path, result[matrix.PIN], confirmed=True)
    source = (*args, path, result[matrix.PIN])
    selected = review.selection(args[3], result[matrix.PIN], ['v0001', 'v0003'], '8' * 64)
    selection_path, selection_pin = save(tmp_path / 'selection.json', selected)
    return (source, selection_path, selection_pin), roster, artifact, calls


@pytest.fixture
def preparation(selection_source, tmp_path):
    args, roster, artifact, calls = selection_source
    receipt = operator.preview_prepare(*args, confirmed=True)
    root = tmp_path / 'adjudication'
    assert operator.export_prepare(*args, root, receipt[operator.PIN], confirmed=True) == receipt
    assert operator.verify_prepare(*args, root, receipt[operator.PIN], confirmed=True) == receipt
    return (*args, root, receipt[operator.PIN]), receipt, roster, artifact, calls


def declaration(prepared, tmp_path):
    args, receipt, roster, artifact, calls = prepared
    template = operator.preview_template(*args, 'human-reviewer', confirmed=True)
    value = template['declaration']
    for row in value['units']:
        row.update(state='reviewed', declared_review_date='2027-01-08', private_note='Private review note')
        row['judgments'] = {key: values[0] for key, values in review.DIMENSIONS.items()}
    path, pin = save(tmp_path / 'human-judgments.json', value)
    return (*args, path, pin)


def test_pinned_trial_human_review_round_trip(preparation, tmp_path):
    args, receipt, roster, artifact, calls = preparation
    root = args[3]
    assert set(p.name for p in root.iterdir()) == set(operator.FILES)
    packet = json.loads((root / operator.PACKET).read_bytes())
    mapping = json.loads((root / operator.CUSTODY).read_bytes())
    assert packet['selected_review_unit_count'] == 2
    assert {row['trial_id'] for row in mapping['mapping']} == {'v0001', 'v0003'}
    for secret in ('mock-a', 'mock-b', 'arm-a', 'arm-b', 'v0001', 'v0003', str(artifact)):
        assert secret.encode() not in (root / operator.PACKET).read_bytes()
    assert packet['declared_model_labels_omitted']
    assert not packet['reviewer_blinding_independently_verified']
    values = declaration(preparation, tmp_path)
    result = operator.preview(*values, confirmed=True)
    assert result['frozen_task_occurrence_count'] == 4
    assert result['overall']['reviewed_unit_count'] == 2
    assert result['pairwise'][0]['both_reviewed_task_occurrence_count'] == 1
    assert result['pairwise'][0]['frozen_paired_task_occurrence_count'] == 2
    assert all(row['task_occurrences_without_pinned_completion'] == 1 for row in result['arms'])
    assert not result['reviewer_independence_verified']
    assert not result['semantic_correctness_independently_verified']
    assert not result['execution_authorized']
    assert b'Private review note' not in review.canonical(result)
    target = tmp_path / 'adjudication-report.json'
    assert operator.export(*values, target, result[review.PIN], confirmed=True) == result
    assert operator.verify(*values, target, result[review.PIN], confirmed=True) == result
    assert len(calls) == 3


def test_pending_template_is_exact_and_never_implicitly_scored(preparation, tmp_path):
    args, receipt, roster, artifact, calls = preparation
    template = operator.preview_template(*args, 'human-reviewer', confirmed=True)
    path = tmp_path / 'pending-review.json'
    expected = template['declaration_bytes_sha256']
    assert operator.export_template(*args, 'human-reviewer', path, expected, confirmed=True) == expected
    assert path.read_bytes() == review.canonical(template['declaration'])
    result = operator.preview(*args, path, expected, confirmed=True)
    assert result['overall']['reviewed_unit_count'] == 0
    assert result['overall']['pending_selected_unit_count'] == 2
    assert result['pairwise'][0]['both_reviewed_task_occurrence_count'] == 0
    assert len(calls) == 3


@pytest.mark.parametrize('which', ['selection', 'report', 'returned', 'packet', 'custody', 'receipt'])
def test_exact_original_source_and_preparation_tampering_refused(preparation, which):
    args, receipt, roster, artifact, calls = preparation
    source, selection_path, _, root, _ = args
    attempt = Path(roster['trials'][0]['attempt']['result_root'])
    path = {'selection': selection_path, 'report': source[6], 'returned': attempt / retained.RETURN_REPORT,
            'packet': root / operator.PACKET, 'custody': root / operator.CUSTODY,
            'receipt': root / operator.RECEIPT}[which]
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.verify_prepare(*args, confirmed=True)
    assert len(calls) == 3


@pytest.mark.parametrize('trial_id', ['v0002', 'v0004', 'v9999'])
def test_noncompleted_or_unknown_trial_cannot_enter_review(selection_source, tmp_path, trial_id):
    args, _, _, calls = selection_source
    source = args[0]
    value = review.selection(source[3], source[7], [trial_id], '9' * 64)
    path, pin = save(tmp_path / 'wrong-selection.json', value)
    with pytest.raises(ValueError):
        operator.preview_prepare(source, path, pin, confirmed=True)
    assert len(calls) == 3


def test_preparation_does_not_overwrite_sources_and_requires_explicit_confirmation(selection_source, tmp_path):
    args, roster, artifact, calls = selection_source
    with pytest.raises(ValueError):
        operator.preview_prepare(*args)
    result = operator.preview_prepare(*args, confirmed=True)
    source = args[0]
    for path in (source[0], source[2], source[4], source[6], args[1], artifact,
                 Path(roster['trials'][0]['attempt']['result_root'])):
        with pytest.raises(ValueError):
            operator.export_prepare(*args, path, result[operator.PIN], confirmed=True)
    assert len(calls) == 3


def test_cli_operations_require_explicit_private_custody():
    parser = operator._parser()
    for operation in ('preview-prepare', 'export-prepare', 'verify-prepare', 'preview-template',
                      'export-template', 'preview', 'export', 'verify'):
        with pytest.raises(SystemExit) as exc:
            parser.parse_args([operation, '--help'])
        assert exc.value.code == 0
    with pytest.raises(SystemExit):
        parser.parse_args(['preview'])
