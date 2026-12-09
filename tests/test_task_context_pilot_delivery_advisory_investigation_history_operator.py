"""Retained investigation history is reconstructed from exact original custody."""
from copy import deepcopy
import json
from pathlib import Path

import pytest

from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_advisory_investigation_operator as operator
from evals import task_context_pilot_delivery_advisory_investigation_history as history
from evals import task_context_pilot_delivery_advisory_investigation_history_operator as archive
from test_task_context_pilot_delivery_advisory_investigation_operator import (
    investigation, investigation_evidence, investigation_acceptance, human_source, retain, save,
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


@pytest.fixture
def retained_history(investigation_acceptance, tmp_path):
    args = investigation_acceptance
    ev_args, ev_report, ev_pin = args[:3]
    base = ev_args[:3]
    decision_report, decision_pin, _ = retain('acceptance', args, tmp_path / 'accepted.json')
    ev = archive.evidence_entry(*ev_args[3:], ev_report, ev_pin)
    decision = archive.acceptance_entry(*args[3:], decision_report, decision_pin)
    rows = [archive.entry('before', '2027-01-04'),
            archive.entry('evidence', '2027-01-05', ev),
            archive.entry('accepted', '2027-01-06', ev, decision),
            archive.entry('unobserved', '2027-01-07'),
            archive.entry('again', '2027-01-08', ev, decision)]
    return base, rows


@pytest.fixture
def indexed_history(retained_history, tmp_path):
    base, rows = retained_history
    value = archive.index(base[-1], rows)
    # This fixture writes the explicit private index directly; the public
    # authoring preview/export path is separately exercised below.
    path, pin = save(tmp_path / 'history-index.json', value)
    return base, path, pin, rows


def test_history_round_trip(indexed_history, tmp_path):
    base, path, pin, rows = indexed_history
    report = archive.preview(base, path, pin, confirmed=True)
    assert report['snapshot_count'] == 5
    assert report['task_count'] == 1
    task = report['task_histories'][0]
    assert task['transitions'][0]['evidence_change'] == 'observed_after_gap'
    assert task['transitions'][1]['acceptance_change'] == 'observed_after_gap'
    assert task['transitions'][2]['artifact_changes'][0]['change'] == 'report_became_unobserved'
    assert task['transitions'][3]['artifact_changes'][0]['change'] == 'observed_retained_after_gap'
    assert task['retained_slot_digest_count'] == 2
    assert not report['execution_authorized']
    assert not report['chronology_independently_verified']
    target = tmp_path / 'history.json'
    assert archive.export(base, path, pin, target, report[history.PIN], confirmed=True) == report
    assert archive.verify(base, path, pin, target, report[history.PIN], confirmed=True) == report
    assert str(tmp_path).encode() not in target.read_bytes()
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        archive.verify(base, path, pin, target, report[history.PIN], confirmed=True)


def test_index_authoring(retained_history, tmp_path):
    base, rows = retained_history
    target = tmp_path / 'authored.json'
    pin = archive.preview_index(base, rows, confirmed=True)
    assert archive.export_index(base, rows, target, pin, confirmed=True) == pin
    assert collector.sha(target.read_bytes()) == pin
    assert json.loads(target.read_bytes()) == archive.index(base[-1], rows)


@pytest.mark.parametrize('which', ['evidence_declaration', 'artifact_index', 'evidence_report',
                                  'acceptance_declaration', 'acceptance_report', 'raw_artifact'])
def test_tampered_snapshot_custody_refused(indexed_history, which):
    base, path, pin, rows = indexed_history
    ev, decision = rows[2]['evidence'], rows[2]['acceptance']
    paths = {'evidence_declaration': ev['declaration'], 'artifact_index': ev['artifact_index'],
             'evidence_report': ev['report'], 'acceptance_declaration': decision['declaration'],
             'acceptance_report': decision['report']}
    paths['raw_artifact'] = json.loads(Path(ev['artifact_index']).read_bytes())['artifacts'][0]['path']
    source = Path(paths[which])
    source.write_bytes(source.read_bytes() + b' ')
    with pytest.raises(ValueError):
        archive.preview(base, path, pin, confirmed=True)


@pytest.mark.parametrize('fault', ['different_pin', 'different_role', 'nested_path', 'duplicate_label',
                                  'reverse_date', 'relative_path', 'extra_field'])
def test_invalid_snapshot_index_refused(retained_history, fault):
    base, rows = retained_history
    rows = deepcopy(rows)
    if fault == 'different_pin':
        rows[-1]['evidence']['report_sha256'] = '0' * 64
    elif fault == 'different_role':
        rows[-1]['acceptance']['report'] = rows[-1]['evidence']['report']
    elif fault == 'nested_path':
        rows[-1]['evidence']['report'] += '/nested'
    elif fault == 'duplicate_label':
        rows[-1]['snapshot_id'] = rows[0]['snapshot_id'].upper()
    elif fault == 'reverse_date':
        rows[-1]['declared_date'] = '2027-01-01'
    elif fault == 'relative_path':
        rows[-1]['evidence']['report'] = 'relative.json'
    else:
        rows[0]['approved'] = True
    with pytest.raises(ValueError):
        archive.index(base[-1], rows)


def test_report_cannot_overwrite_input_artifacts(indexed_history, tmp_path):
    base, path, pin, rows = indexed_history
    report = archive.preview(base, path, pin, confirmed=True)
    ev = rows[1]['evidence']
    artifact = json.loads(Path(ev['artifact_index']).read_bytes())['artifacts'][0]['path']
    for target in (path, Path(ev['report']), Path(artifact), base[1]):
        with pytest.raises(ValueError):
            archive.export(base, path, pin, target, report[history.PIN], confirmed=True)
    wrong = tmp_path / 'wrong-report.json'
    with pytest.raises(ValueError):
        archive.export(base, path, pin, wrong, '0' * 64, confirmed=True)
    assert not wrong.exists()


def test_explicit_confirmation_required(indexed_history):
    base, path, pin, rows = indexed_history
    with pytest.raises(ValueError):
        archive.preview(base, path, pin)


def test_all_cli_commands_parse_help():
    parser = archive._parser()
    for name in ('preview-index', 'export-index', 'preview', 'export', 'verify'):
        with pytest.raises(SystemExit) as exc:
            parser.parse_args([name, '--help'])
        assert exc.value.code == 0


def test_history_reproduces_original_plan_once_per_independent_pass(indexed_history, monkeypatch):
    base, path, pin, rows = indexed_history
    original = operator._plan_retained
    calls = []

    def counted(*args, **kwargs):
        calls.append(args[2])
        return original(*args, **kwargs)

    monkeypatch.setattr(operator, '_plan_retained', counted)
    result = archive.preview(base, path, pin, confirmed=True)
    assert result['snapshot_count'] == len(rows)
    assert calls == [base[-1], base[-1]]


def test_history_second_pass_detects_changed_artifact(indexed_history, monkeypatch):
    base, path, pin, rows = indexed_history
    original = archive._read_pass
    calls = []

    def changed(*args, **kwargs):
        result = original(*args, **kwargs)
        calls.append(True)
        if len(calls) == 1:
            source = rows[1]['evidence']
            artifact = Path(json.loads(Path(source['artifact_index']).read_bytes())['artifacts'][0]['path'])
            artifact.write_bytes(artifact.read_bytes() + b' ')
        return result

    monkeypatch.setattr(archive, '_read_pass', changed)
    with pytest.raises(ValueError):
        archive.preview(base, path, pin, confirmed=True)
