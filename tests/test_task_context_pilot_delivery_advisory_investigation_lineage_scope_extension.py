"""A new plan version preserves earlier custody and starts unobserved."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_lineage_scope as scope
from evals import task_context_pilot_delivery_advisory_investigation_lineage_scope_extension as extension
from test_task_context_pilot_delivery_advisory_investigation_lineage_scope import PRIVATE, original, pair, stage


def material():
    old = original()
    plan = extension.plan_entry(PRIVATE + 'new-spec', '1' * 64, PRIVATE + 'new-plan', '2' * 64)
    amendment = extension.amendment_entry(PRIVATE + 'new-declaration', '3' * 64, PRIVATE + 'new-amendment', '4' * 64)
    return old, old[scope.PIN], plan, amendment, pair('new-lineage'), pair('new-progress')


def test_exact_extension_appends_one_plan_and_amendment():
    args = material()
    old, _, plan, amendment, lineage, progress = args
    result = extension.extend(*args)
    assert result['source_arguments'] == [*old['source_arguments'], '--lineage-plan',
        *(plan[key] for key in extension.PLAN_FIELDS), '--lineage-amendment',
        *(amendment[key] for key in extension.AMENDMENT_FIELDS)]
    assert result['stages'][:-1] == old['stages']
    assert result['stages'][-1] == {'investigation_plan_sha256': plan['report_sha256'],
                                    'evidence': None, 'acceptance': None}
    assert result['lineage_report'] == lineage and result['progress_report'] == progress
    receipt = extension.receipt(*args, result, result[scope.PIN])
    assert receipt['previous_version_count'] == 2 and receipt['current_version_count'] == 3
    assert receipt['earlier_stage_sources_preserved']
    assert receipt['new_version_evidence_sha256'] is None
    assert receipt['new_version_acceptance_sha256'] is None
    assert not receipt['prior_acceptance_carried_forward'] and not receipt['execution_authorized']


@pytest.mark.parametrize('which', ['old_pin', 'duplicate_plan', 'same_lineage', 'same_progress',
                                  'relative_path', 'duplicate_new_path', 'alias_old_progress', 'alias_old_stage',
                                  'bad_amendment_pin', 'extra_field', 'too_many_versions'])
def test_invalid_extension_refused(which):
    args = list(material())
    old, _, plan, amendment, lineage, progress = args
    if which == 'old_pin': args[1] = '0' * 64
    elif which == 'duplicate_plan': plan['report_sha256'] = old['stages'][0]['investigation_plan_sha256']
    elif which == 'same_lineage': lineage['sha256'] = old['lineage_report']['sha256']
    elif which == 'same_progress': progress['sha256'] = old['progress_report']['sha256']
    elif which == 'relative_path': plan['specification'] = 'relative'
    elif which == 'duplicate_new_path': amendment['declaration'] = plan['specification']
    elif which == 'alias_old_progress': progress['path'] = old['progress_report']['path']
    elif which == 'alias_old_stage': plan['report'] = old['stages'][0]['evidence']['report']
    elif which == 'bad_amendment_pin': amendment['report_sha256'] = 'bad'
    elif which == 'extra_field': plan['execute'] = True
    else:
        old = scope.create(old['source_kind'], old['source_arguments'], old['lineage_report'], old['progress_report'],
                           [stage(n) for n in range(scope.MAX_VERSIONS)])
        args[0], args[1] = old, old[scope.PIN]
    with pytest.raises(ValueError):
        extension.extend(*args)


@pytest.mark.parametrize('which', ['source_arguments', 'old_stage', 'new_stage_evidence', 'new_plan', 'new_lineage', 'new_progress'])
def test_adoption_cannot_silently_change_exact_extension(which):
    args = material()
    adopted = extension.extend(*args)
    if which == 'source_arguments': adopted['source_arguments'].append('other')
    elif which == 'old_stage': adopted['stages'][0]['acceptance'] = None
    elif which == 'new_stage_evidence': adopted['stages'][-1]['evidence'] = deepcopy(adopted['stages'][0]['evidence'])
    elif which == 'new_plan': adopted['stages'][-1]['investigation_plan_sha256'] = '8' * 64
    elif which == 'new_lineage': adopted['lineage_report'] = pair('other-lineage')
    else: adopted['progress_report'] = pair('other-progress')
    adopted[scope.PIN] = scope.digest({key: value for key, value in adopted.items() if key != scope.PIN})
    with pytest.raises(ValueError):
        extension.receipt(*args, adopted, adopted[scope.PIN])


def test_exact_determinism_and_no_mutation():
    args = material()
    saved = deepcopy(args)
    first = extension.extend(*args)
    assert first == extension.extend(*args)
    first['stages'][0]['evidence'].clear()
    assert args == saved
