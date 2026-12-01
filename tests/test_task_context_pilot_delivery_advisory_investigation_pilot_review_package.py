"""Single-source reproduction package with exact offline contents."""
from pathlib import Path
import json

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_pilot_review_package_operator as package
from evals import task_context_pilot_delivery_advisory_investigation_worklist_trial_brief_operator as retained
from evals import task_context_pilot_delivery_advisory_trial_review_manifest as manifest
from evals import task_context_pilot_delivery_advisory_trial_brief as brief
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


def sources(args):
    trial, *review = args
    pairs = (*trial, *review)
    names = (*manifest.TRIAL_FIELDS, *manifest.REVIEW_FIELDS, 'resolution_declaration')
    value = {name: manifest.binding(name, pairs[i * 2], pairs[i * 2 + 1])
             if pairs[i * 2] is not None else None for i, name in enumerate(names)}
    return {**value, 'disposition_declaration': None}


@pytest.fixture
def package_source(brief_source, tmp_path):
    args, roster, artifact, calls = brief_source
    source = manifest.specification('pilot-package', sources(args))
    path, pin = save(tmp_path / 'pilot-manifest.json', source)
    return (path, pin), args, source, artifact, calls


def test_single_reproduction_private_package_round_trip(package_source, tmp_path, monkeypatch):
    manifest_args, args, value, artifact, calls = package_source
    reproductions = []
    original_values = retained._values

    def counted(*args, **kwargs):
        reproductions.append(args)
        return original_values(*args, **kwargs)

    monkeypatch.setattr(retained, '_values', counted)
    result = package.preview(*manifest_args, confirmed=True)
    assert len(reproductions) == 1
    assert result['original_retained_sources_reproduced']
    assert not result['provider_contacted'] and not result['deployment_approved']
    assert str(artifact).encode() not in package.canonical(result)
    root = tmp_path / 'review-package'
    assert package.export(*manifest_args, root, result[package.PIN], confirmed=True) == result
    assert len(reproductions) == 2
    assert package.verify(*manifest_args, root, result[package.PIN], confirmed=True) == result
    assert len(reproductions) == 3
    assert set(p.name for p in root.iterdir()) == {package.BRIEF, package.HTML, package.RECEIPT}
    assert result['brief_sha256'] == json.loads((root / package.BRIEF).read_bytes())[brief.PIN]
    assert len(calls) == 3


def test_exact_optional_disposition_package(package_source, tmp_path):
    manifest_args, args, source, artifact, calls = package_source
    value = retained.preview(*args, confirmed=True)
    declared = brief.declaration(value, value[brief.PIN], 'owner')
    declared['arms'][0].update(state='collect_more_evidence', declared_date='2027-01-08',
                               private_reason='Private source review')
    path, pin = save(tmp_path / 'decision.json', declared)
    source['sources']['disposition_declaration'] = manifest.binding('disposition_declaration', path, pin)
    manifest_path, manifest_pin = save(tmp_path / 'decision-manifest.json', source)
    result = package.preview(manifest_path, manifest_pin, confirmed=True)
    root = tmp_path / 'decision-package'
    package.export(manifest_path, manifest_pin, root, result[package.PIN], confirmed=True)
    assert package.verify(manifest_path, manifest_pin, root, result[package.PIN], confirmed=True) == result
    assert (root / package.DISPOSITION).exists()
    assert b'Collect more evidence' in (root / package.HTML).read_bytes()
    assert b'Private source review' not in (root / package.DISPOSITION).read_bytes()
    assert len(calls) == 3


@pytest.mark.parametrize('which', ['manifest', 'criteria', 'tariff_roster', 'artifact'])
def test_tampering_refused(package_source, which):
    manifest_args, args, source, artifact, calls = package_source
    path = (manifest_args[0] if which == 'manifest' else artifact if which == 'artifact'
            else Path(source['sources'][which]['path']))
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        package.preview(*manifest_args, confirmed=True)
    assert len(calls) == 3


def test_output_alias_and_partial_package_refused(package_source, tmp_path):
    manifest_args, args, source, artifact, calls = package_source
    result = package.preview(*manifest_args, confirmed=True)
    for path in (manifest_args[0], artifact, Path(source['sources']['preparation_root']['path'])):
        with pytest.raises(ValueError):
            package.export(*manifest_args, path, result[package.PIN], confirmed=True)
    root = tmp_path / 'review-package'
    package.export(*manifest_args, root, result[package.PIN], confirmed=True)
    (root / package.HTML).unlink()
    with pytest.raises(ValueError):
        package.verify(*manifest_args, root, result[package.PIN], confirmed=True)
    with pytest.raises(ValueError):
        package.export(*manifest_args, root, result[package.PIN], confirmed=True)
    assert len(calls) == 3
