"""Manifest authoring, shallow prerequisite diagnostics and binding checks."""
from pathlib import Path

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_pilot_review_manifest_operator as operator
from evals import task_context_pilot_delivery_advisory_trial_review_manifest as manifest
from test_task_context_pilot_delivery_advisory_trial_review_manifest import material


def test_authoring_missing_sources_does_not_infer_readiness(tmp_path):
    sources = material(tmp_path)
    result = operator.author('pilot', sources, confirmed=True)
    preflight = result['preflight']
    assert preflight['role_state_counts'] == {'verified_shallow': 0, 'omitted_optional': 2,
                                            'missing': 10, 'invalid_or_unreadable': 0}
    assert not preflight['all_declared_role_bytes_shallow_verified']
    assert not preflight['all_performed_cross_checks_matched']
    assert not preflight['retained_attempt_sources_reproduced']
    assert preflight['full_source_reproduction_required']
    assert str(tmp_path).encode() not in operator.canonical(preflight)
    target = tmp_path / 'manifest.json'
    pin = result['manifest_bytes_sha256']
    assert operator.export_manifest('pilot', sources, target, pin, confirmed=True) == preflight
    assert operator.preflight(target, pin, confirmed=True) == preflight
    assert target.read_bytes() == manifest.canonical(result['manifest'])


def test_wrong_role_format_and_digest_are_invalid_not_missing(tmp_path):
    sources = material(tmp_path)
    value = {'format': 'wrong'}
    raw = operator.canonical(value)
    path = Path(sources['criteria']['path'])
    path.write_bytes(raw)
    path.chmod(0o600)
    sources['criteria']['sha256'] = operator.digest(value)
    result = operator.author('pilot', sources, confirmed=True)['preflight']
    row = next(row for row in result['roles'] if row['role'] == 'criteria')
    assert row['state'] == 'invalid_or_unreadable'
    assert result['role_state_counts']['missing'] == 9
    assert result['role_state_counts']['invalid_or_unreadable'] == 1


def test_canonical_role_can_pass_bytes_but_fail_cross_binding(tmp_path):
    sources = material(tmp_path)
    value = {'format': operator.policy.SPEC, 'frozen_specification_sha256': '0' * 64}
    path = Path(sources['criteria']['path'])
    path.write_bytes(operator.canonical(value))
    path.chmod(0o600)
    sources['criteria']['sha256'] = operator.digest(value)
    result = operator.author('pilot', sources, confirmed=True)['preflight']
    row = next(row for row in result['roles'] if row['role'] == 'criteria')
    assert row['state'] == 'verified_shallow'
    assert not result['all_performed_cross_checks_matched']
    assert not result['retained_attempt_sources_reproduced']


def test_output_alias_and_wrong_pin_refused(tmp_path):
    sources = material(tmp_path)
    value = operator.author('pilot', sources, confirmed=True)
    with pytest.raises(ValueError):
        operator.export_manifest('pilot', sources, Path(sources['criteria']['path']),
                                 value['manifest_bytes_sha256'], confirmed=True)
    with pytest.raises(ValueError):
        operator.export_manifest('pilot', sources, tmp_path / 'manifest.json', '0' * 64, confirmed=True)
    with pytest.raises(ValueError):
        operator.author('pilot', sources)


def test_manifest_cli_requires_every_required_binding():
    parser = operator._parser()
    for name in ('author', 'export', 'preflight'):
        with pytest.raises(SystemExit) as exc:
            parser.parse_args([name, '--help'])
        assert exc.value.code == 0
    with pytest.raises(SystemExit):
        parser.parse_args(['author', '--manifest-id', 'pilot', '--confirm-local'])
