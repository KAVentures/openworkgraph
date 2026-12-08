"""Exact local source drilldown for explicitly retained pilot review items.

This projection provides structured declarations retained in inspected pilot
packages, not underlying source-system truth or original evidence bytes.
Every reference identifies its exact snapshot, report, row and projected
field. Missing original dashboard gap declarations remain distinct from
a favorable criterion or verified remediation.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_customer_pilot_acceptance as acceptance
from . import task_context_pilot_delivery_advisory_customer_pilot_continuity as continuity
from . import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-source-drilldown-spec.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-source-drilldown.v1'
PIN = 'advisory_customer_pilot_source_drilldown_sha256'
MAX_SELECTED = 64
MAX_BYTES = 16 * 1024 * 1024
MAX_SPEC_BYTES = 32 * 1024
MIN_REPORT_BYTES = 4096
SOURCE_KINDS = ('acceptance_occurrence_criterion', 'acceptance_arm_gate',
                'dashboard_arm_gap', 'dashboard_study_gap')
GAP_STATES = ('gap_declared', 'gap_not_declared')
FALSE_FIELDS = ('original_source_system_bytes_read', 'source_truth_verified',
                'authenticated_chronology', 'semantic_correctness_verified',
                'absence_establishes_remediation', 'original_gate_resolved',
                'original_declaration_modified', 'access_authorized',
                'execution_authorized', 'deployment_approved', 'external_distribution_authorized')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _spec(value, expected, spec, spec_pin):
    followup.validate(value, expected)
    matrix.exact(spec, ('format', 'followup_sha256', 'selected_item_ids', 'max_report_bytes'))
    require(spec['format'] == SPEC and spec['followup_sha256'] == expected
            and matrix.pin(spec_pin) and digest(spec) == spec_pin
            and len(canonical(spec)) <= MAX_SPEC_BYTES,
            'Independent exact source drilldown specification required')
    matrix.integer(spec['max_report_bytes'], MIN_REPORT_BYTES, MAX_BYTES)
    ids = spec['selected_item_ids']
    require(isinstance(ids, list) and 1 <= len(ids) <= MAX_SELECTED
            and all(matrix.pin(ident) for ident in ids) and len(ids) == len(set(ids)),
            'Bounded distinct explicit drilldown population required')
    selected = set(ids)
    require(ids == [row['item_id'] for row in value['items'] if row['item_id'] in selected],
            'Drilldown population must retain original follow-up order')
    return spec


def specification(value, expected, selected, maximum=MAX_BYTES):
    result = {'format': SPEC, 'followup_sha256': expected, 'selected_item_ids': list(selected),
              'max_report_bytes': maximum}
    return _spec(value, expected, result, digest(result))


def _reference(snapshot, ordinal, kind, report_pin, row_hash, locator, projected):
    body = {'snapshot_ordinal': ordinal, 'package_sha256': snapshot['package_sha256'],
            'package_inspection_sha256': snapshot['inspection_sha256'],
            'source_kind': kind, 'source_report_sha256': report_pin,
            'source_row_sha256': row_hash, 'locator': deepcopy(locator),
            'declared_projection': deepcopy(projected)}
    return {'source_reference_sha256': digest(body), **body}


def _occurrence(snapshot, rows, ordinal, item):
    subject = item['subject']
    ident, criterion = subject['occurrence_id'], subject['criterion']
    row = rows[ident]
    require(row['case_id'] == subject['case_id'] and row['arm_id'] == subject['arm_id']
            and criterion in acceptance.METRICS, 'Exact original occurrence subject differs')
    value = row['criteria_values'][criterion]
    state = continuity._state(value)
    projected = {'observation': state, 'disposition': continuity._disposition(value, criterion)}
    return _reference(snapshot, ordinal, SOURCE_KINDS[0], snapshot['acceptance_sha256'],
                      digest(row), subject, projected)


def _gate(snapshot, ordinal, item):
    subject = item['subject']
    arm = next(row for row in snapshot['acceptance']['arms'] if row['arm_id'] == subject['arm_id'])
    gate = next(row for row in arm['criteria'] if row['criterion'] == subject['criterion'])
    return _reference(snapshot, ordinal, SOURCE_KINDS[1], snapshot['acceptance_sha256'],
                      digest(gate), subject, gate)


def _gap(snapshot, ordinal, item):
    subject = item['subject']
    arm, code = subject['arm_id'], subject['code']
    dashboard = snapshot['dashboard']
    if item['kind'] == 'arm_review_gap':
        source = next(row for row in dashboard['arms'] if row['arm_id'] == arm)
        roster = source['review_items']
        kind = SOURCE_KINDS[2]
    else:
        require(arm is None, 'Study gap cannot bind an arm')
        roster = dashboard['study_review_items']
        kind = SOURCE_KINDS[3]
    matching = [row for row in roster if row['code'] == code and 'criterion' not in row]
    require(len(matching) <= 1, 'Repeated exact dashboard gap code')
    row = matching[0] if matching else None
    projection = {'state': GAP_STATES[0] if row is not None else GAP_STATES[1],
                  'affected_occurrence_or_source_count': row['affected_occurrence_or_source_count']
                  if row is not None else None,
                  'complete_retained_gap_roster_sha256': digest(roster)}
    # An absent row is bound to the exact full retained roster rather than
    # a fabricated row digest. Absence is not a resolution or verification.
    return _reference(snapshot, ordinal, kind, snapshot['dashboard_sha256'],
                      digest(row) if row is not None else None, subject, projection)


def _check_latest(item, observations):
    kind = item['kind']
    detail = item['detail']
    last = observations[-1]['declared_projection']
    if kind == 'historical_adverse':
        for name in ('adverse', 'unknown', 'favorable'):
            selected = [row['snapshot_ordinal'] for row in observations
                        if row['declared_projection']['disposition'] == name]
            require(selected == detail['original_' + name + '_snapshot_ordinals'],
                    'Original adverse history snapshot population differs')
        require(last['disposition'] == detail['current_disposition']
                and detail['adverse_no_longer_declared_requires_review'] is (last['disposition'] != 'adverse'),
                'Original current adverse disposition differs')
    elif kind in ('current_unknown', 'current_adverse'):
        require(last['disposition'] == detail['current_disposition']
                and last['disposition'] == ('unknown' if kind == 'current_unknown' else 'adverse'),
                'Original current occurrence disposition differs')
    elif kind == 'criterion_gate':
        require(last == detail, 'Original current gate arithmetic differs')
    else:
        require(last['state'] == GAP_STATES[0]
                and last['affected_occurrence_or_source_count'] == detail['affected_occurrence_or_source_count'],
                'Original current retained dashboard gap differs')


def project(snapshots, value, expected, spec, spec_pin):
    _spec(value, expected, spec, spec_pin)
    require(followup.project(snapshots) == value, 'Original retained follow-up inventory differs from snapshots')
    history = continuity.project(snapshots)
    require(history[continuity.PIN] == value['continuity_sha256'], 'Original retained continuity differs')
    prepared = [(snapshot, continuity._validate_snapshot(snapshot)[0])
                for snapshot in snapshots]
    selected = set(spec['selected_item_ids'])
    result_rows = []
    for item in value['items']:
        if item['item_id'] not in selected:
            continue
        observations = []
        for ordinal, (snapshot, rows) in enumerate(prepared, 1):
            if item['kind'] in ('historical_adverse', 'current_adverse', 'current_unknown'):
                record = _occurrence(snapshot, rows, ordinal, item)
            elif item['kind'] == 'criterion_gate':
                record = _gate(snapshot, ordinal, item)
            else:
                record = _gap(snapshot, ordinal, item)
            observations.append(record)
        _check_latest(item, observations)
        states = [row['declared_projection'].get('disposition', row['declared_projection'].get('state'))
                  for row in observations]
        result_rows.append({'item_id': item['item_id'], 'kind': item['kind'], 'priority': item['priority'],
                            'subject': deepcopy(item['subject']), 'original_detail': deepcopy(item['detail']),
                            'original_item_row_sha256': digest(item),
                            'snapshot_observation_count': len(observations),
                            'declared_state_change_count': sum(a != b for a, b in zip(states, states[1:])),
                            'observations': observations, 'original_item_retained': True,
                            'original_gate_resolved': False, 'action_authorized': False})
    counts = Counter(row['kind'] for row in result_rows)
    references = [row['source_reference_sha256'] for item in result_rows for row in item['observations']]
    result = {'format': FORMAT, 'specification_bytes_sha256': spec_pin, 'followup_sha256': expected,
              'continuity_sha256': value['continuity_sha256'], 'frozen_population_sha256': value['frozen_population_sha256'],
              'frozen_occurrence_count': value['frozen_occurrence_count'],
              'frozen_inventory_count': value['item_count'], 'snapshot_count': value['snapshot_count'],
              'selected_item_count': len(result_rows), 'unselected_item_count': value['item_count'] - len(result_rows),
              'selected_item_kind_counts': {key: counts[key] for key in followup.KINDS},
              'source_observation_count': len(references),
              'distinct_source_reference_count': len(set(references)),
              'max_report_bytes': spec['max_report_bytes'], 'items': result_rows,
              'original_gate_state_counts': deepcopy(value['current_gate_state_counts']),
              'historical_adverse_no_longer_declared_count': value['historical_adverse_no_longer_declared_count'],
              'retained_structured_declarations_only': True, 'raw_note_bytes_included': False,
              **dict.fromkeys(FALSE_FIELDS, False)}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= spec['max_report_bytes'],
            'Explicit source drilldown exceeds byte budget; reduce selected items, no silent truncation')
    return result


def validate_report(snapshots, value, expected, spec, spec_pin, report, report_pin):
    require(matrix.pin(report_pin) and report.get(PIN) == report_pin
            and project(snapshots, value, expected, spec, spec_pin) == report,
            'Exact retained source drilldown differs from reproduction')
    return report


def select_from_review(value, expected, intake_value, intake_pin, reviewed, review_pin, question_ids):
    """Select original items only for explicit human evidence-request dispositions.

    The caller must independently reproduce the human review with its reason
    bytes. This helper checks the relationship and maps exact question IDs
    to original items; it does not interpret or execute question text.
    """
    from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_batch_intake as intake
    from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_batch_validate as validator
    from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_question_review as review

    followup.validate(value, expected)
    validator.validate(intake_value, intake_pin)
    require(reviewed.get('format') == review.FORMAT and matrix.pin(review_pin) and reviewed.get(review.PIN) == review_pin
            and digest({key: row for key, row in reviewed.items() if key != review.PIN}) == review_pin
            and all(reviewed.get(key) is False for key in review.FALSE_FIELDS)
            and reviewed['intake_sha256'] == intake_pin
            and reviewed['followup_sha256'] == expected == intake_value['followup_sha256']
            and reviewed['queue_sha256'] == intake_value['queue_sha256']
            and reviewed['batch_sha256'] == intake_value['batch_sha256']
            and reviewed['rounds_sha256'] == intake_value['rounds_sha256'],
            'Exact reproduced human question review and original intake required')
    require(isinstance(question_ids, list) and 1 <= len(question_ids) <= MAX_SELECTED
            and all(matrix.pin(ident) for ident in question_ids)
            and len(question_ids) == len(set(question_ids)), 'Explicit bounded distinct question roster required')
    requested = set(question_ids)
    original_rows = {row['item_id']: row for row in intake_value['items']}
    identities = []
    links = []
    for row in reviewed['items']:
        original = original_rows[row['item_id']]
        original_questions = {q['question_sha256']: q for q in original['questions']}
        for question in row['questions']:
            ident = question['question_sha256']
            if ident not in requested:
                continue
            require(question['declared_state'] == 'request_source_evidence'
                    and ident in original_questions
                    and question['original_question_sha256'] == digest(original_questions[ident])
                    and question['proposal_text_untrusted'] is True
                    and question['action_authorized'] is False,
                    'Only an exact human-disposition evidence request can select an original source item')
            links.append({'question_sha256': ident, 'item_id': row['item_id'],
                          'human_disposition_sha256': digest(question),
                          'original_question_sha256': question['original_question_sha256'],
                          'reason_bytes_sha256': question['reason_bytes_sha256'],
                          'original_gate_resolved': False, 'action_authorized': False})
            identities.append(ident)
    require(identities == question_ids, 'Question roster must retain exact human review order')
    selected = {row['item_id'] for row in links}
    ordered = [row['item_id'] for row in value['items'] if row['item_id'] in selected]
    require(set(ordered) == selected, 'Requested item missing from exact original inventory')
    return ordered, links
