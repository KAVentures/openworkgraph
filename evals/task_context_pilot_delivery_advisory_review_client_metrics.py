"""Local advisory request metrics and explicit flat-rate scenario cost.

Token counts and timing are retained declarations, not independently verified
billing evidence. Missing usage is never imputed. An optional operator-supplied
tariff binds the exact model and endpoint; it does not fetch current prices.
"""
from datetime import date
from fractions import Fraction
import re

from . import task_context_pilot_delivery_advisory_review_client as client

TARIFF = 'openworkgraph.delivery-advisory-review-client-tariff.v1'
FORMAT = 'openworkgraph.delivery-advisory-review-client-metrics.v1'
PIN = 'advisory_review_client_metrics_sha256'
RESULT = 'openworkgraph.delivery-advisory-worklist-client-result.v1'
RESULT_PIN = 'advisory_worklist_client_result_sha256'
MAX_TARIFF_BYTES = 16 * 1024
MAX_REPORT_BYTES = 32 * 1024
MAX_RATE = 10 ** 12
require = client.require
canonical = client.canonical
digest = client.digest


def tariff(endpoint, model, currency, declared_date, input_rate, output_rate):
    """Rates are integer millionths of a currency unit per million tokens."""
    value = {'format': TARIFF, 'endpoint': endpoint, 'model': model, 'currency': currency,
             'declared_rate_date': declared_date, 'input_microunits_per_million_tokens': input_rate,
             'output_microunits_per_million_tokens': output_rate,
             'basis': 'flat_declared_token_rates_only'}
    validate_tariff(value, digest(value))
    return value


def validate_tariff(value, expected):
    client.exact(value, ('format', 'endpoint', 'model', 'currency', 'declared_rate_date',
                         'input_microunits_per_million_tokens', 'output_microunits_per_million_tokens', 'basis'))
    require(client.pin(expected) and digest(value) == expected and value['format'] == TARIFF
            and value['basis'] == 'flat_declared_token_rates_only'
            and len(canonical(value)) <= MAX_TARIFF_BYTES,
            'Independent exact declared tariff required')
    client.endpoint(value['endpoint'])
    client.model_id(value['model'])
    require(isinstance(value['currency'], str) and re.fullmatch(r'[A-Z]{3}', value['currency']) is not None,
            'Explicit three-letter currency label required')
    day = value['declared_rate_date']
    require(isinstance(day, str) and date.fromisoformat(day).isoformat() == day,
            'Explicit canonical declared rate date required')
    client.integer(value['input_microunits_per_million_tokens'], 0, MAX_RATE)
    client.integer(value['output_microunits_per_million_tokens'], 0, MAX_RATE)
    return value


def _fraction(numerator, denominator):
    value = Fraction(numerator, denominator)
    return {'numerator': value.numerator, 'denominator': value.denominator}


def _result(request, request_pin, approval_pin, transport, transport_pin, result, result_pin, response):
    client.validate_transport_receipt(request, request_pin, approval_pin, transport, transport_pin, response)
    client._pinned(result, result_pin, RESULT_PIN, RESULT)
    require(result['request_sha256'] == request_pin and result['approval_sha256'] == approval_pin
            and result['transport_receipt_sha256'] == transport_pin
            and result['response_bytes_sha256'] == transport['response_bytes_sha256']
            and result['original_return_schema_verified'] is True
            and all(result.get(key) is False for key in ('semantic_advice_verified', 'provider_identity_verified',
                'provider_delivery_independently_verified', 'raw_provider_envelope_retained',
                'human_review_declared', 'execution_authorized'))
            and all(client.pin(result[key]) for key in ('scope_sha256', 'retained_exchange_sha256',
                                                      'return_report_sha256', 'attempt_sha256')),
            'Metrics require exact completed locally reconciled client result')
    client.integer(result['selected_task_count'], 1, 32)
    return result


def project(request, request_pin, approval_pin, transport, transport_pin, result, result_pin, response,
            price=None, price_pin=None):
    """Compute exact scenario arithmetic from a separately reproduced result."""
    _result(request, request_pin, approval_pin, transport, transport_pin, result, result_pin, response)
    require((price is None) == (price_pin is None), 'Complete optional declared tariff custody required')
    if price is not None:
        validate_tariff(price, price_pin)
        require(price['endpoint'] == request['endpoint'] and price['model'] == request['model'],
                'Declared tariff does not bind exact outbound model and destination')
    usage = transport['provider_declared_usage']
    elapsed = transport['local_transport_elapsed_ms']
    reported = usage['state'] == 'reported_consistent'
    prompt, completion, total = (usage[key] for key in ('prompt_tokens', 'completion_tokens', 'total_tokens'))
    cost = None
    if price is not None and reported:
        incoming = prompt * price['input_microunits_per_million_tokens']
        outgoing = completion * price['output_microunits_per_million_tokens']
        # 1e6 tokens per declared rate and 1e6 micro-units per currency unit.
        cost = {'currency': price['currency'], 'input_currency_units': _fraction(incoming, 10 ** 12),
                'output_currency_units': _fraction(outgoing, 10 ** 12),
                'total_currency_units': _fraction(incoming + outgoing, 10 ** 12)}
    state = ('computed_flat_rate_scenario' if cost is not None else
             'tariff_not_supplied' if price is None else 'usable_declared_token_usage_not_retained')
    request_bytes = client.integer(request['request_byte_count'], 1, client.MAX_REQUEST)
    value = {'format': FORMAT, 'request_sha256': request_pin, 'client_result_sha256': result_pin,
             'transport_receipt_sha256': transport_pin, 'return_report_sha256': result['return_report_sha256'],
             'packet_bytes_sha256': request['packet_bytes_sha256'], 'model': request['model'],
             'request_byte_count': request_bytes, 'response_byte_count': len(response),
             'selected_task_count': result['selected_task_count'], 'local_transport_elapsed_ms': elapsed,
             'provider_declared_usage': dict(usage), 'declared_tariff_sha256': price_pin,
             'cost_scenario_state': state, 'flat_rate_cost_scenario': cost,
             'declared_completion_tokens_per_transport_second':
                 _fraction(completion * 1000, elapsed) if reported and elapsed > 0 else None,
             'declared_total_tokens_per_selected_task':
                 _fraction(total, result['selected_task_count']) if reported else None,
             'provider_usage_independently_verified': False, 'local_elapsed_independently_verified': False,
             'declared_prices_independently_verified': False, 'actual_billed_cost_verified': False,
             'generation_only_throughput_measured': False, 'semantic_advice_verified': False,
             'provider_ranking_established': False, 'execution_authorized': False,
             'external_distribution_authorized': False}
    value[PIN] = digest(value)
    require(len(canonical(value)) <= MAX_REPORT_BYTES, 'Private client metrics exceeds byte budget')
    return value
