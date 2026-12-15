"""Human proposal declarations over independently retained mixed review returns."""
import json

import pytest

from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_advisory_mixed_human as operator
from evals import task_context_pilot_delivery_advisory_mixed_human_projection as human
from evals import task_context_pilot_delivery_advisory_mixed_review_projection as review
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
def declaration(retained_return, tmp_path):
    args, retained, result = retained_return
    params = (args, retained, result[review.RETURN_PIN])
    template = operator.preview_template(*params, 'reviewer', confirmed=True)
    path = tmp_path / 'pending-declaration.json'
    operator.export_template(*params, 'reviewer', path, template['declaration_bytes_sha256'],
                             confirmed=True)
    pending = json.loads(path.read_bytes())
    pending['proposals'][0].update(state='investigate', note='Inspect the original source independently.')
    final = tmp_path / 'final-declaration.json'
    collector.save(final, human.canonical(pending))
    return (*params, final, collector.sha(final.read_bytes())), result


def test_human_review_round_trip(declaration, tmp_path):
    params, original = declaration
    result = operator.preview(*params, confirmed=True)
    assert result['proposal_count'] == 1
    assert result['all_proposals_have_nonpending_declarations']
    assert result['disposition_counts']['investigate'] == 1
    assert result['proposals'][0]['original_untrusted_proposal'] == original['proposals'][0]
    assert not result['reviewer_identity_verified']
    assert not result['semantic_advice_verified']
    assert not result['execution_authorized']
    assert result['resolved_original_action_count'] == 0
    target = tmp_path / 'human-review.json'
    assert operator.export(*params, target, result[human.PIN], confirmed=True) == result
    assert operator.verify(*params, target, result[human.PIN], confirmed=True) == result
    assert target.read_bytes() == human.canonical(result)


def test_tampered_declaration_refused(declaration):
    params, _ = declaration
    params[-2].write_bytes(params[-2].read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview(*params, confirmed=True)


def test_tampered_original_return_refused(declaration):
    params, _ = declaration
    params[1].write_bytes(params[1].read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview(*params, confirmed=True)


def test_tampered_model_response_refused(declaration):
    params, _ = declaration
    response = params[0][-2]
    response.write_bytes(response.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview(*params, confirmed=True)


def test_wrong_report_pin_and_protected_destinations(declaration, tmp_path):
    params, _ = declaration
    result = operator.preview(*params, confirmed=True)
    for target in (params[1], params[-2], params[0][1] / 'nested.json',
                   params[0][5] / 'nested.json', params[0][-2]):
        with pytest.raises(ValueError):
            operator.export(*params, target, result[human.PIN], confirmed=True)
    wrong = tmp_path / 'wrong-human-review.json'
    with pytest.raises(ValueError):
        operator.export(*params, wrong, '0' * 64, confirmed=True)
    assert not wrong.exists()


def test_explicit_confirmation_required(declaration):
    params, _ = declaration
    with pytest.raises(ValueError):
        operator.preview(*params)
