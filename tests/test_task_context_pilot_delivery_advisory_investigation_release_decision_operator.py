"""Explicit human release dispositions bind exact retained request and response custody."""
import json

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_release_handoff as handoff
from evals import task_context_pilot_delivery_advisory_investigation_release_handoff_operator as retained
from evals import task_context_pilot_delivery_advisory_investigation_release_decision as decision
from evals import task_context_pilot_delivery_advisory_investigation_release_decision_operator as operator
from test_task_context_pilot_delivery_advisory_investigation_release_handoff_operator import (
    review_source, retained_review, returned_review,
)
from test_task_context_pilot_delivery_advisory_investigation_cohort_release_chain_operator import chain_sources
from test_task_context_pilot_delivery_advisory_investigation_cohort_release_context_operator import (
    context_source, retained_context,
)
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
def retained_release_return(returned_review, tmp_path):
    result = retained.preview_return(*returned_review, confirmed=True)
    target = tmp_path / 'release-return.json'
    retained.export_return(*returned_review, target, result[handoff.RETURN_PIN], confirmed=True)
    return returned_review, target, result[handoff.RETURN_PIN]


@pytest.fixture
def decision_source(retained_release_return, tmp_path):
    args = (*retained_release_return, 'reviewer')
    value = operator.preview_template(*args, confirmed=True)
    target = tmp_path / 'decision-template.json'
    assert operator.export_template(*args, target, value['declaration_bytes_sha256'],
                                    confirmed=True) == value['declaration_bytes_sha256']
    assert operator.verify_template(*args, target, value['declaration_bytes_sha256'],
                                    confirmed=True) == value['declaration_bytes_sha256']
    authored = json.loads(target.read_bytes())
    authored['proposals'][0].update(state='investigate', declared_review_date='2027-01-05',
                                    note='Inspect the underlying missing evidence.')
    declaration, pin = save(tmp_path / 'decision-declaration.json', authored)
    return (*retained_release_return, declaration, pin)


def test_declared_review_round_trip(decision_source, tmp_path):
    result = operator.preview(*decision_source, confirmed=True)
    assert result['proposal_count'] == 1
    assert result['disposition_counts']['investigate'] == 1
    assert result['human_review_declared']
    assert not result['reviewer_identity_verified']
    assert not result['semantic_advice_verified']
    assert not result['execution_authorized']
    assert result['resolved_original_action_count'] == 0
    target = tmp_path / 'release-decision.json'
    assert operator.export(*decision_source, target, result[decision.PIN], confirmed=True) == result
    assert operator.verify(*decision_source, target, result[decision.PIN], confirmed=True) == result


@pytest.mark.parametrize('which', ['original_response', 'return_report', 'declaration', 'private_custody'])
def test_tampered_original_sources_refused(decision_source, which):
    args, report, _, declaration, _ = decision_source
    paths = {'original_response': args[-2], 'return_report': report,
             'declaration': declaration, 'private_custody': args[3] / handoff.CUSTODY_FILE}
    path = paths[which]
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview(*decision_source, confirmed=True)


def test_declared_decision_cannot_overwrite_original_source(decision_source):
    result = operator.preview(*decision_source, confirmed=True)
    args, report, _, declaration, _ = decision_source
    for target in (report, declaration, args[-2], args[3] / handoff.REQUEST_FILE):
        with pytest.raises(ValueError):
            operator.export(*decision_source, target, result[decision.PIN], confirmed=True)


def test_explicit_confirmation_and_parser():
    with pytest.raises(ValueError):
        operator.preview()
    parser = operator._parser()
    for prefix in ('preview', 'export', 'verify'):
        for suffix in ('-template', ''):
            with pytest.raises(SystemExit) as exc:
                parser.parse_args([prefix + suffix, '--help'])
            assert exc.value.code == 0
