"""Selection revisions preserve exact original candidates and adverse evidence."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_customer_pilot_telemetry_revision as revision
from evals import task_context_pilot_delivery_advisory_customer_pilot_telemetry as telemetry
from test_task_context_pilot_delivery_advisory_customer_pilot_telemetry import inputs, p


def material():
    spec, _, catalog = inputs()
    catalog_pin = catalog[telemetry.CATALOG_PIN]
    previous = telemetry.selection_template(spec, p(spec), catalog, catalog_pin, 'reviewer')
    args = (spec, p(spec), catalog, catalog_pin, previous, p(previous))
    groups = {(row['occurrence_id'], row['role']): row for row in catalog['groups']}
    changes = []
    for row in previous['fields']:
        candidate = groups[row['occurrence_id'], row['role']]['candidate_sha256s'][-1]
        changes.append(revision.change(row, 'select', candidate, 'Private local decision'))
    return args, revision.specification(*args, 'revision-a', changes)


def test_revision_keeps_previous_immutable_and_preserves_critical_effective_candidate():
    args, patch = material()
    saved = deepcopy(args)
    revised, report = revision.apply(*args, patch, p(patch))
    assert args == saved
    assert report['changed_ambiguous_field_count'] == 2
    assert report['original_critical_failure_candidate_field_count'] == 1
    adverse = next(row for row in report['transitions'] if row['role'] == 'safety')
    assert adverse['original_critical_failure_candidate_present']
    assert adverse['previous_effective_candidate_sha256'] == adverse['revised_effective_candidate_sha256']
    assert adverse['revised_selected_candidate_sha256'] != adverse['revised_effective_candidate_sha256']
    assert b'Private local decision' not in revision.canonical(report)
    assert report['revised_selection_bytes_sha256'] == p(revised)
    assert not report['previous_selection_overwritten']


def test_reopen_selection_retains_patch_reason_only():
    args, patch = material()
    revised, _ = revision.apply(*args, patch, p(patch))
    next_args = (*args[:4], revised, p(revised))
    change = revision.change(revised['fields'][0], 'pending', None, 'Needs more evidence')
    patch = revision.specification(*next_args, 'revision-b', [change])
    result, report = revision.apply(*next_args, patch, p(patch))
    assert result['fields'][0]['state'] == 'pending'
    assert result['fields'][0]['private_reason'] is None
    assert report['transitions'][0]['private_revision_reason_sha256'] == p('Needs more evidence')


@pytest.mark.parametrize('which', ['pin', 'catalog', 'previous', 'field', 'roster', 'decision', 'candidate',
                                   'duplicate', 'empty', 'extra', 'reason', 'noop'])
def test_invalid_or_stale_revision_refused(which):
    args, patch = material()
    row = patch['changes'][0]
    if which == 'catalog': patch['telemetry_catalog_sha256'] = '0' * 64
    elif which == 'previous': patch['previous_selection_bytes_sha256'] = '0' * 64
    elif which == 'field': row['occurrence_id'] = 'unknown'
    elif which == 'roster': row['candidate_roster_sha256'] = '0' * 64
    elif which == 'decision': row['previous_decision_sha256'] = '0' * 64
    elif which == 'candidate': row['selected_candidate_sha256'] = '0' * 64
    elif which == 'duplicate': patch['changes'].append(deepcopy(row))
    elif which == 'empty': patch['changes'].clear()
    elif which == 'extra': row['execution_authorized'] = True
    elif which == 'reason': row['private_revision_reason'] = ' '
    elif which == 'noop': row.update(state='pending', selected_candidate_sha256=None)
    with pytest.raises(ValueError):
        revision.apply(*args, patch, '0' * 64 if which == 'pin' else p(patch))


def test_changed_selection_invalidates_original_patch():
    args, patch = material()
    revised, _ = revision.apply(*args, patch, p(patch))
    with pytest.raises(ValueError):
        revision.apply(*args[:4], revised, p(revised), patch, p(patch))
