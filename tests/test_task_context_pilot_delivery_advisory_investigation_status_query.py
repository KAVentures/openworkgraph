"""Verified status uses original retained stage custody, not free-standing reports."""
import pytest

from evals import task_context_pilot_delivery_advisory_investigation_status as status
from evals import task_context_pilot_delivery_advisory_investigation_status_query as query
from test_task_context_pilot_delivery_advisory_investigation_operator import (
    investigation, investigation_evidence, investigation_acceptance, human_source, retain,
)
from test_task_context_pilot_delivery_advisory_mixed_human import declaration
from test_task_context_pilot_delivery_advisory_mixed_review import retained_packet, retained_return
from test_task_context_pilot_delivery_advisory_mixed_context import planned_mixed
from test_task_context_pilot_delivery_advisory_evidence_query import verified
from test_task_context_pilot_delivery_advisory_status_continuity import snapshots
from test_task_context_pilot_delivery_advisory_workbench_status import declared, rounds
from test_task_context_pilot_delivery_advisory_workbench import kit
from test_task_context_pilot_delivery_advisory_batch import exported
from test_task_context_pilot_delivery_advisory_packet_plan import original, plan
from test_task_context_pilot_delivery_registered_continuity import registered_pair


def test_plan_only_status(investigation):
    args, path, pin, _ = investigation
    result = query.read(args, path, pin, None, None, status.query('task'), None, confirmed=True)
    assert result['rows'][0]['retained_artifact_count'] is None
    assert result['rows'][0]['suggested_local_operation'] == 'await_task_evidence'


def test_evidence_status(investigation_evidence):
    args, path, pin, _ = investigation_evidence
    result = query.read(*args[:3], (args, path, pin), None, status.query('task'), None,
                        confirmed=True)
    assert result['rows'][0]['retained_artifact_count'] == 2
    assert result['rows'][0]['suggested_local_operation'] == 'await_local_acceptance'


def test_accepted_status_round_trip(investigation_acceptance, tmp_path):
    original = investigation_acceptance
    path, pin, _ = retain('acceptance', original, tmp_path / 'accepted.json')
    args = (*original[0][:3], original[:3], (original, path, pin), status.query('task'), None)
    page = query.read(*args, confirmed=True)
    assert page['rows'][0]['suggested_local_operation'] == 'retain_local_acceptance_declaration'
    assert not page['production_deployment_approved']
    assert not page['execution_authorized']
    target = tmp_path / 'status.json'
    assert query.export(*args, target, page[status.PIN], confirmed=True) == page
    assert query.verify(*args, target, page[status.PIN], confirmed=True) == page
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        query.verify(*args, target, page[status.PIN], confirmed=True)


def test_wrong_evidence_scope_rejected(investigation_evidence):
    args, path, pin, _ = investigation_evidence
    altered = (*args[:2], '0' * 64, *args[3:])
    with pytest.raises(ValueError):
        query.read(*args[:3], (altered, path, pin), None, status.query('task'), None,
                   confirmed=True)


def test_original_artifact_tamper_refused(investigation_evidence):
    args, path, pin, _ = investigation_evidence
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        query.read(*args[:3], (args, path, pin), None, status.query('task'), None,
                   confirmed=True)


def test_no_overwrite_of_original_source(investigation):
    args, path, pin, _ = investigation
    params = (args, path, pin, None, None, status.query('task'), None)
    page = query.read(*params, confirmed=True)
    with pytest.raises(ValueError):
        query.export(*params, path, page[status.PIN], confirmed=True)


def test_all_cli_stage_parsers():
    parser = query._parser()
    for stage in ('plan', 'evidence', 'acceptance'):
        for operation in ('preview', 'export', 'verify'):
            with pytest.raises(SystemExit) as exc:
                parser.parse_args([stage + '-' + operation, '--help'])
            assert exc.value.code == 0


def test_accepted_status_reproduces_original_plan_once_per_pass(investigation_acceptance, tmp_path, monkeypatch):
    original = investigation_acceptance
    path, pin, _ = retain('acceptance', original, tmp_path / 'counted-acceptance.json')
    args = (*original[0][:3], original[:3], (original, path, pin), status.query('task'), None)
    verify_plan = query.operator._plan_retained
    calls = []

    def counted(*args, **kwargs):
        calls.append(args[2])
        return verify_plan(*args, **kwargs)

    monkeypatch.setattr(query.operator, '_plan_retained', counted)
    result = query.read(*args, confirmed=True)
    assert result['rows'][0]['suggested_local_operation'] == 'retain_local_acceptance_declaration'
    assert calls == [args[2], args[2]]


def test_status_cannot_overwrite_retained_acceptance(investigation_acceptance, tmp_path):
    original = investigation_acceptance
    path, pin, _ = retain('acceptance', original, tmp_path / 'protected-acceptance.json')
    args = (*original[0][:3], original[:3], (original, path, pin), status.query('task'), None)
    page = query.read(*args, confirmed=True)
    with pytest.raises(ValueError):
        query.export(*args, path, page[status.PIN], confirmed=True)
