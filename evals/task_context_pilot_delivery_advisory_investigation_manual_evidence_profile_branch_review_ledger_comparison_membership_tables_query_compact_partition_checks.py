"""Cross-packet partition checks for verified compact query measurements.

A single compact packet can check its own included global/component and
copied/marker relationships. Splitting those rows across packets must not
turn a contradiction into an accepted report. Check all observed common
query subsets of the parent and its separately supplied components.

For a given nonempty query subset, a population has an observed joint
batch only when one retained packet contains that subset. Never construct
a joint distribution from separately supplied marginal counts. Aggregate
component counts by exact query-subset projection, comparing equality
only when all original components supply that same subset; otherwise
check a necessary bound. Missing rows and missing joint observations
remain missing even when their reported retained count is zero.

This is a finite descriptive consistency check, not a proof of global
joint satisfiability, source truth, independent review, or authority.
"""
from collections import Counter, defaultdict

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_operator as compact
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_operator as query
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_operator as tabular
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_operator as membership
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

MAX_QUERY_MASK = (1 << query.MAX_QUERIES) - 1
require = matrix.require


def _mask(ordinals):
    require(isinstance(ordinals, (list, tuple))
            and all(type(n) is int and 1 <= n <= query.MAX_QUERIES for n in ordinals)
            and list(ordinals) == sorted(set(ordinals)),
            'Exact unique query ordinal subset required')
    result = 0
    for ordinal in ordinals:
        result |= 1 << (ordinal-1)
    return result


def _ordinals(mask):
    matrix.integer(mask, 0, MAX_QUERY_MASK)
    return [n for n in range(1, query.MAX_QUERIES+1) if mask & (1 << (n-1))]


def _submasks(mask):
    """Enumerate nonempty subsets without enumerating unavailable queries."""
    matrix.integer(mask, 0, MAX_QUERY_MASK)
    current = mask
    while current:
        yield current
        current = (current-1) & mask


def _encode_batch(row, scope):
    counts = Counter()
    for entry in row['batch_membership']:
        require(type(entry) is list and len(entry) == 2,
                'Exact verified compact batch entry required')
        mask = _mask(entry[0])
        require(mask & scope == mask and mask not in counts,
                'Exact distinct verified compact batch membership required')
        counts[mask] = matrix.integer(entry[1], 1, tabular.MAX_COUNT)
    require(sum(counts.values()) == row['retained_distinct_byte_count'],
            'Exact verified compact batch denominator required')
    return counts


def _project(counts, mask):
    """Project one actual joint distribution; not a joint reconstruction."""
    result = Counter()
    for group, size in counts.items():
        result[group & mask] += size
    return result


class _Observations:
    """Bounded cache of actual packet observations and their projections."""

    def __init__(self, packets, identities):
        require(isinstance(packets, list) and 2 <= len(packets) <= query.MAX_QUERIES,
                'Bounded verified packet population required')
        self.rows = defaultdict(list)
        self._cache = {}
        self.total_rows = len(identities)
        expected = {identity[0] for identity in identities}
        require(len(expected) == self.total_rows <= tabular.MAX_POPULATIONS,
                'Exact bounded original coordinate identities required')
        for packet in packets:
            scope = _mask(sorted(packet['predicates']))
            require(bool(scope), 'Verified packet must have an explicit nonempty query scope')
            for identity, row in packet['rows'].items():
                require(identity in expected and row['population_id'] == identity,
                        'Exact verified coordinate identity required')
                counts = _encode_batch(row, scope)
                if self.rows[identity]:
                    first = self.rows[identity][0][2]
                    require(all(row[key] == first[key] for key in compact.IDENTITY_FIELDS)
                            and row['retained_distinct_byte_count'] == first['retained_distinct_byte_count']
                            and row['original_membership_group_count'] == first['original_membership_group_count'],
                            'Cross-packet original population identity differs')
                self.rows[identity].append((scope, counts, row))
        require(sum(len(rows) for rows in self.rows.values()) <= len(packets)*compact.MAX_POPULATIONS,
                'Bounded actual compact population observations required')

    def present(self, identity):
        return bool(self.rows.get(identity))

    def metadata(self, identity):
        return self.rows[identity][0][2] if self.present(identity) else None

    def scopes(self, identity):
        masks = {subset for scope, _, _ in self.rows.get(identity, ()) for subset in _submasks(scope)}
        return sorted(masks, key=lambda mask: (mask.bit_count(), _ordinals(mask)))

    def projection(self, identity, subset):
        """Return None if no single actual packet contains the whole subset.

        The caller treats returned Counters as read-only. Cache keys are
        finite actual coordinate identities and at most 255 nonempty
        original query subsets; eviction affects cost, not correctness.
        """
        matrix.integer(subset, 1, MAX_QUERY_MASK)
        key = (identity, subset)
        if key in self._cache:
            return self._cache[key]
        candidates = [counts for scope, counts, _ in self.rows.get(identity, ())
                      if scope & subset == subset]
        first = None
        if candidates:
            first = _project(candidates[0], subset)
            for candidate in candidates[1:]:
                require(_project(candidate, subset) == first,
                        'Cross-packet exact joint query projection differs')
        if len(self._cache) >= 4096:
            self._cache.pop(next(iter(self._cache)))
        self._cache[key] = first
        return first


def _relation(observed, parent, children):
    require(len(children) == len(set(children)) and parent not in children,
            'Exact original partition identities required')
    present = [identity for identity in children if observed.present(identity)]
    parent_row = observed.metadata(parent)
    child_rows = [observed.metadata(identity) for identity in present]
    complete = present == children
    retained_bound_checked = parent_row is not None
    retained_equality_checked = retained_bound_checked and complete
    if retained_bound_checked:
        count = sum(row['retained_distinct_byte_count'] for row in child_rows)
        require(count <= parent_row['retained_distinct_byte_count'],
                'Cross-packet selected component retained bytes exceed parent')
        if retained_equality_checked:
            require(count == parent_row['retained_distinct_byte_count'],
                    'Cross-packet complete component retained bytes differ from parent')
    # Only the parent scopes that were actually observed are considered.
    # A parent could supply disjoint query chunks; their union is not
    # treated as an observed joint batch unless an actual packet has it.
    masks = observed.scopes(parent)
    comparisons, complete_comparisons, partial_comparisons = 0, 0, 0
    unavailable = 0
    largest_complete, largest_partial = 0, 0
    for subset in masks:
        parent_projection = observed.projection(parent, subset)
        require(parent_projection is not None, 'Exact observed parent projection missing')
        child_projections = [observed.projection(identity, subset) for identity in present]
        supplied = [value for value in child_projections if value is not None]
        if not supplied and children:
            unavailable += 1
            continue
        aggregate = Counter()
        for value in supplied:
            aggregate.update(value)
        require(all(count <= parent_projection[group] for group, count in aggregate.items()),
                'Cross-packet component joint membership exceeds parent')
        comparisons += 1
        if len(supplied) == len(children):
            require(aggregate == parent_projection,
                    'Cross-packet complete component joint membership differs from parent')
            complete_comparisons += 1
            largest_complete = max(largest_complete, subset.bit_count())
        else:
            partial_comparisons += 1
            largest_partial = max(largest_partial, subset.bit_count())
    require(comparisons == complete_comparisons+partial_comparisons
            and len(masks) == comparisons+unavailable,
            'Exact cross-packet relation check denominators required')
    return {
        'parent_population_id': parent,
        'parent_population_supplied': parent_row is not None,
        'original_component_population_count': len(children),
        'supplied_component_population_count': len(present),
        'unavailable_component_population_count': len(children)-len(present),
        'retained_byte_subset_bound_checked': retained_bound_checked,
        'complete_retained_byte_partition_checked': retained_equality_checked,
        'observed_parent_joint_query_subset_count': len(masks),
        'joint_query_subset_checks_performed': comparisons,
        'complete_joint_partition_checks_performed': complete_comparisons,
        'partial_joint_subset_bound_checks_performed': partial_comparisons,
        'parent_query_subsets_without_component_observation_count': unavailable,
        'largest_complete_joint_query_subset_size': largest_complete,
        'largest_partial_joint_query_subset_size': largest_partial,
        'joint_distribution_constructed_from_marginals': False,
        'missing_components_counted_as_zero': False,
    }


def _sizes(observed, identities, denominators):
    artifacts = [identity[0] for identity in identities if identity[1] == 'artifact']
    present = [observed.metadata(identity) for identity in artifacts if observed.present(identity)]
    total = sum(row['original_coordinate_space_bytes'] for row in present)
    original_bytes = denominators['original_material_byte_count']
    require(total <= original_bytes, 'Cross-packet supplied artifact sizes exceed original material bytes')
    if len(present) == len(artifacts):
        require(total == original_bytes, 'Cross-packet complete artifact sizes differ from original material bytes')
    candidate_checks = []
    for i in range(1, denominators['selected_candidate_count']+1):
        ids = ['candidate-%03d-' % i+kind for kind in membership.KINDS[1:]]
        rows = [observed.metadata(identity) for identity in ids if observed.present(identity)]
        sizes = {row['original_coordinate_space_bytes'] for row in rows}
        require(len(sizes) <= 1, 'Cross-packet candidate coordinate sizes differ')
        candidate_checks.append({
            'portable_reference': 'A%03d' % i,
            'supplied_coordinate_population_count': len(rows),
            'reported_coordinate_size_bytes': next(iter(sizes)) if sizes else None,
            'multiple_reported_coordinate_sizes_reconciled': len(rows) >= 2,
        })
    return {
        'original_artifact_count': len(artifacts),
        'supplied_artifact_count': len(present),
        'original_material_byte_count': original_bytes,
        'supplied_artifact_coordinate_byte_count': total if present or not artifacts else None,
        'complete_original_artifact_size_partition_checked': len(present) == len(artifacts),
        'candidate_coordinate_size_checks': candidate_checks,
    }


def check(packets, identities, denominators):
    """Validate cross-packet additive relationships for actual supplied scopes.

    The caller has independently verified every compact packet and common
    lineage before invoking this function. Do not pass unverified data.
    Global source coordinates are disjoint by artifact, and global
    candidate coordinates by original portable candidate. Copied and
    inserted marker candidate coordinates are disjoint partitions.
    Original membership group cardinalities are not added as byte counts.
    """
    observed = _Observations(packets, identities)
    relations = []
    for kind in membership.KINDS:
        parent = 'global-'+kind
        children = [identity[0] for identity in identities
                    if identity[1] != 'global' and identity[2] == kind]
        relations.append({'relation_kind': 'global_coordinate_partition',
                          **_relation(observed, parent, children)})
    for prefix in ['global-'] + ['candidate-%03d-' % i for i in range(
            1, denominators['selected_candidate_count']+1)]:
        parent = prefix+'candidate'
        children = [prefix+'copied_candidate', prefix+'marker_candidate']
        relations.append({'relation_kind': 'candidate_copied_marker_partition',
                          **_relation(observed, parent, children)})
    sizes = _sizes(observed, identities, denominators)
    return {
        'coordinate_size_checks': sizes,
        'relation_count': len(relations),
        'relations': relations,
        'complete_retained_byte_partitions_checked': sum(
            row['complete_retained_byte_partition_checked'] for row in relations),
        'joint_query_subset_checks_performed': sum(
            row['joint_query_subset_checks_performed'] for row in relations),
        'complete_joint_partition_checks_performed': sum(
            row['complete_joint_partition_checks_performed'] for row in relations),
        'partial_joint_subset_bound_checks_performed': sum(
            row['partial_joint_subset_bound_checks_performed'] for row in relations),
        'all_observed_parent_subsets_considered': True,
        'only_actual_joint_component_observations_compared': True,
        'original_membership_group_cardinalities_treated_as_additive': False,
        'global_joint_satisfiability_proven': False,
        'omitted_measurements_inferred': False,
    }
