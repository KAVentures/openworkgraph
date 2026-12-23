"""Consolidated private review ledger regression tests; synthetic retained inputs."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_operator as ledger
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_analysis_review_operator as claim_review
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_analysis_return_operator as returned
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_quote_provenance_operator as provenance
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_quote_inspection_operator as inspection
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_quote_context_operator as context
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_quote_context_review_operator as context_review
from test_advisory_manual_evidence_profile_branch import population, retained, pin, save
from test_advisory_manual_evidence_profile_branch_review import (
    roster_value, followup_queue, material_summary, retained_review, retained_followup,
    retained_material, retained_excerpt, retained_mask, retained_analysis_handoff,
    retained_human_analysis_review,
)
from test_advisory_manual_evidence_profile_branch_provenance import (
    journey, make_journey, trace, inspection_choices, context_projection,
    context_review_choices, reviewed_context_projection, retained_context_packet,
)


def claim_binding(snapshot, states):
    files, receipt, expected = snapshot
    value = claim_review.roster(receipt, expected, files)
    entries = [(row['claim_reference'], row['private_claim_row_sha256'], state,
                None if state == 'unreviewed' else 'Private claim review reason 🧪')
               for row, state in zip(value['rows'], states)]
    choices = claim_review.choices_value(value, value[claim_review.ROSTER_PIN], entries)
    choices_pin = claim_review.digest(choices)
    result = claim_review.project(value, value[claim_review.ROSTER_PIN], choices, choices_pin)
    return result, result[claim_review.PIN], choices, choices_pin


def selection_binding(report, choices):
    value = inspection.roster(report, report[provenance.PIN])
    selected = inspection_choices(value, choices)
    selected_pin = inspection.digest(selected)
    result = inspection.project(report, report[provenance.PIN], value,
                                value[inspection.ROSTER_PIN], selected, selected_pin)
    return result, result[inspection.PIN], selected, selected_pin


@pytest.fixture
def complete(journey):
    args, files, receipt = context_projection(journey, [[2], [1], [1, 2], []], context=8)
    source, report, report_pin, chosen, chosen_pin, choices, choices_pin, _, _ = args
    snapshot = source[3]
    claim = claim_binding(snapshot, ['requires_independent_verification', 'unreviewed'])
    selection = (chosen, chosen_pin, choices, choices_pin)
    _, review_choices, result = reviewed_context_projection(
        files, receipt, ['no_further_check_requested', 'requires_separate_source_check',
                         'requires_separate_claim_review', 'unreviewed'])
    contexts = ((files, receipt, receipt[context.PIN]), result, result[context_review.PIN],
                review_choices, context_review.digest(review_choices))
    return report, report_pin, snapshot, claim, selection, contexts


def inputs(complete, mode):
    report, pin, snapshot, claim, selected, contexts = complete
    c, s, x = ledger.MODES[mode]
    return (mode, report, pin, snapshot), {
        'claim_binding': claim if c else None,
        'selection_binding': selected if s else None,
        'context_binding': contexts if x else None,
    }


@pytest.mark.parametrize('mode', ledger.MODES)
def test_explicit_mode_preserves_denominators_and_missing_review_is_not_unreviewed(complete, mode):
    args, kwargs = inputs(complete, mode)
    result = ledger.project(*args, **kwargs)
    c, s, x = ledger.MODES[mode]
    assert result['mode'] == mode
    assert result['claim_count'] == 2
    assert result['citation_count'] == 4
    assert result['literal_occurrence_count'] == 7
    assert result['retained_occurrence_count'] == 7
    assert result['unretained_occurrence_count'] == 0
    assert result['claims_without_citations_count'] == 1
    assert result['selected_candidate_count'] == 2
    assert result['uncited_evidence_count'] == 1
    assert result['original_artifact_count'] == 3
    assert result['claim_review_artifact_supplied'] is c
    assert result['occurrence_selection_artifact_supplied'] is s
    assert result['context_review_artifact_supplied'] is x
    assert result['explicitly_unreviewed_claim_count'] == (1 if c else None)
    assert result['recorded_claim_disposition_count'] == (1 if c else None)
    assert result['inspection_selected_occurrence_count'] == (4 if s else None)
    assert result['retained_unselected_occurrence_count'] == (3 if s else None)
    assert result['context_count'] == (4 if x else None)
    assert result['explicitly_unreviewed_context_count'] == (1 if x else None)
    assert result['recorded_context_disposition_count'] == (3 if x else None)
    assert (result['contexts'] is not None) is x
    assert (result['claim_context_disposition_counts'] is not None) is (c and x)
    assert all(result[field] is False for field in ledger.FALSE_FIELDS)
    assert result['null_optional_counts_mean_artifact_not_supplied']
    assert result['explicitly_unreviewed_distinct_from_omitted_review_artifact']
    assert result['private_claim_quote_context_and_reason_text_excluded']
    assert result == ledger.project(*args, **kwargs)


def test_combined_ledger_retains_independent_claim_context_states_and_all_empty_groups(complete):
    args, kwargs = inputs(complete, 'combined')
    result = ledger.project(*args, **kwargs)
    first, hypothesis = result['claims']
    assert first['claim_review_state'] == 'requires_independent_verification'
    assert first['recorded_context_disposition_count'] == 3
    assert first['context_review_disposition_counts'] == {
        'unreviewed': 1, 'no_further_check_requested': 1,
        'requires_separate_source_check': 1, 'requires_separate_claim_review': 1, 'declined': 0}
    assert hypothesis['kind'] == 'hypothesis'
    assert hypothesis['claim_review_state'] == 'unreviewed'
    assert hypothesis['all_supplied_quotes_present'] is None
    assert hypothesis['has_no_supplied_citations']
    assert hypothesis['citation_count'] == 0
    assert hypothesis['context_count'] == 0
    assert hypothesis['context_review_disposition_counts'] == dict.fromkeys(context_review.STATES, 0)
    assert result['evidence'][1]['citation_count'] == 0
    assert result['evidence'][1]['inspection_selected_occurrence_count'] == 0
    assert result['evidence'][1]['context_count'] == 0
    assert result['sources'][0]['citation_count'] == 0
    assert result['sources'][0]['original_artifact_byte_count'] > 0
    assert result['sources'][0]['portable_copied_source_byte_count'] == 0
    assert result['sources'][0]['inspection_selected_distinct_source_byte_count'] == 0
    assert result['sources'][2]['original_artifact_byte_count'] > 0
    assert result['sources'][2]['portable_copied_source_byte_count'] > 0
    assert result['sources'][2]['citation_count'] == 0
    assert result['sources'][2]['context_count'] == 0
    assert [row['context_review_state'] for row in result['contexts']] == [
        'no_further_check_requested', 'requires_separate_source_check',
        'requires_separate_claim_review', 'unreviewed']
    assert all(row['claim_review_state'] == first['claim_review_state'] for row in result['contexts'])
    cross = {(row['claim_review_state'], row['context_review_state']):
             row['selected_context_occurrence_count'] for row in result['claim_context_disposition_counts']}
    assert len(cross) == len(claim_review.STATES) * len(context_review.STATES)
    assert sum(cross.values()) == 4
    assert cross['requires_independent_verification', 'no_further_check_requested'] == 1
    assert cross['requires_independent_verification', 'requires_separate_source_check'] == 1
    assert cross['unreviewed', 'unreviewed'] == 0
    assert result['claim_and_context_states_treated_as_equivalent'] is False
    assert result['disposition_disagreement_semantically_resolved'] is False


def test_private_ledger_excludes_source_claim_quote_context_and_reason_text(complete):
    args, kwargs = inputs(complete, 'combined')
    result = ledger.project(*args, **kwargs)
    raw = ledger.canonical(result)
    for prohibited in (b'SECRET', b'Private claim review reason', b'Private context review reason',
                       b'An unverified statement', b'before [MASKED] after',
                       b'Entirely omitted private artifact', b'Second retained candidate',
                       b'private suffix', b'[MASKED]'):
        assert prohibited not in raw
    assert result[ledger.PIN] == sha256(ledger.canonical(
        {key: value for key, value in result.items() if key != ledger.PIN})).hexdigest()


def test_selection_only_does_not_infer_a_context_review_even_when_occurrences_selected(complete):
    args, kwargs = inputs(complete, 'selection')
    result = ledger.project(*args, **kwargs)
    assert result['inspection_selected_occurrence_count'] == 4
    assert result['contexts'] is None
    assert result['context_count'] is None
    assert result['recorded_context_disposition_count'] is None
    assert all(row['context_count'] is None and row['context_review_disposition_counts'] is None
               for family in ('claims', 'citations', 'sources', 'evidence') for row in result[family])
    assert result['claims'][0]['claim_review_state'] is None


def test_zero_explicit_selection_is_distinct_from_not_supplied(journey):
    report = trace(journey)
    snapshot = journey[0][3]
    selected = selection_binding(report, [[], [], [], []])
    baseline = ledger.project('baseline', report, report[provenance.PIN], snapshot)
    result = ledger.project('selection', report, report[provenance.PIN], snapshot,
                            selection_binding=selected)
    assert baseline['inspection_selected_occurrence_count'] is None
    assert result['inspection_selected_occurrence_count'] == 0
    assert baseline['inspection_selected_distinct_source_byte_count'] is None
    assert result['inspection_selected_distinct_source_byte_count'] == 0
    assert result['retained_unselected_occurrence_count'] == result['retained_occurrence_count']
    assert result['context_count'] is None
    assert result['claims_without_selected_occurrences_count'] == 2
    assert all(row['occurrence_selection_state'] == 'not_selected' for row in result['citations'])


@pytest.mark.parametrize('outcome', ['insufficient_evidence', 'declined'])
def test_nonclaim_return_keeps_original_evidence_without_inventing_review(material_summary, outcome):
    original = make_journey(material_summary, outcome=outcome)
    report = trace(original, 1)
    result = ledger.project('baseline', report, report[provenance.PIN], original[0][3])
    assert result['response_outcome'] == outcome
    assert result['claims'] == []
    assert result['citations'] == []
    assert result['claim_count'] == result['citation_count'] == 0
    assert result['uncited_evidence_count'] == result['selected_candidate_count'] == 2
    assert result['original_artifact_count'] == 3
    assert result['literal_occurrence_count'] == 0
    assert result['context_count'] is None
    assert result['claim_review_disposition_counts'] is None
    assert result['claim_truth_verified'] is False


def test_bounded_occurrences_remain_unretained_not_unselected(journey):
    report = trace(journey, 1)
    selected = selection_binding(report, [[1], [1], [1], []])
    result = ledger.project('selection', report, report[provenance.PIN], journey[0][3],
                            selection_binding=selected)
    assert result['literal_occurrence_count'] == 7
    assert result['retained_occurrence_count'] == 4
    assert result['unretained_occurrence_count'] == 3
    assert result['inspection_selected_occurrence_count'] == 3
    assert result['retained_unselected_occurrence_count'] == 1
    assert result['citations'][2]['unretained_occurrence_count'] == 2


@pytest.mark.parametrize('mode,extra', [
    ('baseline', 'claim_binding'), ('baseline', 'selection_binding'),
    ('claims', 'context_binding'), ('selection', 'claim_binding'),
    ('claim-selection', 'context_binding'), ('contexts', 'claim_binding'),
])
def test_mode_refuses_unexpected_review_inputs(complete, mode, extra):
    args, kwargs = inputs(complete, mode)
    kwargs[extra] = complete[{'claim_binding': 3, 'selection_binding': 4, 'context_binding': 5}[extra]]
    with pytest.raises(ValueError):
        ledger.project(*args, **kwargs)


@pytest.mark.parametrize('missing', ['claim_binding', 'selection_binding', 'context_binding'])
def test_combined_refuses_omitted_required_review_input(complete, missing):
    args, kwargs = inputs(complete, 'combined')
    kwargs[missing] = None
    with pytest.raises(ValueError):
        ledger.project(*args, **kwargs)


@pytest.mark.parametrize('binding,index', [
    ('claim_binding', 1), ('claim_binding', 3),
    ('selection_binding', 1), ('selection_binding', 3),
    ('context_binding', 2), ('context_binding', 4),
])
def test_independent_pins_required_for_each_supplied_review_and_choices(complete, binding, index):
    args, kwargs = inputs(complete, 'combined')
    changed = list(kwargs[binding])
    changed[index] = '0' * 64
    kwargs[binding] = changed
    with pytest.raises(ValueError):
        ledger.project(*args, **kwargs)


@pytest.mark.parametrize('binding,module,key,index', [
    ('claim_binding', claim_review, claim_review.PIN, 0),
    ('selection_binding', inspection, inspection.PIN, 0),
    ('context_binding', context_review, context_review.PIN, 1),
])
def test_resealed_unrelated_review_summary_cannot_change_exact_projection(complete, binding, module, key, index):
    args, kwargs = inputs(complete, 'combined')
    value = list(kwargs[binding])
    altered = deepcopy(value[index])
    altered['citation_count'] += 1
    altered.pop(key)
    altered[key] = module.digest(altered)
    value[index:index + 2] = [altered, altered[key]]
    kwargs[binding] = value
    with pytest.raises(ValueError):
        ledger.project(*args, **kwargs)


@pytest.mark.parametrize('field', [
    'original_artifact_count', 'original_candidate_count', 'literal_occurrence_count',
    'retained_occurrence_count', 'omitted_occurrence_count', 'uncited_evidence_count',
    'retained_quote_distinct_copied_source_byte_count',
])
def test_resealed_inconsistent_provenance_denominator_refused(complete, field):
    args, kwargs = inputs(complete, 'baseline')
    changed = list(args)
    report = deepcopy(changed[1])
    report[field] += 1
    report.pop(provenance.PIN)
    report[provenance.PIN] = provenance.digest(report)
    changed[1:3] = [report, report[provenance.PIN]]
    with pytest.raises(ValueError):
        ledger.project(*changed, **kwargs)


def test_context_review_from_different_selection_is_refused(complete, journey):
    args, kwargs = inputs(complete, 'combined')
    report = complete[0]
    kwargs['selection_binding'] = selection_binding(report, [[1], [1], [1, 2], []])
    with pytest.raises(ValueError):
        ledger.project(*args, **kwargs)


def test_claim_review_from_another_return_is_refused(complete, material_summary):
    args, kwargs = inputs(complete, 'combined')
    other = make_journey(material_summary, claims=[{
        'kind': 'hypothesis', 'statement': 'Different unverified hypothesis.',
        'citations': [], 'limitations': ['Synthetic text only.'],
    }])
    kwargs['claim_binding'] = claim_binding(other[0][3], ['declined'])
    with pytest.raises(ValueError):
        ledger.project(*args, **kwargs)


@pytest.mark.parametrize('family', ledger.FAMILIES)
def test_ledger_pages_preserve_mode_and_exact_global_denominators(complete, family):
    args, kwargs = inputs(complete, 'combined')
    value = ledger.project(*args, **kwargs)
    rows = []
    offset = 0
    while True:
        page = ledger.page(value, value[ledger.PIN], family, offset, 1)
        assert page['mode'] == 'combined'
        assert page['claim_count'] == 2
        assert page['citation_count'] == 4
        assert page['literal_occurrence_count'] == 7
        assert page['inspection_selected_occurrence_count'] == 4
        assert page['context_count'] == 4
        assert page['explicitly_unreviewed_claim_count'] == 1
        assert page['explicitly_unreviewed_context_count'] == 1
        assert page['recorded_context_disposition_count'] == 3
        assert all(page[key] is False for key in ledger.FALSE_FIELDS)
        rows.extend(page['rows'])
        if page['next_offset'] is None:
            break
        offset = page['next_offset']
    assert rows == value[family]
    with pytest.raises(ValueError):
        ledger.page(value, '0' * 64, family, 0, 1)
    with pytest.raises(ValueError):
        ledger.page(value, value[ledger.PIN], family, len(rows) + 1, 1)


def test_unsupplied_optional_family_is_not_an_empty_review_page(complete):
    args, kwargs = inputs(complete, 'baseline')
    value = ledger.project(*args, **kwargs)
    for family in ('contexts', 'claim_context_disposition_counts'):
        with pytest.raises(ValueError, match='not supplied'):
            ledger.page(value, value[ledger.PIN], family, 0, 20)


@pytest.fixture
def retained_ledger_inputs(retained_context_packet, tmp_path):
    context_args, root, packet_pin = retained_context_packet
    inspection_args, selection_path, selection_pin, budget, maximum = context_args
    provenance_args, report_path, report_pin, selection_choices_path, selection_choices_pin = inspection_args
    return_args, return_root, return_pin, _ = provenance_args
    claim_value = claim_review.roster_preview(return_args, return_root, return_pin, confirmed=True)
    row = claim_value['rows'][0]
    choices = claim_review.choices_value(claim_value, claim_value[claim_review.ROSTER_PIN], [
        (row['claim_reference'], row['private_claim_row_sha256'],
         'requires_independent_verification', 'Private exact human claim reason')])
    claim_choices_path, claim_choices_pin = save(tmp_path / 'ledger-human-claim-choices.json', choices)
    claim_args = (return_args, return_root, return_pin, claim_choices_path, claim_choices_pin)
    claim_result = claim_review.result_preview(*claim_args, confirmed=True)
    claim_path = tmp_path / 'ledger-retained-claim-review.json'
    claim_review.retain(claim_review.result_preview, claim_args, claim_review.PIN,
                       target=claim_path, expected=claim_result[claim_review.PIN], confirmed=True)
    context_value = context_review.roster_preview(*retained_context_packet, confirmed=True)
    context_choices = context_review_choices(context_value, ['requires_separate_source_check'])
    context_choices_path, context_choices_pin = save(tmp_path / 'ledger-human-context-choices.json', context_choices)
    context_result_args = (*retained_context_packet, context_choices_path, context_choices_pin)
    context_result = context_review.result_preview(*context_result_args, confirmed=True)
    context_path = tmp_path / 'ledger-retained-context-review.json'
    context_review.retain(context_review.result_preview, context_result_args, context_review.PIN,
                         target=context_path, expected=context_result[context_review.PIN], confirmed=True)
    return (provenance_args, report_path, report_pin), {
        'claim': (claim_choices_path, claim_choices_pin, claim_path, claim_result[claim_review.PIN]),
        'selection': (selection_choices_path, selection_choices_pin, selection_path, selection_pin),
        'contexts': (budget, maximum, root, packet_pin, context_choices_path,
                     context_choices_pin, context_path, context_result[context_review.PIN]),
    }


def test_retained_combined_ledger_round_trip_requires_full_original_chain_and_private_bindings(
        retained_ledger_inputs, tmp_path):
    args, kwargs = retained_ledger_inputs
    args = ('combined', *args)
    with pytest.raises(ValueError):
        ledger.preview(*args, **kwargs)
    value = ledger.preview(*args, **kwargs, confirmed=True)
    assert value['claim_count'] == value['citation_count'] == value['context_count'] == 1
    assert value['claims'][0]['claim_review_state'] == 'requires_independent_verification'
    assert value['contexts'][0]['context_review_state'] == 'requires_separate_source_check'
    target = tmp_path / 'exact-private-combined-ledger.json'
    with pytest.raises(ValueError):
        ledger.retain(*args, **kwargs, target=target, expected='0' * 64, confirmed=True)
    assert not target.exists()
    assert ledger.retain(*args, **kwargs, target=target, expected=value[ledger.PIN],
                         confirmed=True) == value
    assert ledger.retain(*args, **kwargs, target=target, expected=value[ledger.PIN],
                         confirmed=True, verify=True) == value
    assert str(tmp_path).encode() not in target.read_bytes()
    assert b'Private exact human claim reason' not in target.read_bytes()
    with pytest.raises(ValueError):
        ledger.retain(*args, **kwargs, target=kwargs['claim'][0],
                      expected=value[ledger.PIN], confirmed=True)
    kwargs['contexts'][6].write_bytes(b'changed')
    with pytest.raises(ValueError):
        ledger.preview(*args, **kwargs, confirmed=True)


def test_retained_baseline_and_selection_report_do_not_require_other_review_artifacts(
        retained_ledger_inputs):
    args, kwargs = retained_ledger_inputs
    baseline = ledger.preview('baseline', *args, confirmed=True)
    selected = ledger.preview('selection', *args, selection=kwargs['selection'], confirmed=True)
    claims = ledger.preview('claims', *args, claim=kwargs['claim'], confirmed=True)
    assert baseline['context_count'] is selected['context_count'] is claims['context_count'] is None
    assert baseline['inspection_selected_occurrence_count'] is None
    assert selected['inspection_selected_occurrence_count'] == 1
    assert claims['recorded_claim_disposition_count'] == 1
    assert claims['occurrence_selection_artifact_supplied'] is False


from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_dashboard_operator as dashboard


@pytest.mark.parametrize('mode', ledger.MODES)
def test_dashboard_metadata_only_package_and_fixed_script(complete, mode):
    import base64
    import json
    args, kwargs = inputs(complete, mode)
    value = ledger.project(*args, **kwargs)
    files, result = dashboard.project(value, value[ledger.PIN], dashboard.MAX_PACKAGE_BYTES)
    assert set(files) == set(dashboard.LIMITS)
    assert result['mode'] == mode
    assert result['available_families'] == [family for family in ledger.FAMILIES if value[family] is not None]
    assert result['claim_count'] == 2
    assert result['citation_count'] == 4
    assert result['literal_occurrence_count'] == 7
    assert result['inspection_selected_occurrence_count'] == value['inspection_selected_occurrence_count']
    assert result['context_count'] == value['context_count']
    assert result['private_metadata_embedded']
    assert not result['claim_quote_context_and_reason_text_embedded']
    assert not result['source_truth_verified']
    assert not result['execution_authorized']
    assert not result['external_distribution_authorized']
    html = files[dashboard.HTML].decode('utf-8')
    data = json.loads(html.split('<script type="application/json" id="dashboard-data">', 1)[1]
                      .split('</script>', 1)[0])
    assert data['ledger'] == value
    assert data['ledger_bytes_sha256'] == sha256(ledger.canonical(value)).hexdigest()
    script = html.split('</script><script>', 1)[1].split('</script>', 1)[0]
    assert script == dashboard._script()
    script_pin = base64.b64encode(sha256(script.encode()).digest()).decode('ascii')
    assert "'sha256-" + script_pin + "'" in html
    assert "connect-src 'none'" in html
    assert result['fixed_script_bytes_sha256'] == sha256(script.encode()).hexdigest()
    for prohibited in (b'SECRET', b'Private claim review reason', b'Private context review reason',
                       b'An unverified statement', b'before [MASKED] after',
                       b'Entirely omitted private artifact', b'Second retained candidate',
                       b'private suffix'):
        assert prohibited not in files[dashboard.HTML]
        assert prohibited not in files[dashboard.RECEIPT]
    with pytest.raises(ValueError):
        dashboard.project(value, '0' * 64, dashboard.MAX_PACKAGE_BYTES)
    with pytest.raises(ValueError):
        dashboard.project(value, value[ledger.PIN], 1)


@pytest.mark.parametrize('mode', ledger.MODES)
def test_authoritative_python_ledger_is_compatible_with_exact_offline_dashboard(complete, mode):
    import json
    import shutil
    import subprocess
    node = shutil.which('node')
    if node is None:
        pytest.skip('Node required for cross-language canonical dashboard regression')
    args, kwargs = inputs(complete, mode)
    value = ledger.project(*args, **kwargs)
    files, _ = dashboard.project(value, value[ledger.PIN], dashboard.MAX_PACKAGE_BYTES)
    html = files[dashboard.HTML].decode('utf-8')
    data = json.loads(html.split('<script type="application/json" id="dashboard-data">', 1)[1]
                      .split('</script>', 1)[0])
    script_path = Path(dashboard.__file__).with_name('pilot_profile_review_ledger_dashboard.js')
    runner = """
const fs=require('node:fs');
const {createHash}=require('node:crypto');
const api=require(process.argv[1]);
const data=JSON.parse(fs.readFileSync(0,'utf8'));
const hash=async b=>createHash('sha256').update(b).digest('hex');
(async()=>{
  const value=await api.verified(data,hash);
  const views=Object.fromEntries(api.available(value).map(family=>[family,api.view(value,family,'',0,1)]));
  const result={mode:value.mode,summary:Object.fromEntries(api.summary(value)),views,
    hypothesis:api.view(value,'claims','hypothesis',0,20)};
  process.stdout.write(api.canonical(result));
})().catch(error=>{console.error(error.message);process.exitCode=2;});
"""
    completed = subprocess.run(
        [node, '-e', runner, str(script_path)], input=ledger.canonical(data),
        capture_output=True, check=True, timeout=30)
    result = json.loads(completed.stdout)
    assert result['mode'] == mode
    assert result['summary']['Returned claims'] == '2'
    assert result['summary']['Citations'] == '4'
    assert result['summary']['Literal occurrences'] == '7'
    assert result['summary']['Selected occurrences'] == (
        '4' if value['occurrence_selection_artifact_supplied'] else 'Not supplied')
    assert result['summary']['Explicitly unreviewed claims'] == (
        '1' if value['claim_review_artifact_supplied'] else 'Not supplied')
    assert result['summary']['Explicitly unreviewed contexts'] == (
        '1' if value['context_review_artifact_supplied'] else 'Not supplied')
    assert set(result['views']) == {family for family in ledger.FAMILIES if value[family] is not None}
    for family, view in result['views'].items():
        assert view['originalCount'] == len(value[family])
        assert view['filteredCount'] == len(value[family])
        assert view['limit'] == 1
        assert view['nextOffset'] == (1 if len(value[family]) > 1 else None)
    assert result['hypothesis']['filteredCount'] == 1
    assert result['hypothesis']['originalCount'] == 2
    assert result['hypothesis']['rows'][0][0] == 'R002'


def test_retained_dashboard_replays_original_ledger_and_refuses_tampered_output(
        retained_ledger_inputs, tmp_path):
    args, kwargs = retained_ledger_inputs
    args = ('combined', *args)
    result = ledger.preview(*args, **kwargs, confirmed=True)
    path = tmp_path / 'exact-private-ledger-for-dashboard.json'
    ledger.retain(*args, **kwargs, target=path, expected=result[ledger.PIN], confirmed=True)
    dashboard_args = (*args, path, result[ledger.PIN], dashboard.MAX_PACKAGE_BYTES)
    with pytest.raises(ValueError):
        dashboard.preview(*dashboard_args, **kwargs)
    preview = dashboard.preview(*dashboard_args, **kwargs, confirmed=True)
    root = tmp_path / 'exact-private-ledger-dashboard'
    with pytest.raises(ValueError):
        dashboard.retain(*dashboard_args, **kwargs, target=root, expected='0' * 64, confirmed=True)
    assert not root.exists()
    assert dashboard.retain(*dashboard_args, **kwargs, target=root,
                            expected=preview[dashboard.PIN], confirmed=True) == preview
    assert dashboard.retain(*dashboard_args, **kwargs, target=root,
                            expected=preview[dashboard.PIN], confirmed=True, verify=True) == preview
    assert str(tmp_path).encode() not in (root / dashboard.HTML).read_bytes()
    with pytest.raises(ValueError):
        dashboard.retain(*dashboard_args, **kwargs, target=root.parent,
                         expected=preview[dashboard.PIN], confirmed=True, verify=True)
    (root / dashboard.HTML).write_bytes(b'changed')
    with pytest.raises(ValueError):
        dashboard.retain(*dashboard_args, **kwargs, target=root,
                         expected=preview[dashboard.PIN], confirmed=True, verify=True)
    path.write_bytes(b'changed')
    with pytest.raises(ValueError):
        dashboard.preview(*dashboard_args, **kwargs, confirmed=True)
