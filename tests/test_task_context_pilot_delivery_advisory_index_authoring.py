"""Author retained indices directly from verified original artifacts."""
import copy
from pathlib import Path

import pytest

from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_advisory_campaign as campaign
from evals import task_context_pilot_delivery_advisory_declaration_chain as chain
from evals import task_context_pilot_delivery_advisory_index_authoring as author
from evals import task_context_pilot_delivery_advisory_intake as intake
from evals import task_context_pilot_delivery_advisory_portfolio_timeline as timeline
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_delivery_advisory_campaign import overlapping
from test_task_context_pilot_delivery_advisory_declaration_chain import retained_chain
from test_task_context_pilot_delivery_advisory_declaration_revision import base, patch
from test_task_context_pilot_delivery_advisory_human_review import human
from test_task_context_pilot_delivery_advisory_history import retained
from test_task_context_pilot_delivery_advisory_intake import roster, first_round, history_inputs
from test_task_context_pilot_delivery_advisory_exchange import standalone
from test_task_context_pilot_delivery_advisory_portfolio_timeline import retained_timeline
from test_task_context_pilot_delivery_advisory_portfolio import planned
from test_task_context_pilot_delivery_advisory_packet_plan import original
from test_task_context_pilot_delivery_continuity_advisory import prepared
from test_task_context_pilot_delivery_registered_continuity import registered_pair


@pytest.fixture
def round_case(history_inputs):
    common, value = history_inputs
    rows = [author.round_entry(r['round_id'], r['declaration_path'], r['declaration_sha256'],
                               r['intake_bundle'], r['intake_bundle_sha256'])
            for r in value['rounds']]
    return 'rounds', common[:-2], rows, common[-2], common[-1]


@pytest.fixture
def revision_case(retained_chain):
    common, value = retained_chain
    rows = [author.linked_entry('revision', r['revision_id'], r['patch_path'],
                                r['patch_bytes_sha256'], r['bundle_path'], r['bundle_sha256'])
            for r in value['revisions']]
    return 'revisions', common[:-2], rows, common[-2], common[-1]


@pytest.fixture
def update_case(retained_timeline):
    common, value, _ = retained_timeline
    rows = [author.linked_entry('update', r['update_id'], r['patch_path'],
                                r['patch_bytes_sha256'], r['bundle_path'], r['bundle_sha256'])
            for r in value['updates']]
    return 'updates', common[:-2], rows, common[-2], common[-1]


@pytest.fixture
def campaign_case(overlapping):
    common, value = overlapping
    rows = [author.portfolio_entry(r['portfolio_id'], r['plan_path'], r['plan_sha256'],
                                  r['index_path'], r['index_sha256'], r['bundle_path'],
                                  r['bundle_sha256']) for r in value['portfolios']]
    return 'campaign', common[:-2], rows, common[-2], common[-1]


@pytest.fixture(params=['round_case', 'revision_case', 'update_case', 'campaign_case'])
def case(request):
    return request.getfixturevalue(request.param)


def test_authored_index_matches_existing_format(case, tmp_path):
    mode, args, rows, original, original_pin = case
    digest = author.preview(mode, args, rows, confirmed=True)
    assert digest == original_pin
    target = tmp_path / 'authored-index.json'
    assert author.export(mode, args, rows, target, digest, confirmed=True) == digest
    assert author.verify(mode, args, rows, target, digest, confirmed=True) == digest
    assert target.read_bytes() == original.read_bytes()
    if mode == 'rounds':
        assert len(intake.preview_history(*args, target, digest, confirmed=True)) == 64
    else:
        module = {'revisions': chain, 'updates': timeline, 'campaign': campaign}[mode]
        assert not module.preview(*args, target, digest, confirmed=True)['execution_authorized']


def test_duplicate_member_refused(case):
    mode, args, rows, _, _ = case
    with pytest.raises(ValueError):
        author.preview(mode, args, [rows[0], rows[0]], confirmed=True)


def test_wrong_pin_refused(case):
    mode, args, rows, _, _ = case
    rows = copy.deepcopy(rows)
    key = 'intake_bundle_sha256' if mode == 'rounds' else 'bundle_sha256'
    rows[0][key] = '0'*64
    with pytest.raises(ValueError):
        author.preview(mode, args, rows, confirmed=True)


def test_extra_field_refused(case):
    mode, args, rows, _, _ = case
    rows = copy.deepcopy(rows)
    rows[0]['approved'] = True
    with pytest.raises(ValueError):
        author.preview(mode, args, rows, confirmed=True)


def test_wrong_preview_no_write(case, tmp_path):
    mode, args, rows, _, _ = case
    target = tmp_path / 'wrong.json'
    with pytest.raises(ValueError):
        author.export(mode, args, rows, target, '0'*64, confirmed=True)
    assert not target.exists()


def test_exclusive_destination(case):
    mode, args, rows, original, digest = case
    before = original.read_bytes()
    with pytest.raises(ValueError):
        author.export(mode, args, rows, original, digest, confirmed=True)
    assert original.read_bytes() == before


def test_saved_index_tamper_refused(case, tmp_path):
    mode, args, rows, _, digest = case
    target = tmp_path / 'authored.json'
    author.export(mode, args, rows, target, digest, confirmed=True)
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        author.verify(mode, args, rows, target, digest, confirmed=True)


@pytest.mark.parametrize('fixture', ['revision_case', 'update_case'])
def test_linked_indices_cannot_skip_previous_revision(request, fixture):
    mode, args, rows, _, _ = request.getfixturevalue(fixture)
    with pytest.raises(ValueError):
        author.preview(mode, args, rows[1:], confirmed=True)


def test_round_order_is_explicit(round_case, tmp_path):
    mode, args, rows, _, digest = round_case
    reverse = list(reversed(rows))
    new = author.preview(mode, args, reverse, confirmed=True)
    assert new != digest
    target = tmp_path / 'reversed.json'
    author.export(mode, args, reverse, target, new, confirmed=True)
    assert [r['round_id'] for r in ws.load_json(target)['rounds']] == [r['round_id'] for r in reverse]


def test_campaign_order_is_explicit(campaign_case, tmp_path):
    mode, args, rows, _, digest = campaign_case
    reverse = list(reversed(rows))
    new = author.preview(mode, args, reverse, confirmed=True)
    assert new != digest
    target = tmp_path / 'reversed.json'
    author.export(mode, args, reverse, target, new, confirmed=True)
    assert [r['portfolio_id'] for r in ws.load_json(target)['portfolios']] == [
        r['portfolio_id'] for r in reverse]


@pytest.mark.parametrize('which', ['round', 'revision', 'update', 'campaign'])
def test_bad_entry_identifier(which, tmp_path):
    path = tmp_path / 'input'
    digest = '0'*64
    with pytest.raises(ValueError):
        if which == 'round':
            author.round_entry('../unsafe', path, digest, path, digest)
        elif which == 'campaign':
            author.portfolio_entry('../unsafe', path, digest, path, digest, path, digest)
        else:
            author.linked_entry(which, '../unsafe', path, digest, path, digest)


def test_parent_and_child_paths_refused(tmp_path):
    rows = [author.linked_entry('revision', 'one', tmp_path / 'bundle' / 'patch',
                                'a'*64, tmp_path / 'bundle', 'b'*64)]
    with pytest.raises(ValueError):
        author._population(rows, 8, 1, 'revision_id', ('patch_path', 'bundle_path'),
                           ('patch_bytes_sha256', 'bundle_sha256'), ('bundle_sha256',))


def test_unconfirmed_authoring_refused(round_case):
    mode, args, rows, _, _ = round_case
    with pytest.raises(ValueError):
        author.preview(mode, args, rows)


def test_cli_round_history_authoring(round_case, tmp_path, capsys):
    mode, args, rows, _, digest = round_case
    flags = ['--packet', str(args[0]), '--packet-sha256', args[1],
             '--roster', str(args[2]), '--roster-sha256', args[3], '--confirm-local']
    for row in rows:
        flags.extend(['--entry', row['round_id'], row['declaration_path'],
                      row['declaration_sha256'], row['intake_bundle'], row['intake_bundle_sha256']])
    assert author.main([mode, 'preview', *flags]) == 0
    assert capsys.readouterr().out.strip() == digest
    flags.extend(['--output', str(tmp_path / 'history.json'), '--output-sha256', digest])
    assert author.main([mode, 'export', *flags]) == 0
    assert author.main([mode, 'verify', *flags]) == 0


def test_cli_campaign_authoring(campaign_case, tmp_path, capsys):
    mode, args, rows, _, digest = campaign_case
    paths, pins, source, source_pin = args
    flags = ['--source', str(source), '--source-sha256', source_pin, '--confirm-local']
    for path, pin in zip(paths, pins):
        flags.extend(['--descriptor', str(path), '--descriptor-sha256', pin])
    for row in rows:
        flags.extend(['--entry', row['portfolio_id'], row['plan_path'], row['plan_sha256'],
                      row['index_path'], row['index_sha256'], row['bundle_path'], row['bundle_sha256']])
    assert author.main([mode, 'preview', *flags]) == 0
    assert capsys.readouterr().out.strip() == digest
    flags.extend(['--output', str(tmp_path / 'campaign.json'), '--output-sha256', digest])
    assert author.main([mode, 'export', *flags]) == 0
    assert author.main([mode, 'verify', *flags]) == 0
