"""Package review revisions change only explicit disposition source bindings."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_pilot_review_package_review_operator as operator
from evals import task_context_pilot_delivery_advisory_trial_review_manifest as manifest
from test_task_context_pilot_delivery_advisory_trial_review_manifest import material


def test_revise_changes_only_disposition_binding(tmp_path):
    original = manifest.specification('pilot', material(tmp_path))
    saved = deepcopy(original)
    pin = manifest.digest(original)
    path = tmp_path / 'disposition.json'
    new = operator.revise(original, pin, path, 'a' * 64)
    assert new['sources']['disposition_declaration'] == manifest.binding('disposition_declaration', path, 'a' * 64)
    assert {key: value for key, value in new['sources'].items() if key != 'disposition_declaration'} == {
        key: value for key, value in original['sources'].items() if key != 'disposition_declaration'}
    assert original == saved
    assert manifest.digest(new) != pin


def test_revise_refuses_alias_reused_digest_and_unrelated_manifest(tmp_path):
    original = manifest.specification('pilot', material(tmp_path))
    pin = manifest.digest(original)
    with pytest.raises(ValueError):
        operator.revise(original, pin, original['sources']['criteria']['path'], 'a' * 64)
    with pytest.raises(ValueError):
        operator.revise(original, '0' * 64, tmp_path / 'new.json', 'a' * 64)
    first = operator.revise(original, pin, tmp_path / 'first.json', 'a' * 64)
    with pytest.raises(ValueError):
        operator.revise(first, manifest.digest(first), tmp_path / 'second.json', 'a' * 64)
    with pytest.raises(ValueError):
        operator.revise(first, manifest.digest(first), tmp_path / 'first.json', 'b' * 64)
    revised = operator.revise(first, manifest.digest(first), tmp_path / 'second.json', 'b' * 64)
    assert revised['sources']['disposition_declaration']['sha256'] == 'b' * 64


def test_cli_requires_explicit_private_custody():
    parser = operator._parser()
    for name in ('preview-template', 'export-template', 'preview-revision', 'export-revision', 'verify-revision'):
        with pytest.raises(SystemExit) as exc:
            parser.parse_args([name, '--help'])
        assert exc.value.code == 0
    with pytest.raises(SystemExit):
        parser.parse_args(['preview-template'])
