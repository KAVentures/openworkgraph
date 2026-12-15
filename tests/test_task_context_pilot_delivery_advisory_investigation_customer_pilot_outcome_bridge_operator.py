"""Pinned snapshot bridge retains exact bytes, without fresh source claims."""
import pytest

from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_outcome_bridge_operator as operator
from evals import task_context_pilot_delivery_advisory_customer_pilot_outcome_bridge as bridge
from test_task_context_pilot_delivery_advisory_customer_pilot_outcome_bridge import material


def retain(tmp_path):
    values = material()
    args = []
    for i, name in enumerate(('spec', 'observations', 'cohort-spec', 'cohort-report', 'index')):
        path = tmp_path / (name + '.json')
        path.write_bytes(bridge.canonical(values[i*2]))
        path.chmod(0o600)
        args.extend((path, values[i*2+1]))
    return args


def test_pinned_snapshot_round_trip(tmp_path):
    args = retain(tmp_path)
    result = operator.preview(*args, confirmed=True)
    target = tmp_path / 'bridge-report.json'
    assert operator.export(*args, target=target, expected=result[bridge.PIN], confirmed=True) == result
    assert operator.verify(*args, target=target, expected=result[bridge.PIN], confirmed=True) == result
    assert not result['original_cohort_sources_reproduced']
    assert not result['business_outcome_verified']
    for path in args[::2]:
        with pytest.raises(ValueError):
            operator.export(*args, target=path, expected=result[bridge.PIN], confirmed=True)


@pytest.mark.parametrize('index', range(5))
def test_tampering_refused(tmp_path, index):
    args = retain(tmp_path)
    path = args[index*2]
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview(*args, confirmed=True)
