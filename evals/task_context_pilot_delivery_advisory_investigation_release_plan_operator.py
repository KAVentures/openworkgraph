"""Plan and verify release-reviewed investigations using the shared evidence workflow.

The source is an exact retained release human decision, not a fabricated
mixed review. Every original request, response, stage and history remains
subject to its existing verification. All subsequent artifacts reuse the
common investigation plan, evidence and acceptance schemas.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_release_decision_operator as decision
from . import task_context_pilot_delivery_advisory_investigation_release_handoff_operator as handoff
from . import task_context_pilot_delivery_advisory_investigation_cohort_release_chain_operator as chain

require = ab.require


def _flags(p, stage, template):
    decision._flags(p)
    names = ['release-declaration', 'release-decision-report']
    if stage != 'plan' or not template:
        names.append('followup-investigation-spec')
    if stage != 'plan':
        names.append('followup-investigation-plan-report')
    if stage == 'acceptance' or stage == 'evidence' and not template:
        names.extend(('followup-evidence-declaration', 'followup-artifact-index'))
    if stage == 'acceptance':
        names.append('followup-investigation-evidence-report')
        if not template:
            names.append('followup-acceptance-declaration')
    for flag in names:
        p.add_argument('--' + flag, type=Path, required=True)
        p.add_argument('--' + flag + '-sha256', required=True)


def _source(a):
    base = (*chain._args(a), a.chain_report, a.chain_report_sha256)
    returned = (base, [handoff._select(row) for row in a.release_select], a.max_request_bytes,
                a.release_review_bundle, a.release_review_bundle_sha256, a.release_response, a.release_response_sha256)
    params = operator.release_review_source(returned, a.release_return_report, a.release_return_report_sha256,
                                            a.release_declaration, a.release_declaration_sha256)
    return params, a.release_decision_report, a.release_decision_report_sha256


def _args(a, stage, template):
    base = _source(a)
    if stage == 'plan' and template:
        return base
    plan_args = (*base, a.followup_investigation_spec, a.followup_investigation_spec_sha256)
    if stage == 'plan':
        return plan_args
    base = (plan_args, a.followup_investigation_plan_report, a.followup_investigation_plan_report_sha256)
    if stage == 'evidence' and template:
        return base
    evidence_args = (*base, a.followup_evidence_declaration, a.followup_evidence_declaration_sha256,
                     a.followup_artifact_index, a.followup_artifact_index_sha256)
    if stage == 'evidence':
        return evidence_args
    base = (evidence_args, a.followup_investigation_evidence_report, a.followup_investigation_evidence_report_sha256)
    if template:
        return base
    return (*base, a.followup_acceptance_declaration, a.followup_acceptance_declaration_sha256)


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for stage in operator.STAGES:
        for operation in ('preview-template', 'export-template', 'preview', 'export', 'verify'):
            p = sub.add_parser(stage + '-' + operation)
            p.set_defaults(stage=stage, operation=operation)
            _flags(p, stage, operation.endswith('-template'))
            if operation.startswith('preview'):
                p.add_argument('--show-private-json', action='store_true')
            else:
                p.add_argument('--output', type=Path, required=True)
                p.add_argument('--expected-sha256', required=True)
    return parser


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    try:
        args = _args(a, a.stage, a.operation.endswith('-template'))
        if a.operation == 'preview-template':
            result = operator.preview_template(a.stage, args, confirmed=True)
            digest = result['declaration_bytes_sha256']
        elif a.operation == 'export-template':
            digest = operator.export_template(a.stage, args, a.output, a.expected_sha256, confirmed=True)
        elif a.operation == 'preview':
            result = operator.preview(a.stage, args, confirmed=True)
            digest = result[operator._pin_field(a.stage)]
        else:
            operation = operator.export if a.operation == 'export' else operator.verify
            result = operation(a.stage, args, a.output, a.expected_sha256, confirmed=True)
            digest = result[operator._pin_field(a.stage)]
        if a.operation.startswith('preview') and a.show_private_json:
            print(operator.canonical(result).decode('ascii'))
        else:
            print(digest)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Release investigation refused; inspect exact source and declaration custody.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
