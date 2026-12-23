"""Minimized, version-bound advisory exchange for selected current tasks.

Only closed-vocabulary states, counts and opaque task references leave the
private mapping. A separate envelope exposes the exact packet digest for
copying, not computation by an AI. All returned prose remains untrusted.
"""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import re

from . import task_context_pilot_delivery_advisory_investigation_lineage_scope as scope

WORKLIST = 'openworkgraph.delivery-advisory-investigation-lineage-worklist.v1'
WORKLIST_PIN = 'advisory_investigation_lineage_worklist_sha256'
PACKET = 'openworkgraph.delivery-advisory-investigation-worklist-packet.v1'
ENVELOPE = 'openworkgraph.delivery-advisory-investigation-worklist-envelope.v1'
CUSTODY = 'openworkgraph.delivery-advisory-investigation-worklist-custody.v1'
RETURN = 'openworkgraph.delivery-advisory-investigation-worklist-return.v1'
REPORT = 'openworkgraph.delivery-advisory-investigation-worklist-return-report.v1'
CUSTODY_PIN = 'advisory_investigation_worklist_custody_sha256'
PIN = 'advisory_investigation_worklist_return_sha256'
MAX_SELECTION = 32
MAX_PACKET = 64 * 1024
MAX_RETURN = 64 * 1024
MAX_TEXT = 1000
STATES = ('evidence_report_not_retained', 'declared_criteria_incomplete',
          'acceptance_report_not_retained', 'declared_acceptance_incomplete', 'local_acceptance_declared')
ACTIONS = ('retain_current_local_acceptance', 'inspect_declared_block', 'inspect_predecessor_evidence',
           'declare_current_version_evidence', 'retain_missing_artifacts', 'declare_missing_observations',
           'inspect_unmet_thresholds', 'declare_current_version_acceptance', 'inspect_predecessor_acceptance',
           'inspect_declined_evidence', 'obtain_more_evidence', 'inspect_local_review')
ADVICE = ('inspect_suggested_local_operation', 'request_more_context', 'no_suggestion')
PRIORITIES = ('first', 'later', 'unspecified')
INSTRUCTIONS = ('Review the selected categorical task observations only. They are not a complete work history. '
                'Use the supplied packet_bytes_sha256 verbatim and the opaque task references. '
                'Suggest human review priorities or missing context, not execution, approval or policy decisions. '
                'Do not invent task content, measurements, identities or unobserved evidence. '
                'Return one disposition per selected reference in JSON using the response schema.')
require = scope.require
canonical = scope.canonical
digest = scope.digest
exact = scope.exact
integer = scope.facts.integer
pin = scope.facts.pin


def _pinned(value, expected, field, format_name):
    require(isinstance(value, dict) and pin(expected) and value.get(field) == expected
            and value.get('format') == format_name
            and digest({key: item for key, item in value.items() if key != field}) == expected
            and value.get('execution_authorized') is False
            and value.get('external_distribution_authorized') is False,
            'Independent exact nonauthorizing retained source required')


def _names(value):
    require(isinstance(value, list) and len(value) <= 64
            and all(isinstance(name, str) and 1 <= len(name) <= 128 for name in value)
            and len(set(value)) == len(value), 'Explicit distinct task references required')
    return value


def _source(report, expected):
    _pinned(report, expected, WORKLIST_PIN, WORKLIST)
    require(all(report.get(key) is False for key in ('prior_evidence_carried_forward', 'prior_acceptance_carried_forward',
                'actual_task_execution_verified', 'production_deployment_approved', 'business_outcome_verified')),
            'Worklist cannot establish inherited acceptance or actual execution')
    for key in ('lineage_progress_sha256', 'current_plan_sha256'):
        require(pin(report[key]), 'Original exact plan and progress pins required')
    evidence, review = report['current_evidence_sha256'], report['current_acceptance_sha256']
    require((evidence is None or pin(evidence)) and (review is None or pin(review))
            and (review is None or evidence is not None), 'Original stage presence differs')
    rows = report['tasks']
    count = integer(report['current_planned_task_count'], 0, 64)
    require(isinstance(rows, list) and len(rows) == count, 'Original task population differs')
    names = _names([row['task_id'] for row in rows])
    seen = set()
    actions = dict.fromkeys(ACTIONS, 0)
    for row in rows:
        require(pin(row['task_sha256']) and row['execution_authorized'] is False
                and row['current_version_evidence_sha256'] == evidence
                and row['current_version_acceptance_sha256'] == review
                and row['progress_state'] in STATES and row['suggested_local_operation'] in ACTIONS,
                'Original task scope or categorical state differs')
        deps = _names(row['depends_on'])
        require(set(deps) <= seen, 'Original task dependency order differs')
        for field in ('predecessors_without_current_declared_criteria_met', 'predecessors_without_current_local_acceptance'):
            require(set(_names(row[field])) <= set(deps), 'Original predecessor missingness differs')
        require(type(row['earlier_acceptance_exists_but_current_version_not_accepted']) is bool,
                'Explicit historical acceptance state required')
        required = integer(row['required_artifact_count'], 1, 12)
        retained = row['retained_artifact_count']
        if evidence is None:
            require(retained is None and row['progress_state'] == STATES[0], 'Absent evidence is not zero artifacts')
        else:
            integer(retained, 0, required)
            require(row['progress_state'] != STATES[0], 'Retained evidence state differs')
        require((row['progress_state'] == STATES[-1]) == (row['suggested_local_operation'] == ACTIONS[0])
                and (review is not None or row['progress_state'] not in STATES[-2:]),
                'Original acceptance state differs')
        actions[row['suggested_local_operation']] += 1
        seen.add(row['task_id'])
    require(actions == report['local_operation_counts']
            and report['tasks_without_current_local_acceptance_count'] == len(rows) - actions[ACTIONS[0]],
            'Original worklist denominators differ')
    return {name: row for name, row in zip(names, rows)}


def _challenge(value):
    require(isinstance(value, str) and re.fullmatch(r'[0-9a-f]{32}', value) is not None,
            'Explicit fresh 128-bit hexadecimal exchange challenge required')
    return value


def response_shape():
    return {'format': RETURN, 'packet_bytes_sha256': 'copy from envelope',
            'dispositions': [{'reference': 'selected opaque reference', 'advice': list(ADVICE),
                              'priority': list(PRIORITIES), 'rationale': 'nonempty bounded text',
                              'uncertainty': 'nonempty bounded text'}]}


def prepare(report, expected, selection, challenge, max_bytes=MAX_PACKET):
    index = _source(report, expected)
    _challenge(challenge)
    integer(max_bytes, 2048, MAX_PACKET)
    names = _names(selection)
    require(1 <= len(names) <= MAX_SELECTION and set(names) <= set(index),
            'Select explicit current-version tasks only')
    ordered = [name for name in index if name in set(names)]
    refs = {name: f't{n:03d}' for n, name in enumerate(ordered, 1)}
    observations, mapping = [], []
    for name in ordered:
        row = index[name]
        deps = row['depends_on']
        observations.append({'reference': refs[name], 'progress_state': row['progress_state'],
            'suggested_local_operation': row['suggested_local_operation'],
            'required_artifact_count': row['required_artifact_count'], 'retained_artifact_count': row['retained_artifact_count'],
            'selected_predecessor_references': [refs[dep] for dep in deps if dep in refs],
            'unselected_predecessor_count': sum(dep not in refs for dep in deps),
            'predecessors_without_current_declared_criteria_met_count': len(row['predecessors_without_current_declared_criteria_met']),
            'predecessors_without_current_local_acceptance_count': len(row['predecessors_without_current_local_acceptance']),
            'earlier_acceptance_exists_but_current_version_not_accepted': row['earlier_acceptance_exists_but_current_version_not_accepted']})
        mapping.append({'reference': refs[name], 'task_id': name, 'task_sha256': row['task_sha256'],
                        'original_task_row_sha256': digest(row)})
    packet = {'format': PACKET, 'challenge': challenge, 'instructions': INSTRUCTIONS,
              'selected_task_count': len(ordered), 'total_current_task_count': len(index),
              'observations': observations, 'response_shape': response_shape(),
              'historical_completeness_verified': False, 'execution_authorized': False,
              'external_distribution_authorized': False}
    packet_pin = sha256(canonical(packet)).hexdigest()
    envelope = {'format': ENVELOPE, 'packet_bytes_sha256': packet_pin, 'packet': packet}
    require(len(canonical(envelope)) <= max_bytes, 'Complete selected packet exceeds byte budget; select fewer tasks')
    custody = {'format': CUSTODY, 'worklist_sha256': expected,
               'current_plan_sha256': report['current_plan_sha256'],
               'lineage_progress_sha256': report['lineage_progress_sha256'],
               'current_evidence_sha256': report['current_evidence_sha256'],
               'current_acceptance_sha256': report['current_acceptance_sha256'],
               'packet_bytes_sha256': packet_pin, 'envelope_bytes_sha256': sha256(canonical(envelope)).hexdigest(),
               'challenge': challenge, 'max_bytes': max_bytes, 'mapping': mapping,
               'challenge_uniqueness_verified': False, 'external_distribution_authorized': False,
               'execution_authorized': False}
    custody[CUSTODY_PIN] = digest(custody)
    return envelope, custody


def _text(value):
    require(isinstance(value, str) and 1 <= len(value) <= MAX_TEXT and bool(value.strip())
            and all((ord(c) >= 32 and not 0xD800 <= ord(c) <= 0xDFFF) or c in '\n\t' for c in value),
            'Expected bounded nonempty untrusted advice text')
    return value


def review(report, expected, envelope, custody, custody_pin, response, response_bytes_pin):
    _pinned(custody, custody_pin, CUSTODY_PIN, CUSTODY)
    require(pin(response_bytes_pin), 'Independent original response byte digest required')
    original, mapping = prepare(report, expected, [row['task_id'] for row in custody['mapping']],
                                custody['challenge'], custody['max_bytes'])
    require(canonical(original) == canonical(envelope) and canonical(mapping) == canonical(custody),
            'Retained envelope or private mapping differs from exact current worklist')
    return _reconcile(expected, envelope, custody, custody_pin, response, response_bytes_pin)


def _reconcile(expected, envelope, custody, custody_pin, response, response_bytes_pin):
    """Reconcile a response only after the caller has reproduced exact packet and custody."""
    require(pin(response_bytes_pin), 'Independent original response byte digest required')
    exact(response, ('format', 'packet_bytes_sha256', 'dispositions'))
    require(response['format'] == RETURN and response['packet_bytes_sha256'] == envelope['packet_bytes_sha256']
            and len(canonical(response)) <= MAX_RETURN, 'Response differs from exact packet or byte budget')
    rows = response['dispositions']
    refs = [row['reference'] for row in custody['mapping']]
    require(isinstance(rows, list) and len(rows) == len(refs), 'Every selected task requires one disposition')
    selected = {}
    for row in rows:
        exact(row, ('reference', 'advice', 'priority', 'rationale', 'uncertainty'))
        ref = row['reference']
        require(ref in refs and ref not in selected and row['advice'] in ADVICE and row['priority'] in PRIORITIES
                and (row['advice'] != ADVICE[-1] or row['priority'] == PRIORITIES[-1]),
                'Invalid or duplicate advisory disposition')
        _text(row['rationale'])
        _text(row['uncertainty'])
        selected[ref] = deepcopy(row)
    counts = dict.fromkeys(ADVICE, 0)
    counts.update(Counter(row['advice'] for row in selected.values()))
    result = {'format': REPORT, 'worklist_sha256': expected, 'current_plan_sha256': custody['current_plan_sha256'],
              'lineage_progress_sha256': custody['lineage_progress_sha256'], 'private_custody_sha256': custody_pin,
              'packet_bytes_sha256': envelope['packet_bytes_sha256'], 'response_bytes_sha256': response_bytes_pin,
              'selected_task_count': len(refs), 'disposition_counts': counts,
              'dispositions': [{'original_task': deepcopy(row), 'untrusted_advice': selected[row['reference']]}
                               for row in custody['mapping']],
              'semantic_advice_verified': False, 'provider_identity_verified': False,
              'provider_delivery_verified': False, 'human_review_declared': False,
              'actual_task_execution_verified': False, 'external_distribution_authorized': False,
              'execution_authorized': False, 'resolved_original_action_count': 0}
    result[PIN] = digest(result)
    return result
