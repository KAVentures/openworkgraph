"""Round-trip acceptance revisions and predecessor withdrawal using real projections."""
import json

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_operator as shared
from evals import task_context_pilot_delivery_advisory_investigation_acceptance as acceptance
from evals import task_context_pilot_delivery_advisory_investigation_acceptance_patch as patch
from evals import task_context_pilot_delivery_advisory_investigation_acceptance_patch_operator as operator
from test_task_context_pilot_delivery_advisory_investigation_evidence_patch_operator import (
    plan_source, initial_revision, previous_revision, make_revision, retain_revision, evidence_source,
)
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_operator import retained_chain, save


@pytest.fixture
def retained_evidence(previous_revision, tmp_path):
    plan, previous, first, artifact = previous_revision
    args, _ = make_revision(plan, previous, 'b', 0, tmp_path, 'second')
    target = tmp_path / 'fully-evidenced'
    result = retain_revision(args, target)
    return evidence_source(plan, target, result)


def make_patch(source, previous, path, updates):
    base = operator.preview_base(source, previous, confirmed=True)
    declaration = base['declaration']
    edits = [patch.edit(row, **updates[row['task_id']])
             for row in declaration['tasks'] if row['task_id'] in updates]
    value = patch.patch(base['investigation_plan_sha256'], base['investigation_evidence_sha256'],
                        declaration, base['previous_declaration_sha256'], edits, '2027-01-08')
    dec, pin = save(path, value)
    return source, previous, dec, pin


@pytest.fixture
def initial_acceptance(retained_evidence, tmp_path):
    updates = {name: {'state': 'accept_declared_evidence', 'review_date': '2027-01-07',
                      'note': 'Inspect exact retained evidence', 'reason': 'Explicit local review'}
               for name in ('a', 'b')}
    return make_patch(retained_evidence, None, tmp_path / 'review-patch.json', updates)


def retain(args, target):
    result = operator.preview(*args, confirmed=True)
    assert operator.export(*args, target, result[operator.PIN], confirmed=True) == result
    assert operator.verify(*args, target, result[operator.PIN], confirmed=True) == result
    return result


def review_source(source, target, result):
    return ((*source, target / operator.DECLARATION, result['current_declaration_bytes_sha256']),
            target / operator.REPORT, result['current_acceptance_sha256'])


def test_initial_review_revision_is_ordinary_acceptance(initial_acceptance, tmp_path):
    args = initial_acceptance
    target = tmp_path / 'review'
    result = retain(args, target)
    assert result['previous_retained_acceptance_sha256'] is None
    assert result['local_acceptance_newly_declared_count'] == 2
    assert result['local_acceptance_lost_count'] == 0
    assert result['dependency_acceptance_recomputed']
    assert not result['execution_authorized']
    assert not result['reviewer_identity_verified']
    source = review_source(args[0], target, result)
    actual = shared.verify('acceptance', source[0], source[1], source[2], confirmed=True)
    assert actual['all_tasks_have_local_acceptance_declared']
    assert set(p.name for p in target.iterdir()) == set(operator.FILES)
    assert b'Explicit local review' not in (target / operator.IMPACT_REPORT).read_bytes()


@pytest.fixture
def earlier_review(initial_acceptance, tmp_path):
    target = tmp_path / 'earlier-review'
    result = retain(initial_acceptance, target)
    return initial_acceptance[0], review_source(initial_acceptance[0], target, result), target


def test_withdrawal_preserves_untouched_review_and_old_bytes(earlier_review, tmp_path):
    source, previous, first = earlier_review
    args = make_patch(source, previous, tmp_path / 'withdraw.json',
                      {'a': {'state': 'pending', 'reason': 'Explicit withdrawal'}})
    target = tmp_path / 'withdrawal'
    result = retain(args, target)
    assert result['previous_retained_acceptance_sha256'] == previous[-1]
    assert result['local_acceptance_lost_count'] == 1
    old = json.loads((first / operator.DECLARATION).read_bytes())
    new = json.loads((target / operator.DECLARATION).read_bytes())
    assert old['tasks'][1] == new['tasks'][1]
    assert new['tasks'][0]['state'] == 'pending'
    assert old['tasks'][0]['state'] == 'accept_declared_evidence'
    assert (first / operator.REPORT).is_file()
    assert result['current_acceptance_sha256'] != previous[-1]


@pytest.mark.parametrize('which', ['patch', 'evidence', 'prior_review'])
def test_tampered_custody_refused(earlier_review, tmp_path, which):
    source, previous, first = earlier_review
    args = make_patch(source, previous, tmp_path / 'withdraw.json',
                      {'a': {'state': 'pending', 'reason': 'Explicit withdrawal'}})
    path = {'patch': args[2], 'evidence': source[1], 'prior_review': previous[1]}[which]
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview(*args, confirmed=True)


def test_review_revision_rejects_output_alias_and_wrong_pin(initial_acceptance, tmp_path):
    args = initial_acceptance
    result = operator.preview(*args, confirmed=True)
    for target in (args[0][1], args[2]):
        with pytest.raises(ValueError):
            operator.export(*args, target, result[operator.PIN], confirmed=True)
    target = tmp_path / 'wrong'
    with pytest.raises(ValueError):
        operator.export(*args, target, '0' * 64, confirmed=True)
    assert not target.exists()


def test_retained_bundle_rejects_unexpected_or_changed_files(initial_acceptance, tmp_path):
    args = initial_acceptance
    target = tmp_path / 'review'
    result = retain(args, target)
    (target / 'unexpected').write_text('unexpected')
    with pytest.raises(ValueError):
        operator.verify(*args, target, result[operator.PIN], confirmed=True)
    (target / 'unexpected').unlink()
    report = target / operator.IMPACT_REPORT
    report.write_bytes(report.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.verify(*args, target, result[operator.PIN], confirmed=True)


def test_cli_source_kinds_and_explicit_confirmation(initial_acceptance):
    with pytest.raises(ValueError):
        operator.preview(*initial_acceptance)
    parser = operator._parser()
    for source in ('mixed', 'release'):
        for operation in ('preview-base', 'preview', 'export', 'verify'):
            with pytest.raises(SystemExit) as exc:
                parser.parse_args([source + '-' + operation, '--help'])
            assert exc.value.code == 0
