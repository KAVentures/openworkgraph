"""Retained current-version worklist uses independently reproduced source custody."""
import pytest

from evals import task_context_pilot_delivery_advisory_investigation_lineage_worklist as worklist
from evals import task_context_pilot_delivery_advisory_investigation_lineage_worklist_operator as operator
from test_task_context_pilot_delivery_advisory_investigation_lineage_query_operator import query_source
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_progress_operator import retained_progress
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_operator import retained_chain


def test_worklist_round_trip(query_source, tmp_path):
    args, artifact = query_source
    result = operator.preview(*args, confirmed=True)
    assert result['current_version_number'] == 3
    assert result['current_planned_task_count'] == 1
    assert result['tasks'][0]['task_id'] == 'b'
    assert result['tasks'][0]['suggested_local_operation'] == 'declare_current_version_evidence'
    assert not result['execution_authorized']
    target = tmp_path / 'worklist.json'
    assert operator.export(*args, target, result[worklist.PIN], confirmed=True) == result
    assert operator.verify(*args, target, result[worklist.PIN], confirmed=True) == result
    assert str(tmp_path).encode() not in target.read_bytes()
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.verify(*args, target, result[worklist.PIN], confirmed=True)


@pytest.mark.parametrize('which', ['progress', 'artifact', 'lineage'])
def test_tampered_sources_refused(query_source, which):
    args, artifact = query_source
    target = {'progress': args[1], 'artifact': artifact, 'lineage': args[0][3]}[which]
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview(*args, confirmed=True)


def test_no_overwrite_and_confirmation(query_source):
    args, artifact = query_source
    result = operator.preview(*args, confirmed=True)
    for target in (args[1], artifact, args[0][3]):
        with pytest.raises(ValueError):
            operator.export(*args, target, result[worklist.PIN], confirmed=True)
    with pytest.raises(ValueError):
        operator.preview(*args)


def test_cli_source_kinds():
    parser = operator._parser()
    for source in ('mixed', 'release'):
        for operation in ('preview', 'export', 'verify'):
            with pytest.raises(SystemExit) as exc:
                parser.parse_args([source + '-' + operation, '--help'])
            assert exc.value.code == 0
