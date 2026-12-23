"""The planned portfolio includes work before review and preserves unknown history."""
from pathlib import Path

import pytest

from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_advisory_declaration_chain as chain
from evals import task_context_pilot_delivery_advisory_declaration_revision as revision
from evals import task_context_pilot_delivery_advisory_human_review as human
from evals import task_context_pilot_delivery_advisory_packet_plan as planner
from evals import task_context_pilot_delivery_advisory_portfolio as portfolio
from evals import task_context_pilot_delivery_advisory_reconciliation as reconciliation
from evals import task_context_pilot_delivery_advisory_registration as registration
from evals import task_context_pilot_delivery_continuity_advisory as advisory
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_delivery_advisory_multi_packet import build_packet
from test_task_context_pilot_delivery_advisory_packet_plan import original
from test_task_context_pilot_delivery_advisory_human_review import pin
from test_task_context_pilot_delivery_registered_continuity import registered_pair


@pytest.fixture
def planned(original, tmp_path):
    spec = planner.selection([2, 1, 3], max_items=2)
    result = planner.preview(*original, spec, confirmed=True)
    plan_path = tmp_path / 'portfolio-plan.json'
    planner.export_plan(*original, spec, plan_path, result[planner.PIN], confirmed=True)
    common = (*original, plan_path, result[planner.PIN])
    index = tmp_path / 'portfolio-index.json'
    digest = portfolio.prepare_index(*common, index, confirmed=True)
    return (*common, index, digest), ws.load_json(index)


def register(common, row, target):
    result = registration.record(*common[:4], row['packet_id'],
                                 [row[k] for k in reconciliation.PATH_FIELDS],
                                 [row[k] for k in reconciliation.PIN_FIELDS],
                                 target, confirmed=True)
    return result[registration.PIN]


@pytest.fixture
def progressed(planned, tmp_path):
    common, value = planned
    first = build_packet(tmp_path / 'portfolio-packet-a', common[:4], [2, 1],
                         ['investigate_listed_step', 'pending'])
    descriptor = tmp_path / 'review-descriptor.json'
    digest = register(common, first, descriptor)
    target = tmp_path / 'portfolio-packet-b'
    planner.export_packet(*common[:6], 2, target, confirmed=True)
    a, b = value['packets']
    a.update(state='review_registered', packet_dir=first['packet_dir'],
             review_descriptor=str(descriptor.resolve()), review_descriptor_sha256=digest)
    b.update(state='exported', packet_dir=str(target.resolve()))
    return (*common[:-1], pin(common[-2], value)), value, first


def report(common, target):
    digest = portfolio.preview(*common, confirmed=True)[portfolio.PIN]
    portfolio.export(*common, target, digest, confirmed=True)
    assert portfolio.verify(*common, target, digest, confirmed=True)[portfolio.PIN] == digest
    return ws.load_json(target / portfolio.FILES[0])


def test_planned_only_is_not_a_failure(planned, tmp_path):
    common, _ = planned
    value = report(common, tmp_path / 'portfolio')
    assert value['packet_state_counts']['not_exported_declared'] == 2
    assert value['action_state_counts']['planned_not_exported'] == 3
    assert value['original_action_count'] == 3
    assert value['verified_chain_action_count'] == 0
    assert all(r['retained_withdrawal_count'] is None for r in value['actions'])
    assert not value['execution_authorized']


def test_mixed_progress_retains_every_action(progressed, tmp_path):
    common, _, _ = progressed
    target = tmp_path / 'portfolio'
    value = report(common, target)
    assert value['packet_state_counts'] == {'not_exported_declared': 0, 'exported': 1,
                                             'review_registered': 1}
    assert [r['state'] for r in value['actions']] == [
        'review_pending', 'human_review_declared', 'packet_exported']
    assert [r['packet_number'] for r in value['actions']] == [1, 1, 2]
    assert value['actions'][0]['chain_state'] == 'not_declared'
    assert value['actions'][2]['chain_state'] == 'not_applicable'
    assert all(r['retained_withdrawal_count'] is None for r in value['actions'])
    assert value['resolved_original_action_count'] == 0
    html = (target / portfolio.FILES[1]).read_bytes()
    assert b'portfolio-packet-a' not in html and str(tmp_path).encode() not in html
    assert b'Unknown' in html


def test_outside_plan_is_distinct_from_unexported(original, tmp_path):
    spec = planner.selection([2])
    plan = planner.preview(*original, spec, confirmed=True)
    path = tmp_path / 'plan.json'
    planner.export_plan(*original, spec, path, plan[planner.PIN], confirmed=True)
    args = (*original, path, plan[planner.PIN])
    index = tmp_path / 'index.json'
    digest = portfolio.prepare_index(*args, index, confirmed=True)
    value = report((*args, index, digest), tmp_path / 'portfolio')
    assert value['action_state_counts']['outside_plan'] == 2
    assert value['action_state_counts']['planned_not_exported'] == 1
    assert [r['packet_number'] for r in value['actions']] == [None, 1, None]


@pytest.fixture
def revised(progressed, tmp_path):
    common, value, first = progressed
    row = value['packets'][0]
    packet = Path(first['packet_dir']) / advisory.FILES[0]
    custody = ws.load_json(Path(first['packet_dir']) / advisory.FILES[1])
    base = (packet, custody['packet_sha256'], Path(first['history_index']), first['history_index_sha256'],
            Path(first['history_bundle']), first['history_bundle_sha256'],
            Path(first['human_template']), first['human_template_sha256'],
            Path(first['human_declaration']), first['human_declaration_sha256'])
    patch = tmp_path / 'withdrawal-patch.json'
    declaration = revision.patch_template(*base, [1], patch, confirmed=True)
    note = tmp_path / 'withdrawal-note.txt'
    collector.save(note, b'Explicit new withdrawal note.')
    declaration['changes'][0].update(operation='withdraw', state='pending', selected_step=None,
                                     reviewer_id='withdrawal-reviewer', review_date='2026-01-01',
                                     note_path=str(note.resolve()), note_bytes_sha256=collector.sha(note.read_bytes()))
    patch_pin = pin(patch, declaration)
    bundle = tmp_path / 'withdrawal-bundle'
    receipt = revision.preview(*base, patch, patch_pin, confirmed=True)
    revision.export(*base, patch, patch_pin, bundle, receipt[revision.PIN], confirmed=True)
    index = tmp_path / 'withdrawal-chain-index.json'
    chain_index = {'format': chain.INDEX, 'template_sha256': base[7],
                   'initial_declaration_bytes_sha256': base[9], 'revisions': [{
                       'revision_id': 'withdrawal', 'patch_path': str(patch.resolve()),
                       'patch_bytes_sha256': patch_pin, 'bundle_path': str(bundle.resolve()),
                       'bundle_sha256': receipt[revision.PIN]}]}
    collector.save(index, ws.json_bytes(chain_index))
    chain_pin = collector.sha(index.read_bytes())
    target = tmp_path / 'retained-chain'
    chain_receipt = chain.preview(*base, index, chain_pin, confirmed=True)
    chain.export(*base, index, chain_pin, target, chain_receipt[chain.PIN], confirmed=True)
    # Register a newly reviewed current declaration that points to the exact chain tip.
    current = bundle / revision.FILES[0]
    args = (*base[:8], current, receipt['revised_declaration_bytes_sha256'])
    human_target = tmp_path / 'revised-human'
    human_pin = human.preview(*args, confirmed=True)[human.PIN]
    human.export(*args, human_target, human_pin, confirmed=True)
    first = dict(first, human_declaration=str(current.resolve()),
                 human_declaration_sha256=args[-1], human_bundle=str(human_target.resolve()),
                 human_bundle_sha256=human_pin)
    descriptor = tmp_path / 'revised-review-descriptor.json'
    descriptor_pin = register(common, first, descriptor)
    row.update(review_descriptor=str(descriptor.resolve()), review_descriptor_sha256=descriptor_pin,
               revision_chain={'initial_declaration': str(base[8].resolve()),
                               'initial_declaration_sha256': base[9], 'index': str(index.resolve()),
                               'index_sha256': chain_pin, 'bundle': str(target.resolve()),
                               'bundle_sha256': chain_receipt[chain.PIN]})
    return (*common[:-1], pin(common[-2], value)), value, patch, note


def test_withdrawal_survives_current_pending_state(revised, tmp_path):
    common, _, _, _ = revised
    value = report(common, tmp_path / 'portfolio')
    row = value['actions'][1]
    assert row['state'] == 'review_pending'
    assert row['prior_review_no_longer_current']
    assert row['retained_withdrawal_count'] == row['retained_date_reversal_count'] == 1
    assert row['chain_state'] == 'verified_declared_chain'
    assert value['prior_review_no_longer_current_count_in_declared_chains'] == 1
    assert value['verified_chain_action_count'] == 2
    assert value['actions'][2]['retained_withdrawal_count'] is None
    assert not value['historical_completeness_verified']


@pytest.mark.parametrize('which', ['missing', 'duplicate', 'wrong_order', 'boolean_number',
                                  'bad_state', 'fabricated_review', 'wrong_plan',
                                  'wrong_descriptor_pin', 'swap_packet_dir', 'extra_field'])
def test_bad_declarations_refused(progressed, which):
    common, value, _ = progressed
    a, b = value['packets']
    if which == 'missing':
        value['packets'].pop()
    elif which == 'duplicate':
        b['packet_number'] = a['packet_number']
    elif which == 'wrong_order':
        value['packets'].reverse()
    elif which == 'boolean_number':
        a['packet_number'] = True
    elif which == 'bad_state':
        b['state'] = 'approved'
    elif which == 'fabricated_review':
        b['review_descriptor'] = a['review_descriptor']
    elif which == 'wrong_plan':
        value['plan_sha256'] = '0'*64
    elif which == 'wrong_descriptor_pin':
        a['review_descriptor_sha256'] = '0'*64
    elif which == 'swap_packet_dir':
        a['packet_dir'], b['packet_dir'] = b['packet_dir'], a['packet_dir']
    else:
        a['execution_authorized'] = True
    digest = pin(common[-2], value)
    with pytest.raises(ValueError):
        portfolio.preview(*common[:-1], digest, confirmed=True)


@pytest.mark.parametrize('field', portfolio.CHAIN_FIELDS[1::2])
def test_bad_chain_pin_refused(revised, field):
    common, value, _, _ = revised
    value['packets'][0]['revision_chain'][field] = '0'*64
    digest = pin(common[-2], value)
    with pytest.raises(ValueError):
        portfolio.preview(*common[:-1], digest, confirmed=True)


def test_wrong_chain_tip_refused(revised, progressed):
    common, value, _, _ = revised
    old = progressed[1]['packets'][0]
    current = value['packets'][0]
    # The fixture shares the declaration object; reconstruct the old
    # descriptor independently from its retained original file.
    descriptor = common[-2].parent / 'review-descriptor.json'
    original = ws.load_json(descriptor)
    current.update(review_descriptor=str(descriptor.resolve()),
                   review_descriptor_sha256=original[registration.PIN])
    digest = pin(common[-2], value)
    with pytest.raises(ValueError):
        portfolio.preview(*common[:-1], digest, confirmed=True)


def test_withdrawal_note_tamper_refused(revised):
    common, _, _, note = revised
    note.write_bytes(b'changed')
    with pytest.raises(ValueError):
        portfolio.preview(*common, confirmed=True)


@pytest.mark.parametrize('name', portfolio.FILES)
def test_saved_portfolio_tamper_refused(progressed, tmp_path, name):
    common, _, _ = progressed
    digest = portfolio.preview(*common, confirmed=True)[portfolio.PIN]
    target = tmp_path / 'portfolio'
    portfolio.export(*common, target, digest, confirmed=True)
    path = target / name
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        portfolio.verify(*common, target, digest, confirmed=True)


def test_wrong_preview_and_overlap(progressed, tmp_path):
    common, value, _ = progressed
    target = tmp_path / 'wrong'
    with pytest.raises(ValueError):
        portfolio.export(*common, target, '0'*64, confirmed=True)
    assert not target.exists()
    digest = portfolio.preview(*common, confirmed=True)[portfolio.PIN]
    with pytest.raises(ValueError):
        portfolio.export(*common, Path(value['packets'][0]['packet_dir']) / 'nested',
                         digest, confirmed=True)
    with pytest.raises(ValueError):
        portfolio.preview(*common)


def test_cli_round_trip(planned, tmp_path, capsys):
    common, _ = planned
    paths, pins, source, source_pin, plan, plan_pin, index, index_pin = common
    flags = ['--source', str(source), '--source-sha256', source_pin, '--plan', str(plan),
             '--plan-sha256', plan_pin, '--confirm-local']
    for path, digest in zip(paths, pins):
        flags.extend(['--descriptor', str(path), '--descriptor-sha256', digest])
    output = tmp_path / 'fresh-index.json'
    assert portfolio.main(['prepare-index', *flags, '--output', str(output)]) == 0
    assert capsys.readouterr().out.strip() == index_pin
    flags.extend(['--index', str(index), '--index-sha256', index_pin])
    assert portfolio.main(['preview', *flags]) == 0
    digest = capsys.readouterr().out.strip()
    flags.extend(['--bundle', str(tmp_path / 'portfolio'), '--bundle-sha256', digest])
    assert portfolio.main(['export', *flags]) == 0
    assert portfolio.main(['verify', *flags]) == 0
