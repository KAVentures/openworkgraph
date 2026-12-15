"""Explicit resolution of review discrepancies; never infer a consensus label.

The caller reproduces the original agreement from exact reviewer declarations.
Only assessable disagreement or insufficient assessable review can be
explicitly resolved. Unanimity is recorded as agreement, not truth.
"""
from collections import Counter
from copy import deepcopy
from datetime import date

from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_delivery_advisory_trial_adjudication as review
from . import task_context_pilot_delivery_advisory_trial_agreement as agree

TEMPLATE = 'openworkgraph.delivery-advisory-trial-discrepancy-resolution-template.v1'
DECLARATION = 'openworkgraph.delivery-advisory-trial-discrepancy-resolution-declaration.v1'
FORMAT = 'openworkgraph.delivery-advisory-trial-discrepancy-resolution-report.v1'
PIN = 'advisory_trial_discrepancy_resolution_sha256'
MAX_DECLARATION_BYTES = 2 * 1024 * 1024
MAX_REPORT_BYTES = 2 * 1024 * 1024
REASONS = ('assessable_disagreement', 'insufficient_assessable_judgments')
STATES = ('pending', 'resolved', 'deferred')
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _source(report, expected):
    review._pinned(report, expected, agree.PIN, agree.FORMAT)
    require(len(canonical(report)) <= agree.MAX_REPORT_BYTES
            and all(report.get(key) is False for key in ('reviewer_identity_verified',
                'reviewer_independence_verified', 'reviewer_blinding_independently_verified',
                'agreement_establishes_correctness', 'semantic_correctness_independently_verified',
                'consensus_label_established', 'provider_ranking_established', 'execution_authorized',
                'external_distribution_authorized')),
            'Exact nonauthorizing original reviewer agreement required')
    n = matrix.integer(report['declared_reviewer_count'], 2, agree.MAX_REVIEWERS)
    reviewers = report['reviewers']
    require(isinstance(reviewers, list) and len(reviewers) == n
            and len({matrix.label(row['private_reviewer_label']).casefold() for row in reviewers}) == n,
            'Original declared reviewer population differs')
    units = report['units']
    count = matrix.integer(report['selected_unit_count'], 1, review.MAX_UNITS)
    require(isinstance(units, list) and len(units) == count
            and report['planned_selected_reviewer_unit_count'] == n * count,
            'Original selected review population differs')
    for ordinal, unit in enumerate(units, 1):
        require(unit['review_reference'] == f'j{ordinal:04d}' and matrix.pin(unit['review_unit_sha256'])
                and unit['reviewer_count'] == n,
                'Original review unit identity differs')
        completed = matrix.integer(unit['reviewed_declaration_count'], 0, n)
        require(unit['pending_declaration_count'] == n - completed, 'Review coverage does not reconcile')
        matrix.exact(unit['dimensions'], review.DIMENSIONS)
        for key, states in review.DIMENSIONS.items():
            value = unit['dimensions'][key]
            matrix.exact(value, ('declared_counts', 'assessable_judgment_count',
                                'all_reviewed_judgments_agree', 'all_assessable_judgments_agree'))
            counts = value['declared_counts']
            matrix.exact(counts, states)
            require(sum(matrix.integer(counts[state], 0, n) for state in states) == completed,
                    'Original declared judgment population differs')
            assessable = completed - counts[states[-1]]
            require(value['assessable_judgment_count'] == assessable
                    and value['all_reviewed_judgments_agree'] is
                        (sum(counts[state] > 0 for state in states) == 1 if completed >= 2 else None)
                    and value['all_assessable_judgments_agree'] is
                        (sum(counts[state] > 0 for state in states[:-1]) == 1 if assessable >= 2 else None),
                    'Original agreement summary differs from declared counts')
    require(sum(row['reviewed_declaration_count'] for row in units) == report['reviewed_declaration_unit_count'],
            'Original reviewer coverage denominator differs')
    return units, {row['private_reviewer_label'].casefold() for row in reviewers}


def _population(report, expected):
    units, labels = _source(report, expected)
    rows = []
    agreements = 0
    for unit in units:
        for key, states in review.DIMENSIONS.items():
            value = unit['dimensions'][key]
            counts = value['declared_counts']
            assessable = value['assessable_judgment_count']
            if assessable >= 2 and value['all_assessable_judgments_agree']:
                agreements += 1
                continue
            reason = REASONS[0] if assessable >= 2 else REASONS[1]
            row = {'review_reference': unit['review_reference'], 'review_unit_sha256': unit['review_unit_sha256'],
                   'dimension': key, 'reason': reason, 'original_declared_counts': deepcopy(counts),
                   'original_assessable_judgment_count': assessable}
            row['resolution_slot_sha256'] = digest(row)
            rows.append(row)
    require(len(rows) + agreements == len(units) * len(review.DIMENSIONS),
            'Original review dimension denominator differs')
    return rows, agreements, labels


def template(report, expected, resolver):
    rows, agreements, labels = _population(report, expected)
    name = matrix.label(resolver)
    require(name.casefold() not in labels, 'Resolver label must differ from original declared reviewers')
    value = {'format': DECLARATION, 'original_agreement_sha256': expected,
             'review_packet_bytes_sha256': report['review_packet_bytes_sha256'],
             'private_resolver_label': name,
             'slots': [{'review_reference': row['review_reference'], 'dimension': row['dimension'],
                        'resolution_slot_sha256': row['resolution_slot_sha256'], 'state': 'pending',
                        'declared_resolution_date': None, 'declared_judgment': None,
                        'private_reason': None} for row in rows]}
    require(len(canonical(value)) <= MAX_DECLARATION_BYTES, 'Private discrepancy declaration exceeds byte budget')
    return {'format': TEMPLATE, 'original_agreement_sha256': expected,
            'selected_unit_count': report['selected_unit_count'],
            'original_unit_dimension_count': report['selected_unit_count'] * len(review.DIMENSIONS),
            'original_assessable_agreement_count': agreements, 'resolution_slot_count': len(rows),
            'slots': rows, 'declaration': value, 'declaration_bytes_sha256': digest(value),
            'execution_authorized': False, 'external_distribution_authorized': False}


def project(report, expected, value, declaration_pin):
    original = template(report, expected, value['private_resolver_label'])
    base = original['declaration']
    matrix.exact(value, base)
    require(matrix.pin(declaration_pin) and digest(value) == declaration_pin
            and len(canonical(value)) <= MAX_DECLARATION_BYTES
            and all(value[key] == base[key] for key in base if key != 'slots'),
            'Independent exact discrepancy resolution declaration required')
    slots = value['slots']
    require(isinstance(slots, list) and len(slots) == len(base['slots']),
            'Every discrepancy slot requires an explicit declaration')
    rows = []
    for row, pending, binding in zip(slots, base['slots'], original['slots']):
        matrix.exact(row, pending)
        require(all(row[key] == pending[key] for key in ('review_reference', 'dimension', 'resolution_slot_sha256'))
                and row['state'] in STATES, 'Resolution slot identity or disposition differs')
        if row['state'] == 'pending':
            require(row == pending, 'Pending discrepancy cannot contain inferred judgments or reasons')
        else:
            day = row['declared_resolution_date']
            require(isinstance(day, str) and date.fromisoformat(day).isoformat() == day,
                    'Explicit canonical declared resolution date required')
            review._text(row['private_reason'], 2000)
            if row['state'] == 'resolved':
                require(row['declared_judgment'] in review.DIMENSIONS[row['dimension']],
                        'Resolved discrepancy requires one supported explicit judgment')
            else:
                require(row['declared_judgment'] is None, 'Deferred discrepancy cannot contain a judgment')
        judgment = row['declared_judgment']
        rows.append({**deepcopy(binding), 'state': row['state'], 'declared_judgment': judgment,
                     'declared_resolution_date': row['declared_resolution_date'],
                     'private_reason_sha256': digest(row['private_reason']) if row['private_reason'] else None,
                     'judgment_present_in_original_declarations': (
                         binding['original_declared_counts'][judgment] > 0 if judgment is not None else None)})
    counts = Counter(row['state'] for row in rows)
    per_dimension = []
    for key in review.DIMENSIONS:
        population = [row for row in rows if row['dimension'] == key]
        per_dimension.append({'dimension': key, 'resolution_slot_count': len(population),
                              'resolution_state_counts': {state: sum(row['state'] == state for row in population)
                                                          for state in STATES},
                              'declared_resolution_judgment_counts': {state: sum(row['declared_judgment'] == state
                                  for row in population) for state in review.DIMENSIONS[key]}})
    result = {'format': FORMAT, 'original_agreement_sha256': expected,
              'review_packet_bytes_sha256': report['review_packet_bytes_sha256'],
              'declaration_bytes_sha256': declaration_pin, 'private_resolver_label': value['private_resolver_label'],
              'original_unit_dimension_count': original['original_unit_dimension_count'],
              'original_assessable_agreement_count': original['original_assessable_agreement_count'],
              'resolution_slot_count': len(rows), 'resolution_state_counts': {state: counts[state] for state in STATES},
              'resolved_cannot_assess_count': sum(row['declared_judgment'] == 'cannot_assess' for row in rows),
              'resolved_judgment_not_previously_declared_count': sum(
                  row['judgment_present_in_original_declarations'] is False for row in rows),
              'per_dimension': per_dimension, 'slots': rows,
              'original_reviewer_declarations_changed': False, 'resolver_identity_verified': False,
              'resolver_independence_verified': False, 'semantic_correctness_independently_verified': False,
              'consensus_truth_established': False, 'provider_ranking_established': False,
              'execution_authorized': False, 'external_distribution_authorized': False}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_REPORT_BYTES, 'Private discrepancy resolution report exceeds byte budget')
    return result
