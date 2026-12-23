"""Original trial usage derivative provenance remains exact and nonauthorizing."""
from pathlib import Path

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_trial_usage_binding_operator as binding
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_trial_usage_operator as usageop
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_trial_usage_operator import retain
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_operator import save


def material(tmp_path):
    source = retain(tmp_path)
    receipt = usageop.preview(*source, confirmed=True)
    root = tmp_path / 'usage'
    usageop.export(*source, root=root, expected=receipt[usageop.PIN], confirmed=True)
    value = binding.author(*source, root, receipt[usageop.PIN], confirmed=True)
    descriptor = save(tmp_path / 'derivation.json', value['binding'])
    args = (*source[:2], *descriptor, root / usageop.CSV, receipt['normalized_csv_bytes_sha256'])
    return args, source, root, receipt


def test_exact_original_derivative_binding(tmp_path):
    args, source, root, receipt = material(tmp_path)
    result = binding.preview(*args, confirmed=True)
    assert result['emitted_original_trial_count'] == 8
    assert result['retained_trial_usage_package_reproduced']
    assert not result['original_trial_attempt_directories_reproduced']
    assert not result['provider_usage_independently_verified']
    assert str(tmp_path).encode() not in binding.canonical(result)


@pytest.mark.parametrize('which', ['descriptor', 'trial', 'report', 'mapping', 'csv', 'receipt'])
def test_exact_derivative_sources_required(tmp_path, which):
    args, source, root, receipt = material(tmp_path)
    path = {'descriptor': args[2], 'trial': source[2], 'report': source[4],
            'mapping': source[6], 'csv': args[4], 'receipt': root / usageop.RECEIPT}[which]
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        binding.preview(*args, confirmed=True)


def test_same_csv_bytes_at_different_path_not_exact_derivative(tmp_path):
    args, _, root, _ = material(tmp_path)
    other = tmp_path / 'copy.csv'
    other.write_bytes(args[4].read_bytes())
    other.chmod(0o600)
    with pytest.raises(ValueError):
        binding.preview(*args[:4], other, args[5], confirmed=True)
