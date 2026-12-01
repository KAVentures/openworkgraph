"""Frozen matrix round trips with mocked provider attempts; never real network."""
from copy import deepcopy
import json
from pathlib import Path

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_worklist_trial_operator as operator
from evals import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as retained
from evals import task_context_pilot_delivery_advisory_review_client as client
from evals import task_context_pilot_delivery_advisory_review_handoff as handoff
from evals import task_context_pilot_delivery_advisory_trial_matrix as matrix
from test_task_context_pilot_delivery_advisory_investigation_worklist_exchange_operator import prepared
from test_task_context_pilot_delivery_advisory_investigation_lineage_scope_operator import scope_source
from test_task_context_pilot_delivery_advisory_investigation_lineage_query_operator import query_source
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_progress_operator import retained_progress
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_operator import retained_chain, save

URL = 'https://api.example.com/v1/chat/completions'
KEY = 'fake-trial-provider-secret'


def prepared_request(source, arm, tmp_path):
    preview = retained.preview(source, arm['endpoint'], arm['model'], arm['max_completion_tokens'], confirmed=True)
    root = tmp_path / (arm['arm_id'] + '-request')
    pin = preview['receipt'][client.PIN]
    retained.export(source, arm['endpoint'], arm['model'], arm['max_completion_tokens'],
                    handoff.MAX_HANDOFF, root, pin, confirmed=True)
    approval = tmp_path / (arm['arm_id'] + '-approval.json')
    declaration = retained.declare(source, root, pin, handoff.MAX_HANDOFF,
                                   'reviewer', '2027-01-08', approval, confirmed=True)
    return (source, root, pin, handoff.MAX_HANDOFF, approval, declaration[client.APPROVAL_PIN])


@pytest.fixture
def frozen_trial(prepared, tmp_path):
    args, original, artifact = prepared
    source = args[:4]
    case = operator.case_source('case-a', *source)
    arms = [matrix.arm('arm-a', URL, 'mock-a', 4096), matrix.arm('arm-b', URL, 'mock-b', 4096)]
    index = operator.source_index('trial', [case], arms, 2)
    index_path, index_pin = save(tmp_path / 'trial-source.json', index)
    frozen = operator.preview_freeze(index_path, index_pin, confirmed=True)
    assert frozen['frozen_trial_count'] == 4 and not frozen['network_request_attempted']
    spec_path = tmp_path / 'trial-spec.json'
    spec_pin = frozen['specification_bytes_sha256']
    operator.export_freeze(index_path, index_pin, spec_path, spec_pin, confirmed=True)
    spec = operator.verify_freeze(index_path, index_pin, spec_path, spec_pin, confirmed=True)
    assert spec == frozen['specification']
    return (index_path, index_pin, spec_path, spec_pin), index, spec, source, args[4].read_bytes(), artifact


@pytest.fixture
def observed_trial(frozen_trial, tmp_path, monkeypatch):
    args, index, spec, source, response, artifact = frozen_trial
    request_a, request_b = [prepared_request(source, arm, tmp_path) for arm in index['arms']]
    slots = matrix.trials(spec, args[-1])
    assert [row['request_sha256'] for row in slots] == [request_a[2]] * 2 + [request_b[2]] * 2
    calls = []

    def provider(*values):
        calls.append(values)
        return client.canonical({'choices': [{'finish_reason': 'stop', 'message': {
            'role': 'assistant', 'content': response.decode('utf-8')}}],
            'usage': {'prompt_tokens': 100, 'completion_tokens': 20, 'total_tokens': 120}})

    def interrupted(*values):
        calls.append(values)
        raise ValueError('simulated interrupted request')

    timestamps = iter((0, 100000000, 200000000, 300000000, 500000000))
    monkeypatch.setattr(client, 'monotonic_ns', lambda: next(timestamps))
    root_a = tmp_path / 'a-completed'
    first = retained.send(*request_a, root_a, KEY, confirmed=True, transport=provider)
    root_b = tmp_path / 'a-interrupted'
    with pytest.raises(ValueError):
        retained.send(*request_a, root_b, KEY, confirmed=True, transport=interrupted)
    root_c = tmp_path / 'b-completed-unpinned'
    third = retained.send(*request_b, root_c, KEY, confirmed=True, transport=provider)
    rows = [operator.attempt(slots[0]['trial_id'], request_a[1], request_a[2], request_a[4], request_a[5],
                             root_a, first[retained.PIN]),
            operator.attempt(slots[1]['trial_id'], request_a[1], request_a[2], request_a[4], request_a[5], root_b),
            operator.attempt(slots[2]['trial_id'], request_b[1], request_b[2], request_b[4], request_b[5], root_c),
            operator.absent(slots[3]['trial_id'])]
    roster = operator.attempt_index(spec, args[-1], rows)
    path, pin = save(tmp_path / 'trial-attempts.json', roster)
    return (*args, path, pin), roster, artifact, calls, third


def test_frozen_trials_include_interrupted_and_unpinned_results(observed_trial, tmp_path):
    args, roster, artifact, calls, _ = observed_trial
    result = operator.preview(*args, confirmed=True)
    assert [row['state'] for row in result['trials']] == [
        'complete_pinned', 'incomplete_attempt', 'complete_unpinned', 'no_retained_attempt']
    assert result['overall']['frozen_trial_count'] == 4
    assert result['overall']['pinned_structural_completion_count'] == 1
    assert result['overall']['local_transport_elapsed_ms']['mean'] == {'numerator': 100, 'denominator': 1}
    assert result['overall']['declared_total_tokens']['sum'] == 120
    assert result['pairwise'][0]['paired_completion_counts'] == {
        'both_pinned': 0, 'left_only_pinned': 1, 'right_only_pinned': 0, 'neither_pinned': 1}
    assert not result['nontransmission_established']
    assert not result['provider_ranking_established']
    assert str(artifact).encode() not in matrix.canonical(result)
    target = tmp_path / 'trial-report.json'
    assert operator.export(*args, target, result[matrix.PIN], confirmed=True) == result
    assert operator.verify(*args, target, result[matrix.PIN], confirmed=True) == result
    assert len(calls) == 3


def test_later_independent_completion_pin_changes_metrics_not_frozen_denominator(observed_trial, tmp_path):
    args, roster, _, calls, third = observed_trial
    previous = operator.preview(*args, confirmed=True)
    revised = deepcopy(roster)
    revised['trials'][2]['attempt']['client_result_sha256'] = third[retained.PIN]
    path, pin = save(tmp_path / 'updated-attempts.json', revised)
    current = operator.preview(*args[:4], path, pin, confirmed=True)
    assert previous['frozen_specification_sha256'] == current['frozen_specification_sha256']
    assert previous['overall']['frozen_trial_count'] == current['overall']['frozen_trial_count']
    assert current['overall']['pinned_structural_completion_count'] == 2
    assert current['pairwise'][0]['paired_completion_counts']['both_pinned'] == 1
    assert current['pairwise'][0]['right_minus_left_local_elapsed_ms_for_both_pinned']['mean'] == {
        'numerator': 100, 'denominator': 1}
    assert len(calls) == 3


@pytest.mark.parametrize('which', ['source', 'specification', 'attempt_index', 'artifact', 'request', 'approval'])
def test_exact_source_tampering_refused_without_network_request(observed_trial, which):
    args, roster, artifact, calls, _ = observed_trial
    first = roster['trials'][0]['attempt']
    target = {'source': args[0], 'specification': args[2], 'attempt_index': args[4], 'artifact': artifact,
              'request': Path(first['request']['path']) / retained.REQUEST,
              'approval': Path(first['approval']['path'])}[which]
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview(*args, confirmed=True)
    assert len(calls) == 3


def test_invalid_retained_result_stays_in_denominator(observed_trial):
    args, roster, _, calls, _ = observed_trial
    root = Path(roster['trials'][0]['attempt']['result_root'])
    path = root / retained.RETURN_REPORT
    path.write_bytes(path.read_bytes() + b' ')
    result = operator.preview(*args, confirmed=True)
    assert result['trials'][0]['state'] == 'invalid_retained_stage'
    assert result['overall']['pinned_structural_completion_count'] == 0
    assert result['overall']['frozen_trial_count'] == 4
    assert result['overall']['local_transport_elapsed_ms']['mean'] is None
    assert len(calls) == 3


@pytest.mark.parametrize('which', ['missing', 'wrong_order', 'duplicate_root', 'wrong_request', 'same_arm'])
def test_roster_cannot_relabel_or_reuse_an_attempt(observed_trial, tmp_path, which):
    args, roster, _, calls, _ = observed_trial
    value = deepcopy(roster)
    if which == 'missing':
        value['trials'].pop()
    elif which == 'wrong_order':
        value['trials'][0], value['trials'][1] = value['trials'][1], value['trials'][0]
    elif which == 'duplicate_root':
        value['trials'][1]['attempt']['result_root'] = value['trials'][0]['attempt']['result_root']
    elif which == 'wrong_request':
        value['trials'][0]['attempt']['request']['sha256'] = '0' * 64
    else:
        value['trials'][2]['attempt']['request'] = value['trials'][0]['attempt']['request']
    path, pin = save(tmp_path / 'wrong-roster.json', value)
    with pytest.raises(ValueError):
        operator.preview(*args[:4], path, pin, confirmed=True)
    assert len(calls) == 3


def test_output_alias_and_confirmation_boundaries(observed_trial, tmp_path):
    args, roster, artifact, calls, _ = observed_trial
    result = operator.preview(*args, confirmed=True)
    first = roster['trials'][0]['attempt']
    for path in (args[0], args[2], args[4], artifact, Path(first['approval']['path']),
                 Path(first['result_root']), Path(first['request']['path'])):
        with pytest.raises(ValueError):
            operator.export(*args, path, result[matrix.PIN], confirmed=True)
    with pytest.raises(ValueError):
        operator.preview(*args)
    assert len(calls) == 3


def test_no_retained_attempt_population_is_explicit(frozen_trial, tmp_path):
    args, _, spec, _, _, _ = frozen_trial
    slots = matrix.trials(spec, args[-1])
    value = operator.attempt_index(spec, args[-1], [operator.absent(row['trial_id']) for row in slots])
    path, pin = save(tmp_path / 'no-attempts.json', value)
    result = operator.preview(*args, path, pin, confirmed=True)
    assert result['overall']['trial_state_counts']['no_retained_attempt'] == 4
    assert result['overall']['pinned_structural_completion_count'] == 0
    assert not result['nontransmission_established']


def test_cli_operations_require_explicit_private_custody():
    parser = operator._parser()
    for command in ('preview-freeze', 'export-freeze', 'verify-freeze', 'preview', 'export', 'verify'):
        with pytest.raises(SystemExit) as exc:
            parser.parse_args([command, '--help'])
        assert exc.value.code == 0
    with pytest.raises(SystemExit):
        parser.parse_args(['preview'])
