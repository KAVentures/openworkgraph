"""History-backed imports reproduce the exact latest immutable selection."""
import json

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_telemetry_revision_history as history
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_telemetry_revision_operator as revop
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_telemetry_operator as imported
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_telemetry_revision_history import retain
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_operator import save


def material(tmp_path):
    args, original, rows, first, second = retain(tmp_path)
    report = history.preview(*args, confirmed=True)
    source = (*args[:4], second / revop.SELECTION, report['latest_selection_bytes_sha256'])
    return source, args[4], args[5], report, original, first, second


def test_import_reproduces_exact_latest_selection_and_history_report(tmp_path):
    args, path, pin, report, _, _, second = material(tmp_path)
    options = {'history_path': path, 'history_pin': pin}
    receipt = imported.preview(*args, confirmed=True, **options)
    assert receipt['format'] == imported.FORMAT_V3
    assert receipt['selection_history_sha256'] == report[history.PIN]
    assert receipt['reproduced_selection_revision_count'] == 2
    assert receipt['observations_bytes_sha256'] == report['latest_observations_bytes_sha256']
    root = tmp_path / 'history-import'
    assert imported.export(*args, root=root, expected=receipt[imported.PIN], confirmed=True, **options) == receipt
    assert imported.verify(*args, root=root, expected=receipt[imported.PIN], confirmed=True, **options) == receipt
    assert json.loads((root / imported.HISTORY).read_bytes()) == report
    with pytest.raises(ValueError):
        imported.export(*args, root=second / 'new', expected=receipt[imported.PIN], confirmed=True, **options)


def test_same_latest_selection_bytes_may_be_retained_at_distinct_private_path(tmp_path):
    args, path, pin, report, _, _, _ = material(tmp_path)
    selection = json.loads(args[4].read_bytes())
    copy = save(tmp_path / 'latest-copy.json', selection)
    receipt = imported.preview(*args[:4], *copy, history_path=path, history_pin=pin, confirmed=True)
    assert receipt['selection_history_sha256'] == report[history.PIN]


def test_prior_changed_selection_not_latest_even_if_valid_against_catalog(tmp_path):
    args, path, pin, report, _, first, _ = material(tmp_path)
    prior = first / revop.SELECTION
    previous = json.loads(prior.read_bytes())
    # A distinct copy avoids the path-boundary refusal and exercises
    # exact final-selection identity validation itself.
    copy = save(tmp_path / 'prior-copy.json', previous)
    with pytest.raises(ValueError, match='latest declared revision'):
        imported.preview(*args[:4], *copy, history_path=path, history_pin=pin, confirmed=True)


@pytest.mark.parametrize('which', ['history', 'patch', 'revision_report'])
def test_tampering_refused_even_when_current_selection_is_unchanged(tmp_path, which):
    args, path, pin, report, original, first, _ = material(tmp_path)
    target = {'history': path, 'patch': original[6], 'revision_report': first / revop.REPORT}[which]
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        imported.preview(*args, history_path=path, history_pin=pin, confirmed=True)


def test_history_requires_exact_selection_and_complete_optional_pair(tmp_path):
    args, path, pin, report, _, _, _ = material(tmp_path)
    with pytest.raises(ValueError):
        imported.preview(*args[:4], history_path=path, history_pin=pin, confirmed=True)
    with pytest.raises(ValueError):
        imported.preview(*args, history_path=path, confirmed=True)
