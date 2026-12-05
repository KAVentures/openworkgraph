"""Reconcile prospective pilot source targets with existing retained project checks.

Historical source operations, reviewed model outputs and actual business success
are different things. No provider call, source write, inference or deployment.
The customer must arrange isolated source targets for each planned attempt.
"""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
import re

from shared import project_source_cohort as cohort

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_gate as gate
from . import task_context_pilot_workspace as ws

SPEC = 'openworkgraph.task-context-source-cohort-spec.v1'
PLAN = 'openworkgraph.task-context-source-cohort-plan.v1'
REPORT = 'openworkgraph.task-context-source-cohort-report.v1'
DECLARATION = 'openworkgraph.task-context-source-documents.v1'
CASE_SCOPES = ('source_operation_required', 'read_only_information_task',
               'no_supported_source_operation')
OPERATIONS = ('github_pr_merged', 'stripe_invoice_paid',
              'stripe_refund_processor_succeeded', 'jira_issue_resolved')
TARGET_FIELDS = ('slot_id', 'idea_id', 'project_id', 'idea_revision',
                 'terminal_activity_id', 'expected_operation', 'resource_ref')
STATUSES = ('not_applicable', 'missing_document', 'historical_operation_not_established',
            'historical_operation_reported_verified', 'local_reference_needs_review')
TERMINAL = re.compile(r'[A-Za-z][A-Za-z0-9_-]{0,63}\Z')
MAX_DOCUMENTS = 3000
MAX_DOCUMENT_TOTAL = 32 * 1024 * 1024
require = ab.require


def _identifier(value):
    return isinstance(value, str) and bool(ab.ID.fullmatch(value))


def _project_basis(options, idea, project, revision):
    value = options(idea, project)
    require(isinstance(value, dict) and value.get('source_read_performed') is False
            and value.get('execution_authorized') is False,
            'Expected read-only local project expectation options')
    pin, reference, expectations = cohort.basis(value, revision)
    require(isinstance(reference, dict)
            and all(isinstance(a, str) and TERMINAL.fullmatch(a) and b in OPERATIONS
                    for a, b in expectations),
            'Invalid project expectation basis')
    return {'idea_id': idea, 'project_id': project, 'idea_revision': revision,
            'spec_sha256': pin, 'process_reference': reference,
            'expectations': [{'terminal_activity_id': a, 'expected_operation': b}
                             for a, b in expectations]}


def _plan_population(plan, spec):
    gate.exact(spec, ('format', 'case_scope', 'targets'), 'source cohort specification')
    require(spec['format'] == SPEC, 'Invalid source cohort format')
    holdout = [c['case_id'] for c in plan['cases'] if c['fold'] == 'holdout']
    scope = spec['case_scope']
    require(isinstance(scope, list) and len(scope) == len(holdout),
            'Declare applicability for every holdout case')
    by_case = {}
    for row in scope:
        gate.exact(row, ('case_id', 'basis'), 'case source applicability')
        cid = row['case_id']
        require(cid in holdout and cid not in by_case and row['basis'] in CASE_SCOPES,
                'Invalid or duplicate holdout case scope')
        by_case[cid] = row['basis']
    required = {cid for cid, basis in by_case.items() if basis == 'source_operation_required'}
    require(bool(required), 'Use the original output review for a cohort with no source-operation tasks')
    slots = [s for s in plan['slots'] if s['case_id'] in holdout]
    selected = {s['slot_id'] for s in slots if s['case_id'] in required}
    targets = spec['targets']
    require(isinstance(targets, list) and len(targets) == len(selected),
            'Every applicable planned arm and replicate requires one declared source target')
    by_slot, seen_resources, revisions = {}, set(), {}
    for row in targets:
        gate.exact(row, TARGET_FIELDS, 'source target')
        sid = row['slot_id']
        require(isinstance(sid, str) and sid in selected and sid not in by_slot,
                'Unknown or duplicate applicable slot')
        require(_identifier(row['idea_id']) and _identifier(row['project_id'])
                and gate.integer(row['idea_revision'], 1, 2**63 - 1)
                and isinstance(row['terminal_activity_id'], str)
                and TERMINAL.fullmatch(row['terminal_activity_id'])
                and row['expected_operation'] in OPERATIONS
                and isinstance(row['resource_ref'], str)
                and cohort.RESOURCE.fullmatch(row['resource_ref']),
                'Invalid project, operation, or opaque source target')
        # A controlled matched experiment must not claim several attempts
        # independently verified by the same underlying source record.
        require(row['resource_ref'] not in seen_resources,
                'Source record reused across planned slots; isolate attempt targets')
        seen_resources.add(row['resource_ref'])
        group = (row['idea_id'], row['project_id'])
        revision = revisions.setdefault(group, row['idea_revision'])
        require(revision == row['idea_revision'], 'Project revision inconsistent across planned targets')
        by_slot[sid] = dict(row)
    require(set(by_slot) == selected, 'Source targets do not cover the planned population')
    return ([{'case_id': cid, 'basis': by_case[cid]} for cid in holdout],
            [by_slot[s['slot_id']] for s in slots if s['slot_id'] in by_slot], revisions)


def _project_bases(targets, revisions, options):
    bases = {group: _project_basis(options, *group, revision)
             for group, revision in sorted(revisions.items())}
    for row in targets:
        basis = bases[row['idea_id'], row['project_id']]
        require({'terminal_activity_id': row['terminal_activity_id'],
                 'expected_operation': row['expected_operation']} in basis['expectations'],
                'Source target is not a confirmed terminal project expectation')
    return bases


def freeze(root, workspace_pin, spec, *, options, confirmed=False):
    """Freeze explicit case applicability and one unique retained record per slot."""
    require(confirmed is True, 'Explicit source target and cohort inspection required')
    manifest, artifacts, _ = ws.open_workspace(root, workspace_pin)
    plan = artifacts['plan']
    scope, targets, revisions = _plan_population(plan, spec)
    bases = _project_bases(targets, revisions, options)
    require(ws.open_workspace(root, workspace_pin)[0] == manifest,
            'Workspace changed during source cohort freeze')
    require(_project_bases(targets, revisions, options) == bases,
            'Local project expectations changed during source cohort freeze')
    normalized = {'format': SPEC, 'case_scope': scope, 'targets': targets}
    body = {
        'format': PLAN, 'workspace_sha256': workspace_pin, 'plan_sha256': manifest['plan_sha256'],
        'specification': normalized, 'projects': list(bases.values()),
        'applicable_slot_count': len(targets),
        'holdout_slot_count': sum(s['case_id'] in {r['case_id'] for r in scope}
                                  for s in plan['slots']),
        'prospective_registration_verified': False,
        'source_target_association_verified': False, 'source_read_performed': False,
        'business_outcomes_verified': False, 'execution_authorized': False,
    }
    result = {**body, 'source_plan_sha256': ab.digest(body)}
    ws.json_bytes(result)
    return result


def verify_plan(root, workspace_pin, frozen, source_pin, *, options):
    require(isinstance(frozen, dict) and ab.pin(source_pin)
            and frozen.get('source_plan_sha256') == source_pin
            and ab.digest({k: v for k, v in frozen.items() if k != 'source_plan_sha256'}) == source_pin,
            'Frozen source plan or independent pin changed')
    expected = freeze(root, workspace_pin, frozen['specification'], options=options, confirmed=True)
    require(ws.same_json(frozen, expected), 'Source cohort no longer reproduces against exact local project basis')
    return expected


def document_template(frozen):
    require(isinstance(frozen, dict) and frozen.get('format') == PLAN,
            'Expected frozen source cohort')
    return {'format': DECLARATION, 'source_plan_sha256': frozen['source_plan_sha256'],
            'assignments': [{'slot_id': r['slot_id'], 'document_sha256': None}
                            for r in frozen['specification']['targets']]}


def _document_inventory(frozen, declarations, root):
    gate.exact(declarations, ('format', 'source_plan_sha256', 'assignments'),
               'source document assignments')
    require(declarations['format'] == DECLARATION
            and declarations['source_plan_sha256'] == frozen['source_plan_sha256'],
            'Document assignments differ from source plan')
    expected = [r['slot_id'] for r in frozen['specification']['targets']]
    rows = declarations['assignments']
    require(isinstance(rows, list) and len(rows) == len(expected) <= MAX_DOCUMENTS,
            'Every applicable slot must have a document or explicit null')
    mapping, selected = {}, set()
    for row in rows:
        gate.exact(row, ('slot_id', 'document_sha256'), 'source document assignment')
        sid, pin = row['slot_id'], row['document_sha256']
        require(isinstance(sid, str) and sid in expected and sid not in mapping,
                'Unknown or duplicate source document assignment')
        require(pin is None or ab.pin(pin) and pin not in selected,
                'Invalid or reused source document digest')
        mapping[sid] = pin
        if pin is not None:
            selected.add(pin)
    root = ws.private_dir(root)
    ws.exact_names(root, [pin + '.json' for pin in selected])
    total, documents = 0, {}
    for pin in sorted(selected):
        raw = collector.load(root / (pin + '.json'), cohort.MAX_DOCUMENT)
        total += len(raw)
        require(total <= MAX_DOCUMENT_TOTAL and collector.sha(raw) == pin,
                'Original source document changed or exceeds byte budget')
        # Refuse duplicate keys and nonfinite values before passing the exact
        # original UTF-8 bytes to the existing retained project checker.
        obj = collector.decode(raw)
        require(isinstance(obj, dict), 'Source document must be an object')
        documents[pin] = raw.decode('utf-8')
    return mapping, documents


def _review_groups(frozen, mapping, documents, *, options, reconcile):
    groups = defaultdict(list)
    for row in frozen['specification']['targets']:
        groups[row['idea_id'], row['project_id'], row['idea_revision']].append(row)
    results, rows = [], {}
    for (idea, project, revision), targets in sorted(groups.items()):
        for start in range(0, len(targets), cohort.MAX_CASES):
            batch = targets[start:start + cohort.MAX_CASES]
            cases = [{'case_id': 'case_' + r['slot_id'],
                      'terminal_activity_id': r['terminal_activity_id'],
                      'expected_operation': r['expected_operation'],
                      'resource_ref': r['resource_ref'],
                      'document_sha256': mapping[r['slot_id']]} for r in batch]
            payload = {'expected_idea_revision': revision, 'cases': cases,
                       'documents': [documents[c['document_sha256']] for c in cases
                                     if c['document_sha256'] is not None]}
            checked = cohort.review(idea, project, payload, options=options, reconcile=reconcile)
            require(checked['spec_sha256'] == next(b['spec_sha256'] for b in frozen['projects']
                                                  if (b['idea_id'], b['project_id']) == (idea, project))
                    and all(checked[k] is False for k in ('source_read_performed', 'execution_authorized',
                                                         'case_association_verified', 'business_outcomes_verified'))
                    and checked['case_count'] == len(batch), 'Unexpected retained source review basis')
            results.append({'idea_id': idea, 'project_id': project,
                            'review_sha256': checked['review_sha256'], 'case_count': len(batch)})
            for row in checked['cases']:
                sid = row['case_id'][len('case_'):]
                require(sid in mapping and sid not in rows
                        and row['document_sha256'] == mapping[sid], 'Source review slot population changed')
                rows[sid] = row
    require(set(rows) == set(mapping), 'Source review did not cover all applicable slots')
    return results, rows


def review(root, workspace_pin, frozen, source_pin, declarations, declarations_pin, documents_dir, *,
           options, reconcile, confirmed=False):
    """Recompute original retained source evidence; never invoke providers."""
    require(confirmed is True, 'Explicit retained local source review confirmation required')
    verify_plan(root, workspace_pin, frozen, source_pin, options=options)
    require(ab.pin(declarations_pin) and ab.digest(declarations) == declarations_pin,
            'Source document assignment digest changed')
    private, docs = Path(root).resolve(), Path(documents_dir).resolve()
    require(private != docs and private not in docs.parents and docs not in private.parents,
            'Source documents must be in a separate private directory')
    mapping, documents = _document_inventory(frozen, declarations, documents_dir)
    batches, checked = _review_groups(frozen, mapping, documents, options=options, reconcile=reconcile)
    manifest, artifacts, _ = ws.open_workspace(root, workspace_pin)
    plan = artifacts['plan']
    scope = {r['case_id']: r['basis'] for r in frozen['specification']['case_scope']}
    attempt_status = ws.status(root, workspace_pin)
    attempts = {r['slot_id']: r['status'] for r in attempt_status['slots']}
    rows = []
    for slot in plan['slots']:
        cid, sid, arm = slot['case_id'], slot['slot_id'], slot['arm']
        if cid not in scope:
            continue
        row = {'slot_id': sid, 'case_id': cid, 'arm': arm, 'replicate': slot['replicate'],
               'source_applicability': scope[cid], 'attempt_disposition': attempts[sid],
               'document_sha256': None, 'historical_operation_reported_verified': None,
               'local_reference_needs_review': None, 'run_attribution_status': None,
               'status': 'not_applicable'}
        if sid in checked:
            evidence = checked[sid]
            row.update(document_sha256=evidence['document_sha256'],
                       historical_operation_reported_verified=evidence['historical_operation_reported_verified'],
                       local_reference_needs_review=evidence['local_reference_needs_review'],
                       run_attribution_status=evidence.get('run_attribution_status'),
                       status='local_reference_needs_review' if evidence['local_reference_needs_review'] is True
                       else evidence['status'])
        rows.append(row)
    by_arm = {}
    for arm in ab.ARMS:
        members = [r for r in rows if r['arm'] == arm]
        counts = dict.fromkeys(STATUSES, 0)
        counts.update(Counter(r['status'] for r in members))
        applicable = len(members) - counts['not_applicable']
        by_arm[arm] = {
            'planned_holdout_slots': len(members), 'applicable_slots': applicable,
            'dispositions': counts,
            'all_applicable_historical_operations_reported_verified_without_reference_warning':
                applicable > 0 and counts['historical_operation_reported_verified'] == applicable,
            'completed_attempts_without_clean_historical_source_evidence': sum(
                r['attempt_disposition'] == 'completed' and r['status'] not in
                ('not_applicable', 'historical_operation_reported_verified') for r in members),
        }
    require(_document_inventory(frozen, declarations, documents_dir) == (mapping, documents),
            'Source documents changed during retained review')
    require(ws.status(root, workspace_pin) == attempt_status,
            'Attempt inventory changed during source review')
    verify_plan(root, workspace_pin, frozen, source_pin, options=options)
    body = {
        'format': REPORT, 'workspace_sha256': workspace_pin, 'plan_sha256': manifest['plan_sha256'],
        'source_plan_sha256': source_pin, 'document_assignments_sha256': declarations_pin,
        'attempt_status_sha256': attempt_status['status_sha256'],
        'external_inventory_sha256': attempt_status['external_inventory_sha256'],
        'review_batches': batches, 'slots': rows, 'by_arm': by_arm,
        'planned_holdout_slots': len(rows), 'applicable_slots': len(checked),
        'source_read_performed': False, 'current_source_state_verified': False,
        'source_target_association_verified': False, 'agent_causality_verified': False,
        'business_outcomes_verified': False, 'quality_or_safety_gate_overridden': False,
        'snapshot_is_atomic_across_stores': False, 'execution_authorized': False,
        'interpretation': 'Historical source checks are separately reported; they do not prove '
                          'that the attempt caused a source operation, achieved the business goal, '
                          'used a matching source snapshot or was authorized. No quality gate is overridden.',
    }
    result = {**body, 'source_review_sha256': ab.digest(body)}
    ws.json_bytes(result)
    return result


def _local_checkers():
    # Use the local installed OWG database and its existing checker. Import
    # lazily so workspace preparation does not require the server stack.
    from server import project_source_checks as checks
    return checks.options, checks.review_export


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('freeze', 'template', 'review'):
        p = sub.add_parser(name)
        p.add_argument('--workspace', type=Path, required=True)
        p.add_argument('--workspace-sha256', required=True)
        p.add_argument('--output', type=Path, required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name == 'freeze':
            p.add_argument('--specification', type=Path, required=True)
        else:
            p.add_argument('--source-plan', type=Path, required=True)
            p.add_argument('--source-plan-sha256', required=True)
        if name == 'review':
            p.add_argument('--assignments', type=Path, required=True)
            p.add_argument('--assignments-sha256', required=True)
            p.add_argument('--documents', type=Path, required=True)
    a = parser.parse_args(argv)
    try:
        private, dest = a.workspace.resolve(), a.output.resolve()
        require(not a.output.exists() and not a.output.is_symlink() and dest != private
                and private not in dest.parents and dest.parent.is_dir(),
                'Use new exclusive output outside the workspace')
        if a.command == 'review':
            documents = a.documents.resolve()
            require(dest != documents and documents not in dest.parents,
                    'Output must not alter the original document inventory')
        options, reconcile = _local_checkers()
        base = (a.workspace, a.workspace_sha256)
        if a.command == 'freeze':
            result = freeze(*base, ws.load_json(a.specification), options=options, confirmed=True)
            pin = result['source_plan_sha256']
        else:
            frozen = ws.load_json(a.source_plan)
            if a.command == 'template':
                verify_plan(*base, frozen, a.source_plan_sha256, options=options)
                result = document_template(frozen)
                pin = ab.digest(result)
            else:
                result = review(*base, frozen, a.source_plan_sha256, ws.load_json(a.assignments),
                                a.assignments_sha256, a.documents, options=options,
                                reconcile=reconcile, confirmed=True)
                pin = result['source_review_sha256']
        collector.save(dest, ws.json_bytes(result))
        print(pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Source cohort refused; inspect exact workspace, project basis, documents and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
