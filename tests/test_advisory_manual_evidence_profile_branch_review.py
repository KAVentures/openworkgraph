"""End-to-end explicit difference review and retained observation regressions."""
from copy import deepcopy
from hashlib import sha256

import pytest

from evals import advisory_investigation as cli
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_operator as comparison
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_operator as review
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_observations_operator as observations
from test_advisory_manual_evidence_profile_branch import population, retained, pin, save


@pytest.fixture
def roster_value(population):
    values, pins, _ = population
    report = comparison.project(values, pins, pin('private index'), [2, 3, 4, 5])
    return review.roster(report, report[comparison.PIN])


def scope_for(roster, refs):
    return review.scope(roster, roster[review.ROSTER_PIN], refs)


def choose(scope, states, reason='Private reason only'):
    entries = [(row['reference'], row['comparison_row_sha256'], state,
                None if state == 'unreviewed' else reason)
               for row, state in zip(scope['rows'], states)]
    return review.choices_value(scope, scope[review.SCOPE_PIN], entries)


def outcome(roster, scope, choices):
    return review.result(roster, roster[review.ROSTER_PIN], scope,
                         scope[review.SCOPE_PIN], choices, review.digest(choices))


def observation(roster, refs, states, reason='Private observation reason'):
    scope = scope_for(roster, refs)
    choices = choose(scope, states, reason)
    result = outcome(roster, scope, choices)
    return (scope, review.digest(scope), choices, review.digest(choices),
            result, result[review.RESULT_PIN])


def test_roster_counts_only_differences_with_exact_row_identities(population, roster_value):
    values, pins, _ = population
    report = comparison.project(values, pins, pin('private index'), [2, 3, 4, 5])
    roster = roster_value
    eligible = [row for row in report['field_comparison']
                if row['different_exact_bindings_present'] or row['absent_profile_ordinals']]
    assert len(eligible) >= 3
    assert roster['difference_row_count'] == len(eligible)
    assert roster['comparison_field_count'] == len(report['field_comparison'])
    assert roster['difference_row_count'] + roster['identical_field_count'] == roster['comparison_field_count']
    assert sum(roster['difference_kind_counts'].values()) == len(eligible)
    for index, (row, original) in enumerate(zip(roster['rows'], eligible), 1):
        assert row['reference'] == 'D%04d' % index
        assert row['comparison_row_sha256'] == review.digest(original)
        assert row['exact_binding_groups'] == original['exact_binding_groups']
        assert row['absent_profile_ordinals'] == original['absent_profile_ordinals']
    assert all(roster[field] is False for field in review.FALSE_FIELDS)


@pytest.mark.parametrize('refs', [[], ['D0000'], ['D9999'], ['D0001', 'D0001'],
                                  ['D0002', 'D0001'], [1], None, 'D0001'])
def test_scope_refuses_invalid_explicit_selections(roster_value, refs):
    with pytest.raises(ValueError):
        scope_for(roster_value, refs)


def test_scope_preserves_omissions_and_never_approves(roster_value):
    value = scope_for(roster_value, ['D0001', 'D0003'])
    assert value['selected_references'] == ['D0001', 'D0003']
    assert value['selected_difference_row_count'] == 2
    assert value['omitted_difference_row_count'] == roster_value['difference_row_count'] - 2
    assert value['rows'] == [roster_value['rows'][0], roster_value['rows'][2]]
    assert all(value[field] is False for field in review.FALSE_FIELDS)


@pytest.mark.parametrize('state', review.STATES)
def test_all_explicit_dispositions_preserved_without_reasons(roster_value, state):
    scope = scope_for(roster_value, ['D0001'])
    reason = 'Do not disclose this private reason'
    choices = choose(scope, [state], reason)
    result = outcome(roster_value, scope, choices)
    assert result['disposition_counts'][state] == 1
    assert result['disposition_recorded_count'] == int(state != 'unreviewed')
    assert result['explicitly_unreviewed_count'] == int(state == 'unreviewed')
    assert result['reviewed_rows'][0]['state'] == state
    assert result['reviewed_rows'][0]['private_reason_recorded'] is (state != 'unreviewed')
    assert reason.encode() not in review.canonical(result)
    assert not result['all_original_differences_have_dispositions']
    assert all(result[field] is False for field in review.FALSE_FIELDS)


@pytest.mark.parametrize('state,reason', [
    ('unreviewed', ''), ('unreviewed', 'Reason'),
    ('difference_noted', None), ('difference_noted', ''),
    ('difference_noted', ' trailing '), ('difference_noted', 'line\nbreak'),
    ('difference_noted', '\t'), ('difference_noted', 'x' * 501),
    ('approved', 'Reason'), ('execute', 'Reason'), (True, 'Reason'),
])
def test_reasons_and_states_fail_closed(roster_value, state, reason):
    scope = scope_for(roster_value, ['D0001'])
    row = scope['rows'][0]
    with pytest.raises(ValueError):
        review.choices_value(scope, scope[review.SCOPE_PIN],
                             [(row['reference'], row['comparison_row_sha256'], state, reason)])


@pytest.mark.parametrize('attack', ['missing', 'extra', 'wrong_row', 'wrong_scope',
                                    'duplicate', 'reorder', 'extra_field', 'wrong_format'])
def test_choices_require_exact_selected_occurrences(roster_value, attack):
    scope = scope_for(roster_value, ['D0001', 'D0002'])
    value = choose(scope, ['difference_noted', 'unreviewed'])
    if attack == 'missing':
        value['choices'].pop()
    elif attack == 'extra':
        value['choices'].append(deepcopy(value['choices'][0]))
    elif attack == 'wrong_row':
        value['choices'][0]['comparison_row_sha256'] = '0' * 64
    elif attack == 'wrong_scope':
        value['branch_review_scope_sha256'] = '0' * 64
    elif attack == 'duplicate':
        value['choices'][1] = deepcopy(value['choices'][0])
    elif attack == 'reorder':
        value['choices'].reverse()
    elif attack == 'extra_field':
        value['choices'][0]['binding_authorized'] = True
    else:
        value['format'] = 'unknown'
    with pytest.raises(ValueError):
        outcome(roster_value, scope, value)


def test_scope_resealed_with_changed_row_rejected(roster_value):
    scope = scope_for(roster_value, ['D0001'])
    scope.pop(review.SCOPE_PIN)
    scope['rows'][0] = dict(scope['rows'][0], flag='--untrusted-other-flag')
    scope[review.SCOPE_PIN] = review.digest(scope)
    choices = choose(scope, ['difference_noted'])
    with pytest.raises(ValueError):
        outcome(roster_value, scope, choices)


def test_full_review_does_not_establish_truth(roster_value):
    refs = [row['reference'] for row in roster_value['rows']]
    scope = scope_for(roster_value, refs)
    choices = choose(scope, ['difference_noted'] * len(refs))
    result = outcome(roster_value, scope, choices)
    assert result['all_original_differences_have_dispositions']
    assert result['omitted_difference_row_count'] == 0
    assert not result['source_truth_verified_by_disposition']
    assert not result['review_is_workflow_completion']
    assert not result['binding_change_authorized']


@pytest.mark.parametrize('family', ['roster', 'scope', 'result'])
def test_private_review_pages_are_exact_and_bounded(roster_value, family):
    scope = scope_for(roster_value, ['D0001', 'D0002'])
    result = outcome(roster_value, scope, choose(scope, ['difference_noted', 'unreviewed']))
    value, key, rows = {'roster': (roster_value, review.ROSTER_PIN, 'rows'),
                        'scope': (scope, review.SCOPE_PIN, 'rows'),
                        'result': (result, review.RESULT_PIN, 'reviewed_rows')}[family]
    actual, offset = [], 0
    while True:
        page = review.page(value, value[key], family, offset, 1)
        assert page['original_row_count'] == len(value[rows])
        assert all(page[field] is False for field in review.FALSE_FIELDS)
        actual.extend(page['rows'])
        if page['next_offset'] is None:
            break
        offset = page['next_offset']
    assert actual == value[rows]
    with pytest.raises(ValueError):
        review.page(value, '0' * 64, family, 0, 1)


def test_observations_distinguish_omitted_unreviewed_and_changed(roster_value):
    a = observation(roster_value, ['D0001', 'D0002'], ['difference_noted', 'unreviewed'])
    b = observation(roster_value, ['D0001', 'D0003'],
                    ['needs_independent_source_check', 'needs_separate_human_clarification'])
    c = observation(roster_value, ['D0001', 'D0002'], ['unreviewed', 'difference_noted'])
    report = observations.project(roster_value, roster_value[review.ROSTER_PIN], pin('index'), [a, b, c])
    rows = {row['reference']: row for row in report['difference_rows']}
    assert report['supplied_observation_count'] == 3
    assert report['selected_row_membership_count'] == 6
    assert report['recorded_disposition_membership_count'] == 4
    assert report['rows_selected_at_least_once'] == 3
    assert report['rows_recorded_at_least_once'] == 3
    assert report['rows_with_different_recorded_dispositions'] == 1
    assert rows['D0001']['different_recorded_dispositions']
    assert rows['D0001']['explicitly_unreviewed_observation_count'] == 1
    assert rows['D0002']['observation_memberships'][1]['state'] is None
    assert rows['D0002']['observation_memberships'][0]['state'] == 'unreviewed'
    first, second = report['adjacent_pairs']
    assert first['changed_recorded_references'] == ['D0001']
    assert first['left_only_references'] == ['D0002']
    assert first['right_only_references'] == ['D0003']
    assert second['left_recorded_right_unreviewed_references'] == ['D0001']
    assert b'Private observation reason' not in review.canonical(report)
    assert all(report[field] is False for field in observations.FALSE_FIELDS)


def test_same_disposition_does_not_authenticate_independent_reviewers(roster_value):
    a = observation(roster_value, ['D0001'], ['difference_noted'], 'First')
    b = observation(roster_value, ['D0001'], ['difference_noted'], 'Second')
    report = observations.project(roster_value, roster_value[review.ROSTER_PIN], pin('index'), [a, b])
    assert report['rows_with_same_recorded_disposition_in_every_observation'] == 1
    assert not report['independent_reviewers_verified']
    assert not report['human_agreement_is_source_truth']
    assert not report['chronological_order_verified']


@pytest.mark.parametrize('attack', ['duplicate', 'scope_pin', 'choices_pin', 'result_pin',
                                    'result_resealed', 'scope_resealed'])
def test_observations_replay_each_exact_scope_and_choices(roster_value, attack):
    a = observation(roster_value, ['D0001'], ['difference_noted'], 'First')
    b = list(observation(roster_value, ['D0001'], ['difference_noted'], 'Second'))
    if attack == 'duplicate':
        b = a
    elif attack == 'scope_pin':
        b[1] = '0' * 64
    elif attack == 'choices_pin':
        b[3] = '0' * 64
    elif attack == 'result_pin':
        b[5] = '0' * 64
    elif attack == 'result_resealed':
        b[4] = dict(b[4], disposition_recorded_count=0)
        b[4].pop(review.RESULT_PIN)
        b[4][review.RESULT_PIN] = review.digest(b[4])
        b[5] = b[4][review.RESULT_PIN]
    else:
        b[0] = dict(b[0], omitted_difference_row_count=0)
        b[0].pop(review.SCOPE_PIN)
        b[0][review.SCOPE_PIN] = review.digest(b[0])
        b[1] = review.digest(b[0])
    with pytest.raises(ValueError):
        observations.project(roster_value, roster_value[review.ROSTER_PIN], pin('index'), [a, b])


@pytest.fixture
def retained_review(retained, tmp_path):
    base_args, _ = retained
    args = (*base_args[:3], [2, 3, 4, 5])
    report = comparison.preview(*args, confirmed=True)
    target = tmp_path / 'branch-comparison.json'
    comparison.retain(*args, target=target, expected=report[comparison.PIN], confirmed=True)
    roster = review.roster_preview(args, target, report[comparison.PIN], confirmed=True)
    return (args, target, report[comparison.PIN]), roster


def retain_observation(common, roster, root, refs, states, label):
    scope, scope_pin, choices, choices_pin, result, result_pin = observation(roster, refs, states, label)
    scope_path = root / ('scope-' + label + '.json')
    choices_path = root / ('choices-' + label + '.json')
    result_path = root / ('result-' + label + '.json')
    review.retain(review.scope_preview, (*common, refs), review.SCOPE_PIN,
                  target=scope_path, expected=scope[review.SCOPE_PIN], confirmed=True)
    _, actual_choices_pin = save(choices_path, choices)
    assert actual_choices_pin == choices_pin
    args = (*common, scope_path, scope_pin, choices_path, choices_pin)
    assert review.result_preview(*args, confirmed=True) == result
    assert review.retain(review.result_preview, args, review.RESULT_PIN, target=result_path,
                         expected=result_pin, confirmed=True) == result
    assert review.retain(review.result_preview, args, review.RESULT_PIN, target=result_path,
                         expected=result_pin, verify=True, confirmed=True) == result
    return (scope_path, scope_pin, choices_path, choices_pin, result_path, result_pin)


def test_review_round_trip_and_mutated_retained_choices(retained_review, tmp_path):
    common, roster = retained_review
    entry = retain_observation(common, roster, tmp_path, ['D0001'], ['difference_noted'], 'first')
    args = (*common, *entry[:4])
    result = review.result_preview(*args, confirmed=True)
    assert result[review.RESULT_PIN] == entry[-1]
    with pytest.raises(ValueError):
        review.result_preview(*args)
    with pytest.raises(ValueError):
        review.retain(review.result_preview, args, review.RESULT_PIN, target=entry[2],
                      expected=result[review.RESULT_PIN], confirmed=True)
    entry[2].write_bytes(b'{}')
    with pytest.raises(ValueError):
        review.result_preview(*args, confirmed=True)


@pytest.fixture
def retained_observations(retained_review, tmp_path):
    common, roster = retained_review
    a = retain_observation(common, roster, tmp_path, ['D0001', 'D0002'],
                           ['difference_noted', 'unreviewed'], 'first')
    b = retain_observation(common, roster, tmp_path, ['D0001', 'D0003'],
                           ['needs_independent_source_check', 'difference_noted'], 'second')
    index = observations.index(common[2], [a, b])
    path, index_pin = save(tmp_path / 'observations-index.json', index)
    return (*common, path, index_pin), [a, b]


def test_observation_round_trip_and_pagination(retained_observations, tmp_path):
    args, entries = retained_observations
    report = observations.preview(*args, confirmed=True)
    target = tmp_path / 'observations.json'
    expected = report[observations.PIN]
    assert observations.retain(*args, target=target, expected=expected, confirmed=True) == report
    assert observations.retain(*args, target=target, expected=expected, verify=True,
                               confirmed=True) == report
    for family in observations.FAMILIES:
        first = observations.page(report, expected, family, 0, 1)
        assert first['rows'] == report[family][:1]
        assert first['original_row_count'] == len(report[family])
        assert all(first[field] is False for field in observations.FALSE_FIELDS)
    entries[1][4].write_bytes(b'{}')
    with pytest.raises(ValueError):
        observations.preview(*args, confirmed=True)


def test_observation_index_rejects_repeated_paths_and_pins(retained_observations):
    args, entries = retained_observations
    with pytest.raises(ValueError):
        observations.index(args[2], [entries[0], entries[0]])
    b = list(entries[1])
    b[0] = entries[0][0]
    with pytest.raises(ValueError):
        observations.index(args[2], [entries[0], b])


def test_review_cli_uses_explicit_disclosure(retained_review, capsys):
    common, roster = retained_review
    args, path, comparison_pin = common
    index_path, index_pin, tree_pin, selected = args
    flags = ['--index', str(index_path), '--index-sha256', index_pin,
             '--tree-sha256', tree_pin, '--comparison', str(path),
             '--comparison-sha256', comparison_pin, '--confirm-local']
    for ordinal in selected:
        flags.extend(['--profile-ordinal', str(ordinal)])
    route = 'manual-evidence-profile-branch-review'
    assert cli.main([route, 'roster-preview', *flags]) == 0
    assert capsys.readouterr().out.strip() == roster[review.ROSTER_PIN]
    page_flags = ['--review-sha256', roster[review.ROSTER_PIN]]
    with pytest.raises(SystemExit) as exc:
        cli.main([route, 'roster-page', *flags, *page_flags])
    assert exc.value.code == 2
    assert cli.main([route, 'roster-page', *flags, *page_flags, '--show-private-json']) == 0
    assert 'difference' in capsys.readouterr().out


def test_workbench_package_retains_exact_scope_and_refuses_mutation(retained_review, tmp_path):
    import base64
    import json
    from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_workbench_operator as workbench

    common, roster = retained_review
    scope = scope_for(roster, ['D0001', 'D0002'])
    scope_path = tmp_path / 'workbench-input-scope.json'
    review.retain(review.scope_preview, (*common, scope['selected_references']),
                  review.SCOPE_PIN, target=scope_path, expected=scope[review.SCOPE_PIN],
                  confirmed=True)
    scope_pin = sha256(scope_path.read_bytes()).hexdigest()
    args = (*common, scope_path, scope_pin, workbench.MAX_PACKAGE_BYTES)
    receipt = workbench.preview(*args, confirmed=True)
    assert receipt['scope_bytes_sha256'] == scope_pin
    assert receipt['branch_review_scope_sha256'] == scope[review.SCOPE_PIN]
    assert receipt['all_choices_initially_unresolved']
    assert not receipt['execution_authorized']
    assert not receipt['source_values_included']
    target = tmp_path / 'offline-workbench'
    with pytest.raises(ValueError):
        workbench.retain(*args, target=target, expected='0' * 64, confirmed=True)
    assert workbench.retain(*args, target=target, expected=receipt[workbench.PIN],
                            confirmed=True) == receipt
    assert workbench.retain(*args, target=target, expected=receipt[workbench.PIN],
                            verify=True, confirmed=True) == receipt
    assert (target / workbench.SCOPE).read_bytes() == scope_path.read_bytes()
    html = (target / workbench.HTML).read_text()
    prefix = '<script type="application/json" id="workbench-data">'
    payload = json.loads(html.split(prefix, 1)[1].split('</script>', 1)[0])
    assert payload['scope'] == scope
    assert payload['scope_bytes_sha256'] == scope_pin
    script = html.split('</script><script>', 1)[1].split('</script>', 1)[0]
    csp_pin = base64.b64encode(sha256(script.encode()).digest()).decode()
    assert "'sha256-" + csp_pin + "'" in html
    assert "connect-src 'none'" in html
    assert str(tmp_path) not in html
    assert script == workbench._script()
    (target / workbench.HTML).write_text(html + ' ')
    with pytest.raises(ValueError):
        workbench.retain(*args, target=target, expected=receipt[workbench.PIN],
                         verify=True, confirmed=True)


def test_workbench_rejects_resealed_scope_and_byte_budget(retained_review, tmp_path):
    from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_workbench_operator as workbench
    common, roster = retained_review
    scope = scope_for(roster, ['D0001'])
    with pytest.raises(ValueError):
        workbench.project(scope, review.digest(scope), 1)
    with pytest.raises(ValueError):
        workbench.project(scope, '0' * 64, workbench.MAX_PACKAGE_BYTES)
    changed = dict(scope, omitted_difference_row_count=0)
    changed.pop(review.SCOPE_PIN)
    changed[review.SCOPE_PIN] = review.digest(changed)
    path, scope_pin = save(tmp_path / 'wrong-scope.json', changed)
    with pytest.raises(ValueError):
        workbench.preview(*common, path, scope_pin, workbench.MAX_PACKAGE_BYTES, confirmed=True)


def test_checkpoint_is_not_a_final_review_input(roster_value):
    scope = scope_for(roster_value, ['D0001'])
    choices = choose(scope, ['unreviewed'])
    choices['format'] = review.PREFIX + '-checkpoint.v1'
    choices['scope_bytes_sha256'] = review.digest(scope)
    choices['unresolved_count'] = 1
    choices['execution_authorized'] = False
    with pytest.raises(ValueError):
        outcome(roster_value, scope, choices)
