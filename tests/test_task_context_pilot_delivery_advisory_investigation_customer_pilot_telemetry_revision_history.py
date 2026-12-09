"""Selection history recomputes every original patch and exact retained package."""
import json

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_telemetry_revision_history_operator as history
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_telemetry_revision_operator as revop
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_telemetry_operator as imported
from evals import task_context_pilot_delivery_advisory_customer_pilot_telemetry_revision as revision
from evals import task_context_pilot_delivery_advisory_customer_pilot_telemetry as telemetry
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_telemetry_revision_operator import sources
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_operator import save


def retain(tmp_path):
    args, original_paths = sources(tmp_path)
    first = revop.preview(*args, confirmed=True)
    first_root = tmp_path / 'first-revision'
    revop.export(*args, root=first_root, expected=first[revop.PIN], confirmed=True)
    previous = json.loads((first_root / revop.SELECTION).read_bytes())
    spec = json.loads(args[0].read_bytes())
    catalog = imported.preview_catalog(*args[:4], confirmed=True)
    change = revision.change(previous['fields'][0], 'pending', None, 'Reopen original field')
    next_patch = revision.specification(spec, args[1], catalog, catalog[telemetry.CATALOG_PIN],
                                        previous, first['revised_selection_bytes_sha256'], 'revision-b', [change])
    patch = save(tmp_path / 'second-patch.json', next_patch)
    second_args = (*args[:4], first_root / revop.SELECTION, first['revised_selection_bytes_sha256'], *patch)
    second = revop.preview(*second_args, confirmed=True)
    second_root = tmp_path / 'second-revision'
    revop.export(*second_args, root=second_root, expected=second[revop.PIN], confirmed=True)
    rows = [history.entry(*args[6:8], first_root, first[revop.PIN]),
            history.entry(*patch, second_root, second[revop.PIN])]
    authored = history.author(*args[:6], rows, confirmed=True)
    index = save(tmp_path / 'history.json', authored['history_index'])
    return (*args[:4], *index), args, rows, first_root, second_root


def test_ordered_history_reproduces_reopened_selection_and_retains_prior_decisions(tmp_path):
    args, original, rows, first, second = retain(tmp_path)
    result = history.preview(*args, confirmed=True)
    assert result['revision_count'] == 2
    assert result['total_explicit_field_revision_count'] == 2
    assert result['distinct_revised_field_count'] == 1
    assert result['latest_selection_bytes_sha256'] == result['initial_selection_bytes_sha256']
    assert result['reappearing_selection_identity_count'] == 1
    assert result['all_declared_revision_packages_reproduced']
    assert not result['historical_completeness_verified']
    assert b'Reopen original field' not in history.canonical(result)
    assert str(tmp_path).encode() not in history.canonical(result)
    target = tmp_path / 'history-report.json'
    assert history.export(*args, target=target, expected=result[history.PIN], confirmed=True) == result
    assert history.verify(*args, target=target, expected=result[history.PIN], confirmed=True) == result


@pytest.mark.parametrize('which', ['order', 'duplicate', 'receipt', 'patch', 'first_selection', 'second_report'])
def test_tampered_or_out_of_order_history_refused(tmp_path, which):
    args, original, rows, first, second = retain(tmp_path)
    if which in ('order', 'duplicate'):
        rows = list(reversed(rows)) if which == 'order' else [rows[0], rows[0]]
        with pytest.raises(ValueError):
            history.author(*original[:6], rows, confirmed=True)
        return
    from pathlib import Path
    path = {'receipt': first / revop.RECEIPT, 'patch': Path(rows[1]['patch']['path']),
            'first_selection': first / revop.SELECTION, 'second_report': second / revop.REPORT}[which]
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        history.preview(*args, confirmed=True)


def test_output_cannot_be_nested_in_original_revision(tmp_path):
    args, original, rows, first, second = retain(tmp_path)
    result = history.preview(*args, confirmed=True)
    with pytest.raises(ValueError):
        history.export(*args, target=first / 'new.json', expected=result[history.PIN], confirmed=True)
