"""Completed mocked client attempt supports independently reproduced private metrics."""
import json

import pytest

from evals import task_context_pilot_delivery_advisory_review_client as client
from evals import task_context_pilot_delivery_advisory_review_client_metrics as metrics
from evals import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as retained
from evals import task_context_pilot_delivery_advisory_investigation_worklist_client_metrics_operator as operator
from test_task_context_pilot_delivery_advisory_investigation_worklist_client_operator import approved, URL, MODEL, KEY
from test_task_context_pilot_delivery_advisory_investigation_worklist_exchange_operator import prepared
from test_task_context_pilot_delivery_advisory_investigation_lineage_scope_operator import scope_source
from test_task_context_pilot_delivery_advisory_investigation_lineage_query_operator import query_source
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_progress_operator import retained_progress
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_operator import retained_chain, save


@pytest.fixture
def completed(approved, tmp_path, monkeypatch):
    args, request, raw, artifact = approved
    calls = []

    def provider(*values):
        calls.append(values)
        return client.canonical({'choices': [{'finish_reason': 'stop', 'message': {
            'role': 'assistant', 'content': raw.decode('utf-8')}}],
            'usage': {'prompt_tokens': 1000, 'completion_tokens': 200, 'total_tokens': 1200}})

    timestamps = iter((0, 2000000000))
    monkeypatch.setattr(client, 'monotonic_ns', lambda: next(timestamps))
    result = retained.send(*args, KEY, confirmed=True, transport=provider)
    value = metrics.tariff(URL, MODEL, 'USD', '2027-01-08', 3000000, 12000000)
    tariff, pin = save(tmp_path / 'tariff.json', value)
    return (*args, result[retained.PIN], tariff, pin), artifact, calls


def test_exact_metrics_round_trip_without_recontacting_provider(completed, tmp_path):
    args, artifact, calls = completed
    result = operator.preview(*args, confirmed=True)
    assert result['cost_scenario_state'] == 'computed_flat_rate_scenario'
    assert result['flat_rate_cost_scenario']['total_currency_units'] == {'numerator': 27, 'denominator': 5000}
    assert result['provider_declared_usage']['total_tokens'] == 1200
    assert result['local_transport_elapsed_ms'] == 2000
    assert result['declared_completion_tokens_per_transport_second'] == {'numerator': 100, 'denominator': 1}
    assert result['declared_total_tokens_per_selected_task'] == {'numerator': 1200, 'denominator': 1}
    assert not result['actual_billed_cost_verified'] and not result['execution_authorized']
    assert str(artifact).encode() not in metrics.canonical(result)
    target = tmp_path / 'metrics.json'
    assert operator.export(*args, target, result[metrics.PIN], confirmed=True) == result
    assert operator.verify(*args, target, result[metrics.PIN], confirmed=True) == result
    assert len(calls) == 1
    assert KEY.encode() not in target.read_bytes()


def test_no_tariff_is_not_zero_cost(completed):
    args, _, calls = completed
    result = operator.preview(*args[:-2], None, None, confirmed=True)
    assert result['cost_scenario_state'] == 'tariff_not_supplied'
    assert result['flat_rate_cost_scenario'] is None
    assert result['provider_declared_usage']['total_tokens'] == 1200
    assert len(calls) == 1


@pytest.mark.parametrize('which', ['tariff', 'transport', 'response', 'result', 'artifact'])
def test_tampering_refused_without_network_request(completed, which):
    args, artifact, calls = completed
    path = {'tariff': args[-2], 'transport': args[6] / retained.TRANSPORT_RECEIPT,
            'response': args[6] / retained.RESPONSE, 'result': args[6] / retained.RECEIPT,
            'artifact': artifact}[which]
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview(*args, confirmed=True)
    assert len(calls) == 1


def test_output_alias_and_wrong_pin_refused(completed, tmp_path):
    args, artifact, calls = completed
    result = operator.preview(*args, confirmed=True)
    for target in (args[0][0], args[0][2], args[1], args[4], args[6],
                   args[6] / retained.RESPONSE, args[-2], artifact):
        with pytest.raises(ValueError):
            operator.export(*args, target, result[metrics.PIN], confirmed=True)
    target = tmp_path / 'wrong-metrics.json'
    with pytest.raises(ValueError):
        operator.export(*args, target, '0' * 64, confirmed=True)
    assert not target.exists()
    assert len(calls) == 1


def test_explicit_confirmation_and_cli():
    with pytest.raises(ValueError):
        operator.preview()
    parser = operator._parser()
    for command in ('preview', 'export', 'verify'):
        with pytest.raises(SystemExit) as exc:
            parser.parse_args([command, '--help'])
        assert exc.value.code == 0
