"""Common retained review preparation with separate declarations and exact agreement."""
from copy import deepcopy
from pathlib import Path

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_lineage_scope as scope
from evals import task_context_pilot_delivery_advisory_investigation_worklist_trial_adjudication_operator as retained
from evals import task_context_pilot_delivery_advisory_investigation_worklist_trial_agreement_operator as operator
from evals import task_context_pilot_delivery_advisory_trial_adjudication as review
from evals import task_context_pilot_delivery_advisory_trial_agreement as agree
from test_task_context_pilot_delivery_advisory_investigation_worklist_trial_adjudication_operator import preparation, selection_source
from test_task_context_pilot_delivery_advisory_investigation_worklist_trial_operator import observed_trial, frozen_trial
from test_task_context_pilot_delivery_advisory_investigation_worklist_exchange_operator import prepared
from test_task_context_pilot_delivery_advisory_investigation_lineage_scope_operator import scope_source
from test_task_context_pilot_delivery_advisory_investigation_lineage_query_operator import query_source
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_progress_operator import retained_progress
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_operator import retained_chain, save


@pytest.fixture
def roster(preparation, tmp_path):
    args, receipt, attempts, artifact, calls = preparation
    paths = []
    for i, label in enumerate(('reviewer-a', 'reviewer-b')):
        value = retained.preview_template(*args, label, confirmed=True)['declaration']
        for j, row in enumerate(value['units']):
            row.update(state='reviewed', declared_review_date='2027-01-08')
            row['judgments'] = {key: states[(i + j) % 2] for key, states in review.DIMENSIONS.items()}
        path, pin = save(tmp_path / (label + '.json'), value)
        paths.append(scope.pair(path, pin))
    value = operator.index(args[-1], paths)
    path, pin = save(tmp_path / 'reviewer-index.json', value)
    return (*args, path, pin), value, artifact, calls


def test_separate_reviewers_reproduce_common_preparation(roster, tmp_path):
    args, value, artifact, calls = roster
    result = operator.preview(*args, confirmed=True)
    assert result['declared_reviewer_count'] == 2
    assert result['selected_unit_count'] == 2
    assert result['reviewed_declaration_unit_count'] == 4
    stats = result['reviewer_pairs'][0]['dimensions']['grounding']['all_declared_categories']
    assert stats['cohens_kappa'] == {'numerator': -1, 'denominator': 1}
    assert not result['reviewer_independence_verified']
    assert not result['consensus_label_established']
    target = tmp_path / 'agreement.json'
    assert operator.export(*args, target, result[agree.PIN], confirmed=True) == result
    assert operator.verify(*args, target, result[agree.PIN], confirmed=True) == result
    assert str(artifact).encode() not in target.read_bytes()
    assert len(calls) == 3


@pytest.mark.parametrize('which', ['declaration', 'index', 'packet', 'artifact'])
def test_tampering_refused(roster, which):
    args, value, artifact, calls = roster
    path = {'declaration': Path(value['declarations'][0]['path']), 'index': args[-2],
            'packet': args[3] / retained.PACKET, 'artifact': artifact}[which]
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview(*args, confirmed=True)
    assert len(calls) == 3


def test_output_alias_and_wrong_pin_refused(roster, tmp_path):
    args, value, artifact, calls = roster
    result = operator.preview(*args, confirmed=True)
    for path in (args[1], args[3], args[-2], Path(value['declarations'][0]['path']), artifact):
        with pytest.raises(ValueError):
            operator.export(*args, path, result[agree.PIN], confirmed=True)
    target = tmp_path / 'wrong-agreement.json'
    with pytest.raises(ValueError):
        operator.export(*args, target, '0' * 64, confirmed=True)
    assert not target.exists()
    assert len(calls) == 3


def test_index_rejects_repeated_declaration_path_or_digest(roster):
    args, value, _, _ = roster
    with pytest.raises(ValueError):
        operator.index(args[4], [value['declarations'][0]] * 2)
    other = deepcopy(value['declarations'][1])
    other['sha256'] = value['declarations'][0]['sha256']
    with pytest.raises(ValueError):
        operator.index(args[4], [value['declarations'][0], other])
