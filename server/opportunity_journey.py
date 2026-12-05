"""Read-only journey over existing local references, never an evidence join store."""
from contextlib import closing
import json

from . import automation_pipeline as pipeline
from . import project_report_links as reports
from .opportunity_projects import MAX_PROJECTS_PER_IDEA
from . import process_discovery_provenance as discovery


def journey(idea_id: str) -> dict:
    # One idea-store snapshot; other local stores are checked afterwards. This is
    # not an atomic snapshot across stores, nor a decision/authorization check.
    with pipeline._LOCK, closing(pipeline._connect()) as conn, conn:
        conn.execute('BEGIN')
        idea = pipeline._public(pipeline._get(conn, idea_id))
        projects = conn.execute('SELECT project_id,idea_revision,created_at,process_reference,spec_sha256,archive_sha256 '
                                'FROM idea_projects WHERE idea_id=? ORDER BY created_at DESC,project_id LIMIT ?',
                                [idea_id, MAX_PROJECTS_PER_IDEA + 1]).fetchall()
        links = conn.execute('SELECT l.project_id,l.deployment_id,l.linked_at FROM project_report_links l '
                             'JOIN idea_projects p ON p.project_id=l.project_id WHERE p.idea_id=? '
                             'ORDER BY l.project_id,l.deployment_id', [idea_id]).fetchall()
        exports = conn.execute('SELECT e.project_id,e.export_id,e.created_at,e.document_sha256 FROM project_source_exports e '
                               'JOIN idea_projects p ON p.project_id=e.project_id WHERE p.idea_id=? '
                               'ORDER BY e.created_at DESC,e.export_id', [idea_id]).fetchall()
    sources, available = reports._sources() if links else ({}, True)
    grouped = {}
    for project, deployment, at in links:
        grouped.setdefault(project, []).append((deployment, at))
    exported = {}
    for project, export_id, at, digest in exports:
        summary = exported.setdefault(project, {'count': 0, 'last_export_at': at,
                                               'last_export_id': export_id, 'last_document_sha256': digest})
        summary['count'] += 1
    items = []
    for project, revision, at, reference, spec, archive in projects[:MAX_PROJECTS_PER_IDEA]:
        linked = []
        for deployment, linked_at in grouped.get(project, []):
            source = sources.get(deployment)
            linked.append({'deployment_id': deployment, 'linked_at': linked_at,
                           'status': reports._status(spec, source, available),
                           'reported_run_count': source['reported_run_count'] if source else None,
                           **reports.run_counts(source)})
        items.append({'project_id': project, 'idea_revision': revision, 'created_at': at,
                      'idea_revision_is_current': revision == idea['revision'],
                      'process_reference': json.loads(reference), 'spec_sha256': spec, 'archive_sha256': archive,
                      'reported_specifications': linked,
                      'source_check_exports': exported.get(project, {'count': 0, 'last_export_at': None,
                                                                    'last_export_id': None, 'last_document_sha256': None})})
    origins, origin_check_available = [], True
    if idea.get('process_reference'):
        ref = idea['process_reference']
        try:
            record = pipeline._catalog().get(ref['workflow_id'], ref['revision'])
            if record['content_sha256'] != ref['content_sha256']:
                raise ValueError('changed reference')
            origins = discovery.origins(record)
        except Exception:
            origin_check_available = False
    stages = journey_stages(idea, items)
    return {'format': 'openworkgraph.opportunity-journey.v1',
            'idea': {key: idea[key] for key in ('idea_id', 'revision', 'state')},
            'stages': stages, 'next_stage': next((s['key'] for s in stages if not s['done']), None),
            'process_status': pipeline._process_status(idea.get('process_reference')),
            'projects': items, 'projects_truncated': len(projects) > MAX_PROJECTS_PER_IDEA,
            'max_projects': MAX_PROJECTS_PER_IDEA, 'snapshot_is_atomic_across_stores': False,
            'dataset_cohort_origin_linked': bool(origins), 'dataset_origins': origins,
            'dataset_origin_check_available': origin_check_available,
            'dataset_derivation_independently_verified': False, 'source_receipt_results_retained': False,
            'source_read_performed': False, 'source_read_scope': 'live_provider_only',
            'local_log_check_mode': 'bounded_fingerprint_or_explicit_unknown', 'artifact_execution_verified': False,
            'reported_run_case_identity_verified': False, 'business_outcomes_verified': False,
            'execution_authorized': False}


def journey_stages(idea: dict, projects: list[dict]) -> list[dict]:
    """Ordered observe -> review -> shadow -> approve -> deploy -> verify checklist (#1663).

    Each stage reports only what local records show. ``done`` never means verified
    business value, and stages are not gates: the reviewer decides what to do next.
    """
    review, shadow = idea.get('proposal_review'), idea.get('shadow_evaluation')
    evidence = bool(review or idea.get('process_reference'))
    reported = [r for p in projects for r in p['reported_specifications']]
    exported = sum(p['source_check_exports']['count'] for p in projects)
    approved = idea['state'] in {'approved', 'implemented'}

    def stage(key, label, done, detail):
        return {'key': key, 'label': label, 'done': bool(done), 'detail': detail}

    return [
        stage('evidence', 'Linked to observed work', evidence,
              'From a reviewed AI proposal' if review else 'From a saved process revision'
              if idea.get('process_reference') else 'Not linked to observed evidence'),
        stage('assessment', 'Ease and impact assessed', idea.get('assessment'),
              'Assessed' if idea.get('assessment') else 'No assessment entered'),
        stage('shadow', 'Shadow evaluation attached', shadow,
              f"{shadow['matching_case_count']} of {shadow['case_count']} cases matched (unverified)" if shadow
              else 'Needs an idea linked to a saved process' if not idea.get('process_reference')
              else 'No shadow evaluation yet'),
        stage('approval', 'Approved by a reviewer', approved,
              'Recorded decision; it does not authorize execution' if approved else f"State: {idea['state']}"),
        stage('project', 'Agent project exported', projects,
              f'{len(projects)} project(s) exported' if projects else 'No agent project exported'),
        stage('deployment', 'Deployment reports linked', reported,
              f'{len(reported)} reported specification(s) linked' if reported else 'No deployment report linked'),
        stage('outcome', 'Source check exported', exported,
              f'{exported} source check export(s); outcomes are not verified here' if exported
              else 'No source check exported'),
    ]
