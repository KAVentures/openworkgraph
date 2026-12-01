"""Fixed customer source roles and independent digest semantics."""
import pytest

from evals import task_context_pilot_delivery_advisory_customer_pilot_package_manifest as manifest


def material(tmp_path):
    return {name: manifest.binding(name, tmp_path / (name + '.json'), manifest.digest(name))
            if name in manifest.REQUIRED else None for name in manifest.FIELDS}


def test_manifest_has_exact_required_sources_and_no_paths_in_identities(tmp_path):
    value = manifest.specification('pilot', material(tmp_path))
    assert len(manifest.paths(value)) == 3
    assert len(manifest.arguments(value, manifest.MEASUREMENT)) == 8
    assert manifest.arguments(value, manifest.MEASUREMENT)[-4:] == (None,) * 4
    assert str(tmp_path).encode() not in manifest.canonical(manifest.identities(value))


@pytest.mark.parametrize('which', ['pin', 'missing', 'extra', 'relative', 'wrong_kind', 'null_required',
                                   'duplicate', 'nested', 'extra_pair', 'partial_cohort', 'missing_ledger'])
def test_invalid_manifest_is_refused(tmp_path, which):
    sources = material(tmp_path)
    value = manifest.specification('pilot', sources)
    rows = value['sources']
    if which == 'missing':
        rows.pop('criteria')
    elif which == 'extra':
        rows['output'] = str(tmp_path / 'out')
    elif which == 'relative':
        rows['criteria']['path'] = 'criteria.json'
    elif which == 'wrong_kind':
        rows['criteria']['digest_kind'] = 'logical'
    elif which == 'null_required':
        rows['criteria'] = None
    elif which == 'duplicate':
        rows['criteria']['path'] = rows['specification']['path']
    elif which == 'nested':
        rows['criteria']['path'] = rows['specification']['path'] + '/child'
    elif which == 'extra_pair':
        rows['criteria']['command'] = 'execute'
    elif which == 'partial_cohort':
        rows['cohort_report'] = manifest.binding('cohort_report', tmp_path / 'cohort', 'a' * 64)
    elif which == 'missing_ledger':
        rows['cost_ledger_evidence_index'] = manifest.binding('cost_ledger_evidence_index', tmp_path / 'index', 'a' * 64)
    with pytest.raises(ValueError):
        manifest.validate(value, '0' * 64 if which == 'pin' else manifest.digest(value))


def test_optional_cohort_logical_and_byte_pins_are_distinct(tmp_path):
    sources = material(tmp_path)
    for role in manifest.MATCHED:
        sources[role] = manifest.binding(role, tmp_path / role, manifest.digest(role))
    value = manifest.specification('pilot', sources)
    assert manifest.identities(value)['cohort_report']['digest_kind'] == 'logical'
    assert manifest.identities(value)['cohort_specification']['digest_kind'] == 'canonical_bytes'
    assert len(manifest.arguments(value, manifest.MATCHED)) == 6


def test_reject_symlink_paths(tmp_path):
    sources = material(tmp_path)
    real = tmp_path / 'real'
    real.mkdir()
    alias = tmp_path / 'alias'
    alias.symlink_to(real, target_is_directory=True)
    sources['criteria']['path'] = str(alias / 'criteria.json')
    with pytest.raises(ValueError):
        manifest.specification('pilot', sources)


def test_telemetry_binding_requires_evidence_index_and_selects_new_format(tmp_path):
    sources = material(tmp_path)
    original = manifest.specification('pilot', sources)
    assert original['format'] == manifest.FORMAT
    assert 'telemetry_binding' not in original['sources']
    sources['telemetry_binding'] = manifest.binding('telemetry_binding', tmp_path / 'binding.json', 'a' * 64)
    with pytest.raises(ValueError):
        manifest.specification('pilot', sources)
    sources['evidence_index'] = manifest.binding('evidence_index', tmp_path / 'evidence.json', 'b' * 64)
    value = manifest.specification('pilot', sources)
    assert value['format'] == manifest.FORMAT_V2
    assert value['sources']['telemetry_binding']['digest_kind'] == 'canonical_bytes'
    assert len(manifest.paths(value)) == 5
