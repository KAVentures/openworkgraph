"""Round-trip a new plan amendment through retained lineage and reusable scope."""
import json
from pathlib import Path

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_plan as planning
from evals import task_context_pilot_delivery_advisory_investigation_plan_amendment as amendment
from evals import task_context_pilot_delivery_advisory_investigation_release_decision as decision
from evals import task_context_pilot_delivery_advisory_investigation_plan_lineage_progress as progress
from evals import task_context_pilot_delivery_advisory_investigation_lineage_scope as scope
from evals import task_context_pilot_delivery_advisory_investigation_lineage_scope_operator as scoped
from evals import task_context_pilot_delivery_advisory_investigation_lineage_scope_extension as extension
from evals import task_context_pilot_delivery_advisory_investigation_lineage_scope_extension_operator as operator
from test_task_context_pilot_delivery_advisory_investigation_lineage_scope_operator import scope_source
from test_task_context_pilot_delivery_advisory_investigation_lineage_query_operator import query_source
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_progress_operator import retained_progress
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_operator import retained_chain, save
from test_task_context_pilot_delivery_advisory_investigation_release_plan_source import reviewed
from test_task_context_pilot_delivery_advisory_investigation_release_plan import task
from test_task_context_pilot_delivery_advisory_investigation_lineage_revision_session_operator import evidence_intent, complete


def prepare_extension(source, tmp_path, label, tasks):
    _, manifest = scoped._manifest(*source)
    args, _, _ = scoped.compile_scope(manifest, source[-1])
    human, plans, _, _, _, _ = args
    review = reviewed()
    assert review[decision.PIN] == human[-1]
    prior = json.loads(plans[-1][2].read_bytes())
    spec = planning.specification(review, human[-1])
    spec['tasks'] = tasks
    spec_path, spec_pin = save(tmp_path / (label + '-spec.json'), spec)
    plan = planning.project(review, human[-1], spec, spec_pin)
    plan_path, _ = save(tmp_path / (label + '-plan.json'), plan)
    pair = (review, human[-1], prior, plans[-1][-1], plan, plan[planning.PIN])
    value = amendment.declaration(*pair, 'reviewer', '2027-01-09', 'allow_explicit_task_amendments')
    value['private_overall_reason'] = 'Explicit local amendment of the investigation plan'
    for row in value['task_changes']:
        if row['contract_change'] != 'unchanged_contract':
            row['private_reason'] = 'Explicit local task contract change'
    dec, dpin = save(tmp_path / (label + '-amendment-declaration.json'), value)
    result = amendment.project(*pair, value, dpin)
    report, _ = save(tmp_path / (label + '-amendment.json'), result)
    return (*source, extension.plan_entry(spec_path, spec_pin, plan_path, plan[planning.PIN]),
            extension.amendment_entry(dec, dpin, report, result[amendment.PIN]),
            tmp_path / (label + '-extension'))


@pytest.fixture
def prepared(scope_source, tmp_path):
    source, _, _ = scope_source
    return prepare_extension(source, tmp_path, 'new', [task(name='b'), task(name='c', depends_on=['b'])])


def retain(args):
    preview = operator.preview(*args, confirmed=True)
    assert not args[-1].exists()
    result = operator.export(*args, preview[operator.PIN], confirmed=True)
    assert preview == result
    assert operator.verify(*args, result[operator.PIN], confirmed=True) == result
    return result, (args[-1] / operator.SCOPE, result['updated_scope_sha256'])


def test_one_version_extension_is_ordinary_reusable_scope(prepared):
    args = prepared
    old = scoped.inspect(*args[:2], confirmed=True)
    result, source = retain(args)
    summary = scoped.inspect(*source, confirmed=True)
    assert result['current_version_count'] == old['version_count'] + 1 == summary['version_count']
    assert result['previous_version_count'] == old['version_count']
    assert summary['current_planned_task_count'] == 2
    assert summary['latest_evidence_sha256'] is None
    assert summary['latest_acceptance_sha256'] is None
    assert result['earlier_task_occurrences_preserved'] and result['earlier_proposal_occurrences_preserved']
    assert not result['prior_evidence_carried_forward'] and not result['execution_authorized']
    assert scoped.inspect(*args[:2], confirmed=True) == old
    assert set(p.name for p in args[-1].iterdir()) == set(operator.FILES)
    old_scope = json.loads(args[0].read_bytes())
    before = json.loads(Path(old_scope['progress_report']['path']).read_bytes())
    after = json.loads((args[-1] / operator.PROGRESS).read_bytes())
    assert after['versions'][:-1] == before['versions']
    introduced = next(row for row in after['task_histories'] if row['task_id'] == 'c')
    assert all(row['task_sha256'] is None for row in introduced['occurrences'][:-1])
    assert introduced['occurrences'][-1]['progress_state'] == progress.STATES[1]


def test_extension_of_observed_latest_plan_starts_new_version_without_evidence(scope_source, tmp_path):
    source, _, _ = scope_source
    evidence, _ = evidence_intent(source, tmp_path, 'observed')
    _, observed, observed_scope = complete(evidence)
    args = prepare_extension(observed_scope, tmp_path, 'next', [task(name='b'), task(name='c', depends_on=['b'])])
    result, current = retain(args)
    before = scoped.inspect(*observed_scope, confirmed=True)
    after = scoped.inspect(*current, confirmed=True)
    assert before['latest_evidence_sha256'] == observed['current_evidence_sha256']
    assert after['latest_evidence_sha256'] is None
    assert after['latest_acceptance_sha256'] is None
    assert result['current_version_count'] == before['version_count'] + 1
    worklist = scoped.read_worklist(*current, confirmed=True)
    assert [row['task_id'] for row in worklist['tasks']] == ['b', 'c']
    assert worklist['tasks'][0]['retained_artifact_count'] is None
    assert worklist['tasks'][1]['predecessors_without_current_declared_criteria_met'] == ['b']


@pytest.mark.parametrize('which', ['new_spec', 'new_plan', 'amendment_declaration', 'amendment_report', 'old_scope'])
def test_tampering_refused_before_any_output(prepared, which):
    args = prepared
    path = {'new_spec': Path(args[2]['specification']), 'new_plan': Path(args[2]['report']),
            'amendment_declaration': Path(args[3]['declaration']), 'amendment_report': Path(args[3]['report']),
            'old_scope': args[0]}[which]
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview(*args, confirmed=True)
    assert not args[-1].exists()


def test_refuse_wrong_preflight_and_output_alias(prepared):
    args = prepared
    with pytest.raises(ValueError):
        operator.export(*args, '0' * 64, confirmed=True)
    assert not args[-1].exists()
    for path in (args[0], Path(args[2]['specification']), Path(args[3]['report']), args[-1].parent):
        with pytest.raises(ValueError):
            operator.preview(*args[:-1], path, confirmed=True)


@pytest.mark.parametrize('name', operator.FILES)
def test_retained_bundle_tampering_refused(prepared, name):
    args = prepared
    result, _ = retain(args)
    path = args[-1] / name
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.verify(*args, result[operator.PIN], confirmed=True)


def test_extra_file_and_no_overwrite(prepared):
    args = prepared
    result, _ = retain(args)
    extra = args[-1] / 'unexpected'
    extra.write_text('unexpected')
    with pytest.raises(ValueError):
        operator.verify(*args, result[operator.PIN], confirmed=True)
    with pytest.raises(ValueError):
        operator.export(*args, result[operator.PIN], confirmed=True)
    assert extra.is_file()


def test_cli_operations_require_explicit_confirmation(prepared):
    with pytest.raises(ValueError):
        operator.preview(*prepared)
    parser = operator._parser()
    for name in ('preview', 'export', 'verify'):
        with pytest.raises(SystemExit) as exc:
            parser.parse_args([name, '--help'])
        assert exc.value.code == 0
