"""Exact trial-usage derivative package with clear retained-snapshot provenance."""
from hashlib import sha256

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_trial_usage_operator as operator
from evals import task_context_pilot_delivery_advisory_customer_pilot_trial_usage as usage
from evals import task_context_pilot_delivery_advisory_customer_pilot_telemetry as telemetry
from evals import task_context_pilot_delivery_advisory_trial_matrix as matrix
from test_task_context_pilot_delivery_advisory_customer_pilot_trial_usage import inputs, p
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_operator import save


def retain(tmp_path):
    spec, trial_spec, _, report, mapping = inputs()
    report_path, _ = save(tmp_path / 'report.json', report)
    return (*save(tmp_path / 'customer.json', spec), *save(tmp_path / 'trial.json', trial_spec),
            report_path, report[matrix.PIN], *save(tmp_path / 'mapping.json', mapping))


def test_retained_snapshot_round_trip_and_normalized_derivative(tmp_path):
    args = retain(tmp_path)
    result = operator.preview(*args, confirmed=True)
    root = tmp_path / 'usage'
    assert operator.export(*args, root=root, expected=result[operator.PIN], confirmed=True) == result
    assert operator.verify(*args, root=root, expected=result[operator.PIN], confirmed=True) == result
    assert not result['original_trial_attempt_directories_reproduced']
    assert result['normalized_csv_is_derived_not_raw_provider_source']
    raw = (root / operator.CSV).read_bytes()
    assert sha256(raw).hexdigest() == result['normalized_csv_bytes_sha256']
    spec = operator._specs(*args[:4])[1]
    value = telemetry.catalog(spec, args[1], [('trial-usage', sha256(raw).hexdigest(), raw)])
    assert value['source_record_count'] == 8


def test_optional_source_group_must_be_complete(tmp_path):
    args = retain(tmp_path)
    with pytest.raises(ValueError):
        operator.preview(*args, tmp_path / 'source-index.json', 'a' * 64, confirmed=True)


@pytest.mark.parametrize('source', range(4))
def test_exact_sources_required(tmp_path, source):
    args = retain(tmp_path)
    path = args[source * 2]
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview(*args, confirmed=True)


def test_template_does_not_assign_trial_arms_automatically(tmp_path):
    args = retain(tmp_path)
    value = operator.template(*args[:4], confirmed=True)
    assert all(row['assignment'] is None for row in value['template']['occurrences'])
    assert value['eligible_case_assignments'][0]['trial_case_ids'] == ['case-a']
    path = tmp_path / 'template.json'
    assert operator.export_template(*args[:4], target=path, expected=value['template_bytes_sha256'],
                                    confirmed=True) == value['template_bytes_sha256']
