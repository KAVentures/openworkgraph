"""Round-trip private human advice review and stale-scope inspection."""
from pathlib import Path
import json

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_worklist_exchange as exchange
from evals import task_context_pilot_delivery_advisory_investigation_worklist_exchange_operator as retained
from evals import task_context_pilot_delivery_advisory_investigation_worklist_advice_review as review
from evals import task_context_pilot_delivery_advisory_investigation_worklist_advice_review_operator as operator
from evals import task_context_pilot_delivery_advisory_investigation_lineage_scope_operator as scoped
from test_task_context_pilot_delivery_advisory_investigation_worklist_exchange_operator import prepared
from test_task_context_pilot_delivery_advisory_investigation_lineage_scope_operator import scope_source
from test_task_context_pilot_delivery_advisory_investigation_lineage_query_operator import query_source
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_progress_operator import retained_progress
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_operator import retained_chain, save
from test_task_context_pilot_delivery_advisory_investigation_lineage_revision_session_operator import evidence_intent, complete


@pytest.fixture
def declared(prepared, tmp_path):
    source, _, artifact = prepared
    returned = retained.preview_return(*source, confirmed=True)
    return_path = tmp_path / 'return-report.json'
    retained.export_return(*source, return_path, returned[exchange.PIN], confirmed=True)
    original = (source, return_path, returned[exchange.PIN])
    template = operator.preview_template(*original, 'reviewer', confirmed=True)
    path = tmp_path / 'review-template.json'
    assert operator.export_template(*original, 'reviewer', path, template['declaration_bytes_sha256'],
                                    confirmed=True) == template['declaration_bytes_sha256']
    value = json.loads(path.read_bytes())
    value['tasks'][0].update(state='inspect_locally', declared_review_date='2027-01-08',
                             private_note='Explicit human triage')
    declaration, pin = save(tmp_path / 'review-declaration.json', value)
    args = (*original, declaration, pin)
    result = operator.preview(*args, confirmed=True)
    report = tmp_path / 'human-review.json'
    assert operator.export(*args, report, result[review.PIN], confirmed=True) == result
    assert operator.verify(*args, report, result[review.PIN], confirmed=True) == result
    return args, report, result, artifact


def test_human_triage_preserves_original_scope_and_no_execution(declared):
    args, report, result, artifact = declared
    summary = scoped.inspect(*args[0][:2], confirmed=True)
    assert result['review_state_counts']['inspect_locally'] == 1
    assert result['all_selected_advice_reviewed']
    assert not result['semantic_advice_verified'] and not result['reviewer_identity_verified']
    assert not result['evidence_or_plan_modified'] and not result['execution_authorized']
    assert b'Explicit human triage' not in report.read_bytes()
    assert summary['latest_evidence_sha256'] is None
    assert summary['latest_acceptance_sha256'] is None
    assert artifact.is_file()


def test_original_and_changed_scope_freshness(declared, tmp_path):
    args, path, result, _ = declared
    original = args[0][:2]
    base = (*args, path, result[review.PIN])
    exact = operator.preview_freshness(*base, *original, confirmed=True)
    assert exact['freshness_counts']['exact_original_scope'] == 1
    assert not exact['tasks'][0]['fresh_human_review_required']
    revision, _ = evidence_intent(original, tmp_path, 'new-evidence-for-review')
    _, _, observed = complete(revision)
    current = operator.preview_freshness(*base, *observed, confirmed=True)
    assert current['freshness_counts']['current_worklist_changed'] == 1
    assert current['tasks'][0]['fresh_human_review_required']
    assert not current['tasks'][0]['prior_review_carried_forward']
    assert not current['chronological_order_verified']
    output = tmp_path / 'freshness.json'
    assert operator.export_freshness(*base, *observed, output, current[review.FRESHNESS_PIN],
                                     confirmed=True) == current
    assert operator.verify_freshness(*base, *observed, output, current[review.FRESHNESS_PIN],
                                     confirmed=True) == current
    assert operator.preview_freshness(*base, *original, confirmed=True) == exact


@pytest.mark.parametrize('which', ['return', 'declaration', 'human_review', 'raw_response', 'artifact'])
def test_tampering_refused(declared, which):
    args, path, result, artifact = declared
    target = {'return': args[1], 'declaration': args[3], 'human_review': path,
              'raw_response': args[0][4], 'artifact': artifact}[which]
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview_freshness(*args, path, result[review.PIN], *args[0][:2], confirmed=True)


def test_refuse_output_alias_and_unconfirmed_comparison(declared, tmp_path):
    args, path, result, artifact = declared
    base = (*args, path, result[review.PIN], *args[0][:2])
    current = operator.preview_freshness(*base, confirmed=True)
    for target in (path, args[1], args[3], args[0][0], args[0][2], artifact):
        with pytest.raises(ValueError):
            operator.export_freshness(*base, target, current[review.FRESHNESS_PIN], confirmed=True)
    target = tmp_path / 'wrong.json'
    with pytest.raises(ValueError):
        operator.export_freshness(*base, target, '0' * 64, confirmed=True)
    assert not target.exists()
    with pytest.raises(ValueError):
        operator.preview_freshness(*base)


def test_explicit_confirmation_and_parser():
    parser = operator._parser()
    for command in ('preview-template', 'export-template', 'preview', 'export', 'verify',
                    'preview-freshness', 'export-freshness', 'verify-freshness'):
        with pytest.raises(SystemExit) as exc:
            parser.parse_args([command, '--help'])
        assert exc.value.code == 0
