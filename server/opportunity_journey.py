"""Read-only journey over existing local references, never an evidence join store."""
from contextlib import closing
import json
from datetime import datetime, timezone

from . import automation_pipeline as pipeline
from . import project_report_links as reports
from . import automation_monitoring as monitoring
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
        first_project_at = conn.execute('SELECT MIN(created_at) FROM idea_projects WHERE idea_id=?',
                                        [idea_id]).fetchone()[0]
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
    comparison = baseline_comparison(idea, items)
    if idea.get('superseded_by'):
        evidence_stage = next(s for s in stages if s['key'] == 'evidence')
        evidence_stage['detail'] += '; a newer AI proposal revises this idea'
    if comparison['runs_on_unapproved_spec']:
        # The stage stays done (runs were reported), but its detail must not read as all-clear.
        runs_stage = next(s for s in stages if s['key'] == 'runs')
        runs_stage['detail'] += (f"; {comparison['runs_on_unapproved_spec']} declared a specification "
                                 'other than the one approved')
    return {'format': 'openworkgraph.opportunity-journey.v1',
            'idea': {key: idea[key] for key in ('idea_id', 'revision', 'state')},
            'stages': stages, 'next_stage': next((s['key'] for s in stages if not s['done']), None),
            'process_status': pipeline._process_status(idea.get('process_reference')),
            'baseline_comparison': comparison,
            'timeline': timeline(idea, first_project_at, comparison['automation']['first_reported_run_started_at']),
            'projects': items, 'projects_truncated': len(projects) > MAX_PROJECTS_PER_IDEA,
            'max_projects': MAX_PROJECTS_PER_IDEA, 'snapshot_is_atomic_across_stores': False,
            'dataset_cohort_origin_linked': bool(origins), 'dataset_origins': origins,
            'dataset_origin_check_available': origin_check_available,
            'dataset_derivation_independently_verified': False, 'source_receipt_results_retained': False,
            'source_read_performed': False, 'source_read_scope': 'live_provider_only',
            'local_log_check_mode': 'bounded_fingerprint_or_explicit_unknown', 'artifact_execution_verified': False,
            'reported_run_case_identity_verified': False, 'business_outcomes_verified': False,
            'execution_authorized': False}


def _hours_between(start: str | None, end: str | None) -> float | None:
    try:
        a = datetime.fromisoformat(str(start).replace('Z', '+00:00'))
        b = datetime.fromisoformat(str(end).replace('Z', '+00:00'))
    except (TypeError, ValueError):
        return None
    if a.tzinfo is None:
        a = a.replace(tzinfo=timezone.utc)
    if b.tzinfo is None:
        b = b.replace(tzinfo=timezone.utc)
    return round((b - a).total_seconds() / 3600, 1) if b >= a else None


def timeline(idea: dict, first_project_at: str | None, first_run_at: str | None) -> dict:
    """Elapsed time from the idea to its first approval, project export and reported run (#1663 acceptance).

    Local record times, except the run start, which the automation reported. Elapsed time is not
    implementation effort: people did other work in between, and nothing here measures labor.
    """
    created = idea.get('created_at')
    approved = next((h.get('at') for h in idea.get('history') or [] if h.get('state') == 'approved'), None)
    return {'idea_created_at': created, 'first_approved_at': approved,
            'first_project_exported_at': first_project_at, 'first_reported_run_started_at': first_run_at,
            'hours_to_first_approval': _hours_between(created, approved),
            'hours_to_first_project': _hours_between(created, first_project_at),
            'hours_to_first_reported_run': _hours_between(created, first_run_at),
            'run_start_reported_by_automation': True, 'elapsed_time_is_implementation_effort': False}


def baseline_comparison(idea: dict, projects: list[dict]) -> dict:
    """Human baseline beside the runs reported for this idea's exported projects (#1663, item 16).

    Only linked deployments whose specification matches the project count, and only runs
    whose own report declared that specification. The human side is the observed trace-window
    median from the pinned evidence and the reviewer's entered minutes per case. The two
    sides are different cases and different clocks: this is a side-by-side, not a saving.
    """
    review, assessment = idea.get('proposal_review') or {}, idea.get('assessment') or {}
    observed = review.get('observed_human_baseline')
    human = {'observed_median_minutes_per_run': observed['median_minutes_per_run'] if observed else None,
             'observed_human_run_count': observed['human_run_count'] if observed else None,
             'entered_minutes_per_case': assessment.get('minutes_per_case')}
    counts, durations, matched, per_spec = {}, [], 0, {}
    for project in projects:
        deployments = [r['deployment_id'] for r in project['reported_specifications']
                       if r['status'] == 'matching_reported_specification']
        if deployments:
            per_spec.setdefault(project['spec_sha256'], set()).update(deployments)
    # The spec digest a reviewer approved with (shadow evidence pins it); None when approved without one.
    # Only a standing approval counts: a later reassessment moves the idea back and withdraws it.
    approvals = ([h for h in idea.get('history') or [] if h.get('state') == 'approved']
                 if idea.get('state') in ('approved', 'implemented') else [])
    approved_spec = ((approvals[-1].get('shadow_evaluation_at_approval') or {}).get('spec_sha256')
                     if approvals else None)
    unapproved_runs = 0
    first_run = None
    unavailable = False
    for spec, deployments in sorted(per_spec.items()):
        try:
            summary = monitoring.reported_run_summary(sorted(deployments), spec)
        except Exception:
            unavailable = True
            continue
        matched += summary['run_count']
        if summary.get('first_started_at') and (first_run is None or summary['first_started_at'] < first_run):
            first_run = summary['first_started_at']
        if approved_spec and spec != approved_spec:
            unapproved_runs += summary['run_count']
        for status, n in summary['status_counts'].items():
            counts[status] = counts.get(status, 0) + n
        if summary['median_duration_seconds'] is not None:
            durations.append((summary['finished_with_duration_count'], summary['median_duration_seconds']))
    finished = sum(counts.get(s, 0) for s in ('succeeded', 'failed', 'handed_to_human', 'cancelled'))
    # Medians of separate specifications cannot be merged exactly; report one only when a single one exists.
    median_minutes = round(durations[0][1] / 60, 1) if len(durations) == 1 else None
    automation = {'reported_run_count': matched, 'status_counts': counts,
                  'handed_to_human_share': round(counts.get('handed_to_human', 0) / finished, 3) if finished else None,
                  'succeeded_share': round(counts.get('succeeded', 0) / finished, 3) if finished else None,
                  'median_reported_minutes_per_run': median_minutes,
                  'first_reported_run_started_at': first_run,
                  'median_unavailable_reason': (None if median_minutes is not None or not durations
                                                else 'runs span several specifications; see each deployment')}
    reference = (human['observed_median_minutes_per_run'] if human['observed_median_minutes_per_run'] is not None
                 else human['entered_minutes_per_case'])
    unknowns = []
    if reference is None:
        unknowns.append('no human baseline: no observed human runs and no entered minutes per case')
    if not matched:
        unknowns.append('no reported runs for a matching specification')
    if counts.get('handed_to_human'):
        unknowns.append('runs handed to a human still take human time that is not reported here')
    if unavailable:
        unknowns.append('monitoring store unavailable for some deployments')
    if unapproved_runs:
        unknowns.append(f'{unapproved_runs} reported run(s) declared a specification other than the one approved')
    return {'human': human, 'automation': automation,
            'approved_spec_sha256': approved_spec, 'runs_on_unapproved_spec': unapproved_runs,
            'reported_minus_human_minutes': (round(median_minutes - reference, 1)
                                             if median_minutes is not None and reference is not None else None),
            'human_reference': ('observed' if human['observed_median_minutes_per_run'] is not None else
                                'entered' if human['entered_minutes_per_case'] is not None else None),
            'unknowns': unknowns, 'same_cases_compared': False, 'durations_measured_by_owg': False,
            'savings_claimed': False}


def journey_stages(idea: dict, projects: list[dict]) -> list[dict]:
    """Ordered observe -> review -> shadow -> approve -> deploy -> run -> verify checklist (#1663).

    Each stage reports only what local records show. ``done`` never means verified
    business value, and stages are not gates: the reviewer decides what to do next.
    """
    review, shadow = idea.get('proposal_review'), idea.get('shadow_evaluation')
    # Ideas from the reviewed AI handoff keep that lineage even when no review summary was stored.
    review = review or idea.get('ai_proposal_handoff')
    evidence = bool(review or idea.get('process_reference'))
    reported = [r for p in projects for r in p['reported_specifications']]
    exported = sum(p['source_check_exports']['count'] for p in projects)
    approved = idea['state'] in {'approved', 'implemented'}
    runs = sum(r.get('runs_reporting_specification_count') or 0 for r in reported
               if r.get('status') == 'matching_reported_specification')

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
        stage('runs', 'Runs reported for a matching specification', runs,
              f'{runs} reported run(s); reported by the automation, not verified' if runs
              else 'No runs reported for a linked matching specification'),
        stage('outcome', 'Source check exported', exported,
              f'{exported} source check export(s); outcomes are not verified here' if exported
              else 'No source check exported'),
    ]
