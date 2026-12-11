"""Exact local source round trip for joined cost and qualification."""
import pytest

from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_joint_economics_operator as operator
from test_task_context_pilot_delivery_advisory_customer_pilot_joint_economics import inputs
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_operator import save


def retain(tmp_path):
    return tuple(item for name, value in zip(('spec', 'observations', 'assessment', 'ledger'), inputs())
                 for item in save(tmp_path / (name + '.json'), value))


def test_round_trip(tmp_path):
    args = retain(tmp_path)
    result = operator.preview(*args, confirmed=True)
    assert result['original_declarations_reproduced']
    assert not result['cost_ledger_source_artifact_bytes_verified_in_this_operation']
    target = tmp_path / 'result.json'
    assert operator.export(*args, target=target, expected=result[operator.PIN], confirmed=True) == result
    assert operator.verify(*args, target=target, expected=result[operator.PIN], confirmed=True) == result
    for path in args[::2]:
        with pytest.raises(ValueError):
            operator.export(*args, target=path, expected=result[operator.PIN], confirmed=True)


@pytest.mark.parametrize('source', range(4))
def test_tampering_refused(tmp_path, source):
    args = retain(tmp_path)
    path = args[source * 2]
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview(*args, confirmed=True)
