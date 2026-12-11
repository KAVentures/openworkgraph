"""Actual local dispatcher journey from trial telemetry to retained customer package.

All fixtures are synthetic and local. No provider, customer source system,
or real business operation is invoked.
"""
from hashlib import sha256
import json

import pytest

from evals import advisory_investigation as cli
from evals import task_context_pilot_delivery_advisory_customer_pilot as pilot
from evals import task_context_pilot_delivery_advisory_customer_pilot_assessment as assess
from evals import task_context_pilot_delivery_advisory_customer_pilot_acceptance as acceptance
from evals import task_context_pilot_delivery_advisory_customer_pilot_cost_ledger as ledger
from evals import task_context_pilot_delivery_advisory_customer_pilot_telemetry as telemetry
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_trial_usage_operator as usageop
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_telemetry_operator as imported
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_package_operator as package
from evals import task_context_pilot_delivery_advisory_trial_matrix as matrix
from test_task_context_pilot_delivery_advisory_customer_pilot_trial_usage import inputs, p
from test_task_context_pilot_delivery_advisory_customer_pilot_telemetry import source
from test_task_context_pilot_delivery_advisory_customer_pilot_assessment import complete
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_operator import save


def call(capsys, command, *args, private=True):
    flags = ['--confirm-local', *(('--show-private-json',) if private else ())]
    assert cli.main([command, *map(str, args), *flags]) == 0
    captured = capsys.readouterr()
    assert captured.err == ''
    return json.loads(captured.out) if private else captured.out.strip()


def pair(flag, path, pin):
    return ['--' + flag, path, '--' + flag + '-sha256', pin]


def retain_csv(tmp_path, label, rows):
    label, pin, raw = source(label, rows)
    path = tmp_path / (label + '.csv')
    path.write_bytes(raw)
    path.chmod(0o600)
    return label, path, pin


@pytest.mark.parametrize('route', ['customer-pilot-joint-economics', 'customer-pilot-joint-evidence',
                                   'customer-pilot-package', 'customer-pilot-package-inspect',
                                   'customer-pilot-telemetry', 'customer-pilot-telemetry-binding',
                                   'customer-pilot-trial-usage'])
def test_new_real_dispatcher_routes_import_and_show_help(route, capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main([route, '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()


def test_complete_customer_cli_journey(tmp_path, capsys):
    spec, trial_spec, _, report, _ = inputs()
    spec_path, spec_pin = save(tmp_path / 'customer.json', spec)
    trial_path, trial_pin = save(tmp_path / 'trial.json', trial_spec)
    report_path, _ = save(tmp_path / 'trial-report.json', report)
    spec_flags = pair('specification', spec_path, spec_pin)
    trial_flags = pair('trial-specification', trial_path, trial_pin)
    mapping_flags = [*spec_flags, *trial_flags,
                     '--assign', 'c0001', 'case-a', 'arm-a',
                     '--assign', 'c0002', 'case-a', 'arm-b',
                     '--assign', 'c0003', 'case-b', 'arm-a',
                     '--assign', 'c0004', 'case-b', 'arm-b']
    authored = call(capsys, 'customer-pilot-trial-usage', 'author-mapping', *mapping_flags)
    mapping_path = tmp_path / 'mapping.json'
    mapping_pin = authored['mapping_bytes_sha256']
    assert call(capsys, 'customer-pilot-trial-usage', 'export-mapping', *mapping_flags,
                '--output', mapping_path, '--expected-sha256', mapping_pin, private=False) == mapping_pin
    flags = [*spec_flags, *trial_flags, *pair('trial-report', report_path, report[matrix.PIN]),
             *pair('mapping', mapping_path, mapping_pin)]
    usage = call(capsys, 'customer-pilot-trial-usage', 'preview', *flags)
    usage_root = tmp_path / 'usage'
    assert call(capsys, 'customer-pilot-trial-usage', 'export', *flags, '--output-root', usage_root,
                '--expected-sha256', usage[usageop.PIN], private=False) == usage[usageop.PIN]
    assert call(capsys, 'customer-pilot-trial-usage', 'verify', *flags, '--output-root', usage_root,
                '--expected-sha256', usage[usageop.PIN]) == usage
    assert usage['normalized_csv_is_derived_not_raw_provider_source']
    # Preserve adverse safety in a separate normalized source.
    collector = retain_csv(tmp_path, 'collector', [
        ('c0001', 'r1', 'safety', 'state', pilot.SAFETY[1]),
        ('c0001', 'r2', 'outcome', 'state', 'success'),
        ('c0001', 'r3', 'costs_microunits.provider_billed', 'SEK_microunits', '10'),
        ('c0002', 'r4', 'safety', 'state', pilot.SAFETY[0]),
        ('c0002', 'r5', 'outcome', 'state', 'success')])
    alternative = retain_csv(tmp_path, 'alternative', [('c0001', 'r1', 'safety', 'state', pilot.SAFETY[0])])
    source_flags = [*spec_flags, '--source', 'derived-usage', usage_root / usageop.CSV,
                    usage['normalized_csv_bytes_sha256'], '--source', *collector, '--source', *alternative]
    authored = call(capsys, 'customer-pilot-telemetry', 'author-index', *source_flags)
    index_pin = authored['source_index_bytes_sha256']
    index_path = tmp_path / 'normalized-index.json'
    assert call(capsys, 'customer-pilot-telemetry', 'export-index', *source_flags, '--output', index_path,
                '--expected-sha256', index_pin, private=False) == index_pin
    flags = [*spec_flags, *pair('source-index', index_path, index_pin)]
    catalog = call(capsys, 'customer-pilot-telemetry', 'catalog', *flags)
    assert catalog['multiple_candidate_field_count'] == 1
    pending = call(capsys, 'customer-pilot-telemetry', 'template', *flags, '--reviewer-label', 'reviewer')
    declaration = pending['template']
    declaration['fields'][0].update(state='omit', private_reason='Local decision to omit conflicting observation')
    selected_path, selected_pin = save(tmp_path / 'selection.json', declaration)
    flags.extend(pair('selection', selected_path, selected_pin))
    receipt = call(capsys, 'customer-pilot-telemetry', 'preview', *flags)
    import_root = tmp_path / 'import'
    assert call(capsys, 'customer-pilot-telemetry', 'export', *flags, '--output-root', import_root,
                '--expected-sha256', receipt[imported.PIN], private=False) == receipt[imported.PIN]
    assert call(capsys, 'customer-pilot-telemetry', 'verify', *flags, '--output-root', import_root,
                '--expected-sha256', receipt[imported.PIN]) == receipt
    observed_path = import_root / imported.OBSERVATIONS
    observed_pin = receipt['observations_bytes_sha256']
    observed = json.loads(observed_path.read_bytes())
    assert observed['occurrences'][0]['safety']['state'] == pilot.SAFETY[1]
    assert observed['occurrences'][0]['metrics']['provider_input_tokens']['value'] == 30
    binding_flags = [*spec_flags, *pair('source-index', index_path, index_pin),
                     *pair('selection', selected_path, selected_pin),
                     *pair('import-package', import_root, receipt[imported.PIN])]
    authored = call(capsys, 'customer-pilot-telemetry-binding', 'author', *binding_flags)
    binding_path = tmp_path / 'binding.json'
    binding_pin = authored['binding_bytes_sha256']
    assert call(capsys, 'customer-pilot-telemetry-binding', 'export-binding', *binding_flags,
                '--output', binding_path, '--expected-sha256', binding_pin, private=False) == binding_pin
    observation_flags = [*spec_flags, *pair('observations', observed_path, observed_pin)]
    result = call(capsys, 'customer-pilot', 'template', '--kind', 'assessment', *observation_flags,
                  '--collector-label', 'collector', '--assessor-label', 'assessor')
    assessed = result['template']
    complete(assessed['occurrences'][0])
    for key in ('outcome', 'quality', 'safety'):
        assessed['occurrences'][0][key]['evidence_sha256'] = collector[2]
    assessed_path, assessed_pin = save(tmp_path / 'assessment.json', assessed)
    assessment_flags = [*observation_flags, *pair('assessment', assessed_path, assessed_pin)]
    result = call(capsys, 'customer-pilot', 'template', '--kind', 'evidence-index', *assessment_flags)
    evidence = result['template']
    original = json.loads((import_root / imported.EVIDENCE_INDEX).read_bytes())
    by_pin = {row['evidence_bytes_sha256']: row['path'] for row in original['artifacts']}
    for row in evidence['artifacts']:
        row['path'] = by_pin.get(row['evidence_bytes_sha256'])
    evidence_path, evidence_pin = save(tmp_path / 'assessed-index.json', evidence)
    criteria = call(capsys, 'customer-pilot-acceptance', 'template', *spec_flags, '--criteria-id', 'criteria')
    value = criteria['editable_definition']
    for row in value['arms']:
        row['threshold_basis_points'] = dict.fromkeys(acceptance.METRICS, 5000)
    criteria_path, criteria_pin = save(tmp_path / 'criteria.json', value)
    costs = call(capsys, 'customer-pilot-cost-ledger', 'template', '--kind', 'ledger', *spec_flags,
                 '--ledger-id', 'ledger')
    value = costs['template']
    value['pools'] = [ledger.pool('provider', 'provider_billed', collector[2], 'line-1',
                                  'declared_invoice_line', 10, [ledger.allocation('c0001', 10, 'direct_declared')])]
    value['coverage'][0]['components'][0] = ledger.coverage('provider_billed', 'complete_declared', collector[2])
    ledger_path, ledger_pin = save(tmp_path / 'ledger.json', value)
    manifest_flags = ['--manifest-id', 'customer', '--specification', spec_path, spec_pin,
                      '--observations', observed_path, observed_pin, '--assessment', assessed_path, assessed_pin,
                      '--evidence-index', evidence_path, evidence_pin, '--criteria', criteria_path, criteria_pin,
                      '--cost-ledger', ledger_path, ledger_pin, '--telemetry-binding', binding_path, binding_pin]
    manifest = call(capsys, 'customer-pilot-package', 'author', *manifest_flags)
    manifest_pin = manifest['manifest_bytes_sha256']
    manifest_path = tmp_path / 'manifest.json'
    assert call(capsys, 'customer-pilot-package', 'export-manifest', *manifest_flags, '--output', manifest_path,
                '--expected-sha256', manifest_pin, private=False) == manifest_pin
    flags = pair('manifest', manifest_path, manifest_pin)
    final = call(capsys, 'customer-pilot-package', 'preview', *flags)
    root = tmp_path / 'customer-package'
    assert final['format'] == package.FORMAT_V2
    assert call(capsys, 'customer-pilot-package', 'export', *flags, '--output-root', root,
                '--expected-sha256', final[package.PIN], private=False) == final[package.PIN]
    assert call(capsys, 'customer-pilot-package', 'verify', *flags, '--output-root', root,
                '--expected-sha256', final[package.PIN]) == final
    inspected = call(capsys, 'customer-pilot-package-inspect', 'inspect', '--package-root', root,
                     '--package-sha256', final[package.PIN])
    assert inspected['verified_file_count'] == 8
    joint = json.loads((root / package.JOINT).read_bytes())['joint_economics']
    assert joint['occurrences'][0]['either_critical_failure_declared']
    assert joint['occurrences'][0]['joint_qualification_state'] == package.jointop.joint.STATES[1]
    assert not final['source_system_outcomes_independently_verified']
    assert not final['provider_contacted']
    assert not final['deployment_approved']
    assert str(tmp_path).encode() not in (root / package.RECEIPT).read_bytes()
