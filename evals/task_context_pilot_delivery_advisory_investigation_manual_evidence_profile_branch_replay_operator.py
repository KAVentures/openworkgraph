"""Pinned private replay bindings for the branch evidence journey.

This deliberately uses a different format from source-binding profiles:
the branch comparison consumes a source-profile tree, so storing its
own replay bindings inside that tree would create an invalid dependency.
Replay bindings store required input paths, digests, exact selection
ordinals and budgets only. The stage is allowlisted; the operation,
output, page parameters, confirmation controls and disclosure choice
must be supplied fresh on every invocation. No shell is used.
"""
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path

from . import advisory_investigation as dispatcher
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-private-branch-replay-bindings.v1'
INPUT = 'openworkgraph.delivery-advisory-private-branch-replay-input.v1'
MAX_BYTES = 512 * 1024
MAX_FIELDS = 128
MODULE = 'evals.task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_'
ROUTE = 'manual-evidence-profile-branch-'
SHOW = '--show-private-json'
BASE_CONFIRM = ('--confirm-local',)
MATERIAL_CONFIRM = (*BASE_CONFIRM, '--confirm-private-material-retention')
EXCERPT_CONFIRM = (*MATERIAL_CONFIRM, '--confirm-local-text-selection')
MASK_CONFIRM = (*EXCERPT_CONFIRM, '--confirm-local-mask-choices')
HANDOFF_CONFIRM = (*MASK_CONFIRM, '--confirm-local-analysis-handoff')
RETURN_CONFIRM = (*HANDOFF_CONFIRM, '--confirm-local-untrusted-response')
REVIEW_CONFIRM = (*RETURN_CONFIRM, '--confirm-local-human-analysis-review')
PROVENANCE_CONFIRM = (*RETURN_CONFIRM, '--confirm-local-quote-provenance')
INSPECTION_CONFIRM = (*PROVENANCE_CONFIRM, '--confirm-local-quote-inspection')
CONTEXT_CONFIRM = (*INSPECTION_CONFIRM, '--confirm-local-quote-context-retention')
CONTEXT_REVIEW_CONFIRM = (*CONTEXT_CONFIRM, '--confirm-local-quote-context-review')
LEDGER_CONFIRM = '--confirm-local-review-ledger'
DASHBOARD_CONFIRM = '--confirm-local-review-ledger-dashboard'
CONFIRMATIONS = (*REVIEW_CONFIRM, LEDGER_CONFIRM, DASHBOARD_CONFIRM, '--confirm-local-quote-context-review-authoring', '--confirm-local-quote-context-review', '--confirm-local-quote-provenance', '--confirm-local-quote-inspection',
                 '--confirm-local-quote-context-retention',
                 '--confirm-local-quote-inspection-authoring', '--confirm-local-excerpt-authoring',
                 '--confirm-local-mask-authoring', '--confirm-local-analysis-authoring')
FALSE_FIELDS = ('source_artifacts_verified_by_binding_authoring', 'operation_stored',
                'output_destination_stored', 'confirmation_stored', 'disclosure_permission_stored',
                'source_profile_tree_member', 'execution_authorized')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


@dataclass(frozen=True)
class Field:
    name: str
    kind: str


@dataclass(frozen=True)
class Stage:
    route: str
    module: str
    builder: str
    confirmations: tuple
    operations: tuple
    page_pin_flag: str = ''
    families: tuple = ()
    extra_fields: tuple = ()


def _stage(suffix, module_suffix, controls, *, operations=('preview', 'export', 'verify'),
           page_pin='', families=(), extra=()):
    if page_pin:
        operations = (*operations, 'page')
    return Stage(ROUTE + suffix, MODULE + module_suffix + '_operator', '_flags',
                 controls, operations, page_pin, families, extra)


def _path_pair(flag, digest_flag):
    return (Field(flag, 'path'), Field(digest_flag, 'pin'))


def _ledger_stage(mode, controls, contexts=False, combined=False):
    families = ('claims', 'citations', 'evidence', 'sources')
    if contexts:
        families = (*families, 'contexts')
    if combined:
        families = (*families, 'claim_context_disposition_counts')
    return Stage(
        ROUTE + 'review-ledger', MODULE + 'review_ledger_operator',
        '_' + mode.replace('-', '_') + '_flags', (*controls, LEDGER_CONFIRM),
        tuple(mode + '-' + operation for operation in ('preview', 'export', 'verify', 'page')),
        '--review-ledger-sha256', families)


def _ledger_dashboard_stage(mode, controls):
    return Stage(
        ROUTE + 'review-ledger-dashboard', MODULE + 'review_ledger_dashboard_operator',
        '_' + mode.replace('-', '_') + '_flags', (*controls, LEDGER_CONFIRM, DASHBOARD_CONFIRM),
        tuple(mode + '-' + operation for operation in ('preview', 'export', 'verify')))


STAGES = {
    'review-ledger-dashboard-baseline': _ledger_dashboard_stage('baseline', PROVENANCE_CONFIRM),
    'review-ledger-dashboard-claims': _ledger_dashboard_stage(
        'claims', (*PROVENANCE_CONFIRM, '--confirm-local-human-analysis-review')),
    'review-ledger-dashboard-selection': _ledger_dashboard_stage('selection', INSPECTION_CONFIRM),
    'review-ledger-dashboard-claim-selection': _ledger_dashboard_stage(
        'claim-selection', (*INSPECTION_CONFIRM, '--confirm-local-human-analysis-review')),
    'review-ledger-dashboard-contexts': _ledger_dashboard_stage('contexts', CONTEXT_REVIEW_CONFIRM),
    'review-ledger-dashboard-combined': _ledger_dashboard_stage(
        'combined', (*CONTEXT_REVIEW_CONFIRM, '--confirm-local-human-analysis-review')),
    'review-ledger-baseline': _ledger_stage('baseline', PROVENANCE_CONFIRM),
    'review-ledger-claims': _ledger_stage(
        'claims', (*PROVENANCE_CONFIRM, '--confirm-local-human-analysis-review')),
    'review-ledger-selection': _ledger_stage('selection', INSPECTION_CONFIRM),
    'review-ledger-claim-selection': _ledger_stage(
        'claim-selection', (*INSPECTION_CONFIRM, '--confirm-local-human-analysis-review')),
    'review-ledger-contexts': _ledger_stage('contexts', CONTEXT_REVIEW_CONFIRM, contexts=True),
    'review-ledger-combined': _ledger_stage(
        'combined', (*CONTEXT_REVIEW_CONFIRM, '--confirm-local-human-analysis-review'),
        contexts=True, combined=True),
    'material': _stage('material', 'material', MATERIAL_CONFIRM,
                       page_pin='--material-package-sha256', families=('requests', 'artifacts')),
    'excerpt': _stage('excerpt', 'excerpt', EXCERPT_CONFIRM,
                      page_pin='--excerpt-package-sha256', families=('artifacts', 'excerpts')),
    'excerpt-workbench': _stage('excerpt-workbench', 'material',
                                (*MATERIAL_CONFIRM, '--confirm-local-excerpt-authoring'),
                                extra=(*_path_pair('--retained-material-package', '--material-package-sha256'),
                                       Field('--max-excerpt-workbench-bytes', 'positive_int'))),
    'mask': _stage('mask', 'mask', MASK_CONFIRM, page_pin='--mask-package-sha256'),
    'mask-workbench': _stage('mask-workbench', 'excerpt',
                             (*EXCERPT_CONFIRM, '--confirm-local-mask-authoring'),
                             extra=(*_path_pair('--retained-excerpt-package', '--excerpt-package-sha256'),
                                    Field('--max-mask-workbench-bytes', 'positive_int'))),
    'analysis-handoff': _stage('analysis-handoff', 'analysis_handoff', HANDOFF_CONFIRM),
    'analysis-workbench': _stage('analysis-workbench', 'mask',
                                 (*MASK_CONFIRM, '--confirm-local-analysis-authoring'),
                                 extra=(*_path_pair('--retained-mask-package', '--mask-package-sha256'),
                                        Field('--max-analysis-workbench-bytes', 'positive_int'))),
    'analysis-return': _stage('analysis-return', 'analysis_return', RETURN_CONFIRM,
                               page_pin='--analysis-return-sha256', families=('claims', 'evidence')),
    'quote-provenance': _stage('quote-provenance', 'analysis_return', PROVENANCE_CONFIRM,
                              page_pin='--quote-provenance-sha256',
                              families=('claims', 'citations', 'evidence', 'source_coverage', 'candidate_coverage'),
                              extra=(*_path_pair('--retained-analysis-return', '--analysis-return-sha256'),
                                     Field('--occurrence-limit', 'occurrence_limit'))),
    'quote-inspection-roster': Stage(
        ROUTE + 'quote-inspection', MODULE + 'quote_provenance_operator', '_flags',
        INSPECTION_CONFIRM, ('roster-preview', 'roster-export', 'roster-verify', 'roster-page'),
        '--inspection-sha256', (), _path_pair('--retained-quote-provenance', '--quote-provenance-sha256')),
    'quote-inspection-result': Stage(
        ROUTE + 'quote-inspection', MODULE + 'quote_provenance_operator', '_flags',
        INSPECTION_CONFIRM, ('result-preview', 'result-export', 'result-verify', 'result-page'),
        '--inspection-sha256', ('claims', 'citations', 'evidence', 'source_coverage', 'candidate_coverage'),
        (*_path_pair('--retained-quote-provenance', '--quote-provenance-sha256'),
         *_path_pair('--quote-inspection-choices', '--quote-inspection-choices-sha256'))),
    'quote-context-review-workbench': _stage(
        'quote-context-review-workbench', 'quote_context',
        (*CONTEXT_CONFIRM, '--confirm-local-quote-context-review-authoring'),
        extra=(*_path_pair('--retained-quote-context-packet', '--quote-context-packet-sha256'),
               Field('--max-quote-context-review-workbench-bytes', 'positive_int'))),
    'quote-context-review-roster': Stage(
        ROUTE + 'quote-context-review', MODULE + 'quote_context_operator', '_flags',
        CONTEXT_REVIEW_CONFIRM, ('roster-preview', 'roster-export', 'roster-verify', 'roster-page'),
        '--context-review-sha256', (),
        _path_pair('--retained-quote-context-packet', '--quote-context-packet-sha256')),
    'quote-context-review-result': Stage(
        ROUTE + 'quote-context-review', MODULE + 'quote_context_operator', '_flags',
        CONTEXT_REVIEW_CONFIRM, ('result-preview', 'result-export', 'result-verify', 'result-page'),
        '--context-review-sha256', ('claims', 'citations', 'evidence', 'rows', 'context_kinds'),
        (*_path_pair('--retained-quote-context-packet', '--quote-context-packet-sha256'),
         *_path_pair('--quote-context-review-choices', '--quote-context-review-choices-sha256'))),
    'quote-context': _stage('quote-context', 'quote_context', CONTEXT_CONFIRM,
                            page_pin='--quote-inspection-packet-sha256',
                            families=('claims', 'citations', 'evidence', 'contexts')),
    'quote-inspection-workbench': _stage(
        'quote-inspection-workbench', 'quote_provenance',
        (*PROVENANCE_CONFIRM, '--confirm-local-quote-inspection-authoring'),
        extra=(*_path_pair('--retained-quote-provenance', '--quote-provenance-sha256'),
               Field('--max-quote-inspection-workbench-bytes', 'positive_int'))),
    'analysis-review-roster': Stage(
        ROUTE + 'analysis-review', MODULE + 'analysis_return_operator', '_flags',
        REVIEW_CONFIRM, ('roster-preview', 'roster-export', 'roster-verify', 'roster-page'),
        '--review-sha256', (), _path_pair('--retained-analysis-return', '--analysis-return-sha256')),
    'analysis-review-result': Stage(
        ROUTE + 'analysis-review', MODULE + 'analysis_return_operator', '_flags',
        REVIEW_CONFIRM, ('result-preview', 'result-export', 'result-verify', 'result-page'),
        '--review-sha256', (), (*_path_pair('--retained-analysis-return', '--analysis-return-sha256'),
                              *_path_pair('--human-analysis-choices', '--human-analysis-choices-sha256'))),
}


class _Collector:
    """Fail closed on any new or ambiguous required argument shape."""
    def __init__(self):
        self.fields = {}
        self.controls = set()

    def add_argument(self, *names, **kwargs):
        require(len(names) == 1 and type(names[0]) is str and names[0].startswith('--'),
                'Unexpected private replay argument definition')
        name = names[0]
        require(name not in self.fields and name not in self.controls,
                'Duplicate private replay argument definition')
        if name == SHOW:
            require(kwargs == {'action': 'store_true'}, 'Unexpected private JSON disclosure contract')
            self.controls.add(name)
            return
        if name in CONFIRMATIONS:
            require(kwargs == {'action': 'store_true', 'required': True},
                    'Unexpected fresh confirmation contract')
            self.controls.add(name)
            return
        if name == '--candidate-context-bytes-per-side':
            require(kwargs == {'type': int, 'required': True}, 'Unexpected candidate context budget contract')
            self.fields[name] = Field(name, 'context_bytes')
            return
        if name == '--occurrence-limit':
            require(kwargs == {'type': int, 'required': True}, 'Unexpected occurrence limit contract')
            self.fields[name] = Field(name, 'occurrence_limit')
            return
        if name == '--profile-ordinal':
            require(kwargs == {'action': 'append', 'type': int, 'required': True},
                    'Unexpected explicit profile selection contract')
            self.fields[name] = Field(name, 'profile_ordinals')
            return
        require(kwargs.get('required') is True and set(kwargs) <= {'type', 'required'},
                'Only explicit required scalar replay bindings supported')
        scalar = kwargs.get('type')
        if scalar is Path:
            field = Field(name, 'path')
        elif scalar is int and name.startswith('--max-'):
            field = Field(name, 'positive_int')
        elif scalar in (None, str) and name.endswith('-sha256'):
            field = Field(name, 'pin')
        else:
            raise ValueError('Unsupported new private replay binding shape')
        self.fields[name] = field


def fields(stage):
    require(type(stage) is str and stage in STAGES, 'Explicit allowlisted private replay stage required')
    spec = STAGES[stage]
    collector = _Collector()
    getattr(import_module(spec.module), spec.builder)(collector)
    # Workbench and human review routes extend their shared input flags
    # inside main(). The additional source fields and confirmation are
    # enumerated here explicitly; no dynamic CLI action is accepted.
    expected = set(spec.confirmations) | {SHOW}
    missing = expected - collector.controls
    require(collector.controls <= expected
            and missing <= ({spec.confirmations[-1]} if spec.extra_fields else set()),
            'Exact existing fresh confirmation contract required')
    for field in spec.extra_fields:
        require(field.name not in collector.fields and field.name not in expected,
                'Duplicate explicit private replay source field')
        collector.fields[field.name] = field
    require(1 <= len(collector.fields) <= MAX_FIELDS
            and not set(collector.fields) & expected,
            'Exact bounded private replay binding contract required')
    return collector.fields


def _scalar(field, value):
    if field.kind == 'path':
        return profile._path(value)
    if field.kind == 'pin':
        require(matrix.pin(value), 'Independently retained exact source digest required')
        return value
    if field.kind == 'positive_int':
        return matrix.integer(value, 1, profile.MAX_LIMIT)
    if field.kind == 'context_bytes':
        return matrix.integer(value, 0, 512)
    if field.kind == 'occurrence_limit':
        return matrix.integer(value, 1, 16)
    if field.kind == 'profile_ordinals':
        require(isinstance(value, list) and 2 <= len(value) <= 16,
                'Explicit bounded branch profile selection required')
        selected = [matrix.integer(ordinal, 1, 64) for ordinal in value]
        require(selected == sorted(set(selected)), 'Distinct selected profile ordinals in retained order required')
        return selected
    raise ValueError('Unsupported private replay binding kind')


def _bindings(stage, value):
    spec = fields(stage)
    require(type(value) is dict and set(value) == set(spec),
            'Exact source binding keys required; no missing, extra or authority flags')
    return {name: _scalar(field, value[name]) for name, field in spec.items()}


def input_value(stage, bindings):
    value = {'format': INPUT, 'stage': stage, 'bindings': _bindings(stage, bindings)}
    require(len(canonical(value)) <= MAX_BYTES, 'Private replay input exceeds byte budget')
    return value


def binding_value(stage, bindings):
    value = {'format': FORMAT, 'stage': stage, 'bindings': _bindings(stage, bindings),
             **dict.fromkeys(FALSE_FIELDS, False)}
    require(len(canonical(value)) <= MAX_BYTES, 'Private replay bindings exceed byte budget')
    return value


def validate(value, expected):
    matrix.exact(value, ('format', 'stage', 'bindings', *FALSE_FIELDS))
    require(matrix.pin(expected) and digest(value) == expected
            and value['format'] == FORMAT
            and binding_value(value['stage'], value['bindings']) == value,
            'Exact independently retained nonauthorizing private replay bindings required')
    return value


def _input(value, expected, stage):
    matrix.exact(value, ('format', 'stage', 'bindings'))
    require(matrix.pin(expected) and digest(value) == expected
            and value['format'] == INPUT and value['stage'] == stage
            and input_value(stage, value['bindings']) == value,
            'Exact independently retained private replay input required')
    return value['bindings']


def schema(stage):
    spec = fields(stage)
    definition = STAGES[stage]
    operations = {}
    for operation in definition.operations:
        retention = operation.endswith('export') or operation.endswith('verify')
        paging = operation.endswith('page')
        operations[operation] = {
            'required_fresh_flags': (
                ['--output', '--expected-sha256'] if retention else
                ['--page-pin', *(['--family'] if definition.families else [])] if paging else []),
            'optional_fresh_flags': ['--offset', '--limit'] if paging else [],
            'explicit_private_json_required': paging,
        }
    return {
        'stage': stage,
        'source_fields': [{'flag': field.name, 'kind': field.kind} for field in spec.values()],
        'source_binding_count': len(spec),
        'fresh_confirmation_flags': list(definition.confirmations),
        'operations': operations,
        'allowed_page_families': list(definition.families),
        **dict.fromkeys(FALSE_FIELDS, False),
    }


def describe(value, expected):
    validate(value, expected)
    stage = value['stage']
    definition = STAGES[stage]
    return {
        'private_replay_binding_bytes_sha256': expected,
        'stage': stage,
        'source_binding_count': len(value['bindings']),
        'allowed_operations': list(definition.operations),
        'fresh_confirmation_flags': list(definition.confirmations),
        'source_values_not_printed': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }


def invocation(value, expected, operation, fresh, *, confirmations=(), show_private_json=False):
    validate(value, expected)
    stage = STAGES[value['stage']]
    require(type(operation) is str and operation in stage.operations
            and type(show_private_json) is bool,
            'Explicit fresh allowlisted local operation required')
    require(isinstance(confirmations, (list, tuple))
            and all(type(flag) is str and flag in stage.confirmations for flag in confirmations)
            and len(confirmations) == len(set(confirmations))
            and set(confirmations) == set(stage.confirmations),
            'Every required local confirmation must be supplied fresh and explicitly')
    require(type(fresh) is dict, 'Explicit fresh operation parameters required')
    retention = operation.endswith('export') or operation.endswith('verify')
    paging = operation.endswith('page')
    required = {'--output', '--expected-sha256'} if retention else set()
    optional = set()
    if paging:
        require(show_private_json and stage.page_pin_flag,
                'Explicit fresh private metadata disclosure required for pages')
        required = {'--page-pin'} | ({'--family'} if stage.families else set())
        optional = {'--offset', '--limit'}
    require(required <= set(fresh) <= required | optional
            and not set(fresh) & set(value['bindings']),
            'Missing or unexpected fresh controls; stored sources cannot be overridden')
    argv = [stage.route, operation]
    for name in sorted(value['bindings']):
        binding = value['bindings'][name]
        if isinstance(binding, list):
            argv.extend(name + '=' + str(item) for item in binding)
        else:
            argv.append(name + '=' + str(binding))
    if retention:
        output = profile._path(fresh['--output'])
        require(matrix.pin(fresh['--expected-sha256']), 'Independent fresh output preview digest required')
        argv.extend(('--output=' + output, '--expected-sha256=' + fresh['--expected-sha256']))
    if paging:
        require(matrix.pin(fresh['--page-pin']), 'Independent fresh page digest required')
        argv.append(stage.page_pin_flag + '=' + fresh['--page-pin'])
        if stage.families:
            require(type(fresh['--family']) is str and fresh['--family'] in stage.families,
                    'Page family must belong to this exact private replay operation')
            argv.append('--family=' + fresh['--family'])
        if '--offset' in fresh:
            argv.append('--offset=' + str(matrix.integer(fresh['--offset'], 0, 1000000)))
        if '--limit' in fresh:
            argv.append('--limit=' + str(matrix.integer(fresh['--limit'], 1, 100)))
    argv.extend(stage.confirmations)
    if show_private_json:
        argv.append(SHOW)
    return argv


def _read(path, expected):
    path = Path(profile._path(str(path)))
    raw, value = reviewop._read(path, expected, MAX_BYTES)
    return raw, validate(value, expected)


def _protect(value, protected):
    spec = fields(value['stage'])
    operator._separate(protected)
    for name, binding in value['bindings'].items():
        if spec[name].kind == 'path':
            for other in protected:
                operator._separate([Path(binding), other])


def run(path, expected, operation, fresh, *, confirmations=(), show_private_json=False):
    path = Path(profile._path(str(path)))
    raw, value = _read(path, expected)
    argv = invocation(value, expected, operation, fresh, confirmations=confirmations,
                      show_private_json=show_private_json)
    protected = [path]
    if '--output' in fresh:
        protected.append(Path(profile._path(fresh['--output'])))
    _protect(value, protected)
    reviewop._repeat(path, raw, MAX_BYTES)
    try:
        # The route and operation are fixed allowlist entries. No shell,
        # provider execution, command substitution or automatic confirmation.
        return dispatcher.main(argv)
    finally:
        reviewop._repeat(path, raw, MAX_BYTES)


def create_preview(stage, input_path, input_pin, *, confirmed=False, target=None):
    require(confirmed is True, 'Explicit private local replay authoring required')
    input_path = Path(profile._path(str(input_path)))
    raw, value = reviewop._read(input_path, input_pin, MAX_BYTES)
    result = binding_value(stage, _input(value, input_pin, stage))
    protected = [input_path] + ([Path(profile._path(str(target)))] if target is not None else [])
    _protect(result, protected)
    reviewop._repeat(input_path, raw, MAX_BYTES)
    return result


def retain(stage, input_path, input_pin, *, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected),
            'Explicit private replay authoring and independent preview digest required')
    target = Path(profile._path(str(target)))
    value = create_preview(stage, input_path, input_pin, confirmed=True, target=target)
    require(digest(value) == expected, 'Original exact private replay preview changed')
    raw = canonical(value)
    if not verify:
        operator._save(target, raw, MAX_BYTES)
    reviewop._repeat(target, raw, MAX_BYTES)
    return value


def main(argv=None):
    parser = profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=profile._Parser)
    p = sub.add_parser('schema', allow_abbrev=False)
    p.add_argument('--stage', choices=tuple(STAGES), required=True)
    for operation in ('describe', 'run'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--replay-bindings', type=Path, required=True)
        p.add_argument('--replay-bindings-sha256', required=True)
        if operation == 'describe':
            p.add_argument('--confirm-local', action='store_true', required=True)
        else:
            p.add_argument('--local-operation', required=True)
            p.add_argument('--confirm-control', action='append', required=True)
            p.add_argument('--show-private-json', action='store_true')
            p.add_argument('--output')
            p.add_argument('--expected-sha256')
            p.add_argument('--page-pin')
            p.add_argument('--family')
            p.add_argument('--offset', type=int)
            p.add_argument('--limit', type=int)
    for operation in ('preview', 'export', 'verify'):
        p = sub.add_parser('create-' + operation, allow_abbrev=False)
        p.add_argument('--stage', choices=tuple(STAGES), required=True)
        p.add_argument('--bindings-input', type=Path, required=True)
        p.add_argument('--bindings-input-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        if a.operation == 'schema':
            print(canonical(schema(a.stage)).decode('ascii'))
        elif a.operation == 'describe':
            _, value = _read(a.replay_bindings, a.replay_bindings_sha256)
            print(canonical(describe(value, a.replay_bindings_sha256)).decode('ascii'))
        elif a.operation == 'run':
            fresh = {flag: getattr(a, flag[2:].replace('-', '_'))
                     for flag in ('--output', '--expected-sha256', '--page-pin', '--family', '--offset', '--limit')
                     if getattr(a, flag[2:].replace('-', '_')) is not None}
            return run(a.replay_bindings, a.replay_bindings_sha256, a.local_operation, fresh,
                       confirmations=a.confirm_control, show_private_json=a.show_private_json)
        else:
            operation = a.operation.split('-')[1]
            args = (a.stage, a.bindings_input, a.bindings_input_sha256)
            value = (create_preview(*args, confirmed=True) if operation == 'preview'
                     else retain(*args, target=a.output, expected=a.expected_sha256,
                                 verify=operation == 'verify', confirmed=True))
            print(digest(value))
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private branch replay refused; inspect exact bindings and fresh operation controls.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
