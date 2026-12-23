"""Extend a reusable local lineage scope by exactly one verified plan amendment.

This pure contract prepares prospective private source custody. The caller
must independently reproduce the original lineage, new plan, amendment,
and resulting lineage/progress before retaining the new scope. Earlier
scope is preserved; no evidence or acceptance is carried into the new plan.
"""
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_investigation_lineage_scope as scope

FORMAT = 'openworkgraph.delivery-advisory-investigation-lineage-scope-extension.v1'
PIN = 'advisory_investigation_lineage_scope_extension_sha256'
PLAN_FIELDS = ('specification', 'specification_sha256', 'report', 'report_sha256')
AMENDMENT_FIELDS = ('declaration', 'declaration_sha256', 'report', 'report_sha256')
MAX_BYTES = 512 * 1024
require = scope.require
canonical = scope.canonical
digest = scope.digest
exact = scope.exact


def _entry(fields, value):
    exact(value, fields)
    for key in fields:
        (scope._pin if key.endswith('_sha256') else scope._path)(value[key])
    require(value[fields[0]] != value['report'], 'Retained declaration and report paths must differ')
    return value


def plan_entry(specification, specification_pin, report, report_pin):
    return _entry(PLAN_FIELDS, dict(zip(PLAN_FIELDS, (str(specification), specification_pin, str(report), report_pin))))


def amendment_entry(declaration, declaration_pin, report, report_pin):
    return _entry(AMENDMENT_FIELDS, dict(zip(AMENDMENT_FIELDS, (str(declaration), declaration_pin, str(report), report_pin))))


def _source_paths(original):
    paths = {original['lineage_report']['path'], original['progress_report']['path']}
    for stage in original['stages']:
        for name in ('evidence', 'acceptance'):
            if stage[name] is not None:
                paths.update(path for key, path in stage[name].items() if not key.endswith('_sha256'))
    return paths


def extend(previous, previous_pin, plan, amendment, lineage_report, progress_report):
    """Append exact source-only arguments and a new explicitly unobserved stage."""
    original = scope.source(previous, previous_pin)
    _entry(PLAN_FIELDS, plan)
    _entry(AMENDMENT_FIELDS, amendment)
    scope._pair(lineage_report)
    scope._pair(progress_report)
    require(len(original['stages']) < scope.MAX_VERSIONS,
            'Original lineage has reached its bounded version limit')
    require(plan['report_sha256'] not in {row['investigation_plan_sha256'] for row in original['stages']}
            and lineage_report['sha256'] != original['lineage_report']['sha256']
            and progress_report['sha256'] != original['progress_report']['sha256'],
            'Extension requires distinct new plan, lineage and progress digests')
    new_paths = [plan['specification'], plan['report'], amendment['declaration'], amendment['report'],
                 lineage_report['path'], progress_report['path']]
    require(len(set(new_paths)) == len(new_paths) and not set(new_paths) & _source_paths(original),
            'Extension cannot alias original stage sources or other new sources')
    arguments = [*original['source_arguments'], '--lineage-plan', *(plan[key] for key in PLAN_FIELDS),
                 '--lineage-amendment', *(amendment[key] for key in AMENDMENT_FIELDS)]
    stages = [*deepcopy(original['stages']), {'investigation_plan_sha256': plan['report_sha256'],
              'evidence': None, 'acceptance': None}]
    result = scope.create(original['source_kind'], arguments, lineage_report, progress_report, stages)
    require(result['stages'][:-1] == original['stages'], 'Earlier stage sources must remain unchanged')
    return result


def receipt(previous, previous_pin, plan, amendment, lineage_report, progress_report, adopted, adopted_pin):
    original = scope.source(previous, previous_pin)
    current = scope.source(adopted, adopted_pin)
    require(current == extend(original, previous_pin, plan, amendment, lineage_report, progress_report),
            'Adopted scope does not bind exact one-version extension')
    result = {'format': FORMAT, 'original_scope_sha256': previous_pin, 'updated_scope_sha256': adopted_pin,
              'previous_plan_lineage_sha256': original['lineage_report']['sha256'],
              'current_plan_lineage_sha256': lineage_report['sha256'],
              'previous_lineage_progress_sha256': original['progress_report']['sha256'],
              'current_lineage_progress_sha256': progress_report['sha256'],
              'previous_plan_sha256': original['stages'][-1]['investigation_plan_sha256'],
              'current_plan_sha256': plan['report_sha256'], 'retained_amendment_sha256': amendment['report_sha256'],
              'previous_version_count': len(original['stages']), 'current_version_count': len(current['stages']),
              'earlier_stage_sources_preserved': True, 'new_version_evidence_sha256': None,
              'new_version_acceptance_sha256': None, 'prior_evidence_carried_forward': False,
              'prior_acceptance_carried_forward': False, 'actual_task_execution_verified': False,
              'business_outcome_verified': False, 'production_deployment_approved': False,
              'execution_authorized': False, 'external_distribution_authorized': False,
              'resolved_original_action_count': 0}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private scope extension receipt exceeds byte budget')
    return result
