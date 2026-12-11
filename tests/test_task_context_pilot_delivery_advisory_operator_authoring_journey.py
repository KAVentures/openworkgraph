"""Use the authoring tools through a full retained local operator journey.

These are real original artifact validators with deterministic test data,
not mocks of the private custody, history, review or portfolio operations.
"""
from pathlib import Path

import pytest

from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_advisory_batch as prepared
from evals import task_context_pilot_delivery_advisory_declaration_chain as chain
from evals import task_context_pilot_delivery_advisory_declaration_revision as revision
from evals import task_context_pilot_delivery_advisory_history as history
from evals import task_context_pilot_delivery_advisory_human_review as review
from evals import task_context_pilot_delivery_advisory_index_authoring as indices
from evals import task_context_pilot_delivery_advisory_intake as intake
from evals import task_context_pilot_delivery_advisory_portfolio as portfolio
from evals import task_context_pilot_delivery_advisory_portfolio_progress as progress
from evals import task_context_pilot_delivery_advisory_portfolio_timeline as timeline
from evals import task_context_pilot_delivery_advisory_progress_authoring as progress_author
from evals import task_context_pilot_delivery_advisory_registration as registration
from evals import task_context_pilot_delivery_advisory_review_authoring as human_author
from evals import task_context_pilot_delivery_advisory_round_authoring as round_author
from evals import task_context_pilot_delivery_advisory_workbench as workbench
from evals import task_context_pilot_delivery_advisory_workbench_status as status
from evals import task_context_pilot_delivery_continuity_advisory as advisory
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_delivery_advisory_workbench import kit
from test_task_context_pilot_delivery_advisory_batch import exported
from test_task_context_pilot_delivery_advisory_packet_plan import original, plan
from test_task_context_pilot_delivery_continuity_advisory import response
from test_task_context_pilot_delivery_registered_continuity import registered_pair


def save_author(module, args, destination):
    digest = module.preview(*args, confirmed=True)
    module.export(*args, destination, digest, confirmed=True)
    assert module.verify(*args, destination, digest, confirmed=True) == digest
    return digest


def save_bundle(module, args, destination):
    receipt = module.preview(*args, confirmed=True)
    module.export(*args, destination, receipt[module.PIN], confirmed=True)
    return receipt


def register_review(original, packet_dir, history_index, history_pin, history_bundle,
                    history_bundle_pin, template, template_pin, declaration, declaration_pin,
                    review_bundle, review_bundle_pin, target):
    custody = ws.load_json(packet_dir / advisory.FILES[1])
    paths = [packet_dir, history_index, history_bundle, template, declaration, review_bundle]
    pins = [custody[advisory.PIN], history_pin, history_bundle_pin,
            template_pin, declaration_pin, review_bundle_pin]
    result = registration.record(*original, 'operator-review', paths, pins, target, confirmed=True)
    return result[registration.PIN]


@pytest.fixture
def journey(kit, tmp_path):
    args, desk, desk_receipt = kit
    plan_args, batch_dir, batch_pin, selection = args[:6], *args[6:]
    packet_args = workbench.packet_args(plan_args, batch_dir, batch_pin, selection,
                                        desk, desk_receipt[workbench.PIN], 1, confirmed=True)
    packet, packet_pin, roster, roster_pin = packet_args
    custody = ws.load_json(packet.parent / advisory.FILES[1])
    return_value = response(ws.load_json(packet), custody)
    responses, retained_rounds = [], []
    for rid, states in (('round-one', ['returned', 'declared_failed']),
                        ('round-two', ['returned', 'returned'])):
        rows = []
        for number, (mid, state) in enumerate(zip(selection['member_ids'], states), 1):
            if state == 'returned':
                path = tmp_path / (rid + '-response-' + str(number) + '.json')
                collector.save(path, ws.json_bytes(return_value) + b' ' * number)
                rows.append(round_author.member(mid, state, path, collector.sha(path.read_bytes())))
                responses.append(path)
            else:
                rows.append(round_author.member(mid, state))
        declaration = tmp_path / (rid + '-declaration.json')
        digest = save_author(round_author, (*packet_args, round_author.spec(rid, rows)), declaration)
        bundle = tmp_path / (rid + '-intake')
        receipt = save_bundle(intake, (*packet_args, declaration, digest), bundle)
        retained_rounds.append(indices.round_entry(rid, declaration, digest, bundle, receipt[intake.PIN]))
    history_spec = tmp_path / 'history-spec.json'
    spec_pin = save_author(indices, ('rounds', packet_args, retained_rounds), history_spec)
    history_index = tmp_path / 'history-index.json'
    history_index_pin = intake.preview_history(*packet_args, history_spec, spec_pin, confirmed=True)
    intake.export_history(*packet_args, history_spec, spec_pin, history_index, history_index_pin, confirmed=True)
    history_args = (packet, packet_pin, history_index, history_index_pin)
    history_bundle = tmp_path / 'history'
    history_receipt = save_bundle(history, history_args, history_bundle)
    human_args = (*history_args, history_bundle, history_receipt[history.PIN])
    template = tmp_path / 'human-template.json'
    template_value = review.template(*human_args, template, confirmed=True)
    human_args = (*human_args, template, template_value[review.TEMPLATE_PIN])
    initial_note = tmp_path / 'initial-review-note.txt'
    collector.save(initial_note, b'Explicit local investigation.')
    row = human_author.decision(1, 'investigate_listed_step', 'local-reviewer', '2026-03-02',
                                initial_note, collector.sha(initial_note.read_bytes()),
                                step=template_value['items'][0]['allowed_review_steps'][0])
    initial_rows = [row] + [human_author.pending(i['item']) for i in template_value['items'][1:]]
    initial = tmp_path / 'initial-human-declaration.json'
    initial_pin = save_author(human_author, (*human_args, human_author.spec(initial_rows)), initial)
    initial_bundle = tmp_path / 'initial-review'
    initial_receipt = save_bundle(review, (*human_args, initial, initial_pin), initial_bundle)
    first_descriptor = tmp_path / 'initial-descriptor.json'
    first_descriptor_pin = register_review(plan_args[:4], packet.parent, history_index,
                                           history_index_pin, history_bundle, history_receipt[history.PIN],
                                           template, template_value[review.TEMPLATE_PIN], initial, initial_pin,
                                           initial_bundle, initial_receipt[review.PIN], first_descriptor)
    base_index = batch_dir / prepared.INDEX
    base_args = (*plan_args, base_index, collector.sha(base_index.read_bytes()))
    first_patch = tmp_path / 'first-progress-patch.json'
    first_spec = progress_author.spec([progress_author.registered(1, first_descriptor, first_descriptor_pin)])
    first_patch_pin = save_author(progress_author, (*base_args, first_spec), first_patch)
    first_progress = tmp_path / 'first-progress'
    first_receipt = save_bundle(progress, (*base_args, first_patch, first_patch_pin), first_progress)
    # Explicit withdrawal must retain the exact original note and declaration.
    withdrawal = tmp_path / 'withdrawal-note.txt'
    collector.save(withdrawal, b'Explicit withdrawal; additional context needed.')
    revised = human_author.spec([human_author.withdraw(1, 'local-reviewer', '2026-03-01',
                                                        withdrawal, collector.sha(withdrawal.read_bytes()))],
                                revise=True)
    revision_patch = tmp_path / 'revision-patch.json'
    revision_args = (*human_args, initial, initial_pin)
    revision_patch_pin = save_author(human_author, (*revision_args, revised), revision_patch)
    revision_bundle = tmp_path / 'revision'
    revision_receipt = save_bundle(revision, (*revision_args, revision_patch, revision_patch_pin), revision_bundle)
    chain_index = tmp_path / 'chain-index.json'
    chain_rows = [indices.linked_entry('revision', 'withdrawal', revision_patch, revision_patch_pin,
                                      revision_bundle, revision_receipt[revision.PIN])]
    chain_index_pin = save_author(indices, ('revisions', revision_args, chain_rows), chain_index)
    chain_bundle = tmp_path / 'chain'
    chain_receipt = save_bundle(chain, (*revision_args, chain_index, chain_index_pin), chain_bundle)
    current_declaration = revision_bundle / revision.FILES[0]
    current_pin = revision_receipt['revised_declaration_bytes_sha256']
    current_review = tmp_path / 'revised-review'
    current_receipt = save_bundle(review, (*human_args, current_declaration, current_pin), current_review)
    second_descriptor = tmp_path / 'revised-descriptor.json'
    second_descriptor_pin = register_review(
        plan_args[:4], packet.parent, history_index, history_index_pin, history_bundle,
        history_receipt[history.PIN], template, template_value[review.TEMPLATE_PIN],
        current_declaration, current_pin, current_review, current_receipt[review.PIN], second_descriptor)
    next_args = (*plan_args, first_progress / progress.FILES[0],
                 first_receipt['revised_index_bytes_sha256'])
    second_patch = tmp_path / 'second-progress-patch.json'
    ref = progress_author.chain_reference(initial, initial_pin, chain_index, chain_index_pin,
                                         chain_bundle, chain_receipt[chain.PIN])
    second_spec = progress_author.spec([progress_author.registered(1, second_descriptor,
                                                                   second_descriptor_pin, revision_chain=ref)])
    second_patch_pin = save_author(progress_author, (*next_args, second_spec), second_patch)
    second_progress = tmp_path / 'second-progress'
    second_receipt = save_bundle(progress, (*next_args, second_patch, second_patch_pin), second_progress)
    timeline_rows = [
        indices.linked_entry('update', 'initial-review', first_patch, first_patch_pin,
                             first_progress, first_receipt[progress.PIN]),
        indices.linked_entry('update', 'withdraw-review', second_patch, second_patch_pin,
                             second_progress, second_receipt[progress.PIN]),
    ]
    timeline_index = tmp_path / 'timeline-index.json'
    timeline_pin = save_author(indices, ('updates', base_args, timeline_rows), timeline_index)
    timeline_args = (*base_args, timeline_index, timeline_pin)
    timeline_bundle = tmp_path / 'timeline'
    timeline_receipt = save_bundle(timeline, timeline_args, timeline_bundle)
    status_args = (plan_args, batch_dir, batch_pin, desk, desk_receipt[workbench.PIN])
    status_index = tmp_path / 'status-index.json'
    status.prepare_index(*status_args, status_index, confirmed=True)
    value = ws.load_json(status_index)
    value['packets'][0]['rounds'] = retained_rounds
    status_index.write_bytes(ws.json_bytes(value))
    status_args = (*status_args, second_progress / progress.FILES[0],
                   second_receipt['revised_index_bytes_sha256'], status_index,
                   collector.sha(status_index.read_bytes()))
    status_bundle = tmp_path / 'status'
    status_receipt = save_bundle(status, status_args, status_bundle)
    return {'responses': responses, 'initial_note': initial_note, 'withdrawal': withdrawal,
            'timeline_args': timeline_args, 'timeline_bundle': timeline_bundle,
            'timeline_receipt': timeline_receipt, 'status_args': status_args,
            'status_bundle': status_bundle, 'status_receipt': status_receipt,
            'first_receipt': first_receipt, 'second_receipt': second_receipt}


def test_complete_authoring_journey_preserves_withdrawal(journey):
    j = journey
    assert j['first_receipt']['current_action_state_counts']['human_review_declared'] == 1
    assert j['second_receipt']['current_action_state_counts']['human_review_declared'] == 0
    assert j['second_receipt']['transitions'][0]['new_chain_state'] == 'verified_declared_chain'
    report = ws.load_json(j['timeline_bundle'] / timeline.FILES[0])
    action = next(row for row in report['actions'] if row['review_no_longer_current_in_snapshots'])
    assert action['state_history'] == ['packet_exported', 'human_review_declared', 'review_pending']
    assert action['retained_withdrawal_count'] == 1
    assert action['prior_review_no_longer_current_in_chain']
    assert report['resolved_original_action_count'] == 0 and not report['execution_authorized']
    assert timeline.verify(*j['timeline_args'], j['timeline_bundle'], j['timeline_receipt'][timeline.PIN],
                           confirmed=True) == j['timeline_receipt']
    result = ws.load_json(j['status_bundle'] / status.FILES[0])
    first, second = result['packets']
    assert first['suggested_local_operation'] == 'inspect_registered_review'
    assert first['declared_human_review_count'] == 0
    assert first['retained_intake_round_count'] == 2
    assert first['retained_rounds'][0]['member_state_counts']['declared_failed'] == 1
    assert second['suggested_local_operation'] == 'declare_local_intake_round'
    assert not result['provider_delivery_verified']
    assert status.verify(*j['status_args'], j['status_bundle'], j['status_receipt'][status.PIN],
                         confirmed=True) == j['status_receipt']


@pytest.mark.parametrize('which', ['earlier_response', 'initial_note', 'withdrawal'])
def test_tampering_invalidates_retained_authoring_journey(journey, which):
    j = journey
    path = j['responses'][0] if which == 'earlier_response' else j[which]
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        timeline.verify(*j['timeline_args'], j['timeline_bundle'], j['timeline_receipt'][timeline.PIN],
                        confirmed=True)
    with pytest.raises(ValueError):
        status.verify(*j['status_args'], j['status_bundle'], j['status_receipt'][status.PIN],
                      confirmed=True)
