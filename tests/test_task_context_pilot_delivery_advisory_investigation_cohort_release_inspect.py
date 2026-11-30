"""Original release custody is required for every retained page."""
import json
from pathlib import Path

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_cohort_release_history as history
from evals import task_context_pilot_delivery_advisory_investigation_cohort_release_operator as archive
from evals import task_context_pilot_delivery_advisory_investigation_cohort_release_query as query
from evals import task_context_pilot_delivery_advisory_investigation_cohort_release_inspect as inspect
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
def retained_release_history(release_sources, tmp_path):
    args = (*release_sources, 'require_exact_retention')
    original = archive.preview(*args, confirmed=True)
    target = tmp_path / 'history.json'
    archive.export(*args, target, original[history.PIN], confirmed=True)
    return args, target, original[history.PIN]


def test_verified_release_query_round_trip_and_continuation(retained_release_history, tmp_path):
    value = query.query('case_release', case_ids=['c1'], max_rows=1)
    args = (*retained_release_history, value, None)
    first = inspect.read(*args, confirmed=True)
    assert first['coverage']['matching_rows'] == 3
    assert first['rows'][0]['outcome_report_sha256'] is None
    second = inspect.read(*retained_release_history, value, first['next_cursor'], confirmed=True)
    assert second['rows'][0]['release_number'] == 2
    assert second['rows'][0]['pair_comparable']
    assert not first['execution_authorized']
    target = tmp_path / 'query-page.json'
    assert inspect.export(*args, target, first[query.PIN], confirmed=True) == first
    assert inspect.verify(*args, target, first[query.PIN], confirmed=True) == first
    assert str(tmp_path).encode() not in target.read_bytes()
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        inspect.verify(*args, target, first[query.PIN], confirmed=True)


@pytest.mark.parametrize('which', ['history', 'index', 'outcome'])
def test_tampered_original_sources_refused(retained_release_history, which):
    args, history_path, pin = retained_release_history
    if which == 'history':
        path = history_path
    elif which == 'index':
        path = args[3][0][2][0]
    else:
        path = Path(json.loads(args[3][1][2][0].read_bytes())['cases'][0]['source']['outcome_report'])
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        inspect.read(args, history_path, pin, query.query('release'), None, confirmed=True)


def test_protected_paths_and_wrong_pin(retained_release_history, tmp_path):
    args = (*retained_release_history, query.query('release'), None)
    first = inspect.read(*args, confirmed=True)
    source, report, pin = retained_release_history
    for target in (report, source[1], source[3][0][2][0], source[3][1][2][2]):
        with pytest.raises(ValueError):
            inspect.export(*args, target, first[query.PIN], confirmed=True)
    with pytest.raises(ValueError):
        inspect.read(source, report, '0' * 64, query.query('release'), None, confirmed=True)
    target = tmp_path / 'wrong-pin.json'
    with pytest.raises(ValueError):
        inspect.export(*args, target, '0' * 64, confirmed=True)
    assert not target.exists()


def test_explicit_local_confirmation_and_cli():
    with pytest.raises(ValueError):
        inspect.read()
    parser = inspect._parser()
    for name in ('preview', 'export', 'verify'):
        with pytest.raises(SystemExit) as exc:
            parser.parse_args([name, '--help'])
        assert exc.value.code == 0
