"""Timeline page filtering preserves unknown history and omitted action counts."""
import copy

import pytest

from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_action_queue as queue
from evals import task_context_pilot_delivery_advisory_portfolio_timeline as timeline
from evals import task_context_pilot_delivery_advisory_timeline_pages as pages
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_delivery_advisory_portfolio_timeline import retained_timeline
from test_task_context_pilot_delivery_advisory_portfolio import planned
from test_task_context_pilot_delivery_advisory_packet_plan import original
from test_task_context_pilot_delivery_registered_continuity import registered_pair


@pytest.fixture
def snapshot(retained_timeline, tmp_path):
    common, _, _ = retained_timeline
    target = tmp_path / 'timeline'
    digest = timeline.preview(*common, confirmed=True)[timeline.PIN]
    timeline.export(*common, target, digest, confirmed=True)
    return target, digest


@pytest.fixture
def plan(snapshot, tmp_path):
    value = pages.preview(*snapshot, pages.query(1), confirmed=True)
    path = tmp_path / 'page-plan.json'
    pages.export_plan(*snapshot, pages.query(1), path, value[pages.PLAN_PIN], confirmed=True)
    return (*snapshot, path, value[pages.PLAN_PIN]), value


def test_all_original_ordinals_retained(plan, tmp_path):
    common, value = plan
    assert value['original']['action_count'] == value['matching']['action_count'] == 3
    assert value['omitted']['action_count'] == 0
    assert value['original']['history_availability_counts'] == {'unknown': 3, 'verified_declared': 0}
    assert value['page_count'] == 3
    for i, header in enumerate(value['pages'], 1):
        target = tmp_path / ('page-' + str(i) + '.json')
        row = pages.export_page(*common, i, target, confirmed=True)
        assert pages.verify_page(*common, i, target, confirmed=True) == row
        assert row['actions'][0]['ordinal'] == i
        assert row['actions'][0]['retained_withdrawal_count'] is None
        assert row['retained_snapshot_only'] and not row['fresh_source_recomputation_performed']
        assert row['omitted_action_count'] == 0 and not row['execution_authorized']
        raw = target.read_bytes()
        assert header['bytes_sha256'] == collector.sha(raw)
        assert len(raw) == header['bytes'] <= pages.MAX_PAGE_BYTES
        for forbidden in (b'reviewer_id', b'note_bytes_sha256', b'packet_sha256',
                          b'custody_sha256', b'update_id', str(tmp_path).encode()):
            assert forbidden not in raw


@pytest.mark.parametrize('filters,expected', [
    ({'state': ['review_pending']}, 1),
    ({'state': ['human_review_declared']}, 1),
    ({'state': ['packet_exported']}, 1),
    ({'state': ['outside_plan']}, 0),
    ({'initial_state': ['planned_not_exported']}, 3),
    ({'history': ['unknown']}, 3),
    ({'history': ['verified_declared']}, 0),
    ({'require_flags': ['ever_reviewed_in_declared_snapshots']}, 1),
    ({'require_flags': ['review_no_longer_current_in_snapshots']}, 0),
    ({'require_chain_flags': ['prior_review_no_longer_current_in_chain']}, 0),
    ({'state': ['review_pending', 'human_review_declared']}, 2),
    ({'state': ['review_pending'], 'history': ['verified_declared']}, 0),
])
def test_filters_reconcile_omitted_population(snapshot, filters, expected):
    value = pages.preview(*snapshot, pages.query(2, **filters), confirmed=True)
    assert value['matching']['action_count'] == expected
    assert value['omitted']['action_count'] == 3 - expected
    for field, counts in value['original'].items():
        if isinstance(counts, dict):
            for key, count in counts.items():
                assert count == value['matching'][field][key] + value['omitted'][field][key]
    assert sum(row['page_action_count'] for row in value['pages']) == expected


def test_filter_order_is_canonical(snapshot):
    a = pages.query(state=['review_pending', 'packet_exported'])
    b = pages.query(state=['packet_exported', 'review_pending'])
    assert a == b
    assert pages.preview(*snapshot, a, confirmed=True) == pages.preview(*snapshot, b, confirmed=True)


@pytest.mark.parametrize('size', [0, -1, 51, True, 1.5, '2'])
def test_bad_page_sizes(size):
    with pytest.raises(ValueError):
        pages.query(size)


@pytest.mark.parametrize('filters', [
    {'state': ['approved']}, {'state': ['review_pending'] * 2},
    {'state': 'review_pending'}, {'unknown': []}, {'history': ['complete']},
    {'require_flags': ['execution_authorized']}, {'require_chain_flags': ['unknown']},
    {'source': [True]},
])
def test_bad_filters(filters):
    with pytest.raises(ValueError):
        pages.query(**filters)


@pytest.mark.parametrize('number', [0, -1, 4, True, 1.5, '1'])
def test_bad_page_numbers(plan, tmp_path, number):
    common, _ = plan
    with pytest.raises(ValueError):
        pages.export_page(*common, number, tmp_path / 'bad.json', confirmed=True)


@pytest.mark.parametrize('name', timeline.FILES)
def test_retained_timeline_tamper_refused(snapshot, name):
    source, digest = snapshot
    path = source / name
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        pages.preview(source, digest, pages.query(), confirmed=True)


def test_repinned_modified_plan_refused(plan, tmp_path):
    common, value = plan
    value['pages'][0]['page_action_count'] = 999
    updated = queue._digest({k: v for k, v in value.items() if k != pages.PLAN_PIN}, pages.PLAN_PIN)
    common[2].write_bytes(ws.json_bytes(updated))
    with pytest.raises(ValueError):
        pages.export_page(*common[:-1], updated[pages.PLAN_PIN], 1, tmp_path / 'page.json',
                          confirmed=True)


def test_saved_page_tamper_refused(plan, tmp_path):
    common, _ = plan
    target = tmp_path / 'page.json'
    pages.export_page(*common, 1, target, confirmed=True)
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        pages.verify_page(*common, 1, target, confirmed=True)


def test_unknown_history_cannot_be_zero(snapshot):
    report = pages._read_bundle(*snapshot)
    report['actions'][0]['retained_withdrawal_count'] = 0
    with pytest.raises(ValueError):
        pages._inventory(report)


def test_unknown_history_cannot_be_false(snapshot):
    report = pages._read_bundle(*snapshot)
    report['actions'][0]['prior_review_no_longer_current_in_chain'] = False
    with pytest.raises(ValueError):
        pages._inventory(report)


def test_verified_history_projection_distinguishes_known_zero(snapshot):
    report = pages._read_bundle(*snapshot)
    row = report['actions'][1]
    row.update(current_chain_state='verified_declared_chain',
               prior_review_no_longer_current_in_chain=False,
               retained_declared_disposition_change=False,
               retained_withdrawal_count=0, retained_date_reversal_count=0)
    report['verified_chain_action_count'] = 1
    value, outputs = pages._plan(report, snapshot[1], pages.query(history=['verified_declared']))
    assert value['matching']['action_count'] == 1
    assert value['omitted']['history_availability_counts']['unknown'] == 2
    assert outputs[0][0]['actions'][0]['retained_withdrawal_count'] == 0


@pytest.mark.parametrize('field,value', [
    ('ordinal', True), ('source', 'invented'), ('action_type', 'execute'),
    ('state_history', ['outside_plan'] * 3), ('packet_number', 99),
    ('current_state', 'approved'), ('current_human_review_state', 'approved'),
    ('ever_reviewed_in_declared_snapshots', True), ('original_action_resolved', True),
    ('retained_advisory_concerns', ['secret']), ('current_selected_step', 'execute'),
    ('changes', []), ('execution_authorized', True),
])
def test_invalid_projection_refused(snapshot, field, value):
    report = pages._read_bundle(*snapshot)
    report['actions'][0][field] = value
    with pytest.raises(ValueError):
        pages._inventory(report)


def test_unknown_fields_are_never_copied(snapshot):
    report = pages._read_bundle(*snapshot)
    report['actions'][0]['unknown_private_data'] = 'SENSITIVE'
    _, outputs = pages._plan(report, snapshot[1], pages.query())
    assert b'SENSITIVE' not in outputs[0][1]


def test_empty_selection_has_no_page(snapshot, tmp_path):
    spec = pages.query(state=['outside_plan'])
    value = pages.preview(*snapshot, spec, confirmed=True)
    target = tmp_path / 'empty-plan.json'
    pages.export_plan(*snapshot, spec, target, value[pages.PLAN_PIN], confirmed=True)
    assert value['page_count'] == 0 and value['pages'] == []
    with pytest.raises(ValueError):
        pages.export_page(*snapshot, target, value[pages.PLAN_PIN], 1,
                          tmp_path / 'page.json', confirmed=True)


def test_page_byte_budget(snapshot, monkeypatch):
    monkeypatch.setattr(pages, 'MAX_PAGE_BYTES', 1)
    with pytest.raises(ValueError):
        pages.preview(*snapshot, pages.query(1), confirmed=True)


def test_plan_byte_budget(snapshot, monkeypatch):
    monkeypatch.setattr(pages, 'MAX_PLAN_BYTES', 1)
    with pytest.raises(ValueError):
        pages.preview(*snapshot, pages.query(1), confirmed=True)


def test_wrong_preview_and_overlap(snapshot, plan, tmp_path):
    common, _ = plan
    target = tmp_path / 'wrong.json'
    with pytest.raises(ValueError):
        pages.export_plan(*snapshot, pages.query(), target, '0'*64, confirmed=True)
    assert not target.exists()
    with pytest.raises(ValueError):
        pages.export_page(*common, 1, snapshot[0] / 'nested.json', confirmed=True)
    with pytest.raises(ValueError):
        pages.export_page(*common, 1, common[2], confirmed=True)
    with pytest.raises(ValueError):
        pages.preview(*snapshot, pages.query())


def test_read_does_not_claim_fresh_recomputation(snapshot, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('Fresh recomputation should not be performed')
    monkeypatch.setattr(timeline, '_values', forbidden)
    value = pages.preview(*snapshot, pages.query(), confirmed=True)
    assert value['retained_snapshot_only'] and not value['fresh_source_recomputation_performed']


def test_cli_round_trip(snapshot, tmp_path, capsys):
    source, digest = snapshot
    flags = ['--source', str(source), '--source-sha256', digest, '--confirm-local']
    query = ['--page-size', '1', '--state', 'review_pending', '--history', 'unknown']
    assert pages.main(['preview', *flags, *query]) == 0
    pin = capsys.readouterr().out.strip()
    plan = tmp_path / 'plan.json'
    assert pages.main(['export-plan', *flags, *query, '--plan-sha256', pin,
                       '--output', str(plan)]) == 0
    page = tmp_path / 'page.json'
    args = [*flags, '--plan', str(plan), '--plan-sha256', pin,
            '--page-number', '1', '--output', str(page)]
    assert pages.main(['export-page', *args]) == 0
    assert pages.main(['verify-page', *args]) == 0
