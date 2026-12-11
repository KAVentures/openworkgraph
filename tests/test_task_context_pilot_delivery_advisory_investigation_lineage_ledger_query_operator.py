"""Fast inspection and source-reproduced query export have distinct guarantees."""
from pathlib import Path

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_lineage_ledger as ledger
from evals import task_context_pilot_delivery_advisory_investigation_lineage_ledger_operator as retained
from evals import task_context_pilot_delivery_advisory_investigation_lineage_ledger_query as query
from evals import task_context_pilot_delivery_advisory_investigation_lineage_ledger_query_operator as operator
from test_task_context_pilot_delivery_advisory_investigation_lineage_ledger_operator import retained_ledger
from test_task_context_pilot_delivery_advisory_investigation_lineage_revision_session_operator import evidence_intent, complete
from test_task_context_pilot_delivery_advisory_investigation_lineage_scope_operator import scope_source
from test_task_context_pilot_delivery_advisory_investigation_lineage_query_operator import query_source
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_progress_operator import retained_progress
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_operator import retained_chain, save


@pytest.fixture
def query_material(retained_ledger, tmp_path):
    args, index, source, artifact = retained_ledger
    report = retained.preview(*args, confirmed=True)
    path = tmp_path / 'ledger.json'
    retained.export(*args, path, report[ledger.PIN], confirmed=True)
    return (*args, path, report[ledger.PIN]), index, artifact


def test_fast_and_reproduced_pages_have_same_rows_but_distinct_provenance(query_material, tmp_path):
    args, _, _ = query_material
    value = query.query(max_rows=1)
    fast = operator.read_pinned(*args[2:], value, confirmed=True)
    actual = operator.preview(*args, value, confirmed=True)
    assert fast['page'] == actual['page']
    assert fast['independent_retained_report_digest_checked']
    assert not fast['source_chain_reproduced_in_this_operation']
    assert fast['ledger_index_bytes_sha256'] is None
    assert actual['source_chain_reproduced_in_this_operation']
    assert actual['ledger_index_bytes_sha256'] == args[1]
    assert fast[operator.PIN] != actual[operator.PIN]
    assert not actual['execution_authorized']
    cursor = fast['page']['next_cursor']
    second = operator.read_pinned(*args[2:], value, cursor, confirmed=True)
    assert second['page']['rows_before_page'] == 1
    assert second['page']['rows'][0]['transition_number'] == 2
    path = tmp_path / 'query.json'
    assert operator.export(*args, value, None, path, actual[operator.PIN], confirmed=True) == actual
    assert operator.verify(*args, value, None, path, actual[operator.PIN], confirmed=True) == actual


def test_fast_inspection_does_not_claim_source_reproduction_when_source_changes(query_material):
    args, _, artifact = query_material
    value = query.query()
    first = operator.read_pinned(*args[2:], value, confirmed=True)
    artifact.write_bytes(artifact.read_bytes() + b' ')
    second = operator.read_pinned(*args[2:], value, confirmed=True)
    assert second == first
    assert not second['source_chain_reproduced_in_this_operation']
    with pytest.raises(ValueError):
        operator.preview(*args, value, confirmed=True)


@pytest.mark.parametrize('which', ['report', 'report_pin', 'index', 'output_alias', 'fast_pin'])
def test_exact_report_index_and_output_boundaries(query_material, tmp_path, which):
    args, index, _ = query_material
    value = query.query()
    if which == 'report':
        args[2].write_bytes(args[2].read_bytes() + b' ')
        with pytest.raises(ValueError):
            operator.read_pinned(*args[2:], value, confirmed=True)
    elif which == 'report_pin':
        with pytest.raises(ValueError):
            operator.preview(*args[:3], '0' * 64, value, confirmed=True)
    elif which == 'index':
        args[0].write_bytes(args[0].read_bytes() + b' ')
        with pytest.raises(ValueError):
            operator.preview(*args, value, confirmed=True)
    elif which == 'output_alias':
        result = operator.preview(*args, value, confirmed=True)
        root = Path(index['transitions'][0]['root'])
        for path in (args[0], args[2], root, root / 'updated-scope.json'):
            with pytest.raises(ValueError):
                operator.export(*args, value, None, path, result[operator.PIN], confirmed=True)
    else:
        result = operator.read_pinned(*args[2:], value, confirmed=True)
        target = tmp_path / 'wrong-query.json'
        with pytest.raises(ValueError):
            operator.export(*args, value, None, target, result[operator.PIN], confirmed=True)
        assert not target.exists()


def test_explicit_confirmation_and_cli():
    with pytest.raises(ValueError):
        operator.read_pinned('/private/ledger.json', 'a' * 64, query.query())
    parser = operator._parser()
    for name in ('read-pinned', 'preview', 'export', 'verify'):
        with pytest.raises(SystemExit) as exc:
            parser.parse_args([name, '--help'])
        assert exc.value.code == 0
