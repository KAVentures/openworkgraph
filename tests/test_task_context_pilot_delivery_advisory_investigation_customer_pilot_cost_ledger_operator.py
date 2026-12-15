"""Local exact-byte cost ledger reproduction and source path protections."""
from hashlib import sha256

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_cost_ledger_operator as operator
from evals import task_context_pilot_delivery_advisory_customer_pilot_cost_ledger as ledger
from test_task_context_pilot_delivery_advisory_customer_pilot_cost_ledger import inputs, p
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_operator import save


@pytest.fixture
def retained(tmp_path):
    spec, spec_pin, observed, observed_pin, value = inputs()
    artifact = tmp_path / 'invoice-source.txt'
    raw = b'Declared source-line bytes, not authenticated billing'
    artifact.write_bytes(raw)
    artifact.chmod(0o600)
    pin = sha256(raw).hexdigest()
    value['pools'] = [ledger.pool('pool-a', 'provider_billed', pin, 'line-a', 'declared_invoice_line', 50, [
        ledger.allocation('c0001', 10, 'allocated_declared')])]
    value['coverage'][0]['components'][0] = ledger.coverage('provider_billed', 'complete_declared', pin)
    sources = (*save(tmp_path / 'spec.json', spec), *save(tmp_path / 'observed.json', observed),
               *save(tmp_path / 'ledger.json', value))
    index = operator.template('evidence-index', *sources[:2], None, *sources[4:6], confirmed=True)['template']
    index['artifacts'][0]['path'] = str(artifact)
    return (*sources, *save(tmp_path / 'index.json', index)), artifact


def test_exact_private_source_round_trip(retained, tmp_path):
    args, artifact = retained
    result = operator.preview(*args, confirmed=True)
    assert result['ledger']['pool_summary']['known_unallocated_microunits'] == 40
    assert result['evidence_custody']['verified_byte_source_count'] == 1
    assert not result['invoice_authenticity_verified']
    assert not result['billing_system_queried']
    assert str(artifact).encode() not in operator.canonical(result)
    target = tmp_path / 'report.json'
    assert operator.export(*args, target=target, expected=result[operator.PIN], confirmed=True) == result
    assert operator.verify(*args, target=target, expected=result[operator.PIN], confirmed=True) == result


@pytest.mark.parametrize('which', ['spec', 'observations', 'ledger', 'index', 'artifact'])
def test_tampering_refused(retained, which):
    args, artifact = retained
    path = {'spec': args[0], 'observations': args[2], 'ledger': args[4], 'index': args[6],
            'artifact': artifact}[which]
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview(*args, confirmed=True)


def test_output_alias_and_confirmation_refused(retained, tmp_path):
    args, artifact = retained
    result = operator.preview(*args, confirmed=True)
    for path in (*args[::2], artifact):
        with pytest.raises(ValueError):
            operator.export(*args, target=path, expected=result[operator.PIN], confirmed=True)
    with pytest.raises(ValueError):
        operator.preview(*args)
    assert operator.preview(*args[:6], confirmed=True)['evidence_custody'] is None


def test_ledger_template_keeps_unreviewed_components(retained, tmp_path):
    args, _ = retained
    result = operator.template('ledger', *args[:2], 'new-ledger', confirmed=True)
    assert all(item['state'] == 'unreviewed' for row in result['template']['coverage'] for item in row['components'])
    target = tmp_path / 'template.json'
    assert operator.export_template('ledger', *args[:2], 'new-ledger', target=target,
                                    expected=result['template_bytes_sha256'], confirmed=True) == result['template_bytes_sha256']
    with pytest.raises(ValueError):
        operator.export_template('ledger', *args[:2], 'new-ledger', target=args[0],
                                 expected=result['template_bytes_sha256'], confirmed=True)
