"""Round-trip a retained ledger across revision and plan-extension boundaries."""
import json
from pathlib import Path

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_lineage_ledger as ledger
from evals import task_context_pilot_delivery_advisory_investigation_lineage_ledger_operator as operator
from evals import task_context_pilot_delivery_advisory_investigation_lineage_revision_session as session
from evals import task_context_pilot_delivery_advisory_investigation_lineage_scope_extension_operator as extend
from evals import task_context_pilot_delivery_advisory_investigation_lineage_scope_operator as scoped
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_operator import retained_chain, save
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_progress_operator import retained_progress
from test_task_context_pilot_delivery_advisory_investigation_lineage_query_operator import query_source
from test_task_context_pilot_delivery_advisory_investigation_lineage_scope_operator import scope_source
from test_task_context_pilot_delivery_advisory_investigation_lineage_revision_session_operator import (
    acceptance_intent, complete, evidence_intent,
)
from test_task_context_pilot_delivery_advisory_investigation_lineage_scope_extension_operator import prepare_extension
from test_task_context_pilot_delivery_advisory_investigation_release_plan import task


def revision_row(args, frozen, result):
    return operator.revision_entry(frozen['kind'], args[2], args[3], args[-1],
                                   frozen[session.PREFLIGHT_PIN], result[session.PIN])


@pytest.fixture
def retained_ledger(scope_source, tmp_path):
    source, _, _ = scope_source
    args, artifact = evidence_intent(source, tmp_path, 'ledger-evidence')
    frozen, result, observed = complete(args)
    first = revision_row(args, frozen, result)
    review = acceptance_intent(observed, tmp_path, 'ledger-review')
    frozen, result, accepted = complete(review)
    second = revision_row(review, frozen, result)
    extension = prepare_extension(accepted, tmp_path, 'ledger-next',
                                  [task(name='b'), task(name='c', depends_on=['b'])])
    preview = extend.preview(*extension, confirmed=True)
    result = extend.export(*extension, preview[extend.PIN], confirmed=True)
    third = operator.extension_entry(extension[2], extension[3], extension[-1], result[extend.PIN])
    index = operator.index(*source, [first, second, third])
    index_path, pin = save(tmp_path / 'ledger-index.json', index)
    return (index_path, pin), index, source, artifact


def test_exact_retained_chain_round_trip(retained_ledger, tmp_path):
    args, index, source, _ = retained_ledger
    result = operator.preview(*args, confirmed=True)
    assert result['transition_count'] == 3
    assert result['transition_kind_counts'] == dict.fromkeys(ledger.KINDS, 1)
    assert result['local_acceptance_gain_occurrences'] == 1
    assert result['local_acceptance_loss_occurrences'] == 0
    assert result['earlier_version_acceptance_occurrences_at_extension'] == 1
    assert result['initial']['scope_sha256'] == source[-1]
    assert result['current']['planned_task_count'] == 2
    assert result['current']['local_acceptance_count'] == 0
    assert result['current']['version_count'] == result['initial']['version_count'] + 1
    assert not result['historical_completeness_verified']
    assert not result['execution_authorized']
    path = tmp_path / 'ledger.json'
    assert operator.export(*args, path, result[ledger.PIN], confirmed=True) == result
    assert operator.verify(*args, path, result[ledger.PIN], confirmed=True) == result
    assert str(tmp_path).encode() not in path.read_bytes()
    final_root = Path(index['transitions'][-1]['root'])
    summary = scoped.inspect(final_root / extend.SCOPE, result['current']['scope_sha256'], confirmed=True)
    assert summary['lineage_progress_sha256'] == result['current']['progress_sha256']


def test_baseline_without_transitions(scope_source, tmp_path):
    source, _, _ = scope_source
    value = operator.index(*source, [])
    path, pin = save(tmp_path / 'empty-index.json', value)
    result = operator.preview(path, pin, confirmed=True)
    assert result['transition_count'] == 0
    assert result['current'] == result['initial']


@pytest.mark.parametrize('which', ['original_artifact', 'session_receipt', 'new_plan', 'extension_receipt'])
def test_tampered_custody_refused(retained_ledger, which):
    args, index, _, artifact = retained_ledger
    first, _, third = index['transitions']
    path = {'original_artifact': artifact, 'session_receipt': Path(first['root']) / session.RECEIPT_FILE,
            'new_plan': Path(third['plan']['report']),
            'extension_receipt': Path(third['root']) / extend.RECEIPT}[which]
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview(*args, confirmed=True)


@pytest.mark.parametrize('which', ['reordered', 'duplicate', 'missing', 'wrong_kind', 'wrong_digest'])
def test_explicit_transition_order_and_pins_required(retained_ledger, tmp_path, which):
    _, index, _, _ = retained_ledger
    rows = index['transitions']
    if which == 'reordered':
        rows[0], rows[1] = rows[1], rows[0]
    elif which == 'duplicate':
        rows.append(dict(rows[0]))
    elif which == 'missing':
        rows.pop(0)
    elif which == 'wrong_kind':
        rows[0]['kind'] = 'acceptance_revision'
    else:
        rows[0]['receipt_sha256'] = '0' * 64
    path, pin = save(tmp_path / 'wrong-index.json', index)
    with pytest.raises(ValueError):
        operator.preview(path, pin, confirmed=True)


def test_refuse_output_alias_and_unconfirmed_request(retained_ledger, tmp_path):
    args, index, source, _ = retained_ledger
    result = operator.preview(*args, confirmed=True)
    for target in (args[0], source[0], Path(index['transitions'][0]['root']),
                   Path(index['transitions'][0]['root']) / session.SCOPE_FILE):
        with pytest.raises(ValueError):
            operator.export(*args, target, result[ledger.PIN], confirmed=True)
    path = tmp_path / 'wrong-output.json'
    with pytest.raises(ValueError):
        operator.export(*args, path, '0' * 64, confirmed=True)
    assert not path.exists()
    with pytest.raises(ValueError):
        operator.preview(*args)


def test_cli_help_and_confirmation():
    parser = operator._parser()
    for command in ('preview', 'export', 'verify'):
        with pytest.raises(SystemExit) as exc:
            parser.parse_args([command, '--help'])
        assert exc.value.code == 0
