"""Query bounded investigation status from independently verified retained artifacts."""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_status as status
from . import task_context_pilot_workspace_review as output

require = ab.require


def _values(plan_args, plan_path, plan_pin, evidence_source, acceptance_source,
            value, cursor, target=None):
    """Use optional complete stage custody tuples; never accept bare reports."""
    status._query(value)
    plan = operator._plan_retained(plan_args, plan_path, plan_pin, target)
    evidence = decision = evidence_pin = decision_pin = None
    if evidence_source is not None:
        require(len(evidence_source) == 3, 'Exact retained evidence source tuple required')
        evidence_args, evidence_path, evidence_pin = evidence_source
        require(evidence_args[:3] == (plan_args, plan_path, plan_pin),
                'Status evidence source refers to another plan')
        evidence = operator._evidence_retained(evidence_args, evidence_path, evidence_pin, target)
    if acceptance_source is not None:
        require(evidence_source is not None and len(acceptance_source) == 3,
                'Exact retained acceptance and evidence sources required')
        decision_args, decision_path, decision_pin = acceptance_source
        require(decision_args[:3] == evidence_source,
                'Status acceptance source refers to another evidence report')
        output.disjoint_outputs([decision_path], [
            *operator._human_paths(plan_args[0], plan_args[1]),
            plan_args[3], plan_path, evidence_args[3], evidence_args[5],
            evidence_path, decision_args[3]])
        _, index = operator._canonical_file(evidence_args[5], evidence_args[6], operator.MAX_INDEX)
        _, artifact_paths = operator._index(index, plan_pin, evidence_args[4])
        output.disjoint_outputs([decision_path], artifact_paths)
        if target is not None:
            output.disjoint_outputs([target], [decision_path])
        candidates = output.OutputTargets(decision_path, *((target,) if target is not None else ()))
        decision = operator._acceptance(*decision_args, target=candidates)
        operator._report(decision_path, decision_pin, decision, operator.acceptance.PIN)
    result = status.page(plan, plan_pin, evidence, evidence_pin, decision, decision_pin, value, cursor)
    require(operator._plan_retained(plan_args, plan_path, plan_pin, target) == plan,
            'Original plan changed during status inspection')
    if evidence_source is not None:
        require(operator._evidence_retained(*evidence_source, target=target) == evidence,
                'Original evidence changed during status inspection')
    if acceptance_source is not None:
        require(operator._acceptance(*decision_args, target=candidates) == decision,
                'Original acceptance changed during status inspection')
        operator._report(decision_path, decision_pin, decision, operator.acceptance.PIN)
    return result


def read(*args, confirmed=False):
    require(confirmed is True, 'Explicit private investigation status inspection required')
    return _values(*args)


def export(*args, confirmed=False):
    require(confirmed is True, 'Explicit private investigation status export required')
    source, target, expected = args[:-2], Path(args[-2]), args[-1]
    require(ab.pin(expected), 'Independent status preview digest required')
    result = _values(*source, target=target)
    require(result[status.PIN] == expected, 'Original status preview changed')
    operator._save(target, status.canonical(result), status.MAX_BYTES)
    return result


def verify(*args, confirmed=False):
    require(confirmed is True, 'Explicit private investigation status verification required')
    source, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*source, target=target)
    require(ab.pin(expected) and result[status.PIN] == expected
            and batch._private_bytes(target, status.MAX_BYTES) == status.canonical(result),
            'Retained investigation status differs from exact recomputation')
    return result


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for stage in ('plan', 'evidence', 'acceptance'):
        for operation in ('preview', 'export', 'verify'):
            p = sub.add_parser(stage + '-' + operation)
            p.set_defaults(stage=stage, operation=operation)
            operator._flags(p, stage, False)
            if stage == 'plan':
                p.add_argument('--investigation-plan-report', type=Path, required=True)
                p.add_argument('--investigation-plan-report-sha256', required=True)
            elif stage == 'evidence':
                p.add_argument('--investigation-evidence-report', type=Path, required=True)
                p.add_argument('--investigation-evidence-report-sha256', required=True)
            else:
                p.add_argument('--investigation-acceptance-report', type=Path, required=True)
                p.add_argument('--investigation-acceptance-report-sha256', required=True)
            p.add_argument('--kind', choices=status.KINDS, required=True)
            p.add_argument('--proposal-number', type=int, action='append', default=[])
            p.add_argument('--task-id', action='append', default=[])
            p.add_argument('--next-operation', choices=('all', *status.NEXT), default='all')
            p.add_argument('--max-rows', type=int, default=20)
            p.add_argument('--max-bytes', type=int, default=16384)
            p.add_argument('--cursor-json')
            if operation == 'preview':
                p.add_argument('--show-private-json', action='store_true')
            else:
                p.add_argument('--output', type=Path, required=True)
                p.add_argument('--expected-sha256', required=True)
    return parser


def _args(a):
    original = operator._args(a, a.stage, False)
    evidence = decision = None
    if a.stage == 'plan':
        base = (original, a.investigation_plan_report, a.investigation_plan_report_sha256)
    elif a.stage == 'evidence':
        base = original[:3]
        evidence = (original, a.investigation_evidence_report, a.investigation_evidence_report_sha256)
    else:
        evidence = original[:3]
        base = evidence[0][:3]
        decision = (original, a.investigation_acceptance_report, a.investigation_acceptance_report_sha256)
    value = status.query(a.kind, proposal_numbers=a.proposal_number, task_ids=a.task_id,
                         next_operation=a.next_operation, max_rows=a.max_rows, max_bytes=a.max_bytes)
    cursor = None
    if a.cursor_json is not None:
        raw = a.cursor_json.encode('utf-8')
        require(len(raw) <= 2048, 'Investigation status cursor exceeds byte budget')
        cursor = collector.decode(raw)
    return (*base, evidence, decision, value, cursor)


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    try:
        args = _args(a)
        if a.operation == 'preview':
            result = read(*args, confirmed=True)
            if a.show_private_json:
                print(status.canonical(result).decode('ascii'))
                return 0
        else:
            operation = export if a.operation == 'export' else verify
            result = operation(*args, a.output, a.expected_sha256, confirmed=True)
        print(result[status.PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Status refused; inspect exact investigation custody and query pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
