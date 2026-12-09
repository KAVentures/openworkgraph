"""Verified release context chain uses retained page bytes and original source custody."""
import pytest

from evals import task_context_pilot_delivery_advisory_investigation_cohort_release_context as context
from evals import task_context_pilot_delivery_advisory_investigation_cohort_release_context_operator as retained
from evals import task_context_pilot_delivery_advisory_investigation_cohort_release_chain as chain
from evals import task_context_pilot_delivery_advisory_investigation_cohort_release_chain_operator as operator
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
    investigation, investigation_evidence, investigation_acceptance, human_source, save,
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
def chain_sources(retained_context, tmp_path):
    args, first, receipt = retained_context
    source, plan_path, plan_pin = args
    first_stage = operator.stage(plan_path, plan_pin, first, receipt[context.PIN])
    resume_args = (*args, first, receipt[context.PIN], 48, 131072)
    result = retained.preview_resume(*resume_args, confirmed=True)
    second_plan = tmp_path / 'second-plan.json'
    retained.export_resume(*resume_args, second_plan, result[retained.RESUME_PIN], confirmed=True)
    second_args = (source, second_plan, result['resumed_plan_bytes_sha256'])
    second_receipt = retained.preview(*second_args, confirmed=True)
    second = tmp_path / 'second-context'
    retained.export(*second_args, second, second_receipt[context.PIN], confirmed=True)
    return source, [first_stage, operator.stage(second_plan, second_args[-1], second,
                                                second_receipt[context.PIN])]


def test_exact_chain_round_trip(chain_sources, tmp_path):
    result = operator.preview(*chain_sources, confirmed=True)
    assert result['stage_count'] == 2
    assert result['query_count'] == 2
    assert result['all_initial_query_populations_included']
    assert [row['emitted_rows'] for row in result['queries']] == [3, 3]
    assert not result['prior_context_consumption_verified']
    assert not result['execution_authorized']
    target = tmp_path / 'chain-report.json'
    assert operator.export(*chain_sources, target, result[chain.PIN], confirmed=True) == result
    assert operator.verify(*chain_sources, target, result[chain.PIN], confirmed=True) == result
    assert str(tmp_path).encode() not in target.read_bytes()
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.verify(*chain_sources, target, result[chain.PIN], confirmed=True)


@pytest.mark.parametrize('which', ['plan', 'receipt', 'page', 'history'])
def test_tampered_chain_sources_are_refused(chain_sources, which):
    source, rows = chain_sources
    if which == 'plan':
        target = rows[1][0]
    elif which == 'receipt':
        target = rows[0][2] / context.RECEIPT
    elif which == 'page':
        target = rows[1][2] / 'page-001.json'
    else:
        target = source[1]
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview(*chain_sources, confirmed=True)


def test_wrong_stage_order_and_output_boundary(chain_sources, tmp_path):
    source, rows = chain_sources
    with pytest.raises(ValueError):
        operator.preview(source, list(reversed(rows)), confirmed=True)
    with pytest.raises(ValueError):
        operator.preview(source, [rows[0], rows[0]], confirmed=True)
    result = operator.preview(*chain_sources, confirmed=True)
    for path in (rows[0][0], rows[1][2], rows[1][2] / 'page-001.json', source[1]):
        with pytest.raises(ValueError):
            operator.export(*chain_sources, path, result[chain.PIN], confirmed=True)
    path = tmp_path / 'wrong-chain.json'
    with pytest.raises(ValueError):
        operator.export(*chain_sources, path, '0' * 64, confirmed=True)
    assert not path.exists()


def test_explicit_confirmation_and_cli():
    with pytest.raises(ValueError):
        operator.preview()
    parser = operator._parser()
    for name in ('preview', 'export', 'verify'):
        with pytest.raises(SystemExit) as exc:
            parser.parse_args([name, '--help'])
        assert exc.value.code == 0
