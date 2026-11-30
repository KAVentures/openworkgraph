"""Operate exact selected release fact coverage through retained follow-up work."""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_plan as planning
from . import task_context_pilot_delivery_advisory_investigation_evidence as intake
from . import task_context_pilot_delivery_advisory_investigation_acceptance as acceptance
from . import task_context_pilot_delivery_advisory_investigation_release_handoff as handoff
from . import task_context_pilot_delivery_advisory_investigation_release_decision as decision
from . import task_context_pilot_delivery_advisory_investigation_release_plan_operator as cli
from . import task_context_pilot_delivery_advisory_investigation_release_followup_coverage as coverage
from . import task_context_pilot_workspace_review as output

require = ab.require
canonical = coverage.canonical


def _source(value, length, message):
    require(isinstance(value, (tuple, list)) and len(value) == length and ab.pin(value[-1]), message)
    return value


def _logical(path, expected, field, limit):
    require(ab.pin(expected), 'Independent retained report digest required')
    raw = batch._private_bytes(path, limit)
    value = collector.decode(raw)
    require(isinstance(value, dict) and value.get(field) == expected
            and coverage.digest({key: item for key, item in value.items() if key != field}) == expected
            and canonical(value) == raw, 'Retained follow-up source report differs')
    return raw, value


def _scope(plan_source, evidence_source, acceptance_source, target):
    plan_args, plan_path, plan_pin = _source(plan_source, 3, 'Complete retained follow-up plan required')
    require(isinstance(plan_args, (tuple, list)) and len(plan_args) == 5,
            'Complete original follow-up plan custody required')
    operator._release_args(plan_args[0])
    if evidence_source is not None:
        evidence_args, evidence_path, evidence_pin = _source(
            evidence_source, 3, 'Complete retained follow-up evidence required')
        require(isinstance(evidence_args, (tuple, list)) and len(evidence_args) == 7
                and tuple(evidence_args[:3]) == tuple(plan_source),
                'Retained evidence must use exact original follow-up plan source')
    if acceptance_source is not None:
        require(evidence_source is not None, 'Retained follow-up acceptance requires retained evidence')
        acceptance_args, acceptance_path, acceptance_pin = _source(
            acceptance_source, 3, 'Complete retained follow-up acceptance required')
        require(isinstance(acceptance_args, (tuple, list)) and len(acceptance_args) == 5
                and tuple(acceptance_args[:3]) == tuple(evidence_source),
                'Retained acceptance must use exact original follow-up evidence source')
    # The latest available stage already independently reproduces all
    # upstream stages. Do not separately re-run each nested verification.
    if acceptance_source is not None:
        args, path, pin = acceptance_source
        candidates = output.OutputTargets(path, *((target,) if target is not None else ()))
        original = operator._acceptance(*args, target=candidates)
        operator._report(path, pin, original, acceptance.PIN)
    elif evidence_source is not None:
        operator._evidence_retained(evidence_source[0], evidence_source[1], evidence_source[2], target)
    else:
        operator._plan_retained(plan_args, plan_path, plan_pin, target)


def _material(plan_source, evidence_source, acceptance_source, target=None):
    _scope(plan_source, evidence_source, acceptance_source, target)
    plan_args, plan_path, plan_pin = plan_source
    params = operator._release_args(plan_args[0])
    returned_args, return_path, return_pin, _, _ = params
    bundle, custody_pin = returned_args[3:5]
    bundle = Path(bundle)
    requests = [
        (bundle / handoff.CUSTODY_FILE, custody_pin, handoff.PIN, handoff.MAX_REPORT_BYTES),
        (return_path, return_pin, handoff.RETURN_PIN, handoff.MAX_REPORT_BYTES),
        (plan_args[1], plan_args[2], decision.PIN, decision.MAX_REPORT_BYTES),
        (plan_path, plan_pin, planning.PIN, operator.MAX_REPORT),
    ]
    if evidence_source is not None:
        requests.append((evidence_source[1], evidence_source[2], intake.PIN, operator.MAX_REPORT))
    if acceptance_source is not None:
        requests.append((acceptance_source[1], acceptance_source[2], acceptance.PIN, operator.MAX_REPORT))
    retained = [_logical(*row) for row in requests]
    values = [row[1] for row in retained]
    request_path = bundle / handoff.REQUEST_FILE
    raw = batch._private_bytes(request_path, handoff.MAX_REQUEST_BYTES)
    custody, returned, decisions, plan = values[:4]
    evidence = values[4] if evidence_source is not None else None
    review = values[5] if acceptance_source is not None else None
    result = coverage.project(
        raw, custody, custody_pin, returned, return_pin, decisions, plan_args[2], plan, plan_pin,
        evidence, evidence_source[2] if evidence_source is not None else None,
        review, acceptance_source[2] if acceptance_source is not None else None)
    require([_logical(*row) for row in requests] == retained
            and batch._private_bytes(request_path, handoff.MAX_REQUEST_BYTES) == raw,
            'Original retained release follow-up inputs changed during inspection')
    return result


def preview(plan_source, evidence_source=None, acceptance_source=None, *, confirmed=False):
    require(confirmed is True, 'Explicit private release follow-up coverage inspection required')
    return _material(plan_source, evidence_source, acceptance_source)


def export(plan_source, evidence_source, acceptance_source, target, expected, *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent release follow-up preview required')
    result = _material(plan_source, evidence_source, acceptance_source, target=Path(target))
    require(result[coverage.PIN] == expected, 'Original release follow-up preview changed')
    operator._save(target, canonical(result), coverage.MAX_REPORT_BYTES)
    return result


def verify(plan_source, evidence_source, acceptance_source, target, expected, *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent release follow-up report digest required')
    result = _material(plan_source, evidence_source, acceptance_source, target=Path(target))
    require(result[coverage.PIN] == expected
            and batch._private_bytes(target, coverage.MAX_REPORT_BYTES) == canonical(result),
            'Retained release follow-up coverage differs from exact recomputation')
    return result


def _flags(p, stage):
    cli._flags(p, stage, False)
    names = {'plan': 'followup-investigation-plan-report',
             'evidence': 'followup-investigation-evidence-report',
             'acceptance': 'followup-acceptance-report'}
    name = names[stage]
    p.add_argument('--' + name, type=Path, required=True)
    p.add_argument('--' + name + '-sha256', required=True)


def _args(a, stage):
    args = cli._args(a, stage, False)
    if stage == 'plan':
        return (args, a.followup_investigation_plan_report,
                a.followup_investigation_plan_report_sha256), None, None
    if stage == 'evidence':
        return tuple(args[:3]), (args, a.followup_investigation_evidence_report,
                                 a.followup_investigation_evidence_report_sha256), None
    evidence_source = tuple(args[:3])
    return tuple(evidence_source[0][:3]), evidence_source, (
        args, a.followup_acceptance_report, a.followup_acceptance_report_sha256)


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for stage in operator.STAGES:
        for action in ('preview', 'export', 'verify'):
            p = sub.add_parser(stage + '-' + action)
            p.set_defaults(stage=stage, action=action)
            _flags(p, stage)
            if action == 'preview':
                p.add_argument('--show-private-json', action='store_true')
            else:
                p.add_argument('--output', type=Path, required=True)
                p.add_argument('--expected-sha256', required=True)
    return parser


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    try:
        args = _args(a, a.stage)
        operation = {'preview': preview, 'export': export, 'verify': verify}[a.action]
        if a.action != 'preview':
            args = (*args, a.output, a.expected_sha256)
        result = operation(*args, confirmed=True)
        if a.action == 'preview' and a.show_private_json:
            print(canonical(result).decode('ascii'))
        else:
            print(result[coverage.PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Release follow-up coverage refused; inspect exact source and retained stage custody.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
