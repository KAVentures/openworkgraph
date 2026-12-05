"""Compare exact private review ledgers for one retained provenance population.

Each supplied ledger is reproduced from its original retained inputs. The
index permits explicit reuse of identical inputs by role and digest; repeated
ledger identities, overlapping destinations and mismatched source populations
are refused. Comparison order is supplied order, not chronology.

Occurrence comparison uses citation reference and original occurrence ordinal,
never the local I-prefixed context alias (which can change with selection).
Missing artifacts, explicitly unselected occurrences, and explicitly unreviewed
contexts remain distinct. Equal recorded labels do not imply identical private
reasons, human agreement, identical surrounding context, or source truth.
"""
from collections import Counter
from itertools import combinations
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_operator as ledger
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_quote_provenance_operator as provenance
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_quote_inspection_operator as inspection
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_quote_context_operator as context
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_quote_context_review_operator as context_review
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_analysis_review_operator as claim_review
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_operator as review
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

PREFIX = ledger.PREFIX + '-comparison'
INDEX = PREFIX + '-index.v1'
FORMAT = PREFIX + '.v1'
PIN = 'branch_analysis_review_ledger_comparison_sha256'
PAGE = PREFIX + '-page.v1'
PAGE_PIN = 'branch_analysis_review_ledger_comparison_page_sha256'
MAX_SNAPSHOTS = 6
MAX_INDEX_BYTES = 512 * 1024
MAX_BYTES = 16 * 1024 * 1024
MAX_OCCURRENCES = 4096
MAX_CITATIONS = 256
FAMILIES = ('snapshots', 'claims', 'citations', 'occurrences', 'evidence',
            'sources', 'pairs', 'artifact_identity_groups', 'pair_source_coverage',
            'pair_candidate_coverage')
CLAIM_LABELS = ('claim_review_not_supplied', *claim_review.STATES)
SELECTION_LABELS = ('selection_not_supplied', 'not_selected', 'selected')
CONTEXT_LABELS = ('selection_not_supplied', 'not_selected', 'context_review_not_supplied',
                  *context_review.STATES)
ARTIFACTS = (
    ('claim_review', 'branch_analysis_human_review_sha256'),
    ('occurrence_selection', 'branch_quote_inspection_sha256'),
    ('context_packet', 'branch_quote_inspection_packet_sha256'),
    ('context_review', 'branch_quote_context_review_sha256'),
)
CONFIRMATIONS = ('--confirm-local-review-ledger', '--confirm-local-human-analysis-review',
                 '--confirm-local-quote-inspection', '--confirm-local-quote-context-retention',
                 '--confirm-local-quote-context-review')
FALSE_FIELDS = tuple(dict.fromkeys((*ledger.FALSE_FIELDS,
    'chronological_order_verified', 'independent_reviewers_verified',
    'reviewer_consensus_inferred', 'latest_snapshot_preferred', 'review_progress_inferred',
    'private_reason_equality_inferred', 'different_context_packets_treated_as_identical',
    'source_lineage_inferred_from_aliases_alone', 'review_dispositions_combined',
    'comparison_is_authorization', 'atomic_cross_snapshot_read_verified')))
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _seal(value, key):
    value[key] = digest(value)
    require(len(canonical(value)) <= MAX_BYTES, 'Private review ledger comparison exceeds byte budget')
    return value


def _check(value, expected, key, format_name):
    require(type(value) is dict and matrix.pin(expected),
            'Exact private ledger comparison and independent digest required')
    body = dict(value)
    actual = body.pop(key, None)
    require(actual == expected and digest(body) == expected
            and body.get('format') == format_name
            and all(body.get(field) is False for field in FALSE_FIELDS)
            and len(canonical(value)) <= MAX_BYTES,
            'Exact nonauthorizing private ledger comparison required')
    return value


def _pair(path, pin):
    require(matrix.pin(pin), 'Independent private retained input digest required')
    return str(review._path(path)), pin


def _optional_binding(binding, active, roles):
    if not active:
        require(binding is None, 'Unselected optional review artifact must not be supplied')
        return None
    require(isinstance(binding, (tuple, list)) and len(binding) == 2 * len(roles),
            'Explicit complete independent review input binding required')
    result = []
    for i, _ in enumerate(roles):
        result.extend(_pair(binding[2*i], binding[2*i+1]))
    return result


CLAIM_ROLES = ('claim_choices', 'claim_review')
SELECTION_ROLES = ('inspection_choices', 'inspection_result')
CONTEXT_ROLES = ('context_packet', 'context_choices', 'context_review')
INDEX_FIELDS = ('ordinal', 'mode', 'ledger_path', 'ledger_sha256', 'claim',
                'selection', 'contexts')


def _entry(ordinal, mode, path, pin, claim, selection, contexts):
    require(type(mode) is str and mode in ledger.MODES, 'Explicit supported ledger mode required')
    has_claim, has_selection, has_context = ledger.MODES[mode]
    path, pin = _pair(path, pin)
    claim = _optional_binding(claim, has_claim, CLAIM_ROLES)
    selection = _optional_binding(selection, has_selection, SELECTION_ROLES)
    if has_context:
        require(isinstance(contexts, (tuple, list)) and len(contexts) == 8,
                'Explicit bounded context budget and exact retained context inputs required')
        budget = matrix.integer(contexts[0], 0, context.MAX_CONTEXT_BYTES)
        maximum = matrix.integer(contexts[1], 1, context.MAX_PACKAGE_BYTES)
        contexts = [budget, maximum, *_optional_binding(contexts[2:], True, CONTEXT_ROLES)]
    else:
        require(contexts is None, 'Unselected context artifacts must not be supplied')
    return dict(zip(INDEX_FIELDS, (ordinal, mode, path, pin, claim, selection, contexts)))


def index(report_pin, entries):
    """Build canonical private index; entries are (mode,path,pin,claim,selection,contexts)."""
    require(matrix.pin(report_pin) and isinstance(entries, (tuple, list))
            and 2 <= len(entries) <= MAX_SNAPSHOTS,
            'Explicit bounded private ledger snapshot index required')
    rows = []
    for ordinal, entry in enumerate(entries, 1):
        require(isinstance(entry, (tuple, list)) and len(entry) == 6,
                'Exact mode, retained ledger, and optional source bindings required')
        rows.append(_entry(ordinal, *entry))
    value = {'format': INDEX, 'branch_analysis_quote_provenance_sha256': report_pin,
             'snapshots': rows}
    validate_index(value, digest(value), report_pin)
    return value


def _paths(row):
    result = [(row['ledger_path'], 'ledger', row['ledger_sha256'])]
    for name, roles, offset in (('claim', CLAIM_ROLES, 0), ('selection', SELECTION_ROLES, 0),
                                ('contexts', CONTEXT_ROLES, 2)):
        binding = row[name]
        if binding is not None:
            result.extend((binding[offset + 2*i], role, binding[offset + 2*i+1])
                          for i, role in enumerate(roles))
    return result


def validate_index(value, expected, report_pin):
    matrix.exact(value, ('format', 'branch_analysis_quote_provenance_sha256', 'snapshots'))
    require(matrix.pin(expected) and digest(value) == expected and matrix.pin(report_pin)
            and value['format'] == INDEX and value['branch_analysis_quote_provenance_sha256'] == report_pin
            and isinstance(value['snapshots'], list) and 2 <= len(value['snapshots']) <= MAX_SNAPSHOTS
            and len(canonical(value)) <= MAX_INDEX_BYTES,
            'Exact bounded private ledger snapshot index required')
    paths, ledger_pins = {}, set()
    for ordinal, row in enumerate(value['snapshots'], 1):
        matrix.exact(row, INDEX_FIELDS)
        require(matrix.integer(row['ordinal'], 1, MAX_SNAPSHOTS) == ordinal
                and row == _entry(ordinal, *(row[field] for field in INDEX_FIELDS[1:]))
                and row['ledger_sha256'] not in ledger_pins
                and row['ledger_path'] not in paths,
                'Exact distinct ordered ledger snapshot identities required')
        ledger_pins.add(row['ledger_sha256'])
        for path, role, pin in _paths(row):
            require(path not in paths or (role != 'ledger' and paths[path] == (role, pin)),
                    'Shared private inputs must have identical explicit role and digest')
            paths[path] = (role, pin)
    operator._separate(list(map(review._path, paths)))
    return value


def required_confirmations(value, expected, report_pin):
    validate_index(value, expected, report_pin)
    active = {CONFIRMATIONS[0]}
    for row in value['snapshots']:
        claim, selection, contexts = ledger.MODES[row['mode']]
        if claim:
            active.add(CONFIRMATIONS[1])
        if selection:
            active.add(CONFIRMATIONS[2])
        if contexts:
            active.update(CONFIRMATIONS[3:])
    return tuple(flag for flag in CONFIRMATIONS if flag in active)


INDEX_DESCRIPTION = PREFIX + '-index-description.v1'
INDEX_DESCRIPTION_PIN = 'branch_analysis_review_ledger_comparison_index_description_sha256'


def describe_index(value, expected, report_pin):
    """Describe exact retained input roles, never print their private paths.

    This operation validates the index and its independent full-file pin.
    It does not open ledger, choice, packet or evidence paths, reproduce
    the underlying source chain, or supply any confirmation automatically.
    """
    required = required_confirmations(value, expected, report_pin)
    roles = {}
    snapshots = []
    for row in value['snapshots']:
        paths = _paths(row)
        for path, role, pin in paths:
            roles.setdefault(role, set()).add((path, pin))
        claimed, selected, reviewed = ledger.MODES[row['mode']]
        snapshots.append({
            'snapshot_ordinal': row['ordinal'], 'mode': row['mode'],
            'ledger_sha256': row['ledger_sha256'],
            'claim_review_artifact_requested': claimed,
            'occurrence_selection_artifact_requested': selected,
            'context_review_artifact_requested': reviewed,
            'bound_input_count': len(paths),
        })
    return _seal({
        'format': INDEX_DESCRIPTION,
        'private_ledger_comparison_index_sha256': expected,
        'branch_analysis_quote_provenance_sha256': report_pin,
        'snapshot_count': len(snapshots),
        'snapshots': snapshots,
        'distinct_bound_input_count': sum(len(paths) for paths in roles.values()),
        'distinct_bound_input_counts_by_role': [
            {'role': role, 'distinct_path_digest_count': len(paths)}
            for role, paths in sorted(roles.items())],
        'fresh_additional_confirmation_flags': list(required),
        'base_provenance_confirmations_also_required': True,
        'comparison_confirmation_also_required': True,
        'private_paths_not_disclosed': True,
        'underlying_ledger_files_opened': False,
        'underlying_source_chain_replayed': False,
        'confirmation_supplied_by_index': False,
        **dict.fromkeys(FALSE_FIELDS, False),
    }, INDEX_DESCRIPTION_PIN)


def index_preview(path, expected, report_pin, *, confirmed=False):
    require(confirmed is True, 'Explicit local private index inspection required')
    path = review._path(path)
    raw, value = reviewop._read(path, expected, MAX_INDEX_BYTES)
    result = describe_index(value, expected, report_pin)
    operator._separate([path, *sorted({review._path(p) for row in value['snapshots']
                                     for p, _, _ in _paths(row)})])
    reviewop._repeat(path, raw, MAX_INDEX_BYTES)
    return result


def _confirm(value, expected, report_pin, confirmations):
    required = required_confirmations(value, expected, report_pin)
    require(isinstance(confirmations, (list, tuple))
            and all(type(flag) is str for flag in confirmations)
            and len(confirmations) == len(set(confirmations))
            and set(confirmations) == set(required),
            'Every applicable private ledger replay confirmation must be supplied fresh')


def _count(value, maximum=provenance.MAX_TOTAL_MATCHES):
    return matrix.integer(value, 0, maximum)


def _ordered(rows, key, ids):
    require(isinstance(rows, list) and len(rows) == len(ids)
            and [row[key] for row in rows] == ids and len(set(ids)) == len(ids),
            'Exact common ordered original ledger population required')
    return {row[key]: row for row in rows}


def _counts(labels, states):
    counter = Counter(states)
    require(set(counter) <= set(labels), 'Unexpected recorded private disposition label')
    return {label: counter[label] for label in labels}


def _group(labels, states):
    return [{'label': label, 'snapshot_ordinals': [
        i for i, state in enumerate(states, 1) if state == label]}
        for label in labels if label in states]


COMMON_GLOBAL = ('response_outcome', 'claim_count', 'citation_count', 'original_candidate_count',
                 'selected_candidate_count', 'omitted_candidate_count', 'cited_evidence_count',
                 'uncited_evidence_count', 'original_artifact_count', 'original_excerpt_count',
                 'original_material_byte_count', 'selected_excerpt_source_byte_count',
                 'portable_distinct_copied_source_byte_count',
                 'retained_quote_distinct_copied_source_byte_count', 'literal_occurrence_count',
                 'retained_occurrence_count')
COMMON_CLAIM = ('kind', 'citation_count', 'literal_occurrence_count',
                'retained_occurrence_count', 'citation_references')
COMMON_CITATION = ('claim_reference', 'citation_ordinal', 'portable_reference',
                   'candidate_reference', 'original_excerpt_reference', 'original_artifact_ordinal',
                   'quote_byte_count', 'literal_occurrence_count', 'retained_occurrence_count',
                   'unique_literal_occurrence', 'retained_occurrence_kind_counts')
SOURCE_BASE = ('request_reference', 'original_artifact_byte_count',
               'selected_excerpt_source_byte_count', 'portable_copied_source_byte_count',
               'retained_quote_distinct_copied_source_byte_count',
               'source_bytes_outside_retained_quote_union')
CANDIDATE_BASE = ('candidate_reference', 'original_excerpt_reference', 'candidate_text_byte_count',
                  'retained_quote_distinct_candidate_byte_count',
                  'retained_quote_distinct_copied_byte_count',
                  'retained_quote_distinct_marker_byte_count',
                  'candidate_bytes_outside_retained_quote_union')
SOURCE_OPTIONAL = ('inspection_selected_distinct_source_byte_count',
                   'retained_quote_source_bytes_outside_inspection_selection',
                   'original_source_bytes_outside_inspection_selection')
CANDIDATE_OPTIONAL = ('inspection_selected_distinct_candidate_byte_count',
                      'inspection_selected_distinct_copied_byte_count',
                      'inspection_selected_distinct_marker_byte_count',
                      'retained_quote_candidate_bytes_outside_inspection_selection',
                      'candidate_bytes_outside_inspection_selection')


def _same(row, original, fields):
    require(all(row[key] == original[key] for key in fields),
            'Exact common original provenance metadata differs')


def _partition(row, original):
    require(row['unretained_occurrence_count'] == original['omitted_occurrence_count'],
            'Exact original unretained occurrence count differs')


def _optional_counts(row, selected, reviewed):
    retained = _count(row['retained_occurrence_count'], MAX_OCCURRENCES)
    require(row['occurrence_selection_artifact_supplied'] is selected
            and row['context_review_artifact_supplied'] is reviewed,
            'Exact explicit supplied review artifact flags required')
    if selected:
        chosen = _count(row['inspection_selected_occurrence_count'], retained)
        require(row['retained_unselected_occurrence_count'] == retained - chosen,
                'Exact retained-unselected count required')
    else:
        chosen = None
        require(row['inspection_selected_occurrence_count'] is None
                and row['retained_unselected_occurrence_count'] is None,
                'Missing selection artifact must not be treated as zero')
    if reviewed:
        require(row['context_count'] == chosen
                and row['recorded_context_disposition_count'] ==
                chosen - _count(row['explicitly_unreviewed_context_count'], chosen),
                'Exact context review denominator required')
    else:
        require(all(row[key] is None for key in ('context_count', 'context_review_disposition_counts',
                    'recorded_context_disposition_count', 'explicitly_unreviewed_context_count')),
                'Missing context review artifact must remain unavailable')
    return chosen


def _recheck_group(row, original_citations, selected_pairs, context_rows, selected, reviewed):
    """Conserve original and optional membership counts at every group boundary."""
    expected = {
        'citation_count': len(original_citations),
        'literal_occurrence_count': sum(c['literal_occurrence_count'] for c in original_citations),
        'retained_occurrence_count': sum(c['retained_occurrence_count'] for c in original_citations),
        'unretained_occurrence_count': sum(c['omitted_occurrence_count'] for c in original_citations),
    }
    _same(row, expected, tuple(expected))
    refs = {c['citation_reference'] for c in original_citations}
    if 'citation_references' in row:
        require(row['citation_references'] == [c['citation_reference'] for c in original_citations],
                'Exact original ordered group citation identities required')
    kind_counts = Counter(occ['kind'] for citation in original_citations for occ in citation['occurrences'])
    require(row['retained_occurrence_kind_counts'] == {kind: kind_counts[kind] for kind in provenance.KINDS},
            'Exact complete retained occurrence kind denominator required')
    if selected:
        subset = [occ for citation, occ in selected_pairs if citation['citation_reference'] in refs]
        kinds = Counter(occ['kind'] for occ in subset)
        require(row['inspection_selected_occurrence_count'] == len(subset)
                and row['selected_occurrence_kind_counts'] == {kind: kinds[kind] for kind in provenance.KINDS},
                'Exact complete selected occurrence group and kind denominator required')
    else:
        require(row['selected_occurrence_kind_counts'] is None,
                'Missing selection artifact must not imply zero selected kinds')
    if reviewed:
        subset = [item for item in context_rows.values() if item['citation_reference'] in refs]
        states = Counter(item['context_review_state'] for item in subset)
        require(row['context_count'] == len(subset)
                and row['context_review_disposition_counts'] == {state: states[state] for state in context_review.STATES}
                and row['explicitly_unreviewed_context_count'] == states['unreviewed']
                and row['recorded_context_disposition_count'] == len(subset) - states['unreviewed'],
                'Exact context disposition population and labels required')


def _recheck_partitions(report, value, claims, citations, evidence, sources, contexts,
                        claimed, selected, reviewed):
    from collections import defaultdict
    by_claim, by_evidence, by_source = defaultdict(list), defaultdict(list), defaultdict(list)
    selected_pairs = []
    for original in report['citations']:
        ref = original['citation_reference']
        by_claim[original['claim_reference']].append(original)
        by_evidence[original['portable_reference']].append(original)
        by_source[original['original_artifact_ordinal']].append(original)
        if selected:
            selected_pairs.extend((original, original['occurrences'][n-1])
                                  for n in citations[ref]['selected_occurrence_ordinals'])
        _recheck_group(citations[ref], [original], selected_pairs, contexts, selected, reviewed)
    _recheck_group(value, report['citations'], selected_pairs, contexts, selected, reviewed)
    for population, grouped in ((claims, by_claim), (evidence, by_evidence), (sources, by_source)):
        for ref, row in population.items():
            _recheck_group(row, grouped[ref], selected_pairs, contexts, selected, reviewed)
    if claimed:
        counts = Counter(row['claim_review_state'] for row in claims.values())
        require(value['claim_review_disposition_counts'] == {state: counts[state] for state in claim_review.STATES}
                and value['explicitly_unreviewed_claim_count'] == counts['unreviewed']
                and value['recorded_claim_disposition_count'] == len(claims) - counts['unreviewed']
                and all(row['claim_private_reason_recorded'] is (row['claim_review_state'] != 'unreviewed')
                        for row in claims.values()),
                'Exact complete claim review disposition and reason-presence denominator required')
    else:
        require(all(value[key] is None for key in ('claim_review_disposition_counts',
                    'explicitly_unreviewed_claim_count', 'recorded_claim_disposition_count'))
                and all(row['claim_private_reason_recorded'] is None for row in claims.values()),
                'Missing claim review artifact must remain unavailable')
    if selected:
        require(len(selected_pairs) <= inspection.MAX_SELECTED_OCCURRENCES,
                'Original selected occurrence population exceeds inspection budget')
        source_coverage, candidate_coverage = inspection._coverage(report, selected_pairs)
        for original in source_coverage:
            _same(sources[original['artifact_ordinal']], original, SOURCE_OPTIONAL)
        for original in candidate_coverage:
            _same(evidence[original['portable_reference']], original, CANDIDATE_OPTIONAL)
        require(value['inspection_selected_distinct_source_byte_count'] ==
                sum(row['inspection_selected_distinct_source_byte_count'] for row in source_coverage),
                'Exact selected distinct source byte union required')
    else:
        require(value['inspection_selected_distinct_source_byte_count'] is None,
                'Missing selection coverage must not imply zero distinct source bytes')
    if reviewed:
        require(all(row['context_private_reason_recorded'] is (row['context_review_state'] != 'unreviewed')
                    for row in contexts.values()),
                'Exact context review reason-presence metadata required')


def _snapshot(report, report_pin, value, expected):
    ledger._check(value, expected, ledger.PIN, ledger.FORMAT)
    require(value['mode'] in ledger.MODES
            and value['branch_analysis_quote_provenance_sha256'] == report_pin
            and value['branch_followup_analysis_return_sha256'] == report['branch_followup_analysis_return_sha256']
            and value['portable_request_bytes_sha256'] == report['portable_request_bytes_sha256'],
            'Exact common retained provenance and returned response required')
    _same(value, report, COMMON_GLOBAL)
    _partition(value, report)
    claimed, selected, reviewed = ledger.MODES[value['mode']]
    require(value['claim_review_artifact_supplied'] is claimed, 'Explicit claim artifact availability differs')
    for active, (_, key) in zip((claimed, selected, reviewed, reviewed), ARTIFACTS):
        require(matrix.pin(value[key]) if active else value[key] is None,
                'Exact independent supplied review artifact identity required')
    chosen = _optional_counts(value, selected, reviewed)
    claims = _ordered(value['claims'], 'claim_reference', [r['claim_reference'] for r in report['claims']])
    citations = _ordered(value['citations'], 'citation_reference',
                         [r['citation_reference'] for r in report['citations']])
    evidence = _ordered(value['evidence'], 'portable_reference',
                        [r['portable_reference'] for r in report['candidate_coverage']])
    sources = _ordered(value['sources'], 'artifact_ordinal',
                       [r['artifact_ordinal'] for r in report['source_coverage']])
    for original in report['claims']:
        row = claims[original['claim_reference']]
        _same(row, original, COMMON_CLAIM)
        _partition(row, original)
        require(row['claim_review_artifact_supplied'] is claimed
                and (row['claim_review_state'] in claim_review.STATES if claimed
                     else row['claim_review_state'] is None),
                'Exact claim disposition availability and label required')
        _optional_counts(row, selected, reviewed)
    for original in report['citations']:
        row = citations[original['citation_reference']]
        _same(row, original, COMMON_CITATION)
        _partition(row, original)
        n = _optional_counts(row, selected, reviewed)
        ordinals = row['selected_occurrence_ordinals']
        require(row['claim_review_state'] == claims[row['claim_reference']]['claim_review_state'],
                'Exact linked claim disposition label required')
        if selected:
            require(isinstance(ordinals, list) and len(ordinals) == n
                    and ordinals == sorted(set(ordinals))
                    and all(type(i) is int and 1 <= i <= original['retained_occurrence_count'] for i in ordinals)
                    and row['occurrence_selection_state'] ==
                    ('selected_for_local_inspection' if ordinals else 'not_selected'),
                    'Exact explicit selected original occurrence ordinals required')
        else:
            require(ordinals is None and row['occurrence_selection_state'] is None,
                    'Missing selection artifact must not invent occurrence selections')
    for population, original_rows, key, base, optional in (
        (evidence, report['candidate_coverage'], 'portable_reference', CANDIDATE_BASE, CANDIDATE_OPTIONAL),
        (sources, report['source_coverage'], 'artifact_ordinal', SOURCE_BASE, SOURCE_OPTIONAL),
    ):
        for original in original_rows:
            row = population[original[key]]
            _same(row, original, base)
            _optional_counts(row, selected, reviewed)
            for name in optional:
                if selected:
                    _count(row[name], 128 * 1024 * 1024)
                else:
                    require(row[name] is None, 'Missing selection coverage must remain unavailable')
    require(chosen is None or sum(len(row['selected_occurrence_ordinals'])
                                   for row in citations.values()) == chosen,
            'Exact original selected occurrence count required')
    contexts = {}
    if reviewed:
        rows = value['contexts']
        require(isinstance(rows, list) and len(rows) == chosen <= inspection.MAX_SELECTED_OCCURRENCES,
                'Exact selected context disposition population required')
        for ordinal, row in enumerate(rows, 1):
            ref, occurrence = row['citation_reference'], row['selected_occurrence_ordinal']
            require(ref in citations and type(occurrence) is int
                    and occurrence in citations[ref]['selected_occurrence_ordinals']
                    and (ref, occurrence) not in contexts
                    and row['inspection_reference'] == 'I%04d' % ordinal
                    and row['context_review_state'] in context_review.STATES
                    and row['claim_reference'] == citations[ref]['claim_reference']
                    and row['portable_reference'] == citations[ref]['portable_reference']
                    and row['original_artifact_ordinal'] == citations[ref]['original_artifact_ordinal']
                    and row['claim_review_state'] == claims[row['claim_reference']]['claim_review_state']
                    and row['semantic_support_verified'] is False,
                    'Exact unique original selected context disposition identity required')
            contexts[(ref, occurrence)] = row
        require(set(contexts) == {(ref, n) for ref, row in citations.items()
                                  for n in row['selected_occurrence_ordinals']},
                'Every selected occurrence requires its exact supplied context disposition')
    else:
        require(value['contexts'] is None, 'Missing context review artifact must not invent rows')
    _recheck_partitions(report, value, claims, citations, evidence, sources, contexts,
                        claimed, selected, reviewed)
    return {'value': value, 'claims': claims, 'citations': citations, 'evidence': evidence,
            'sources': sources, 'contexts': contexts}


def _claim_label(snapshot, ref):
    state = snapshot['claims'][ref]['claim_review_state']
    return 'claim_review_not_supplied' if state is None else state


def _selection_label(snapshot, ref, ordinal):
    selected = snapshot['citations'][ref]['selected_occurrence_ordinals']
    if selected is None:
        return 'selection_not_supplied'
    return 'selected' if ordinal in selected else 'not_selected'


def _context_label(snapshot, ref, ordinal):
    selection = _selection_label(snapshot, ref, ordinal)
    if selection != 'selected':
        return selection
    row = snapshot['contexts'].get((ref, ordinal))
    return 'context_review_not_supplied' if row is None else row['context_review_state']


def _claims(report, snapshots):
    rows = []
    for original in report['claims']:
        ref = original['claim_reference']
        states = [_claim_label(item, ref) for item in snapshots]
        rows.append({
            'claim_reference': ref, 'kind': original['kind'],
            'citation_count': original['citation_count'],
            'literal_occurrence_count': original['literal_occurrence_count'],
            'retained_occurrence_count': original['retained_occurrence_count'],
            'unretained_occurrence_count': original['omitted_occurrence_count'],
            'snapshot_states': states, 'state_counts': _counts(CLAIM_LABELS, states),
            'state_groups': _group(CLAIM_LABELS, states),
            'distinct_recorded_label_count': len(set(states) - {'claim_review_not_supplied', 'unreviewed'}),
            'all_supplied_labels_equal': len(set(states) - {'claim_review_not_supplied'}) == 1
                                         if any(s != 'claim_review_not_supplied' for s in states) else None,
            'private_reason_equality_inferred': False,
        })
    return rows


def _occurrences(report, snapshots):
    rows = []
    for citation in report['citations']:
        ref = citation['citation_reference']
        for original in citation['occurrences']:
            ordinal = original['occurrence_ordinal']
            selection = [_selection_label(item, ref, ordinal) for item in snapshots]
            states = [_context_label(item, ref, ordinal) for item in snapshots]
            packets = [item['value']['branch_quote_inspection_packet_sha256']
                       if item['contexts'].get((ref, ordinal)) is not None else None
                       for item in snapshots]
            for item in snapshots:
                row = item['contexts'].get((ref, ordinal))
                if row is not None:
                    require(row['kind'] == original['kind']
                            and row['copied_quote_byte_count'] == original['copied_source_byte_count']
                            and row['inserted_marker_quote_byte_count'] == original['inserted_marker_byte_count'],
                            'Exact context disposition original occurrence byte identity required')
            rows.append({
                'citation_reference': ref, 'claim_reference': citation['claim_reference'],
                'portable_reference': citation['portable_reference'],
                'original_artifact_ordinal': citation['original_artifact_ordinal'],
                'occurrence_ordinal': ordinal, 'kind': original['kind'],
                'copied_quote_byte_count': original['copied_source_byte_count'],
                'inserted_marker_quote_byte_count': original['inserted_marker_byte_count'],
                'snapshot_selection_states': selection, 'selection_counts': _counts(SELECTION_LABELS, selection),
                'snapshot_context_states': states, 'context_state_counts': _counts(CONTEXT_LABELS, states),
                'snapshot_context_packet_sha256': packets,
                'context_state_groups': _group(CONTEXT_LABELS, states),
                'distinct_supplied_context_packet_count': len({p for p in packets if p is not None}),
                'context_packet_identity_not_inferred_from_ordinal': True,
            })
            require(len(rows) <= MAX_OCCURRENCES, 'Bounded retained occurrence population exceeded')
    require(len(rows) == report['retained_occurrence_count'], 'Exact full retained occurrence population required')
    return rows


def _citations(report, snapshots, occurrence_rows):
    grouped = {}
    for row in occurrence_rows:
        grouped.setdefault(row['citation_reference'], []).append(row)
    result = []
    for original in report['citations']:
        ref = original['citation_reference']
        rows = grouped.get(ref, [])
        require(len(rows) == original['retained_occurrence_count'], 'Exact citation occurrence population required')
        selected = [item['citations'][ref]['selected_occurrence_ordinals'] for item in snapshots]
        supplied = [set(values) for values in selected if values is not None]
        result.append({
            'citation_reference': ref, 'claim_reference': original['claim_reference'],
            'portable_reference': original['portable_reference'],
            'original_artifact_ordinal': original['original_artifact_ordinal'],
            'literal_occurrence_count': original['literal_occurrence_count'],
            'retained_occurrence_count': len(rows),
            'unretained_occurrence_count': original['omitted_occurrence_count'],
            'snapshot_selected_occurrence_ordinals': selected,
            'selection_artifact_supplied_snapshot_count': len(supplied),
            'retained_occurrences_selected_at_least_once': len(set.union(*supplied)) if supplied else None,
            'retained_occurrences_selected_in_every_supplied_selection': len(set.intersection(*supplied)) if supplied else None,
            'all_supplied_selection_sets_equal': all(s == supplied[0] for s in supplied) if supplied else None,
            'unretained_occurrences_excluded_from_selection_comparison': True,
        })
    return result


def _coverage(report, snapshots, family, source):
    base = SOURCE_BASE if source else CANDIDATE_BASE
    optional = SOURCE_OPTIONAL if source else CANDIDATE_OPTIONAL
    key = 'artifact_ordinal' if source else 'portable_reference'
    result = []
    for original in report['source_coverage' if source else 'candidate_coverage']:
        ref = original[key]
        rows = [snapshot[family][ref] for snapshot in snapshots]
        result.append({
            key: ref, **{name: original[name] for name in base},
            'citation_count': rows[0]['citation_count'],
            'snapshot_coverage': [{name: row[name] for name in optional} for row in rows],
            'snapshot_selected_occurrence_counts': [row['inspection_selected_occurrence_count'] for row in rows],
            'snapshot_context_disposition_counts': [row['context_review_disposition_counts'] for row in rows],
            'distinct_byte_counts_not_semantic_coverage': True,
        })
    return result


def _cross(left, right, labels):
    counter = Counter(zip(left, right))
    require(len(left) == len(right) and all(a in labels and b in labels for a, b in counter),
            'Exact complete pair comparison population required')
    return [{'left_label': a, 'right_label': b, 'count': counter[a, b]}
            for a in labels for b in labels if counter[a, b]]


def _difference(a, b):
    return None if a is None or b is None else b - a


def _pairs(claim_rows, occurrence_rows, snapshots):
    result = []
    for i, j in combinations(range(len(snapshots)), 2):
        a, b = snapshots[i]['value'], snapshots[j]['value']
        left_claims = [row['snapshot_states'][i] for row in claim_rows]
        right_claims = [row['snapshot_states'][j] for row in claim_rows]
        left_selection = [row['snapshot_selection_states'][i] for row in occurrence_rows]
        right_selection = [row['snapshot_selection_states'][j] for row in occurrence_rows]
        left_context = [row['snapshot_context_states'][i] for row in occurrence_rows]
        right_context = [row['snapshot_context_states'][j] for row in occurrence_rows]
        same_packet = different_packet = same_label_same_packet = different_label_same_packet = 0
        for row in occurrence_rows:
            x, y = row['snapshot_context_packet_sha256'][i], row['snapshot_context_packet_sha256'][j]
            if x is None or y is None:
                continue
            if x == y:
                same_packet += 1
                if row['snapshot_context_states'][i] == row['snapshot_context_states'][j]:
                    same_label_same_packet += 1
                else:
                    different_label_same_packet += 1
            else:
                different_packet += 1
        result.append({
            'left_snapshot_ordinal': i + 1, 'right_snapshot_ordinal': j + 1,
            'original_claim_count': len(claim_rows),
            'original_retained_occurrence_count': len(occurrence_rows),
            'claim_label_cross_counts': _cross(left_claims, right_claims, CLAIM_LABELS),
            'occurrence_selection_cross_counts': _cross(left_selection, right_selection, SELECTION_LABELS),
            'context_label_cross_counts': _cross(left_context, right_context, CONTEXT_LABELS),
            'both_context_dispositions_supplied_same_packet_count': same_packet,
            'both_context_dispositions_supplied_different_packet_count': different_packet,
            'same_packet_same_context_label_count': same_label_same_packet,
            'same_packet_different_context_label_count': different_label_same_packet,
            'context_label_equality_not_private_reason_equality': True,
            'artifact_identity': [{
                'artifact': name, 'both_supplied': a[key] is not None and b[key] is not None,
                'same_exact_digest': None if a[key] is None or b[key] is None else a[key] == b[key],
            } for name, key in ARTIFACTS],
            'right_minus_left_counts': {key: _difference(a[key], b[key]) for key in (
                'recorded_claim_disposition_count', 'explicitly_unreviewed_claim_count',
                'inspection_selected_occurrence_count', 'retained_unselected_occurrence_count',
                'inspection_selected_distinct_source_byte_count', 'recorded_context_disposition_count',
                'explicitly_unreviewed_context_count')},
            'supplied_order_is_not_chronology': True,
            'numeric_difference_is_not_progress': True,
        })
    return result


def _intersect(left, right):
    """Intersect canonical disjoint half-open interval unions in linear time."""
    i = j = 0
    shared = []
    while i < len(left) and j < len(right):
        a, b = left[i]
        c, d = right[j]
        lo, hi = max(a, c), min(b, d)
        if lo < hi:
            shared.append((lo, hi))
        if b <= d:
            i += 1
        if d <= b:
            j += 1
    return provenance.interval_union(shared)


def _overlap(left, right):
    left_bytes = None if left is None else provenance.interval_bytes(left)
    right_bytes = None if right is None else provenance.interval_bytes(right)
    if left is None or right is None:
        return {'left_distinct_byte_count': left_bytes, 'right_distinct_byte_count': right_bytes,
                'shared_distinct_byte_count': None, 'left_only_distinct_byte_count': None,
                'right_only_distinct_byte_count': None, 'union_distinct_byte_count': None,
                'right_minus_left_distinct_byte_count': None,
                'exact_interval_sets_equal': None}
    shared = provenance.interval_bytes(_intersect(left, right))
    union = provenance.interval_bytes(provenance.interval_union([*left, *right]))
    require(shared <= min(left_bytes, right_bytes) and union == left_bytes + right_bytes - shared,
            'Exact distinct interval overlap denominator required')
    return {'left_distinct_byte_count': left_bytes, 'right_distinct_byte_count': right_bytes,
            'shared_distinct_byte_count': shared, 'left_only_distinct_byte_count': left_bytes - shared,
            'right_only_distinct_byte_count': right_bytes - shared, 'union_distinct_byte_count': union,
            'right_minus_left_distinct_byte_count': right_bytes - left_bytes,
            'exact_interval_sets_equal': left == right}


def _selected_intervals(report, snapshot):
    """Build selected byte interval unions from original provenance, not ledger counts."""
    if not snapshot['value']['occurrence_selection_artifact_supplied']:
        return None
    from collections import defaultdict
    source, candidate, copied, markers = (defaultdict(list) for _ in range(4))
    for citation in report['citations']:
        ref = citation['citation_reference']
        artifact = citation['original_artifact_ordinal']
        portable = citation['portable_reference']
        for ordinal in snapshot['citations'][ref]['selected_occurrence_ordinals']:
            occurrence = citation['occurrences'][ordinal-1]
            candidate[portable].append((occurrence['candidate_start_byte'],
                                        occurrence['candidate_end_byte_exclusive']))
            for segment in occurrence['segments']:
                interval = (segment['candidate_start_byte'], segment['candidate_end_byte_exclusive'])
                if segment['kind'] == 'copied_source_bytes':
                    source[artifact].append((segment['source_start_byte'], segment['source_end_byte_exclusive']))
                    copied[portable].append(interval)
                else:
                    require(segment['kind'] == 'inserted_mask_marker'
                            and segment['source_start_byte'] is None
                            and segment['source_end_byte_exclusive'] is None,
                            'Inserted marker must not acquire original source coordinates')
                    markers[portable].append(interval)
    result = {
        'source': {row['artifact_ordinal']: provenance.interval_union(source[row['artifact_ordinal']])
                   for row in report['source_coverage']},
        'candidate': {row['portable_reference']: provenance.interval_union(candidate[row['portable_reference']])
                      for row in report['candidate_coverage']},
        'copied': {row['portable_reference']: provenance.interval_union(copied[row['portable_reference']])
                   for row in report['candidate_coverage']},
        'markers': {row['portable_reference']: provenance.interval_union(markers[row['portable_reference']])
                    for row in report['candidate_coverage']},
    }
    for ordinal, intervals in result['source'].items():
        require(provenance.interval_bytes(intervals) ==
                snapshot['sources'][ordinal]['inspection_selected_distinct_source_byte_count'],
                'Exact selected source interval union differs from original ledger')
    for ref, intervals in result['candidate'].items():
        row = snapshot['evidence'][ref]
        require(provenance.interval_bytes(intervals) == row['inspection_selected_distinct_candidate_byte_count']
                and provenance.interval_bytes(result['copied'][ref]) == row['inspection_selected_distinct_copied_byte_count']
                and provenance.interval_bytes(result['markers'][ref]) == row['inspection_selected_distinct_marker_byte_count'],
                'Exact selected candidate copied and marker unions differ from original ledger')
    return result


OVERLAP_FIELDS = ('left_distinct_byte_count', 'right_distinct_byte_count', 'shared_distinct_byte_count',
                  'left_only_distinct_byte_count', 'right_only_distinct_byte_count',
                  'union_distinct_byte_count', 'right_minus_left_distinct_byte_count')


def _overlap_totals(rows, key, left_supplied, right_supplied):
    values = [row[key] for row in rows]
    both = left_supplied and right_supplied
    result = {}
    for field in OVERLAP_FIELDS:
        active = (left_supplied if field == 'left_distinct_byte_count' else
                  right_supplied if field == 'right_distinct_byte_count' else both)
        require(all((value[field] is not None) == active for value in values),
                'Exact pair coverage availability differs')
        result[field] = sum(value[field] for value in values) if active else None
    result['exact_interval_sets_equal'] = all(v['exact_interval_sets_equal'] for v in values) if both else None
    return result


def _pair_coverage(report, snapshots, pairs):
    values = [_selected_intervals(report, item) for item in snapshots]
    sources, candidates = [], []
    for pair in pairs:
        left, right = pair['left_snapshot_ordinal'], pair['right_snapshot_ordinal']
        a, b = values[left-1], values[right-1]
        left_active, right_active = a is not None, b is not None
        common = {'left_snapshot_ordinal': left, 'right_snapshot_ordinal': right,
                  'left_selection_artifact_supplied': left_active,
                  'right_selection_artifact_supplied': right_active}
        source_rows, candidate_rows = [], []
        for original in report['source_coverage']:
            ordinal = original['artifact_ordinal']
            coverage = _overlap(None if a is None else a['source'][ordinal],
                                None if b is None else b['source'][ordinal])
            require(coverage['union_distinct_byte_count'] is None or
                    coverage['union_distinct_byte_count'] <= original['retained_quote_distinct_copied_source_byte_count'],
                    'Pair source union exceeds exact original retained quote union')
            source_rows.append({
                **common, 'artifact_ordinal': ordinal,
                'original_artifact_byte_count': original['original_artifact_byte_count'],
                'retained_quote_distinct_copied_source_byte_count': original['retained_quote_distinct_copied_source_byte_count'],
                'selected_source_overlap': coverage,
            })
        for original in report['candidate_coverage']:
            ref = original['portable_reference']
            metrics = {name: _overlap(None if a is None else a[kind][ref],
                                     None if b is None else b[kind][ref])
                       for name, kind in (('selected_candidate_overlap', 'candidate'),
                                          ('selected_copied_overlap', 'copied'),
                                          ('selected_marker_overlap', 'markers'))}
            total = metrics['selected_candidate_overlap']
            copy = metrics['selected_copied_overlap']
            marker = metrics['selected_marker_overlap']
            for field in OVERLAP_FIELDS:
                require(total[field] is None or total[field] == copy[field] + marker[field],
                        'Pair candidate union must preserve copied and inserted marker partition')
            require(total['union_distinct_byte_count'] is None or
                    total['union_distinct_byte_count'] <= original['retained_quote_distinct_candidate_byte_count'],
                    'Pair candidate union exceeds exact retained quote union')
            candidate_rows.append({
                **common, 'portable_reference': ref,
                'candidate_text_byte_count': original['candidate_text_byte_count'],
                'retained_quote_distinct_candidate_byte_count': original['retained_quote_distinct_candidate_byte_count'],
                **metrics,
            })
        pair['selected_source_overlap'] = _overlap_totals(
            source_rows, 'selected_source_overlap', left_active, right_active)
        for key in ('selected_candidate_overlap', 'selected_copied_overlap', 'selected_marker_overlap'):
            pair[key] = _overlap_totals(candidate_rows, key, left_active, right_active)
        pair['pair_overlap_compares_exact_original_coordinates_not_equal_counts'] = True
        pair['pair_overlap_excludes_context_expansion_bytes'] = True
        sources.extend(source_rows)
        candidates.extend(candidate_rows)
    require(len(sources) == len(pairs) * report['original_artifact_count']
            and len(candidates) == len(pairs) * report['selected_candidate_count'],
            'Exact pair and original coverage population required')
    return sources, candidates


def _artifact_groups(snapshots):
    rows = []
    for artifact, key in ARTIFACTS:
        groups = {}
        for ordinal, snapshot in enumerate(snapshots, 1):
            pin = snapshot['value'][key]
            groups.setdefault(pin, []).append(ordinal)
        for pin, ordinals in groups.items():
            rows.append({'artifact': artifact, 'artifact_sha256': pin,
                         'artifact_supplied': pin is not None, 'snapshot_ordinals': ordinals})
    return rows


def project(report, report_pin, index_pin, supplied):
    """Compare exact supplied metadata. The CLI separately reproduces every ledger."""
    provenance._check(report, report_pin, provenance.PIN, provenance.FORMAT)
    require(matrix.pin(index_pin) and isinstance(supplied, (tuple, list))
            and 2 <= len(supplied) <= MAX_SNAPSHOTS,
            'Explicit independent ledger snapshot population required')
    require(len(report['citations']) <= MAX_CITATIONS and
            _count(report['retained_occurrence_count'], MAX_OCCURRENCES) ==
            sum(len(row['occurrences']) for row in report['citations']),
            'Bounded complete original retained occurrence population required')
    snapshots, pins = [], set()
    normalized_pin = None
    for entry in supplied:
        require(isinstance(entry, (tuple, list)) and len(entry) == 2,
                'Exact independently pinned retained ledger required')
        value, pin = entry
        require(matrix.pin(pin) and pin not in pins, 'Repeated retained ledger identity refused')
        pins.add(pin)
        item = _snapshot(report, report_pin, value, pin)
        if normalized_pin is None:
            normalized_pin = value['normalized_response_bytes_sha256']
        require(matrix.pin(normalized_pin) and value['normalized_response_bytes_sha256'] == normalized_pin,
                'Exact common normalized original response required')
        snapshots.append(item)
    claims = _claims(report, snapshots)
    occurrences = _occurrences(report, snapshots)
    citations = _citations(report, snapshots, occurrences)
    evidence = _coverage(report, snapshots, 'evidence', False)
    sources = _coverage(report, snapshots, 'sources', True)
    pairs = _pairs(claims, occurrences, snapshots)
    pair_sources, pair_candidates = _pair_coverage(report, snapshots, pairs)
    snapshot_rows = [{
        'snapshot_ordinal': ordinal, 'ledger_sha256': item['value'][ledger.PIN],
        'mode': item['value']['mode'],
        **{key: item['value'][key] for key in (
            'claim_review_artifact_supplied', 'occurrence_selection_artifact_supplied',
            'context_review_artifact_supplied', 'explicitly_unreviewed_claim_count',
            'recorded_claim_disposition_count', 'inspection_selected_occurrence_count',
            'retained_unselected_occurrence_count', 'inspection_selected_distinct_source_byte_count',
            'context_count', 'recorded_context_disposition_count', 'explicitly_unreviewed_context_count')},
        **{key: item['value'][key] for _, key in ARTIFACTS},
    } for ordinal, item in enumerate(snapshots, 1)]
    return _seal({
        'format': FORMAT, 'private_ledger_comparison_index_sha256': index_pin,
        'branch_analysis_quote_provenance_sha256': report_pin,
        'branch_followup_analysis_return_sha256': report['branch_followup_analysis_return_sha256'],
        'portable_request_bytes_sha256': report['portable_request_bytes_sha256'],
        'normalized_response_bytes_sha256': normalized_pin,
        'snapshot_count': len(snapshots), 'pair_count': len(pairs),
        **{key: report[key] for key in COMMON_GLOBAL},
        'unretained_occurrence_count': report['omitted_occurrence_count'],
        'snapshots': snapshot_rows, 'claims': claims, 'citations': citations,
        'occurrences': occurrences, 'evidence': evidence, 'sources': sources,
        'pairs': pairs, 'artifact_identity_groups': _artifact_groups(snapshots),
        'pair_source_coverage': pair_sources, 'pair_candidate_coverage': pair_candidates,
        'supplied_order_is_not_chronology': True,
        'comparison_requires_authoritative_source_replay': True,
        'snapshot_context_aliases_not_used_as_cross_snapshot_identity': True,
        'unretained_occurrence_labels_not_inferred': True,
        'private_claim_quote_context_reason_and_path_text_excluded': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }, PIN)


def preview(provenance_args, report_path, report_pin, index_path, index_pin, *,
            confirmed=False, confirmations=(), target=None, extras=()):
    require(confirmed is True, 'Explicit private local review ledger comparison confirmation required')
    report_path, index_path = map(review._path, (report_path, index_path))
    raw, value = reviewop._read(index_path, index_pin, MAX_INDEX_BYTES)
    _confirm(value, index_pin, report_pin, confirmations)
    all_paths = {review._path(path) for row in value['snapshots'] for path, _, _ in _paths(row)}
    extra_paths = [*map(review._path, extras), *([review._path(target)] if target is not None else [])]
    operator._separate([report_path, index_path, *sorted(all_paths), *extra_paths])
    supplied, repeat = [], []
    for row in value['snapshots']:
        active = {review._path(path) for path, role, _ in _paths(row) if role != 'ledger'}
        path = review._path(row['ledger_path'])
        result = ledger.preview(
            row['mode'], provenance_args, report_path, report_pin,
            claim=row['claim'], selection=row['selection'], contexts=row['contexts'],
            confirmed=True, extras=[index_path, *sorted(all_paths - active), *extra_paths])
        require(result[ledger.PIN] == row['ledger_sha256'], 'Original exact retained ledger changed')
        result_raw = canonical(result)
        reviewop._repeat(path, result_raw, ledger.MAX_BYTES)
        supplied.append((result, row['ledger_sha256']))
        repeat.append((path, result_raw))
    _, report_raw, report = context._read_report(
        report_path, report_pin, provenance.MAX_BYTES, provenance._check, provenance.PIN, provenance.FORMAT)
    result = project(report, report_pin, index_pin, supplied)
    for path, result_raw in repeat:
        reviewop._repeat(path, result_raw, ledger.MAX_BYTES)
    reviewop._repeat(report_path, report_raw, provenance.MAX_BYTES)
    reviewop._repeat(index_path, raw, MAX_INDEX_BYTES)
    return result


def retain(*args, target, expected, verify=False, confirmed=False, confirmations=()):
    require(confirmed is True and matrix.pin(expected),
            'Explicit local comparison retention and independent preview digest required')
    target = review._path(target)
    result = preview(*args, confirmed=True, confirmations=confirmations, target=target)
    require(result[PIN] == expected, 'Original exact private comparison preview changed')
    raw = canonical(result)
    if not verify:
        operator._save(target, raw, MAX_BYTES)
    reviewop._repeat(target, raw, MAX_BYTES)
    return result


def page(value, expected, family, offset, limit):
    _check(value, expected, PIN, FORMAT)
    require(family in FAMILIES, 'Explicit private ledger comparison page family required')
    rows = value[family]
    require(isinstance(rows, list) and len(rows) <= MAX_OCCURRENCES,
            'Exact bounded private comparison row population required')
    matrix.integer(offset, 0, len(rows))
    matrix.integer(limit, 1, 100)
    end = min(offset + limit, len(rows))
    return _seal({
        'format': PAGE, 'branch_analysis_review_ledger_comparison_sha256': expected,
        'branch_analysis_quote_provenance_sha256': value['branch_analysis_quote_provenance_sha256'],
        'family': family, 'offset': offset, 'limit': limit,
        'original_row_count': len(rows), 'returned_row_count': end - offset,
        'remaining_row_count': len(rows) - end,
        'next_offset': end if end < len(rows) else None,
        **{key: value[key] for key in ('snapshot_count', 'pair_count', 'claim_count',
                                      'citation_count', 'literal_occurrence_count',
                                      'retained_occurrence_count', 'unretained_occurrence_count',
                                      'original_artifact_count', 'original_material_byte_count',
                                      'selected_candidate_count')},
        'rows': rows[offset:end],
        **dict.fromkeys(FALSE_FIELDS, False),
    }, PAGE_PIN)


def _flags(p):
    provenance._flags(p)
    ledger._path_pair(p, '--retained-quote-provenance', '--quote-provenance-sha256')
    ledger._path_pair(p, '--ledger-comparison-index', '--ledger-comparison-index-sha256')
    p.add_argument('--confirm-local-review-ledger-comparison', action='store_true', required=True)
    for flag in CONFIRMATIONS:
        p.add_argument(flag, action='store_true')


def _arguments(a):
    args = (provenance._arguments(a), a.retained_quote_provenance, a.quote_provenance_sha256,
            a.ledger_comparison_index, a.ledger_comparison_index_sha256)
    confirmations = tuple(flag for flag in CONFIRMATIONS if getattr(a, flag[2:].replace('-', '_')))
    return args, confirmations


def main(argv=None):
    parser = profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=profile._Parser)
    index_parser = sub.add_parser('index-preview', allow_abbrev=False)
    ledger._path_pair(index_parser, '--ledger-comparison-index', '--ledger-comparison-index-sha256')
    index_parser.add_argument('--quote-provenance-sha256', required=True)
    index_parser.add_argument('--confirm-local', action='store_true', required=True)
    index_parser.add_argument('--show-private-json', action='store_true')
    for operation in ('preview', 'export', 'verify', 'page'):
        p = sub.add_parser(operation, allow_abbrev=False)
        _flags(p)
        if operation in ('export', 'verify'):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
        if operation == 'page':
            p.add_argument('--ledger-comparison-sha256', required=True)
            p.add_argument('--family', choices=FAMILIES, required=True)
            p.add_argument('--offset', type=int, default=0)
            p.add_argument('--limit', type=int, default=20)
    a = parser.parse_args(argv)
    try:
        if a.operation == 'index-preview':
            result = index_preview(a.ledger_comparison_index, a.ledger_comparison_index_sha256,
                                   a.quote_provenance_sha256, confirmed=True)
            print(canonical(result).decode('ascii') if a.show_private_json
                  else result[INDEX_DESCRIPTION_PIN])
            return 0
        args, confirmations = _arguments(a)
        if a.operation in ('export', 'verify'):
            result = retain(*args, target=a.output, expected=a.expected_sha256,
                            verify=a.operation == 'verify', confirmed=True, confirmations=confirmations)
        else:
            result = preview(*args, confirmed=True, confirmations=confirmations)
        key = PIN
        if a.operation == 'page':
            require(a.show_private_json, 'Explicit private comparison metadata disclosure required')
            result = page(result, a.ledger_comparison_sha256, a.family, a.offset, a.limit)
            key = PAGE_PIN
        print(canonical(result).decode('ascii') if a.show_private_json else result[key])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private ledger comparison refused; inspect exact retained inputs and fresh confirmations.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
