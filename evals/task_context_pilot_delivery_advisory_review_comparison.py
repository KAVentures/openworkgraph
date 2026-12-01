"""Compare structurally reconciled advisory returns, not model correctness.

Every return must bind one exact exchange, worklist, packet and selected task
population. The caller must independently reproduce the original responses.
Duplicate byte identities and categorical disagreements are explicit; no
source is ranked, voted into approval, or treated as independently truthful.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_review_client as client

FORMAT = 'openworkgraph.delivery-advisory-worklist-return-comparison.v1'
PIN = 'advisory_worklist_return_comparison_sha256'
SOURCE = 'openworkgraph.delivery-advisory-investigation-worklist-return-report.v1'
SOURCE_PIN = 'advisory_investigation_worklist_return_sha256'
ADVICE = ('inspect_suggested_local_operation', 'request_more_context', 'no_suggestion')
PRIORITIES = ('first', 'later', 'unspecified')
MAX_SOURCES = 8
MAX_TASKS = 32
MAX_BYTES = 256 * 1024
IDENTITIES = ('scope_sha256', 'retained_exchange_sha256', 'worklist_sha256', 'current_plan_sha256',
              'lineage_progress_sha256', 'private_custody_sha256', 'packet_bytes_sha256')
FALSE_FIELDS = ('semantic_advice_verified', 'provider_identity_verified', 'provider_delivery_verified',
                'human_review_declared', 'actual_task_execution_verified', 'external_distribution_authorized',
                'execution_authorized')
require = client.require
canonical = client.canonical
digest = client.digest


def _text(value):
    require(isinstance(value, str) and 1 <= len(value) <= 1000 and bool(value.strip())
            and all((ord(c) >= 32 and not 0xD800 <= ord(c) <= 0xDFFF) or c in '\n\t' for c in value),
            'Expected bounded untrusted advice text')


def _source(report, expected):
    client._pinned(report, expected, SOURCE_PIN, SOURCE)
    require(all(client.pin(report[key]) for key in (*IDENTITIES, 'response_bytes_sha256'))
            and all(report.get(key) is False for key in FALSE_FIELDS)
            and type(report.get('resolved_original_action_count')) is int
            and report['resolved_original_action_count'] == 0,
            'Only unresolved structurally reconciled original advice is comparable')
    count = client.integer(report['selected_task_count'], 1, MAX_TASKS)
    rows = report['dispositions']
    require(isinstance(rows, list) and len(rows) == count, 'Exact selected task population required')
    names = set()
    counts = dict.fromkeys(ADVICE, 0)
    mappings = []
    for number, row in enumerate(rows, 1):
        client.exact(row, ('original_task', 'untrusted_advice'))
        mapping, advice = row['original_task'], row['untrusted_advice']
        client.exact(mapping, ('reference', 'task_id', 'task_sha256', 'original_task_row_sha256'))
        client.exact(advice, ('reference', 'advice', 'priority', 'rationale', 'uncertainty'))
        name = mapping['task_id']
        client._label(name)
        require(name.casefold() not in names and mapping['reference'] == advice['reference'] == f't{number:03d}'
                and client.pin(mapping['task_sha256']) and client.pin(mapping['original_task_row_sha256'])
                and advice['advice'] in ADVICE and advice['priority'] in PRIORITIES
                and (advice['advice'] != ADVICE[-1] or advice['priority'] == PRIORITIES[-1]),
                'Original task or disposition identity differs')
        _text(advice['rationale'])
        _text(advice['uncertainty'])
        counts[advice['advice']] += 1
        names.add(name.casefold())
        mappings.append(deepcopy(mapping))
    require(counts == report['disposition_counts'], 'Original advice denominator differs')
    return mappings


def source(label, report, expected):
    client._label(label)
    _source(report, expected)
    return {'declared_source_label': label, 'return_report': deepcopy(report), 'return_report_sha256': expected}


def project(sources):
    require(isinstance(sources, list) and 2 <= len(sources) <= MAX_SOURCES,
            'Explicit bounded comparison of at least two retained responses required')
    labels = set()
    first = sources[0]['return_report']
    identity = {key: first[key] for key in IDENTITIES}
    population = _source(first, sources[0]['return_report_sha256'])
    headers, indexes = [], []
    response_occurrences = {}
    response_reports = {}
    for number, entry in enumerate(sources, 1):
        client.exact(entry, ('declared_source_label', 'return_report', 'return_report_sha256'))
        label = client._label(entry['declared_source_label'])
        report, pin = entry['return_report'], entry['return_report_sha256']
        require(label.casefold() not in labels and _source(report, pin) == population
                and all(report[key] == value for key, value in identity.items()),
                'Comparison requires distinct labels and the exact same original selected exchange')
        labels.add(label.casefold())
        response_pin = report['response_bytes_sha256']
        require(response_pin not in response_reports or response_reports[response_pin] == pin,
                'Same exact response bytes cannot produce conflicting reconciled reports')
        response_reports[response_pin] = pin
        headers.append({'source_number': number, 'declared_source_label': label, 'return_report_sha256': pin,
                        'response_bytes_sha256': response_pin,
                        'first_earlier_source_with_same_response_bytes': response_occurrences.get(response_pin),
                        'provider_identity_verified': False})
        response_occurrences.setdefault(response_pin, number)
        indexes.append([row['untrusted_advice'] for row in report['dispositions']])
    rows = []
    for offset, mapping in enumerate(population):
        items = [index[offset] for index in indexes]
        advice = dict.fromkeys(ADVICE, 0)
        advice.update(Counter(row['advice'] for row in items))
        priorities = dict.fromkeys(PRIORITIES, 0)
        priorities.update(Counter(row['priority'] for row in items))
        rows.append({'original_task': mapping, 'advice_counts': advice, 'priority_counts': priorities,
                     'all_categorical_advice_agrees': len(set(row['advice'] for row in items)) == 1,
                     'all_categorical_priority_agrees': len(set(row['priority'] for row in items)) == 1,
                     'source_dispositions': [{'source_number': n, 'advice': row['advice'], 'priority': row['priority'],
                                              'untrusted_advice_sha256': digest(row)}
                                             for n, row in enumerate(items, 1)],
                     'execution_authorized': False})
    pairs = []
    for i, left in enumerate(indexes):
        for j in range(i + 1, len(indexes)):
            right = indexes[j]
            advice_agreement = sum(a['advice'] == b['advice'] for a, b in zip(left, right))
            priority_agreement = sum(a['priority'] == b['priority'] for a, b in zip(left, right))
            joint_agreement = sum((a['advice'], a['priority']) == (b['advice'], b['priority']) for a, b in zip(left, right))
            pairs.append({'left_source_number': i + 1, 'right_source_number': j + 1,
                          'selected_task_count': len(rows), 'categorical_advice_agreement_count': advice_agreement,
                          'categorical_priority_agreement_count': priority_agreement,
                          'joint_categorical_agreement_count': joint_agreement,
                          'same_exact_response_bytes': headers[i]['response_bytes_sha256'] == headers[j]['response_bytes_sha256']})
    result = {'format': FORMAT, **identity, 'source_count': len(sources), 'selected_task_count': len(rows),
              'distinct_response_byte_identity_count': len(response_occurrences),
              'repeated_response_byte_occurrence_count': len(sources) - len(response_occurrences),
              'categorical_advice_disagreement_task_count': sum(not row['all_categorical_advice_agrees'] for row in rows),
              'categorical_priority_disagreement_task_count': sum(not row['all_categorical_priority_agrees'] for row in rows),
              'sources': headers, 'tasks': rows, 'pairwise_counts': pairs,
              'provider_identity_verified': False, 'provider_independence_verified': False,
              'semantic_advice_verified': False, 'agreement_establishes_correctness': False,
              'provider_ranking_established': False, 'human_review_declared': False,
              'execution_authorized': False, 'external_distribution_authorized': False,
              'resolved_original_action_count': 0}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private comparison exceeds byte budget')
    return result
