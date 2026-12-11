"""Exact tariff arithmetic with explicit missingness and nonbilling claims."""
from copy import deepcopy

import pytest
from evals import task_context_pilot_delivery_advisory_review_client as client
from evals import task_context_pilot_delivery_advisory_review_client_metrics as metrics
from test_task_context_pilot_delivery_advisory_review_client import inputs, invoke, response


def material(monkeypatch, usage=True, duration=2000):
    values = inputs()
    request, approval = values[3:]
    envelope = client.decode(response(request['packet_bytes_sha256']), client.MAX_RESPONSE)
    if usage:
        envelope['usage'] = {'prompt_tokens': 1000, 'completion_tokens': 200, 'total_tokens': 1200}
    times = iter((0, duration * 1000000))
    monkeypatch.setattr(client, 'monotonic_ns', lambda: next(times))
    raw, transport = invoke(values, lambda *_: client.canonical(envelope), confirmed=True)
    result = client._sign({'format': metrics.RESULT, 'request_sha256': request[client.PIN],
                           'approval_sha256': approval[client.APPROVAL_PIN], 'transport_receipt_sha256': transport[client.RESULT_PIN],
                           'response_bytes_sha256': transport['response_bytes_sha256'], 'original_return_schema_verified': True,
                           'scope_sha256': 'a' * 64, 'retained_exchange_sha256': 'b' * 64,
                           'return_report_sha256': 'c' * 64, 'attempt_sha256': 'd' * 64, 'selected_task_count': 2,
                           **dict.fromkeys(('semantic_advice_verified', 'provider_identity_verified',
                               'provider_delivery_independently_verified', 'raw_provider_envelope_retained',
                               'human_review_declared', 'execution_authorized'), False)}, metrics.RESULT_PIN)
    return [request, request[client.PIN], approval[client.APPROVAL_PIN], transport,
            transport[client.RESULT_PIN], result, result[metrics.RESULT_PIN], raw]


def price(args):
    request = args[0]
    value = metrics.tariff(request['endpoint'], request['model'], 'USD', '2027-01-08', 3000000, 12000000)
    return value, metrics.digest(value)


def test_exact_cost_and_transport_rate_without_billing_claim(monkeypatch):
    args = material(monkeypatch)
    tariff = price(args)
    result = metrics.project(*args, *tariff)
    assert result['flat_rate_cost_scenario'] == {'currency': 'USD',
        'input_currency_units': {'numerator': 3, 'denominator': 1000},
        'output_currency_units': {'numerator': 3, 'denominator': 1250},
        'total_currency_units': {'numerator': 27, 'denominator': 5000}}
    assert result['declared_completion_tokens_per_transport_second'] == {'numerator': 100, 'denominator': 1}
    assert result['declared_total_tokens_per_selected_task'] == {'numerator': 600, 'denominator': 1}
    assert not result['actual_billed_cost_verified'] and not result['generation_only_throughput_measured']
    assert not result['provider_ranking_established'] and not result['execution_authorized']
    assert result == metrics.project(*args, *tariff)


def test_missing_usage_is_not_zero_cost(monkeypatch):
    args = material(monkeypatch, usage=False)
    result = metrics.project(*args, *price(args))
    assert result['cost_scenario_state'] == 'usable_declared_token_usage_not_retained'
    assert result['flat_rate_cost_scenario'] is None
    assert result['declared_completion_tokens_per_transport_second'] is None
    assert result['declared_total_tokens_per_selected_task'] is None


def test_missing_tariff_and_zero_duration_are_distinct(monkeypatch):
    args = material(monkeypatch, duration=0)
    result = metrics.project(*args)
    assert result['cost_scenario_state'] == 'tariff_not_supplied'
    assert result['flat_rate_cost_scenario'] is None
    assert result['declared_completion_tokens_per_transport_second'] is None
    assert result['declared_total_tokens_per_selected_task']['numerator'] == 600


@pytest.mark.parametrize('which', ['endpoint', 'model', 'currency', 'day', 'negative', 'bool', 'oversize', 'basis', 'extra', 'wrong_pin'])
def test_invalid_or_unrelated_tariff_refused(monkeypatch, which):
    args = material(monkeypatch)
    value, pin = price(args)
    if which == 'endpoint': value['endpoint'] = 'https://other.example.com/v1/chat/completions'
    elif which == 'model': value['model'] = 'other'
    elif which == 'currency': value['currency'] = '$'
    elif which == 'day': value['declared_rate_date'] = '2027-02-30'
    elif which == 'negative': value['input_microunits_per_million_tokens'] = -1
    elif which == 'bool': value['output_microunits_per_million_tokens'] = True
    elif which == 'oversize': value['input_microunits_per_million_tokens'] = metrics.MAX_RATE + 1
    elif which == 'basis': value['basis'] = 'verified_billing'
    elif which == 'extra': value['actual_invoice_verified'] = True
    pin = '0' * 64 if which == 'wrong_pin' else metrics.digest(value)
    with pytest.raises(ValueError):
        metrics.project(*args, value, pin)


@pytest.mark.parametrize('which', ['request', 'transport', 'result', 'response', 'authority', 'count'])
def test_incompatible_result_refused(monkeypatch, which):
    args = material(monkeypatch)
    value, pin = price(args)
    if which == 'request': args[1] = '0' * 64
    elif which == 'transport': args[4] = '0' * 64
    elif which == 'result': args[6] = '0' * 64
    elif which == 'response': args[7] += b' '
    else:
        args[5]['execution_authorized' if which == 'authority' else 'selected_task_count'] = True
        args[5][metrics.RESULT_PIN] = metrics.digest({k: v for k, v in args[5].items() if k != metrics.RESULT_PIN})
        args[6] = args[5][metrics.RESULT_PIN]
    with pytest.raises(ValueError):
        metrics.project(*args, value, pin)


def test_metrics_does_not_mutate_original_inputs(monkeypatch):
    args = material(monkeypatch)
    prices = price(args)
    saved = deepcopy((args, prices))
    result = metrics.project(*args, *prices)
    result['provider_declared_usage'].clear()
    assert (args, prices) == saved
