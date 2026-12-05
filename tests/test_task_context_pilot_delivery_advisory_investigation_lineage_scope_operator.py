"""Exercise the reusable scope against real retained plans and stage revisions.

Only original upstream human-review reproduction is replaced by the
retained_chain fixture. Actual source-only CLI parsing, private file
verification, plan/evidence/review projections and update operations run.
"""
from pathlib import Path
import json

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_operator as shared
from evals import task_context_pilot_delivery_advisory_investigation_plan_lineage_progress as progress
from evals import task_context_pilot_delivery_advisory_investigation_lineage_scope as scope
from evals import task_context_pilot_delivery_advisory_investigation_lineage_scope_operator as operator
from evals import task_context_pilot_delivery_advisory_investigation_lineage_query as query
from evals import task_context_pilot_delivery_advisory_investigation_lineage_worklist as worklist
from evals import task_context_pilot_delivery_advisory_investigation_lineage_stage_update_operator as update
from evals import task_context_pilot_delivery_advisory_investigation_evidence_patch_operator as evidence_revision
from evals import task_context_pilot_delivery_advisory_investigation_acceptance_patch_operator as acceptance_revision
from test_task_context_pilot_delivery_advisory_investigation_lineage_query_operator import query_source
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_progress_operator import retained_progress
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_operator import retained_chain, save
from test_task_context_pilot_delivery_advisory_investigation_evidence_patch_operator import make_revision
from test_task_context_pilot_delivery_advisory_investigation_acceptance_patch_operator import make_patch


def source_arguments(human, plans, amendments, root):
    """Build the real mixed-source CLI shape; only the outer review is stubbed."""
    values = ['--confirm-local', '--select', '1:1']
    for name in ('descriptor', 'source', 'plan', 'batch', 'workbench', 'timeline-index',
                 'timeline-bundle', 'context-plan', 'context-bundle', 'review-bundle',
                 'response', 'return-report', 'human-declaration', 'human-report'):
        path = human[1] if name == 'human-report' else root / ('unused-' + name)
        pin = human[-1] if name == 'human-report' else scope.digest(name)
        values.extend(['--' + name, str(path), '--' + name + '-sha256', pin])
    for name, rows in (('lineage-plan', plans), ('lineage-amendment', amendments)):
        for row in rows:
            values.extend(['--' + name, *map(str, row)])
    return values


@pytest.fixture
def scope_source(query_source, tmp_path, monkeypatch):
    (args, report, pin), artifact = query_source
    human, plans, amendments, lineage, lpin, stages = args
    # The real CLI builds the full mixed human-source tuple. The existing
    # fixture's review verifier only knows its test-only source label.
    original = shared._human

    def human_verify(params, path, expected, target=None):
        return original(human[0], path, expected, target)

    monkeypatch.setattr(shared, '_human', human_verify)
    argv = source_arguments(human, plans, amendments, tmp_path)
    argv_path, argv_pin = save(tmp_path / 'source-arguments.json', argv)
    roster = {'format': operator.ROSTER, 'plan_lineage_sha256': lpin,
              'lineage_progress_sha256': pin, 'stages': stages}
    roster_path, roster_pin = save(tmp_path / 'stage-roster.json', roster)
    create = ('mixed', argv_path, argv_pin, roster_path, roster_pin, lineage, lpin, report, pin)
    value = operator.preview_create(*create, confirmed=True)
    path = tmp_path / 'scope.json'
    result = operator.export_create(*create, path, value[scope.PIN], confirmed=True)
    assert result == value
    return (path, value[scope.PIN]), value, artifact


def test_scope_reproduces_original_progress_and_current_worklist(scope_source):
    source, value, artifact = scope_source
    args, report, pin = operator.compile_scope(value, value[scope.PIN])
    summary = operator.inspect(*source, confirmed=True)
    assert summary['lineage_progress_sha256'] == pin
    assert summary['version_count'] == 3
    assert summary['current_planned_task_count'] == 1
    assert summary['latest_evidence_sha256'] is None
    assert not summary['execution_authorized']
    assert str(artifact) not in scope.canonical(summary).decode('ascii')
    tasks = operator.read_worklist(*source, confirmed=True)
    assert tasks['tasks'][0]['task_id'] == 'b'
    assert tasks['tasks'][0]['suggested_local_operation'] == 'declare_current_version_evidence'
    result = operator.read_query(*source, query.query('task_occurrence', latest_only=True), confirmed=True)
    assert result['matching_rows'] == 2  # retained and removed task occurrences
    assert result['rows'][1]['task_id'] == 'b'


def test_scope_revision_update_and_adoption_round_trip(scope_source, tmp_path):
    source, value, _ = scope_source
    args, report, pin = operator.compile_scope(value, value[scope.PIN])
    plan, evidence, _ = update._current_sources(args)
    base = operator.revision_base(*source, 'evidence_revision', confirmed=True)
    assert base['previous_evidence_sha256'] is None
    revision, artifact = make_revision(plan, evidence, 'b', 0, tmp_path, 'scope-current')
    params = (*source, 'evidence_revision', revision[2], revision[3], (revision[4], revision[5]))
    receipt = operator.preview_revision(*params, confirmed=True)
    bundle = tmp_path / 'scope-revision'
    assert operator.retain_revision(*params, bundle, receipt[evidence_revision.PIN], confirmed=True) == receipt
    assert operator.retain_revision(*params, bundle, receipt[evidence_revision.PIN],
                                    verify=True, confirmed=True) == receipt
    update_args = (*params, bundle, receipt[evidence_revision.PIN])
    result = operator.preview_update(*update_args, confirmed=True)
    target = tmp_path / 'scope-update'
    assert operator.retain_update(*update_args, target, result[update.PIN], confirmed=True) == result
    assert operator.retain_update(*update_args, target, result[update.PIN], verify=True, confirmed=True) == result
    adopt = (*update_args, target, result[update.PIN])
    current = operator.preview_adopt(*adopt, confirmed=True)
    new_scope = tmp_path / 'new-scope.json'
    assert operator.export_adopt(*adopt, new_scope, current[scope.PIN], confirmed=True) == current
    assert current['source_arguments'] == value['source_arguments']
    assert current['stages'][:-1] == value['stages'][:-1]
    assert current['stages'][-1]['acceptance'] is None
    new_source = (new_scope, current[scope.PIN])
    summary = operator.inspect(*new_source, confirmed=True)
    assert summary['latest_evidence_sha256'] == receipt['current_evidence_sha256']
    assert summary['latest_acceptance_sha256'] is None
    assert operator.inspect(*source, confirmed=True)['latest_evidence_sha256'] is None
    review = operator.revision_base(*new_source, 'acceptance_revision', confirmed=True)
    assert review['declaration']['tasks'][0]['state'] == 'pending'
    assert artifact.is_file()


@pytest.mark.parametrize('which', ['scope', 'progress', 'artifact', 'lineage'])
def test_tampered_scope_or_original_sources_refused(scope_source, which):
    source, value, artifact = scope_source
    target = {'scope': source[0], 'progress': Path(value['progress_report']['path']),
              'artifact': artifact, 'lineage': Path(value['lineage_report']['path'])}[which]
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.inspect(*source, confirmed=True)


@pytest.mark.parametrize('flag', ['--output=/private/file', '--show-private-json', '--help', '--unknown-option',
                                 '--lineage-pl', '--confirm-loca'])
def test_source_parser_refuses_non_source_or_abbreviated_flags(scope_source, flag):
    _, value, _ = scope_source
    value['source_arguments'].append(flag)
    value[scope.PIN] = scope.digest({key: item for key, item in value.items() if key != scope.PIN})
    with pytest.raises(ValueError):
        operator.compile_scope(value, value[scope.PIN])


def test_scope_rejects_output_alias_and_wrong_pin(scope_source, tmp_path):
    source, value, _ = scope_source
    args, _, _ = operator.compile_scope(value, value[scope.PIN])
    plan, evidence, _ = update._current_sources(args)
    revision, artifact = make_revision(plan, evidence, 'b', 0, tmp_path, 'scope-alias')
    params = (*source, 'evidence_revision', revision[2], revision[3], (revision[4], revision[5]))
    receipt = operator.preview_revision(*params, confirmed=True)
    for target in (source[0], Path(value['progress_report']['path']), artifact, revision[2]):
        with pytest.raises(ValueError):
            operator.retain_revision(*params, target, receipt[evidence_revision.PIN], confirmed=True)
    target = tmp_path / 'wrong-revision'
    with pytest.raises(ValueError):
        operator.retain_revision(*params, target, '0' * 64, confirmed=True)
    assert not target.exists()


def test_explicit_local_confirmation_and_cli():
    with pytest.raises(ValueError):
        operator.inspect('/private/scope.json', 'a' * 64)
    parser = operator._parser()
    commands = ('preview-create', 'export-create', 'inspect', 'worklist', 'query', 'revision-base',
                'preview-revision', 'export-revision', 'verify-revision',
                'preview-update', 'export-update', 'verify-update', 'preview-adopt', 'export-adopt')
    for command in commands:
        with pytest.raises(SystemExit) as exc:
            parser.parse_args([command, '--help'])
        assert exc.value.code == 0
    for kind in scope.KINDS:
        assert operator._source_parser(kind) is not None
