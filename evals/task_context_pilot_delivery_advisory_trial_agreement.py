"""Exact descriptive agreement of separate human declarations on one retained packet.

No consensus label is constructed. Missing and cannot-assess judgments remain
visible. Agreement does not establish reviewer independence or advice truth.
"""
from collections import Counter
from fractions import Fraction
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_delivery_advisory_trial_adjudication as review

FORMAT = 'openworkgraph.delivery-advisory-trial-review-agreement.v1'
PIN = 'advisory_trial_review_agreement_sha256'
MAX_REVIEWERS = 8
MAX_REPORT_BYTES = 2 * 1024 * 1024
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _fraction(numerator, denominator):
    return matrix._fraction(Fraction(numerator, denominator)) if denominator else None


def source(value, expected):
    require(matrix.pin(expected) and digest(value) == expected
            and len(canonical(value)) <= review.MAX_DECLARATION_BYTES,
            'Independent exact reviewer declaration digest required')
    return {'declaration': deepcopy(value), 'declaration_bytes_sha256': expected}


def _contingency(items, states):
    counts = Counter(items)
    n = len(items)
    diagonal = sum(counts[a, a] for a in states)
    left = {a: sum(counts[a, b] for b in states) for a in states}
    right = {b: sum(counts[a, b] for a in states) for b in states}
    expected_num = sum(left[a] * right[a] for a in states)
    denominator = n * n - expected_num
    return {
        'paired_count': n, 'agreement_count': diagonal, 'disagreement_count': n - diagonal,
        'observed_agreement': _fraction(diagonal, n),
        'expected_agreement_from_observed_marginals': _fraction(expected_num, n * n),
        'cohens_kappa': _fraction(diagonal * n - expected_num, denominator),
        'cohens_kappa_state': ('no_paired_judgments' if not n else
                               'undefined_constant_marginals' if not denominator else 'computed'),
        'left_marginal_counts': left, 'right_marginal_counts': right,
        'contingency': [{'left': a, 'right': b, 'count': counts[a, b]} for a in states for b in states],
    }


def _dimension(left, right, key):
    states = review.DIMENSIONS[key]
    both = [(a['judgments'][key], b['judgments'][key])
            for a, b in zip(left, right) if a['state'] == b['state'] == 'reviewed']
    assessable = [(a, b) for a, b in both if a != states[-1] and b != states[-1]]
    missing = Counter('both_reviewed' if a['state'] == b['state'] == 'reviewed' else
                      'left_only_reviewed' if a['state'] == 'reviewed' else
                      'right_only_reviewed' if b['state'] == 'reviewed' else 'neither_reviewed'
                      for a, b in zip(left, right))
    return {'selected_unit_count': len(left),
            'review_coverage_counts': {key: missing[key] for key in
                                       ('both_reviewed', 'left_only_reviewed', 'right_only_reviewed', 'neither_reviewed')},
            'both_reviewed_with_cannot_assess_count': len(both) - len(assessable),
            'all_declared_categories': _contingency(both, states),
            'assessable_categories_only': _contingency(assessable, states[:-1])}


def _unit(mapping, declarations):
    selected = [rows[mapping['ordinal']] for rows in declarations]
    reviewed = [row for row in selected if row['state'] == 'reviewed']
    dimensions = {}
    for key, states in review.DIMENSIONS.items():
        values = [row['judgments'][key] for row in reviewed]
        assessable = [value for value in values if value != states[-1]]
        dimensions[key] = {'declared_counts': {state: values.count(state) for state in states},
                           'assessable_judgment_count': len(assessable),
                           'all_reviewed_judgments_agree': len(set(values)) == 1 if len(values) >= 2 else None,
                           'all_assessable_judgments_agree': len(set(assessable)) == 1 if len(assessable) >= 2 else None}
    return {'review_reference': mapping['review_reference'], 'review_unit_sha256': mapping['review_unit_sha256'],
            'trial_id': mapping['trial_id'], 'arm_id': mapping['arm_id'], 'case_id': mapping['case_id'],
            'replicate': mapping['replicate'], 'reviewer_count': len(selected),
            'reviewed_declaration_count': len(reviewed), 'pending_declaration_count': len(selected) - len(reviewed),
            'dimensions': dimensions}


def project(spec, spec_pin, report, report_pin, selected, selected_pin, sources, packet, custody, custody_pin,
            declarations):
    """Reproduce common preparation once and validate each complete reviewer declaration."""
    actual = review.prepare(spec, spec_pin, report, report_pin, selected, selected_pin, sources)
    require(canonical(actual[0]) == canonical(packet) and canonical(actual[1]) == canonical(custody),
            'Common retained review preparation differs from original selected sources')
    mapping = review._bindings(packet, custody, custody_pin)
    require(isinstance(declarations, list) and 2 <= len(declarations) <= MAX_REVIEWERS,
            'Explicit bounded population of at least two reviewer declarations required')
    labels, pins, reviewed_rows, headers = set(), set(), [], []
    for number, item in enumerate(declarations, 1):
        matrix.exact(item, ('declaration', 'declaration_bytes_sha256'))
        value, expected = item['declaration'], item['declaration_bytes_sha256']
        rows = review._declaration(packet, custody, custody_pin, value, expected)
        label = matrix.label(value['private_reviewer_label'])
        require(label.casefold() not in labels and expected not in pins,
                'Distinct declared reviewer labels and declaration digests required')
        labels.add(label.casefold())
        pins.add(expected)
        reviewed_rows.append(rows)
        counts = review._counts(rows)
        headers.append({'reviewer_number': number, 'private_reviewer_label': label,
                        'declaration_bytes_sha256': expected, **counts,
                        'reviewer_identity_verified': False})
    units = [_unit({**row, 'ordinal': i}, reviewed_rows) for i, row in enumerate(mapping)]
    pairs = []
    for i, left in enumerate(reviewed_rows):
        for j in range(i + 1, len(reviewed_rows)):
            right = reviewed_rows[j]
            pairs.append({'left_reviewer_number': i + 1, 'right_reviewer_number': j + 1,
                          'dimensions': {key: _dimension(left, right, key) for key in review.DIMENSIONS}})
    n = len(units)
    arm_counts = []
    tasks = {case['case_id']: case['selected_task_count'] for case in spec['cases']}
    planned = sum(tasks.values()) * spec['replicates']
    for arm in spec['arms']:
        name = arm['arm_id']
        rows = [row for row in units if row['arm_id'] == name]
        completed = sum(tasks[row['case_id']] for row in report['trials']
                        if row['arm_id'] == name and row['state'] == 'complete_pinned')
        arm_counts.append({'arm_id': name, 'frozen_task_occurrence_count': planned,
                           'pinned_completed_task_occurrence_count': completed,
                           'selected_unit_count': len(rows),
                           'units_reviewed_by_every_declared_reviewer': sum(
                               row['reviewed_declaration_count'] == len(headers) for row in rows),
                           'units_reviewed_by_no_declared_reviewer': sum(
                               row['reviewed_declaration_count'] == 0 for row in rows)})
    result = {'format': FORMAT, 'frozen_specification_sha256': spec_pin, 'trial_report_sha256': report_pin,
              'selection_sha256': selected_pin, 'review_packet_bytes_sha256': digest(packet),
              'private_custody_sha256': custody_pin, 'declared_reviewer_count': len(headers),
              'frozen_task_occurrence_count': planned * len(spec['arms']), 'selected_unit_count': n,
              'planned_selected_reviewer_unit_count': n * len(headers),
              'reviewed_declaration_unit_count': sum(row['reviewed_declaration_count'] for row in units),
              'reviewers': headers, 'arms': arm_counts, 'units': units, 'reviewer_pairs': pairs,
              'reviewer_identity_verified': False, 'reviewer_independence_verified': False,
              'reviewer_blinding_independently_verified': False, 'agreement_establishes_correctness': False,
              'semantic_correctness_independently_verified': False, 'consensus_label_established': False,
              'provider_ranking_established': False, 'execution_authorized': False,
              'external_distribution_authorized': False}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_REPORT_BYTES, 'Private reviewer agreement report exceeds byte budget')
    return result
