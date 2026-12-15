"""Derive a continuation plan from an independently verified context bundle.

The prior plan, bundle and original timeline remain immutable. A resume
plan starts only at the declared continuation positions of incomplete
queries. It is not a receipt for earlier context consumption.
"""
import argparse
from copy import deepcopy
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_evidence_bundle as bundle
from . import task_context_pilot_delivery_advisory_evidence_bundle_projection as packing
from . import task_context_pilot_delivery_advisory_evidence_projection as evidence
from . import task_context_pilot_delivery_advisory_evidence_query as query
from . import task_context_pilot_delivery_advisory_status_timeline as timeline
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

FORMAT = 'openworkgraph.delivery-advisory-evidence-resume.v1'
PIN = 'advisory_evidence_resume_sha256'
require = ab.require
COMPLETE = ('complete_matching_population', 'complete_from_declared_cursor')
INCOMPLETE = ('not_emitted', 'partial_budget_limited')


def _derive(value, receipt, max_pages, max_total_bytes):
    """Project a new plan from a verified receipt, without modifying either."""
    packing.validate(value)
    require(receipt['format'] == packing.FORMAT
            and receipt['plan_sha256'] == evidence.digest(value),
            'Original context plan correspondence differs')
    rows = receipt['queries']
    require(len(rows) == len(value['queries']) == receipt['query_count'],
            'Original context query population differs')
    entries, mapping = [], []
    for ordinal, (old, coverage) in enumerate(zip(value['queries'], rows), 1):
        require(coverage['query_number'] == ordinal
                and coverage['query'] == old['query']
                and coverage['query_sha256'] == evidence.digest(old['query'])
                and coverage['start_cursor'] == old['start_cursor'],
                'Original context query identity differs')
        start = old['start_cursor']
        start_offset = 0 if start is None else start['offset']
        count = coverage['returned_rows']
        remaining = coverage['remaining_matching_rows']
        matching = coverage['matching_rows']
        require(all(type(n) is int and n >= 0 for n in (start_offset, count, remaining, matching))
                and coverage['rows_before_start_not_included'] == start_offset
                and matching == start_offset + count + remaining,
                'Original context query coverage differs')
        state = coverage['disposition']
        cursor = coverage['resume_cursor']
        if state in COMPLETE:
            require(cursor is None and remaining == 0 and coverage['page_count'] >= 1
                    and state == ('complete_matching_population' if start_offset == 0
                                  else 'complete_from_declared_cursor'),
                    'Completed context query retains inconsistent continuation')
            continue
        require(state in INCOMPLETE, 'Unknown original context coverage disposition')
        if state == 'not_emitted':
            require(count == 0 and coverage['page_count'] == 0 and cursor == start,
                    'Unemitted context query changed its start position')
        else:
            require(count > 0 and remaining > 0 and coverage['page_count'] >= 1
                    and isinstance(cursor, dict)
                    and cursor['offset'] == start_offset + count,
                    'Partial context query continuation does not advance exactly')
        entries.append(packing.entry(old['query'], cursor))
        mapping.append({
            'original_query_number': ordinal,
            'resumed_query_number': len(entries),
            'query_sha256': coverage['query_sha256'],
            'previous_disposition': state,
            'matching_rows': matching,
            'previous_rows_before_start': start_offset,
            'previous_returned_rows': count,
            'remaining_matching_rows': remaining,
            'resume_cursor': deepcopy(cursor),
        })
    require(bool(entries), 'All original context queries are already complete from their starts')
    resumed = packing.plan(entries, max_pages=max_pages, max_total_bytes=max_total_bytes)
    return resumed, mapping


def _values(common, index, index_pin, source_bundle, source_pin, plan, plan_pin,
            previous, previous_pin, max_pages, max_total_bytes, target=None):
    require(ab.pin(previous_pin), 'Independent previous context bundle digest required')
    source = Path(previous)
    require(not source.is_symlink(), 'Previous context bundle cannot be a symbolic link')
    ws.private_dir(source)
    raw, value = bundle._plan(plan, plan_pin)
    if target is not None:
        output.disjoint_outputs([target], [source, plan, index, source_bundle])
    # Compute once from the original verified source, protecting both previous
    # context custody and the new output path before any write.
    files, receipt = bundle._values(common, index, index_pin, source_bundle, source_pin,
                                    plan, plan_pin, target if target is not None else source)
    require(receipt[packing.PIN] == previous_pin, 'Original context bundle preview changed')
    ws.exact_names(source, files)
    require(all(batch._private_bytes(source / name, packing.MAX_TOTAL_BYTES) == saved
                for name, saved in files.items()),
            'Original context bundle differs from original recomputation')
    resumed, mapping = _derive(value, receipt, max_pages, max_total_bytes)
    new_raw = evidence.canonical(resumed)
    require(len(new_raw) <= packing.MAX_PLAN_BYTES, 'Resume plan exceeds private byte budget')
    result = {
        'format': FORMAT,
        'timeline_bundle_sha256': source_pin,
        'original_context_plan_bytes_sha256': plan_pin,
        'original_context_bundle_sha256': previous_pin,
        'resumed_context_plan_bytes_sha256': collector.sha(new_raw),
        'original_query_count': len(value['queries']),
        'resumed_query_count': len(mapping),
        'completed_queries_not_repeated': len(value['queries']) - len(mapping),
        'max_pages': max_pages,
        'max_total_bytes': max_total_bytes,
        'query_mapping': mapping,
        'historical_completeness_verified': False,
        'prior_context_consumption_verified': False,
        'external_distribution_authorized': False,
        'execution_authorized': False,
        'resolved_original_action_count': 0,
        'interpretation': (
            'Continuation of incomplete declared query populations only. '
            'The earlier exported bundle does not prove that a recipient read it, '
            'and a completed query does not prove historical completeness.'),
    }
    result[PIN] = evidence.digest(result)
    require(bundle._plan(plan, plan_pin)[0] == raw
            and all(batch._private_bytes(source / name, packing.MAX_TOTAL_BYTES) == saved
                    for name, saved in files.items()),
            'Original context custody changed during resume authoring')
    ws.exact_names(source, files)
    return new_raw, result


def preview(common, index, index_pin, source_bundle, source_pin, plan, plan_pin,
            previous, previous_pin, max_pages, max_total_bytes, *, confirmed=False):
    require(confirmed is True, 'Explicit private context continuation required')
    return _values(common, index, index_pin, source_bundle, source_pin, plan, plan_pin,
                   previous, previous_pin, max_pages, max_total_bytes)[1]


def export(common, index, index_pin, source_bundle, source_pin, plan, plan_pin,
           previous, previous_pin, max_pages, max_total_bytes, target, expected,
           *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent resume preview required')
    target = Path(target)
    ws.private_dir(target.parent)
    require(not target.exists() and not target.is_symlink(),
            'Use a new exclusive resume plan path')
    raw, result = _values(common, index, index_pin, source_bundle, source_pin, plan, plan_pin,
                          previous, previous_pin, max_pages, max_total_bytes, target)
    require(result[PIN] == expected, 'Original context resume preview changed')
    collector.save(target, raw)
    require(bundle._plan(target, result['resumed_context_plan_bytes_sha256'])[0] == raw,
            'Saved resume plan differs from original projection')
    return result


def verify(common, index, index_pin, source_bundle, source_pin, plan, plan_pin,
           previous, previous_pin, max_pages, max_total_bytes, target, expected,
           *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent resume digest required')
    raw, result = _values(common, index, index_pin, source_bundle, source_pin, plan, plan_pin,
                          previous, previous_pin, max_pages, max_total_bytes, target)
    require(result[PIN] == expected
            and bundle._plan(target, result['resumed_context_plan_bytes_sha256'])[0] == raw,
            'Saved resume plan differs from original projection')
    return result


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('preview', 'export', 'verify'):
        p = sub.add_parser(name)
        p.add_argument('--descriptor', type=Path, action='append', required=True)
        p.add_argument('--descriptor-sha256', action='append', required=True)
        for flag in ('source', 'plan', 'batch', 'workbench', 'timeline-index',
                     'timeline-bundle', 'context-plan', 'context-bundle'):
            p.add_argument('--' + flag, type=Path, required=True)
            p.add_argument('--' + flag + '-sha256', required=True)
        p.add_argument('--max-pages', type=int, required=True)
        p.add_argument('--max-total-bytes', type=int, required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name == 'preview':
            p.add_argument('--show-private-json', action='store_true')
        else:
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--resume-sha256', required=True)
    return parser


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    common = ((a.descriptor, a.descriptor_sha256, a.source, a.source_sha256,
               a.plan, a.plan_sha256), a.batch, a.batch_sha256,
              a.workbench, a.workbench_sha256)
    args = (common, a.timeline_index, a.timeline_index_sha256,
            a.timeline_bundle, a.timeline_bundle_sha256,
            a.context_plan, a.context_plan_sha256, a.context_bundle,
            a.context_bundle_sha256, a.max_pages, a.max_total_bytes)
    try:
        if a.command == 'preview':
            result = preview(*args, confirmed=True)
            if a.show_private_json:
                print(evidence.canonical(result).decode('ascii'))
                return 0
            print(result[PIN])
        else:
            operation = export if a.command == 'export' else verify
            result = operation(*args, a.output, a.resume_sha256, confirmed=True)
            print(result['resumed_context_plan_bytes_sha256'])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Context resume refused; inspect previous bundle, plan and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
