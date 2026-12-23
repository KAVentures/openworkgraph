"""Pinned trial retrieval is distinct from independently reproduced attempt custody."""
from pathlib import Path

import pytest

from evals import task_context_pilot_delivery_advisory_trial_matrix as matrix
from evals import task_context_pilot_delivery_advisory_trial_query as query
from evals import task_context_pilot_delivery_advisory_investigation_worklist_trial_operator as retained
from evals import task_context_pilot_delivery_advisory_investigation_worklist_trial_query_operator as operator
from test_task_context_pilot_delivery_advisory_investigation_worklist_trial_operator import observed_trial, frozen_trial
from test_task_context_pilot_delivery_advisory_investigation_worklist_exchange_operator import prepared
from test_task_context_pilot_delivery_advisory_investigation_lineage_scope_operator import scope_source
from test_task_context_pilot_delivery_advisory_investigation_lineage_query_operator import query_source
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_progress_operator import retained_progress
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_operator import retained_chain


@pytest.fixture
def material(observed_trial, tmp_path):
    args, roster, artifact, calls, _ = observed_trial
    report = retained.preview(*args, confirmed=True)
    path = tmp_path / 'trial-report.json'
    retained.export(*args, path, report[matrix.PIN], confirmed=True)
    return (*args, path, report[matrix.PIN]), roster, artifact, calls


def fast_args(args):
    return (*args[2:4], *args[6:8])


def test_fast_and_source_reproduced_queries_have_distinct_provenance(material, tmp_path):
    args, _, artifact, calls = material
    value = query.query(max_rows=1)
    fast = operator.read_pinned(*fast_args(args), value, confirmed=True)
    result = operator.preview(*args, value, confirmed=True)
    assert fast['page'] == result['page']
    assert not fast['retained_attempt_sources_reproduced_in_this_operation']
    assert result['retained_attempt_sources_reproduced_in_this_operation']
    assert result['source_index_bytes_sha256'] == args[1]
    assert result['attempt_index_bytes_sha256'] == args[5]
    assert result[operator.PIN] != fast[operator.PIN]
    assert not result['execution_authorized']
    assert str(artifact).encode() not in operator.canonical(result)
    cursor = result['page']['next_cursor']
    second = operator.read_pinned(*fast_args(args), value, cursor, confirmed=True)
    assert second['page']['rows'][0]['trial_id'] == 'v0002'
    target = tmp_path / 'query.json'
    assert operator.export(*args, value, None, target, result[operator.PIN], confirmed=True) == result
    assert operator.verify(*args, value, None, target, result[operator.PIN], confirmed=True) == result
    assert len(calls) == 3


def test_fast_read_does_not_claim_source_reproduction_when_attempt_changes(material):
    args, roster, _, calls = material
    value = query.query()
    first = operator.read_pinned(*fast_args(args), value, confirmed=True)
    root = Path(roster['trials'][0]['attempt']['result_root'])
    path = root / 'response.json'
    path.write_bytes(path.read_bytes() + b' ')
    assert operator.read_pinned(*fast_args(args), value, confirmed=True) == first
    with pytest.raises(ValueError):
        operator.preview(*args, value, confirmed=True)
    assert len(calls) == 3


@pytest.mark.parametrize('which', ['spec', 'report', 'source_index', 'attempt_index'])
def test_exact_retained_inputs_required(material, which):
    args, _, _, calls = material
    path = {'spec': args[2], 'report': args[6], 'source_index': args[0], 'attempt_index': args[4]}[which]
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview(*args, query.query(), confirmed=True)
    if which in ('spec', 'report'):
        with pytest.raises(ValueError):
            operator.read_pinned(*fast_args(args), query.query(), confirmed=True)
    assert len(calls) == 3


def test_output_alias_and_fast_pin_cannot_be_used_for_source_export(material, tmp_path):
    args, roster, artifact, calls = material
    value = query.query()
    result = operator.preview(*args, value, confirmed=True)
    first = roster['trials'][0]['attempt']
    for path in (args[0], args[2], args[4], args[6], artifact, Path(first['result_root']),
                 Path(first['approval']['path'])):
        with pytest.raises(ValueError):
            operator.export(*args, value, None, path, result[operator.PIN], confirmed=True)
    fast = operator.read_pinned(*fast_args(args), value, confirmed=True)
    target = tmp_path / 'wrong-query.json'
    with pytest.raises(ValueError):
        operator.export(*args, value, None, target, fast[operator.PIN], confirmed=True)
    assert not target.exists()
    assert len(calls) == 3


def test_cli_operations():
    parser = operator._parser()
    for command in ('read-pinned', 'preview', 'export', 'verify'):
        with pytest.raises(SystemExit) as exc:
            parser.parse_args([command, '--help'])
        assert exc.value.code == 0
    with pytest.raises(ValueError):
        operator.read_pinned('/private/spec', 'a' * 64, '/private/report', 'b' * 64, query.query())
