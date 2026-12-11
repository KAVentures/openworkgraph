"""Full retained mixed review exchange, including exact return reference validation."""
import json
from pathlib import Path

import pytest

from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_advisory_evidence_projection as evidence
from evals import task_context_pilot_delivery_advisory_mixed_context as context
from evals import task_context_pilot_delivery_advisory_mixed_context_projection as mixed
from evals import task_context_pilot_delivery_advisory_mixed_review as exchange
from evals import task_context_pilot_delivery_advisory_mixed_review_projection as review
from test_task_context_pilot_delivery_advisory_mixed_review_projection import response
from test_task_context_pilot_delivery_advisory_mixed_context import planned_mixed
from test_task_context_pilot_delivery_advisory_evidence_query import verified
from test_task_context_pilot_delivery_advisory_status_continuity import snapshots
from test_task_context_pilot_delivery_advisory_workbench_status import declared, rounds
from test_task_context_pilot_delivery_advisory_workbench import kit
from test_task_context_pilot_delivery_advisory_batch import exported
from test_task_context_pilot_delivery_advisory_packet_plan import original, plan
from test_task_context_pilot_delivery_registered_continuity import registered_pair


@pytest.fixture
def retained_packet(planned_mixed, tmp_path):
    args, rows, value = planned_mixed
    receipt = context.preview(*args, confirmed=True)
    target = tmp_path / 'mixed-context'
    context.export(*args, target, receipt[mixed.PIN], confirmed=True)
    params = (args, target, receipt[mixed.PIN], [(1, 1), (2, 1), (3, 1)], review.MAX_PACKET)
    custody = exchange.preview(*params, confirmed=True)
    packet = tmp_path / 'review-packet'
    exchange.export(*params, packet, custody[review.PIN], confirmed=True)
    return params, packet, custody


@pytest.fixture
def retained_return(retained_packet, tmp_path):
    params, packet, custody = retained_packet
    raw = (packet / exchange.PACKET_FILE).read_bytes()
    value = response(raw)
    returned = tmp_path / 'response.json'
    collector.save(returned, evidence.canonical(value))
    args = (*params, packet, custody[review.PIN], returned, collector.sha(returned.read_bytes()))
    result = exchange.preview_return(*args, confirmed=True)
    target = tmp_path / 'returned-review.json'
    exchange.export_return(*args, target, result[review.RETURN_PIN], confirmed=True)
    return args, target, result


def test_verified_packet_round_trip(retained_packet, tmp_path):
    params, packet, custody = retained_packet
    assert exchange.verify(*params, packet, custody[review.PIN], confirmed=True) == custody
    assert set(p.name for p in packet.iterdir()) == set(exchange.FILES)
    raw = (packet / exchange.PACKET_FILE).read_bytes()
    value = json.loads(raw)
    assert [r['view'] for r in value['observations']] == [
        'packet', 'original_item', 'compact_snapshot_item']
    assert collector.sha(raw) == custody['packet_bytes_sha256']
    assert str(tmp_path).encode() not in raw
    assert b'member-a' not in raw and b'untrusted_advice' not in raw
    assert not custody['external_distribution_authorized']


def test_verified_return_round_trip(retained_return):
    args, target, result = retained_return
    assert exchange.verify_return(*args, target, result[review.RETURN_PIN], confirmed=True) == result
    assert result['proposal_count'] == 1
    assert result['selected_reference_count'] == 3
    assert result['proposals'][0]['original_references'][0]['page_number'] == 1
    assert result['proposals'][0]['original_references'][1]['page_number'] == 2
    assert not result['human_review_declared']
    assert not result['execution_authorized']
    assert target.read_bytes() == evidence.canonical(result)


@pytest.mark.parametrize('which', ['packet', 'custody', 'context_page'])
def test_original_custody_tamper_refused(retained_packet, which):
    params, packet, custody = retained_packet
    if which == 'context_page':
        target = params[1] / 'page-001.json'
    else:
        target = packet / (exchange.PACKET_FILE if which == 'packet' else exchange.CUSTODY_FILE)
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        exchange.verify(*params, packet, custody[review.PIN], confirmed=True)


def test_return_tamper_and_wrong_pin_refused(retained_return):
    args, target, result = retained_return
    with pytest.raises(ValueError):
        exchange.preview_return(*args[:-1], '0' * 64, confirmed=True)
    path = args[-2]
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        exchange.preview_return(*args, confirmed=True)


def test_return_report_tamper_refused(retained_return):
    args, target, result = retained_return
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        exchange.verify_return(*args, target, result[review.RETURN_PIN], confirmed=True)


def test_outputs_protect_source_and_response(retained_return, tmp_path):
    args, target, result = retained_return
    for destination in (args[1] / 'nested.json', args[5] / 'nested.json', args[-2],
                        args[0][3] / 'nested.json'):
        with pytest.raises(ValueError):
            exchange.export_return(*args, destination, result[review.RETURN_PIN], confirmed=True)
    wrong = tmp_path / 'wrong-report.json'
    with pytest.raises(ValueError):
        exchange.export_return(*args, wrong, '0' * 64, confirmed=True)
    assert not wrong.exists()


def test_explicit_confirmation_required(retained_packet, retained_return):
    params, packet, custody = retained_packet
    with pytest.raises(ValueError):
        exchange.preview(*params)
    with pytest.raises(ValueError):
        exchange.preview_return(*retained_return[0])


def test_portable_handoff_keeps_original_return_contract(retained_packet, tmp_path):
    from evals import task_context_pilot_delivery_advisory_review_handoff as handoff
    params, packet, custody = retained_packet
    args = (*params, packet, custody[review.PIN], handoff.MAX_HANDOFF)
    result = exchange.preview_handoff(*args, confirmed=True)
    target = tmp_path / 'portable-handoff.json'
    assert exchange.export_handoff(*args, target, result['handoff_bytes_sha256'], confirmed=True) == result
    assert exchange.verify_handoff(*args, target, result['handoff_bytes_sha256'], confirmed=True) == result
    value = json.loads(target.read_bytes())
    original = (packet / exchange.PACKET_FILE).read_bytes()
    assert evidence.canonical(value['packet']) == original
    assert value['packet_bytes_sha256'] == collector.sha(original) == custody['packet_bytes_sha256']
    assert value['return_json_schema']['properties']['packet_bytes_sha256']['enum'] == [custody['packet_bytes_sha256']]
    assert review.validate_return(original, response(original))['packet_bytes_sha256'] == value['packet_bytes_sha256']
    assert str(tmp_path).encode() not in target.read_bytes()
    assert custody[review.PIN].encode() not in target.read_bytes()
    assert not result['external_distribution_authorized'] and not result['execution_authorized']
    assert set(p.name for p in packet.iterdir()) == set(exchange.FILES)
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        exchange.verify_handoff(*args, target, result['handoff_bytes_sha256'], confirmed=True)


@pytest.mark.parametrize('which', ['packet', 'custody', 'context_page'])
def test_handoff_refuses_tampered_original_sources(retained_packet, which):
    from evals import task_context_pilot_delivery_advisory_review_handoff as handoff
    params, packet, custody = retained_packet
    target = {'packet': packet / exchange.PACKET_FILE, 'custody': packet / exchange.CUSTODY_FILE,
              'context_page': params[1] / 'page-001.json'}[which]
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        exchange.preview_handoff(*params, packet, custody[review.PIN], handoff.MAX_HANDOFF, confirmed=True)


def test_handoff_refuses_output_alias_and_wrong_pin(retained_packet, tmp_path):
    from evals import task_context_pilot_delivery_advisory_review_handoff as handoff
    params, packet, custody = retained_packet
    args = (*params, packet, custody[review.PIN], handoff.MAX_HANDOFF)
    result = exchange.preview_handoff(*args, confirmed=True)
    for path in (packet, packet / 'new.json', params[1] / 'new.json'):
        with pytest.raises(ValueError):
            exchange.export_handoff(*args, path, result['handoff_bytes_sha256'], confirmed=True)
    target = tmp_path / 'wrong-handoff.json'
    with pytest.raises(ValueError):
        exchange.export_handoff(*args, target, '0' * 64, confirmed=True)
    assert not target.exists()
    with pytest.raises(ValueError):
        exchange.preview_handoff(*args)
    for name in ('preview-handoff', 'export-handoff', 'verify-handoff'):
        with pytest.raises(SystemExit) as exc:
            exchange._parser().parse_args([name, '--help'])
        assert exc.value.code == 0
