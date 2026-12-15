"""Private revision session preflight and cross-stage receipt reconciliation.

This is a deterministic contract for an explicitly requested local revision.
It neither executes business work nor authenticates a reviewer. Filesystem
operators independently reproduce each retained stage before reconciliation.
"""
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_lineage_revision_author as author
from . import task_context_pilot_delivery_advisory_investigation_lineage_scope as scope

PREFLIGHT = 'openworkgraph.delivery-advisory-investigation-revision-session-preflight.v1'
PREFLIGHT_PIN = 'advisory_investigation_revision_session_preflight_sha256'
FORMAT = 'openworkgraph.delivery-advisory-investigation-revision-session.v1'
PIN = 'advisory_investigation_revision_session_sha256'
EVIDENCE_FORMAT = 'openworkgraph.delivery-advisory-investigation-evidence-revision-bundle.v1'
EVIDENCE_PIN = 'advisory_investigation_evidence_revision_sha256'
ACCEPTANCE_FORMAT = 'openworkgraph.delivery-advisory-investigation-acceptance-revision-bundle.v1'
ACCEPTANCE_PIN = 'advisory_investigation_acceptance_revision_sha256'
UPDATE_FORMAT = 'openworkgraph.delivery-advisory-investigation-lineage-stage-update-bundle.v1'
UPDATE_PIN = 'advisory_investigation_lineage_stage_update_bundle_sha256'
DIRECTORIES = ('authored', 'revision', 'update')
PREFLIGHT_FILE = 'preflight.json'
SCOPE_FILE = 'updated-scope.json'
RECEIPT_FILE = 'session-receipt.json'
MAX_BYTES = 512 * 1024
require = scope.require
canonical = scope.canonical
digest = scope.digest
exact = scope.exact


def _pinned(value, expected, field, format_name):
    require(isinstance(value, dict) and scope.facts.pin(expected)
            and value.get(field) == expected and value.get('format') == format_name
            and digest({key: item for key, item in value.items() if key != field}) == expected
            and value.get('execution_authorized') is False
            and value.get('external_distribution_authorized') is False,
            'Independent exact nonauthorizing session stage receipt required')
    return value


def _layout(root):
    path = Path(scope._path(root))
    require(path.parent != path, 'Session directory cannot be the filesystem root')
    return {name: str(path / name) for name in (*DIRECTORIES, PREFLIGHT_FILE, SCOPE_FILE, RECEIPT_FILE)}


def _author_files(receipt, kind):
    expected = ['patch.json', 'replacement-index.json'] if kind == scope.REVISIONS[0] else ['patch.json']
    rows = receipt['files']
    require(isinstance(rows, list) and len(rows) == len(expected), 'Authored file population differs')
    result = {}
    for row, name in zip(rows, expected):
        exact(row, ('name', 'sha256', 'byte_count'))
        require(row['name'] == name and scope.facts.pin(row['sha256']), 'Authored file identity differs')
        scope.facts.integer(row['byte_count'], 1, 2 * 1024 * 1024)
        result[name] = row['sha256']
    require(receipt['patch_sha256'] == result['patch.json'], 'Authored patch byte digest differs')
    return result


def prediction(revision_pin, progress_pin, evidence_pin, acceptance_pin, adopted_pin, lost, gained):
    """Identity of the proposed result of a complete read-only evaluation."""
    require(all(scope.facts.pin(pin) for pin in (revision_pin, progress_pin, evidence_pin, adopted_pin))
            and (acceptance_pin is None or scope.facts.pin(acceptance_pin)),
            'Independent exact predicted revision and report digests required')
    scope.facts.integer(lost, 0, 64)
    scope.facts.integer(gained, 0, 64)
    return {'revision_sha256': revision_pin, 'progress_sha256': progress_pin,
            'evidence_sha256': evidence_pin, 'acceptance_sha256': acceptance_pin,
            'adopted_scope_sha256': adopted_pin, 'local_acceptance_lost_count': lost,
            'local_acceptance_newly_declared_count': gained}


def _prediction(value, kind, evidence_pin, acceptance_pin, progress_pin):
    if value is None:
        return None  # Low-level structural preflight; the session runner requires prediction.
    exact(value, ('revision_sha256', 'progress_sha256', 'evidence_sha256', 'acceptance_sha256',
                  'adopted_scope_sha256', 'local_acceptance_lost_count', 'local_acceptance_newly_declared_count'))
    checked = prediction(*(value[key] for key in ('revision_sha256', 'progress_sha256', 'evidence_sha256',
                         'acceptance_sha256', 'adopted_scope_sha256', 'local_acceptance_lost_count',
                         'local_acceptance_newly_declared_count')))
    require(checked['progress_sha256'] != progress_pin, 'Predicted progress must differ from original')
    if kind == scope.REVISIONS[0]:
        require(checked['evidence_sha256'] != evidence_pin and checked['acceptance_sha256'] is None
                and checked['local_acceptance_newly_declared_count'] == 0,
                'Predicted evidence revision must invalidate earlier acceptance')
    else:
        require(checked['evidence_sha256'] == evidence_pin and checked['acceptance_sha256'] is not None
                and checked['acceptance_sha256'] != acceptance_pin,
                'Predicted acceptance revision must preserve exact original evidence')
    return checked


def preflight(previous, previous_pin, intent, intent_pin, authored, authored_pin, root, predicted=None):
    """Freeze an explicit intent and output layout, without writing or applying it."""
    original = scope.source(previous, previous_pin)
    author.artifact_paths(intent, intent_pin)
    _pinned(authored, authored_pin, author.PIN, author.RECEIPT)
    kind = intent['kind']
    last = original['stages'][-1]
    evidence = last['evidence']
    evidence_pin = evidence['report_sha256'] if evidence is not None else None
    require(intent['scope_sha256'] == previous_pin and intent['investigation_plan_sha256'] == last['investigation_plan_sha256']
            and intent['investigation_evidence_sha256'] == evidence_pin
            and authored['scope_sha256'] == previous_pin and authored['intent_sha256'] == intent_pin
            and authored['kind'] == kind and authored['investigation_plan_sha256'] == last['investigation_plan_sha256']
            and authored['previous_declaration_sha256'] == intent['previous_declaration_sha256']
            and authored['edited_task_count'] == len(intent['task_edits'])
            and authored['replacement_count'] == len(author.artifact_paths(intent, intent_pin))
            and authored.get('revision_applied') is False and authored.get('complete_evidence_verified') is False,
            'Authoring preview does not bind exact current scope and original intent')
    files = _author_files(authored, kind)
    acceptance_pin = last['acceptance']['report_sha256'] if last['acceptance'] is not None else None
    predicted = _prediction(predicted, kind, evidence_pin, acceptance_pin, original['progress_report']['sha256'])
    result = {'format': PREFLIGHT, 'scope_sha256': previous_pin, 'intent_sha256': intent_pin,
              'authoring_sha256': authored_pin, 'kind': kind,
              'current_plan_sha256': last['investigation_plan_sha256'],
              'previous_lineage_progress_sha256': original['progress_report']['sha256'],
              'previous_evidence_sha256': evidence_pin,
              'previous_acceptance_sha256': acceptance_pin,
              'previous_declaration_sha256': intent['previous_declaration_sha256'],
              'authored_file_sha256': files, 'edited_task_count': authored['edited_task_count'],
              'replacement_count': authored['replacement_count'], 'session_root': root,
              'layout': _layout(root), 'predicted_result': predicted, 'revision_applied': False,
              'execution_authorized': False, 'external_distribution_authorized': False}
    result[PREFLIGHT_PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private session preflight exceeds byte budget')
    return result


def _current_report_pin(stage, name):
    row = stage[name]
    return row['report_sha256'] if row is not None else None


def _revision(pre, value, expected):
    is_evidence = pre['kind'] == scope.REVISIONS[0]
    _pinned(value, expected, EVIDENCE_PIN if is_evidence else ACCEPTANCE_PIN,
            EVIDENCE_FORMAT if is_evidence else ACCEPTANCE_FORMAT)
    require(value['investigation_plan_sha256'] == pre['current_plan_sha256']
            and value['previous_declaration_sha256'] == pre['previous_declaration_sha256']
            and value['patch_bytes_sha256'] == pre['authored_file_sha256']['patch.json']
            and value['edited_task_count'] == pre['edited_task_count'],
            'Revision does not bind exact authored patch and prior declaration')
    if is_evidence:
        require(value['previous_evidence_sha256'] == pre['previous_evidence_sha256']
                and value['replacement_index_bytes_sha256'] == pre['authored_file_sha256']['replacement-index.json']
                and value['exact_retained_artifact_bytes_verified'] is True
                and value['previous_acceptance_carried_forward'] is False,
                'Evidence revision does not bind exact original evidence and replacements')
        evidence, acceptance = value['current_evidence_sha256'], None
        require(evidence != pre['previous_evidence_sha256'], 'Evidence revision must change exact evidence digest')
    else:
        require(value['investigation_evidence_sha256'] == pre['previous_evidence_sha256']
                and value['previous_retained_acceptance_sha256'] == pre['previous_acceptance_sha256']
                and value['dependency_acceptance_recomputed'] is True,
                'Acceptance revision does not bind exact unchanged evidence and prior review')
        evidence, acceptance = value['investigation_evidence_sha256'], value['current_acceptance_sha256']
        require(acceptance != pre['previous_acceptance_sha256'] and scope.facts.pin(acceptance),
                'Acceptance revision must change exact review digest')
    require(scope.facts.pin(evidence), 'Exact revised evidence digest required')
    return evidence, acceptance


def complete(previous, previous_pin, intent, intent_pin, authored, authored_pin, frozen, frozen_pin,
             revision, revision_pin, updated, update_pin, adopted, adopted_pin):
    """Reconcile independently verified stages; no claim of execution or approval."""
    original = scope.source(previous, previous_pin)
    require(isinstance(frozen, dict) and isinstance(frozen.get('session_root'), str),
            'Explicit retained session preflight required')
    expected = preflight(original, previous_pin, intent, intent_pin, authored, authored_pin, frozen['session_root'], frozen.get('predicted_result'))
    require(frozen == expected and frozen_pin == expected[PREFLIGHT_PIN], 'Original session preflight differs')
    evidence, acceptance = _revision(frozen, revision, revision_pin)
    _pinned(updated, update_pin, UPDATE_PIN, UPDATE_FORMAT)
    require(updated['kind'] == frozen['kind'] and updated['retained_revision_sha256'] == revision_pin
            and updated['previous_lineage_progress_sha256'] == frozen['previous_lineage_progress_sha256']
            and updated['current_plan_sha256'] == frozen['current_plan_sha256']
            and updated['current_evidence_sha256'] == evidence and updated['current_acceptance_sha256'] == acceptance
            and updated['earlier_version_count_unchanged'] == len(original['stages']) - 1
            and updated['prior_version_acceptance_inherited'] is False,
            'Stage update differs from original revision and exact earlier version population')
    current = scope.source(adopted, adopted_pin)
    progress_pin = updated['current_lineage_progress_sha256']
    progress_path = str(Path(frozen['layout']['update']) / 'progress-report.json')
    require(current['progress_report'] == scope.pair(progress_path, progress_pin)
            and current == scope.replace_progress(original, previous_pin, frozen['kind'], current['progress_report'], current['stages']),
            'Adopted scope does not bind updated exact progress and preserved earlier scope')
    last = current['stages'][-1]
    require(_current_report_pin(last, 'evidence') == evidence and _current_report_pin(last, 'acceptance') == acceptance,
            'Adopted scope stage report identity differs')
    revision_dir = Path(frozen['layout']['revision'])
    if frozen['kind'] == scope.REVISIONS[0]:
        row = last['evidence']
        require(row['declaration'] == str(revision_dir / 'evidence-declaration.json')
                and row['artifact_index'] == str(revision_dir / 'artifact-index.json')
                and row['report'] == str(revision_dir / 'evidence-report.json')
                and row['declaration_sha256'] == revision['current_declaration_bytes_sha256']
                and row['artifact_index_sha256'] == revision['current_artifact_index_bytes_sha256'],
                'Adopted evidence must refer to exact retained revision files')
    else:
        row = last['acceptance']
        require(row['declaration'] == str(revision_dir / 'acceptance-declaration.json')
                and row['report'] == str(revision_dir / 'acceptance-report.json')
                and row['declaration_sha256'] == revision['current_declaration_bytes_sha256'],
                'Adopted acceptance must refer to exact retained revision files')
    lost, gained = updated['local_acceptance_lost_count'], updated['local_acceptance_newly_declared_count']
    scope.facts.integer(lost, 0, 64)
    scope.facts.integer(gained, 0, 64)
    require(frozen['kind'] != scope.REVISIONS[0] or gained == 0,
            'Evidence revision cannot newly declare acceptance')
    if frozen['predicted_result'] is not None:
        require(frozen['predicted_result'] == prediction(revision_pin, progress_pin, evidence, acceptance,
                adopted_pin, lost, gained), 'Retained session result differs from the read-only prediction')
    result = {'format': FORMAT, 'kind': frozen['kind'], 'session_preflight_sha256': frozen_pin,
              'original_scope_sha256': previous_pin, 'intent_sha256': intent_pin,
              'authoring_sha256': authored_pin, 'retained_revision_sha256': revision_pin,
              'stage_update_sha256': update_pin, 'updated_scope_sha256': adopted_pin,
              'previous_lineage_progress_sha256': frozen['previous_lineage_progress_sha256'],
              'current_lineage_progress_sha256': progress_pin,
              'current_plan_sha256': frozen['current_plan_sha256'], 'current_evidence_sha256': evidence,
              'current_acceptance_sha256': acceptance, 'earlier_version_count_unchanged': len(original['stages']) - 1,
              'local_acceptance_lost_count': lost, 'local_acceptance_newly_declared_count': gained,
              'local_revision_applied': True, 'earlier_scope_preserved': True,
              'actual_task_execution_verified': False, 'measurement_truth_verified': False,
              'reviewer_identity_verified': False, 'business_outcome_verified': False,
              'production_deployment_approved': False, 'execution_authorized': False,
              'external_distribution_authorized': False, 'resolved_original_action_count': 0}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private revision session receipt exceeds byte budget')
    return result
