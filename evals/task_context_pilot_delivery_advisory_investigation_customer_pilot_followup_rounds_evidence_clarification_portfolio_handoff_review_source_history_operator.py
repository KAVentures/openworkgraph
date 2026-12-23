"""Source-bound private observation history and exact citation comparison.

Each observation explicitly binds a previously retained progress digest and
all human declaration/reason-index inputs. The original source-bound progress
operator is reused, against the same immutable preparation-time package, for
every observation. Reads are sequential, not a transactional snapshot.
"""
import argparse
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_progress_operator as progressop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_progress as progress
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_history as history
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_source_history as detailed
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_review as review
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-clarification-source-history-observations.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-source-history-reproduction.v1'
PIN = 'advisory_customer_pilot_clarification_source_history_reproduction_sha256'
PAGE_FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-source-history-reproduction-page.v1'
PAGE_PIN = 'advisory_customer_pilot_clarification_source_history_reproduction_page_sha256'
MAX_SPEC_BYTES = 1024 * 1024
MAX_BYTES = detailed.MAX_BYTES + 65536
MAX_PAGE_BYTES = detailed.MAX_PAGE_BYTES + 65536
MAX_BOUND_BYTES = 96 * 1024 * 1024
MAX_REASON_INPUT_BYTES = 64 * 1024 * 1024
BINDING_FIELDS = ('job_ordinal', 'declaration_path', 'declaration_bytes_sha256',
                  'reason_index_path', 'reason_index_bytes_sha256', 'clarification_review_sha256')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _path(raw):
    require(isinstance(raw, str) and 1 <= len(raw) <= 4096,
            'Explicit bounded private observation path required')
    path = Path(raw)
    require(path.is_absolute() and path.resolve() == path and not path.is_symlink(),
            'Canonical private observation input path required')
    return path


def specification(package_pin, observations):
    """Author only an explicit observation index, never a review or reason."""
    require(matrix.pin(package_pin) and isinstance(observations, (list, tuple))
            and 2 <= len(observations) <= history.MAX_SNAPSHOTS,
            'Bounded explicit observation index required')
    rows = []
    for ordinal, entry in enumerate(observations, 1):
        require(isinstance(entry, (tuple, list)) and len(entry) == 2,
                'Exact expected progress digest and review bindings required')
        progress_pin, bindings = entry
        require(isinstance(bindings, (tuple, list)) and len(bindings) <= 10,
                'Explicit bounded review population required')
        reviews = []
        for binding in bindings:
            require(isinstance(binding, (tuple, list)) and len(binding) == len(BINDING_FIELDS),
                    'Complete explicit observation review binding required')
            row = dict(zip(BINDING_FIELDS, binding))
            for key in ('declaration_path', 'reason_index_path'):
                row[key] = str(row[key]) if isinstance(row[key], Path) else row[key]
            reviews.append(row)
        rows.append({'observation_ordinal': ordinal, 'progress_sha256': progress_pin, 'reviews': reviews})
    value = {'format': SPEC, 'prepared_review_package_sha256': package_pin, 'observations': rows}
    validate_specification(value, digest(value), package_pin)
    return value


def validate_specification(value, expected, package_pin):
    matrix.exact(value, ('format', 'prepared_review_package_sha256', 'observations'))
    require(matrix.pin(expected) and digest(value) == expected
            and value['format'] == SPEC and matrix.pin(package_pin)
            and value['prepared_review_package_sha256'] == package_pin
            and len(canonical(value)) <= MAX_SPEC_BYTES,
            'Independent exact observation index and preparation digest required')
    rows = value['observations']
    require(isinstance(rows, list) and 2 <= len(rows) <= history.MAX_SNAPSHOTS,
            'Two to twelve exact observations required')
    results = []
    for ordinal, row in enumerate(rows, 1):
        matrix.exact(row, ('observation_ordinal', 'progress_sha256', 'reviews'))
        require(matrix.integer(row['observation_ordinal'], 1, history.MAX_SNAPSHOTS) == ordinal
                and matrix.pin(row['progress_sha256']),
                'Exact declared observation order and expected progress digest required')
        bindings = row['reviews']
        require(isinstance(bindings, list) and len(bindings) <= 10,
                'Explicit bounded retained review binding population required')
        seen, converted = set(), []
        for binding in bindings:
            matrix.exact(binding, BINDING_FIELDS)
            job = matrix.integer(binding['job_ordinal'], 1, 10)
            require(job not in seen and all(matrix.pin(binding[k]) for k in (
                'declaration_bytes_sha256', 'reason_index_bytes_sha256', 'clarification_review_sha256')),
                'Distinct job with exact retained human review binding required')
            seen.add(job)
            converted.append((job, _path(binding['declaration_path']), binding['declaration_bytes_sha256'],
                              _path(binding['reason_index_path']), binding['reason_index_bytes_sha256'],
                              binding['clarification_review_sha256']))
        require([item[0] for item in converted] == sorted(seen),
                'Retained review job bindings must preserve manifest order')
        results.append((row['progress_sha256'], converted))
    return results


def _remember(paths, path, role, pin, size, maximum):
    require(matrix.pin(pin) and 0 < size <= maximum, 'Exact bounded private input identity required')
    value = (role, pin, size, maximum)
    require(path not in paths or paths[path] == value,
            'Reused private input path binds different role, digest or size')
    paths[path] = value


def _preflight(observations, index_path, extras):
    """Guard union of immutable review inputs, including shared reason files.

    A single literal path can recur across observations only when role and
    digest are identical. Aliases, overlaps, output and index collisions
    remain subject to the existing repository-wide disjoint path guard.
    """
    parsed_observations, all_paths = [], {}
    for expected, bindings in observations:
        parsed, protected = progressop._bindings(bindings)
        local = {}
        for (ordinal, declaration_path, raw, _, declaration_pin, reason_path,
             index_raw, reasons, review_pin), binding in zip(parsed, bindings):
            require(ordinal == binding[0] and declaration_pin == binding[2]
                    and review_pin == binding[5],
                    'Existing parsed review bindings differ from exact observation')
            reason_pin = binding[4]
            _remember(local, declaration_path, 'declaration', declaration_pin, len(raw), review.MAX_BYTES)
            _remember(local, reason_path, 'reason_index', reason_pin, len(index_raw), reviewop.INDEX_LIMIT)
            for pin, path in reasons.items():
                note = storage._private_bytes(path, review.MAX_REASON_BYTES)
                require(sha256(note).hexdigest() == pin, 'Original private reason bytes changed')
                _remember(local, path, 'reason', pin, len(note), review.MAX_REASON_BYTES)
        require(set(local) == set(protected), 'Exact existing protected review paths differ')
        for path, (role, pin, size, maximum) in local.items():
            _remember(all_paths, path, role, pin, size, maximum)
        parsed_observations.append((expected, bindings, set(local)))
    require(sum(size for role, _, size, _ in all_paths.values() if role != 'reason') <= MAX_BOUND_BYTES
            and sum(size for role, _, size, _ in all_paths.values() if role == 'reason') <= MAX_REASON_INPUT_BYTES,
            'Combined distinct observation input bytes exceed private budget')
    operator._separate([index_path, *all_paths, *extras])
    return parsed_observations, all_paths


def _repeat(index_path, index_raw, paths):
    require(storage._private_bytes(index_path, MAX_SPEC_BYTES) == index_raw,
            'Original observation index changed during inspection')
    for path, (_, pin, size, maximum) in paths.items():
        raw = storage._private_bytes(path, maximum)
        require(len(raw) == size and sha256(raw).hexdigest() == pin,
                'Original retained observation input changed during inspection')


@replay.unchanged_sources
def _material(args, current, selection_path, selection_pin, package_root, package_pin,
              maximum, index_path, index_pin, extras=(), *, include_observations=False):
    index_path = Path(index_path)
    raw, value = source._read_canonical(index_path, index_pin, MAX_SPEC_BYTES)
    require(raw == canonical(value), 'Exact canonical observation index bytes required')
    observations = validate_specification(value, index_pin, package_pin)
    observations, paths = _preflight(observations, index_path, extras)
    snapshots, evidence = [], []
    total = 0
    for ordinal, (expected, bindings, local) in enumerate(observations, 1):
        # The existing progress operator guards its own retained review
        # inputs. Also protect every distinct other observation input and
        # the source-history index/output against the common original sources.
        additional = [index_path, *extras, *(path for path in paths if path not in local)]
        report, contexts, _ = progressop._material(
            args, current, selection_path, selection_pin, package_root, package_pin,
            maximum, bindings, additional, include_contexts=True)
        require(report[progress.PIN] == expected, 'Original expected observation progress changed')
        total += len(canonical(report))
        require(total <= history.MAX_INPUT_BYTES, 'Combined progress observations exceed private budget')
        snapshots.append((report, expected, contexts))
        evidence.append({'observation_ordinal': ordinal, 'progress_sha256': expected,
                         'retained_review_job_count': report['retained_review_job_count']})
    result = detailed.project(snapshots)
    _repeat(index_path, raw, paths)
    wrapper = {
        'format': FORMAT, 'observation_index_bytes_sha256': index_pin,
        'prepared_review_package_sha256': package_pin,
        'source_history_sha256': result[detailed.PIN],
        'observation_count': len(evidence), 'observations': evidence,
        'distinct_private_review_input_count': len(paths),
        'distinct_private_review_input_bytes': sum(item[2] for item in paths.values()),
        'source_bound_progress_reproduced_for_each_observation': True,
        'original_review_inputs_reread_after_comparison': True,
        'cross_observation_atomic_snapshot_established': False,
        'source_history': result, **dict.fromkeys(detailed.FALSE_FIELDS, False),
    }
    wrapper[PIN] = digest(wrapper)
    require(len(canonical(wrapper)) <= MAX_BYTES, 'Private source history reproduction exceeds byte budget')
    if include_observations:
        return wrapper, [entry[0] for entry in snapshots], observations, paths, raw
    return wrapper


def preview(*args, current=None, target=None, confirmed=False):
    require(confirmed is True, 'Explicit local source-bound review observation comparison required')
    return _material(args[0], current, *args[1:], [Path(target)] if target is not None else [])


def retain(*args, current=None, target, expected, verify=False, confirmed=False):
    result = preview(*args, current=current, target=target, confirmed=confirmed)
    return source._saved(result, PIN, target, expected, MAX_BYTES, verify)


def page(*args, current=None, expected, transition_ordinal, job_ordinal=None, mode='citations',
         include_binding_changes=False, offset=0, limit=20, confirmed=False):
    report = preview(*args, current=current, confirmed=confirmed)
    require(matrix.pin(expected) and report[PIN] == expected,
            'Independent exact source reproduction history required')
    result = detailed.page(report['source_history'], report['source_history_sha256'],
                           transition_ordinal=transition_ordinal, job_ordinal=job_ordinal, mode=mode,
                           include_binding_changes=include_binding_changes, offset=offset, limit=limit)
    wrapper = {'format': PAGE_FORMAT, 'source_history_reproduction_sha256': expected,
               'observation_index_bytes_sha256': report['observation_index_bytes_sha256'],
               'source_bound_progress_reproduced_for_each_observation': True,
               'cross_observation_atomic_snapshot_established': False,
               'page': result, **dict.fromkeys(detailed.FALSE_FIELDS, False)}
    wrapper[PAGE_PIN] = digest(wrapper)
    require(len(canonical(wrapper)) <= MAX_PAGE_BYTES, 'Private source history reproduction page exceeds byte budget')
    return wrapper


def _flags(p):
    handoffop._portfolio_flags(p)
    handoffop._recipient_flags(p)
    p.add_argument('--return-archive', type=Path, required=True)
    p.add_argument('--return-archive-sha256', required=True)
    p.add_argument('--selection', type=Path, required=True)
    p.add_argument('--selection-sha256', required=True)
    p.add_argument('--prepared-review-package', type=Path, required=True)
    p.add_argument('--prepared-review-package-sha256', required=True)
    p.add_argument('--max-total-bytes', type=int, required=True)
    p.add_argument('--observation-index', type=Path, required=True)
    p.add_argument('--observation-index-sha256', required=True)
    handoffop._confirmation(p)


def _arguments(a):
    args, current = handoffop._portfolio_args(a)
    queue_args = (args, a.portfolio_sha256, a.handoff, a.handoff_sha256, a.original_packet,
                  a.return_archive, a.return_archive_sha256)
    params = (queue_args, a.selection, a.selection_sha256, a.prepared_review_package,
              a.prepared_review_package_sha256, a.max_total_bytes, a.observation_index,
              a.observation_index_sha256)
    return params, current


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('preview', 'export', 'verify', 'page'):
        p = sub.add_parser(name, allow_abbrev=False)
        _flags(p)
        if name in ('export', 'verify'):
            handoffop._output(p)
        if name == 'page':
            p.add_argument('--reproduction-sha256', required=True)
            p.add_argument('--transition', type=int, required=True)
            p.add_argument('--job', type=int)
            p.add_argument('--mode', choices=('claims', 'citations', 'reasons'), default='citations')
            p.add_argument('--include-binding-changes', action='store_true')
            p.add_argument('--offset', type=int, default=0)
            p.add_argument('--limit', type=int, default=20)
    a = parser.parse_args(argv)
    try:
        params, current = _arguments(a)
        if a.operation == 'page':
            require(a.show_private_json, 'Explicit private changed citation disclosure required')
            result = page(*params, current=current, expected=a.reproduction_sha256,
                          transition_ordinal=a.transition, job_ordinal=a.job, mode=a.mode,
                          include_binding_changes=a.include_binding_changes, offset=a.offset,
                          limit=a.limit, confirmed=True)
            field = PAGE_PIN
        elif a.operation == 'preview':
            result = preview(*params, current=current, confirmed=True)
            field = PIN
        else:
            result = retain(*params, current=current, target=a.output, expected=a.expected_sha256,
                            verify=a.operation == 'verify', confirmed=True)
            field = PIN
        print(canonical(result).decode('ascii') if a.show_private_json else result[field])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private source history refused; inspect exact original preparation and observation bindings.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
