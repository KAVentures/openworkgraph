"""Bounded reusable source scope preserves exact version custody."""
from copy import deepcopy
import os

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_lineage_scope as scope

# These paths are never opened, but must be absolute under the rules of the system running the test.
PRIVATE = 'C:\\private\\' if os.name == 'nt' else '/private/'


def pair(name):
    return scope.pair(PRIVATE + name, scope.digest(name))


def evidence(label):
    return {key: item for name in ('declaration', 'artifact_index', 'report')
            for key, item in ((name, pair(label + '-' + name)['path']),
                              (name + '_sha256', pair(label + '-' + name)['sha256']))}


def review(label):
    return {key: item for name in ('declaration', 'report')
            for key, item in ((name, pair(label + '-' + name)['path']),
                              (name + '_sha256', pair(label + '-' + name)['sha256']))}


def stage(number, observed=None, accepted=None):
    return {'investigation_plan_sha256': scope.digest(number), 'evidence': observed, 'acceptance': accepted}


def original():
    return scope.create('mixed', ['--descriptor', PRIVATE + 'descriptor', '--confirm-local'],
                        pair('lineage'), pair('progress'),
                        [stage(1, evidence('first'), review('first-review')), stage(2)])


def sign(value):
    value[scope.PIN] = scope.digest({key: item for key, item in value.items() if key != scope.PIN})
    return value


def test_scope_exact_pin_and_full_explicit_stage_roster():
    value = original()
    result = scope.source(value, value[scope.PIN])
    assert result == value
    assert result['stages'][1]['evidence'] is None
    assert not result['execution_authorized']
    result['source_arguments'].append('other')
    assert value == original()


def test_current_evidence_revision_preserves_earlier_scope():
    value = original()
    stages = [value['stages'][0], stage(2, evidence('second'))]
    result = scope.replace_progress(value, value[scope.PIN], 'evidence_revision', pair('new-progress'), stages)
    assert result['source_arguments'] == value['source_arguments']
    assert result['lineage_report'] == value['lineage_report']
    assert result['stages'][0] == value['stages'][0]
    assert result['stages'][1]['acceptance'] is None
    assert result[scope.PIN] != value[scope.PIN]


def test_acceptance_revision_requires_exact_same_evidence_paths_and_pins():
    value = original()
    stages = [value['stages'][0], stage(2, evidence('second'))]
    previous = scope.replace_progress(value, value[scope.PIN], 'evidence_revision', pair('new-progress'), stages)
    updated = [stages[0], stage(2, evidence('second'), review('second-review'))]
    result = scope.replace_progress(previous, previous[scope.PIN], 'acceptance_revision', pair('reviewed'), updated)
    assert result['stages'][1]['evidence'] == previous['stages'][1]['evidence']
    assert result['stages'][1]['acceptance'] is not None
    with pytest.raises(ValueError):
        scope.replace_progress(previous, previous[scope.PIN], 'acceptance_revision', pair('reviewed'),
                               [stages[0], stage(2, evidence('changed'), review('second-review'))])


@pytest.mark.parametrize('which', ['unknown_kind', 'output_flag', 'help', 'null_argument', 'relative_path',
                                  'bad_pin', 'duplicate_plan', 'missing_stage', 'acceptance_without_evidence',
                                  'duplicate_report', 'duplicate_path', 'authority', 'extra_field', 'wrong_pin'])
def test_invalid_manifest_refused(which):
    value = original()
    if which == 'unknown_kind': value['source_kind'] = 'execute'
    elif which == 'output_flag': value['source_arguments'].append('--output=/private/out')
    elif which == 'help': value['source_arguments'].append('--help')
    elif which == 'null_argument': value['source_arguments'].append('bad\0value')
    elif which == 'relative_path': value['lineage_report']['path'] = 'relative.json'
    elif which == 'bad_pin': value['progress_report']['sha256'] = 'bad'
    elif which == 'duplicate_plan': value['stages'][1]['investigation_plan_sha256'] = value['stages'][0]['investigation_plan_sha256']
    elif which == 'missing_stage': value['stages'].pop()
    elif which == 'acceptance_without_evidence': value['stages'][1]['acceptance'] = review('second')
    elif which == 'duplicate_report': value['stages'][1]['evidence'] = evidence('first')
    elif which == 'duplicate_path':
        value['stages'][1]['evidence'] = evidence('second')
        value['stages'][1]['evidence']['declaration'] = value['stages'][0]['evidence']['declaration']
    elif which == 'authority': value['execution_authorized'] = True
    elif which == 'extra_field': value['command'] = 'execute'
    else:
        with pytest.raises(ValueError): scope.source(value, '0' * 64)
        return
    with pytest.raises(ValueError): scope.source(sign(value), value[scope.PIN])


@pytest.mark.parametrize('which', ['earlier_changed', 'wrong_plan', 'carry_review', 'same_progress', 'same_path', 'no_evidence'])
def test_invalid_current_scope_update_refused(which):
    value = original()
    stages = [deepcopy(value['stages'][0]), stage(2, evidence('second'))]
    report = pair('new-progress')
    if which == 'earlier_changed': stages[0]['acceptance'] = None
    elif which == 'wrong_plan': stages[1]['investigation_plan_sha256'] = scope.digest(3)
    elif which == 'carry_review': stages[1]['acceptance'] = review('second-review')
    elif which == 'same_progress': report['sha256'] = value['progress_report']['sha256']
    elif which == 'same_path': report['path'] = value['progress_report']['path']
    else: stages[1]['evidence'] = None
    with pytest.raises(ValueError):
        scope.replace_progress(value, value[scope.PIN], 'evidence_revision', report, stages)


def test_determinism_and_no_mutation():
    value = original()
    stages = [value['stages'][0], stage(2, evidence('second'))]
    saved = deepcopy((value, stages))
    first = scope.replace_progress(value, value[scope.PIN], 'evidence_revision', pair('new-progress'), stages)
    assert first == scope.replace_progress(value, value[scope.PIN], 'evidence_revision', pair('new-progress'), stages)
    assert (value, stages) == saved
