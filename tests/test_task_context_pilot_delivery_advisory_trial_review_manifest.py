"""Typed manifest accepts sources only, with explicit digest semantics."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_trial_review_manifest as manifest


def material(tmp_path):
    return {name: manifest.binding(name, tmp_path / (name + '.json'), manifest.digest(name))
            if name not in manifest.OPTIONAL_FIELDS else None for name in manifest.FIELDS}


def test_exact_source_arguments_and_public_identity_omits_paths(tmp_path):
    sources = material(tmp_path)
    value = manifest.specification('private-pilot', sources)
    pin = manifest.digest(value)
    args, declared = manifest.arguments(value, pin)
    assert len(args[0]) == 8 and len(args) == 15
    assert args[0][0] == tmp_path / 'source_index.json'
    assert args[-2:] == (None, None)
    assert declared == (None, None)
    assert len(manifest.paths(value, pin)) == 10
    identity = manifest.identities(value, pin)
    assert identity['trial_report']['digest_kind'] == 'logical'
    assert identity['specification']['digest_kind'] == 'canonical_bytes'
    assert str(tmp_path).encode() not in manifest.canonical(identity)
    assert sources == material(tmp_path)


@pytest.mark.parametrize('which', ['pin', 'missing', 'extra', 'relative', 'wrong_kind', 'null_required',
                                   'duplicate', 'nested', 'extra_pair', 'unknown_format', 'bad_label'])
def test_invalid_manifest_is_refused(tmp_path, which):
    sources = material(tmp_path)
    value = manifest.specification('private-pilot', sources)
    rows = value['sources']
    if which == 'missing':
        rows.pop('trial_report')
    elif which == 'extra':
        rows['output'] = str(tmp_path / 'out')
    elif which == 'relative':
        rows['selection']['path'] = 'selection.json'
    elif which == 'wrong_kind':
        rows['trial_report']['digest_kind'] = 'canonical_bytes'
    elif which == 'null_required':
        rows['selection'] = None
    elif which == 'duplicate':
        rows['selection']['path'] = rows['criteria']['path']
    elif which == 'nested':
        rows['selection']['path'] = rows['preparation_root']['path'] + '/child'
    elif which == 'extra_pair':
        rows['selection']['command'] = 'execute'
    elif which == 'unknown_format':
        value['format'] = 'v999'
    elif which == 'bad_label':
        value['declared_manifest_id'] = 'unsafe label!'
    with pytest.raises(ValueError):
        manifest.validate(value, '0' * 64 if which == 'pin' else manifest.digest(value))


def test_symlink_and_symlink_ancestor_refused(tmp_path):
    real = tmp_path / 'real'
    real.mkdir()
    alias = tmp_path / 'alias'
    alias.symlink_to(real, target_is_directory=True)
    for path in (alias, alias / 'child'):
        sources = material(tmp_path)
        sources['selection']['path'] = str(path)
        with pytest.raises(ValueError):
            manifest.specification('pilot', sources)


def test_optional_sources_bind_separately_and_do_not_mutate(tmp_path):
    sources = material(tmp_path)
    for name in manifest.OPTIONAL_FIELDS:
        sources[name] = manifest.binding(name, tmp_path / name, manifest.digest(name))
    value = manifest.specification('pilot', sources)
    saved = deepcopy(value)
    args, declared = manifest.arguments(value, manifest.digest(value))
    assert args[-2] == tmp_path / 'resolution_declaration'
    assert declared[0] == tmp_path / 'disposition_declaration'
    assert value == saved
