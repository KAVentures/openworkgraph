"""Reconcile exact revision session receipts and refuse mismatched stage custody."""
from copy import deepcopy
from pathlib import Path

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_lineage_revision_session as session
from evals import task_context_pilot_delivery_advisory_investigation_lineage_revision_author as author
from evals import task_context_pilot_delivery_advisory_investigation_lineage_scope as scope
from test_task_context_pilot_delivery_advisory_investigation_lineage_revision_author import scenario
from test_task_context_pilot_delivery_advisory_investigation_lineage_scope import PRIVATE, evidence, review, stage, pair


def signed(value, field):
    value[field] = session.digest({key: item for key, item in value.items() if key != field})
    return value, value[field]


def fixture(acceptance=False):
    base, intent, material = scenario(acceptance)
    plan_pin = intent['investigation_plan_sha256']
    evidence_pin = intent['investigation_evidence_sha256']
    previous_evidence = evidence('current') if acceptance else None
    if previous_evidence is not None:
        previous_evidence['report_sha256'] = evidence_pin
    original = scope.create('mixed', ['--confirm-local'], pair('lineage'), pair('progress'),
                            [stage(1), {'investigation_plan_sha256': plan_pin,
                                        'evidence': previous_evidence, 'acceptance': None}])
    previous_pin = original[scope.PIN]
    intent['scope_sha256'] = previous_pin
    ip = author.digest(intent)
    _, authored = author.project(previous_pin, base, intent, ip, material)
    frozen = session.preflight(original, previous_pin, intent, ip, authored, authored[author.PIN], PRIVATE + 'session')
    rp = Path(frozen['layout']['revision'])
    updated_evidence, updated_acceptance = (evidence_pin, 'd' * 64) if acceptance else ('c' * 64, None)
    declaration_pin = 'e' * 64
    rev = {'format': session.ACCEPTANCE_FORMAT if acceptance else session.EVIDENCE_FORMAT,
           'investigation_plan_sha256': plan_pin, 'previous_declaration_sha256': intent['previous_declaration_sha256'],
           'patch_bytes_sha256': authored['patch_sha256'], 'edited_task_count': len(intent['task_edits']),
           'current_declaration_bytes_sha256': declaration_pin,
           'execution_authorized': False, 'external_distribution_authorized': False}
    if acceptance:
        rev.update(investigation_evidence_sha256=evidence_pin, previous_retained_acceptance_sha256=None,
                   dependency_acceptance_recomputed=True, current_acceptance_sha256=updated_acceptance)
        last = {'investigation_plan_sha256': plan_pin, 'evidence': previous_evidence,
                'acceptance': {'declaration': str(rp / 'acceptance-declaration.json'), 'declaration_sha256': declaration_pin,
                               'report': str(rp / 'acceptance-report.json'), 'report_sha256': updated_acceptance}}
    else:
        rev.update(previous_evidence_sha256=evidence_pin, replacement_index_bytes_sha256=frozen['authored_file_sha256']['replacement-index.json'],
                   exact_retained_artifact_bytes_verified=True, previous_acceptance_carried_forward=False,
                   current_evidence_sha256=updated_evidence, current_artifact_index_bytes_sha256='f' * 64)
        last = {'investigation_plan_sha256': plan_pin, 'evidence': {
            'declaration': str(rp / 'evidence-declaration.json'), 'declaration_sha256': declaration_pin,
            'artifact_index': str(rp / 'artifact-index.json'), 'artifact_index_sha256': 'f' * 64,
            'report': str(rp / 'evidence-report.json'), 'report_sha256': updated_evidence}, 'acceptance': None}
    rev, rpin = signed(rev, session.ACCEPTANCE_PIN if acceptance else session.EVIDENCE_PIN)
    updated = {'format': session.UPDATE_FORMAT, 'kind': frozen['kind'], 'retained_revision_sha256': rpin,
               'previous_lineage_progress_sha256': frozen['previous_lineage_progress_sha256'],
               'current_lineage_progress_sha256': '9' * 64, 'current_plan_sha256': plan_pin,
               'current_evidence_sha256': updated_evidence, 'current_acceptance_sha256': updated_acceptance,
               'earlier_version_count_unchanged': 1, 'prior_version_acceptance_inherited': False,
               'local_acceptance_lost_count': 0, 'local_acceptance_newly_declared_count': int(acceptance),
               'execution_authorized': False, 'external_distribution_authorized': False}
    updated, upin = signed(updated, session.UPDATE_PIN)
    adopted = scope.replace_progress(original, previous_pin, frozen['kind'],
                                     scope.pair(str(Path(frozen['layout']['update']) / 'progress-report.json'), '9' * 64),
                                     [original['stages'][0], last])
    return [original, previous_pin, intent, ip, authored, authored[author.PIN], frozen, frozen[session.PREFLIGHT_PIN],
            rev, rpin, updated, upin, adopted, adopted[scope.PIN]]


@pytest.mark.parametrize('acceptance', [False, True])
def test_exact_completed_session_preserves_earlier_scope(acceptance):
    values = fixture(acceptance)
    saved = deepcopy(values)
    result = session.complete(*values)
    assert result['earlier_scope_preserved'] and result['local_revision_applied']
    assert result['earlier_version_count_unchanged'] == 1
    assert result['updated_scope_sha256'] == values[-1]
    assert result['current_acceptance_sha256'] == ('d' * 64 if acceptance else None)
    assert not result['execution_authorized'] and not result['actual_task_execution_verified']
    assert values == saved
    assert result == session.complete(*values)


@pytest.mark.parametrize('which', ['intent', 'author', 'frozen', 'root', 'revision_patch', 'revision_base',
                                  'revision_index', 'revision_scope', 'revision_authority', 'update_revision',
                                  'update_evidence', 'update_acceptance', 'update_earlier', 'update_progress',
                                  'gain_on_evidence', 'adopted_path', 'adopted_source', 'adopted_earlier', 'adopted_artifact'])
def test_mismatched_cross_stage_custody_refused(which):
    values = fixture()
    if which == 'intent':
        values[2]['previous_declaration_sha256'] = '8' * 64
        values[3] = session.digest(values[2])
    elif which == 'author':
        values[4]['edited_task_count'] += 1
        values[4], values[5] = signed(values[4], author.PIN)
    elif which in ('frozen', 'root'):
        values[6]['layout']['revision' if which == 'frozen' else 'authored'] = PRIVATE + 'other'
        values[6], values[7] = signed(values[6], session.PREFLIGHT_PIN)
    elif which.startswith('revision_'):
        key = {'revision_patch': 'patch_bytes_sha256', 'revision_base': 'previous_declaration_sha256',
               'revision_index': 'replacement_index_bytes_sha256', 'revision_scope': 'investigation_plan_sha256',
               'revision_authority': 'execution_authorized'}[which]
        values[8][key] = True if which == 'revision_authority' else '8' * 64
        values[8], values[9] = signed(values[8], session.EVIDENCE_PIN)
    elif which.startswith('update_') or which == 'gain_on_evidence':
        key = {'update_revision': 'retained_revision_sha256', 'update_evidence': 'current_evidence_sha256',
               'update_acceptance': 'current_acceptance_sha256', 'update_earlier': 'earlier_version_count_unchanged',
               'update_progress': 'current_lineage_progress_sha256', 'gain_on_evidence': 'local_acceptance_newly_declared_count'}[which]
        values[10][key] = 2 if which in ('update_earlier', 'gain_on_evidence') else '8' * 64
        values[10], values[11] = signed(values[10], session.UPDATE_PIN)
    else:
        if which == 'adopted_path': values[12]['progress_report']['path'] = PRIVATE + 'other'
        elif which == 'adopted_source': values[12]['source_arguments'].append('other')
        elif which == 'adopted_earlier': values[12]['stages'][0]['evidence'] = evidence('different')
        else: values[12]['stages'][-1]['evidence']['artifact_index_sha256'] = '8' * 64
        values[12], values[13] = signed(values[12], scope.PIN)
    with pytest.raises(ValueError):
        session.complete(*values)


@pytest.mark.parametrize('root', [Path(PRIVATE).anchor, 'relative', PRIVATE + '../other', PRIVATE + '/session'])
def test_invalid_session_root_refused(root):
    values = fixture()
    with pytest.raises(ValueError):
        session.preflight(*values[:6], root)


def test_acceptance_revision_requires_exact_evidence():
    values = fixture(True)
    values[8]['investigation_evidence_sha256'] = '8' * 64
    values[8], values[9] = signed(values[8], session.ACCEPTANCE_PIN)
    with pytest.raises(ValueError):
        session.complete(*values)


@pytest.mark.parametrize('acceptance', [False, True])
def test_prediction_binds_complete_retained_session(acceptance):
    values = fixture(acceptance)
    pred = session.prediction(values[9], values[10]['current_lineage_progress_sha256'],
                              values[10]['current_evidence_sha256'], values[10]['current_acceptance_sha256'],
                              values[13], 0, int(acceptance))
    values[6] = session.preflight(*values[:6], PRIVATE + 'session', pred)
    values[7] = values[6][session.PREFLIGHT_PIN]
    result = session.complete(*values)
    assert result['session_preflight_sha256'] == values[7]
    wrong = {**pred, 'adopted_scope_sha256': '8' * 64}
    values[6] = session.preflight(*values[:6], PRIVATE + 'session', wrong)
    values[7] = values[6][session.PREFLIGHT_PIN]
    with pytest.raises(ValueError, match='read-only prediction'):
        session.complete(*values)


@pytest.mark.parametrize('field,value', [('evidence_sha256', 'bad'), ('acceptance_sha256', '8' * 64),
                                         ('local_acceptance_newly_declared_count', 1), ('progress_sha256', 'bad')])
def test_invalid_evidence_prediction_refused(field, value):
    values = fixture()
    pred = session.prediction(values[9], values[10]['current_lineage_progress_sha256'],
                              values[10]['current_evidence_sha256'], None, values[13], 0, 0)
    pred[field] = value
    with pytest.raises(ValueError):
        session.preflight(*values[:6], PRIVATE + 'session', pred)
