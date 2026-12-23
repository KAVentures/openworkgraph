"""Reconcile explicitly retained investigation evidence and local review history.

Every snapshot belongs to the same immutable investigation plan. The
filesystem caller independently reproduces each retained report. This
projection compares declared observations, not actual chronological events.
An absent snapshot report remains unobserved, never an inferred deletion,
measurement failure or revocation of authority.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_investigation_plan as planning
from . import task_context_pilot_delivery_advisory_investigation_evidence as intake
from . import task_context_pilot_delivery_advisory_investigation_acceptance as acceptance
from . import task_context_pilot_delivery_advisory_investigation_status as status
from . import task_context_pilot_delivery_advisory_investigation_history_delta as delta

FORMAT = 'openworkgraph.delivery-advisory-investigation-history.v1'
PIN = 'advisory_investigation_history_sha256'
MAX_SNAPSHOTS = 12
CRITERION_CHANGES = (
    'unobserved_both', 'report_became_unobserved', 'observed_after_gap',
    'missing_both', 'measurement_declared', 'measurement_no_longer_declared',
    'threshold_recovered', 'threshold_regressed', 'same_declared_observation',
    'changed_within_same_threshold_state',
)
EVIDENCE_CHANGES = (
    'unobserved_both', 'report_became_unobserved', 'observed_after_gap',
    'same_task_evidence', 'criteria_now_declared_met', 'criteria_no_longer_declared_met',
    'changed_task_evidence',
)
ACCEPTANCE_CHANGES = (
    'unobserved_both', 'report_became_unobserved', 'observed_after_gap',
    'same_acceptance_declaration', 'local_acceptance_now_declared',
    'local_acceptance_no_longer_declared', 'different_evidence_requires_separate_review',
    'changed_review_declaration',
)
require = planning.require
digest = planning.digest
canonical = planning.canonical
exact = planning.exact


def snapshot(snapshot_id, declared_date, evidence=None, evidence_pin=None,
             review=None, review_pin=None):
    """Explicit local source tuple; an absent report must have a null pin."""
    planning.identifier(snapshot_id)
    planning.day(declared_date)
    require((evidence is None and evidence_pin is None)
            or (isinstance(evidence, dict) and planning.pin(evidence_pin)),
            'Explicit evidence report and independent digest, or null, required')
    require((review is None and review_pin is None)
            or (evidence is not None and isinstance(review, dict) and planning.pin(review_pin)),
            'Explicit acceptance report requires retained evidence and independent digest')
    return {
        'snapshot_id': snapshot_id, 'declared_date': declared_date,
        'evidence_report': evidence, 'evidence_sha256': evidence_pin,
        'acceptance_report': review, 'acceptance_sha256': review_pin,
    }


def _criterion(original, row):
    if row is None:
        return None
    require(all(row[key] == original[key] for key in original)
            and row['measurement_truth_verified'] is False,
            'Original criterion observation correspondence differs')
    value = row['declared_observed_value']
    disposition = row['disposition']
    require(disposition in intake.CRITERION_STATES,
            'Unknown declared criterion disposition')
    if value is None:
        require(disposition == 'missing_observation'
                and row['observation_artifact_bytes_sha256'] is None,
                'Missing observation must remain null')
    else:
        planning.integer(value, high=10000 if original['unit'] == 'basis_points' else planning.MAX_METRIC)
        threshold, operator = original['threshold'], original['operator']
        met = value <= threshold if operator == 'at_most' else value >= threshold if operator == 'at_least' else value == threshold
        require(disposition == ('threshold_met' if met else 'threshold_not_met')
                and planning.pin(row['observation_artifact_bytes_sha256']),
                'Declared threshold or artifact observation correspondence differs')
    return {'declared_observed_value': value, 'disposition': disposition,
            'observation_artifact_bytes_sha256': row['observation_artifact_bytes_sha256']}


def _criterion_change(before, after):
    if before is None and after is None:
        return CRITERION_CHANGES[0]
    if after is None:
        return CRITERION_CHANGES[1]
    if before is None:
        return CRITERION_CHANGES[2]
    left, right = before['declared_observed_value'], after['declared_observed_value']
    if left is None and right is None:
        return CRITERION_CHANGES[3]
    if left is None:
        return CRITERION_CHANGES[4]
    if right is None:
        return CRITERION_CHANGES[5]
    if before['disposition'] == 'threshold_not_met' and after['disposition'] == 'threshold_met':
        return CRITERION_CHANGES[6]
    if before['disposition'] == 'threshold_met' and after['disposition'] == 'threshold_not_met':
        return CRITERION_CHANGES[7]
    return CRITERION_CHANGES[8] if before == after else CRITERION_CHANGES[9]


def _evidence_change(before, after):
    if before is None and after is None:
        return EVIDENCE_CHANGES[0]
    if after is None:
        return EVIDENCE_CHANGES[1]
    if before is None:
        return EVIDENCE_CHANGES[2]
    if before == after:
        return EVIDENCE_CHANGES[3]
    left = before['evidence_disposition'] == 'declared_criteria_met'
    right = after['evidence_disposition'] == 'declared_criteria_met'
    if not left and right:
        return EVIDENCE_CHANGES[4]
    if left and not right:
        return EVIDENCE_CHANGES[5]
    return EVIDENCE_CHANGES[6]


def _acceptance_change(before, after):
    if before is None and after is None:
        return ACCEPTANCE_CHANGES[0]
    if after is None:
        return ACCEPTANCE_CHANGES[1]
    if before is None:
        return ACCEPTANCE_CHANGES[2]
    if before == after:
        return ACCEPTANCE_CHANGES[3]
    # A decision bound to different evidence is never a continuation of
    # the previous acceptance, even if its categorical label is identical.
    if before['task_evidence_sha256'] != after['task_evidence_sha256']:
        return ACCEPTANCE_CHANGES[6]
    left = before['acceptance_disposition'] == 'local_acceptance_declared'
    right = after['acceptance_disposition'] == 'local_acceptance_declared'
    if not left and right:
        return ACCEPTANCE_CHANGES[4]
    if left and not right:
        return ACCEPTANCE_CHANGES[5]
    return ACCEPTANCE_CHANGES[7]


def _evidence_ref(row):
    if row is None:
        return None
    return {'task_evidence_sha256': digest(row), 'declared_state': row['declared_state'],
            'evidence_disposition': row['evidence_disposition'],
            'retained_artifact_count': row['retained_artifact_count'],
            'criterion_counts': deepcopy(row['criterion_counts'])}


def _acceptance_ref(row):
    if row is None:
        return None
    return {'task_acceptance_sha256': digest(row),
            'task_evidence_sha256': row['task_evidence_sha256'],
            'declared_state': row['state'], 'acceptance_disposition': row['acceptance_disposition'],
            'declared_review_date': row['review_date']}


def _slot_rows(task, observation):
    originals = task['required_artifacts']
    if observation is None:
        return [None] * len(originals)
    slots = observation['artifacts']
    require(isinstance(slots, list) and len(slots) == len(originals) == observation['artifact_count'],
            'Every original artifact slot must remain represented')
    for original, row in zip(originals, slots):
        require(all(row[key] == original[key] for key in original)
                and row['artifact_authenticity_verified'] is False,
                'Original retained artifact slot correspondence differs')
        delta.identity(row)
    require(sum(row['exact_retained_bytes_verified'] for row in slots) == observation['retained_artifact_count'],
            'Retained artifact slot count differs')
    return slots


def _normalized(plan, plan_pin, snapshots):
    tasks = intake.source(plan, plan_pin)
    require(isinstance(snapshots, (list, tuple)) and 2 <= len(snapshots) <= MAX_SNAPSHOTS,
            'Explicit ordered two-to-twelve investigation snapshots required')
    seen = set()
    previous_date = None
    normalized = []
    for number, row in enumerate(snapshots, 1):
        exact(row, ('snapshot_id', 'declared_date', 'evidence_report', 'evidence_sha256',
                    'acceptance_report', 'acceptance_sha256'))
        snapshot(row['snapshot_id'], row['declared_date'], row['evidence_report'],
                 row['evidence_sha256'], row['acceptance_report'], row['acceptance_sha256'])
        name = row['snapshot_id'].casefold()
        require(name not in seen and (previous_date is None or row['declared_date'] >= previous_date),
                'Duplicate snapshot label or backwards declared snapshot date')
        seen.add(name)
        previous_date = row['declared_date']
        evidence, evidence_pin = row['evidence_report'], row['evidence_sha256']
        review, review_pin = row['acceptance_report'], row['acceptance_sha256']
        evidence_rows = {} if evidence is None else {
            task['task_id']: observation for task, observation in acceptance.source(plan, plan_pin, evidence, evidence_pin)}
        review_rows = status._acceptance(plan, plan_pin, evidence, evidence_pin, review, review_pin)
        for task in tasks:
            observation = evidence_rows.get(task['task_id'])
            _slot_rows(task, observation)
            if observation is not None:
                for original, declared in zip(task['criteria'], observation['criteria']):
                    _criterion(original, declared)
            decision = review_rows.get(task['task_id'])
            if decision is not None and decision['review_date'] is not None:
                require(decision['review_date'] <= row['declared_date'],
                        'Declared review date is after its retained snapshot date')
        normalized.append({
            'snapshot_number': number, 'declared_date': row['declared_date'],
            'snapshot_id': row['snapshot_id'],
            'evidence_sha256': evidence_pin, 'acceptance_sha256': review_pin,
            'evidence': evidence_rows, 'acceptance': review_rows,
        })
    return tasks, normalized


def _counts(categories, rows):
    result = dict.fromkeys(categories, 0)
    require(all(row['change'] in result for row in rows), 'Unknown retained transition category')
    result.update(Counter(row['change'] for row in rows))
    return result


def _task_history(task, snapshots):
    key = task['task_id']
    slots = task['required_artifacts']
    criteria = task['criteria']
    seen = {row['artifact_id']: {} for row in slots}
    rows, transitions = [], []
    previous_observation = previous_decision = None
    previous_slots = [None] * len(slots)
    previous_criteria = [None] * len(criteria)
    for snapshot in snapshots:
        number = snapshot['snapshot_number']
        observation = snapshot['evidence'].get(key)
        decision = snapshot['acceptance'].get(key)
        current_slots = _slot_rows(task, observation)
        current_criteria = [None] * len(criteria) if observation is None else [
            _criterion(original, declared) for original, declared in zip(criteria, observation['criteria'])]
        evidence_ref, acceptance_ref = _evidence_ref(observation), _acceptance_ref(decision)
        rows.append({
            'snapshot_number': number,
            'evidence': evidence_ref, 'acceptance': acceptance_ref,
        })
        if number > 1:
            artifact_rows = []
            for slot, before, after in zip(slots, previous_slots, current_slots):
                result = delta.compare(before, after, seen[slot['artifact_id']])
                artifact_rows.append({'artifact_id': slot['artifact_id'], 'kind': slot['kind'], **result})
            criterion_rows = []
            for criterion, before, after in zip(criteria, previous_criteria, current_criteria):
                criterion_rows.append({
                    **{field: criterion[field] for field in planning.CRITERION_KEYS},
                    'before': before, 'after': after, 'change': _criterion_change(before, after),
                    'measurement_truth_verified': False,
                })
            transitions.append({
                'before_snapshot_number': number - 1, 'after_snapshot_number': number,
                'evidence_change': _evidence_change(previous_observation, evidence_ref),
                'acceptance_change': _acceptance_change(previous_decision, acceptance_ref),
                'before_evidence': previous_observation, 'after_evidence': evidence_ref,
                'before_acceptance': previous_decision, 'after_acceptance': acceptance_ref,
                'artifact_change_counts': delta.counts(artifact_rows),
                'criterion_change_counts': _counts(CRITERION_CHANGES, criterion_rows),
                'artifact_changes': artifact_rows, 'criterion_changes': criterion_rows,
                'acceptance_transfer_authorized': False,
            })
        for slot, current in zip(slots, current_slots):
            delta.observe(seen[slot['artifact_id']], current)
        previous_observation, previous_decision = evidence_ref, acceptance_ref
        previous_slots, previous_criteria = current_slots, current_criteria
    return {
        'task_id': key, 'task_sha256': task['task_sha256'],
        'original_proposal_numbers': list(task['proposal_numbers']),
        'required_artifact_count': len(slots), 'criterion_count': len(criteria),
        'snapshots': rows, 'transitions': transitions,
        'retained_slot_digest_count': sum(len(values) for values in seen.values()),
        'retained_slot_digest_bytes': sum(sum(values.values()) for values in seen.values()),
        'execution_authorized': False,
    }


def project(plan, plan_pin, snapshots):
    """Project exact declared transitions over the complete frozen task scope."""
    tasks, normalized = _normalized(plan, plan_pin, snapshots)
    headers = [{key: row[key] for key in ('snapshot_number', 'snapshot_id', 'declared_date',
                                         'evidence_sha256', 'acceptance_sha256')}
               for row in normalized]
    histories = [_task_history(task, normalized) for task in tasks]
    transitions = []
    for index in range(len(headers) - 1):
        evidence_counts = dict.fromkeys(EVIDENCE_CHANGES, 0)
        review_counts = dict.fromkeys(ACCEPTANCE_CHANGES, 0)
        artifact_counts = dict.fromkeys(delta.ARTIFACT_CHANGES, 0)
        criterion_counts = dict.fromkeys(CRITERION_CHANGES, 0)
        for task in histories:
            row = task['transitions'][index]
            evidence_counts[row['evidence_change']] += 1
            review_counts[row['acceptance_change']] += 1
            for key, count in row['artifact_change_counts'].items():
                artifact_counts[key] += count
            for key, count in row['criterion_change_counts'].items():
                criterion_counts[key] += count
        require(sum(evidence_counts.values()) == sum(review_counts.values()) == len(tasks)
                and sum(artifact_counts.values()) == sum(len(task['required_artifacts']) for task in tasks)
                and sum(criterion_counts.values()) == sum(len(task['criteria']) for task in tasks),
                'Retained adjacent transition population does not reconcile')
        transitions.append({
            'before_snapshot_number': index + 1, 'after_snapshot_number': index + 2,
            'evidence_change_counts': evidence_counts, 'acceptance_change_counts': review_counts,
            'artifact_change_counts': artifact_counts, 'criterion_change_counts': criterion_counts,
        })
    result = {
        'format': FORMAT, 'investigation_plan_sha256': plan_pin,
        'snapshot_count': len(headers), 'transition_count': len(transitions),
        'task_count': len(tasks), 'snapshots': headers, 'transitions': transitions,
        'task_histories': histories,
        'retained_slot_digest_count': sum(row['retained_slot_digest_count'] for row in histories),
        'retained_slot_digest_bytes': sum(row['retained_slot_digest_bytes'] for row in histories),
        'chronology_independently_verified': False, 'historical_completeness_verified': False,
        'actual_task_execution_verified': False, 'measurement_truth_verified': False,
        'artifact_authenticity_verified': False, 'reviewer_identity_verified': False,
        'production_deployment_approved': False, 'acceptance_transfer_authorized': False,
        'external_distribution_authorized': False, 'execution_authorized': False,
        'resolved_original_action_count': 0,
        'interpretation': ('Explicitly ordered retained local investigation declarations for one '
                           'frozen plan. Counts describe task/slot/criterion observations, not distinct '
                           'real-world attempts. Slot digest byte totals may count the same bytes across '
                           'different slots; no storage or token savings claim. No acceptance transfers '
                           'between different evidence, and no actual outcome or chronology is inferred.'),
    }
    result[PIN] = digest(result)
    return result
