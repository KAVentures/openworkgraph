"""Offline workbench CSP, exact data embedding and retained package verification."""
from base64 import b64encode
from copy import deepcopy
from hashlib import sha256
from html.parser import HTMLParser
import json

import pytest

from evals import advisory_investigation as cli
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence as evidence
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_client as client
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_client_workbench as workbench
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_client_workbench_operator as op
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator import (
    history, followup_input, reseal)
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_exchange_operator import assigned
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_operator import two_rounds
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_queue_operator import material
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_operator import capsule
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_operator import save


class Inspect(HTMLParser):
    def __init__(self, raw):
        super().__init__(convert_charrefs=False)
        self.scripts = []
        self.styles = []
        self.tags = []
        self.policy = None
        self.active = None
        self.feed(raw.decode('utf-8'))

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))
        attrs = dict(attrs)
        if tag == 'script':
            self.scripts.append({'attrs': attrs, 'text': ''})
            self.active = self.scripts[-1]
        elif tag == 'style':
            self.styles.append({'attrs': attrs, 'text': ''})
            self.active = self.styles[-1]
        elif tag == 'meta' and attrs.get('http-equiv') == 'Content-Security-Policy':
            self.policy = attrs['content']

    def handle_data(self, data):
        if self.active is not None:
            self.active['text'] += data

    def handle_endtag(self, tag):
        if tag in ('script', 'style'):
            self.active = None


def sha64(value):
    return b64encode(sha256(value.encode('utf-8')).digest()).decode('ascii')


def test_fixed_offline_assets_and_exact_private_capsule(capsule):
    _, _, _, _, packet, mapping = capsule
    pin = packet[evidence.PIN]
    files, result = workbench.project(packet, pin, client.MAX_BYTES)
    raw = files[workbench.HTML]
    page = Inspect(raw)
    assert len(page.scripts) == 2 and len(page.styles) == 1
    assert page.scripts[0]['attrs'] == {'type': 'application/json', 'id': 'workbench-data'}
    assert page.scripts[1]['attrs'] == {}
    data = json.loads(page.scripts[0]['text'])
    assert data['packet'] == packet
    assert data['packet_pin'] == pin
    handoff, receipt = client.project(packet, pin, client.MAX_BYTES)
    assert data['prompt'].encode('ascii') == handoff[client.PROMPT]
    assert data['template'].encode('ascii') == handoff[client.TEMPLATE]
    assert result['handoff_sha256'] == receipt[client.PIN]
    assert "script-src 'sha256-" + sha64(page.scripts[1]['text']) + "'" in page.policy
    assert "style-src 'sha256-" + sha64(page.styles[0]['text']) + "'" in page.policy
    for directive in ("default-src 'none'", "connect-src 'none'", "form-action 'none'", "object-src 'none'",
                      "frame-src 'none'", "worker-src 'none'"):
        assert directive in page.policy
    assert not any('src' in attrs or 'href' in attrs for _, attrs in page.tags)
    assert not any(key.startswith('on') for _, attrs in page.tags for key in attrs)
    assert all(row['original_item_id'].encode() not in raw for row in mapping)
    assert b'Private note for round' not in raw and b'round-owner' not in raw
    assert result['html_bytes_sha256'] == sha256(raw).hexdigest()
    assert result['html_byte_count'] == len(raw)
    assert not result['network_requested']
    assert not result['browser_preview_authoritative']
    assert not result['provider_invoked']
    assert not result['external_distribution_authorized']
    assert workbench.project(packet, pin, client.MAX_BYTES) == (files, result)


def test_untrusted_markup_stays_data_even_in_exact_subject_mode(capsule):
    _, _, _, _, packet, _ = capsule
    packet = deepcopy(packet)
    packet['mode'] = 'exact_subject'
    injected = '</script><img src=x onerror=alert(1)><script>window.injected=true</script>'
    for row in packet['items']:
        observation = row['observations'][0]
        observation['value']['exact_subject'] = {'code': injected}
        observation['value']['exact_original_detail'] = {'detail': 'A & B'}
        observation['evidence_ref'] = evidence._observation(
            row['item_ref'], observation['kind'], observation['ordinal'], observation['value'])['evidence_ref']
    reseal(packet, evidence.PIN)
    files, _ = workbench.project(packet, packet[evidence.PIN], client.MAX_BYTES)
    raw = files[workbench.HTML]
    page = Inspect(raw)
    assert len(page.scripts) == 2
    assert not any(tag == 'img' for tag, _ in page.tags)
    assert injected.encode() not in raw
    assert json.loads(page.scripts[0]['text'])['packet'] == packet


def test_workbench_package_export_verify_and_dispatch(capsule, tmp_path, capsys):
    _, _, _, _, packet, _ = capsule
    pin = packet[evidence.PIN]
    path, _ = save(tmp_path / 'packet.json', packet)
    receipt = op.preview(path, pin, client.MAX_BYTES, confirmed=True)
    root = tmp_path / 'workbench'
    expected = receipt[workbench.PIN]
    assert op.retain(path, pin, client.MAX_BYTES, root, expected, confirmed=True) == receipt
    assert op.retain(path, pin, client.MAX_BYTES, root, expected, verify=True, confirmed=True) == receipt
    assert set(p.name for p in root.iterdir()) == set(op.LIMITS)
    assert str(tmp_path).encode() not in (root / workbench.HTML).read_bytes()
    assert cli.main(['customer-pilot-followup-rounds-evidence-client-workbench', 'preview',
                     '--packet', str(path), '--packet-sha256', pin, '--max-handoff-bytes',
                     str(client.MAX_BYTES), '--confirm-local']) == 0
    assert capsys.readouterr().out.strip() == expected
    (root / workbench.HTML).write_bytes(b'tampered')
    with pytest.raises(ValueError):
        op.retain(path, pin, client.MAX_BYTES, root, expected, verify=True, confirmed=True)
    with pytest.raises(ValueError):
        op.preview(path, pin, client.MAX_BYTES, confirmed=False)
    with pytest.raises(ValueError):
        op.retain(path, pin, client.MAX_BYTES, path, expected, confirmed=True)
