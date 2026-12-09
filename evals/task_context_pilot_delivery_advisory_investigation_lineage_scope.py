"""Private reusable source manifest for a retained investigation lineage.

This is data, never a shell command. The operator parses the source-only
argument vector using the existing lineage source parser and reproduces all
retained artifacts. This pure schema validates bounded explicit stage
custody and exact manifest identity without opening files.
"""
from copy import deepcopy
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_release_decision as decision
from . import task_context_pilot_delivery_advisory_investigation_release_facts as facts

FORMAT = 'openworkgraph.delivery-advisory-investigation-lineage-scope.v1'
PIN = 'advisory_investigation_lineage_scope_sha256'
KINDS = ('mixed', 'release')
REVISIONS = ('evidence_revision', 'acceptance_revision')
EVIDENCE_FIELDS = ('declaration', 'declaration_sha256', 'artifact_index', 'artifact_index_sha256',
                   'report', 'report_sha256')
ACCEPTANCE_FIELDS = ('declaration', 'declaration_sha256', 'report', 'report_sha256')
MAX_VERSIONS = 12
MAX_ARGUMENTS = 4096
MAX_ARGUMENT_LENGTH = 4096
MAX_BYTES = 1024 * 1024
require = facts.require
canonical = decision.canonical
digest = decision.digest
exact = decision.exact


def _path(value):
    require(isinstance(value, str) and 1 <= len(value) <= MAX_ARGUMENT_LENGTH
            and all(ord(c) >= 32 and not 0xD800 <= ord(c) <= 0xDFFF for c in value),
            'Explicit bounded private source path required')
    path = Path(value)
    require(path.is_absolute() and '..' not in path.parts and str(path) == value,
            'Private source path must be absolute and lexically canonical')
    return value


def _pin(value):
    require(facts.pin(value), 'Independent exact private source digest required')
    return value


def _pair(value):
    exact(value, ('path', 'sha256'))
    _path(value['path'])
    _pin(value['sha256'])
    return value


def pair(path, pin):
    return _pair({'path': str(path), 'sha256': pin})


def _arguments(values):
    require(isinstance(values, list) and 1 <= len(values) <= MAX_ARGUMENTS,
            'Explicit bounded source-only argument vector required')
    for value in values:
        require(isinstance(value, str) and 1 <= len(value) <= MAX_ARGUMENT_LENGTH
                and all(ord(c) >= 32 and not 0xD800 <= ord(c) <= 0xDFFF for c in value),
                'Invalid bounded source-only argument')
    # The source parser independently rejects unsupported options. Reject
    # explicit output/action flags here as a second boundary; never invoke a shell.
    forbidden = ('--output', '--expected-sha256', '--show-private-json', '--help', '-h', '--')
    require(not any(value.split('=', 1)[0] in forbidden for value in values),
            'Scope argument vector cannot contain execution or output options')
    return values


def _stage_source(value, fields):
    if value is None:
        return None
    exact(value, fields)
    for key in fields:
        (_pin if key.endswith('_sha256') else _path)(value[key])
    return value


def _stages(values):
    require(isinstance(values, list) and 2 <= len(values) <= MAX_VERSIONS,
            'Every declared lineage version requires an explicit stage source')
    pins, report_pins, paths = set(), set(), set()
    for row in values:
        exact(row, ('investigation_plan_sha256', 'evidence', 'acceptance'))
        plan_pin = _pin(row['investigation_plan_sha256'])
        require(plan_pin not in pins, 'Repeated exact plan version in source roster')
        pins.add(plan_pin)
        evidence = _stage_source(row['evidence'], EVIDENCE_FIELDS)
        review = _stage_source(row['acceptance'], ACCEPTANCE_FIELDS)
        require(evidence is not None or review is None, 'Acceptance source requires retained evidence')
        for source in (evidence, review):
            if source is not None:
                require(source['report_sha256'] not in report_pins, 'Repeated stage report digest')
                report_pins.add(source['report_sha256'])
                for key, path in source.items():
                    if not key.endswith('_sha256'):
                        require(path not in paths, 'Repeated original stage declaration or report path')
                        paths.add(path)
    return values


def _body(value):
    exact(value, ('format', 'source_kind', 'source_arguments', 'lineage_report',
                  'progress_report', 'stages', 'execution_authorized', 'external_distribution_authorized'))
    require(value['format'] == FORMAT and value['source_kind'] in KINDS
            and value['execution_authorized'] is False and value['external_distribution_authorized'] is False,
            'Expected an explicit local nonauthoritative lineage scope')
    _arguments(value['source_arguments'])
    _pair(value['lineage_report'])
    _pair(value['progress_report'])
    require(value['lineage_report']['path'] != value['progress_report']['path'],
            'Lineage and progress report paths must differ')
    _stages(value['stages'])
    require(len(canonical(value)) <= MAX_BYTES, 'Private scope exceeds byte budget')
    return value


def create(source_kind, source_arguments, lineage_report, progress_report, stages):
    value = {'format': FORMAT, 'source_kind': source_kind, 'source_arguments': list(source_arguments),
             'lineage_report': deepcopy(lineage_report), 'progress_report': deepcopy(progress_report),
             'stages': deepcopy(list(stages)), 'execution_authorized': False,
             'external_distribution_authorized': False}
    _body(value)
    value[PIN] = digest(value)
    require(len(canonical(value)) <= MAX_BYTES, 'Private scope exceeds byte budget')
    return value


def source(value, expected):
    require(isinstance(value, dict) and facts.pin(expected) and value.get(PIN) == expected,
            'Independent exact private scope digest required')
    body = {key: item for key, item in value.items() if key != PIN}
    require(digest(body) == expected and len(canonical(value)) <= MAX_BYTES, 'Original scope digest differs')
    _body(body)
    return deepcopy(value)


def replace_progress(previous, previous_pin, kind, progress_report, stages):
    """Change only the last stage source after an independently verified revision."""
    original = source(previous, previous_pin)
    require(kind in REVISIONS, 'Explicit current-version revision kind required')
    new = create(original['source_kind'], original['source_arguments'], original['lineage_report'],
                 progress_report, stages)
    old_stages, new_stages = original['stages'], new['stages']
    require(len(old_stages) == len(new_stages) and old_stages[:-1] == new_stages[:-1]
            and old_stages[-1]['investigation_plan_sha256'] == new_stages[-1]['investigation_plan_sha256']
            and original['progress_report']['sha256'] != new['progress_report']['sha256']
            and original['progress_report']['path'] != new['progress_report']['path'],
            'Current scope revision must preserve earlier versions and use distinct progress custody')
    left, right = old_stages[-1], new_stages[-1]
    if kind == REVISIONS[0]:
        require(right['evidence'] is not None and right['acceptance'] is None
                and (left['evidence'] is None or left['evidence']['report_sha256'] != right['evidence']['report_sha256']),
                'Changed evidence must invalidate prior acceptance scope')
    else:
        require(left['evidence'] is not None and left['evidence'] == right['evidence']
                and right['acceptance'] is not None
                and (left['acceptance'] is None or left['acceptance']['report_sha256'] != right['acceptance']['report_sha256']),
                'Acceptance-only revision must preserve exact retained evidence custody')
    return new
