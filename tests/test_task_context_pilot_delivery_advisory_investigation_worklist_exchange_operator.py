"""Round-trip a minimized manual AI exchange over retained current investigation scope."""
from hashlib import sha256
import json

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_operator as shared
from evals import task_context_pilot_delivery_advisory_investigation_lineage_scope_operator as scoped
from evals import task_context_pilot_delivery_advisory_investigation_worklist_exchange as exchange
from evals import task_context_pilot_delivery_advisory_investigation_worklist_exchange_operator as operator
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_operator import retained_chain
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_progress_operator import retained_progress
from test_task_context_pilot_delivery_advisory_investigation_lineage_query_operator import query_source
from test_task_context_pilot_delivery_advisory_investigation_lineage_scope_operator import scope_source
from test_task_context_pilot_delivery_advisory_investigation_lineage_revision_session_operator import evidence_intent, complete


@pytest.fixture
def prepared(scope_source, tmp_path):
    source, _, artifact = scope_source
    args = (*source, ['b'], '1' * 32, exchange.MAX_PACKET)
    result = operator.preview(*args, confirmed=True)
    root = tmp_path / 'exchange'
    assert operator.export(*args, root, result[operator.PIN], confirmed=True) == result
    assert operator.verify(*source, root, result[operator.PIN], confirmed=True) == result
    envelope = json.loads((root / operator.ENVELOPE).read_bytes())
    # Pretty JSON is normal for returned external model responses.
    response = {'format': exchange.RETURN, 'packet_bytes_sha256': envelope['packet_bytes_sha256'],
                'dispositions': [{'reference': 't001', 'advice': 'inspect_suggested_local_operation',
                                  'priority': 'first', 'rationale': 'Inspect the missing evidence',
                                  'uncertainty': 'Only a categorical observation is available'}]}
    path = tmp_path / 'response.json'
    raw = json.dumps(response, indent=2).encode('utf-8')
    shared._save(path, raw, exchange.MAX_RETURN)
    return (*source, root, result[operator.PIN], path, sha256(raw).hexdigest()), result, artifact


def test_minimized_packet_and_verified_return_round_trip(prepared, tmp_path):
    args, receipt, artifact = prepared
    previous = scoped.inspect(*args[:2], confirmed=True)
    root = args[2]
    assert set(p.name for p in root.iterdir()) == set(operator.FILES)
    envelope = json.loads((root / operator.ENVELOPE).read_bytes())
    custody = json.loads((root / operator.CUSTODY).read_bytes())
    assert envelope['packet']['observations'][0]['retained_artifact_count'] is None
    assert custody['mapping'][0]['task_id'] == 'b'
    assert receipt['private_custody_sha256'] == custody[exchange.CUSTODY_PIN]
    for private in (str(tmp_path), str(artifact), previous['latest_plan_sha256'], args[1]):
        assert private.encode() not in (root / operator.ENVELOPE).read_bytes()
    result = operator.preview_return(*args, confirmed=True)
    assert result['response_bytes_sha256'] == args[-1]
    assert result['scope_sha256'] == args[1]
    assert result['retained_exchange_sha256'] == args[3]
    assert result['dispositions'][0]['original_task']['task_id'] == 'b'
    assert not result['human_review_declared'] and not result['semantic_advice_verified']
    assert not result['execution_authorized']
    target = tmp_path / 'review-report.json'
    assert operator.export_return(*args, target, result[exchange.PIN], confirmed=True) == result
    assert operator.verify_return(*args, target, result[exchange.PIN], confirmed=True) == result
    assert scoped.inspect(*args[:2], confirmed=True) == previous


@pytest.mark.parametrize('which', ['envelope', 'custody', 'receipt', 'response', 'artifact', 'scope'])
def test_tampering_refused(prepared, which):
    args, _, artifact = prepared
    root = args[2]
    path = {'envelope': root / operator.ENVELOPE, 'custody': root / operator.CUSTODY,
            'receipt': root / operator.RECEIPT, 'response': args[4], 'artifact': artifact,
            'scope': args[0]}[which]
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview_return(*args, confirmed=True)


def test_current_scope_change_requires_a_new_exchange(prepared, tmp_path):
    args, _, _ = prepared
    revision, _ = evidence_intent(args[:2], tmp_path, 'new-evidence')
    _, _, observed = complete(revision)
    with pytest.raises(ValueError):
        operator.preview_return(*observed, *args[2:], confirmed=True)
    # The original retained scope is still a valid historical source.
    assert operator.preview_return(*args, confirmed=True)['scope_sha256'] == args[1]


def test_output_alias_and_wrong_pin_refused(prepared, tmp_path):
    args, _, artifact = prepared
    result = operator.preview_return(*args, confirmed=True)
    for target in (args[0], args[2], args[2] / operator.CUSTODY, args[4], artifact):
        with pytest.raises(ValueError):
            operator.export_return(*args, target, result[exchange.PIN], confirmed=True)
    wrong = tmp_path / 'wrong-report.json'
    with pytest.raises(ValueError):
        operator.export_return(*args, wrong, '0' * 64, confirmed=True)
    assert not wrong.exists()


def test_extra_file_refused_and_no_overwrite(prepared):
    args, receipt, _ = prepared
    extra = args[2] / 'unexpected'
    extra.write_text('unexpected')
    with pytest.raises(ValueError):
        operator.verify(*args[:4], confirmed=True)
    with pytest.raises(ValueError):
        operator.export(*args[:2], ['b'], '1' * 32, exchange.MAX_PACKET,
                        args[2], receipt[operator.PIN], confirmed=True)
    assert extra.is_file()


def test_explicit_confirmation_and_cli(prepared):
    args, _, _ = prepared
    with pytest.raises(ValueError):
        operator.preview_return(*args)
    parser = operator._parser()
    for command in ('preview', 'export', 'verify', 'preview-return', 'export-return', 'verify-return',
                    'preview-handoff', 'export-handoff', 'verify-handoff'):
        with pytest.raises(SystemExit) as exc:
            parser.parse_args([command, '--help'])
        assert exc.value.code == 0


def test_portable_handoff_and_original_return_round_trip(prepared, tmp_path):
    from evals import task_context_pilot_delivery_advisory_review_handoff as handoff
    args, receipt, artifact = prepared
    params = (*args[:4], handoff.MAX_HANDOFF)
    result = operator.preview_handoff(*params, confirmed=True)
    target = tmp_path / 'portable-handoff.json'
    assert operator.export_handoff(*params, target, result['handoff_bytes_sha256'], confirmed=True) == result
    assert operator.verify_handoff(*params, target, result['handoff_bytes_sha256'], confirmed=True) == result
    value = json.loads(target.read_bytes())
    original = json.loads((args[2] / operator.ENVELOPE).read_bytes())
    assert value['packet'] == original['packet']
    assert value['packet_bytes_sha256'] == original['packet_bytes_sha256']
    assert value['return_json_schema']['properties']['packet_bytes_sha256']['enum'] == [original['packet_bytes_sha256']]
    assert receipt['private_custody_sha256'].encode() not in target.read_bytes()
    assert str(artifact).encode() not in target.read_bytes()
    assert operator.preview_return(*args, confirmed=True)['packet_bytes_sha256'] == value['packet_bytes_sha256']
    for path in (args[0], args[2], args[2] / 'new.json', artifact):
        with pytest.raises(ValueError):
            operator.export_handoff(*params, path, result['handoff_bytes_sha256'], confirmed=True)
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.verify_handoff(*params, target, result['handoff_bytes_sha256'], confirmed=True)
