"""Private pinned snapshot comparison with exclusive output and exact bytes."""
import pytest

from evals import task_context_pilot_delivery_advisory_investigation_worklist_trial_brief_revision_operator as operator
from evals import task_context_pilot_delivery_advisory_trial_brief as brief
from evals import task_context_pilot_delivery_advisory_trial_brief_revision as revision
from test_task_context_pilot_delivery_advisory_trial_brief_revision import values
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_operator import save


def test_retained_snapshot_round_trip(tmp_path):
    previous, current = values()
    left = tmp_path / 'previous.json'
    right = tmp_path / 'current.json'
    save(left, previous)
    save(right, current)
    args = (left, previous[brief.PIN], right, current[brief.PIN])
    result = operator.preview(*args, confirmed=True)
    assert not result['retained_attempt_sources_reproduced_in_this_operation']
    target = tmp_path / 'comparison.json'
    assert operator.export(*args, target, result[revision.PIN], confirmed=True) == result
    assert operator.verify(*args, target, result[revision.PIN], confirmed=True) == result
    with pytest.raises(ValueError):
        operator.export(*args, left, result[revision.PIN], confirmed=True)
    with pytest.raises(ValueError):
        operator.preview(*args)
    right.write_bytes(right.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview(*args, confirmed=True)
