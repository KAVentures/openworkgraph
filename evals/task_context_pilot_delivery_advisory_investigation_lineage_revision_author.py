"""Compile explicit local revision intent into the existing patch formats.

The caller supplies independently verified scope and base declaration and
reads the named artifacts. This projection neither performs I/O nor
applies the resulting revision, and does not infer a review decision.
"""
from hashlib import sha256

from . import task_context_pilot_delivery_advisory_investigation_evidence_patch as evidence
from . import task_context_pilot_delivery_advisory_investigation_acceptance_patch as acceptance
from . import task_context_pilot_delivery_advisory_investigation_lineage_scope as scope
from . import task_context_pilot_delivery_advisory_investigation_release_decision as decision
from . import task_context_pilot_delivery_advisory_investigation_release_facts as facts

FORMAT = 'openworkgraph.delivery-advisory-investigation-lineage-revision-intent.v1'
RECEIPT = 'openworkgraph.delivery-advisory-investigation-lineage-revision-authoring.v1'
REPLACEMENTS = 'openworkgraph.delivery-advisory-investigation-evidence-replacement-index.v1'
PIN = 'advisory_investigation_revision_authoring_sha256'
MAX_INTENT_BYTES = 512 * 1024
require = facts.require
canonical = decision.canonical
digest = decision.digest
exact = decision.exact


def artifact_paths(value, expected):
    """Validate complete intent structure before any named file is opened."""
    exact(value, ('format', 'scope_sha256', 'kind', 'investigation_plan_sha256',
                  'investigation_evidence_sha256', 'previous_declaration_sha256',
                  'declared_revision_date', 'task_edits'))
    require(facts.pin(expected) and digest(value) == expected and len(canonical(value)) <= MAX_INTENT_BYTES
            and value['format'] == FORMAT and value['kind'] in scope.REVISIONS
            and all(facts.pin(value[key]) for key in ('scope_sha256', 'investigation_plan_sha256',
                                                     'previous_declaration_sha256')),
            'Independent exact bounded revision intent required')
    is_evidence = value['kind'] == scope.REVISIONS[0]
    pin = value['investigation_evidence_sha256']
    require(facts.pin(pin) or (is_evidence and pin is None), 'Exact evidence report identity required')
    if is_evidence:
        require(value['declared_revision_date'] is None, 'Evidence intent cannot declare review chronology')
    else:
        acceptance._day(value['declared_revision_date'])
    rows = value['task_edits']
    require(isinstance(rows, list) and 1 <= len(rows) <= evidence.MAX_TASKS,
            'Explicit bounded task edits required')
    tasks, paths, used = set(), {}, set()
    for row in rows:
        exact(row, ('task_id', 'state', 'blocked_reason', 'artifact_edits') if is_evidence else
              ('task_id', 'state', 'review_date', 'note', 'reason'))
        name = decision._reviewer(row['task_id'])
        require(name.casefold() not in tasks, 'Duplicate task edit')
        tasks.add(name.casefold())
        if not is_evidence:
            require(row['state'] in acceptance.STATES, 'Explicit review state required')
            acceptance._text(row['reason'])
            if row['state'] == 'pending':
                require(row['review_date'] is None and row['note'] is None, 'Pending review has no decision metadata')
            else:
                acceptance._day(row['review_date'])
                acceptance._text(row['note'])
            continue
        require(row['state'] in evidence.TASK_STATES, 'Explicit evidence state required')
        if row['state'] == 'blocked_declared':
            evidence._note(row['blocked_reason'])
        else:
            require(row['blocked_reason'] is None, 'Only blocked tasks may declare a reason')
        slots = row['artifact_edits']
        require(isinstance(slots, list) and len(slots) <= evidence.MAX_ARTIFACTS, 'Bounded slot edits required')
        names = set()
        for slot in slots:
            exact(slot, ('artifact_id', 'state', 'path'))
            identifier = decision._reviewer(slot['artifact_id'])
            require(identifier not in names and slot['state'] in evidence.ARTIFACT_STATES,
                    'Duplicate or invalid artifact edit')
            names.add(identifier)
            if slot['state'] == 'not_retained':
                require(slot['path'] is None, 'Removed slot cannot specify a path')
            else:
                path = scope._path(slot['path'])
                require(path not in used, 'Replacement path cannot serve multiple slots')
                used.add(path)
                paths[(name, identifier)] = path
    return paths


def project(scope_pin, base, value, expected, materials):
    """Return canonical patch files and a categorical, nonauthorizing receipt."""
    paths = artifact_paths(value, expected)
    require(facts.pin(scope_pin) and value['scope_sha256'] == scope_pin
            and base.get('execution_authorized') is False, 'Exact independently verified scope required')
    plan_pin, previous_pin = value['investigation_plan_sha256'], value['previous_declaration_sha256']
    is_evidence = value['kind'] == scope.REVISIONS[0]
    evidence_pin = value['investigation_evidence_sha256']
    require(base['investigation_plan_sha256'] == plan_pin and base['previous_declaration_sha256'] == previous_pin
            and base['previous_evidence_sha256' if is_evidence else 'investigation_evidence_sha256'] == evidence_pin,
            'Intent differs from the verified current revision base')
    declaration = base['declaration']
    rows = (evidence._source(plan_pin, declaration, previous_pin) if is_evidence else
            acceptance._source(plan_pin, evidence_pin, declaration, previous_pin))
    originals = {row['task_id']: row for row in rows}
    require(isinstance(materials, dict) and set(materials) == set(paths), 'Exact replacement byte population required')
    total = 0
    for data in materials.values():
        require(isinstance(data, bytes) and 1 <= len(data) <= evidence.MAX_ARTIFACT_BYTES,
                'Bounded nonempty replacement bytes required')
        total += len(data)
        require(total <= evidence.MAX_TOTAL_ARTIFACT_BYTES, 'Aggregate replacement bytes exceed bound')
    edits = []
    for row in value['task_edits']:
        name = row['task_id']
        require(name in originals, 'Unknown original task identity')
        old = originals[name]
        if not is_evidence:
            edits.append(acceptance.edit(old, state=row['state'], review_date=row['review_date'],
                                         note=row['note'], reason=row['reason']))
            continue
        slots = {slot['artifact_id']: slot for slot in old['artifacts']}
        changes = []
        for slot in row['artifact_edits']:
            identifier = slot['artifact_id']
            require(identifier in slots, 'Unknown original artifact slot')
            data = materials.get((name, identifier))
            changes.append(evidence.slot_edit(slots[identifier], slot['state'],
                                             sha256(data).hexdigest() if data is not None else None,
                                             len(data) if data is not None else None))
        edits.append(evidence.task_edit(old, state=row['state'], blocked_reason=row['blocked_reason'], slots=changes))
    if is_evidence:
        patch = evidence.patch(plan_pin, declaration, previous_pin, edits)
    else:
        patch = acceptance.patch(plan_pin, evidence_pin, declaration, previous_pin, edits, value['declared_revision_date'])
    patch_pin = digest(patch)
    files = {'patch.json': canonical(patch)}
    if is_evidence:
        index = {'format': REPLACEMENTS, 'investigation_plan_sha256': plan_pin,
                 'patch_sha256': patch_pin, 'artifacts': [
                     {'task_id': task, 'artifact_id': artifact, 'path': path}
                     for (task, artifact), path in paths.items()]}
        files['replacement-index.json'] = canonical(index)
    receipt = {'format': RECEIPT, 'scope_sha256': scope_pin, 'intent_sha256': expected,
               'kind': value['kind'], 'investigation_plan_sha256': plan_pin,
               'previous_declaration_sha256': previous_pin, 'patch_sha256': patch_pin,
               'edited_task_count': len(edits), 'replacement_count': len(paths),
               'replacement_bytes': total, 'files': [{'name': name, 'sha256': sha256(data).hexdigest(),
                                                      'byte_count': len(data)} for name, data in files.items()],
               'revision_applied': False, 'complete_evidence_verified': False, 'execution_authorized': False,
               'external_distribution_authorized': False}
    receipt[PIN] = digest(receipt)
    files['authoring-receipt.json'] = canonical(receipt)
    return files, receipt
