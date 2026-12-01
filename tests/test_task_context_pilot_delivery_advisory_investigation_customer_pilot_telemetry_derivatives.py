"""Declared trial derivatives are reproduced, not merely hashed as CSV."""
import json
from pathlib import Path

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_telemetry_operator as imported
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_telemetry_derivatives as derivatives
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_telemetry_binding_operator as bound
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_trial_usage_binding_operator as trial_binding
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_trial_usage_operator as usageop
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_trial_usage_binding_operator import material
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_operator import save


def retain(tmp_path):
    args, original, usage_root, receipt = material(tmp_path)
    spec_args = args[:2]
    row = derivatives.derived_source('trial-derived', *args[4:6], *args[2:4])
    authored = imported.author_index(*spec_args, [row], confirmed=True)
    index = save(tmp_path / 'derivative-index.json', authored['source_index'])
    return (*spec_args, *index), args, original, usage_root


def test_import_reproduces_original_derivative_and_retains_provenance(tmp_path):
    args, binding_args, original, usage_root = retain(tmp_path)
    receipt = imported.preview(*args, confirmed=True)
    assert receipt['format'] == imported.FORMAT_V2
    assert receipt['reproduced_trial_usage_derivative_count'] == 1
    assert receipt['distinct_emitted_original_trial_result_count'] == 8
    root = tmp_path / 'import'
    assert imported.export(*args, root=root, expected=receipt[imported.PIN], confirmed=True) == receipt
    assert imported.verify(*args, root=root, expected=receipt[imported.PIN], confirmed=True) == receipt
    report = json.loads((root / imported.DERIVATIONS).read_bytes())
    assert report[derivatives.PIN] == receipt['telemetry_derivations_sha256']
    assert report['all_declared_derivative_packages_reproduced']
    assert not report['undisclosed_copies_in_ordinary_csv_excluded']
    assert str(tmp_path).encode() not in (root / imported.DERIVATIONS).read_bytes()
    value = bound.author(*args, root, receipt[imported.PIN], confirmed=True)
    descriptor = save(tmp_path / 'telemetry-binding.json', value['binding'])
    result = bound.preview(*args[:2], *descriptor, root / imported.OBSERVATIONS,
                           receipt['observations_bytes_sha256'], root / imported.EVIDENCE_INDEX,
                           receipt['evidence_index_bytes_sha256'], confirmed=True)
    assert result['telemetry_derivations_sha256'] == report[derivatives.PIN]
    assert result['all_declared_derivative_packages_reproduced']


@pytest.mark.parametrize('which', ['original_trial', 'original_report', 'mapping', 'binding', 'derivative_receipt'])
def test_tampering_upstream_even_if_csv_unchanged_is_refused(tmp_path, which):
    args, binding_args, original, root = retain(tmp_path)
    path = {'original_trial': original[2], 'original_report': original[4], 'mapping': original[6],
            'binding': binding_args[2], 'derivative_receipt': root / usageop.RECEIPT}[which]
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        imported.preview(*args, confirmed=True)


def test_declared_derivative_output_root_cannot_alias_original_package(tmp_path):
    args, _, _, usage_root = retain(tmp_path)
    receipt = imported.preview(*args, confirmed=True)
    with pytest.raises(ValueError):
        imported.export(*args, root=usage_root / 'new-import', expected=receipt[imported.PIN], confirmed=True)


def test_mixed_index_classifies_ordinary_csv_without_claiming_independence(tmp_path):
    args, binding_args, _, _ = retain(tmp_path)
    raw = b'occurrence_id,source_record_id,role,unit,value\nc0001,r1,metrics.implementation_human_minutes,minutes,1\n'
    path = tmp_path / 'ordinary.csv'
    path.write_bytes(raw)
    path.chmod(0o600)
    from hashlib import sha256
    ordinary = imported.binding('ordinary', path, sha256(raw).hexdigest())
    derived = derivatives.derived_source('derived', *binding_args[4:6], *binding_args[2:4])
    result = imported.author_index(*args[:2], [ordinary, derived], confirmed=True)
    rows = result['source_index']['sources']
    assert rows[0]['source_kind'] == 'declared_csv'
    assert rows[0]['derivative_binding'] is None
    assert rows[1]['source_kind'] == 'retained_trial_usage_derivative'
    index = save(tmp_path / 'mixed-index.json', result['source_index'])
    receipt = imported.preview(*args[:2], *index, confirmed=True)
    assert receipt['reproduced_trial_usage_derivative_count'] == 1


def test_cross_derivative_original_result_reuse_refused(tmp_path, monkeypatch):
    # Exercise the cross-source invariant independently of the already
    # tested exact derivative reproducer. Each CSV and descriptor is
    # separately named; only the original result identity is duplicated.
    rows = [derivatives.derived_source('a', tmp_path / 'a.csv', 'a' * 64, tmp_path / 'a.json', 'b' * 64),
            derivatives.derived_source('b', tmp_path / 'b.csv', 'c' * 64, tmp_path / 'b.json', 'd' * 64)]
    def reproduce(*args, **kwargs):
        return {'emitted_original_trials': [{'client_result_sha256': 'e' * 64}]}
    monkeypatch.setattr(derivatives.bindingop, '_values', reproduce)
    with pytest.raises(ValueError, match='reused across'):
        derivatives.reproduce(tmp_path / 'spec.json', 'f' * 64, rows, [])


def test_version_one_index_stays_unchanged_without_derivative(tmp_path):
    args, _, _, _ = retain(tmp_path)
    spec = json.loads(args[0].read_bytes())
    value = imported.source_index(spec, args[1], [])
    assert value == {'format': imported.INDEX, 'frozen_specification_sha256': args[1], 'sources': []}
