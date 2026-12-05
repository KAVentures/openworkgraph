"""Pinned local evidence profiles: real source-builder contracts and fail-closed routing."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import os

import pytest

from evals import advisory_investigation as cli
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as op


def _pin(text):
    return sha256(text.encode()).hexdigest()


def _values(stage, root):
    values = {}
    for flag, field in op.fields(stage).items():
        if field.kind == 'path':
            values[flag] = str(root / 'sources' / flag[2:])
        elif field.kind == 'pin':
            values[flag] = _pin(flag)
        elif field.kind == 'positive_int':
            values[flag] = 1000000
        elif field.kind == 'enum':
            values[flag] = field.choices[0]
        else:
            raise AssertionError('Unexpected stored source field')
    return values


def _save(path, value):
    raw = op.canonical(value)
    path.write_bytes(raw)
    path.chmod(0o600)
    return path, sha256(raw).hexdigest()


@pytest.mark.parametrize('stage', list(op.STAGES))
def test_profile_uses_exact_existing_builder_contract(stage, tmp_path):
    source = op.fields(stage)
    schema = op.schema(stage)
    assert schema['source_binding_count'] == len(source)
    assert list(source) == [row['flag'] for row in schema['source_fields']]
    assert '--confirm-local' not in source
    assert '--show-private-json' not in source
    assert '--output' not in source
    assert '--expected-sha256' not in source
    assert all(field.kind in ('path', 'pin', 'positive_int', 'enum') for field in source.values())
    assert all(row['explicit_local_confirmation_required'] for row in schema['operations'].values())
    assert not schema['execution_authorized']
    assert not schema['source_artifacts_verified_by_profile_authoring']
    values = _values(stage, tmp_path)
    profile = op.profile(stage, values)
    pin = op.digest(profile)
    assert op.validate(profile, pin) == profile
    assert profile['bindings'] == values
    assert not profile['operation_stored']
    assert not profile['local_confirmation_stored']
    assert not profile['disclosure_permission_stored']
    assert not profile['output_destination_stored']
    assert not profile['source_artifacts_verified_by_profile_authoring']
    description = op.describe(profile, pin)
    assert description['source_binding_count'] == len(values)
    assert description['allowed_operations'] == list(op.STAGES[stage].operations)
    assert str(tmp_path).encode() not in op.canonical(description)
    assert op.input_value(stage, values)['bindings'] == values


COMMON_CHAIN = tuple(list(op.STAGES)[:list(op.STAGES).index('question-package')+1])
SINGLE_ANALYSIS_CHAIN = (*COMMON_CHAIN, 'returned-analysis-import')
BATCH_CHAIN = (*COMMON_CHAIN, 'returned-analysis-batch')
COMPARISON_CHAIN = (*COMMON_CHAIN, 'returned-comparison', 'comparison-review-scope',
                    'comparison-review-inspection', 'comparison-review-workbench')
EVALUATION_CHAIN = (*COMPARISON_CHAIN[:-1], 'reviewed-evaluation-scope',
                    'reviewed-evaluation-package', 'reviewed-evaluation-import')


@pytest.mark.parametrize('stages', [SINGLE_ANALYSIS_CHAIN, BATCH_CHAIN, COMPARISON_CHAIN, EVALUATION_CHAIN])
def test_profile_strict_stage_extension_reuses_all_original_source_values(tmp_path, stages):
    before = op.profile(stages[0], _values(stages[0], tmp_path))
    for stage in stages[1:]:
        original = before['bindings']
        all_values = _values(stage, tmp_path)
        additions = {name: value for name, value in all_values.items() if name not in original}
        previous = op.digest(before)
        after = op.extend(before, previous, stage, additions)
        assert after['parent_profile_bytes_sha256'] == previous
        assert all(after['bindings'][name] == value for name, value in original.items())
        assert after['bindings'] == all_values
        assert op.validate(after, op.digest(after)) == after
        assert not after['execution_authorized']
        before = after
    assert before['stage'] == stages[-1]
    assert len(before['bindings']) > len(op.fields(stages[0]))


@pytest.mark.parametrize('bad', [
    'missing', 'extra', 'confirm', 'show', 'output', 'unknown_stage',
    'relative_path', 'traversal_path', 'newline_path', 'empty_path',
    'wrong_pin', 'uppercase_pin', 'wrong_kind', 'negative_limit',
    'bool_limit', 'string_limit', 'over_limit',
])
def test_profile_rejects_noncanonical_or_authorizing_bindings(tmp_path, bad):
    stage = 'request-inspection'
    values = _values(stage, tmp_path)
    path = next(name for name, field in op.fields(stage).items() if field.kind == 'path')
    pin = next(name for name, field in op.fields(stage).items() if field.kind == 'pin')
    limit = next(name for name, field in op.fields(stage).items() if field.kind == 'positive_int')
    if bad == 'missing':
        values.pop(path)
    elif bad == 'extra':
        values['--send'] = True
    elif bad == 'confirm':
        values['--confirm-local'] = True
    elif bad == 'show':
        values['--show-private-json'] = True
    elif bad == 'output':
        values['--output'] = str(tmp_path / 'output')
    elif bad == 'unknown_stage':
        stage = 'client-send'
    elif bad == 'relative_path':
        values[path] = 'relative'
    elif bad == 'traversal_path':
        values[path] = str(tmp_path) + '/sources/../other'
    elif bad == 'newline_path':
        values[path] = str(tmp_path) + '/bad\npath'
    elif bad == 'empty_path':
        values[path] = ''
    elif bad == 'wrong_pin':
        values[pin] = 'invalid'
    elif bad == 'uppercase_pin':
        values[pin] = 'A'*64
    elif bad == 'wrong_kind':
        values['--kind'] = '--confirm-local'
    elif bad == 'negative_limit':
        values[limit] = -1
    elif bad == 'bool_limit':
        values[limit] = True
    elif bad == 'string_limit':
        values[limit] = '100'
    elif bad == 'over_limit':
        values[limit] = op.MAX_LIMIT+1
    with pytest.raises(ValueError):
        op.profile(stage, values)


@pytest.mark.parametrize('field', [
    'source_artifacts_verified_by_profile_authoring', 'operation_stored',
    'output_destination_stored', 'local_confirmation_stored',
    'disclosure_permission_stored', 'execution_authorized',
])
def test_profile_rejects_resealed_authority_claims(tmp_path, field):
    profile = op.profile('request-inspection', _values('request-inspection', tmp_path))
    profile[field] = True
    with pytest.raises(ValueError):
        op.validate(profile, op.digest(profile))


def test_profile_refuses_wrong_pin_and_nonextending_or_overriding_stage(tmp_path):
    first = 'request-inspection'
    second = 'reviewed-requests'
    profile = op.profile(first, _values(first, tmp_path))
    pin = op.digest(profile)
    with pytest.raises(ValueError):
        op.validate(profile, '0'*64)
    with pytest.raises(ValueError):
        op.extend(profile, pin, first, {})
    with pytest.raises(ValueError):
        op.extend(profile, pin, 'evidence-plan-import', {})
    additions = {name: value for name, value in _values(second, tmp_path).items()
                 if name not in profile['bindings']}
    with pytest.raises(ValueError):
        op.extend(profile, '0'*64, second, additions)
    changed = dict(additions, **{'--kind': profile['bindings']['--kind']})
    with pytest.raises(ValueError):
        op.extend(profile, pin, second, changed)
    changed = dict(additions)
    changed.pop(next(iter(changed)))
    with pytest.raises(ValueError):
        op.extend(profile, pin, second, changed)


def _fresh(stage, operation, root):
    policy = op.schema(stage)['operations'][operation]
    fresh = {}
    for name in policy['required_fresh_flags']:
        field = op.FRESH_FIELDS[name]
        if field.kind == 'path':
            fresh[name] = str(root / 'fresh' / name[2:])
        elif field.kind == 'pin':
            fresh[name] = _pin(name)
        elif field.kind == 'positive_int':
            fresh[name] = 123456
        elif field.kind == 'request_aliases':
            fresh[name] = ['F001-Q01', 'F002-Q02']
        elif field.kind == 'question_aliases':
            fresh[name] = ['Q001', 'Q002']
        elif field.kind == 'comparison_claim_aliases':
            fresh[name] = ['B001-Q001-C01', 'B002-Q002-C01']
        elif field.kind == 'enum':
            fresh[name] = op.PAGE_FAMILIES[stage][0] if name == '--family' else field.choices[0]
        else:
            raise AssertionError('Unknown fresh field')
    return fresh


@pytest.mark.parametrize('stage,operation', [
    (stage, operation) for stage, spec in op.STAGES.items() for operation in spec.operations
])
def test_every_allowlisted_operation_compiles_exact_source_and_fresh_arguments(stage, operation, tmp_path):
    values = _values(stage, tmp_path)
    profile = op.profile(stage, values)
    pin = op.digest(profile)
    fresh = _fresh(stage, operation, tmp_path)
    show = op.requires_private_json(stage, operation)
    argv = op.invocation(profile, pin, operation, fresh, confirmed=True, show_private_json=show)
    assert argv[:2] == [op.STAGES[stage].route, operation]
    assert argv.count('--confirm-local') == 1
    assert ('--show-private-json' in argv) is show
    for name, value in values.items():
        assert name+'='+str(value) in argv
    for name, value in fresh.items():
        if isinstance(value, list):
            assert all(name+'='+entry in argv for entry in value)
        else:
            assert name+'='+str(value) in argv
    assert ('--output' in fresh) is op.STAGES[stage].operations[operation].retention
    with pytest.raises(ValueError):
        op.invocation(profile, pin, operation, fresh)
    with pytest.raises(ValueError):
        op.invocation(profile, '0'*64, operation, fresh, confirmed=True, show_private_json=show)
    overridden = dict(fresh, **{'--kind': values['--kind']})
    with pytest.raises(ValueError):
        op.invocation(profile, pin, operation, overridden, confirmed=True, show_private_json=show)
    if fresh:
        missing = dict(fresh)
        missing.pop(next(iter(fresh)))
        with pytest.raises(ValueError):
            op.invocation(profile, pin, operation, missing, confirmed=True, show_private_json=show)


def test_profile_no_arbitrary_execution_or_private_text_disclosure(tmp_path):
    stage = 'request-inspection'
    values = _values(stage, tmp_path)
    profile = op.profile(stage, values)
    pin = op.digest(profile)
    for operation in ('send', 'client', 'shell', 'python', '--help', 'inspection-export; rm -rf /'):
        with pytest.raises(ValueError):
            op.invocation(profile, pin, operation, {}, confirmed=True)
    with pytest.raises(ValueError):
        op.invocation(profile, pin, 'inspection-preview', {'--confirm-local': True}, confirmed=True)
    fresh = _fresh(stage, 'declaration-preview', tmp_path)
    with pytest.raises(ValueError):
        op.invocation(profile, pin, 'declaration-preview', fresh, confirmed=True, show_private_json=True)
    source = next(name for name, field in op.fields(stage).items() if field.kind == 'path')
    values[source] = str(tmp_path / 'source; --confirm-local --output=evil')
    profile = op.profile(stage, values)
    argv = op.invocation(profile, op.digest(profile), 'inspection-preview', {}, confirmed=True)
    assert source+'='+values[source] in argv
    assert len([token for token in argv if token == '--confirm-local']) == 1
    assert not any(token.startswith('--output=') for token in argv)


def test_profile_page_family_and_explicit_disclosure_are_operation_specific(tmp_path):
    profile = op.profile('returned-analysis-import', _values('returned-analysis-import', tmp_path))
    pin = op.digest(profile)
    fresh = {'--validation-sha256': _pin('validation'), '--family':'questions', '--offset':0, '--limit':20}
    assert '--offset=0' in op.invocation(profile, pin, 'page', fresh, confirmed=True, show_private_json=True)
    with pytest.raises(ValueError):
        op.invocation(profile, pin, 'page', fresh, confirmed=True)
    for bad in (dict(fresh, **{'--family':'items'}), dict(fresh, **{'--offset':-1}),
                dict(fresh, **{'--limit':101})):
        with pytest.raises(ValueError):
            op.invocation(profile, pin, 'page', bad, confirmed=True, show_private_json=True)


def test_profile_file_authoring_extension_and_run_preserve_exact_input_bytes(tmp_path, monkeypatch):
    tmp_path.chmod(0o700)
    stage, next_stage = 'request-inspection', 'reviewed-requests'
    values = _values(stage, tmp_path)
    source_path, source_pin = _save(tmp_path/'bindings.json', op.input_value(stage, values))
    source_raw = source_path.read_bytes()
    profile = op.create_preview(stage, source_path, source_pin, confirmed=True)
    pin = op.digest(profile)
    target = tmp_path/'profile.json'
    assert op.retain(op.create_preview, (stage, source_path, source_pin), target=target,
                     expected=pin, confirmed=True) == profile
    assert op.retain(op.create_preview, (stage, source_path, source_pin), target=target,
                     expected=pin, verify=True, confirmed=True) == profile
    profile_raw = target.read_bytes()
    if os.name == 'posix':
        assert target.stat().st_mode & 0o077 == 0
    additions = {name:value for name,value in _values(next_stage, tmp_path).items() if name not in values}
    extension_path, extension_pin = _save(tmp_path/'extension.json', op.input_value(next_stage, additions))
    args = (target, pin, next_stage, extension_path, extension_pin)
    extended = op.extend_preview(*args, confirmed=True)
    next_pin = op.digest(extended)
    next_path = tmp_path/'extended-profile.json'
    assert op.retain(op.extend_preview, args, target=next_path, expected=next_pin, confirmed=True) == extended
    assert target.read_bytes() == profile_raw and source_path.read_bytes() == source_raw
    seen = []
    monkeypatch.setattr(op.dispatcher, 'main', lambda argv: seen.append(argv) or 0)
    assert op.run(next_path, next_pin, 'result-preview', {}, confirmed=True) == 0
    assert seen == [op.invocation(extended, next_pin, 'result-preview', {}, confirmed=True)]
    assert target.read_bytes() == profile_raw
    assert next_path.read_bytes() == op.canonical(extended)
    with pytest.raises(ValueError):
        op.run(next_path, next_pin, 'result-preview', {})
    with pytest.raises(ValueError):
        op.run(next_path, '0'*64, 'result-preview', {}, confirmed=True)
    assert len(seen) == 1


def test_profile_refuses_output_overlap_and_nonprivate_inputs(tmp_path, monkeypatch):
    tmp_path.chmod(0o700)
    stage = 'request-inspection'
    profile = op.profile(stage, _values(stage, tmp_path))
    path, pin = _save(tmp_path/'profile.json', profile)
    seen = []
    monkeypatch.setattr(op.dispatcher, 'main', lambda argv: seen.append(argv) or 0)
    with pytest.raises(ValueError):
        op.run(path, pin, 'inspection-export',
               {'--output': str(path), '--expected-sha256': _pin('receipt')}, confirmed=True)
    if os.name == 'posix':
        path.chmod(0o644)
        with pytest.raises(ValueError):
            op.run(path, pin, 'inspection-preview', {}, confirmed=True)
        path.chmod(0o600)
    link = tmp_path/'linked.json'
    link.symlink_to(path)
    with pytest.raises(ValueError):
        op.run(link, pin, 'inspection-preview', {}, confirmed=True)
    assert not seen


def test_profile_cli_schema_and_description_never_print_binding_values(tmp_path, capsys):
    stage = 'question-package'
    assert op.main(['schema', '--stage', stage]) == 0
    output = capsys.readouterr().out
    assert '"source_fields"' in output and '"required_fresh_flags"' in output
    tmp_path.chmod(0o700)
    profile = op.profile(stage, _values(stage, tmp_path))
    path, pin = _save(tmp_path/'profile.json', profile)
    assert op.main(['describe', '--profile', str(path), '--profile-sha256', pin, '--confirm-local']) == 0
    output = capsys.readouterr().out
    assert pin in output and stage in output
    assert str(tmp_path) not in output
    with pytest.raises(SystemExit) as exc:
        op.main(['run', '--profile', str(path), '--profile-sha256', pin, '--local-operation', 'send'])
    assert exc.value.code == 2
    assert str(tmp_path) not in capsys.readouterr().err


def test_profile_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['manual-evidence-profile', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


@pytest.mark.parametrize('stage,operation', [
    (stage, operation) for stage, spec in op.STAGES.items() for operation in spec.operations
])
def test_profile_arguments_are_accepted_by_actual_original_parser(stage, operation, tmp_path, monkeypatch):
    # Exercise the original module's real argparse definition, stopping
    # immediately after a successful parse and before source IO. The
    # source-bound integration tests separately exercise actual replay.
    import argparse
    from importlib import import_module

    profile = op.profile(stage, _values(stage, tmp_path))
    fresh = _fresh(stage, operation, tmp_path)
    argv = op.invocation(profile, op.digest(profile), operation, fresh,
                         confirmed=True, show_private_json=op.requires_private_json(stage, operation))
    parse = argparse.ArgumentParser.parse_args
    captured = []

    class Parsed(Exception):
        pass

    def stop_after_parse(parser, args=None, namespace=None):
        value = parse(parser, args, namespace)
        captured.append(value)
        raise Parsed

    monkeypatch.setattr(argparse.ArgumentParser, 'parse_args', stop_after_parse)
    module = import_module(op.STAGES[stage].module)
    with pytest.raises(Parsed):
        module.main(argv[1:])
    assert len(captured) == 1
    parsed = captured[0]
    assert parsed.operation == operation
    assert parsed.confirm_local is True
    assert parsed.show_private_json is op.requires_private_json(stage, operation)
    for flag, value in {**profile['bindings'], **fresh}.items():
        actual = getattr(parsed, flag[2:].replace('-', '_'))
        assert (str(actual) if isinstance(actual, Path) else actual) == value


@pytest.mark.parametrize('stage', list(op.STAGES))
def test_offline_profile_worksheet_matches_exact_stage_source_fields(stage):
    from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_worksheet_operator as worksheet

    value = worksheet.worksheet(stage)
    source = op.fields(stage)
    assert value['new_source_binding_count'] == len(source)
    assert value['inherited_source_binding_count'] == 0
    assert value['total_source_binding_count'] == len(source)
    assert value['source_fields'] == [
        {'flag': field.name, 'kind': field.kind, 'choices': list(field.choices), 'value': None}
        for field in source.values()]
    assert value['parent_profile_bytes_sha256'] is None
    assert not value['source_values_included']
    assert not value['source_artifacts_verified']
    assert not value['local_confirmation_stored']
    assert not value['execution_authorized']
    assert value[worksheet.PIN] == worksheet.digest({k:v for k,v in value.items() if k != worksheet.PIN})


def test_offline_profile_extension_worksheet_omits_inherited_paths_and_values(tmp_path):
    from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_worksheet_operator as worksheet

    parent = op.profile('request-inspection', _values('request-inspection', tmp_path))
    parent_pin = op.digest(parent)
    stage = 'reviewed-requests'
    files, receipt, value = worksheet.project(stage, parent, parent_pin, worksheet.MAX_PACKAGE_BYTES)
    missing = set(op.fields(stage)) - set(op.fields(parent['stage']))
    assert {row['flag'] for row in value['source_fields']} == missing
    assert value['parent_stage'] == parent['stage']
    assert value['parent_profile_bytes_sha256'] == parent_pin
    assert value['inherited_source_binding_count'] == len(parent['bindings'])
    assert value['new_source_binding_count'] == len(missing)
    assert set(files) == set(worksheet.LIMITS)
    assert str(tmp_path).encode() not in files[worksheet.HTML]
    assert str(tmp_path).encode() not in files[worksheet.WORKSHEET]
    assert parent_pin.encode() in files[worksheet.WORKSHEET]
    assert b'connect-src \'none\'' in files[worksheet.HTML]
    assert b'form-action \'none\'' in files[worksheet.HTML]
    assert files[worksheet.HTML].count(b'</script>') == 2
    assert b'localStorage' not in files[worksheet.HTML]
    assert b'sessionStorage' not in files[worksheet.HTML]
    script = worksheet._script()
    import base64
    import json
    sha = base64.b64encode(sha256(script.encode('utf-8')).digest())
    assert b'sha256-' + sha in files[worksheet.HTML]
    payload = files[worksheet.HTML].split(b'<script type="application/json" id="worksheet-data">', 1)[1].split(b'</script>', 1)[0]
    assert json.loads(payload) == value
    assert receipt['authoritative_local_profile_validation_required']
    assert not receipt['source_values_included']
    assert worksheet.project(stage, parent, parent_pin, worksheet.MAX_PACKAGE_BYTES) == (files, receipt, value)
    with pytest.raises(ValueError):
        worksheet.project(stage, parent, parent_pin, 1)
    with pytest.raises(ValueError):
        worksheet.worksheet(parent['stage'], parent, parent_pin)
    with pytest.raises(ValueError):
        worksheet.worksheet(stage, parent, '0'*64)
    with pytest.raises(ValueError):
        worksheet.worksheet(stage, None, parent_pin)


def test_offline_profile_worksheet_private_retention_and_exact_parent_path_separation(tmp_path):
    from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_worksheet_operator as worksheet

    tmp_path.chmod(0o700)
    parent = op.profile('request-inspection', _values('request-inspection', tmp_path))
    parent_path, parent_pin = _save(tmp_path/'parent.json', parent)
    args = ('reviewed-requests', worksheet.MAX_PACKAGE_BYTES, parent_path, parent_pin)
    receipt = worksheet.preview(*args, confirmed=True)
    target = tmp_path/'worksheet'
    assert worksheet.retain(*args, target=target, expected=receipt[worksheet.PACKAGE_PIN], confirmed=True) == receipt
    assert worksheet.retain(*args, target=target, expected=receipt[worksheet.PACKAGE_PIN],
                            verify=True, confirmed=True) == receipt
    assert parent_path.read_bytes() == op.canonical(parent)
    assert set(path.name for path in target.iterdir()) == set(worksheet.LIMITS)
    with pytest.raises(ValueError):
        worksheet.preview(*args)
    with pytest.raises(ValueError):
        worksheet.retain(*args, target=tmp_path/'wrong', expected='0'*64, confirmed=True)
    with pytest.raises(ValueError):
        worksheet.retain(*args, target=tmp_path/'sources', expected=receipt[worksheet.PACKAGE_PIN], confirmed=True)
    with pytest.raises(ValueError):
        worksheet.retain(*args, target=target, expected=receipt[worksheet.PACKAGE_PIN], confirmed=True)


def test_offline_profile_worksheet_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['manual-evidence-profile-worksheet', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


@pytest.mark.parametrize('stage', list(op.STAGES))
def test_profile_invocation_order_independent_of_json_object_insertion(stage, tmp_path):
    import json

    original = op.profile(stage, _values(stage, tmp_path))
    restored = json.loads(op.canonical(original))
    reversed_keys = dict(original, bindings=dict(reversed(list(original['bindings'].items()))))
    pin = op.digest(original)
    operation = next(iter(op.STAGES[stage].operations))
    fresh = _fresh(stage, operation, tmp_path)
    controls = {'confirmed': True, 'show_private_json': op.requires_private_json(stage, operation)}
    args = op.invocation(original, pin, operation, fresh, **controls)
    assert op.invocation(restored, pin, operation, fresh, **controls) == args
    assert op.invocation(reversed_keys, pin, operation, fresh, **controls) == args
    assert args[2:2+len(original['bindings'])] == [
        name + '=' + str(original['bindings'][name]) for name in sorted(original['bindings'])]


def _history_values(stages, root):
    values = []
    for stage in stages:
        fields = _values(stage, root)
        if not values:
            value = op.profile(stage, fields)
        else:
            parent = values[-1]
            additions = {name: field for name, field in fields.items() if name not in parent['bindings']}
            value = op.extend(parent, op.digest(parent), stage, additions)
        values.append(value)
    return values, [op.digest(value) for value in values]


@pytest.mark.parametrize('stages', [
    ['evidence-plan-import'],
    ['returned-analysis-import'],
    ['request-inspection', 'reviewed-requests'],
    ['evidence-plan-import', 'return-intake', 'returned-analysis-import'],
    SINGLE_ANALYSIS_CHAIN,
    BATCH_CHAIN,
    COMPARISON_CHAIN,
    EVALUATION_CHAIN,
])
def test_profile_history_exact_complete_chain_and_text_free_denominators(stages, tmp_path):
    from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_history_operator as history

    values, pins = _history_values(stages, tmp_path)
    report = history.project(values, pins, _pin('history-index'))
    assert report['root_stage'] == stages[0]
    assert report['leaf_stage'] == stages[-1]
    assert report['root_profile_sha256'] == pins[0]
    assert report['leaf_profile_sha256'] == pins[-1]
    assert report['retained_profile_count'] == len(stages)
    assert report['verified_extension_count'] == len(stages)-1
    assert report['root_binding_count'] == len(values[0]['bindings'])
    assert report['leaf_binding_count'] == len(values[-1]['bindings'])
    assert report['new_bindings_after_root_count'] == len(values[-1]['bindings'])-len(values[0]['bindings'])
    assert report['root_without_parent_verified']
    assert report['every_declared_parent_link_reproduced']
    assert report['all_inherited_binding_values_preserved']
    assert all(report[field] is False for field in history.FALSE_FIELDS)
    previous = set()
    for ordinal, (value, row, pin) in enumerate(zip(values, report['profiles'], pins), 1):
        keys = set(value['bindings'])
        assert row['profile_ordinal'] == ordinal
        assert row['profile_bytes_sha256'] == pin
        assert row['parent_profile_bytes_sha256'] == (None if ordinal == 1 else pins[ordinal-2])
        assert row['inherited_binding_count'] == len(previous)
        assert row['new_binding_count'] == len(keys-previous)
        assert row['total_binding_count'] == len(keys)
        assert row['new_binding_flags'] == sorted(keys-previous)
        assert sum(row['new_binding_kind_counts'].values()) == len(keys-previous)
        assert sum(row['total_binding_kind_counts'].values()) == len(keys)
        assert row['all_inherited_binding_values_preserved']
        assert not row['operation_completion_verified']
        previous = keys
    expected_stages = [
        stage for stage in op.STAGES if set(op.fields(stages[-1])) < set(op.fields(stage))]
    assert [row['stage'] for row in report['compatible_strict_extensions']] == expected_stages
    assert report['compatible_strict_extension_count'] == len(expected_stages)
    for row in report['compatible_strict_extensions']:
        expected = set(op.fields(row['stage']))-previous
        assert row['additional_binding_count'] == len(expected)
        assert row['additional_binding_flags'] == sorted(expected)
        assert sum(row['additional_binding_kind_counts'].values()) == len(expected)
        assert not row['operation_completion_required_or_verified']
    encoded = history.canonical(report)
    assert str(tmp_path).encode() not in encoded
    for value in values:
        for name, binding in value['bindings'].items():
            if op.fields(value['stage'])[name].kind in ('path', 'pin', 'enum'):
                assert history.canonical(binding) not in encoded
    assert report == history.project(values, pins, _pin('history-index'))


@pytest.mark.parametrize('bad', [
    'empty', 'wrong_count', 'wrong_pin', 'duplicate_pin', 'missing_root',
    'missing_middle', 'reversed', 'wrong_parent', 'child_overrides_path',
    'child_overrides_digest', 'child_overrides_limit', 'child_overrides_kind',
    'same_stage', 'rollback', 'root_has_parent', 'authorizing', 'invalid_index_pin',
])
def test_profile_history_refuses_detached_or_modified_extensions(tmp_path, bad):
    from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_history_operator as history

    stages = ['request-inspection', 'reviewed-requests', 'collection-package']
    values, pins = _history_values(stages, tmp_path)
    index_pin = _pin('history-index')
    if bad == 'empty':
        values, pins = [], []
    elif bad == 'wrong_count':
        pins.pop()
    elif bad == 'wrong_pin':
        pins[1] = '0'*64
    elif bad == 'duplicate_pin':
        pins[1] = pins[0]
    elif bad == 'missing_root':
        values, pins = values[1:], pins[1:]
    elif bad == 'missing_middle':
        values.pop(1)
        pins.pop(1)
    elif bad == 'reversed':
        values.reverse()
        pins.reverse()
    elif bad == 'wrong_parent':
        values[1]['parent_profile_bytes_sha256'] = '0'*64
        pins[1] = op.digest(values[1])
    elif bad.startswith('child_overrides_'):
        kind = {'path':'path', 'digest':'pin', 'limit':'positive_int', 'kind':'enum'}[bad.split('_')[-1]]
        field = next(field for field in op.fields(stages[0]).values() if field.kind == kind)
        replacement = {'path': str(tmp_path/'other'), 'pin': _pin('other-source'),
                       'positive_int': 123, 'enum': 'human_decision'}[kind]
        values[1]['bindings'][field.name] = replacement
        pins[1] = op.digest(values[1])
        # Preserve subsequent parent links so failure specifically checks
        # exact inherited values, not just missing ancestry.
        additions = {name: value for name, value in values[2]['bindings'].items()
                     if name not in values[1]['bindings']}
        values[2] = op.extend(values[1], pins[1], stages[2], additions)
        pins[2] = op.digest(values[2])
    elif bad == 'same_stage':
        values[1] = op.profile(stages[0], values[0]['bindings'], pins[0])
        pins[1] = op.digest(values[1])
    elif bad == 'rollback':
        values[2] = op.profile(stages[0], values[0]['bindings'], pins[1])
        pins[2] = op.digest(values[2])
    elif bad == 'root_has_parent':
        values[0]['parent_profile_bytes_sha256'] = '0'*64
        pins[0] = op.digest(values[0])
    elif bad == 'authorizing':
        values[1]['execution_authorized'] = True
        pins[1] = op.digest(values[1])
    elif bad == 'invalid_index_pin':
        index_pin = 'invalid'
    with pytest.raises(ValueError):
        history.project(values, pins, index_pin)


def test_profile_history_private_index_replay_retention_and_pages(tmp_path):
    from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_history_operator as history

    tmp_path.chmod(0o700)
    stages = ['evidence-plan-import', 'request-inspection', 'reviewed-requests']
    values, pins = _history_values(stages, tmp_path)
    entries = [_save(tmp_path/('profile-%02d.json' % i), value) for i, value in enumerate(values, 1)]
    assert [pin for _,pin in entries] == pins
    index = history.index(entries)
    index_path, index_pin = _save(tmp_path/'history-index.json', index)
    original_bytes = {path: path.read_bytes() for path, _ in entries}
    original_bytes[index_path] = index_path.read_bytes()
    report = history.preview(index_path, index_pin, confirmed=True)
    assert report == history.project(values, pins, index_pin)
    target = tmp_path/'retained-history.json'
    assert history.retain(index_path, index_pin, target=target, expected=report[history.PIN], confirmed=True) == report
    assert history.retain(index_path, index_pin, target=target, expected=report[history.PIN],
                          verify=True, confirmed=True) == report
    assert target.read_bytes() == history.canonical(report)
    for path, raw in original_bytes.items():
        assert path.read_bytes() == raw
    for family in ('profiles', 'compatible_strict_extensions'):
        page = history.page(report, report[history.PIN], family, 0, 1)
        assert page['rows'] == report[family][:1]
        assert page['next_offset'] == (1 if len(report[family]) > 1 else None)
        assert page['original_row_count'] == len(report[family])
        assert page['retained_profile_count'] == 3
        assert page['verified_extension_count'] == 2
        assert page['leaf_binding_count'] == report['leaf_binding_count']
        assert str(tmp_path).encode() not in history.canonical(page)
        empty = history.page(report, report[history.PIN], family, len(report[family]), 1)
        assert empty['rows'] == [] and empty['next_offset'] is None
        with pytest.raises(ValueError):
            history.page(report, report[history.PIN], family, 0, history.MAX_PROFILES+1)
        with pytest.raises(ValueError):
            history.page(report, '0'*64, family, 0, 1)
    with pytest.raises(ValueError):
        history.preview(index_path, index_pin)
    with pytest.raises(ValueError):
        history.preview(index_path, '0'*64, confirmed=True)
    with pytest.raises(ValueError):
        history.retain(index_path, index_pin, target=entries[0][0], expected=report[history.PIN],
                       confirmed=True)
    with pytest.raises(ValueError):
        history.retain(index_path, index_pin, target=tmp_path/'sources', expected=report[history.PIN],
                       confirmed=True)
    with pytest.raises(ValueError):
        history.retain(index_path, index_pin, target=target, expected=report[history.PIN], confirmed=True)
    entries[1][0].write_bytes(b'changed')
    with pytest.raises(ValueError):
        history.preview(index_path, index_pin, confirmed=True)


@pytest.mark.parametrize('bad', ['duplicate_path', 'duplicate_pin', 'nested_path', 'relative_path',
                                 'wrong_ordinal', 'extra_field', 'wrong_index_pin', 'too_many'])
def test_profile_history_index_rejects_noncanonical_or_overlapping_population(tmp_path, bad):
    from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_history_operator as history

    entries = [(tmp_path/'one.json', _pin('one')), (tmp_path/'two.json', _pin('two'))]
    index = history.index(entries)
    if bad == 'duplicate_path':
        index['profiles'][1]['profile_path'] = index['profiles'][0]['profile_path']
    elif bad == 'duplicate_pin':
        index['profiles'][1]['profile_bytes_sha256'] = index['profiles'][0]['profile_bytes_sha256']
    elif bad == 'nested_path':
        index['profiles'][1]['profile_path'] = str(entries[0][0]/'nested')
    elif bad == 'relative_path':
        index['profiles'][1]['profile_path'] = 'relative.json'
    elif bad == 'wrong_ordinal':
        index['profiles'][1]['ordinal'] = 1
    elif bad == 'extra_field':
        index['profiles'][1]['confirmed'] = True
    elif bad == 'too_many':
        index['profiles'] *= history.MAX_PROFILES
    pin = '0'*64 if bad == 'wrong_index_pin' else history.digest(index)
    with pytest.raises(ValueError):
        history.validate_index(index, pin)


def test_profile_history_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['manual-evidence-profile-history', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


def test_profile_comparison_branch_preserves_shared_question_context(tmp_path):
    parent = op.profile('question-package', _values('question-package', tmp_path))
    parent_pin = op.digest(parent)
    children = {}
    for stage in ('returned-analysis-import', 'returned-comparison'):
        new = {name: value for name, value in _values(stage, tmp_path).items()
               if name not in parent['bindings']}
        child = op.extend(parent, parent_pin, stage, new)
        assert child['parent_profile_bytes_sha256'] == parent_pin
        assert all(child['bindings'][name] == value for name, value in parent['bindings'].items())
        children[stage] = child
    first, second = children.values()
    assert '--raw-analysis-response' in first['bindings']
    assert '--raw-analysis-response' not in second['bindings']
    assert '--returned-analysis-index' in second['bindings']
    assert '--returned-analysis-index' not in first['bindings']
    for original, target in ((first, second), (second, first)):
        new = {name: value for name, value in target['bindings'].items()
               if name not in original['bindings']}
        with pytest.raises(ValueError):
            op.extend(original, op.digest(original), target['stage'], new)


@pytest.mark.parametrize('family', op.PAGE_FAMILIES['returned-comparison'])
def test_profile_comparison_all_page_families_require_fresh_disclosure(tmp_path, family):
    value = op.profile('returned-comparison', _values('returned-comparison', tmp_path))
    pin = op.digest(value)
    fresh = {'--comparison-sha256': _pin('comparison'), '--family': family}
    argv = op.invocation(value, pin, 'page', fresh, confirmed=True, show_private_json=True)
    assert '--family='+family in argv
    assert '--show-private-json' in argv
    with pytest.raises(ValueError):
        op.invocation(value, pin, 'page', fresh, confirmed=True)
    for invalid in ('items', 'requests', 'exact_repeated_claim_groups'):
        with pytest.raises(ValueError):
            op.invocation(value, pin, 'page', dict(fresh, **{'--family': invalid}),
                          confirmed=True, show_private_json=True)


@pytest.mark.parametrize('bad', [
    [], ['Q000'], ['Q051'], ['Q001', 'Q001'], ['Q002', 'Q001'], ['Q01'], ['Q００１'],
    ['Q001', 2], ['B001'], ['--confirm-local'], 'Q001',
])
def test_profile_review_scope_refuses_invalid_question_aliases(tmp_path, bad):
    stage = 'comparison-review-scope'
    value = op.profile(stage, _values(stage, tmp_path))
    with pytest.raises(ValueError):
        op.invocation(value, op.digest(value), 'scope-preview', {'--question': bad}, confirmed=True)


def test_profile_review_declaration_disallows_private_reason_stdout(tmp_path):
    stage = 'comparison-review-inspection'
    value = op.profile(stage, _values(stage, tmp_path))
    fresh = _fresh(stage, 'declaration-preview', tmp_path)
    argv = op.invocation(value, op.digest(value), 'declaration-preview', fresh, confirmed=True)
    assert '--show-private-json' not in argv
    with pytest.raises(ValueError):
        op.invocation(value, op.digest(value), 'declaration-preview', fresh,
                      confirmed=True, show_private_json=True)


@pytest.fixture
def branched_profile_material(tmp_path):
    root = op.profile('question-package', _values('question-package', tmp_path))
    values = [root]

    def child(parent, stage, overrides=None):
        more = {name: value for name, value in _values(stage, tmp_path).items()
                if name not in parent['bindings']}
        more.update(overrides or {})
        value = op.extend(parent, op.digest(parent), stage, more)
        values.append(value)
        return value

    child(root, 'returned-analysis-import')
    child(root, 'returned-analysis-import', {
        '--raw-analysis-response': str(tmp_path/'sources'/'second-raw.json'),
        '--raw-analysis-response-sha256': _pin('second-raw'),
    })
    comparison = child(root, 'returned-comparison')
    scope = child(comparison, 'comparison-review-scope')
    child(scope, 'comparison-review-inspection')
    return values, [op.digest(value) for value in values]


def test_profile_tree_exact_sibling_edges_and_binding_memberships(branched_profile_material, tmp_path):
    from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_tree_operator as tree

    values, pins = branched_profile_material
    report = tree.project(values, pins, _pin('tree-index'))
    assert report['root_profile_sha256'] == pins[0]
    assert report['root_stage'] == 'question-package'
    assert report['supplied_profile_count'] == 6
    assert report['verified_extension_count'] == 5
    assert report['supplied_leaf_count'] == 3
    assert report['supplied_branch_point_count'] == 1
    assert report['distinct_supplied_stage_count'] == 5
    assert report['maximum_depth_from_root'] == 3
    assert [row['parent_profile_ordinal'] for row in report['profiles']] == [None, 1, 1, 1, 4, 5]
    assert [row['depth_from_root'] for row in report['profiles']] == [0, 1, 1, 1, 2, 3]
    assert [row['profile_ordinal'] for row in report['leaves']] == [2, 3, 6]
    assert report['leaves'][-1]['ancestor_profile_ordinals'] == [1, 4, 5]
    branch = report['branch_points'][0]
    assert branch['child_profile_ordinals'] == [2, 3, 4]
    assert branch['child_stages'] == ['returned-analysis-import', 'returned-analysis-import',
                                      'returned-comparison']
    sets = [{(name, type(binding), binding) for name, binding in value['bindings'].items()}
            for value in values]
    assert report['distinct_exact_binding_identity_count'] == len(set.union(*sets))
    assert report['binding_membership_count'] == sum(map(len, sets))
    assert report['repeated_binding_membership_count'] == sum(map(len, sets))-len(set.union(*sets))
    assert branch['shared_exact_binding_identity_count_across_children'] == len(set.intersection(*sets[1:4]))
    assert branch['distinct_child_binding_identity_count'] == len(set.union(*sets[1:4]))
    assert branch['child_binding_membership_count'] == sum(map(len, sets[1:4]))
    stage = next(row for row in report['stage_counts'] if row['stage'] == 'returned-analysis-import')
    assert stage['supplied_profile_count'] == 2 and stage['profile_ordinals'] == [2, 3]
    assert all(report[field] is False for field in tree.FALSE_FIELDS)
    assert report['same_stage_siblings_retained_separately']
    assert report['every_supplied_parent_edge_reproduced']
    encoded = tree.canonical(report)
    assert str(tmp_path).encode() not in encoded
    for value in values:
        for name, binding in value['bindings'].items():
            if op.fields(value['stage'])[name].kind in ('path', 'pin', 'enum'):
                assert tree.canonical(binding) not in encoded
    assert report == tree.project(values, pins, _pin('tree-index'))


@pytest.mark.parametrize('bad', [
    'missing_root', 'missing_ancestor', 'wrong_order', 'second_root', 'wrong_pin',
    'duplicate_pin', 'wrong_parent', 'sibling_reparent', 'inherited_value_changed',
    'authorizing', 'invalid_index', 'empty', 'wrong_count',
])
def test_profile_tree_refuses_detached_or_modified_parent_edges(branched_profile_material, bad, tmp_path):
    from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_tree_operator as tree

    values, pins = branched_profile_material
    index_pin = _pin('tree-index')
    if bad == 'missing_root':
        values, pins = values[1:], pins[1:]
    elif bad == 'missing_ancestor':
        values.pop(3); pins.pop(3)
    elif bad == 'wrong_order':
        values[3], values[4] = values[4], values[3]
        pins[3], pins[4] = pins[4], pins[3]
    elif bad == 'second_root':
        values[1] = op.profile(values[1]['stage'], values[1]['bindings'])
        pins[1] = op.digest(values[1])
    elif bad == 'wrong_pin':
        pins[1] = '0'*64
    elif bad == 'duplicate_pin':
        pins[2] = pins[1]
    elif bad == 'wrong_parent':
        values[1]['parent_profile_bytes_sha256'] = '0'*64
        pins[1] = op.digest(values[1])
    elif bad == 'sibling_reparent':
        values[2]['parent_profile_bytes_sha256'] = pins[1]
        pins[2] = op.digest(values[2])
    elif bad == 'inherited_value_changed':
        inherited = next(name for name, field in op.fields(values[0]['stage']).items() if field.kind == 'path')
        values[1]['bindings'][inherited] = str(tmp_path/'other-source')
        pins[1] = op.digest(values[1])
    elif bad == 'authorizing':
        values[1]['execution_authorized'] = True
        pins[1] = op.digest(values[1])
    elif bad == 'invalid_index':
        index_pin = 'invalid'
    elif bad == 'empty':
        values, pins = [], []
    elif bad == 'wrong_count':
        pins.pop()
    with pytest.raises(ValueError):
        tree.project(values, pins, index_pin)


def test_profile_tree_retained_index_replay_pages_and_tamper(branched_profile_material, tmp_path):
    from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_tree_operator as tree

    tmp_path.chmod(0o700)
    values, pins = branched_profile_material
    entries = [_save(tmp_path/('profile-%02d.json' % i), value) for i, value in enumerate(values, 1)]
    assert [pin for _,pin in entries] == pins
    index_path, index_pin = _save(tmp_path/'index.json', tree.index(entries))
    report = tree.preview(index_path, index_pin, confirmed=True)
    assert report == tree.project(values, pins, index_pin)
    target = tmp_path/'tree.json'
    assert tree.retain(index_path, index_pin, target=target, expected=report[tree.PIN], confirmed=True) == report
    assert tree.retain(index_path, index_pin, target=target, expected=report[tree.PIN],
                       verify=True, confirmed=True) == report
    for family in tree.FAMILIES:
        page = tree.page(report, report[tree.PIN], family, 0, 1)
        assert page['rows'] == report[family][:1]
        assert page['supplied_profile_count'] == 6
        assert page['supplied_leaf_count'] == 3
        assert page['original_row_count'] == len(report[family])
        assert page['next_offset'] == (1 if len(report[family]) > 1 else None)
        assert str(tmp_path).encode() not in tree.canonical(page)
        empty = tree.page(report, report[tree.PIN], family, len(report[family]), 1)
        assert empty['rows'] == [] and empty['next_offset'] is None
        with pytest.raises(ValueError):
            tree.page(report, '0'*64, family, 0, 1)
        with pytest.raises(ValueError):
            tree.page(report, report[tree.PIN], family, 0, tree.MAX_PROFILES+1)
    with pytest.raises(ValueError):
        tree.preview(index_path, index_pin)
    with pytest.raises(ValueError):
        tree.retain(index_path, index_pin, target=entries[0][0], expected=report[tree.PIN], confirmed=True)
    with pytest.raises(ValueError):
        tree.retain(index_path, index_pin, target=tmp_path/'sources', expected=report[tree.PIN], confirmed=True)
    for path in (entries[1][0], index_path):
        old = path.read_bytes()
        path.write_bytes(old+b' ')
        try:
            with pytest.raises(ValueError):
                tree.preview(index_path, index_pin, confirmed=True)
        finally:
            path.write_bytes(old)


@pytest.mark.parametrize('bad', ['duplicate_path', 'duplicate_pin', 'nested_path', 'wrong_ordinal',
                                 'wrong_index_pin', 'too_many', 'extra_field'])
def test_profile_tree_index_rejects_noncanonical_entries(tmp_path, bad):
    from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_tree_operator as tree

    index = tree.index([(tmp_path/'one.json', _pin('one')), (tmp_path/'two.json', _pin('two'))])
    first, second = index['profiles']
    if bad == 'duplicate_path':
        second['profile_path'] = first['profile_path']
    elif bad == 'duplicate_pin':
        second['profile_bytes_sha256'] = first['profile_bytes_sha256']
    elif bad == 'nested_path':
        second['profile_path'] = first['profile_path']+'/nested'
    elif bad == 'wrong_ordinal':
        second['ordinal'] = 1
    elif bad == 'too_many':
        index['profiles'] *= tree.MAX_PROFILES
    elif bad == 'extra_field':
        second['execution_authorized'] = True
    pin = '0'*64 if bad == 'wrong_index_pin' else tree.digest(index)
    with pytest.raises(ValueError):
        tree.validate_index(index, pin)


def test_profile_tree_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['manual-evidence-profile-tree', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


@pytest.mark.parametrize('bad', [
    [], ['B000-Q001-C01'], ['B007-Q001-C01'], ['B001-Q000-C01'], ['B001-Q051-C01'],
    ['B001-Q001-C00'], ['B001-Q001-C06'], ['B001-Q001-C01', 'B001-Q001-C01'],
    ['B002-Q001-C01', 'B001-Q001-C01'], ['B００１-Q001-C01'], ['--confirm-local'], [None],
])
def test_reviewed_evaluation_profile_rejects_invalid_fresh_claim_aliases(tmp_path, bad):
    stage = 'reviewed-evaluation-scope'
    value = op.profile(stage, _values(stage, tmp_path))
    fresh = {'--claim': bad, '--mode': 'metadata_only',
             '--evaluation-task': 'identify_missing_verification'}
    with pytest.raises(ValueError):
        op.invocation(value, op.digest(value), 'scope-preview', fresh, confirmed=True)


@pytest.mark.parametrize('mode', ['metadata_only', 'claim_and_exact_quotes'])
@pytest.mark.parametrize('task', ['identify_missing_verification', 'propose_independent_source_check',
                                  'assess_limits_of_supplied_evidence'])
def test_reviewed_evaluation_profile_fresh_scope_purpose_is_never_stored(tmp_path, mode, task):
    stage = 'reviewed-evaluation-scope'
    value = op.profile(stage, _values(stage, tmp_path))
    fresh = {'--claim': ['B001-Q001-C01'], '--mode': mode, '--evaluation-task': task}
    pin = op.digest(value)
    argv = op.invocation(value, pin, 'scope-preview', fresh, confirmed=True)
    assert '--mode='+mode in argv and '--evaluation-task='+task in argv
    assert '--claim=B001-Q001-C01' in argv
    assert not set(fresh) & set(value['bindings'])
    assert op.digest(value) == pin
    for name in ('--mode', '--evaluation-task'):
        bad = dict(fresh, **{name:'approve_and_execute'})
        with pytest.raises(ValueError):
            op.invocation(value, pin, 'scope-preview', bad, confirmed=True)


def test_reviewed_evaluation_roster_profile_requires_fresh_disclosure(tmp_path):
    stage = 'reviewed-evaluation-scope'
    value = op.profile(stage, _values(stage, tmp_path))
    pin = op.digest(value)
    with pytest.raises(ValueError):
        op.invocation(value, pin, 'roster', {}, confirmed=True)
    argv = op.invocation(value, pin, 'roster', {}, confirmed=True, show_private_json=True)
    assert '--show-private-json' in argv
    assert op.schema(stage)['operations']['roster']['explicit_private_json_required']


def test_batch_profile_index_cannot_print_private_paths_or_inherit_comparison_branch(tmp_path):
    stage = 'returned-analysis-batch'
    value = op.profile(stage, _values(stage, tmp_path))
    fresh = _fresh(stage, 'index-preview', tmp_path)
    pin = op.digest(value)
    assert '--retained-analysis-batch='+fresh['--retained-analysis-batch'] in op.invocation(
        value, pin, 'index-preview', fresh, confirmed=True)
    with pytest.raises(ValueError):
        op.invocation(value, pin, 'index-preview', fresh, confirmed=True, show_private_json=True)
    comparison = _values('returned-comparison', tmp_path)
    additions = {name: binding for name,binding in comparison.items() if name not in value['bindings']}
    with pytest.raises(ValueError):
        op.extend(value, pin, 'returned-comparison', additions)


@pytest.mark.parametrize('family', op.PAGE_FAMILIES['reviewed-evaluation-import'])
def test_reviewed_evaluation_import_profile_all_pages_are_explicit(tmp_path, family):
    stage = 'reviewed-evaluation-import'
    value = op.profile(stage, _values(stage, tmp_path))
    pin = op.digest(value)
    fresh = {'--validation-sha256': _pin('evaluation'), '--family': family}
    assert '--family='+family in op.invocation(value, pin, 'page', fresh,
                                                confirmed=True, show_private_json=True)
    with pytest.raises(ValueError):
        op.invocation(value, pin, 'page', fresh, confirmed=True)
    for wrong in ('questions', 'exact_claim_groups', 'exact_repeated_request_groups'):
        with pytest.raises(ValueError):
            op.invocation(value, pin, 'page', dict(fresh, **{'--family':wrong}),
                          confirmed=True, show_private_json=True)


@pytest.mark.parametrize('stage,local_operation', [
    (stage, name) for stage, spec in op.STAGES.items() for name in spec.operations
])
def test_operation_controls_exact_contract_for_every_allowlisted_operation(stage, local_operation, tmp_path):
    from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operation_operator as operation

    value = op.profile(stage, _values(stage, tmp_path))
    pin = op.digest(value)
    fresh = _fresh(stage, local_operation, tmp_path)
    blank = operation.worksheet(value, pin, local_operation)
    policy = op.schema(stage)['operations'][local_operation]
    assert blank['profile_bytes_sha256'] == pin
    assert blank['stage'] == stage
    assert blank['local_operation'] == local_operation
    assert blank['source_binding_count'] == len(value['bindings'])
    assert [row['flag'] for row in blank['fresh_fields'] if row['required']] == policy['required_fresh_flags']
    assert [row['flag'] for row in blank['fresh_fields'] if not row['required']] == policy['optional_fresh_flags']
    assert all(row['value'] is None for row in blank['fresh_fields'])
    assert all(blank[field] is False for field in operation.FALSE_FIELDS)
    assert blank['explicit_private_json_required_at_invocation'] is op.requires_private_json(stage, local_operation)
    for row in blank['fresh_fields']:
        field = op.FRESH_FIELDS[row['flag']]
        assert row['kind'] == field.kind
        assert row['choices'] == list(op.PAGE_FAMILIES[stage] if field.name == '--family' else field.choices)
    controls = operation.controls(value, pin, local_operation, fresh)
    controls_pin = operation.digest(controls)
    assert set(controls) == {'format', 'profile_bytes_sha256', 'stage', 'local_operation',
                             'worksheet_sha256', 'fresh'}
    assert controls['fresh'] == fresh
    assert controls['worksheet_sha256'] == blank[operation.WORKSHEET_PIN]
    assert operation.validate_controls(value, pin, local_operation, controls, controls_pin) == fresh
    report = operation.project(value, pin, local_operation, controls, controls_pin)
    assert report['private_controls_bytes_sha256'] == controls_pin
    assert report['supplied_fresh_flags'] == sorted(fresh)
    assert report['supplied_required_field_count'] == len(policy['required_fresh_flags'])
    assert report['supplied_optional_field_count'] == 0
    assert report['omitted_optional_field_count'] == len(policy['optional_fresh_flags'])
    assert all(report[field] is False for field in operation.FALSE_FIELDS)
    assert report['underlying_operator_validation_still_required']
    assert report[operation.PIN] == operation.digest({k:v for k,v in report.items() if k != operation.PIN})
    assert str(tmp_path).encode() not in operation.canonical(blank)
    assert str(tmp_path).encode() not in operation.canonical(report)
    for flag in ('--confirm-local', '--show-private-json'):
        assert flag not in controls['fresh']
        assert flag not in [row['flag'] for row in blank['fresh_fields']]
    assert operation.project(value, pin, local_operation, controls, controls_pin) == report


@pytest.mark.parametrize('bad', [
    'profile_pin', 'controls_pin', 'wrong_operation', 'wrong_stage', 'wrong_worksheet',
    'missing_required', 'extra_field', 'source_override', 'stored_confirmation',
    'stored_disclosure', 'wrong_kind', 'wrong_page_family', 'noncanonical_path',
    'invalid_output_pin', 'authorizing',
])
def test_operation_control_file_refuses_detached_or_authorizing_input(tmp_path, bad):
    from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operation_operator as operation

    stage, local_operation = 'returned-comparison', 'export'
    if bad == 'wrong_page_family':
        local_operation = 'page'
    value = op.profile(stage, _values(stage, tmp_path))
    pin = op.digest(value)
    supplied = operation.controls(value, pin, local_operation, _fresh(stage, local_operation, tmp_path))
    supplied_pin = operation.digest(supplied)
    if bad == 'profile_pin':
        pin = '0'*64
    elif bad == 'controls_pin':
        supplied_pin = '0'*64
    elif bad == 'wrong_operation':
        supplied['local_operation'] = 'verify'
    elif bad == 'wrong_stage':
        supplied['stage'] = 'returned-analysis-import'
    elif bad == 'wrong_worksheet':
        supplied['worksheet_sha256'] = '0'*64
    elif bad == 'missing_required':
        supplied['fresh'].pop('--output')
    elif bad == 'extra_field':
        supplied['fresh']['--unknown'] = 'unexpected'
    elif bad == 'source_override':
        name = next(iter(value['bindings']))
        supplied['fresh'][name] = value['bindings'][name]
    elif bad == 'stored_confirmation':
        supplied['fresh']['--confirm-local'] = True
    elif bad == 'stored_disclosure':
        supplied['fresh']['--show-private-json'] = True
    elif bad == 'wrong_kind':
        supplied['fresh']['--output'] = True
    elif bad == 'wrong_page_family':
        supplied['fresh']['--family'] = 'exact_repeated_request_groups'
    elif bad == 'noncanonical_path':
        supplied['fresh']['--output'] = 'relative.json'
    elif bad == 'invalid_output_pin':
        supplied['fresh']['--expected-sha256'] = 'invalid'
    elif bad == 'authorizing':
        supplied['execution_authorized'] = True
    if bad != 'controls_pin':
        supplied_pin = operation.digest(supplied)
    with pytest.raises(ValueError):
        operation.project(value, pin, local_operation, supplied, supplied_pin)


def test_operation_controls_optional_zero_offset_and_exact_page_disclosure(tmp_path):
    from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operation_operator as operation

    stage = 'reviewed-evaluation-import'
    value = op.profile(stage, _values(stage, tmp_path))
    pin = op.digest(value)
    fresh = {'--validation-sha256': _pin('validation'), '--family': 'items',
             '--offset': 0, '--limit': 1}
    supplied = operation.controls(value, pin, 'page', fresh)
    report = operation.project(value, pin, 'page', supplied, operation.digest(supplied))
    assert supplied['fresh']['--offset'] == 0
    assert report['supplied_optional_field_count'] == 2
    assert report['omitted_optional_field_count'] == 0
    assert report['explicit_private_json_required_at_invocation']
    assert not report['disclosure_permission_stored']
    for name, invalid in (('--offset', -1), ('--offset', True), ('--limit', 0), ('--limit', 101)):
        with pytest.raises(ValueError):
            operation.controls(value, pin, 'page', dict(fresh, **{name: invalid}))


def test_operation_preflight_and_fresh_dispatch_exact_once(tmp_path, monkeypatch):
    from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operation_operator as operation

    tmp_path.chmod(0o700)
    stage, name = 'reviewed-evaluation-import', 'page'
    value = op.profile(stage, _values(stage, tmp_path))
    path, pin = _save(tmp_path/'profile.json', value)
    fresh = {'--validation-sha256': _pin('validation'), '--family': 'claims', '--offset': 0}
    supplied = operation.controls(value, pin, name, fresh)
    controls_path, controls_pin = _save(tmp_path/'controls.json', supplied)
    args = (path, pin, name, controls_path, controls_pin)
    calls = []

    def dispatch(argv):
        calls.append(argv)
        return 17

    monkeypatch.setattr(op.dispatcher, 'main', dispatch)
    report = operation.preview(*args, confirmed=True)
    preflight_pin = report[operation.PIN]
    target = tmp_path/'preflight.json'
    assert operation.retain(*args, target=target, expected=preflight_pin, confirmed=True) == report
    assert operation.retain(*args, target=target, expected=preflight_pin, verify=True, confirmed=True) == report
    assert not calls
    assert target.read_bytes() == operation.canonical(report)
    with pytest.raises(ValueError):
        operation.preview(*args)
    with pytest.raises(ValueError):
        operation.run(*args, preflight_pin, confirmed=False, show_private_json=True)
    with pytest.raises(ValueError):
        operation.run(*args, preflight_pin, confirmed=True)
    with pytest.raises(ValueError):
        operation.run(*args, '0'*64, confirmed=True, show_private_json=True)
    assert not calls
    assert operation.run(*args, preflight_pin, confirmed=True, show_private_json=True) == 17
    assert calls == [op.invocation(value, pin, name, fresh, confirmed=True, show_private_json=True)]
    assert path.read_bytes() == op.canonical(value)
    assert controls_path.read_bytes() == op.canonical(supplied)
    for artifact in (path, controls_path):
        old = artifact.read_bytes()
        artifact.write_bytes(old+b' ')
        try:
            with pytest.raises(ValueError):
                operation.run(*args, preflight_pin, confirmed=True, show_private_json=True)
        finally:
            artifact.write_bytes(old)
    assert len(calls) == 1


def test_operation_runner_refuses_control_file_or_report_overlaps_and_disallowed_disclosure(tmp_path, monkeypatch):
    from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operation_operator as operation

    tmp_path.chmod(0o700)
    stage, name = 'comparison-review-inspection', 'declaration-export'
    value = op.profile(stage, _values(stage, tmp_path))
    path, pin = _save(tmp_path/'profile.json', value)
    controls_path = tmp_path/'controls.json'
    fresh = _fresh(stage, name, tmp_path)
    fresh['--output'] = str(controls_path)
    supplied = operation.controls(value, pin, name, fresh)
    _, controls_pin = _save(controls_path, supplied)
    args = (path, pin, name, controls_path, controls_pin)
    with pytest.raises(ValueError):
        operation.preview(*args, confirmed=True)
    fresh['--output'] = str(tmp_path/'output.json')
    supplied = operation.controls(value, pin, name, fresh)
    _, controls_pin = _save(controls_path, supplied)
    args = (path, pin, name, controls_path, controls_pin)
    report = operation.preview(*args, confirmed=True)
    preflight_pin = report[operation.PIN]
    for target in (path, controls_path, tmp_path/'sources', Path(fresh['--output'])):
        with pytest.raises(ValueError):
            operation.retain(*args, target=target, expected=preflight_pin, confirmed=True)
    calls = []
    monkeypatch.setattr(op.dispatcher, 'main', lambda argv: calls.append(argv))
    with pytest.raises(ValueError):
        operation.run(*args, preflight_pin, confirmed=True, show_private_json=True)
    assert not calls


def test_operation_worksheet_package_exact_private_contract_and_retention(tmp_path):
    from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operation_worksheet_operator as worksheet

    import base64
    import json

    tmp_path.chmod(0o700)
    value = op.profile('reviewed-evaluation-scope', _values('reviewed-evaluation-scope', tmp_path))
    path, pin = _save(tmp_path/'profile.json', value)
    local_operation = 'scope-export'
    args = (path, pin, local_operation, worksheet.MAX_PACKAGE_BYTES)
    files, receipt = worksheet.project(value, pin, local_operation, worksheet.MAX_PACKAGE_BYTES)
    blank = json.loads(files[worksheet.WORKSHEET])
    assert blank == worksheet.operation.worksheet(value, pin, local_operation)
    assert receipt['worksheet_sha256'] == blank[worksheet.operation.WORKSHEET_PIN]
    html = files[worksheet.HTML]
    assert b'connect-src \'none\'' in html and b'form-action \'none\'' in html
    assert b'localStorage' not in html and b'sessionStorage' not in html
    assert str(tmp_path).encode() not in html
    assert str(tmp_path).encode() not in files[worksheet.WORKSHEET]
    assert html.count(b'</script>') == 2
    script_hash = base64.b64encode(sha256(worksheet._script().encode('utf-8')).digest())
    assert b'sha256-' + script_hash in html
    embedded = html.split(b'<script type="application/json" id="worksheet-data">', 1)[1].split(b'</script>', 1)[0]
    assert json.loads(embedded) == blank
    assert worksheet.preview(*args, confirmed=True) == receipt
    output = tmp_path/'worksheet'
    assert worksheet.retain(*args, target=output, expected=receipt[worksheet.PIN], confirmed=True) == receipt
    assert worksheet.retain(*args, target=output, expected=receipt[worksheet.PIN],
                            verify=True, confirmed=True) == receipt
    assert set(p.name for p in output.iterdir()) == set(worksheet.LIMITS)
    for name, raw in files.items():
        assert (output/name).read_bytes() == raw
    with pytest.raises(ValueError):
        worksheet.preview(*args)
    with pytest.raises(ValueError):
        worksheet.preview(*args[:-1], 1, confirmed=True)
    with pytest.raises(ValueError):
        worksheet.retain(*args, target=tmp_path/'sources', expected=receipt[worksheet.PIN], confirmed=True)
    raw = (output/worksheet.WORKSHEET).read_bytes()
    (output/worksheet.WORKSHEET).write_bytes(raw+b' ')
    with pytest.raises(ValueError):
        worksheet.retain(*args, target=output, expected=receipt[worksheet.PIN], verify=True, confirmed=True)


@pytest.mark.parametrize('route', ['manual-evidence-profile-operation', 'manual-evidence-profile-operation-worksheet'])
def test_private_operation_control_routes_dispatch_help(route, capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main([route, '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


def test_profile_catalog_complete_pair_partition_and_transitive_reduction():
    from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_catalog_operator as catalog

    result = catalog.catalog()
    fields = {stage: op.fields(stage) for stage in op.STAGES}
    stages = list(fields)
    assert result['stage_count'] == len(stages)
    assert [row['stage'] for row in result['stages']] == stages
    assert result['operation_count'] == sum(len(spec.operations) for spec in op.STAGES.values())
    strict = {(a,b) for a in stages for b in stages
              if set(fields[a]) < set(fields[b])
              and all(fields[a][key] == fields[b][key] for key in fields[a])}
    actual = {(row['from_stage'],row['to_stage']) for row in result['strict_extensions']}
    assert actual == strict
    assert len(actual) == result['strict_extension_pair_count']
    direct = {(a,b) for a,b in strict if not any((a,c) in strict and (c,b) in strict for c in stages)}
    assert {(row['from_stage'],row['to_stage']) for row in result['strict_extensions']
            if row['no_intermediate_strict_extension_contract']} == direct
    assert result['immediate_strict_extension_pair_count'] == len(direct)
    equal = {(a,b) for i,a in enumerate(stages) for b in stages[i+1:] if fields[a] == fields[b]}
    incompatible = {(a,b) for i,a in enumerate(stages) for b in stages[i+1:]
                    if (a,b) not in equal and (a,b) not in strict and (b,a) not in strict}
    assert {(row['first_stage'],row['second_stage']) for row in result['equal_contract_pairs']} == equal
    assert {(row['first_stage'],row['second_stage']) for row in result['incompatible_pairs']} == incompatible
    assert len(equal)+len(incompatible)+len(strict) == len(stages)*(len(stages)-1)//2
    for row in result['strict_extensions']:
        before, after = fields[row['from_stage']], fields[row['to_stage']]
        new = set(after)-set(before)
        assert row['new_binding_count'] == len(new)
        assert row['inherited_binding_count'] == len(before)
        assert row['target_binding_count'] == len(after)
        assert {field['flag'] for field in row['new_source_fields']} == new
        assert sum(row['new_binding_kind_counts'].values()) == len(new)
        assert not row['operation_prerequisite_or_completion_verified']
    for row in result['stages']:
        stage = row['stage']
        assert set(row['strict_extension_stages']) == {b for a,b in strict if a == stage}
        assert set(row['strict_predecessor_stages']) == {a for a,b in strict if b == stage}
        assert set(row['immediate_strict_extension_stages']) == {b for a,b in direct if a == stage}
        assert set(row['immediate_strict_predecessor_stages']) == {a for a,b in direct if b == stage}
        assert row['source_binding_count'] == len(fields[stage])
        assert sum(row['source_binding_kind_counts'].values()) == len(fields[stage])
    assert all(result[field] is False for field in catalog.FALSE_FIELDS)
    assert result == catalog.catalog()
    assert result[catalog.PIN] == catalog.digest({k:v for k,v in result.items() if k != catalog.PIN})


def test_profile_catalog_every_operation_matches_authoritative_fresh_policy():
    from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_catalog_operator as catalog

    result = catalog.catalog()
    for row in result['operations']:
        stage, name = row['stage'], row['local_operation']
        schema = op.schema(stage)['operations'][name]
        assert [field['flag'] for field in row['fresh_fields'] if field['required']] == schema['required_fresh_flags']
        assert [field['flag'] for field in row['fresh_fields'] if not field['required']] == schema['optional_fresh_flags']
        assert row['private_json_opt_in_allowed'] == schema['private_json_opt_in_allowed']
        assert row['explicit_private_json_required_at_invocation'] is op.requires_private_json(stage, name)
        assert row['exclusive_or_existing_output_required'] is op.STAGES[stage].operations[name].retention
        assert row['explicit_local_confirmation_required']
        assert not row['operation_executed']
        for field in row['fresh_fields']:
            original = op.FRESH_FIELDS[field['flag']]
            assert field['kind'] == original.kind
            assert field['choices'] == list(op.PAGE_FAMILIES[stage] if field['flag'] == '--family'
                                            else original.choices)


@pytest.mark.parametrize('stage', ['question-package', 'comparison-review-inspection',
                                  'returned-analysis-batch', 'reviewed-evaluation-import'])
def test_profile_catalog_focus_preserves_branch_contracts_and_no_source_values(stage, tmp_path):
    from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_catalog_operator as catalog

    tmp_path.chmod(0o700)
    value = op.profile(stage, _values(stage, tmp_path))
    path, pin = _save(tmp_path/'profile.json', value)
    result = catalog.catalog()
    focus = catalog.focus(value, pin, result, result[catalog.PIN])
    assert focus['stage'] == stage
    assert focus['profile_bytes_sha256'] == pin
    assert focus['source_binding_count'] == len(value['bindings'])
    assert focus['current_stage_operations'] == [row for row in result['operations'] if row['stage'] == stage]
    assert focus['strict_extensions'] == [row for row in result['strict_extensions'] if row['from_stage'] == stage]
    assert focus['no_strict_extension_in_current_catalog'] is (not focus['strict_extensions'])
    assert all(focus[field] is False for field in catalog.FALSE_FIELDS)
    assert str(tmp_path).encode() not in catalog.canonical(focus)
    assert catalog.focus_preview(path, pin, result[catalog.PIN], confirmed=True) == focus
    with pytest.raises(ValueError):
        catalog.focus_preview(path, pin, result[catalog.PIN])
    with pytest.raises(ValueError):
        catalog.focus_preview(path, '0'*64, result[catalog.PIN], confirmed=True)
    with pytest.raises(ValueError):
        catalog.focus_preview(path, pin, '0'*64, confirmed=True)


def test_profile_catalog_pages_refuse_resealed_foreign_contracts():
    from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_catalog_operator as catalog

    result = catalog.catalog()
    for family in catalog.FAMILIES:
        first = catalog.page(result, result[catalog.PIN], family, 0, 1)
        assert first['rows'] == result[family][:1]
        assert first['original_row_count'] == len(result[family])
        assert first['stage_count'] == result['stage_count']
        assert first['next_offset'] == (1 if len(result[family]) > 1 else None)
        assert all(first[field] is False for field in catalog.FALSE_FIELDS)
        empty = catalog.page(result, result[catalog.PIN], family, len(result[family]), 1)
        assert empty['rows'] == [] and empty['next_offset'] is None
        with pytest.raises(ValueError):
            catalog.page(result, '0'*64, family, 0, 1)
        with pytest.raises(ValueError):
            catalog.page(result, result[catalog.PIN], family, 0, 101)
    modified = deepcopy(result)
    modified['stages'][0]['operation_count'] += 1
    modified[catalog.PIN] = catalog.digest({k:v for k,v in modified.items() if k != catalog.PIN})
    with pytest.raises(ValueError):
        catalog.page(modified, modified[catalog.PIN], 'stages', 0, 1)


def test_profile_catalog_static_offline_package_retention(tmp_path):
    from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_catalog_operator as catalog

    import json

    tmp_path.chmod(0o700)
    files, receipt = catalog.project(catalog.MAX_PACKAGE_BYTES)
    result = json.loads(files[catalog.CATALOG])
    html = files[catalog.HTML]
    assert result == catalog.catalog()
    assert receipt['profile_contract_catalog_sha256'] == result[catalog.PIN]
    assert receipt['stage_count'] == len(op.STAGES)
    assert b'<script' not in html and b'form-action' in html
    assert b'not establish completion' in html
    assert b'workflow dependencies' in html
    for stage in op.STAGES:
        assert ('id="stage-'+stage+'"').encode() in html
    assert catalog.preview(catalog.MAX_PACKAGE_BYTES) == receipt
    target = tmp_path/'catalog'
    assert catalog.retain(catalog.MAX_PACKAGE_BYTES, target=target,
                          expected=receipt[catalog.PACKAGE_PIN], confirmed=True) == receipt
    assert catalog.retain(catalog.MAX_PACKAGE_BYTES, target=target,
                          expected=receipt[catalog.PACKAGE_PIN], verify=True, confirmed=True) == receipt
    assert {path.name for path in target.iterdir()} == set(catalog.LIMITS)
    with pytest.raises(ValueError):
        catalog.preview(1)
    with pytest.raises(ValueError):
        catalog.retain(catalog.MAX_PACKAGE_BYTES, target=tmp_path/'wrong', expected='0'*64, confirmed=True)
    old = (target/catalog.CATALOG).read_bytes()
    (target/catalog.CATALOG).write_bytes(old+b' ')
    with pytest.raises(ValueError):
        catalog.retain(catalog.MAX_PACKAGE_BYTES, target=target,
                       expected=receipt[catalog.PACKAGE_PIN], verify=True, confirmed=True)


def test_profile_catalog_dispatcher_help(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['manual-evidence-profile-catalog', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


def test_operation_worksheet_browser_python_canonical_parity_for_current_registry(tmp_path):
    """Cross-language integration; all real contracts, one bounded Node process."""
    import json
    import shutil
    import subprocess

    from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operation_operator as operation

    node = shutil.which('node')
    if node is None:
        pytest.skip('Node is required for browser/Python parity')
    root = Path(__file__).resolve().parents[1]
    cases = []
    for stage, spec in op.STAGES.items():
        value = op.profile(stage, _values(stage, tmp_path))
        pin = op.digest(value)
        for name in spec.operations:
            fresh = _fresh(stage, name, tmp_path)
            if name == 'page':
                fresh.update({'--offset': 0, '--limit': 100})
            blank = operation.worksheet(value, pin, name)
            browser_values = {}
            for flag, scalar in fresh.items():
                browser_values[flag] = '\n'.join(scalar) if isinstance(scalar, list) else str(scalar)
            expected = operation.controls(value, pin, name, fresh)
            cases.append({'worksheet': blank, 'browser_values': browser_values,
                          'expected': operation.canonical(expected).decode('ascii'),
                          'expected_sha256': operation.digest(expected)})
    assert len(cases) == sum(len(spec.operations) for spec in op.STAGES.values())
    script = """
const fs=require('node:fs');
const {createHash}=require('node:crypto');
const {prepare}=require(process.argv[1]);
const hasher=async bytes=>createHash('sha256').update(bytes).digest('hex');
(async()=>{
  const cases=JSON.parse(fs.readFileSync(0,'utf8'));
  const failures=[];
  for(const item of cases){
    const result=await prepare(item.worksheet,item.browser_values,hasher);
    if(!result.ok||new TextDecoder().decode(result.bytes)!==item.expected||
      result.digest!==item.expected_sha256){
      failures.push({stage:item.worksheet.stage,operation:item.worksheet.local_operation});
    }
  }
  process.stdout.write(JSON.stringify({checked:cases.length,failures}));
})().catch(()=>process.exitCode=2);
"""
    result = subprocess.run(
        [node, '-e', script, str(root/'evals'/'pilot_manual_evidence_operation_worksheet.js')],
        input=json.dumps(cases), text=True, capture_output=True, timeout=60, check=True,
        cwd=root,
    )
    report = json.loads(result.stdout)
    assert report == {'checked': len(cases), 'failures': []}
