"""Round-trip multiple exact returns and reproduce one shared exchange per pass."""
from hashlib import sha256
import json
from pathlib import Path

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_operator as shared
from evals import task_context_pilot_delivery_advisory_investigation_worklist_exchange as exchange
from evals import task_context_pilot_delivery_advisory_investigation_worklist_exchange_operator as retained
from evals import task_context_pilot_delivery_advisory_investigation_worklist_comparison_operator as operator
from evals import task_context_pilot_delivery_advisory_review_comparison as compare
from test_task_context_pilot_delivery_advisory_investigation_worklist_exchange_operator import prepared, selected_context
from test_task_context_pilot_delivery_advisory_investigation_lineage_scope_operator import scope_source
from test_task_context_pilot_delivery_advisory_investigation_lineage_query_operator import query_source
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_progress_operator import retained_progress
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_operator import retained_chain, save


def make_response(source, tmp_path, label, value):
    path = tmp_path / (label + '-response.json')
    raw = json.dumps(value, indent=2).encode('utf-8')
    shared._save(path, raw, exchange.MAX_RETURN)
    pin = sha256(raw).hexdigest()
    args = (*source, path, pin)
    result = retained.preview_return(*args, confirmed=True)
    report = tmp_path / (label + '-report.json')
    retained.export_return(*args, report, result[exchange.PIN], confirmed=True)
    return operator.response_entry(label, path, pin, report, result[exchange.PIN])


def comparison_source(source, original, tmp_path):
    first = make_response(source, tmp_path, 'model-a', original)
    second = json.loads(json.dumps(original))
    second['dispositions'][0]['advice'] = 'request_more_context'
    second['dispositions'][0]['priority'] = 'later'
    second['dispositions'][0]['rationale'] = 'Private second opinion'
    other = make_response(source, tmp_path, 'model-b', second)
    duplicate = make_response(source, tmp_path, 'model-c', original)
    value = operator.index(*source, [first, other, duplicate])
    path, pin = save(tmp_path / 'comparison-index.json', value)
    return (path, pin), value


@pytest.fixture
def material(prepared, tmp_path):
    args, _, artifact = prepared
    source = args[:4]
    original = json.loads(args[4].read_bytes())
    indexed, value = comparison_source(source, original, tmp_path)
    return indexed, value, artifact


def test_reproduced_shared_exchange_and_categorical_disagreement(material, tmp_path, monkeypatch):
    args, value, artifact = material
    calls = []
    original = retained._retained

    def counted(*params, **kwargs):
        calls.append(params)
        return original(*params, **kwargs)

    monkeypatch.setattr(retained, '_retained', counted)
    result = operator.preview(*args, confirmed=True)
    assert len(calls) == 2  # one exact shared exchange per complete pass
    assert result['source_count'] == 3
    assert result['distinct_response_byte_identity_count'] == 2
    assert result['categorical_advice_disagreement_task_count'] == 1
    assert result['categorical_priority_disagreement_task_count'] == 1
    assert result['tasks'][0]['original_task']['task_id'] == 'b'
    assert not result['provider_identity_verified']
    assert not result['agreement_establishes_correctness']
    assert not result['execution_authorized']
    assert str(artifact).encode() not in compare.canonical(result)
    assert b'Private second opinion' not in compare.canonical(result)
    target = tmp_path / 'comparison.json'
    assert operator.export(*args, target, result[compare.PIN], confirmed=True) == result
    assert operator.verify(*args, target, result[compare.PIN], confirmed=True) == result


@pytest.mark.parametrize('which', ['raw_response', 'return_report', 'index', 'scope', 'artifact', 'exchange'])
def test_tampering_refused(material, which):
    args, value, artifact = material
    source = value['responses'][0]
    target = {'raw_response': Path(source['response']['path']),
              'return_report': Path(source['return_report']['path']), 'index': args[0],
              'scope': Path(value['scope']['path']), 'artifact': artifact,
              'exchange': Path(value['exchange']['path']) / retained.CUSTODY}[which]
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview(*args, confirmed=True)


def test_refuse_output_alias_and_unconfirmed_comparison(material, tmp_path):
    args, value, artifact = material
    result = operator.preview(*args, confirmed=True)
    for target in (args[0], artifact, Path(value['scope']['path']), Path(value['exchange']['path']),
                   Path(value['responses'][0]['response']['path']),
                   Path(value['responses'][0]['return_report']['path'])):
        with pytest.raises(ValueError):
            operator.export(*args, target, result[compare.PIN], confirmed=True)
    target = tmp_path / 'wrong-comparison.json'
    with pytest.raises(ValueError):
        operator.export(*args, target, '0' * 64, confirmed=True)
    assert not target.exists()
    with pytest.raises(ValueError):
        operator.preview(*args)


def test_context_packet_uses_exact_same_return_validator(selected_context, tmp_path):
    args, root, receipt, _ = selected_context
    source = (*args[:2], root, receipt[retained.PIN])
    original = {'format': exchange.RETURN, 'packet_bytes_sha256': receipt['packet_bytes_sha256'],
                'dispositions': [{'reference': 't001', 'advice': 'inspect_suggested_local_operation',
                                  'priority': 'first', 'rationale': 'Inspect selected context',
                                  'uncertainty': 'Only selected contract fields are known'}]}
    indexed, _ = comparison_source(source, original, tmp_path)
    result = operator.preview(*indexed, confirmed=True)
    assert result['packet_bytes_sha256'] == receipt['packet_bytes_sha256']
    assert result['source_count'] == 3
    assert result['categorical_advice_disagreement_task_count'] == 1


def test_cli_operations():
    parser = operator._parser()
    for command in ('preview', 'export', 'verify'):
        with pytest.raises(SystemExit) as exc:
            parser.parse_args([command, '--help'])
        assert exc.value.code == 0
