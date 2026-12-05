"""Original release coverage and pages are independently reproduced from retained sources."""
import pytest

from evals import task_context_pilot_delivery_advisory_investigation_release_followup_coverage as coverage
from evals import task_context_pilot_delivery_advisory_investigation_release_followup_operator as operator
from evals import task_context_pilot_delivery_advisory_investigation_release_followup_query as query
from evals import task_context_pilot_delivery_advisory_investigation_release_followup_inspect as inspect
from test_task_context_pilot_delivery_advisory_investigation_release_plan_operator import (
    followup_source, followup_plan,
)
from test_task_context_pilot_delivery_advisory_investigation_release_decision_operator import (
    retained_release_return, decision_source,
)
from test_task_context_pilot_delivery_advisory_investigation_release_handoff_operator import (
    review_source, retained_review, returned_review,
)
from test_task_context_pilot_delivery_advisory_investigation_cohort_release_chain_operator import chain_sources
from test_task_context_pilot_delivery_advisory_investigation_cohort_release_context_operator import (
    context_source, retained_context,
)
from test_task_context_pilot_delivery_advisory_investigation_cohort_release_inspect import retained_release_history
from test_task_context_pilot_delivery_advisory_investigation_cohort_release_operator import release_sources
from test_task_context_pilot_delivery_advisory_investigation_cohort_revision_operator import releases
from test_task_context_pilot_delivery_advisory_investigation_cohort_operator import (
    frozen, indexed_cohort, retained_cohort,
)
from test_task_context_pilot_delivery_advisory_investigation_outcome_operator import (
    retained_histories, retained_protocol,
)
from test_task_context_pilot_delivery_advisory_investigation_history_operator import retained_history
from test_task_context_pilot_delivery_advisory_investigation_operator import (
    investigation, investigation_evidence, investigation_acceptance, human_source, save, retain,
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
def followup_coverage(followup_plan, tmp_path):
    args, path, pin, _ = followup_plan
    sources = ((args, path, pin), None, None)
    result = operator.preview(*sources, confirmed=True)
    target = tmp_path / 'followup-coverage.json'
    assert operator.export(*sources, target, result[coverage.PIN], confirmed=True) == result
    return sources, target, result


def test_exact_coverage_round_trip(followup_coverage, tmp_path):
    sources, path, result = followup_coverage
    assert operator.verify(*sources, path, result[coverage.PIN], confirmed=True) == result
    assert result['selected_fact_count'] == 2
    assert result['original_proposal_count'] == 1
    assert result['distinct_planned_task_count'] == 1
    assert result['fact_task_edge_count'] == 2
    assert all(row['followup_state'] == 'followup_evidence_unobserved' for row in result['facts'])
    assert not result['execution_authorized']
    assert str(tmp_path).encode() not in path.read_bytes()


def test_verified_page_round_trip_and_continuation(followup_coverage, tmp_path):
    sources, path, result = followup_coverage
    value = query.query('fact', max_rows=1)
    args = (sources, path, result[coverage.PIN], value, None)
    first = inspect.read(*args, confirmed=True)
    second = inspect.read(*args[:-1], first['next_cursor'], confirmed=True)
    assert first['rows'][0]['reference'] == 'r001'
    assert second['rows'][0]['reference'] == 'r002'
    assert second['next_cursor'] is None
    page = tmp_path / 'followup-page.json'
    assert inspect.export(*args, page, first[query.PIN], confirmed=True) == first
    assert inspect.verify(*args, page, first[query.PIN], confirmed=True) == first


@pytest.mark.parametrize('which', ['coverage', 'plan', 'decision'])
def test_tampered_followup_sources_refused(followup_coverage, which):
    sources, path, result = followup_coverage
    plan_source = sources[0]
    target = {'coverage': path, 'plan': plan_source[1], 'decision': plan_source[0][1]}[which]
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        inspect.read(sources, path, result[coverage.PIN], query.query('fact'), None, confirmed=True)


def test_output_boundary_and_explicit_confirmation(followup_coverage):
    sources, path, result = followup_coverage
    args = (sources, path, result[coverage.PIN], query.query('fact'), None)
    with pytest.raises(ValueError):
        inspect.read(*args)
    first = inspect.read(*args, confirmed=True)
    for target in (path, sources[0][1], sources[0][0][1]):
        with pytest.raises(ValueError):
            inspect.export(*args, target, first[query.PIN], confirmed=True)


def test_all_followup_coverage_cli_parsers():
    for module in (operator, inspect):
        parser = module._parser()
        for stage in ('plan', 'evidence', 'acceptance'):
            for action in ('preview', 'export', 'verify'):
                with pytest.raises(SystemExit) as exc:
                    parser.parse_args([stage + '-' + action, '--help'])
                assert exc.value.code == 0
