"""Retained version progress query and complete-row pagination."""
import pytest

from evals import task_context_pilot_delivery_advisory_investigation_plan_lineage_progress as progress
from evals import task_context_pilot_delivery_advisory_investigation_plan_lineage_progress_operator as retained
from evals import task_context_pilot_delivery_advisory_investigation_lineage_query as query
from evals import task_context_pilot_delivery_advisory_investigation_lineage_query_operator as operator
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_progress_operator import retained_progress
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_operator import retained_chain


@pytest.fixture
def query_source(retained_progress, tmp_path):
    args, artifact = retained_progress
    result = retained.preview(*args, confirmed=True)
    target = tmp_path / 'progress.json'
    retained.export(*args, target, result[progress.PIN], confirmed=True)
    return (args, target, result[progress.PIN]), artifact


def test_verified_progress_page_and_continuation(query_source, tmp_path):
    args, _ = query_source
    value = query.query('task_occurrence', max_rows=1)
    first = operator.read(*args, value, None, confirmed=True)
    second = operator.read(*args, value, first['next_cursor'], confirmed=True)
    assert first['rows_before_page'] == 0
    assert second['rows_before_page'] == 1
    assert first['total_rows_before_filters'] == 6
    target = tmp_path / 'lineage-page.json'
    assert operator.export(*args, value, None, target, first[query.PIN], confirmed=True) == first
    assert operator.verify(*args, value, None, target, first[query.PIN], confirmed=True) == first


def test_query_returns_uninherited_earlier_acceptance(query_source):
    args, _ = query_source
    value = query.query('task_occurrence', earlier_acceptance_uninherited_only=True)
    result = operator.read(*args, value, None, confirmed=True)
    assert result['matching_rows'] == 1
    assert result['rows'][0]['task_id'] == 'a'
    assert result['rows'][0]['version_number'] == 2


@pytest.mark.parametrize('which', ['progress', 'artifact', 'lineage'])
def test_tampered_sources_are_refused(query_source, which):
    args, artifact = query_source
    target = {'progress': args[1], 'artifact': artifact, 'lineage': args[0][3]}[which]
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.read(*args, query.query('version'), None, confirmed=True)


def test_output_boundary_and_explicit_confirmation(query_source):
    args, artifact = query_source
    value = query.query('version')
    with pytest.raises(ValueError):
        operator.read(*args, value, None)
    page = operator.read(*args, value, None, confirmed=True)
    for target in (args[1], artifact, args[0][3]):
        with pytest.raises(ValueError):
            operator.export(*args, value, None, target, page[query.PIN], confirmed=True)


def test_cli_source_types_and_operations():
    parser = operator._parser()
    for source in ('mixed', 'release'):
        for operation in ('preview', 'export', 'verify'):
            with pytest.raises(SystemExit) as exc:
                parser.parse_args([source + '-' + operation, '--help'])
            assert exc.value.code == 0
