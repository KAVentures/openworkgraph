"""Plan bounded human investigations against exact retained mixed proposals.

This is a deterministic private planning contract, not an implementation
agent, policy engine, authorization system, or evidence of actual execution.
Only explicitly investigate-marked proposals may have proposed tasks. The
entire original disposition population remains visible in the plan report.
"""
from collections import Counter
from copy import deepcopy
from datetime import date

from . import task_context_pilot_delivery_advisory_mixed_human_projection as human
from . import task_context_pilot_delivery_advisory_investigation_release_decision as release_decision
from . import task_context_pilot_delivery_advisory_investigation_release_plan_source as release_source

SPEC = 'openworkgraph.delivery-advisory-investigation-plan-spec.v1'
TEMPLATE = 'openworkgraph.delivery-advisory-investigation-plan-template.v1'
FORMAT = 'openworkgraph.delivery-advisory-investigation-plan.v1'
PIN = 'advisory_investigation_plan_sha256'
TEMPLATE_PIN = 'advisory_investigation_template_sha256'
MAX_TASKS = 64
MAX_DEPENDENCIES = 16
MAX_CRITERIA = 12
MAX_ARTIFACTS = 12
MAX_PLAN_BYTES = 256 * 1024
MAX_TEXT = 1000
MAX_METRIC = 10 ** 12
MODES = ('local_read_only_review', 'isolated_synthetic_replay', 'offline_shadow_evaluation')
UNITS = ('count', 'milliseconds', 'bytes', 'basis_points')
OPERATORS = ('at_most', 'at_least', 'equal')
ARTIFACT_KINDS = ('source_evidence', 'test_output', 'review_note', 'metric_observation',
                  'synthetic_fixture', 'shadow_comparison')
BLOCKERS = ('pending_human_declaration', 'more_context_declared', 'declined',
            'investigation_not_planned', 'investigation_planned')
TASK_KEYS = ('task_id', 'proposal_numbers', 'depends_on', 'mode', 'title',
             'objective', 'owner_label', 'independent_reviewer_label', 'due_date',
             'required_artifacts', 'criteria', 'stop_conditions')
CRITERION_KEYS = ('criterion_id', 'metric', 'unit', 'operator', 'threshold', 'artifact_id')
ARTIFACT_KEYS = ('artifact_id', 'kind', 'description')
SPEC_KEYS = ('format', 'human_review_sha256', 'template_sha256', 'tasks')
require = human.require
canonical = human.canonical
digest = human.digest
pin = human.pin
exact = human.exact


def identifier(value, message='Expected explicit bounded local identifier'):
    require(isinstance(value, str) and human.ID.fullmatch(value), message)
    return value


def text(value, limit=MAX_TEXT):
    require(isinstance(value, str) and 1 <= len(value) <= limit and bool(value.strip())
            and all(ord(c) >= 32 or c in '\n\t' for c in value),
            'Expected bounded nonempty human-authored planning text')
    return value


def integer(value, low=0, high=MAX_METRIC):
    require(type(value) is int and low <= value <= high, 'Invalid bounded integer')
    return value


def day(value):
    require(isinstance(value, str) and len(value) == 10, 'Expected explicit ISO calendar date')
    parsed = date.fromisoformat(value)
    require(parsed.isoformat() == value, 'Expected canonical ISO calendar date')
    return value


def _distinct(values, maximum, validator, message, minimum=0):
    require(isinstance(values, list) and minimum <= len(values) <= maximum, message)
    result = [validator(value) for value in values]
    require(len(set(result)) == len(result), message)
    return result


def _source(report, expected):
    if isinstance(report, dict) and report.get('format') == release_decision.FORMAT:
        return release_source.source(report, expected)
    human._check_digest(report, human.PIN, expected)
    require(report['format'] == human.FORMAT
            and all(report.get(key) is False for key in
                    ('reviewer_identity_verified', 'semantic_advice_verified',
                     'historical_completeness_verified', 'external_distribution_authorized',
                     'execution_authorized'))
            and type(report.get('resolved_original_action_count')) is int
            and report['resolved_original_action_count'] == 0,
            'Expected unresolved original human proposal declarations')
    proposals = report['proposals']
    require(isinstance(proposals, list) and 0 <= len(proposals) <= human.MAX_PROPOSALS
            and report['proposal_count'] == len(proposals), 'Original human proposal population differs')
    counts = dict.fromkeys(human.STATES, 0)
    for number, row in enumerate(proposals, 1):
        require(type(row['proposal_number']) is int and row['proposal_number'] == number
                and row['declared_human_disposition'] in counts
                and pin(row['proposal_sha256'])
                and row['original_action_resolved'] is False
                and row['execution_authorized'] is False,
                'Original human proposal identity or disposition differs')
        original = row['original_untrusted_proposal']
        require(digest(original) == row['proposal_sha256']
                and original['untrusted_advice']['proposal_number'] == number
                and row['references'] == original['untrusted_advice']['references']
                and row['references'] == [ref['reference'] for ref in original['original_references']],
                'Original proposal provenance differs')
        counts[row['declared_human_disposition']] += 1
    require(counts == report['disposition_counts'], 'Original human disposition counts differ')
    return proposals


def template(report, expected):
    proposals = _source(report, expected)
    result = {
        'format': TEMPLATE, 'human_review_sha256': expected,
        'proposals': [{
            'proposal_number': row['proposal_number'],
            'proposal_sha256': row['proposal_sha256'],
            'human_declaration_sha256': digest(row),
            'declared_human_disposition': row['declared_human_disposition'],
            'eligible_for_investigation_planning': row['declared_human_disposition'] == 'investigate',
            'references': list(row['references']),
        } for row in proposals],
        'task_limit': MAX_TASKS, 'allowed_modes': list(MODES),
        'execution_authorized': False, 'resolved_original_action_count': 0,
    }
    if report['format'] == release_decision.FORMAT:
        result['release_review_origin'] = release_source.origin(report, expected)
    result[TEMPLATE_PIN] = digest(result)
    return result


def specification(report, expected):
    original = template(report, expected)
    return {'format': SPEC, 'human_review_sha256': expected,
            'template_sha256': original[TEMPLATE_PIN], 'tasks': []}


def artifact(artifact_id, kind, description):
    result = {'artifact_id': artifact_id, 'kind': kind, 'description': description}
    _artifact(result)
    return result


def _artifact(row):
    exact(row, ARTIFACT_KEYS)
    identifier(row['artifact_id'])
    require(row['kind'] in ARTIFACT_KINDS, 'Unsupported proposed artifact kind')
    text(row['description'])
    return row


def criterion(criterion_id, metric, unit, operator, threshold, artifact_id):
    result = {'criterion_id': criterion_id, 'metric': metric, 'unit': unit,
              'operator': operator, 'threshold': threshold, 'artifact_id': artifact_id}
    _criterion(result)
    return result


def _criterion(row):
    exact(row, CRITERION_KEYS)
    identifier(row['criterion_id'])
    identifier(row['metric'])
    identifier(row['artifact_id'])
    require(row['unit'] in UNITS and row['operator'] in OPERATORS,
            'Unsupported proposed metric unit or comparison')
    integer(row['threshold'], high=10000 if row['unit'] == 'basis_points' else MAX_METRIC)
    return row


def task(task_id, proposal_numbers, *, mode, title, objective, owner_label,
         independent_reviewer_label, due_date, required_artifacts, criteria,
         stop_conditions, depends_on=()):
    row = {
        'task_id': task_id, 'proposal_numbers': list(proposal_numbers),
        'depends_on': list(depends_on), 'mode': mode, 'title': title,
        'objective': objective, 'owner_label': owner_label,
        'independent_reviewer_label': independent_reviewer_label, 'due_date': due_date,
        'required_artifacts': deepcopy(list(required_artifacts)),
        'criteria': deepcopy(list(criteria)), 'stop_conditions': list(stop_conditions),
    }
    _task(row)
    return row


def _task(row):
    exact(row, TASK_KEYS)
    task_id = identifier(row['task_id'])
    _distinct(row['proposal_numbers'], human.MAX_PROPOSALS,
              lambda n: integer(n, 1, human.MAX_PROPOSALS),
              'Distinct explicit original proposal ordinals required', minimum=1)
    deps = _distinct(row['depends_on'], MAX_DEPENDENCIES, identifier,
                     'Distinct explicit predecessor tasks required')
    require(task_id not in deps, 'Investigation cannot depend on itself')
    require(row['mode'] in MODES, 'Only local review or isolated offline evaluation may be planned')
    text(row['title'], 120)
    text(row['objective'])
    owner = identifier(row['owner_label'])
    reviewer = identifier(row['independent_reviewer_label'])
    require(owner.casefold() != reviewer.casefold(),
            'Declared owner and independent reviewer labels must differ')
    day(row['due_date'])
    artifacts = row['required_artifacts']
    require(isinstance(artifacts, list) and 1 <= len(artifacts) <= MAX_ARTIFACTS,
            'Explicit bounded evidence artifact requirements required')
    names = [_artifact(value)['artifact_id'] for value in artifacts]
    require(len(set(names)) == len(names), 'Duplicate required evidence artifact ID')
    criteria = row['criteria']
    require(isinstance(criteria, list) and 1 <= len(criteria) <= MAX_CRITERIA,
            'Explicit bounded acceptance criteria required')
    ids = [_criterion(value)['criterion_id'] for value in criteria]
    require(len(set(ids)) == len(ids), 'Duplicate proposed criterion ID')
    require(all(value['artifact_id'] in names for value in criteria),
            'Criterion must reference an explicit required artifact')
    kinds = {value['artifact_id']: value['kind'] for value in artifacts}
    require(all(kinds[value['artifact_id']] in ('metric_observation', 'test_output', 'shadow_comparison')
                for value in criteria), 'Numeric criteria require declared observation or test artifacts')
    _distinct(row['stop_conditions'], 8, text, 'Explicit distinct stop conditions required', minimum=1)
    return row


def _order(tasks):
    """Stable topological order; never infer dependencies from prose."""
    index = {row['task_id']: row for row in tasks}
    require(len(index) == len(tasks)
            and len({name.casefold() for name in index}) == len(tasks),
            'Task IDs must be distinct including case-insensitive aliases')
    for row in tasks:
        require(all(name in index for name in row['depends_on']),
                'Unknown declared investigation predecessor')
    remaining = list(index)
    emitted = set()
    result = []
    while remaining:
        ready = [name for name in remaining if set(index[name]['depends_on']) <= emitted]
        require(bool(ready), 'Investigation dependency cycle')
        for name in ready:
            emitted.add(name)
            remaining.remove(name)
            result.append(name)
    return result


def project(report, expected, value, spec_pin):
    """Verify an exact explicit plan without treating a task as authorization."""
    original = template(report, expected)
    exact(value, SPEC_KEYS)
    require(pin(spec_pin) and digest(value) == spec_pin
            and len(canonical(value)) <= MAX_PLAN_BYTES,
            'Independent exact investigation plan declaration required')
    require(value['format'] == SPEC and value['human_review_sha256'] == expected
            and value['template_sha256'] == original[TEMPLATE_PIN],
            'Investigation plan does not bind original human review')
    tasks = value['tasks']
    require(isinstance(tasks, list) and len(tasks) <= MAX_TASKS,
            'Investigation task population exceeds bounded scope')
    for row in tasks:
        _task(row)
    order = _order(tasks)
    if report['format'] == release_decision.FORMAT:
        release_source.check_due_dates(report['proposals'], tasks)
    eligible = {row['proposal_number']: row for row in original['proposals']
                if row['eligible_for_investigation_planning']}
    proposal_tasks = {row['proposal_number']: [] for row in original['proposals']}
    for row in tasks:
        for number in row['proposal_numbers']:
            require(number in eligible,
                    'Task may reference only an explicitly investigate-marked original proposal')
            proposal_tasks[number].append(row['task_id'])
    task_by_id = {row['task_id']: row for row in tasks}
    for row in tasks:
        require(all(task_by_id[dep]['due_date'] <= row['due_date'] for dep in row['depends_on']),
                'Declared predecessor due date is after dependent due date')
    summaries = []
    counts = dict.fromkeys(BLOCKERS, 0)
    for row in original['proposals']:
        number = row['proposal_number']
        disposition = row['declared_human_disposition']
        ids = proposal_tasks[number]
        state = {'pending': BLOCKERS[0], 'need_more_context': BLOCKERS[1],
                 'decline': BLOCKERS[2]}.get(disposition, BLOCKERS[4] if ids else BLOCKERS[3])
        counts[state] += 1
        summaries.append({**deepcopy(row), 'planning_state': state, 'task_ids': ids})
    result = {
        'format': FORMAT, 'human_review_sha256': expected,
        'template_sha256': original[TEMPLATE_PIN], 'specification_sha256': spec_pin,
        'original_proposal_count': len(summaries), 'proposal_planning_counts': counts,
        'proposal_coverage': summaries, 'task_count': len(tasks),
        'task_mode_counts': dict(Counter(row['mode'] for row in tasks)),
        'declared_topological_task_order': order,
        'tasks': [{
            **deepcopy(row), 'task_sha256': digest(row),
            'original_proposals': [deepcopy(eligible[n]) for n in row['proposal_numbers']],
            'declared_initial_dependency_state': 'awaiting_predecessors' if row['depends_on'] else 'no_predecessors',
            'execution_authorized': False,
        } for row in tasks],
        'all_investigation_proposals_planned': bool(eligible) and counts[BLOCKERS[3]] == 0,
        'reviewer_identity_verified': False, 'owner_identity_verified': False,
        'semantic_advice_verified': False, 'policy_approval_verified': False,
        'historical_completeness_verified': False, 'actual_task_execution_verified': False,
        'external_distribution_authorized': False, 'execution_authorized': False,
        'resolved_original_action_count': 0,
        'interpretation': ('Human-authored proposed offline investigations and declared numeric criteria. '
                           'A complete plan, distinct labels or dependency order is not permission, '
                           'verified identity, actual execution or business outcome.'),
    }
    if 'release_review_origin' in original:
        result['release_review_origin'] = deepcopy(original['release_review_origin'])
    result[PIN] = digest(result)
    return result
