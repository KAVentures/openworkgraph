"""History-backed imports reproduce the exact latest immutable selection."""
import json

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_telemetry_revision_history_operator as history
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_telemetry_revision_operator as revop
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_telemetry_operator as imported
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_telemetry_revision_history import retain
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_operator import save


def material(tmp_path):
    args, original, rows, first, second = retain(tmp_path)
    report = history.preview(*args, confirmed=True)
    source = (*args[:4], second / revop.SELECTION, report['latest_selection_bytes_sha256'])
    return source, args[4], args[5], report, original, first, second


def test_import_reproduces_exact_latest_selection_and_history_report(tmp_path):
    args, path, pin, report, _, _, second = material(tmp_path)
    options = {'history_path': path, 'history_pin': pin}
    receipt = imported.preview(*args, confirmed=True, **options)
    assert receipt['format'] == imported.FORMAT_V3
    assert receipt['selection_history_sha256'] == report[history.PIN]
    assert receipt['reproduced_selection_revision_count'] == 2
    assert receipt['observations_bytes_sha256'] == report['latest_observations_bytes_sha256']
    root = tmp_path / 'history-import'
    assert imported.export(*args, root=root, expected=receipt[imported.PIN], confirmed=True, **options) == receipt
    assert imported.verify(*args, root=root, expected=receipt[imported.PIN], confirmed=True, **options) == receipt
    assert json.loads((root / imported.HISTORY).read_bytes()) == report
    with pytest.raises(ValueError):
        imported.export(*args, root=second / 'new', expected=receipt[imported.PIN], confirmed=True, **options)


def test_same_latest_selection_bytes_may_be_retained_at_distinct_private_path(tmp_path):
    args, path, pin, report, _, _, _ = material(tmp_path)
    selection = json.loads(args[4].read_bytes())
    copy = save(tmp_path / 'latest-copy.json', selection)
    receipt = imported.preview(*args[:4], *copy, history_path=path, history_pin=pin, confirmed=True)
    assert receipt['selection_history_sha256'] == report[history.PIN]


def test_prior_changed_selection_not_latest_even_if_valid_against_catalog(tmp_path):
    args, path, pin, report, _, first, _ = material(tmp_path)
    prior = first / revop.SELECTION
    previous = json.loads(prior.read_bytes())
    # A distinct copy avoids the path-boundary refusal and exercises
    # exact final-selection identity validation itself.
    copy = save(tmp_path / 'prior-copy.json', previous)
    with pytest.raises(ValueError, match='latest declared revision'):
        imported.preview(*args[:4], *copy, history_path=path, history_pin=pin, confirmed=True)


@pytest.mark.parametrize('which', ['history', 'patch', 'revision_report'])
def test_tampering_refused_even_when_current_selection_is_unchanged(tmp_path, which):
    args, path, pin, report, original, first, _ = material(tmp_path)
    target = {'history': path, 'patch': original[6], 'revision_report': first / revop.REPORT}[which]
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        imported.preview(*args, history_path=path, history_pin=pin, confirmed=True)


def test_history_requires_exact_selection_and_complete_optional_pair(tmp_path):
    args, path, pin, report, _, _, _ = material(tmp_path)
    with pytest.raises(ValueError):
        imported.preview(*args[:4], history_path=path, history_pin=pin, confirmed=True)
    with pytest.raises(ValueError):
        imported.preview(*args, history_path=path, confirmed=True)



def test_history_binding_reproduces_original_import_and_customer_package(tmp_path):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_telemetry_binding_operator as binding
    from evals import task_context_pilot_delivery_advisory_customer_pilot_package_manifest as manifest
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_package_operator as package
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_package_inspect_operator as inspector
    from evals import task_context_pilot_delivery_advisory_customer_pilot_acceptance as acceptance
    args, path, pin, report, _, first, _ = material(tmp_path)
    options = {'history_path': path, 'history_pin': pin}
    receipt = imported.preview(*args, confirmed=True, **options)
    root = tmp_path / 'history-import'
    imported.export(*args, root=root, expected=receipt[imported.PIN], confirmed=True, **options)
    authored = binding.author(*args[:4], root, receipt[imported.PIN], *args[4:6], confirmed=True, **options)
    assert authored['binding']['format'] == binding.BINDING_V2
    descriptor = save(tmp_path / 'binding.json', authored['binding'])
    observation = (root / imported.OBSERVATIONS, receipt['observations_bytes_sha256'])
    evidence = (root / imported.EVIDENCE_INDEX, receipt['evidence_index_bytes_sha256'])
    bound = binding.preview(*args[:2], *descriptor, *observation, *evidence, confirmed=True)
    assert bound['selection_history_sha256'] == report[history.PIN]
    assert bound['all_declared_revision_packages_reproduced']
    assert not bound['historical_completeness_verified']
    spec = json.loads(args[0].read_bytes())
    criteria = acceptance.specification(spec, args[1], 'criteria', [
        acceptance.arm_thresholds(arm['arm_id'], dict.fromkeys(acceptance.METRICS, 5000)) for arm in spec['arms']])
    sources = dict.fromkeys(manifest.FIELDS)
    for role, pair in (('specification', args[:2]), ('observations', observation),
                       ('evidence_index', evidence), ('telemetry_binding', descriptor),
                       ('criteria', save(tmp_path / 'criteria.json', criteria))):
        sources[role] = manifest.binding(role, *pair)
    manifest_args = save(tmp_path / 'manifest.json', manifest.specification('customer', sources))
    result = package.preview(*manifest_args, confirmed=True)
    destination = tmp_path / 'customer'
    package.export(*manifest_args, destination, result[package.PIN], confirmed=True)
    assert package.verify(*manifest_args, destination, result[package.PIN], confirmed=True) == result
    assert json.loads((destination / package.TELEMETRY).read_bytes()) == bound
    inspected = inspector.inspect(destination, result[package.PIN], confirmed=True)
    assert inspected['verified_file_count'] == 5
    # Corrupt original revision without changing current observations.
    artifact = first / revop.REPORT
    artifact.write_bytes(artifact.read_bytes() + b' ')
    with pytest.raises(ValueError):
        package.verify(*manifest_args, destination, result[package.PIN], confirmed=True)
    assert inspector.inspect(destination, result[package.PIN], confirmed=True) == inspected


def test_history_backed_binding_cannot_omit_history_source(tmp_path):
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_telemetry_binding_operator as binding
    args, path, pin, _, _, _, _ = material(tmp_path)
    options = {'history_path': path, 'history_pin': pin}
    receipt = imported.preview(*args, confirmed=True, **options)
    root = tmp_path / 'history-import'
    imported.export(*args, root=root, expected=receipt[imported.PIN], confirmed=True, **options)
    with pytest.raises(ValueError):
        binding.author(*args[:4], root, receipt[imported.PIN], *args[4:6], confirmed=True)



def test_history_binding_author_dispatcher_accepts_complete_optional_pair(tmp_path, capsys):
    from evals import advisory_investigation as cli
    from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_telemetry_binding_operator as binding
    args, path, pin, _, _, _, _ = material(tmp_path)
    options = {'history_path': path, 'history_pin': pin}
    receipt = imported.preview(*args, confirmed=True, **options)
    root = tmp_path / 'history-import'
    imported.export(*args, root=root, expected=receipt[imported.PIN], confirmed=True, **options)
    flags = ['customer-pilot-telemetry-binding', 'author', '--confirm-local', '--show-private-json',
             '--specification', str(args[0]), '--specification-sha256', args[1],
             '--source-index', str(args[2]), '--source-index-sha256', args[3],
             '--selection', str(args[4]), '--selection-sha256', args[5],
             '--import-package', str(root), '--import-package-sha256', receipt[imported.PIN]]
    assert cli.main([*flags, '--selection-history', str(path), '--selection-history-sha256', pin]) == 0
    assert json.loads(capsys.readouterr().out)['binding']['format'] == binding.BINDING_V2
    with pytest.raises(SystemExit) as exc:
        cli.main([*flags, '--selection-history', str(path)])
    assert exc.value.code == 2
