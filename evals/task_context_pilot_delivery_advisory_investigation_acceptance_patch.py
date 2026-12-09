"""Explicit revisions to local acceptance for the same exact evidence report.

No review label authenticates a person. The patch can change or withdraw a
local declaration; it cannot change task identity, evidence identity, or
reviewer labels. The shared acceptance projection recomputes dependency
constraints over the entire resulting declaration, not just edited rows.
"""
from copy import deepcopy
from datetime import date

from . import task_context_pilot_delivery_advisory_investigation_release_decision as decision
from . import task_context_pilot_delivery_advisory_investigation_release_facts as facts

DECLARATION = 'openworkgraph.delivery-advisory-investigation-acceptance-declaration.v1'
PATCH = 'openworkgraph.delivery-advisory-investigation-acceptance-patch.v1'
FORMAT = 'openworkgraph.delivery-advisory-investigation-acceptance-patch-report.v1'
PIN = 'advisory_investigation_acceptance_patch_sha256'
STATES = ('pending', 'accept_declared_evidence', 'request_more_evidence', 'decline_evidence')
MAX_TASKS = 64
MAX_NOTE = 2000
MAX_BYTES = 512 * 1024
require = facts.require
canonical = decision.canonical
digest = decision.digest
exact = decision.exact


def _day(value):
    require(isinstance(value, str) and len(value) == 10 and date.fromisoformat(value).isoformat() == value,
            'Explicit canonical declared review date required')
    return value


def _text(value):
    require(isinstance(value, str) and 1 <= len(value) <= MAX_NOTE and bool(value.strip())
            and all((ord(c) >= 32 and not 0xD800 <= ord(c) <= 0xDFFF) or c in '\n\t' for c in value),
            'Explicit bounded private review text required')
    return value


def _task(row):
    exact(row, ('task_id', 'task_sha256', 'task_evidence_sha256', 'declared_reviewer_label',
                'state', 'review_date', 'note'))
    decision._reviewer(row['task_id'])
    decision._reviewer(row['declared_reviewer_label'])
    require(facts.pin(row['task_sha256']) and facts.pin(row['task_evidence_sha256'])
            and row['state'] in STATES, 'Exact original task and evidence identity required')
    if row['state'] == STATES[0]:
        require(row['review_date'] is None and row['note'] is None,
                'Pending review cannot contain decision metadata')
    else:
        _day(row['review_date'])
        _text(row['note'])
    return row


def _source(plan_pin, evidence_pin, previous, previous_pin):
    exact(previous, ('format', 'investigation_plan_sha256', 'investigation_evidence_sha256', 'tasks'))
    require(all(facts.pin(pin) for pin in (plan_pin, evidence_pin, previous_pin))
            and digest(previous) == previous_pin and len(canonical(previous)) <= MAX_BYTES
            and previous['format'] == DECLARATION and previous['investigation_plan_sha256'] == plan_pin
            and previous['investigation_evidence_sha256'] == evidence_pin,
            'Independent exact original plan and evidence-bound acceptance declaration required')
    rows = previous['tasks']
    require(isinstance(rows, list) and len(rows) <= MAX_TASKS, 'Bounded original acceptance population required')
    names = [_task(row)['task_id'] for row in rows]
    require(len(set(name.casefold() for name in names)) == len(names), 'Duplicate original acceptance task identity')
    return rows


def edit(previous, *, state, review_date=None, note=None, reason):
    _task(previous)
    _text(reason)
    return {'task_id': previous['task_id'], 'task_sha256': previous['task_sha256'],
            'task_evidence_sha256': previous['task_evidence_sha256'],
            'declared_reviewer_label': previous['declared_reviewer_label'],
            'previous_task_acceptance_declaration_sha256': digest(previous),
            'state': state, 'review_date': review_date, 'note': note, 'private_revision_reason': reason}


def patch(plan_pin, evidence_pin, previous, previous_pin, edits, declared_revision_date):
    value = {'format': PATCH, 'investigation_plan_sha256': plan_pin,
             'investigation_evidence_sha256': evidence_pin,
             'previous_acceptance_declaration_sha256': previous_pin,
             'declared_revision_date': declared_revision_date, 'task_edits': deepcopy(list(edits))}
    project(plan_pin, evidence_pin, previous, previous_pin, value, digest(value))
    return value


def _apply(old, row, revision_date):
    exact(row, ('task_id', 'task_sha256', 'task_evidence_sha256', 'declared_reviewer_label',
                'previous_task_acceptance_declaration_sha256', 'state', 'review_date', 'note',
                'private_revision_reason'))
    immutable = ('task_id', 'task_sha256', 'task_evidence_sha256', 'declared_reviewer_label')
    require(all(row[key] == old[key] for key in immutable)
            and row['previous_task_acceptance_declaration_sha256'] == digest(old),
            'Stale or incompatible original acceptance task edit')
    _text(row['private_revision_reason'])
    result = {key: deepcopy(row[key]) for key in (*immutable, 'state', 'review_date', 'note')}
    _task(result)
    require(result != old, 'Review edit must change the original declaration')
    before, after = old['review_date'], result['review_date']
    require((before is None or before <= revision_date) and (after is None or after <= revision_date)
            and (before is None or after is None or before <= after),
            'Declared revision dates cannot move backwards or postdate the revision')
    return result


def project(plan_pin, evidence_pin, previous, previous_pin, value, patch_pin):
    rows = _source(plan_pin, evidence_pin, previous, previous_pin)
    exact(value, ('format', 'investigation_plan_sha256', 'investigation_evidence_sha256',
                  'previous_acceptance_declaration_sha256', 'declared_revision_date', 'task_edits'))
    require(facts.pin(patch_pin) and digest(value) == patch_pin and len(canonical(value)) <= MAX_BYTES
            and value['format'] == PATCH and value['investigation_plan_sha256'] == plan_pin
            and value['investigation_evidence_sha256'] == evidence_pin
            and value['previous_acceptance_declaration_sha256'] == previous_pin,
            'Independent exact original acceptance patch required')
    day = _day(value['declared_revision_date'])
    edits = value['task_edits']
    require(isinstance(edits, list) and 1 <= len(edits) <= len(rows), 'Explicit bounded nonempty review edits required')
    by_id = {row['task_id']: row for row in rows}
    updated = {}
    for row in edits:
        require(isinstance(row, dict) and 'task_id' in row and row['task_id'] in by_id
                and row['task_id'] not in updated, 'Unknown or duplicate acceptance edit identity')
        updated[row['task_id']] = _apply(by_id[row['task_id']], row, day)
    require(all(row['review_date'] is None or row['review_date'] <= day for row in rows),
            'Revision predates an original declared review')
    current = {**deepcopy(previous), 'tasks': [updated.get(row['task_id'], deepcopy(row)) for row in rows]}
    current_pin = digest(current)
    _source(plan_pin, evidence_pin, current, current_pin)
    transitions = []
    for old, new in zip(rows, current['tasks']):
        transitions.append({'task_id': old['task_id'], 'task_sha256': old['task_sha256'],
                            'task_evidence_sha256': old['task_evidence_sha256'],
                            'previous_task_declaration_sha256': digest(old), 'current_task_declaration_sha256': digest(new),
                            'previous_state': old['state'], 'current_state': new['state'],
                            'previous_review_date': old['review_date'], 'current_review_date': new['review_date'],
                            'changed': old != new, 'private_note_changed': old['note'] != new['note'],
                            'earlier_declared_acceptance_withdrawn': old['state'] == STATES[1] and new['state'] != STATES[1]})
    result = {'format': FORMAT, 'investigation_plan_sha256': plan_pin, 'investigation_evidence_sha256': evidence_pin,
              'previous_acceptance_declaration_sha256': previous_pin, 'patch_sha256': patch_pin,
              'current_acceptance_declaration_sha256': current_pin, 'declared_revision_date': day,
              'task_count': len(rows), 'edited_task_count': len(updated),
              'withdrawn_declared_acceptance_count': sum(row['earlier_declared_acceptance_withdrawn'] for row in transitions),
              'tasks': transitions, 'dependency_acceptance_recomputed': False,
              'reviewer_identity_verified': False, 'chronological_order_verified': False,
              'measurement_truth_verified': False, 'execution_authorized': False,
              'external_distribution_authorized': False, 'resolved_original_action_count': 0}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Acceptance patch report exceeds private byte budget')
    return current, result
