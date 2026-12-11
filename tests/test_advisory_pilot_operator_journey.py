"""Exercise the actual fixed CLI dispatcher for the local pilot authoring journey.

No provider is contacted. These tests complement the deeper retained-source
integration round trips; they do not prove real-client acceptance.
"""
from hashlib import sha256
import json
from pathlib import Path

import pytest

from evals import advisory_investigation as cli
from evals import task_context_pilot_delivery_advisory_investigation_pilot_author_operator as author
from evals import task_context_pilot_delivery_advisory_investigation_pilot_review_manifest_operator as manifestop
from evals import task_context_pilot_delivery_advisory_trial_review_manifest as manifest
from evals import task_context_pilot_delivery_advisory_trial_matrix as matrix
from evals import task_context_pilot_delivery_advisory_trial_policy as policy
from evals import task_context_pilot_delivery_advisory_trial_adjudication as review
from evals import task_context_pilot_delivery_advisory_trial_economics as economics
from test_task_context_pilot_delivery_advisory_trial_matrix import material


def retain(path, value, *, pretty=False):
    raw = json.dumps(value, indent=2).encode() if pretty else matrix.canonical(value)
    path.write_bytes(raw)
    path.chmod(0o600)
    return sha256(raw).hexdigest()


def call(capsys, command, *args, private=True):
    flags = ['--confirm-local', *(('--show-private-json',) if private else ())]
    assert cli.main([command, *map(str, args), *flags]) == 0
    captured = capsys.readouterr()
    assert captured.err == ''
    return json.loads(captured.out) if private else captured.out.strip()


@pytest.mark.parametrize('name', ['pilot-author', 'pilot-manifest', 'pilot-package', 'pilot-package-inspect', 'pilot-package-review',
                                  'trial-policy', 'trial-economics', 'trial-brief', 'trial-brief-html',
                                  'trial-brief-revision'])
def test_new_real_dispatcher_routes_import_and_show_help(name, capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main([name, '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


def test_actual_cli_authoring_journey_retains_exact_edited_definitions(tmp_path, capsys):
    spec, observations = material()
    spec_path = tmp_path / 'spec.json'
    spec_pin = retain(spec_path, spec)
    report = matrix.project(spec, spec_pin, observations)
    report_path = tmp_path / 'matrix.json'
    retain(report_path, report)
    spec_flags = ['--specification', spec_path, '--specification-sha256', spec_pin]
    for kind in ('attempt-index', 'selection', 'criteria', 'tariff-roster'):
        flags = ['--kind', kind, *spec_flags]
        if kind == 'selection':
            flags.extend(('--trial-report', report_path, '--trial-report-sha256', report[matrix.PIN]))
        result = call(capsys, 'pilot-author', 'template', *flags)
        assert not result['complete_declaration']
        template_path = tmp_path / (kind + '-template.json')
        template_pin = result['definition_bytes_sha256']
        assert call(capsys, 'pilot-author', 'export-template', *flags, '--output', template_path,
                    '--expected-sha256', template_pin, private=False) == template_pin
        value = json.loads(template_path.read_bytes())
        if kind == 'attempt-index':
            for row in value['trials']:
                row['attempt'] = None
        elif kind == 'selection':
            value.update(selected_trial_ids=['v0001'], private_shuffle_seed='1' * 64, max_bytes=65536)
        elif kind == 'criteria':
            value['declared_policy_id'] = 'pilot'
            value['arm_criteria'] = [
                policy.criteria(arm['arm_id'], minimum_completion_bps=5000, minimum_timely_completion_bps=5000,
                                maximum_elapsed_ms=1000, minimum_usage_coverage_bps=5000,
                                minimum_favorable_bps=dict.fromkeys(review.DIMENSIONS, 8000),
                                maximum_original_adverse_bps=dict.fromkeys(review.DIMENSIONS, 0))
                for arm in spec['arms']]
        else:
            value['declared_scenario_id'] = 'local-rates'
            for row in value['arm_tariffs']:
                row['tariff'].update(currency='USD', declared_rate_date='2027-01-08',
                                     input_microunits_per_million_tokens=1000000,
                                     output_microunits_per_million_tokens=4000000)
        edited_path = tmp_path / (kind + '-edited.json')
        edited_pin = retain(edited_path, value, pretty=True)
        args = [*flags, '--definition', edited_path, '--definition-sha256', edited_pin]
        result = call(capsys, 'pilot-author', 'preview', *args)
        pin = result['declaration_bytes_sha256']
        output = tmp_path / (kind + '-declaration.json')
        assert call(capsys, 'pilot-author', 'export', *args, '--output', output,
                    '--expected-sha256', pin, private=False) == pin
        assert call(capsys, 'pilot-author', 'verify', *args, '--output', output,
                    '--expected-sha256', pin) == result
        assert sha256(output.read_bytes()).hexdigest() == pin
        if kind == 'tariff-roster':
            economics.validate(spec, spec_pin, result['declaration'], pin)
        assert not result['execution_authorized']


def test_actual_cli_manifest_authoring_and_missing_prerequisite_diagnostics(tmp_path, capsys):
    sources = {name: manifest.binding(name, tmp_path / name, matrix.digest(name))
               if name not in manifest.OPTIONAL_FIELDS else None for name in manifest.FIELDS}
    flags = ['--manifest-id', 'pilot']
    for name in manifest.FIELDS:
        item = sources[name]
        if item is not None:
            flags.extend(('--' + name.replace('_', '-'), item['path'], item['sha256']))
    result = call(capsys, 'pilot-manifest', 'author', *flags)
    pin = result['manifest_bytes_sha256']
    output = tmp_path / 'manifest.json'
    assert call(capsys, 'pilot-manifest', 'export', *flags, '--output', output,
                '--expected-sha256', pin, private=False) == pin
    preflight = call(capsys, 'pilot-manifest', 'preflight', '--manifest', output, '--manifest-sha256', pin)
    assert preflight == result['preflight']
    assert preflight['role_state_counts']['missing'] == 10
    assert not preflight['retained_attempt_sources_reproduced']
    assert str(tmp_path).encode() not in matrix.canonical(preflight)


def test_cli_refusal_does_not_inject_implicit_absence(tmp_path, capsys):
    spec, _ = material()
    spec_path = tmp_path / 'spec.json'
    spec_pin = retain(spec_path, spec)
    result = author.template('attempt-index', spec_path, spec_pin, confirmed=True)
    incomplete = tmp_path / 'unanswered.json'
    pin = retain(incomplete, result['editable_definition'])
    with pytest.raises(SystemExit) as exc:
        cli.main(['pilot-author', 'preview', '--kind', 'attempt-index',
                  '--specification', str(spec_path), '--specification-sha256', spec_pin,
                  '--definition', str(incomplete), '--definition-sha256', pin, '--confirm-local'])
    assert exc.value.code == 2
    captured = capsys.readouterr()
    assert 'refused' in captured.err
    assert str(tmp_path) not in captured.err
    assert captured.out == ''
