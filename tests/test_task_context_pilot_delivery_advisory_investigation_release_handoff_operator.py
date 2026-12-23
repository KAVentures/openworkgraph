"""Private release handoff recomputes original retained evidence and exact response bytes."""
from hashlib import sha256
import json

import pytest

from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_advisory_investigation_cohort_release_chain as chain
from evals import task_context_pilot_delivery_advisory_investigation_cohort_release_chain_operator as retained
from evals import task_context_pilot_delivery_advisory_investigation_release_handoff as handoff
from evals import task_context_pilot_delivery_advisory_investigation_release_handoff_operator as operator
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
def review_source(chain_sources, tmp_path):
    result = retained.preview(*chain_sources, confirmed=True)
    path = tmp_path / 'chain-report.json'
    retained.export(*chain_sources, path, result[chain.PIN], confirmed=True)
    base = (*chain_sources, path, result[chain.PIN])
    catalogs = [operator.preview_catalog(base, number, name, confirmed=True)
                for number, name in ((1, 'page-001.json'), (2, 'page-002.json'))]
    selectors = [row['selectors'][0] for row in catalogs]
    return base, selectors, handoff.MAX_REQUEST_BYTES


@pytest.fixture
def retained_review(review_source, tmp_path):
    result = operator.preview(*review_source, confirmed=True)
    target = tmp_path / 'release-review'
    operator.export(*review_source, target, result[handoff.PIN], confirmed=True)
    return review_source, target, result


@pytest.fixture
def returned_review(retained_review, tmp_path):
    args, target, custody = retained_review
    request = json.loads((target / handoff.REQUEST_FILE).read_bytes())
    value = {
        'format': handoff.RESPONSE, 'packet_bytes_sha256': request['packet_bytes_sha256'],
        'proposals': [{'proposal_number': 1, 'category': 'investigate_missingness',
                       'references': ['r001', 'r002'], 'rationale': 'Inspect missing case coverage.',
                       'uncertainty': 'Only selected local facts are available.'}],
    }
    raw = handoff.canonical(value)
    response = tmp_path / 'release-response.json'
    collector.save(response, raw)
    return (*args, target, custody[handoff.PIN], response, sha256(raw).hexdigest())


def test_private_catalog_round_trip(review_source, tmp_path):
    base, selectors, _ = review_source
    catalog = operator.preview_catalog(base, 1, 'page-001.json', confirmed=True)
    assert catalog['selectors'][0] == selectors[0]
    target = tmp_path / 'catalog.json'
    assert operator.export_catalog(base, 1, 'page-001.json', target, catalog[handoff.CATALOG_PIN],
                                   confirmed=True) == catalog
    assert operator.verify_catalog(base, 1, 'page-001.json', target, catalog[handoff.CATALOG_PIN],
                                   confirmed=True) == catalog


def test_minimized_packet_round_trip(retained_review, tmp_path):
    args, target, custody = retained_review
    assert operator.verify(*args, target, custody[handoff.PIN], confirmed=True) == custody
    request = json.loads((target / handoff.REQUEST_FILE).read_bytes())
    assert request['packet']['selected_fact_count'] == 2
    assert [row['fact']['kind'] for row in request['packet']['facts']] == ['release', 'case_release']
    raw = (target / handoff.REQUEST_FILE).read_bytes()
    assert str(tmp_path).encode() not in raw
    assert b'"case_id"' not in raw and b'"task_sha256"' not in raw
    assert not custody['external_distribution_authorized']


def test_return_round_trip_keeps_untrusted_advice_and_original_refs(returned_review, tmp_path):
    result = operator.preview_return(*returned_review, confirmed=True)
    assert result['proposal_count'] == 1
    assert len(result['proposals'][0]['original_references']) == 2
    assert not result['semantic_advice_verified']
    assert not result['human_review_declared']
    assert not result['execution_authorized']
    target = tmp_path / 'return-report.json'
    assert operator.export_return(*returned_review, target, result[handoff.RETURN_PIN],
                                  confirmed=True) == result
    assert operator.verify_return(*returned_review, target, result[handoff.RETURN_PIN],
                                  confirmed=True) == result


@pytest.mark.parametrize('which', ['chain', 'stage_page', 'packet', 'custody', 'response'])
def test_tampered_custody_refused(returned_review, which):
    base, _, _, bundle, _, response, _ = returned_review
    paths = {'chain': base[2], 'stage_page': base[1][0][2] / 'page-001.json',
             'packet': bundle / handoff.REQUEST_FILE,
             'custody': bundle / handoff.CUSTODY_FILE, 'response': response}
    target = paths[which]
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview_return(*returned_review, confirmed=True)


def test_no_overwrite_of_source_or_request(returned_review):
    result = operator.preview_return(*returned_review, confirmed=True)
    base, _, _, bundle, _, response, _ = returned_review
    for target in (base[2], bundle, bundle / handoff.REQUEST_FILE, response, base[1][0][0]):
        with pytest.raises(ValueError):
            operator.export_return(*returned_review, target, result[handoff.RETURN_PIN], confirmed=True)


def test_explicit_local_confirmation_and_cli():
    with pytest.raises(ValueError):
        operator.preview()
    parser = operator._parser()
    for prefix in ('preview', 'export', 'verify'):
        for suffix in ('-catalog', '', '-return'):
            with pytest.raises(SystemExit) as exc:
                parser.parse_args([prefix + suffix, '--help'])
            assert exc.value.code == 0
