"""Round-trip explicit plan authoring into the ordinary retained scope extension."""
from copy import deepcopy
from pathlib import Path
import json

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_lineage_plan_author as author
from evals import task_context_pilot_delivery_advisory_investigation_lineage_plan_author_operator as operator
from evals import task_context_pilot_delivery_advisory_investigation_lineage_scope_extension_operator as extend
from evals import task_context_pilot_delivery_advisory_investigation_lineage_scope_operator as scoped
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_operator import retained_chain, save
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_progress_operator import retained_progress
from test_task_context_pilot_delivery_advisory_investigation_lineage_query_operator import query_source
from test_task_context_pilot_delivery_advisory_investigation_lineage_scope_operator import scope_source
from test_task_context_pilot_delivery_advisory_investigation_release_plan import task


def make_intent(source):
    base = operator.preview_base(*source, confirmed=True)
    prior = base['task_preconditions'][0]
    assert prior['task_id'] == 'b'
    changed = deepcopy(prior['contract'])
    changed['title'] = 'Inspect revised evidence coverage'
    return {'format': author.FORMAT, 'scope_sha256': source[-1],
            'previous_plan_sha256': base['previous_plan_sha256'],
            'previous_specification_sha256': base['previous_specification_sha256'],
            'reviewer_label': 'reviewer', 'declared_amendment_date': '2027-01-09',
            'policy': author.POLICIES[1], 'private_overall_reason': 'Explicit plan amendment',
            'task_edits': [
                {'operation': 'replace', 'task_id': 'b', 'previous_task_sha256': prior['previous_task_sha256'],
                 'task': changed, 'private_reason': 'Explicit contract change'},
                {'operation': 'add', 'task_id': 'c', 'previous_task_sha256': None,
                 'task': task(name='c', depends_on=['b']), 'private_reason': 'Explicit dependent task'}]}


@pytest.fixture
def prepared(scope_source, tmp_path):
    source, _, artifact = scope_source
    value = make_intent(source)
    path, pin = save(tmp_path / 'plan-intent.json', value)
    return (*source, path, pin, tmp_path / 'authored-plan'), value, artifact


def retain(args):
    result = operator.preview(*args, confirmed=True)
    assert not args[-1].exists()
    assert operator.export(*args, result[operator.PIN], confirmed=True) == result
    assert operator.verify(*args, result[operator.PIN], confirmed=True) == result
    return result


def test_authored_ordinary_files_are_directly_usable_by_scope_extension(prepared, tmp_path):
    args, value, artifact = prepared
    previous = scoped.inspect(*args[:2], confirmed=True)
    result = retain(args)
    assert result['full_plan_semantics_verified'] and not result['amendment_applied']
    assert result['current_task_count'] == 2
    assert not result['execution_authorized']
    assert not result['previous_acceptance_carried_forward']
    assert set(path.name for path in args[-1].iterdir()) == set(operator.FILES)
    assert scoped.inspect(*args[:2], confirmed=True) == previous
    plan, amendment = operator.extension_sources(args[-1], result)
    target = tmp_path / 'new-version'
    inputs = (*args[:2], plan, amendment, target)
    preview = extend.preview(*inputs, confirmed=True)
    extended = extend.export(*inputs, preview[extend.PIN], confirmed=True)
    assert extend.verify(*inputs, extended[extend.PIN], confirmed=True) == extended
    summary = scoped.inspect(target / extend.SCOPE, extended['updated_scope_sha256'], confirmed=True)
    assert summary['latest_plan_sha256'] == result['current_plan_sha256']
    assert summary['version_count'] == previous['version_count'] + 1
    assert summary['latest_evidence_sha256'] is summary['latest_acceptance_sha256'] is None
    assert artifact.is_file()
    assert scoped.inspect(*args[:2], confirmed=True) == previous


@pytest.mark.parametrize('which', ['ineligible_proposal', 'invalid_criterion', 'bad_dependency', 'old_date',
                                   'stale_task', 'wrong_scope', 'missing_reason'])
def test_invalid_plan_intent_refused_before_any_output(prepared, tmp_path, which):
    args, value, _ = prepared
    edit = value['task_edits'][0]
    if which == 'ineligible_proposal':
        edit['task']['proposal_numbers'] = [1]
    elif which == 'invalid_criterion':
        edit['task']['criteria'][0]['threshold'] = -1
    elif which == 'bad_dependency':
        edit['task']['depends_on'] = ['c']
    elif which == 'old_date':
        value['declared_amendment_date'] = '2027-01-01'
    elif which == 'stale_task':
        edit['previous_task_sha256'] = '0' * 64
    elif which == 'wrong_scope':
        value['scope_sha256'] = '0' * 64
    else:
        edit['private_reason'] = ''
    path, pin = save(tmp_path / 'wrong-intent.json', value)
    with pytest.raises(ValueError):
        operator.preview(*args[:2], path, pin, args[-1], confirmed=True)
    assert not args[-1].exists()


@pytest.mark.parametrize('name', operator.FILES)
def test_retained_authored_files_require_exact_bytes(prepared, name):
    args, _, _ = prepared
    result = retain(args)
    target = args[-1] / name
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.verify(*args, result[operator.PIN], confirmed=True)


def test_refuse_wrong_preview_output_alias_and_existing_directory(prepared):
    args, _, artifact = prepared
    with pytest.raises(ValueError):
        operator.export(*args, '0' * 64, confirmed=True)
    assert not args[-1].exists()
    for path in (args[0], args[2], artifact, args[-1].parent):
        with pytest.raises(ValueError):
            operator.preview(*args[:-1], path, confirmed=True)
    result = retain(args)
    with pytest.raises(ValueError):
        operator.export(*args, result[operator.PIN], confirmed=True)
    assert (args[-1] / operator.RECEIPT).is_file()


def test_explicit_confirmation_and_parser(prepared):
    args, _, _ = prepared
    with pytest.raises(ValueError):
        operator.preview(*args)
    parser = operator._parser()
    for command in ('preview-base', 'preview', 'export', 'verify'):
        with pytest.raises(SystemExit) as exc:
            parser.parse_args([command, '--help'])
        assert exc.value.code == 0
