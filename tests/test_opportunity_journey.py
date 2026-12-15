"""A connected local journey exposes gaps instead of manufacturing execution evidence."""
import json

import pytest

from server import automation_pipeline as pipeline, automation_monitoring as monitoring
from server import opportunity_journey as journey, project_source_checks as checks
from server import project_report_links as links
from shared.process_catalog import CatalogWrite
from tests.test_opportunity_projects import setup
from tests.test_project_report_links import prepared, deployment, body, report


def dump():
    with pipeline._connect() as conn:
        return '\n'.join(conn.iterdump())


def test_connected_read_is_minimized_read_only_and_does_not_infer_outcomes(prepared, monkeypatch):
    _, _, idea, artifact, spec = prepared
    dep = deployment(spec)
    # An unrelated report and its label must not leak into this idea's journey.
    unrelated = monitoring.import_report(report(name='PRIVATE_UNRELATED_REPORT'))
    links.link(idea['idea_id'], body(idea, artifact, dep))
    with pipeline._connect() as conn, conn:
        for n in range(2):
            conn.execute('INSERT INTO project_source_exports VALUES (?,?,?,?,?)',
                         ['source_export_' + str(n) * 64, artifact['project_id'], idea['revision'],
                          f'2026-01-0{n+1}T00:00:00Z', str(n) * 64])
    def forbidden(*args):
        raise AssertionError('journey must not read a provider')
    monkeypatch.setattr(checks, '_read_receipt', forbidden)
    before = dump()
    result = journey.journey(idea['idea_id'])
    assert dump() == before
    assert result['process_status']['status'] == 'current'
    project = result['projects'][0]
    assert project['archive_sha256'] == artifact['archive_sha256']
    assert project['spec_sha256'] == artifact['spec_sha256']
    assert project['reported_specifications'][0]['status'] == 'matching_reported_specification'
    assert project['reported_specifications'][0]['reported_run_count'] == 1
    assert project['source_check_exports']['count'] == 2
    assert project['source_check_exports']['last_document_sha256'] == '1' * 64
    for key in ('dataset_cohort_origin_linked', 'source_receipt_results_retained', 'source_read_performed',
                'artifact_execution_verified', 'reported_run_case_identity_verified',
                'business_outcomes_verified', 'execution_authorized', 'snapshot_is_atomic_across_stores'):
        assert result[key] is False
    stages = {s['key']: s['done'] for s in result['stages']}
    assert stages == {'evidence': True, 'assessment': bool(pipeline.get(idea['idea_id'])['assessment']),
                      'shadow': False, 'approval': idea['state'] in {'approved', 'implemented'},
                      'project': True, 'deployment': True, 'runs': True, 'outcome': True}
    assert result['next_stage'] == next(k for k, done in stages.items() if not done)
    serialized = json.dumps(result)
    for private in ('PRIVATE_UNRELATED_REPORT', unrelated['deployment']['deployment_id'], 'CLIENT_ASSERTION',
                    'provider_reported_state', 'operation_verified', 'resource_ref'):
        assert private not in serialized


def test_process_and_report_drift_are_rechecked_without_retargeting(prepared, monkeypatch):
    catalog, record, idea, artifact, spec = prepared
    dep = deployment(spec)
    links.link(idea['idea_id'], body(idea, artifact, dep))
    catalog.save(CatalogWrite(workflow_id=record['workflow_id'], title=record['title'],
        expected_revision=record['revision'], process_model=record['process_model'], user_confirmed=True))
    monitoring.delete_deployment(dep)
    result = journey.journey(idea['idea_id'])
    assert result['process_status']['status'] == 'changed'
    assert result['projects'][0]['process_reference'] == idea['process_reference']
    assert result['projects'][0]['reported_specifications'][0]['deployment_id'] == dep
    assert result['projects'][0]['reported_specifications'][0]['status'] == 'unavailable'
    monkeypatch.setattr(links, '_sources', lambda: ({}, False))
    assert journey.journey(idea['idea_id'])['projects'][0]['reported_specifications'][0]['status'] == 'check_failed'
    catalog.store.forget(catalog.owner, record['workflow_id'])
    assert journey.journey(idea['idea_id'])['process_status']['status'] == 'unavailable'


def test_unbound_and_deleted_ideas_never_invent_a_journey(prepared, monkeypatch):
    _, _, idea, _, _ = prepared
    manual = pipeline.create({'title': 'Manual idea'})
    def forbidden():
        raise AssertionError('no links: do not read monitoring')
    monkeypatch.setattr(links, '_sources', forbidden)
    result = journey.journey(manual['idea_id'])
    assert result['projects'] == [] and result['process_status']['status'] == 'unbound_reference'
    pipeline.delete(idea['idea_id'])
    with pytest.raises(pipeline.PipelineError, match='unknown idea'):
        journey.journey(idea['idea_id'])


def test_historical_artifact_is_not_presented_as_current_idea_revision(prepared):
    _, _, idea, artifact, _ = prepared
    pipeline.transition(idea['idea_id'], {'to': 'on_hold', 'expected_revision': idea['revision']})
    result = journey.journey(idea['idea_id'])
    assert result['projects'][0]['project_id'] == artifact['project_id']
    assert result['projects'][0]['idea_revision_is_current'] is False


def test_unrelated_export_history_does_not_expand_the_journey_query_work(prepared, monkeypatch):
    _, _, idea, artifact, _ = prepared
    with pipeline._connect() as conn, conn:
        # Synthetic histories within the caps: 50 projects/idea, 50 exports/project.
        for n in range(400):
            project = 'project_' + f'{n:064x}'
            conn.execute('INSERT INTO idea_projects VALUES (?,?,?,?,?,?,?,?)',
                [project, 'other_idea_' + str(n//50), 1, '2026-01-01', '{}', '0'*64, '0'*64, '0'*64])
            conn.executemany('INSERT INTO project_source_exports VALUES (?,?,?,?,?)',
                [('source_export_' + f'{n*50+k:064x}', project, 1, '2026-01-01', '0'*64) for k in range(50)])
        # Simulate a populated pre-index database; normal connect must upgrade it.
        conn.execute('DROP INDEX IF EXISTS project_source_exports_by_project')
    connect = pipeline._connect
    work = [0]
    def count_work():
        conn = connect()
        def tick():
            work[0] += 100
            return 0
        conn.set_progress_handler(tick, 100)
        return conn
    monkeypatch.setattr(pipeline, '_connect', count_work)
    result = journey.journey(idea['idea_id'])
    assert result['projects'][0]['project_id'] == artifact['project_id']
    assert result['projects'][0]['source_check_exports']['count'] == 0
    # A VM-operation budget, not a machine-speed assertion. An unindexed scan
    # of 20,000 unrelated records exceeds this by orders of magnitude.
    assert work[0] < 2000, work[0]


def test_http_journey_is_dashboard_only_and_not_cached(tmp_path):
    import os, subprocess, sys
    from pathlib import Path
    code = r'''
from fastapi.testclient import TestClient
from server.secure_app import app
from server import local_auth, automation_pipeline as p
idea=p.create({'title':'Journey'})
url='/v1/automation-pipeline/'+idea['idea_id']+'/journey'
with TestClient(app) as c:
 h={'Authorization':'OWG-Session '+local_auth.create_dashboard_session()}
 assert c.get(url).status_code in (401,403)
 assert c.get(url,headers={'Authorization':'Bearer '+local_auth.ensure_api_token()}).status_code in (401,403)
 r=c.get(url,headers=h)
 assert r.status_code==200,r.text
 assert r.headers['cache-control']=='no-store'
 assert r.json()['source_read_performed'] is False
 assert c.get('/v1/automation-pipeline/unknown/journey',headers=h).status_code==404
'''
    env = os.environ.copy()
    env.update(WORKFLOW_OBSERVER_DATA=str(tmp_path/'data'), WORKFLOW_OBSERVER_AUTH_DIR=str(tmp_path/'auth'),
               WORKFLOW_OBSERVER_CONFIG=str(tmp_path/'config.json'))
    r = subprocess.run([sys.executable, '-c', code], cwd=Path(__file__).resolve().parents[1],
                       env=env, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr


def test_stages_for_a_bare_manual_idea_start_at_evidence():
    stages = journey.journey_stages({'state': 'idea', 'assessment': None, 'source': {'kind': 'manual'}}, [])
    assert [s['key'] for s in stages] == ['evidence', 'assessment', 'shadow', 'approval', 'project',
                                          'deployment', 'runs', 'outcome']
    assert not any(s['done'] for s in stages)
    assert stages[2]['detail'] == 'Needs an idea linked to a saved process'


def test_baseline_comparison_sets_reported_runs_beside_the_human_baseline(prepared):
    _, _, idea, artifact, spec = prepared
    empty = journey.journey(idea['idea_id'])['baseline_comparison']
    assert empty['automation']['reported_run_count'] == 0
    assert 'no reported runs for a matching specification' in empty['unknowns']
    dep = deployment(spec)
    more = report(monitoring.spec_digest(spec))
    more['runs'] = [dict(more['runs'][0], run_id=f'run_{n}', status=status,
                         finished_at=f'2024-03-01T10:{minutes:02d}:00Z')
                    for n, (status, minutes) in enumerate([('succeeded', 3), ('handed_to_human', 9), ('failed', 2)])]
    monitoring.import_report(more, dep)
    legacy = report()  # an unhashed run is never counted for this specification
    legacy['runs'][0].update(run_id='unhashed', finished_at='2024-03-01T12:00:00Z')
    monitoring.import_report(legacy, dep)
    current = pipeline.get(idea['idea_id'])
    links.link(idea['idea_id'], body(current, artifact, dep))
    result = journey.journey(idea['idea_id'])['baseline_comparison']
    automation = result['automation']
    assert automation['reported_run_count'] == 4
    assert automation['status_counts']['handed_to_human'] == 1
    assert automation['succeeded_share'] == 0.5 and automation['handed_to_human_share'] == 0.25
    assert automation['median_reported_minutes_per_run'] == 2.5  # 1, 2, 3 and 9 minutes
    assert automation['first_reported_run_started_at'].startswith('2024-03-01')
    timeline = journey.journey(idea['idea_id'])['timeline']
    assert timeline['first_project_exported_at'] and timeline['first_reported_run_started_at'].startswith('2024-03-01')
    assert timeline['hours_to_first_reported_run'] is None  # reported before the idea existed: never a negative time
    entered = (current['assessment'] or {}).get('minutes_per_case')
    assert result['human']['entered_minutes_per_case'] == entered
    if entered is None:
        assert result['reported_minus_human_minutes'] is None and result['human_reference'] is None
    else:
        assert result['human_reference'] == 'entered'
        assert result['reported_minus_human_minutes'] == round(2.5 - entered, 1)
    assert 'runs handed to a human still take human time that is not reported here' in result['unknowns']
    for key in ('same_cases_compared', 'durations_measured_by_owg', 'savings_claimed'):
        assert result[key] is False


def test_baseline_comparison_prefers_the_observed_human_median():
    idea = {'proposal_review': {'observed_human_baseline': {'median_minutes_per_run': 12.0, 'human_run_count': 5}},
            'assessment': {'minutes_per_case': 30}}
    result = journey.baseline_comparison(idea, [])
    assert result['human_reference'] == 'observed'
    assert result['human'] == {'observed_median_minutes_per_run': 12.0, 'observed_human_run_count': 5,
                               'entered_minutes_per_case': 30}


def test_runs_stage_is_next_when_a_linked_report_has_no_matching_runs():
    idea = {'state': 'approved', 'assessment': {'x': 1}, 'process_reference': {'workflow_id': 'w'},
            'shadow_evaluation': {'matching_case_count': 1, 'case_count': 1}}
    linked = {'status': 'matching_reported_specification', 'runs_reporting_specification_count': 0}
    project = {'reported_specifications': [linked], 'source_check_exports': {'count': 0}}
    stages = {s['key']: s for s in journey.journey_stages(idea, [project])}
    assert stages['deployment']['done'] and not stages['runs']['done']
    linked['runs_reporting_specification_count'] = 3
    stages = {s['key']: s for s in journey.journey_stages(idea, [project])}
    assert stages['runs']['done'] and stages['runs']['detail'].startswith('3 reported run(s)')
    linked['status'] = 'specification_mismatch'  # runs for another specification never count
    assert not {s['key']: s for s in journey.journey_stages(idea, [project])}['runs']['done']


def test_baseline_comparison_counts_runs_on_a_spec_other_than_the_approved_one(monkeypatch):
    summary = lambda ids, spec: {'run_count': 2 if spec == 'b' * 64 else 5, 'status_counts': {'succeeded': 1},
                                 'finished_with_duration_count': 0, 'median_duration_seconds': None}
    monkeypatch.setattr(journey.monitoring, 'reported_run_summary', summary)
    linked = [{'deployment_id': 'd1', 'status': 'matching_reported_specification'}]
    projects = [{'spec_sha256': 'a' * 64, 'reported_specifications': linked},
                {'spec_sha256': 'b' * 64, 'reported_specifications': linked}]
    approved = {'state': 'implemented',
                'history': [{'state': 'approved', 'shadow_evaluation_at_approval': {'spec_sha256': 'a' * 64}}]}
    result = journey.baseline_comparison(approved, projects)
    assert result['approved_spec_sha256'] == 'a' * 64 and result['runs_on_unapproved_spec'] == 2
    assert '2 reported run(s) declared a specification other than the one approved' in result['unknowns']
    # Approved without shadow evidence: no pinned spec, so nothing is called unapproved.
    unpinned = journey.baseline_comparison({'state': 'approved', 'history': [{'state': 'approved'}]}, projects)
    assert unpinned['approved_spec_sha256'] is None and unpinned['runs_on_unapproved_spec'] == 0
    # A withdrawn approval (moved back to assessing) pins nothing.
    withdrawn = journey.baseline_comparison(dict(approved, state='assessing'), projects)
    assert withdrawn['approved_spec_sha256'] is None


def test_runs_stage_detail_notes_runs_on_an_unapproved_spec(prepared, monkeypatch):
    _, _, idea, _, _ = prepared
    real = journey.baseline_comparison
    monkeypatch.setattr(journey, 'baseline_comparison',
                        lambda i, p: dict(real(i, p), runs_on_unapproved_spec=2))
    stage = next(s for s in journey.journey(idea['idea_id'])['stages'] if s['key'] == 'runs')
    assert stage['detail'].endswith('; 2 declared a specification other than the one approved')



def test_evidence_stage_notes_a_newer_revision(prepared, monkeypatch):
    _, _, idea, _, _ = prepared
    real = journey.pipeline._public
    monkeypatch.setattr(journey.pipeline, '_public', lambda row: dict(real(row), superseded_by='idea_' + '1' * 16))
    stage = next(s for s in journey.journey(idea['idea_id'])['stages'] if s['key'] == 'evidence')
    assert stage['detail'].endswith('; a newer AI proposal revises this idea')


def test_timeline_reports_elapsed_hours_and_never_effort():
    idea = {'created_at': '2026-11-01T08:00:00Z',
            'history': [{'state': 'idea', 'at': '2026-11-01T08:00:00Z'},
                        {'state': 'approved', 'at': '2026-11-02T08:00:00Z'},
                        {'state': 'approved', 'at': '2026-11-09T08:00:00Z'}]}
    result = journey.timeline(idea, '2026-11-03T20:00:00Z', '2026-11-04T08:00:00')  # a naive run time reads as UTC
    assert (result['hours_to_first_approval'], result['hours_to_first_project'],
            result['hours_to_first_reported_run']) == (24.0, 60.0, 72.0)
    assert result['first_approved_at'] == '2026-11-02T08:00:00Z'
    assert result['elapsed_time_is_implementation_effort'] is False
    empty = journey.timeline({'created_at': '2026-11-01T08:00:00Z', 'history': []}, None, None)
    assert empty['hours_to_first_project'] is None and empty['first_approved_at'] is None
