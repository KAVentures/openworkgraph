"""End-to-end multiple independently retained advisory packets on one source.

Each packet has its own comparison, history and human review custody. Packet
item numbers deliberately differ for the same original action. Reconciliation
must use the verified original mapping and never interpret overlapping advice
as independent corroboration or gate resolution.
"""
from pathlib import Path

import pytest

from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_advisory_comparison as comparison
from evals import task_context_pilot_delivery_advisory_history as history
from evals import task_context_pilot_delivery_advisory_human_review as human
from evals import task_context_pilot_delivery_advisory_pages as pages
from evals import task_context_pilot_delivery_advisory_reconciliation as reconciliation
from evals import task_context_pilot_delivery_continuity_advisory as advisory
from evals import task_context_pilot_delivery_registered_continuity as registered
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_delivery_advisory_comparison import make_index
from test_task_context_pilot_delivery_advisory_human_review import pin
from test_task_context_pilot_delivery_continuity_advisory import response
from test_task_context_pilot_delivery_registered_continuity import registered_pair


def build_packet(root, original, ordinals, declarations):
    """Build real independently retained exchange artifacts in a private directory."""
    root.mkdir(mode=0o700)
    common = (*original, ordinals)
    packet_dir = root / 'packet'
    custody = advisory.preview(*common, confirmed=True)
    advisory.export(*common, packet_dir, custody[advisory.PIN], confirmed=True)
    packet_path = packet_dir / advisory.FILES[0]
    packet = ws.load_json(packet_path)
    packet_pin = custody['packet_sha256']
    returned = response(packet, custody)
    standalone = (packet_path, packet_pin, packet, returned)
    rounds = []
    for i, states in enumerate((['returned', 'not_received'], ['returned', 'returned'])):
        directory = root / ('round-' + str(i))
        directory.mkdir(mode=0o700)
        _, _, index, index_pin, _ = make_index(directory, standalone, states)
        target = directory / 'comparison'
        args = (packet_path, packet_pin, index, index_pin)
        preview = comparison.preview(*args, confirmed=True)[comparison.PIN]
        comparison.export(*args, target, preview, confirmed=True)
        rounds.append({
            'round_id': 'round-' + str(i),
            'index_path': str(index.resolve()), 'index_sha256': index_pin,
            'bundle_path': str(target.resolve()), 'bundle_sha256': preview,
        })
    history_index = root / 'history-index.json'
    collector.save(history_index, ws.json_bytes({
        'format': history.INDEX, 'packet_sha256': packet_pin, 'rounds': rounds,
    }))
    history_index_pin = collector.sha(history_index.read_bytes())
    args = (packet_path, packet_pin, history_index, history_index_pin)
    history_dir = root / 'history'
    history_pin = history.preview(*args, confirmed=True)[history.PIN]
    history.export(*args, history_dir, history_pin, confirmed=True)
    args = (*args, history_dir, history_pin)
    template_path = root / 'human-template.json'
    template = human.template(*args, template_path, confirmed=True)
    template_pin = template[human.TEMPLATE_PIN]
    args = (*args, template_path, template_pin)
    declaration_path = root / 'human-declaration.json'
    human.declaration_template(*args, declaration_path, confirmed=True)
    declaration = ws.load_json(declaration_path)
    for i, state in enumerate(declarations):
        if state == 'pending':
            continue
        note = root / ('note-' + str(i) + '.txt')
        collector.save(note, ('Declared human note for ' + root.name + ' item ' + str(i)).encode())
        declaration['items'][i].update(
            state=state, reviewer_id=root.name + '-reviewer', review_date='2026-02-01',
            selected_step=template['items'][i]['allowed_review_steps'][0]
            if state == 'investigate_listed_step' else None,
            note_path=str(note.resolve()), note_bytes_sha256=collector.sha(note.read_bytes()),
        )
    declaration_pin = pin(declaration_path, declaration)
    args = (*args, declaration_path, declaration_pin)
    review_dir = root / 'human-review'
    review_pin = human.preview(*args, confirmed=True)[human.PIN]
    human.export(*args, review_dir, review_pin, confirmed=True)
    return {
        'packet_id': root.name, 'ordinals': ordinals,
        'packet_dir': str(packet_dir.resolve()), 'custody_sha256': custody[advisory.PIN],
        'history_index': str(history_index.resolve()), 'history_index_sha256': history_index_pin,
        'history_bundle': str(history_dir.resolve()), 'history_bundle_sha256': history_pin,
        'human_template': str(template_path.resolve()), 'human_template_sha256': template_pin,
        'human_declaration': str(declaration_path.resolve()), 'human_declaration_sha256': declaration_pin,
        'human_bundle': str(review_dir.resolve()), 'human_bundle_sha256': review_pin,
    }


@pytest.fixture
def multi_packet(registered_pair, tmp_path):
    paths, pins = registered_pair
    source = tmp_path / 'registered'
    source_pin = registered.preview(paths, pins, confirmed=True)[registered.PIN]
    registered.export(paths, pins, source, source_pin, confirmed=True)
    original = (paths, pins, source, source_pin)
    # Original ordinal 2 is item 1 in packet-a and item 2 in packet-b.
    a = build_packet(tmp_path / 'packet-a', original, [2, 1],
                     ['investigate_listed_step', 'pending'])
    b = build_packet(tmp_path / 'packet-b', original, [3, 2],
                     ['need_more_context', 'decline_advice'])
    value = {'format': reconciliation.INDEX, 'registered_continuity_bundle_sha256': source_pin,
             'packets': [a, b]}
    path = tmp_path / 'reconciliation-index.json'
    collector.save(path, ws.json_bytes(value))
    return (*original, path, collector.sha(path.read_bytes())), value


def test_overlap_keeps_distinct_local_item_numbers(multi_packet, tmp_path):
    common, value = multi_packet
    digest = reconciliation.preview(*common, confirmed=True)[reconciliation.PIN]
    target = tmp_path / 'reconciliation'
    reconciliation.export(*common, target, digest, confirmed=True)
    assert reconciliation.verify(*common, target, digest, confirmed=True)[reconciliation.PIN] == digest
    report = ws.load_json(target / reconciliation.FILES[0])
    assert report['original_action_count'] == 3
    assert report['selected_original_action_count'] == 3
    assert report['selected_observation_count'] == 4
    first, shared, last = report['actions']
    assert first['coverage_state'] == 'selected_pending_only'
    assert last['coverage_state'] == 'selected_all_declared_reviewed'
    assert shared['coverage_state'] == 'selected_all_declared_reviewed'
    assert shared['declared_disposition_state'] == 'different_declared_dispositions'
    assert shared['declared_review_observation_count'] == 2
    assert [(r['packet_id'], r['packet_item']) for r in shared['observations']] == [
        ('packet-a', 1), ('packet-b', 2)]
    assert [r['human_review']['state'] for r in shared['observations']] == [
        'investigate_listed_step', 'decline_advice']
    assert all(r['exact_action_payload_sha256'] == shared['exact_action_payload_sha256']
               for r in shared['observations'])
    assert not report['reviewer_independence_verified']
    assert not report['semantic_advice_verified'] and not report['execution_authorized']
    assert report['resolved_original_action_count'] == 0
    assert all(not row['original_action_resolved'] for row in report['actions'])
    spec = pages.query(1, disposition=['different_declared_dispositions'])
    plan = pages.preview(target, digest, spec, confirmed=True)
    assert plan['matching']['action_count'] == 1
    assert plan['omitted']['action_count'] == 2
    assert plan['original']['selected_observation_count'] == 4
    plan_path = tmp_path / 'plan.json'
    pages.export_plan(target, digest, spec, plan_path, plan[pages.PLAN_PIN], confirmed=True)
    output = tmp_path / 'page.json'
    page = pages.export_page(target, digest, plan_path, plan[pages.PLAN_PIN], 1,
                             output, confirmed=True)
    assert page['actions'][0]['ordinal'] == 2
    assert page['actions'][0]['declared_review_observation_count'] == 2
    assert b'packet-a' not in output.read_bytes() and b'packet-b' not in output.read_bytes()


@pytest.mark.parametrize('which', ['swap_custody', 'swap_history', 'swap_human_review',
                                  'swap_selection', 'reused_bundle', 'same_packet_id'])
def test_cross_packet_substitution_refused(multi_packet, which):
    common, value = multi_packet
    a, b = value['packets']
    if which == 'swap_custody':
        a['packet_dir'], b['packet_dir'] = b['packet_dir'], a['packet_dir']
    elif which == 'swap_history':
        for key in ('history_index', 'history_index_sha256', 'history_bundle', 'history_bundle_sha256'):
            a[key], b[key] = b[key], a[key]
    elif which == 'swap_human_review':
        for key in ('human_template', 'human_template_sha256', 'human_declaration',
                    'human_declaration_sha256', 'human_bundle', 'human_bundle_sha256'):
            a[key], b[key] = b[key], a[key]
    elif which == 'swap_selection':
        a['ordinals'], b['ordinals'] = b['ordinals'], a['ordinals']
    elif which == 'reused_bundle':
        a['human_bundle'] = b['human_bundle']
        a['human_bundle_sha256'] = b['human_bundle_sha256']
    else:
        a['packet_id'] = b['packet_id'].upper()
    digest = pin(common[4], value)
    with pytest.raises(ValueError):
        reconciliation.preview(*common[:-1], digest, confirmed=True)


def test_one_missing_packet_artifact_refuses_entire_reconciliation(multi_packet):
    common, value = multi_packet
    note = Path(value['packets'][1]['human_declaration']).parent / 'note-1.txt'
    note.unlink()
    with pytest.raises((ValueError, OSError)):
        reconciliation.preview(*common, confirmed=True)


def test_one_tampered_packet_cannot_be_hidden_by_filter(multi_packet, tmp_path):
    common, value = multi_packet
    digest = reconciliation.preview(*common, confirmed=True)[reconciliation.PIN]
    target = tmp_path / 'reconciliation'
    reconciliation.export(*common, target, digest, confirmed=True)
    source = Path(value['packets'][1]['human_bundle']) / human.FILES[0]
    source.write_bytes(source.read_bytes() + b' ')
    with pytest.raises(ValueError):
        reconciliation.verify(*common, target, digest, confirmed=True)
    # Retained page reads remain explicit about their weaker guarantee.
    plan = pages.preview(target, digest, pages.query(1), confirmed=True)
    assert plan['retained_snapshot_only']
    assert not plan['fresh_source_recomputation_performed']
