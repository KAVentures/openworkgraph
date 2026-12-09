"""Bounded source-reference navigation retains exact denominator and cursor identity."""
from copy import deepcopy

import pytest

from evals import advisory_investigation as cli
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_drilldown as drill
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_index as index
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_query as query
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_source_query_operator as op
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator import (
    history, reseal)
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_source_drilldown_operator import (
    prepared, all_spec)
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_operator import save


@pytest.fixture
def indexed(prepared):
    base, snapshots, value = prepared
    spec = all_spec(value)
    report = drill.project(snapshots, value, base[2], spec, drill.digest(spec))
    source = index.project(report, report[drill.PIN])
    return base, spec, report, source


def test_page_partition_and_explicit_exact_disclosure(indexed):
    _, _, _, value = indexed
    expected = value[index.PIN]
    for limit in (1, 5, query.MAX_PAGE):
        spec = query.specification(value, expected, limit=limit)
        cursor = cursor_pin = None
        found = []
        while True:
            result = query.page(value, expected, spec, query.digest(spec), cursor, cursor_pin)
            assert result['distinct_source_reference_count'] == len(value['references'])
            assert result['matching_source_reference_count'] == len(value['references'])
            assert result['excluded_source_reference_count'] == 0
            assert result['page_offset'] == len(found)
            assert all(row['exact_source'] is None and row['original_item_ids'] is None for row in result['items'])
            assert not result['source_truth_verified']
            found.extend(row['source_reference_sha256'] for row in result['items'])
            cursor, cursor_pin = result['next_cursor'], result['next_cursor_sha256']
            if cursor is None:
                break
        assert found == [row['source']['source_reference_sha256'] for row in value['references']]
    spec = query.specification(value, expected, detail_mode='exact_source', limit=64)
    page = query.page(value, expected, spec, query.digest(spec))
    assert page['items'][0]['exact_source'] == value['references'][0]['source']
    assert page['items'][0]['original_item_ids'] == value['references'][0]['original_item_ids']


def test_exact_filters_and_empty_match_retain_original_counts(indexed):
    _, _, _, value = indexed
    expected = value[index.PIN]
    member = value['item_memberships'][0]['item_id']
    spec = query.specification(value, expected, snapshot_ordinals=[1], original_item_ids=[member])
    result = query.page(value, expected, spec, query.digest(spec))
    assert result['matching_source_reference_count'] == 1
    assert result['excluded_source_reference_count'] == len(value['references']) - 1
    assert result['items'][0]['snapshot_ordinal'] == 1
    assert result['matching_original_item_count'] >= 1
    candidate = value['references'][0]['source']
    state = query._state(candidate)
    spec = query.specification(value, expected, source_kinds=[candidate['source_kind']], states=[state])
    result = query.page(value, expected, spec, query.digest(spec))
    assert result['matching_source_reference_count'] >= 1
    assert all(row['source_kind'] == candidate['source_kind'] and row['declared_state'] == state for row in result['items'])
    # An occurrence disposition cannot be a dashboard-gap state.
    spec = query.specification(value, expected, source_kinds=[drill.SOURCE_KINDS[0]], states=['gap_declared'])
    result = query.page(value, expected, spec, query.digest(spec))
    assert result['items'] == [] and result['next_cursor'] is None


def test_stale_cursor_and_invalid_canonical_filters_refused(indexed):
    _, _, _, value = indexed
    expected = value[index.PIN]
    spec = query.specification(value, expected, limit=1)
    first = query.page(value, expected, spec, query.digest(spec))
    cursor = first['next_cursor']
    assert cursor is not None
    for changes in ({'next_offset': len(value['references'])},
                    {'previous_source_reference_sha256': '0' * 64},
                    {'source_index_sha256': '0' * 64}, {'query_sha256': '0' * 64}):
        bad = {**cursor, **changes}
        with pytest.raises(ValueError):
            query.page(value, expected, spec, query.digest(spec), bad, query.digest(bad))
    changed = query.specification(value, expected, limit=2)
    with pytest.raises(ValueError):
        query.page(value, expected, changed, query.digest(changed), cursor, first['next_cursor_sha256'])
    for options in ({'limit': 0}, {'limit': 65}, {'states': ['approved']},
                    {'snapshot_ordinals': [0]}, {'snapshot_ordinals': [2, 1]},
                    {'original_item_ids': ['0' * 64]}, {'detail_mode': 'all_private_files'}):
        with pytest.raises(ValueError):
            query.specification(value, expected, **options)


def test_resigned_source_membership_or_authority_tampering(indexed):
    _, _, _, value = indexed
    for mutate in (
        lambda x: x.update(source_truth_verified=True),
        lambda x: x.update(distinct_source_reference_count=999),
        lambda x: x.update(repeated_reference_membership_count=999),
        lambda x: x['item_memberships'][0]['source_reference_sha256s'].reverse(),
        lambda x: x['references'][0].update(original_item_ids=['0' * 64]),
        lambda x: x['references'].reverse(),
        lambda x: x['source_kind_counts'].update(dashboard_arm_gap=999),
    ):
        bad = deepcopy(value)
        mutate(bad)
        reseal(bad, index.PIN)
        with pytest.raises(ValueError):
            query.specification(bad, bad[index.PIN])


def test_local_source_query_continuation_round_trip(indexed, tmp_path, capsys):
    base, spec, report, value = indexed
    path, pin = save(tmp_path / 'source-drilldown-spec.json', spec)
    args = (base, path, pin, report[drill.PIN])
    expected = value[index.PIN]
    filters = {'limit': 1}
    query_spec, receipt = op.spec_preview(args, expected, filters, confirmed=True)
    spec_path = tmp_path / 'source-query.json'
    spec_pin = receipt['query_bytes_sha256']
    assert op.spec_retain(args, expected, filters, spec_path, spec_pin, confirmed=True) == receipt
    first = op.preview(args, expected, spec_path, spec_pin, confirmed=True)
    assert first[query.PIN] == receipt['first_page_sha256']
    cursor_path, cursor_pin = save(tmp_path / 'source-cursor.json', first['next_cursor'])
    second = op.preview(args, expected, spec_path, spec_pin, cursor_path=cursor_path,
                        cursor_pin=cursor_pin, confirmed=True)
    assert second['page_offset'] == 1
    target = tmp_path / 'source-query-page.json'
    assert op.retain(args, expected, spec_path, spec_pin, target, second[query.PIN],
                     cursor_path=cursor_path, cursor_pin=cursor_pin, confirmed=True) == second
    assert op.retain(args, expected, spec_path, spec_pin, target, second[query.PIN],
                     cursor_path=cursor_path, cursor_pin=cursor_pin, verify=True, confirmed=True) == second
    assert str(tmp_path).encode() not in target.read_bytes()
    cursor_path.write_bytes(cursor_path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        op.preview(args, expected, spec_path, spec_pin, cursor_path=cursor_path,
                   cursor_pin=cursor_pin, confirmed=True)
    with pytest.raises(SystemExit) as exc:
        cli.main(['customer-pilot-followup-rounds-evidence-source-query', '--help'])
    assert exc.value.code == 0
    assert 'usage:' in capsys.readouterr().out.lower()
