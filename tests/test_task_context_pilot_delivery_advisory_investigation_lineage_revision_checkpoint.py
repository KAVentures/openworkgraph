"""Interrupted session diagnostics never turn incomplete outputs into completion."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_lineage_revision_checkpoint as checkpoint
from evals import task_context_pilot_delivery_advisory_investigation_lineage_revision_session as session
from test_task_context_pilot_delivery_advisory_investigation_lineage_revision_session import fixture
from test_task_context_pilot_delivery_advisory_investigation_lineage_scope import PRIVATE


def frozen():
    values = fixture()
    prediction = session.prediction(values[9], values[10]['current_lineage_progress_sha256'],
                                    values[10]['current_evidence_sha256'], None, values[13], 0, 0)
    value = session.preflight(*values[:6], PRIVATE + 'session', prediction)
    return value, value[session.PREFLIGHT_PIN]


def rows(source, states):
    bindings = checkpoint.expected_bindings(*source)
    return [checkpoint.observation(name, state, (bindings[name] or 'f' * 64) if state == 'verified' else None)
            for name, state in zip(checkpoint.STAGES, states)]


@pytest.mark.parametrize('prefix', range(7))
def test_exact_contiguous_prefix(prefix):
    source = frozen()
    observations = rows(source, ['verified'] * prefix + ['absent'] * (6 - prefix))
    result = checkpoint.project(*source, observations, 0)
    assert result['verified_prefix_count'] == prefix
    assert result['first_unverified_stage'] == (checkpoint.STAGES[prefix] if prefix < 6 else None)
    assert result['complete_receipt_matches_recomputation'] == (prefix == 6)
    assert result['outcome'] == ('complete_receipt_matches_recomputation' if prefix == 6 else
                                 'empty_session' if prefix == 0 else 'incomplete_verified_prefix')
    assert not result['complete_receipt_independently_pinned_by_operator']
    assert not result['automatically_resumed'] and not result['files_changed'] and not result['execution_authorized']


def test_invalid_stage_and_later_present_outputs():
    source = frozen()
    observations = rows(source, ['verified', 'invalid', 'unverified_predecessor', 'absent', 'absent', 'absent'])
    result = checkpoint.project(*source, observations, 0)
    assert result['outcome'] == 'invalid_retained_stage'
    assert result['verified_prefix_count'] == 1
    assert result['first_unverified_stage'] == 'authored'


def test_gap_followed_by_retained_output_is_not_completion():
    source = frozen()
    observations = rows(source, ['verified', 'absent', 'unverified_predecessor', 'absent', 'absent', 'absent'])
    result = checkpoint.project(*source, observations, 0)
    assert result['outcome'] == 'noncontiguous_retained_outputs'
    assert not result['complete_receipt_matches_recomputation']


def test_unexpected_entries_prevent_completion_even_if_every_known_stage_verified():
    source = frozen()
    result = checkpoint.project(*source, rows(source, ['verified'] * 6), 2)
    assert result['outcome'] == 'unexpected_entries_present'
    assert not result['complete_receipt_matches_recomputation']
    assert result['unexpected_entry_count'] == 2


@pytest.mark.parametrize('fault', ['missing', 'wrong_order', 'wrong_pin', 'unverified_pin', 'verified_after_gap',
                                   'invalid_after_gap', 'blocked_first', 'extra_field', 'boolean_count', 'negative_count'])
def test_invalid_checkpoint_population_refused(fault):
    source = frozen()
    observations = rows(source, ['verified'] + ['absent'] * 5)
    count = 0
    if fault == 'missing': observations.pop()
    elif fault == 'wrong_order': observations[0]['stage'] = 'revision'
    elif fault == 'wrong_pin': observations[0]['verified_binding_sha256'] = '8' * 64
    elif fault == 'unverified_pin': observations[1]['verified_binding_sha256'] = '8' * 64
    elif fault == 'verified_after_gap': observations[2] = checkpoint.observation('revision', 'verified', '8' * 64)
    elif fault == 'invalid_after_gap': observations[2] = checkpoint.observation('revision', 'invalid')
    elif fault == 'blocked_first': observations[0] = checkpoint.observation(session.PREFLIGHT_FILE, 'unverified_predecessor')
    elif fault == 'extra_field': observations[0]['approved'] = True
    elif fault == 'boolean_count': count = True
    else: count = -1
    with pytest.raises(ValueError):
        checkpoint.project(*source, observations, count)


def test_no_structural_only_preflight_and_no_mutation():
    value = fixture()[6]
    with pytest.raises(ValueError):
        checkpoint.expected_bindings(value, value[session.PREFLIGHT_PIN])
    source = frozen()
    observations = rows(source, ['verified'] * 6)
    saved = deepcopy((source, observations))
    result = checkpoint.project(*source, observations, 0)
    assert result == checkpoint.project(*source, observations, 0)
    result['stages'].clear()
    assert (source, observations) == saved
