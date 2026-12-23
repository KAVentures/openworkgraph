"""Bridge exact retained advisory trial usage to frozen customer-pilot fields.

Only provider-declared consistent input/output token counts from complete
pinned trials enter a normalized telemetry derivative. An occurrence binds
a whole frozen case/arm replicate population, never a favorable subset.
Repeated exact result digests are not counted as independent requests.
No runtime cost, human effort, retries, or business outcome is inferred.
"""
from collections import Counter
import csv
import io
from copy import deepcopy
from hashlib import sha256

from . import task_context_pilot_delivery_advisory_customer_pilot as pilot
from . import task_context_pilot_delivery_advisory_customer_pilot_telemetry as telemetry
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_delivery_advisory_trial_query as query

INDEX = 'openworkgraph.delivery-advisory-customer-pilot-trial-usage-index.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-trial-usage.v1'
PIN = 'advisory_customer_pilot_trial_usage_sha256'
MAX_BYTES = 2 * 1024 * 1024
STATES = ('unmapped', 'incomplete_pinned_population', 'missing_consistent_usage',
          'repeated_exact_result', 'complete_declared_usage')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def assignment(customer_case, customer_arm, original_case, original_arm):
    require(customer_case['source_scope_sha256'] == original_case['scope_sha256'],
            'Customer and advisory trial source scope identities differ')
    return {'customer_case_sha256': digest(customer_case),
            'customer_arm_configuration_sha256': customer_arm['configuration_sha256'],
            'trial_case_id': original_case['case_id'], 'trial_arm_id': original_arm['arm_id'],
            'trial_case_sha256': digest(original_case), 'trial_arm_sha256': digest(original_arm)}


def specification(spec, spec_pin, trial_spec, trial_spec_pin, rows):
    value = {'format': INDEX, 'frozen_customer_specification_sha256': spec_pin,
             'frozen_trial_specification_sha256': trial_spec_pin, 'occurrences': deepcopy(list(rows))}
    validate(spec, spec_pin, trial_spec, trial_spec_pin, value, digest(value))
    return value


def validate(spec, spec_pin, trial_spec, trial_spec_pin, value, expected):
    slots = pilot.slots(spec, spec_pin)
    matrix.validate(trial_spec, trial_spec_pin)
    matrix.exact(value, ('format', 'frozen_customer_specification_sha256', 'frozen_trial_specification_sha256',
                         'occurrences'))
    require(value['format'] == INDEX and value['frozen_customer_specification_sha256'] == spec_pin
            and value['frozen_trial_specification_sha256'] == trial_spec_pin
            and matrix.pin(expected) and digest(value) == expected
            and len(canonical(value)) <= MAX_BYTES, 'Exact frozen trial-usage mapping required')
    rows = value['occurrences']
    require(isinstance(rows, list) and len(rows) == len(slots),
            'Every frozen customer occurrence requires an explicit mapping or null')
    cases = {row['case_id']: row for row in spec['cases']}
    arms = {row['arm_id']: row for row in spec['arms']}
    trial_cases = {row['case_id']: row for row in trial_spec['cases']}
    trial_arms = {row['arm_id']: row for row in trial_spec['arms']}
    seen = set()
    for slot, row in zip(slots, rows):
        matrix.exact(row, ('occurrence_id', 'assignment'))
        require(row['occurrence_id'] == slot['occurrence_id'], 'Frozen customer occurrence order differs')
        item = row['assignment']
        if item is None:
            continue
        matrix.exact(item, ('customer_case_sha256', 'customer_arm_configuration_sha256',
                            'trial_case_id', 'trial_arm_id', 'trial_case_sha256', 'trial_arm_sha256'))
        a, b = item['trial_case_id'], item['trial_arm_id']
        require(a in trial_cases and b in trial_arms and (a, b) not in seen,
                'Unknown or repeated exact trial case/arm assignment')
        require(item == assignment(cases[slot['case_id']], arms[slot['arm_id']], trial_cases[a], trial_arms[b]),
                'Customer occurrence or original trial configuration identity differs')
        seen.add((a, b))
    return rows


def template(spec, spec_pin, trial_spec, trial_spec_pin):
    return specification(spec, spec_pin, trial_spec, trial_spec_pin,
                         [{'occurrence_id': row['occurrence_id'], 'assignment': None}
                          for row in pilot.slots(spec, spec_pin)])


def _summary(rows):
    states = Counter(row['state'] for row in rows)
    return {'frozen_occurrence_count': len(rows),
            'state_counts': {state: states[state] for state in STATES},
            'mapped_trial_count': sum(row['mapped_trial_count'] for row in rows),
            'pinned_trial_count': sum(row['pinned_trial_count'] for row in rows),
            'usable_declared_usage_trial_count': sum(row['usable_declared_usage_trial_count'] for row in rows),
            'complete_declared_usage_occurrence_count': states[STATES[-1]],
            'full_population_declared_input_tokens': sum(row['complete_declared_input_tokens'] for row in rows)
                if states[STATES[-1]] == len(rows) else None,
            'full_population_declared_output_tokens': sum(row['complete_declared_output_tokens'] for row in rows)
                if states[STATES[-1]] == len(rows) else None}


def project(spec, spec_pin, trial_spec, trial_spec_pin, report, report_pin, value, expected):
    mappings = validate(spec, spec_pin, trial_spec, trial_spec_pin, value, expected)
    original = query.source(trial_spec, trial_spec_pin, report, report_pin)
    slots = pilot.slots(spec, spec_pin)
    grouped = {}
    for trial in original:
        grouped.setdefault((trial['case_id'], trial['arm_id']), []).append(trial)
    result_counts = Counter(row['client_result_sha256'] for row in original if row['state'] == matrix.STATES[-1])
    used = set()
    rows = []
    for slot, mapping in zip(slots, mappings):
        item = mapping['assignment']
        selected = [] if item is None else grouped[item['trial_case_id'], item['trial_arm_id']]
        pinned = [row for row in selected if row['state'] == matrix.STATES[-1]]
        usable = [row for row in pinned if row['provider_declared_usage']['state'] == matrix.USAGE_STATES[-1]]
        repeat = [row['trial_id'] for row in pinned if result_counts[row['client_result_sha256']] > 1]
        if item is None:
            state = STATES[0]
        elif repeat:
            state = STATES[3]
        elif len(pinned) != len(selected):
            state = STATES[1]
        elif len(usable) != len(selected):
            state = STATES[2]
        else:
            state = STATES[-1]
        used.update(row['trial_id'] for row in selected)
        a = sum(row['provider_declared_usage']['prompt_tokens'] for row in usable)
        b = sum(row['provider_declared_usage']['completion_tokens'] for row in usable)
        rows.append({**slot, 'assignment': deepcopy(item), 'state': state,
                     'mapped_trial_count': len(selected), 'pinned_trial_count': len(pinned),
                     'usable_declared_usage_trial_count': len(usable),
                     'repeated_exact_result_trial_count': len(repeat),
                     'repeated_exact_result_trial_ids': repeat,
                     'trials': [{'trial_id': row['trial_id'], 'trial_state': row['state'],
                                 'request_sha256': row['request_sha256'],
                                 'client_result_sha256': row['client_result_sha256'],
                                 'provider_declared_usage': deepcopy(row['provider_declared_usage'])} for row in selected],
                     'observed_declared_input_token_subtotal': a if usable else None,
                     'observed_declared_output_token_subtotal': b if usable else None,
                     'complete_declared_input_tokens': a if state == STATES[-1] else None,
                     'complete_declared_output_tokens': b if state == STATES[-1] else None,
                     'provider_usage_independently_verified': False})
    arms = [{'arm_id': arm['arm_id'], **_summary([row for row in rows if row['arm_id'] == arm['arm_id']])}
            for arm in spec['arms']]
    result = {'format': FORMAT, 'frozen_customer_specification_sha256': spec_pin,
              'frozen_trial_specification_sha256': trial_spec_pin, 'original_trial_report_sha256': report_pin,
              'trial_usage_mapping_bytes_sha256': expected, 'frozen_occurrence_count': len(rows),
              'frozen_trial_count': len(original), 'mapped_trial_count': len(used),
              'unmapped_trial_count': len(original) - len(used),
              'arms': arms, 'occurrences': rows,
              'retained_trial_arithmetic_recomputed': True,
              'original_trial_attempt_directories_reproduced_in_projection': False,
              'actual_client_configuration_verified': False, 'provider_usage_independently_verified': False,
              'historical_completeness_verified': False, 'provider_ranking_established': False,
              'business_outcome_verified': False, 'actual_total_billing_verified': False,
              'execution_authorized': False, 'deployment_approved': False,
              'external_distribution_authorized': False}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private trial-usage bridge exceeds byte budget')
    return result


def normalized_csv(result, expected):
    """Render only complete declared usage, with no fabricated human metrics."""
    require(isinstance(result, dict) and result.get('format') == FORMAT
            and matrix.pin(expected) and result.get(PIN) == expected
            and digest({key: value for key, value in result.items() if key != PIN}) == expected
            and all(result.get(key) is False for key in ('execution_authorized', 'deployment_approved',
                                                         'external_distribution_authorized')),
            'Exact nonauthorizing trial-usage projection required')
    stream = io.StringIO(newline='')
    writer = csv.writer(stream, lineterminator='\n')
    writer.writerow(telemetry.HEADER)
    seen = set()
    for row in result['occurrences']:
        ident = matrix.label(row['occurrence_id'])
        require(ident not in seen and row['state'] in STATES, 'Invalid retained trial-usage occurrence')
        seen.add(ident)
        if row['state'] != STATES[-1]:
            require(row['complete_declared_input_tokens'] is None and row['complete_declared_output_tokens'] is None,
                    'Incomplete usage cannot emit a full-population measurement')
            continue
        for direction in ('input', 'output'):
            key = 'complete_declared_' + direction + '_tokens'
            amount = matrix.integer(row[key], 0, pilot.MAX_METRIC)
            writer.writerow((ident, 'trial-usage-' + direction, 'metrics.provider_' + direction + '_tokens',
                             'tokens', str(amount)))
    raw = stream.getvalue().encode('utf-8')
    require(len(raw) <= telemetry.MAX_SOURCE_BYTES, 'Normalized trial-usage derivative exceeds byte budget')
    return raw
