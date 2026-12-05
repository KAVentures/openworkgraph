"""Consolidated retained dashboard distinguishes economics and strict evidence."""
import json

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_dashboard_operator as operator
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_package_operator as package
from evals import task_context_pilot_delivery_advisory_customer_pilot_dashboard as dashboard
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_package_inspect_operator import make


@pytest.mark.parametrize('full', [False, True])
def test_dashboard_round_trip_retains_explicit_missingness(tmp_path, full):
    root, receipt, args, sources = make(tmp_path, full)
    result = operator.preview(root, receipt[package.PIN], confirmed=True)
    destination = tmp_path / 'dashboard'
    assert operator.export(root, receipt[package.PIN], destination, result[operator.PIN], confirmed=True) == result
    assert operator.verify(root, receipt[package.PIN], destination, result[operator.PIN], confirmed=True) == result
    value = json.loads((destination / operator.REPORT).read_bytes())
    raw = (destination / operator.HTML).read_bytes()
    assert value[dashboard.PIN] == result['dashboard_sha256']
    assert value['frozen_occurrence_count'] == 4
    assert value['total_review_item_count'] > 0
    assert (value['study_cost_ledger'] is not None) is full
    if full:
        assert all(row['economics']['declared_cost_per_joint_qualified_outcome_microunits'] is not None
                   for row in value['arms'])
        assert all(row['economics']['strict_declared_cost_per_joint_qualified_outcome_microunits'] is None
                   for row in value['arms'])
        assert b'Strict evidence-covered declared cost per outcome' in raw
    else:
        assert any(row['code'] == 'cost_ledger_not_retained' for row in value['study_review_items'])
    assert b'Content-Security-Policy' in raw
    assert b'<script' not in raw
    assert str(tmp_path).encode() not in raw
    from evals import task_context_pilot_delivery_advisory_customer_pilot_acceptance as acceptance
    for arm in value['arms']:
        expected = [gate['criterion'] for gate in arm['criteria'] if gate['state'] != acceptance.STATES[0]]
        actual = [row['criterion'] for row in arm['review_items'] if 'criterion' in row]
        assert actual == expected
    assert not value['deployment_approved']
    assert not value['original_source_bytes_read_in_this_view']


def test_dashboard_reproduces_without_original_declarations_but_refuses_package_tampering(tmp_path):
    root, receipt, args, sources = make(tmp_path)
    result = operator.preview(root, receipt[package.PIN], confirmed=True)
    args[0].unlink()
    from pathlib import Path
    for item in sources.values():
        if item is not None:
            Path(item['path']).unlink()
    assert operator.preview(root, receipt[package.PIN], confirmed=True) == result
    path = root / package.JOINT
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview(root, receipt[package.PIN], confirmed=True)


def test_output_boundary_and_retained_dashboard_tampering_refused(tmp_path):
    root, receipt, _, _ = make(tmp_path)
    result = operator.preview(root, receipt[package.PIN], confirmed=True)
    with pytest.raises(ValueError):
        operator.export(root, receipt[package.PIN], root / 'dashboard', result[operator.PIN], confirmed=True)
    destination = tmp_path / 'dashboard'
    operator.export(root, receipt[package.PIN], destination, result[operator.PIN], confirmed=True)
    (destination / operator.HTML).write_bytes(b'<html>changed</html>')
    with pytest.raises(ValueError):
        operator.verify(root, receipt[package.PIN], destination, result[operator.PIN], confirmed=True)


def test_telemetry_history_provenance_visible_without_private_source_paths(tmp_path):
    from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_package_telemetry import retain
    args, _, _, _ = retain(tmp_path)
    receipt = package.preview(*args, confirmed=True)
    root = tmp_path / 'package'
    package.export(*args, root, receipt[package.PIN], confirmed=True)
    result = operator.preview(root, receipt[package.PIN], confirmed=True)
    target = tmp_path / 'dashboard'
    operator.export(root, receipt[package.PIN], target, result[operator.PIN], confirmed=True)
    value = json.loads((target / operator.REPORT).read_bytes())
    assert value['telemetry_provenance']['original_imported_evidence_path_count'] == 2
    assert b'Normalized telemetry provenance' in (target / operator.HTML).read_bytes()
    assert str(tmp_path).encode() not in (target / operator.REPORT).read_bytes()
