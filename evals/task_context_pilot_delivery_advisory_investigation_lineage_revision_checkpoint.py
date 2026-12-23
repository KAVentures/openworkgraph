"""Categorical inspection of an interrupted private revision session.

The caller checks the exact original preflight and independently verifies
retained outputs in order. A checkpoint never resumes a session, repairs
files, or authorizes execution. Unknown output names are not disclosed.
"""
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_investigation_lineage_revision_session as session
from . import task_context_pilot_delivery_advisory_investigation_lineage_scope as scope

FORMAT = 'openworkgraph.delivery-advisory-investigation-revision-session-checkpoint.v1'
PIN = 'advisory_investigation_revision_session_checkpoint_sha256'
STAGES = (session.PREFLIGHT_FILE, 'authored', 'revision', 'update', session.SCOPE_FILE, session.RECEIPT_FILE)
STATES = ('verified', 'absent', 'invalid', 'unverified_predecessor')
OUTCOMES = ('complete_receipt_matches_recomputation', 'unexpected_entries_present',
            'invalid_retained_stage', 'noncontiguous_retained_outputs', 'incomplete_verified_prefix', 'empty_session')
require = scope.require
canonical = scope.canonical
digest = scope.digest
exact = scope.exact


def expected_bindings(frozen, frozen_pin):
    session._pinned(frozen, frozen_pin, session.PREFLIGHT_PIN, session.PREFLIGHT)
    require(frozen['layout'] == session._layout(frozen['session_root'])
            and frozen.get('revision_applied') is False
            and frozen.get('predicted_result') is not None,
            'Checkpoint requires an exact predicted session preflight')
    pred = session._prediction(frozen['predicted_result'], frozen['kind'], frozen['previous_evidence_sha256'],
                               frozen['previous_acceptance_sha256'], frozen['previous_lineage_progress_sha256'])
    bindings = (frozen_pin, frozen['authoring_sha256'], pred['revision_sha256'], pred['progress_sha256'],
                pred['adopted_scope_sha256'], None)
    require(all(scope.facts.pin(value) for value in bindings[:-1]), 'Exact expected checkpoint stage bindings required')
    return dict(zip(STAGES, bindings))


def observation(stage, state, pin=None):
    require(stage in STAGES and state in STATES, 'Explicit supported checkpoint stage and state required')
    require((scope.facts.pin(pin) if state == 'verified' else pin is None),
            'Only an independently verified stage may carry a verified binding')
    return {'stage': stage, 'state': state, 'verified_binding_sha256': pin}


def project(frozen, frozen_pin, observations, unexpected_entry_count):
    """Retain the complete stage population and the verified contiguous prefix."""
    bindings = expected_bindings(frozen, frozen_pin)
    scope.facts.integer(unexpected_entry_count, 0, 1000000)
    require(isinstance(observations, list) and len(observations) == len(STAGES),
            'Every fixed session output requires an explicit observation')
    prefix = 0
    stopped = False
    invalid = False
    noncontiguous = False
    absent_seen = False
    for stage, row in zip(STAGES, observations):
        exact(row, ('stage', 'state', 'verified_binding_sha256'))
        state, pin = row['state'], row['verified_binding_sha256']
        require(row == observation(stage, state, pin), 'Original checkpoint stage order or identity differs')
        if state == STATES[0]:
            require(not stopped and (bindings[stage] is None or pin == bindings[stage]),
                    'Verified stage must extend the exact contiguous preflight-bound prefix')
            prefix += 1
        elif state == STATES[1]:
            absent_seen = True
            stopped = True
        elif state == STATES[2]:
            require(not stopped, 'Only the first present unverified stage can be independently invalid')
            stopped = True
            invalid = True
        else:
            require(stopped, 'Present stage cannot be blocked without an earlier gap or invalid stage')
            noncontiguous = noncontiguous or absent_seen
    if unexpected_entry_count:
        outcome = OUTCOMES[1]
    elif invalid:
        outcome = OUTCOMES[2]
    elif noncontiguous:
        outcome = OUTCOMES[3]
    elif prefix == len(STAGES):
        outcome = OUTCOMES[0]
    elif prefix == 0 and all(row['state'] == STATES[1] for row in observations):
        outcome = OUTCOMES[5]
    else:
        outcome = OUTCOMES[4]
    result = {'format': FORMAT, 'session_preflight_sha256': frozen_pin, 'scope_sha256': frozen['scope_sha256'],
              'intent_sha256': frozen['intent_sha256'], 'kind': frozen['kind'], 'outcome': outcome,
              'stage_count': len(STAGES), 'verified_prefix_count': prefix,
              'unexpected_entry_count': unexpected_entry_count, 'first_unverified_stage': STAGES[prefix] if prefix < len(STAGES) else None,
              'stages': deepcopy(observations), 'complete_receipt_matches_recomputation': outcome == OUTCOMES[0],
              'complete_receipt_independently_pinned_by_operator': False,
              'suggested_local_operation': ('verify_with_independently_retained_complete_receipt' if outcome == OUTCOMES[0]
                                            else 'preserve_partial_directory_and_use_new_preflight_for_retry'),
              'automatically_resumed': False, 'files_changed': False, 'execution_authorized': False,
              'external_distribution_authorized': False, 'resolved_original_action_count': 0}
    result[PIN] = digest(result)
    return result
