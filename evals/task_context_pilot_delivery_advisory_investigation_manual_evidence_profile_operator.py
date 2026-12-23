"""Pinned local source-binding profiles for the manual evidence workflow.

Profiles reduce repeated long CLI source argument lists. They contain
only the exact source paths, digests, byte limits and fixed source kind
already accepted by the existing local operators. A profile stores
neither an operation, output destination, confirmation nor disclosure
approval. Every invocation chooses one allowlisted local stage and
operation and separately supplies its fresh controls. The original
operator remains the only authority for source reproduction.
"""
import argparse
import re
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path

from . import advisory_investigation as dispatcher
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-manual-evidence-source-profile.v1'
INPUT = 'openworkgraph.delivery-advisory-manual-evidence-profile-bindings.v1'
MAX_BYTES = 512 * 1024
MAX_PATH_CHARS = 4096
MAX_BINDINGS = 120
MAX_LIMIT = 128 * 1024 * 1024
PREFIX = 'customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-'
MODULE = 'evals.task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_'
CONTROL_FLAGS = ('--confirm-local', '--show-private-json')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


@dataclass(frozen=True)
class Field:
    name: str
    kind: str
    choices: tuple = ()


@dataclass(frozen=True)
class Operation:
    required: tuple = ()
    optional: tuple = ()
    retention: bool = False
    allow_private_json: bool = False


@dataclass(frozen=True)
class Stage:
    module: str
    route: str
    builder: str
    operations: dict


def _triple(family, required=(), *, private_json=False):
    """Fixed preview/export/verify family; output and pin are always fresh."""
    return {
        family + '-preview': Operation(required, allow_private_json=private_json),
        family + '-export': Operation(required, retention=True, allow_private_json=private_json),
        family + '-verify': Operation(required, retention=True, allow_private_json=private_json),
    }


def _simple():
    return {
        'preview': Operation(allow_private_json=True),
        'export': Operation(retention=True, allow_private_json=True),
        'verify': Operation(retention=True, allow_private_json=True),
    }


def _stage(suffix, builder, operations):
    return Stage(MODULE + suffix.replace('-', '_') + '_operator', PREFIX + suffix, builder, operations)


CHOICES = ('--choices', '--choices-sha256')
INSPECTION = ('--request-inspection-package', '--request-inspection-package-sha256')
RETURN_CHOICES = ('--return-choices', '--return-choices-sha256')
EVIDENCE_PAGE = ('--evidence-handoff-sha256',)
ANALYSIS_PAGE = ('--validation-sha256', '--family')
PAGINATION = ('--offset', '--limit')

# Every stage is a fixed existing local operator. In particular there
# is no generic module name, provider client, send operation or shell.
STAGES = {
    'evidence-plan-import': _stage('followup-analysis', '_binding_flags', {
        **_simple(),
        'page': Operation(ANALYSIS_PAGE, PAGINATION, allow_private_json=True),
    }),
    'request-inspection': _stage('request-review', '_inspection_flags', {
        **_triple('inspection', private_json=True),
        **_triple('declaration', (*INSPECTION, *CHOICES)),
    }),
    'reviewed-requests': _stage('request-review', '_review_flags', _triple('result', private_json=True)),
    'collection-selection': _stage('manual-collection', '_review_flags', {
        'candidates': Operation(allow_private_json=True),
        **_triple('scope', ('--request',)),
    }),
    'collection-package': _stage('manual-collection', '_collection_flags', _triple('package', private_json=True)),
    'collection-return-template': _stage('manual-collection', '_template_flags', _triple('template', private_json=True)),
    'return-declaration': _stage('manual-intake', '_return_flags', _triple('declaration', RETURN_CHOICES)),
    'return-intake': _stage('manual-intake', '_intake_flags', _triple('intake', private_json=True)),
    'evidence-selection': _stage('manual-evidence-handoff', '_binding_flags', {
        'roster': Operation(allow_private_json=True),
        **_triple('scope', CHOICES),
        **_triple('package', ('--evidence-scope', '--evidence-scope-sha256', '--max-evidence-handoff-bytes'),
                  private_json=True),
        'page': Operation(('--evidence-scope', '--evidence-scope-sha256', '--max-evidence-handoff-bytes',
                           *EVIDENCE_PAGE), PAGINATION, allow_private_json=True),
    }),
    'question-selection': _stage('returned-questions', '_binding_flags', {
        'roster': Operation(allow_private_json=True),
        **_triple('scope', CHOICES),
    }),
    'question-package': _stage('returned-questions', '_package_flags', _triple('package', private_json=True)),
    'returned-analysis-import': _stage('returned-analysis', '_binding_flags', {
        **_simple(),
        'page': Operation(ANALYSIS_PAGE, PAGINATION, allow_private_json=True),
    }),
    'returned-comparison': _stage('returned-comparison', '_binding_flags', {
        **_simple(),
        'page': Operation(('--comparison-sha256', '--family'), PAGINATION, allow_private_json=True),
    }),
    'comparison-review-scope': _stage('returned-comparison-review', '_binding_flags', {
        **_triple('scope', ('--question',), private_json=True),
    }),
    'comparison-review-inspection': _stage('returned-comparison-review', '_inspection_flags', {
        **_triple('inspection', private_json=True),
        **_triple('declaration', ('--returned-comparison-inspection', '--returned-comparison-inspection-sha256',
                                 '--review-choices', '--review-choices-sha256')),
        **_triple('result', ('--returned-comparison-inspection', '--returned-comparison-inspection-sha256',
                            '--review-declaration', '--review-declaration-sha256',
                            '--max-comparison-review-bytes'), private_json=True),
    }),
    'comparison-review-workbench': _stage('returned-comparison-workbench', '_binding_flags', _simple()),
    'returned-analysis-batch': _stage('returned-analysis-batch', '_binding_flags', {
        **_triple('batch', private_json=True),
        **_triple('index', ('--retained-analysis-batch', '--retained-analysis-batch-sha256')),
    }),
    'reviewed-evaluation-scope': _stage('reviewed-claim-evaluation', '_binding_flags', {
        **_triple('scope', ('--mode', '--evaluation-task', '--claim'), private_json=True),
        'roster': Operation(allow_private_json=True),
    }),
    'reviewed-evaluation-package': _stage('reviewed-claim-evaluation', '_package_flags', {
        **_triple('package', private_json=True),
    }),
    'reviewed-evaluation-import': _stage('reviewed-claim-evaluation-response', '_binding_flags', {
        **_simple(),
        'page': Operation(ANALYSIS_PAGE, PAGINATION, allow_private_json=True),
    }),
}
PAGE_FAMILIES = {
    'evidence-plan-import': ('items', 'requests', 'exact_repeated_request_groups'),
    'returned-analysis-import': ('questions', 'claims', 'exact_repeated_claim_groups'),
    'reviewed-evaluation-import': ('claims', 'items', 'exact_repeated_item_groups'),
    'returned-comparison': ('responses', 'questions', 'claims', 'exact_claim_groups',
                            'exact_response_groups', 'evidence_quote_coverage'),
}
FRESH_FIELDS = {
    '--choices': Field('--choices', 'path'), '--choices-sha256': Field('--choices-sha256', 'pin'),
    '--request-inspection-package': Field('--request-inspection-package', 'path'),
    '--request-inspection-package-sha256': Field('--request-inspection-package-sha256', 'pin'),
    '--request': Field('--request', 'request_aliases'),
    '--question': Field('--question', 'question_aliases'),
    '--claim': Field('--claim', 'comparison_claim_aliases'),
    '--mode': Field('--mode', 'enum', ('metadata_only', 'claim_and_exact_quotes')),
    '--evaluation-task': Field('--evaluation-task', 'enum', ('identify_missing_verification',
        'propose_independent_source_check', 'assess_limits_of_supplied_evidence')),
    '--retained-analysis-batch': Field('--retained-analysis-batch', 'path'),
    '--retained-analysis-batch-sha256': Field('--retained-analysis-batch-sha256', 'pin'),
    '--comparison-sha256': Field('--comparison-sha256', 'pin'),
    '--returned-comparison-inspection': Field('--returned-comparison-inspection', 'path'),
    '--returned-comparison-inspection-sha256': Field('--returned-comparison-inspection-sha256', 'pin'),
    '--review-choices': Field('--review-choices', 'path'),
    '--review-choices-sha256': Field('--review-choices-sha256', 'pin'),
    '--review-declaration': Field('--review-declaration', 'path'),
    '--review-declaration-sha256': Field('--review-declaration-sha256', 'pin'),
    '--max-comparison-review-bytes': Field('--max-comparison-review-bytes', 'positive_int'),
    '--return-choices': Field('--return-choices', 'path'),
    '--return-choices-sha256': Field('--return-choices-sha256', 'pin'),
    '--evidence-scope': Field('--evidence-scope', 'path'),
    '--evidence-scope-sha256': Field('--evidence-scope-sha256', 'pin'),
    '--max-evidence-handoff-bytes': Field('--max-evidence-handoff-bytes', 'positive_int'),
    '--evidence-handoff-sha256': Field('--evidence-handoff-sha256', 'pin'),
    '--validation-sha256': Field('--validation-sha256', 'pin'),
    '--family': Field('--family', 'enum', tuple(dict.fromkeys(
        family for families in PAGE_FAMILIES.values() for family in families))),
    '--offset': Field('--offset', 'offset'),
    '--limit': Field('--limit', 'page_limit'),
    '--output': Field('--output', 'path'),
    '--expected-sha256': Field('--expected-sha256', 'pin'),
}


class _BindingCollector:
    """Collect only the existing common required scalar source flags.

    Do not use argparse internals or accept arbitrary flag definitions.
    If an upstream builder acquires a new shape, fail closed and update
    this explicit contract; never silently store authorization controls.
    """
    def __init__(self):
        self.fields = {}
        self.controls = set()

    def add_argument(self, *names, **kwargs):
        require(len(names) == 1 and type(names[0]) is str and names[0].startswith('--'),
                'Unexpected source binding flag definition')
        name = names[0]
        require(name not in self.fields and name not in self.controls,
                'Duplicate source binding flag definition')
        if name in CONTROL_FLAGS:
            require(kwargs == ({'action': 'store_true', 'required': True}
                               if name == '--confirm-local' else {'action': 'store_true'}),
                    'Unexpected confirmation or disclosure flag contract')
            self.controls.add(name)
            return
        require(kwargs.get('required') is True and set(kwargs) <= {'type', 'choices', 'required'},
                'Only explicit required scalar source bindings supported')
        scalar = kwargs.get('type')
        choices = kwargs.get('choices')
        if scalar is Path and choices is None:
            field = Field(name, 'path')
        elif scalar is int and choices is None and name.startswith('--max-'):
            field = Field(name, 'positive_int')
        elif scalar in (None, str) and choices is None and name.endswith('-sha256'):
            field = Field(name, 'pin')
        elif scalar in (None, str) and name == '--kind' and isinstance(choices, (list, tuple)):
            require(bool(choices) and all(type(choice) is str and choice for choice in choices),
                    'Explicit fixed source kind choices required')
            field = Field(name, 'enum', tuple(choices))
        else:
            raise ValueError('Unsupported new source binding shape')
        self.fields[name] = field


def fields(stage):
    require(type(stage) is str and stage in STAGES, 'Explicit allowlisted local profile stage required')
    spec = STAGES[stage]
    collector = _BindingCollector()
    getattr(import_module(spec.module), spec.builder)(collector)
    require(collector.controls == set(CONTROL_FLAGS)
            and 1 <= len(collector.fields) <= MAX_BINDINGS,
            'Exact existing confirmation and source binding contract required')
    return collector.fields


def _path(value):
    require(type(value) is str and 0 < len(value) <= MAX_PATH_CHARS
            and all(char.isprintable() for char in value),
            'Explicit bounded canonical private path required')
    path = Path(value)
    require(path.is_absolute() and path.parent != path and str(path) == value
            and path.resolve() == path and not path.is_symlink(),
            'Canonical absolute nonsymlink private path required')
    return value


def _scalar(field, value):
    if field.kind == 'path':
        return _path(value)
    if field.kind == 'pin':
        require(matrix.pin(value), 'Independent exact SHA-256 source binding required')
        return value
    if field.kind == 'positive_int':
        return matrix.integer(value, 1, MAX_LIMIT)
    if field.kind == 'offset':
        return matrix.integer(value, 0, 1000000)
    if field.kind == 'page_limit':
        return matrix.integer(value, 1, 100)
    if field.kind == 'enum':
        require(type(value) is str and value in field.choices, 'Explicit fixed source or page kind required')
        return value
    if field.kind == 'comparison_claim_aliases':
        require(isinstance(value, list) and 1 <= len(value) <= 50
                and all(type(alias) is str and re.fullmatch(
                    r'B00[1-6]-Q(?:00[1-9]|0[1-4][0-9]|050)-C0[1-5]', alias) for alias in value)
                and value == sorted(set(value)), 'Distinct ordered explicit comparison claim aliases required')
        return value
    if field.kind == 'question_aliases':
        require(isinstance(value, list) and 1 <= len(value) <= 50
                and all(type(alias) is str and len(alias) == 4 and alias.startswith('Q')
                        and alias[1:].isascii() and alias[1:].isdigit()
                        and 1 <= int(alias[1:]) <= 50 for alias in value)
                and value == sorted(set(value)), 'Distinct ordered explicit question aliases required')
        return value
    if field.kind == 'request_aliases':
        require(isinstance(value, list) and 1 <= len(value) <= 100
                and all(type(alias) is str and len(alias) == 8
                        and alias.startswith('F') and alias[1:4].isascii() and alias[1:4].isdigit()
                        and alias[4:6] == '-Q' and alias[6:].isascii() and alias[6:].isdigit()
                        and 1 <= int(alias[1:4]) <= 100 and 1 <= int(alias[6:]) <= 4 for alias in value)
                and value == sorted(set(value)), 'Distinct ordered explicit manual request aliases required')
        return value
    raise ValueError('Unsupported profile binding kind')


def _bindings(stage, values, names=None):
    spec = fields(stage)
    selected = set(spec) if names is None else set(names)
    require(isinstance(values, dict) and set(values) == selected and selected <= set(spec),
            'Exact source binding keys required; no missing, extra or authorization flags')
    return {name: _scalar(spec[name], values[name]) for name in spec if name in selected}


def input_value(stage, values):
    require(stage in STAGES and isinstance(values, dict) and bool(values)
            and len(values) <= MAX_BINDINGS, 'Explicit bounded source binding input required')
    checked = _bindings(stage, values, values)
    result = {'format': INPUT, 'stage': stage, 'bindings': checked}
    require(len(canonical(result)) <= MAX_BYTES, 'Private binding input exceeds byte budget')
    return result


def _input(value, expected, stage, names):
    matrix.exact(value, ('format', 'stage', 'bindings'))
    require(matrix.pin(expected) and digest(value) == expected
            and value['format'] == INPUT and value['stage'] == stage,
            'Independent exact private source binding input required')
    require(input_value(stage, value['bindings']) == value, 'Exact private source binding input differs')
    return _bindings(stage, value['bindings'], names)


def profile(stage, values, parent_pin=None):
    require(parent_pin is None or matrix.pin(parent_pin), 'Exact optional previous profile digest required')
    checked = _bindings(stage, values)
    result = {
        'format': FORMAT, 'stage': stage, 'bindings': checked,
        'parent_profile_bytes_sha256': parent_pin,
        'source_artifacts_verified_by_profile_authoring': False,
        'operation_stored': False, 'output_destination_stored': False,
        'local_confirmation_stored': False, 'disclosure_permission_stored': False,
        'execution_authorized': False,
    }
    require(len(canonical(result)) <= MAX_BYTES, 'Private source profile exceeds byte budget')
    return result


def validate(value, expected):
    matrix.exact(value, ('format', 'stage', 'bindings', 'parent_profile_bytes_sha256',
                        'source_artifacts_verified_by_profile_authoring', 'operation_stored',
                        'output_destination_stored', 'local_confirmation_stored',
                        'disclosure_permission_stored', 'execution_authorized'))
    require(matrix.pin(expected) and digest(value) == expected and value['format'] == FORMAT,
            'Independent exact retained source binding profile required')
    require(profile(value['stage'], value['bindings'], value['parent_profile_bytes_sha256']) == value,
            'Exact retained source profile differs from nonauthorizing reconstruction')
    return value


def extend(parent, parent_pin, stage, additions):
    parent = validate(parent, parent_pin)
    before, after = fields(parent['stage']), fields(stage)
    require(set(before) < set(after)
            and all(before[name] == after[name] for name in before),
            'Target profile stage must strictly extend unchanged existing source binding contract')
    more = _bindings(stage, additions, set(after)-set(before))
    return profile(stage, {**parent['bindings'], **more}, parent_pin)


def requires_private_json(stage, operation):
    return operation == 'page' or (stage == 'reviewed-evaluation-scope' and operation == 'roster')


def schema(stage):
    source = fields(stage)
    operations = {}
    for name, operation in STAGES[stage].operations.items():
        required = (*operation.required, *(('--output', '--expected-sha256') if operation.retention else ()))
        require(not (set(required) | set(operation.optional)) & set(source),
                'Fresh invocation controls cannot duplicate stored source bindings')
        require(all(flag in FRESH_FIELDS for flag in (*required, *operation.optional)),
                'Unknown fresh invocation control')
        operations[name] = {'required_fresh_flags': list(required),
                            'optional_fresh_flags': list(operation.optional),
                            'explicit_local_confirmation_required': True,
                            'private_json_opt_in_allowed': operation.allow_private_json,
                            'explicit_private_json_required': requires_private_json(stage, name)}
    return {'stage': stage, 'source_binding_count': len(source),
            'source_fields': [{'flag': field.name, 'kind': field.kind, 'choices': list(field.choices)}
                              for field in source.values()],
            'operations': operations,
            'source_artifacts_verified_by_profile_authoring': False, 'execution_authorized': False}


def describe(value, expected):
    value = validate(value, expected)
    return {'profile_bytes_sha256': expected, 'stage': value['stage'],
            'parent_profile_bytes_sha256': value['parent_profile_bytes_sha256'],
            'source_binding_count': len(value['bindings']),
            'allowed_operations': list(STAGES[value['stage']].operations),
            'source_values_not_printed': True, 'source_artifacts_verified_by_profile_authoring': False,
            'execution_authorized': False}


def invocation(value, expected, operation, fresh, *, confirmed=False, show_private_json=False):
    value = validate(value, expected)
    stage = STAGES[value['stage']]
    require(confirmed is True and type(show_private_json) is bool
            and type(operation) is str and operation in stage.operations,
            'Explicit fresh confirmation and allowlisted local operation required')
    policy = stage.operations[operation]
    require(not show_private_json or policy.allow_private_json,
            'This operation cannot disclose private JSON through profiles')
    require(isinstance(fresh, dict), 'Explicit fresh invocation controls required')
    required = set(policy.required) | ({'--output', '--expected-sha256'} if policy.retention else set())
    optional = set(policy.optional)
    require(required <= set(fresh) <= required | optional
            and not set(fresh) & set(value['bindings']),
            'Missing or unexpected fresh invocation controls; stored sources cannot be overridden')
    checked = {name: _scalar(FRESH_FIELDS[name], fresh[name]) for name in fresh}
    if operation == 'page' and '--family' in checked:
        allowed = PAGE_FAMILIES.get(value['stage'], ())
        require(checked['--family'] in allowed, 'Page family must belong to this exact operation')
    if requires_private_json(value['stage'], operation):
        require(show_private_json, 'Explicit private metadata disclosure required')
    # The stage is fixed, no shell is used, every value is a separate
    # --flag=value token. No profile value is an operation or flag.
    argv = [stage.route, operation]
    # Canonical JSON sorts object keys. Use the same explicit order for
    # in-memory profiles and profiles loaded from retained bytes.
    for name in sorted(value['bindings']):
        argv.append(name + '=' + str(value['bindings'][name]))
    for name in FRESH_FIELDS:
        if name not in checked:
            continue
        scalar = checked[name]
        if isinstance(scalar, list):
            argv.extend(name + '=' + element for element in scalar)
        else:
            argv.append(name + '=' + str(scalar))
    argv.append('--confirm-local')
    if show_private_json:
        argv.append('--show-private-json')
    return argv


def _read_profile(path, expected):
    path = Path(_path(str(path)))
    raw, value = reviewop._read(path, expected, MAX_BYTES)
    return raw, validate(value, expected)


def run(path, expected, operation, fresh, *, confirmed=False, show_private_json=False):
    path = Path(_path(str(path)))
    raw, value = _read_profile(path, expected)
    argv = invocation(value, expected, operation, fresh, confirmed=confirmed,
                      show_private_json=show_private_json)
    source_fields = fields(value['stage'])
    source_paths = [Path(binding) for name, binding in value['bindings'].items()
                    if source_fields[name].kind == 'path']
    fresh_paths = [Path(binding) for name, binding in fresh.items() if FRESH_FIELDS[name].kind == 'path']
    # Preserve the profile file itself outside every source or output
    # population. The downstream operator still checks all its own
    # exact input/output relationships and source digests.
    for other in [*source_paths, *fresh_paths]:
        operator._separate([path, other])
    reviewop._repeat(path, raw, MAX_BYTES)
    try:
        return dispatcher.main(argv)
    finally:
        reviewop._repeat(path, raw, MAX_BYTES)


def create_preview(stage, input_path, input_pin, *, confirmed=False, target=None):
    require(confirmed is True, 'Explicit local private profile authoring required')
    input_path = Path(_path(str(input_path)))
    if target is not None:
        operator._separate([input_path, Path(_path(str(target)))])
    raw, supplied = reviewop._read(input_path, input_pin, MAX_BYTES)
    result = profile(stage, _input(supplied, input_pin, stage, fields(stage)))
    protected = [input_path, *([Path(target)] if target is not None else [])]
    source_fields = fields(stage)
    for name, binding in result['bindings'].items():
        if source_fields[name].kind == 'path':
            for other in protected:
                operator._separate([other, Path(binding)])
    reviewop._repeat(input_path, raw, MAX_BYTES)
    return result


def extend_preview(parent_path, parent_pin, stage, input_path, input_pin, *, confirmed=False, target=None):
    require(confirmed is True, 'Explicit local private profile extension required')
    parent_path, input_path = Path(_path(str(parent_path))), Path(_path(str(input_path)))
    protected = [parent_path, input_path, *([Path(_path(str(target)))] if target is not None else [])]
    operator._separate(protected)
    parent_raw, parent = _read_profile(parent_path, parent_pin)
    raw, supplied = reviewop._read(input_path, input_pin, MAX_BYTES)
    additions = _input(supplied, input_pin, stage, set(fields(stage))-set(fields(parent['stage'])))
    result = extend(parent, parent_pin, stage, additions)
    source_fields = fields(stage)
    for name, binding in result['bindings'].items():
        if source_fields[name].kind == 'path':
            for other in protected:
                operator._separate([other, Path(binding)])
    reviewop._repeat(parent_path, parent_raw, MAX_BYTES)
    reviewop._repeat(input_path, raw, MAX_BYTES)
    return result


def retain(preview, args, *, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact profile preview required')
    target = Path(_path(str(target)))
    value = preview(*args, confirmed=True, target=target)
    require(digest(value) == expected, 'Original exact source profile preview changed')
    raw = canonical(value)
    if not verify:
        operator._save(target, raw, MAX_BYTES)
    reviewop._repeat(target, raw, MAX_BYTES)
    return value


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # Argument parser diagnostics can echo private paths or values.
        self.exit(2, 'Invalid private source profile arguments; use --help.\n')


def _fresh_flags(p):
    for name, field in FRESH_FIELDS.items():
        if field.kind in ('request_aliases', 'question_aliases', 'comparison_claim_aliases'):
            p.add_argument(name, action='append')
        elif field.kind in ('positive_int', 'offset', 'page_limit'):
            p.add_argument(name, type=int)
        else:
            p.add_argument(name)


def _fresh_arguments(a):
    values = {}
    for name in FRESH_FIELDS:
        value = getattr(a, name[2:].replace('-', '_'))
        if value is not None:
            values[name] = value
    return values


def main(argv=None):
    parser = _Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=_Parser)
    p = sub.add_parser('schema', allow_abbrev=False)
    p.add_argument('--stage', choices=tuple(STAGES), required=True)
    p = sub.add_parser('describe', allow_abbrev=False)
    p.add_argument('--profile', type=Path, required=True)
    p.add_argument('--profile-sha256', required=True)
    p.add_argument('--confirm-local', action='store_true', required=True)
    p = sub.add_parser('run', allow_abbrev=False)
    p.add_argument('--profile', type=Path, required=True)
    p.add_argument('--profile-sha256', required=True)
    p.add_argument('--local-operation', required=True)
    p.add_argument('--confirm-local', action='store_true', required=True)
    p.add_argument('--show-private-json', action='store_true')
    _fresh_flags(p)
    for family in ('create', 'extend'):
        for operation in ('preview', 'export', 'verify'):
            p = sub.add_parser(family+'-'+operation, allow_abbrev=False)
            p.add_argument('--stage', choices=tuple(STAGES), required=True)
            p.add_argument('--bindings', type=Path, required=True)
            p.add_argument('--bindings-sha256', required=True)
            p.add_argument('--confirm-local', action='store_true', required=True)
            if family == 'extend':
                p.add_argument('--parent-profile', type=Path, required=True)
                p.add_argument('--parent-profile-sha256', required=True)
            if operation != 'preview':
                p.add_argument('--output', type=Path, required=True)
                p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        if a.operation == 'schema':
            print(canonical(schema(a.stage)).decode('ascii'))
        elif a.operation == 'describe':
            _, value = _read_profile(a.profile, a.profile_sha256)
            print(canonical(describe(value, a.profile_sha256)).decode('ascii'))
        elif a.operation == 'run':
            return run(a.profile, a.profile_sha256, a.local_operation, _fresh_arguments(a),
                       confirmed=a.confirm_local, show_private_json=a.show_private_json)
        else:
            family, operation = a.operation.split('-')
            preview = create_preview if family == 'create' else extend_preview
            args = (a.stage, a.bindings, a.bindings_sha256)
            if family == 'extend':
                args = (a.parent_profile, a.parent_profile_sha256, *args)
            value = (preview(*args, confirmed=True) if operation == 'preview'
                     else retain(preview, args, target=a.output, expected=a.expected_sha256,
                                 verify=operation == 'verify', confirmed=True))
            print(digest(value))
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private source profile refused; inspect exact stage, binding and fresh operation contracts.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
