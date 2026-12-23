"""Explicit authoring never guesses declarations or hashes supplied files incorrectly."""
from copy import deepcopy
from hashlib import sha256
import json

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_lineage_revision_author as author
from test_task_context_pilot_delivery_advisory_investigation_lineage_scope import PRIVATE
from test_task_context_pilot_delivery_advisory_investigation_evidence_patch import source
from test_task_context_pilot_delivery_advisory_investigation_acceptance_patch import base as review_base

SCOPE = 'f' * 64


def scenario(review=False):
    declaration = review_base() if review else source()
    plan = declaration['investigation_plan_sha256']
    evidence = declaration.get('investigation_evidence_sha256')
    base = {'investigation_plan_sha256': plan, 'previous_declaration_sha256': author.digest(declaration),
            'declaration': declaration, 'execution_authorized': False,
            ('investigation_evidence_sha256' if review else 'previous_evidence_sha256'): evidence}
    edits = ([{'task_id': 'a', 'state': 'pending', 'review_date': None, 'note': None, 'reason': 'Private reason'}]
             if review else [{'task_id': 'b', 'state': 'evidence_retained_declared', 'blocked_reason': None,
                             'artifact_edits': [{'artifact_id': 'metric', 'state': 'retained', 'path': PRIVATE + 'new'}]}])
    intent = {'format': author.FORMAT, 'scope_sha256': SCOPE,
              'kind': 'acceptance_revision' if review else 'evidence_revision', 'investigation_plan_sha256': plan,
              'investigation_evidence_sha256': evidence, 'previous_declaration_sha256': author.digest(declaration),
              'declared_revision_date': '2027-01-06' if review else None, 'task_edits': edits}
    return base, intent, {} if review else {('b', 'metric'): b'new exact bytes'}


def run(base, intent, data):
    return author.project(SCOPE, base, intent, author.digest(intent), data)


def test_evidence_patch_and_index_match_existing_projection():
    base, intent, data = scenario()
    files, receipt = run(base, intent, data)
    patch = json.loads(files['patch.json'])
    index = json.loads(files['replacement-index.json'])
    assert index['patch_sha256'] == author.digest(patch) == receipt['patch_sha256']
    assert index['artifacts'] == [{'task_id': 'b', 'artifact_id': 'metric', 'path': PRIVATE + 'new'}]
    slot = patch['task_edits'][0]['artifact_edits'][0]
    assert slot['bytes_sha256'] == sha256(data[('b', 'metric')]).hexdigest()
    assert slot['byte_count'] == len(data[('b', 'metric')])
    assert not receipt['revision_applied'] and not receipt['complete_evidence_verified']
    assert json.dumps(PRIVATE + 'new')[1:-1].encode() not in files['authoring-receipt.json']
    assert b'new exact bytes' not in files['authoring-receipt.json']
    assert run(base, intent, data) == (files, receipt)


def test_acceptance_withdrawal_has_no_replacement_index():
    base, intent, data = scenario(True)
    files, receipt = run(base, intent, data)
    assert set(files) == {'patch.json', 'authoring-receipt.json'}
    patch = json.loads(files['patch.json'])
    assert patch['task_edits'][0]['state'] == 'pending'
    assert patch['task_edits'][0]['private_revision_reason'] == 'Private reason'
    assert b'Private reason' not in files['authoring-receipt.json']
    assert receipt['replacement_count'] == 0


@pytest.mark.parametrize('which', ['scope', 'plan', 'base', 'report', 'task', 'slot', 'duplicate_task',
                                  'duplicate_slot', 'relative_path', 'duplicate_path', 'missing_bytes',
                                  'extra_bytes', 'empty_bytes', 'oversize_bytes', 'bad_state', 'extra_field',
                                  'remove_path', 'review_date', 'no_op'])
def test_invalid_evidence_intent_refused(which):
    base, intent, data = scenario()
    row = intent['task_edits'][0]
    slot = row['artifact_edits'][0]
    if which == 'scope': intent['scope_sha256'] = 'e' * 64
    elif which == 'plan': intent['investigation_plan_sha256'] = 'e' * 64
    elif which == 'base': intent['previous_declaration_sha256'] = 'e' * 64
    elif which == 'report': intent['investigation_evidence_sha256'] = 'e' * 64
    elif which == 'task': row['task_id'] = 'missing'
    elif which == 'slot': slot['artifact_id'] = 'missing'
    elif which == 'duplicate_task': intent['task_edits'].append(deepcopy(row))
    elif which == 'duplicate_slot': row['artifact_edits'].append(deepcopy(slot))
    elif which == 'relative_path': slot['path'] = 'new'
    elif which == 'duplicate_path': row['artifact_edits'].append({**slot, 'artifact_id': 'note'})
    elif which == 'missing_bytes': data.clear()
    elif which == 'extra_bytes': data[('b', 'note')] = b'other'
    elif which == 'empty_bytes': data[('b', 'metric')] = b''
    elif which == 'oversize_bytes': data[('b', 'metric')] = b'x' * (author.evidence.MAX_ARTIFACT_BYTES + 1)
    elif which == 'bad_state': row['state'] = 'pending'
    elif which == 'extra_field': row['reviewer'] = 'other'
    elif which == 'remove_path': slot['state'] = 'not_retained'
    elif which == 'review_date': intent['declared_revision_date'] = '2027-01-06'
    else:
        row.update(state='not_started_declared', artifact_edits=[])
        data.clear()
    with pytest.raises(ValueError):
        run(base, intent, data)


def test_input_preserved_and_wrong_pin_refused():
    base, intent, data = scenario()
    before = deepcopy((base, intent, data))
    run(base, intent, data)
    assert before == (base, intent, data)
    with pytest.raises(ValueError):
        author.project(SCOPE, base, intent, 'e' * 64, data)
