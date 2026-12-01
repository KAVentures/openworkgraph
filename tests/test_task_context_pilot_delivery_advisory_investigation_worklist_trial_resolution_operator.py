"""Explicit resolution of a reproduced original reviewer agreement."""
from pathlib import Path

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_worklist_trial_agreement_operator as retained
from evals import task_context_pilot_delivery_advisory_investigation_worklist_trial_resolution_operator as operator
from evals import task_context_pilot_delivery_advisory_trial_agreement as agree
from evals import task_context_pilot_delivery_advisory_trial_resolution as resolve
from evals import task_context_pilot_delivery_advisory_trial_adjudication as review
from test_task_context_pilot_delivery_advisory_investigation_worklist_trial_agreement_operator import roster
from test_task_context_pilot_delivery_advisory_investigation_worklist_trial_adjudication_operator import preparation, selection_source
from test_task_context_pilot_delivery_advisory_investigation_worklist_trial_operator import observed_trial, frozen_trial
from test_task_context_pilot_delivery_advisory_investigation_worklist_exchange_operator import prepared
from test_task_context_pilot_delivery_advisory_investigation_lineage_scope_operator import scope_source
from test_task_context_pilot_delivery_advisory_investigation_lineage_query_operator import query_source
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_progress_operator import retained_progress
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_operator import retained_chain, save


@pytest.fixture
def original(roster, tmp_path):
    args, value, artifact, calls = roster
    report = retained.preview(*args, confirmed=True)
    path = tmp_path / 'original-agreement.json'
    retained.export(*args, path, report[agree.PIN], confirmed=True)
    return (*args, path, report[agree.PIN]), value, artifact, calls


def declaration(original, tmp_path):
    args, value, artifact, calls = original
    template = operator.preview_template(*args, 'resolver', confirmed=True)
    path = tmp_path / 'pending-resolution.json'
    pin = template['declaration_bytes_sha256']
    assert operator.export_template(*args, 'resolver', path, pin, confirmed=True) == pin
    assert path.read_bytes() == resolve.canonical(template['declaration'])
    declared = template['declaration']
    for row in declared['slots']:
        row.update(state='resolved', declared_resolution_date='2027-01-08',
                   declared_judgment=review.DIMENSIONS[row['dimension']][0],
                   private_reason='Explicit inspection of the original observation')
    path, pin = save(tmp_path / 'completed-resolution.json', declared)
    return (*args, path, pin)


def test_explicit_resolution_retains_original_reviewer_declarations(original, tmp_path):
    args, roster, artifact, calls = original
    originals = [Path(row['path']).read_bytes() for row in roster['declarations']]
    values = declaration(original, tmp_path)
    result = operator.preview(*values, confirmed=True)
    assert result['original_unit_dimension_count'] == 8
    assert result['resolution_slot_count'] == 8
    assert result['resolution_state_counts'] == {'pending': 0, 'resolved': 8, 'deferred': 0}
    assert not result['original_reviewer_declarations_changed']
    assert not result['resolver_independence_verified']
    assert not result['execution_authorized']
    target = tmp_path / 'resolution.json'
    assert operator.export(*values, target, result[resolve.PIN], confirmed=True) == result
    assert operator.verify(*values, target, result[resolve.PIN], confirmed=True) == result
    assert originals == [Path(row['path']).read_bytes() for row in roster['declarations']]
    assert len(calls) == 3


@pytest.mark.parametrize('which', ['agreement', 'declaration', 'reviewer_index', 'reviewer', 'artifact'])
def test_tampering_refused_without_network_request(original, tmp_path, which):
    args, roster, artifact, calls = original
    values = declaration(original, tmp_path)
    path = {'agreement': args[-2], 'declaration': values[-2], 'reviewer_index': args[-4],
            'reviewer': Path(roster['declarations'][0]['path']), 'artifact': artifact}[which]
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview(*values, confirmed=True)
    assert len(calls) == 3


def test_output_alias_and_resolver_label_rejected(original, tmp_path):
    args, roster, artifact, calls = original
    with pytest.raises(ValueError):
        operator.preview_template(*args, 'reviewer-a', confirmed=True)
    values = declaration(original, tmp_path)
    result = operator.preview(*values, confirmed=True)
    for path in (args[-2], values[-2], args[-4], Path(roster['declarations'][0]['path']), artifact):
        with pytest.raises(ValueError):
            operator.export(*values, path, result[resolve.PIN], confirmed=True)
    assert len(calls) == 3
