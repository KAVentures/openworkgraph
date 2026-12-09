"""Verified retained history query against independently recomputed snapshots."""
import pytest

from evals import task_context_pilot_delivery_advisory_investigation_history as history
from evals import task_context_pilot_delivery_advisory_investigation_history_operator as archive
from evals import task_context_pilot_delivery_advisory_investigation_history_query as query
from evals import task_context_pilot_delivery_advisory_investigation_history_inspect as inspect
from test_task_context_pilot_delivery_advisory_investigation_history_operator import retained_history, indexed_history
from test_task_context_pilot_delivery_advisory_investigation_operator import (
    investigation, investigation_evidence, investigation_acceptance, human_source,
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
def retained_report(indexed_history, tmp_path):
    base, index, index_pin, _ = indexed_history
    report = archive.preview(base, index, index_pin, confirmed=True)
    path = tmp_path / 'history.json'
    archive.export(base, index, index_pin, path, report[history.PIN], confirmed=True)
    return base, index, index_pin, path, report[history.PIN]


def test_history_page_round_trip(retained_report, tmp_path):
    value = query.query('artifact_transition', slot_ids=['metric'], max_rows=1)
    args = (*retained_report, value, None)
    first = inspect.read(*args, confirmed=True)
    assert first['coverage']['matching_rows'] == 4
    assert first['rows'][0]['change'] == 'observed_retained_after_gap'
    assert first['rows'][0]['before'] is None
    target = tmp_path / 'history-page.json'
    assert inspect.export(*args, target, first[query.PIN], confirmed=True) == first
    assert inspect.verify(*args, target, first[query.PIN], confirmed=True) == first
    assert str(tmp_path).encode() not in target.read_bytes()
    second = inspect.read(*args[:-1], first['next_cursor'], confirmed=True)
    assert second['coverage']['rows_before_page'] == 1
    assert second['rows'][0]['change'] == 'same_retained_bytes'
    assert not second['execution_authorized']


def test_wrong_report_pin_and_report_tamper(retained_report):
    args = (*retained_report, query.query('task_snapshot'), None)
    with pytest.raises(ValueError):
        inspect.read(*args[:4], '0' * 64, *args[5:], confirmed=True)
    path = retained_report[3]
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        inspect.read(*args, confirmed=True)


def test_source_index_cannot_be_output(retained_report):
    args = (*retained_report, query.query('task_snapshot'), None)
    result = inspect.read(*args, confirmed=True)
    for path in retained_report[1], retained_report[3], retained_report[0][1]:
        with pytest.raises(ValueError):
            inspect.export(*args, path, result[query.PIN], confirmed=True)


def test_requires_explicit_confirmation(retained_report):
    with pytest.raises(ValueError):
        inspect.read(*retained_report, query.query('task_snapshot'), None)


def test_help_commands():
    parser = inspect._parser()
    for name in ('preview', 'export', 'verify'):
        with pytest.raises(SystemExit) as exc:
            parser.parse_args([name, '--help'])
        assert exc.value.code == 0
