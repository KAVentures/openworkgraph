"""Private selection revision package and original source reproduction."""
import json

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_telemetry_revision_operator as operator
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_telemetry_operator as imported
from evals import task_context_pilot_delivery_advisory_customer_pilot_telemetry_revision as revision
from evals import task_context_pilot_delivery_advisory_customer_pilot_telemetry as telemetry
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_telemetry_operator import retain
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_operator import save


def sources(tmp_path):
    args, paths = retain(tmp_path)
    catalog = imported.preview_catalog(*args, confirmed=True)
    spec = json.loads(args[0].read_bytes())
    original = telemetry.selection_template(spec, args[1], catalog, catalog[telemetry.CATALOG_PIN], 'reviewer')
    selection = save(tmp_path / 'previous.json', original)
    change = revision.change(original['fields'][0], 'omit', None, 'Private reason for omission')
    patch = revision.specification(spec, args[1], catalog, catalog[telemetry.CATALOG_PIN],
                                   original, selection[1], 'revision-a', [change])
    return (*args, *selection, *save(tmp_path / 'patch.json', patch)), paths


def test_revised_selection_is_consumable_and_originals_unchanged(tmp_path):
    args, paths = sources(tmp_path)
    original = args[4].read_bytes()
    receipt = operator.preview(*args, confirmed=True)
    root = tmp_path / 'revision'
    assert operator.export(*args, root=root, expected=receipt[operator.PIN], confirmed=True) == receipt
    assert operator.verify(*args, root=root, expected=receipt[operator.PIN], confirmed=True) == receipt
    assert args[4].read_bytes() == original
    result = imported.preview(*args[:4], root / operator.SELECTION,
                              receipt['revised_selection_bytes_sha256'], confirmed=True)
    assert result['observations_bytes_sha256'] == receipt['revised_observations_bytes_sha256']
    assert b'Private reason for omission' not in (root / operator.REPORT).read_bytes()


def test_patch_template_identifies_original_decisions_without_exposing_reasons(tmp_path):
    args, _ = sources(tmp_path)
    result = operator.template(*args[:6], 'next', confirmed=True)
    assert result['eligible_field_count'] == 2
    assert result['template']['changes'] == []
    target = tmp_path / 'template.json'
    assert operator.export_template(*args[:6], 'next', target=target,
                                    expected=result['template_bytes_sha256'], confirmed=True) == result


@pytest.mark.parametrize('which', ['selection', 'patch', 'source'])
def test_exact_original_sources_required(tmp_path, which):
    args, paths = sources(tmp_path)
    path = {'selection': args[4], 'patch': args[6], 'source': paths[0]}[which]
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview(*args, confirmed=True)


def test_existing_root_and_incomplete_revision_refused(tmp_path):
    args, _ = sources(tmp_path)
    receipt = operator.preview(*args, confirmed=True)
    root = tmp_path / 'revision'
    operator.export(*args, root=root, expected=receipt[operator.PIN], confirmed=True)
    with pytest.raises(ValueError):
        operator.export(*args, root=root, expected=receipt[operator.PIN], confirmed=True)
    (root / operator.REPORT).unlink()
    with pytest.raises(ValueError):
        operator.verify(*args, root=root, expected=receipt[operator.PIN], confirmed=True)
