"""Verified release context preparation, exclusive exports, and continuation."""
import json
from pathlib import Path

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_cohort_release_context as context
from evals import task_context_pilot_delivery_advisory_investigation_cohort_release_context_operator as operator
from evals import task_context_pilot_delivery_advisory_investigation_cohort_release_query as query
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
def context_source(retained_release_history, tmp_path):
    value = context.plan([context.entry(query.query('release', max_rows=1)),
                          context.entry(query.query('case_release', case_ids=['c1'], max_rows=1))],
                         max_pages=1)
    path, pin = save(tmp_path / 'context-plan.json', value)
    return retained_release_history, path, pin


@pytest.fixture
def retained_context(context_source, tmp_path):
    receipt = operator.preview(*context_source, confirmed=True)
    target = tmp_path / 'release-context'
    operator.export(*context_source, target, receipt[context.PIN], confirmed=True)
    return context_source, target, receipt


def test_exact_bundle_and_resume_round_trip(retained_context, tmp_path):
    args, target, receipt = retained_context
    assert receipt['page_count'] == 1
    assert not receipt['all_queries_complete_from_declared_start']
    assert operator.verify(*args, target, receipt[context.PIN], confirmed=True) == receipt
    assert sum(path.stat().st_size for path in target.iterdir()) <= receipt['max_total_bytes']
    continuation = (*args, target, receipt[context.PIN], 48, 131072)
    report = operator.preview_resume(*continuation, confirmed=True)
    resumed = tmp_path / 'resumed-plan.json'
    assert operator.export_resume(*continuation, resumed, report[operator.RESUME_PIN],
                                  confirmed=True) == report
    assert operator.verify_resume(*continuation, resumed, report[operator.RESUME_PIN],
                                  confirmed=True) == report
    second = operator.preview(args[0], resumed, report['resumed_plan_bytes_sha256'], confirmed=True)
    assert second['all_queries_complete_from_declared_start']
    assert not second['all_query_populations_included']
    assert not second['prior_context_consumption_verified']


@pytest.mark.parametrize('which', ['receipt', 'page', 'extra_file', 'missing_file'])
def test_exact_bundle_inventory_is_required(retained_context, which):
    args, target, receipt = retained_context
    if which == 'receipt':
        path = target / context.RECEIPT
        path.write_bytes(path.read_bytes() + b' ')
    elif which == 'page':
        path = target / 'page-001.json'
        path.write_bytes(path.read_bytes() + b' ')
    elif which == 'extra_file':
        (target / 'unexpected.txt').write_text('unexpected', encoding='utf-8')
    else:
        (target / 'page-001.json').unlink()
    with pytest.raises(ValueError):
        operator.verify(*args, target, receipt[context.PIN], confirmed=True)
    with pytest.raises(ValueError):
        operator.preview_resume(*args, target, receipt[context.PIN], 48, 131072, confirmed=True)


@pytest.mark.parametrize('which', ['history', 'plan', 'source_index'])
def test_tampered_original_context_inputs_are_refused(context_source, which):
    source, plan_path, plan_pin = context_source
    if which == 'history':
        path = source[1]
    elif which == 'plan':
        path = plan_path
    else:
        path = source[0][3][0][2][0]
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview(*context_source, confirmed=True)


def test_refuse_source_alias_and_wrong_pins(retained_context, tmp_path):
    args, target, receipt = retained_context
    source, plan_path, _ = args
    for path in (source[1], source[0][1], plan_path, target):
        with pytest.raises(ValueError):
            operator.export(*args, path, receipt[context.PIN], confirmed=True)
    continuation = (*args, target, receipt[context.PIN], 48, 131072)
    preview = operator.preview_resume(*continuation, confirmed=True)
    with pytest.raises(ValueError):
        operator.export_resume(*continuation, target / 'page-001.json',
                               preview[operator.RESUME_PIN], confirmed=True)
    with pytest.raises(ValueError):
        operator.preview_resume(*args, target, '0' * 64, 48, 131072, confirmed=True)
    wrong = tmp_path / 'wrong-bundle'
    with pytest.raises(ValueError):
        operator.export(*args, wrong, '0' * 64, confirmed=True)
    assert not wrong.exists()


def test_explicit_confirmation_and_cli():
    with pytest.raises(ValueError):
        operator.preview()
    parser = operator._parser()
    for name in ('preview', 'export', 'verify', 'preview-resume', 'export-resume', 'verify-resume'):
        with pytest.raises(SystemExit) as exc:
            parser.parse_args([name, '--help'])
        assert exc.value.code == 0
