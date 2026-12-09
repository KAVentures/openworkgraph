"""Source drilldown binds original retained declarations and every snapshot."""
from copy import deepcopy
from hashlib import sha256

import pytest

from evals import advisory_investigation as cli
from evals import task_context_pilot_delivery_advisory_customer_pilot_acceptance as acceptance
from evals import task_context_pilot_delivery_advisory_customer_pilot_dashboard as dashboard
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_drilldown as drill
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_index as index
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_continuity_operator as historyop
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_source_drilldown_operator as op
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator import (
    history, followup_input, change_observation, reseal)
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_operator import save


@pytest.fixture
def prepared(history):
    args, roots = history
    snapshots = [historyop._load(*row) for row in roots]
    value = followup.project(snapshots)
    return (*args, value[followup.PIN]), snapshots, value


def all_spec(value):
    return drill.specification(value, value[followup.PIN],
                               [row['item_id'] for row in value['items'][:drill.MAX_SELECTED]])


def test_all_original_item_categories_have_exact_snapshot_sources(prepared):
    base, snapshots, value = prepared
    spec = all_spec(value)
    report = drill.project(snapshots, value, base[2], spec, drill.digest(spec))
    assert drill.validate_report(snapshots, value, base[2], spec, drill.digest(spec),
                                 report, report[drill.PIN]) == report
    assert report['selected_item_count'] == len(spec['selected_item_ids'])
    assert report['unselected_item_count'] == value['item_count'] - len(spec['selected_item_ids'])
    assert report['source_observation_count'] == len(spec['selected_item_ids']) * len(snapshots)
    assert report['original_gate_state_counts'] == value['current_gate_state_counts']
    assert not report['source_truth_verified']
    assert not report['original_source_system_bytes_read']
    assert not report['original_gate_resolved']
    by_item = {row['item_id']: row for row in value['items']}
    for row in report['items']:
        original = by_item[row['item_id']]
        assert row['original_item_row_sha256'] == drill.digest(original)
        assert row['subject'] == original['subject']
        assert row['original_detail'] == original['detail']
        assert row['snapshot_observation_count'] == len(snapshots)
        for snapshot, observed in zip(snapshots, row['observations']):
            assert observed['package_sha256'] == snapshot['package_sha256']
            assert observed['package_inspection_sha256'] == snapshot['inspection_sha256']
            assert observed['source_reference_sha256'] == drill.digest({
                k: v for k, v in observed.items() if k != 'source_reference_sha256'})
            if row['kind'] in followup.KINDS[:3]:
                occurrence = next(item for item in snapshot['acceptance']['occurrences']
                                  if item['occurrence_id'] == original['subject']['occurrence_id'])
                assert observed['source_row_sha256'] == drill.digest(occurrence)
                assert observed['source_report_sha256'] == snapshot['acceptance_sha256']
            elif row['kind'] == 'criterion_gate':
                arm = next(arm for arm in snapshot['acceptance']['arms'] if arm['arm_id'] == row['subject']['arm_id'])
                gate = next(gate for gate in arm['criteria'] if gate['criterion'] == row['subject']['criterion'])
                assert observed['declared_projection'] == gate
                assert observed['source_row_sha256'] == drill.digest(gate)
            else:
                assert observed['source_report_sha256'] == snapshot['dashboard_sha256']
                assert observed['declared_projection']['state'] in drill.GAP_STATES
    projected = index.project(report, report[drill.PIN])
    assert index.validate_report(report, report[drill.PIN], projected, projected[index.PIN]) == projected
    assert projected['original_source_observation_count'] == report['source_observation_count']
    assert projected['distinct_source_reference_count'] == report['distinct_source_reference_count']
    refs = {row['source']['source_reference_sha256']: row for row in projected['references']}
    for row in projected['item_memberships']:
        assert len(row['source_reference_sha256s']) == len(snapshots)
        for pin in row['source_reference_sha256s']:
            assert row['item_id'] in refs[pin]['original_item_ids']


def test_historical_adverse_and_unknown_share_exact_reference_without_losing_membership(prepared):
    _, snapshots, _ = prepared
    snapshots = deepcopy(snapshots)
    metric = 'either_critical_failure_declared'
    change_observation(snapshots[0], 0, metric, True)
    change_observation(snapshots[1], 0, metric, None)
    value = followup.project(snapshots)
    ident = snapshots[0]['acceptance']['occurrences'][0]['occurrence_id']
    ids = [row['item_id'] for row in value['items']
           if row['subject'].get('occurrence_id') == ident and row['subject'].get('criterion') == metric]
    assert len(ids) == 2
    spec = drill.specification(value, value[followup.PIN], ids)
    report = drill.project(snapshots, value, value[followup.PIN], spec, drill.digest(spec))
    assert report['source_observation_count'] == 4
    assert report['distinct_source_reference_count'] == 2
    assert report['items'][0]['observations'] == report['items'][1]['observations']
    assert [row['declared_projection']['disposition'] for row in report['items'][0]['observations']] == [
        'adverse', 'unknown']
    projected = index.project(report, report[drill.PIN])
    assert projected['repeated_reference_membership_count'] == 2
    assert all(set(row['original_item_ids']) == set(ids) for row in projected['references'])
    assert not projected['original_gate_resolved']


def test_absent_earlier_gap_is_not_a_favorable_declaration(prepared):
    _, snapshots, _ = prepared
    snapshots = deepcopy(snapshots)
    latest = snapshots[1]['dashboard']
    source = latest['study_review_items']
    if not source:
        source.append({'code': 'synthetic_gap_for_test', 'affected_occurrence_or_source_count': None})
        latest['total_review_item_count'] += 1
        reseal(latest, dashboard.PIN)
        snapshots[1]['dashboard_sha256'] = latest[dashboard.PIN]
    code = source[0]['code']
    first = snapshots[0]['dashboard']
    first['study_review_items'] = [row for row in first['study_review_items'] if row['code'] != code]
    first['total_review_item_count'] = len(first['study_review_items']) + sum(
        len(row['review_items']) for row in first['arms'])
    reseal(first, dashboard.PIN)
    snapshots[0]['dashboard_sha256'] = first[dashboard.PIN]
    value = followup.project(snapshots)
    item = next(row for row in value['items'] if row['kind'] == 'study_review_gap' and row['subject']['code'] == code)
    spec = drill.specification(value, value[followup.PIN], [item['item_id']])
    result = drill.project(snapshots, value, value[followup.PIN], spec, drill.digest(spec))
    before, after = result['items'][0]['observations']
    assert before['declared_projection']['state'] == 'gap_not_declared'
    assert before['source_row_sha256'] is None
    assert before['declared_projection']['complete_retained_gap_roster_sha256'] == drill.digest(first['study_review_items'])
    assert after['declared_projection']['state'] == 'gap_declared'
    assert after['source_row_sha256'] == drill.digest(source[0])
    assert not result['absence_establishes_remediation']


def test_selection_rejects_bad_roster_budget_or_snapshot(prepared):
    base, snapshots, value = prepared
    spec = all_spec(value)
    ids = spec['selected_item_ids']
    for selection in ([], ids + ids, list(reversed(ids)), ['0' * 64]):
        with pytest.raises(ValueError):
            drill.specification(value, base[2], selection)
    with pytest.raises(ValueError):
        drill.specification(value, base[2], ids, 1)
    small = drill.specification(value, base[2], ids, drill.MIN_REPORT_BYTES)
    with pytest.raises(ValueError, match='byte budget'):
        drill.project(snapshots, value, base[2], small, drill.digest(small))
    with pytest.raises(ValueError):
        drill.project(list(reversed(snapshots)), value, base[2], spec, drill.digest(spec))
    with pytest.raises(ValueError):
        drill.project(snapshots, value, base[2], spec, '0' * 64)


def test_resigned_source_report_cannot_change_exact_reference_or_population(prepared):
    base, snapshots, value = prepared
    spec = all_spec(value)
    report = drill.project(snapshots, value, base[2], spec, drill.digest(spec))
    for mutation in (
        lambda x: x.update(source_truth_verified=True),
        lambda x: x.update(original_source_system_bytes_read=True),
        lambda x: x.update(source_observation_count=999),
        lambda x: x.update(distinct_source_reference_count=999),
        lambda x: x['items'][0].update(action_authorized=True),
        lambda x: x['items'][0]['observations'].reverse(),
        lambda x: x['items'][0]['observations'][0].update(source_report_sha256='0' * 64),
        lambda x: x['items'][0]['observations'][0].update(source_reference_sha256='0' * 64),
        lambda x: x['items'][0].update(declared_state_change_count=999),
    ):
        bad = deepcopy(report)
        mutation(bad)
        reseal(bad, drill.PIN)
        with pytest.raises(ValueError):
            index.project(bad, bad[drill.PIN])
        with pytest.raises(ValueError):
            drill.validate_report(snapshots, value, base[2], spec, drill.digest(spec), bad, bad[drill.PIN])


def test_local_source_drilldown_and_index_round_trip(prepared, tmp_path, capsys):
    base, snapshots, value = prepared
    ids = [row['item_id'] for row in value['items'][:3]]
    spec, receipt = op.specification_preview(base, ids, drill.MAX_BYTES, confirmed=True)
    spec_path = tmp_path / 'source-drilldown-spec.json'
    spec_pin = receipt['specification_bytes_sha256']
    assert op.specification_retain(base, ids, drill.MAX_BYTES, spec_path, spec_pin, confirmed=True) == receipt
    assert op.specification_retain(base, ids, drill.MAX_BYTES, spec_path, spec_pin,
                                   verify=True, confirmed=True) == receipt
    result = op.preview(base, spec_path, spec_pin, confirmed=True)
    expected = result[drill.PIN]
    assert expected == receipt['drilldown_sha256']
    target = tmp_path / 'source-drilldown.json'
    assert op.retain(base, spec_path, spec_pin, target, expected, confirmed=True) == result
    assert op.retain(base, spec_path, spec_pin, target, expected, verify=True, confirmed=True) == result
    assert str(tmp_path).encode() not in target.read_bytes()
    view = op.index_preview(base, spec_path, spec_pin, expected, confirmed=True)
    output = tmp_path / 'source-reference-index.json'
    assert op.index_retain(base, spec_path, spec_pin, expected, output, view[index.PIN], confirmed=True) == view
    assert op.index_retain(base, spec_path, spec_pin, expected, output, view[index.PIN],
                           verify=True, confirmed=True) == view
    assert cli.main(['customer-pilot-followup-rounds-evidence-source-drilldown', 'preview',
                     '--index', str(base[0]), '--index-sha256', base[1], '--followup-sha256', base[2],
                     '--specification', str(spec_path), '--specification-sha256', spec_pin,
                     '--confirm-local']) == 0
    assert capsys.readouterr().out.strip() == expected
    with pytest.raises(ValueError):
        op.retain(base, spec_path, spec_pin, base[0], expected, confirmed=True)
    with pytest.raises(ValueError):
        op.preview(base, spec_path, spec_pin, confirmed=False)
    spec_path.write_bytes(spec_path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        op.preview(base, spec_path, spec_pin, confirmed=True)
