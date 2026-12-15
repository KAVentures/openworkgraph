"""Review a retained source-reproduced pilot package without modifying it."""
from pathlib import Path

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_pilot_review_package_operator as package
from evals import task_context_pilot_delivery_advisory_investigation_pilot_review_package_review_operator as operator
from evals import task_context_pilot_delivery_advisory_trial_review_manifest as manifest
from test_task_context_pilot_delivery_advisory_investigation_pilot_review_package import package_source
from test_task_context_pilot_delivery_advisory_investigation_worklist_trial_brief_operator import brief_source
from test_task_context_pilot_delivery_advisory_investigation_worklist_trial_policy_operator import criteria_source
from test_task_context_pilot_delivery_advisory_investigation_worklist_trial_resolution_operator import original
from test_task_context_pilot_delivery_advisory_investigation_worklist_trial_agreement_operator import roster
from test_task_context_pilot_delivery_advisory_investigation_worklist_trial_adjudication_operator import preparation, selection_source
from test_task_context_pilot_delivery_advisory_investigation_worklist_trial_operator import observed_trial, frozen_trial
from test_task_context_pilot_delivery_advisory_investigation_worklist_exchange_operator import prepared
from test_task_context_pilot_delivery_advisory_investigation_lineage_scope_operator import scope_source
from test_task_context_pilot_delivery_advisory_investigation_lineage_query_operator import query_source
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_progress_operator import retained_progress
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_operator import retained_chain, save


def test_original_package_and_sources_remain_unchanged_after_review(package_source, tmp_path):
    manifest_args, _, source, artifact, calls = package_source
    first = package.preview(*manifest_args, confirmed=True)
    root = tmp_path / 'original-package'
    package.export(*manifest_args, root, first[package.PIN], confirmed=True)
    original = (*manifest_args, root, first[package.PIN])
    before = {path.name: path.read_bytes() for path in root.iterdir()}
    pending = operator.preview_template(*original, 'owner', confirmed=True)
    template = tmp_path / 'pending.json'
    operator.export_template(*original, 'owner', template, pending['declaration_bytes_sha256'], confirmed=True)
    declared = pending['declaration']
    declared['arms'][0].update(state='collect_more_evidence', declared_date='2027-01-08',
                               private_reason='Local private review')
    path, pin = save(tmp_path / 'completed.json', declared)
    args = (*original, path, pin)
    revision = operator.preview_revision(*args, confirmed=True)
    assert revision['original_package_modified'] is False
    assert revision['non_disposition_manifest_sources_unchanged']
    assert not revision['deployment_approved']
    revised_path = tmp_path / 'revised-manifest.json'
    assert operator.export_revision(*args, revised_path, revision[operator.PIN], confirmed=True) == revision
    assert operator.verify_revision(*args, revised_path, revision[operator.PIN], confirmed=True) == revision
    revised_pin = revision['new_manifest_bytes_sha256']
    next_preview = package.preview(revised_path, revised_pin, confirmed=True)
    assert next_preview['brief_sha256'] == first['brief_sha256']
    assert next_preview['disposition_sha256'] == revision['new_disposition_report_sha256']
    next_root = tmp_path / 'revised-package'
    package.export(revised_path, revised_pin, next_root, next_preview[package.PIN], confirmed=True)
    assert (next_root / package.DISPOSITION).exists()
    assert before == {path.name: path.read_bytes() for path in root.iterdir()}
    assert len(calls) == 3
