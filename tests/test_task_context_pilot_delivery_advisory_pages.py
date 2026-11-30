"""Bounded retained reconciliation pages expose no free-form private evidence."""
from pathlib import Path

import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_action_queue as queue
from evals import task_context_pilot_delivery_advisory_pages as pages
from evals import task_context_pilot_delivery_advisory_reconciliation as reconciliation
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_delivery_advisory_reconciliation import reconciled
from test_task_context_pilot_delivery_advisory_human_review import human
from test_task_context_pilot_delivery_advisory_history import retained
from test_task_context_pilot_delivery_advisory_exchange import standalone
from test_task_context_pilot_delivery_continuity_advisory import prepared
from test_task_context_pilot_delivery_registered_continuity import registered_pair


@pytest.fixture
def snapshot(reconciled, tmp_path):
    common, _ = reconciled
    pin = reconciliation.preview(*common, confirmed=True)[reconciliation.PIN]
    target = tmp_path / 'reconciliation'
    reconciliation.export(*common, target, pin, confirmed=True)
    return target, pin


@pytest.fixture
def plan(snapshot, tmp_path):
    source, pin = snapshot
    spec = pages.query(1)
    value = pages.preview(source, pin, spec, confirmed=True)
    path = tmp_path / 'plan.json'
    pages.export_plan(source, pin, spec, path, value[pages.PLAN_PIN], confirmed=True)
    return source, pin, path, value[pages.PLAN_PIN], value


def test_complete_page_population(plan, tmp_path):
    source, pin, path, plan_pin, value = plan
    assert value['original']['action_count'] == value['matching']['action_count'] == 3
    assert value['omitted']['action_count'] == 0 and value['page_count'] == 3
    ordinals = []
    for i, header in enumerate(value['pages'], 1):
        target = tmp_path / ('page-' + str(i) + '.json')
        row = pages.export_page(source, pin, path, plan_pin, i, target, confirmed=True)
        assert pages.verify_page(source, pin, path, plan_pin, i, target, confirmed=True) == row
        assert header['page_number'] == row['page_number'] == i
        assert header['page_sha256'] == row[pages.PAGE_PIN]
        assert header['bytes_sha256'] == collector.sha(target.read_bytes())
        assert header['bytes'] == len(target.read_bytes()) <= pages.MAX_PAGE_BYTES
        assert row['page_action_count'] == 1
        assert row['original_action_count'] == 3
        assert row['retained_snapshot_only'] and not row['fresh_source_recomputation_performed']
        assert not row['execution_authorized'] and not row['external_distribution_authorized']
        ordinals.extend(a['ordinal'] for a in row['actions'])
        raw = target.read_bytes()
        for private in (b'declared-person', b'selected-advice', b'<script>', b'reviewer_id',
                        b'note_bytes_sha256', b'exact_action_payload_sha256',
                        b'packet_item', b'human_review', b'observations', str(tmp_path).encode()):
            assert private not in raw
    assert ordinals == [1, 2, 3]


@pytest.mark.parametrize('filters,expected', [
    ({'coverage': ['not_selected']}, 1),
    ({'coverage': ['selected_pending_only']}, 1),
    ({'coverage': ['selected_all_declared_reviewed']}, 1),
    ({'coverage': ['selected_partly_reviewed']}, 0),
    ({'disposition': ['one_declared_review']}, 1),
    ({'coverage': ['not_selected'], 'disposition': ['one_declared_review']}, 0),
    ({'coverage': ['not_selected', 'selected_pending_only']}, 2),
    ({'require_flags': ['retained_original_failure_present']}, 1),
    ({'advisory_concern': ['retained_disagreement']}, 1),
])
def test_filtered_counts_reconcile(snapshot, filters, expected):
    value = pages.preview(*snapshot, pages.query(2, **filters), confirmed=True)
    assert value['original']['action_count'] == 3
    assert value['matching']['action_count'] == expected
    assert value['omitted']['action_count'] == 3 - expected
    for field in ('coverage_state_counts', 'declared_disposition_counts', 'retained_flag_counts'):
        for key in value['original'][field]:
            assert value['original'][field][key] == (
                value['matching'][field][key] + value['omitted'][field][key])
    assert sum(row['page_action_count'] for row in value['pages']) == expected


def test_filter_order_is_deterministic(snapshot):
    a = pages.query(2, coverage=['selected_pending_only', 'not_selected'])
    b = pages.query(2, coverage=['not_selected', 'selected_pending_only'])
    assert a == b
    assert pages.preview(*snapshot, a, confirmed=True) == pages.preview(*snapshot, b, confirmed=True)


@pytest.mark.parametrize('size', [0, -1, 51, True, 1.5, '1'])
def test_bad_page_sizes(size):
    with pytest.raises(ValueError):
        pages.query(size)


@pytest.mark.parametrize('filters', [
    {'unknown': []}, {'coverage': ['approved']}, {'coverage': ['not_selected']*2},
    {'coverage': 'not_selected'}, {'source': [True]},
    {'require_flags': ['execution_authorized']}, {'action_type': ['execute']},
    {'advisory_concern': ['approved']}, {'original_review_step': ['close_gate']},
])
def test_bad_filters(filters):
    with pytest.raises(ValueError):
        pages.query(1, **filters)


@pytest.mark.parametrize('number', [0, -1, 4, True, 1.5, '1'])
def test_bad_page_number(plan, tmp_path, number):
    with pytest.raises(ValueError):
        pages.export_page(*plan[:4], number, tmp_path / 'bad.json', confirmed=True)


def test_empty_selection_has_no_fabricated_page(snapshot, tmp_path):
    spec = pages.query(1, coverage=['selected_partly_reviewed'])
    value = pages.preview(*snapshot, spec, confirmed=True)
    path = tmp_path / 'empty-plan.json'
    pages.export_plan(*snapshot, spec, path, value[pages.PLAN_PIN], confirmed=True)
    assert value['page_count'] == 0 and value['pages'] == []
    assert value['omitted']['action_count'] == 3
    with pytest.raises(ValueError):
        pages.export_page(*snapshot, path, value[pages.PLAN_PIN], 1,
                          tmp_path / 'no-page.json', confirmed=True)


@pytest.mark.parametrize('name', reconciliation.FILES)
def test_retained_snapshot_tampering_refused(snapshot, name):
    source, pin = snapshot
    target = source / name
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        pages.preview(source, pin, pages.query(), confirmed=True)


def test_saved_page_tamper_refused(plan, tmp_path):
    target = tmp_path / 'page.json'
    pages.export_page(*plan[:4], 1, target, confirmed=True)
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        pages.verify_page(*plan[:4], 1, target, confirmed=True)


def test_plan_tamper_refused_even_when_repinned(plan, tmp_path):
    source, pin, path, _, value = plan
    value['pages'][0]['page_action_count'] = 999
    value = queue._digest({k: v for k, v in value.items() if k != pages.PLAN_PIN}, pages.PLAN_PIN)
    path.write_bytes(ws.json_bytes(value))
    with pytest.raises(ValueError):
        pages.export_page(source, pin, path, value[pages.PLAN_PIN], 1,
                          tmp_path / 'page.json', confirmed=True)


def test_wrong_preview_and_overlap(snapshot, plan, tmp_path):
    source, pin = snapshot
    target = tmp_path / 'wrong.json'
    with pytest.raises(ValueError):
        pages.export_plan(source, pin, pages.query(), target, '0'*64, confirmed=True)
    assert not target.exists()
    with pytest.raises(ValueError):
        pages.preview(source, '0'*64, pages.query(), confirmed=True)
    with pytest.raises(ValueError):
        pages.export_page(*plan[:4], 1, source / 'inside.json', confirmed=True)
    with pytest.raises(ValueError):
        pages.export_page(*plan[:4], 1, plan[2], confirmed=True)
    with pytest.raises(ValueError):
        pages.preview(source, pin, pages.query())


def test_cli_round_trip(snapshot, tmp_path, capsys):
    source, pin = snapshot
    flags = ['--source', str(source), '--source-sha256', pin, '--confirm-local']
    report = pages._read_bundle(source, pin)
    unselected = next(r for r in report['actions'] if r['coverage_state'] == 'not_selected')
    query = ['--page-size', '1', '--coverage', 'not_selected', '--action-source', unselected['source']]
    assert pages.main(['preview', *flags, *query]) == 0
    digest = capsys.readouterr().out.strip()
    plan = tmp_path / 'plan.json'
    assert pages.main(['export-plan', *flags, *query, '--plan-sha256', digest,
                       '--output', str(plan)]) == 0
    page = tmp_path / 'page.json'
    arguments = [*flags, '--plan', str(plan), '--plan-sha256', digest,
                 '--page-number', '1', '--output', str(page)]
    assert pages.main(['export-page', *arguments]) == 0
    page_pin = capsys.readouterr().out.strip().splitlines()[-1]
    assert pages.main(['verify-page', *arguments]) == 0
    assert capsys.readouterr().out.strip() == page_pin


def test_paging_uses_retained_snapshot_not_original_files(snapshot, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('Fresh recomputation should not be claimed or performed')
    monkeypatch.setattr(reconciliation, '_values', forbidden)
    result = pages.preview(*snapshot, pages.query(), confirmed=True)
    assert result['retained_snapshot_only']
    assert not result['fresh_source_recomputation_performed']


@pytest.mark.parametrize('field,value', [
    ('ordinal', True), ('ordinal', 2), ('source', 'private'),
    ('action_type', 'execute'), ('continuity_state', 'approved'),
    ('coverage_state', 'not_selected'), ('declared_disposition_state', 'approved'),
    ('selected_observation_count', 99), ('declared_review_observation_count', True),
    ('retained_original_failure_present', 1), ('original_action_resolved', True),
    ('execution_authorized', True), ('original_review_steps', ['execute']),
    ('original_review_steps', []), ('retained_advisory_concerns', ['secret']),
])
def test_projection_refuses_invalid_categorical_source(snapshot, field, value):
    report = pages._read_bundle(*snapshot)
    row = report['actions'][0]
    row[field] = value
    with pytest.raises(ValueError):
        pages._inventory(report)


def test_unknown_source_fields_are_never_copied(snapshot):
    report = pages._read_bundle(*snapshot)
    report['actions'][0]['private_field'] = 'SENSITIVE'
    report['actions'][0]['observations'] = [{'secret': 'PRIVATE'}]
    value, outputs = pages._plan(report, snapshot[1], pages.query())
    assert value['page_count'] == 1
    assert b'SENSITIVE' not in outputs[0][1] and b'PRIVATE' not in outputs[0][1]


def test_byte_budget_refusal(snapshot, monkeypatch):
    monkeypatch.setattr(pages, 'MAX_PAGE_BYTES', 1)
    with pytest.raises(ValueError):
        pages.preview(*snapshot, pages.query(1), confirmed=True)


def test_plan_budget_refusal(snapshot, monkeypatch):
    monkeypatch.setattr(pages, 'MAX_PLAN_BYTES', 1)
    with pytest.raises(ValueError):
        pages.preview(*snapshot, pages.query(1), confirmed=True)


def test_original_summary_inconsistency_refused(snapshot):
    report = pages._read_bundle(*snapshot)
    report['coverage_state_counts']['not_selected'] += 1
    with pytest.raises(ValueError):
        pages._inventory(report)
