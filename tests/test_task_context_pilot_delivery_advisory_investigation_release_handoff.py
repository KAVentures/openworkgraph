"""Minimized release request and untrusted advice retain exact selected row custody."""
from copy import deepcopy
from hashlib import sha256
import json

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_cohort_release_history as history
from evals import task_context_pilot_delivery_advisory_investigation_cohort_release_query as query
from evals import task_context_pilot_delivery_advisory_investigation_cohort_release_context as context
from evals import task_context_pilot_delivery_advisory_investigation_cohort_release_chain as chain
from evals import task_context_pilot_delivery_advisory_investigation_release_handoff as handoff
from test_task_context_pilot_delivery_advisory_investigation_cohort import roster
from test_task_context_pilot_delivery_advisory_investigation_cohort_release_query import releases
from test_task_context_pilot_delivery_advisory_investigation_cohort_release_chain import material


@pytest.fixture
def selected(releases):
    value = context.plan([
        context.entry(query.query('release', max_rows=1)),
        context.entry(query.query('group_release', max_rows=1)),
        context.entry(query.query('case_release', case_ids=['a'], max_rows=1)),
        context.entry(query.query('case_transition', case_ids=['a'], max_rows=1)),
    ], max_pages=48)
    stages = [material(releases, value)]
    original = chain.audit(releases, releases[history.PIN], stages)
    pin = original[chain.PIN]
    selectors = [handoff.catalog(releases, releases[history.PIN], stages, pin, 1,
                                 'page-' + str(n).zfill(3) + '.json')['selectors'][0]
                 for n in (1, 2, 3, 4)]
    return releases, releases[history.PIN], stages, pin, selectors


def prepared(selected):
    return handoff.prepare(*selected)


def response(files):
    request = json.loads(files[handoff.REQUEST_FILE])
    return {'format': handoff.RESPONSE, 'packet_bytes_sha256': request['packet_bytes_sha256'],
            'proposals': [{'proposal_number': 1, 'category': 'investigate_missingness',
                           'references': ['r001', 'r003'], 'rationale': 'Inspect missing coverage.',
                           'uncertainty': 'Selected local observations only.'}]}


def review(files, custody, value):
    raw = handoff.canonical(value)
    return handoff.review(files[handoff.REQUEST_FILE], custody, custody[handoff.PIN],
                          raw, sha256(raw).hexdigest())


def test_minimized_packet_preserves_reference_relations_and_echoable_digest(selected):
    files, custody = prepared(selected)
    request = json.loads(files[handoff.REQUEST_FILE])
    packet = request['packet']
    assert request['packet_bytes_sha256'] == sha256(handoff.canonical(packet)).hexdigest()
    assert [row['fact']['kind'] for row in packet['facts']] == list(query.KINDS)
    assert packet['facts'][1]['fact']['group'] == packet['facts'][2]['fact']['group'] == 'g001'
    assert packet['facts'][2]['fact']['case'] == packet['facts'][3]['fact']['case'] == 'c001'
    assert packet['facts'][2]['fact']['report_retained'] is False
    assert packet['facts'][2]['fact']['directional_improvement'] is None
    raw = files[handoff.REQUEST_FILE]
    assert selected[1].encode() not in raw and selected[3].encode() not in raw
    assert all(row['row_sha256'].encode() not in raw for row in selected[4])
    assert b'"metric":"latency"' not in raw and b'"group_id"' not in raw
    assert b'"case_id"' not in raw and b'"task_sha256"' not in raw
    assert b'"declared_date"' not in raw and b'"release_id"' not in raw
    assert custody['private_group_aliases'] == {'latency': 'g001'}
    assert custody['private_case_aliases'] == {'a': 'c001'}
    assert not custody['external_distribution_authorized']
    assert not custody['execution_authorized']


def test_structurally_valid_return_is_untrusted_and_links_exact_rows(selected):
    files, custody = prepared(selected)
    value = response(files)
    result = review(files, custody, value)
    assert result['proposal_count'] == 1
    row = result['proposals'][0]
    assert row['untrusted_advice'] == value['proposals'][0]
    assert row['original_references'] == [custody['references'][0], custody['references'][2]]
    assert not result['semantic_advice_verified']
    assert not result['provider_identity_verified']
    assert not result['human_review_declared']
    assert not result['execution_authorized']
    assert result['resolved_original_action_count'] == 0


@pytest.mark.parametrize('fault', ['wrong_row', 'duplicate', 'bad_page', 'wrong_stage', 'chain_pin'])
def test_exact_explicit_selection_refused(selected, fault):
    report, pin, stages, chain_pin, selectors = deepcopy(selected)
    if fault == 'wrong_row':
        selectors[0]['row_sha256'] = '0' * 64
    elif fault == 'duplicate':
        selectors.append(deepcopy(selectors[0]))
    elif fault == 'bad_page':
        selectors[0]['page_file'] = '../page-001.json'
    elif fault == 'wrong_stage':
        selectors[0]['stage_number'] = 2
    else:
        chain_pin = '0' * 64
    with pytest.raises(ValueError):
        handoff.prepare(report, pin, stages, chain_pin, selectors)


def test_same_exact_row_from_overlapping_queries_cannot_be_counted_twice(releases):
    value = context.plan([context.entry(query.query('case_release', case_ids=['a'], max_rows=1)),
                          context.entry(query.query('case_release', max_rows=1))],
                         max_pages=2)
    stages = [material(releases, value)]
    original = chain.audit(releases, releases[history.PIN], stages)
    pin = original[chain.PIN]
    selectors = [handoff.catalog(releases, releases[history.PIN], stages, pin, 1, name)['selectors'][0]
                 for name in ('page-001.json', 'page-002.json')]
    assert selectors[0]['row_sha256'] == selectors[1]['row_sha256']
    with pytest.raises(ValueError, match='overlapping'):
        handoff.prepare(releases, releases[history.PIN], stages, pin, selectors)


@pytest.mark.parametrize('fault', ['packet_pin', 'unknown_ref', 'duplicate_ref', 'empty_ref',
                                  'bad_category', 'bad_ordinal', 'blank_text', 'extra_field',
                                  'oversize_text', 'duplicate_key'])
def test_invalid_return_is_refused(selected, fault):
    files, custody = prepared(selected)
    value = response(files)
    row = value['proposals'][0]
    if fault == 'packet_pin':
        value['packet_bytes_sha256'] = '0' * 64
    elif fault == 'unknown_ref':
        row['references'] = ['r999']
    elif fault == 'duplicate_ref':
        row['references'] = ['r001', 'r001']
    elif fault == 'empty_ref':
        row['references'] = []
    elif fault == 'bad_category':
        row['category'] = 'execute'
    elif fault == 'bad_ordinal':
        row['proposal_number'] = True
    elif fault == 'blank_text':
        row['rationale'] = ' '
    elif fault == 'extra_field':
        row['execution_authorized'] = True
    elif fault == 'oversize_text':
        row['uncertainty'] = 'x' * 1001
    raw = handoff.canonical(value)
    if fault == 'duplicate_key':
        raw = raw[:-1] + b',"format":"duplicate"}'
    with pytest.raises(ValueError):
        handoff.validate_return(files[handoff.REQUEST_FILE], raw)


def test_empty_proposals_are_not_a_success_claim(selected):
    files, custody = prepared(selected)
    value = response(files)
    value['proposals'] = []
    result = review(files, custody, value)
    assert result['proposal_count'] == 0
    assert not result['semantic_advice_verified'] and not result['business_outcome_verified']


def test_wrong_return_pin_and_resigned_custody_mismatch_refused(selected):
    files, custody = prepared(selected)
    raw = handoff.canonical(response(files))
    with pytest.raises(ValueError):
        handoff.review(files[handoff.REQUEST_FILE], custody, custody[handoff.PIN], raw, '0' * 64)
    custody['references'][0]['fact_sha256'] = '0' * 64
    custody[handoff.PIN] = handoff.digest({k: v for k, v in custody.items() if k != handoff.PIN})
    with pytest.raises(ValueError):
        handoff.review(files[handoff.REQUEST_FILE], custody, custody[handoff.PIN],
                       raw, sha256(raw).hexdigest())


def test_exact_request_and_custody_are_deterministic_without_mutation(selected):
    saved = deepcopy(selected)
    first = prepared(selected)
    assert first == prepared(selected)
    assert selected == saved
    files, custody = first
    assert files[handoff.CUSTODY_FILE] == handoff.canonical(custody)
    assert custody['request_byte_count'] == len(files[handoff.REQUEST_FILE])
