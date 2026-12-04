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
    import json
    emitted = json.loads(capsys.readouterr().out)
    expected = review.page(roster, roster[review.ROSTER_PIN], 'roster', 0, 20)
    assert emitted == expected
    assert emitted['original_difference_row_count'] == roster['difference_row_count']
    assert emitted['comparison_field_count'] == roster['comparison_field_count']
    assert emitted['selected_difference_row_count'] is None
    assert emitted['omitted_difference_row_count'] is None
    assert emitted['rows'] == roster['rows'][:20]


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


from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_followup_operator as followup


@pytest.fixture
def followup_queue(roster_value):
    scope = scope_for(roster_value, ['D0001', 'D0002', 'D0003'])
    choices = choose(scope, ['needs_independent_source_check',
                             'difference_noted', 'needs_separate_human_clarification'])
    result = outcome(roster_value, scope, choices)
    return followup.queue(result, result[review.RESULT_PIN]), result


def make_followup_scope(queue, refs=('D0001', 'D0003')):
    return followup.scope(queue, queue[followup.QUEUE_PIN], refs)


def make_requests(scope):
    rows = [(row['reference'], row['reviewed_row_sha256'],
             'Private human question: ' + row['reference'],
             'Private evidence description: ' + row['reference'])
            for row in scope['rows']]
    return followup.requests_value(scope, scope[followup.SCOPE_PIN], rows)


def make_plan(queue, scope, requests):
    return followup.plan(queue, queue[followup.QUEUE_PIN], scope,
                         scope[followup.SCOPE_PIN], requests, followup.digest(requests))


def make_returns(plan, states):
    rows = [(row['reference'], row['request_row_sha256'], state,
             None if state == 'not_collected' else 'Private unverified return statement')
            for row, state in zip(plan['rows'], states)]
    return followup.returns_value(plan, plan[followup.PLAN_PIN], rows)


def test_followup_queue_includes_only_explicit_prior_eligible_dispositions(followup_queue):
    queue, result = followup_queue
    assert queue['eligible_followup_count'] == 2
    assert [row['reference'] for row in queue['rows']] == ['D0001', 'D0003']
    assert queue['eligible_disposition_counts'] == dict.fromkeys(followup.ELIGIBLE, 1)
    assert queue['original_difference_row_count'] == result['original_difference_row_count']
    assert queue['review_selected_row_count'] == 3
    assert queue['review_omitted_row_count'] == result['omitted_difference_row_count']
    for row in queue['rows']:
        original = next(item for item in result['reviewed_rows'] if item['reference'] == row['reference'])
        assert row['reviewed_row_sha256'] == followup.digest(original)
    assert all(queue[field] is False for field in followup.FALSE_FIELDS)


def test_empty_followup_queue_is_not_proof_of_completion(roster_value):
    scope = scope_for(roster_value, ['D0001', 'D0002'])
    result = outcome(roster_value, scope, choose(scope, ['unreviewed', 'difference_noted']))
    queue = followup.queue(result, result[review.RESULT_PIN])
    assert queue['rows'] == []
    assert queue['review_explicitly_unreviewed_count'] == 1
    assert not queue['review_is_workflow_completion']
    with pytest.raises(ValueError):
        make_followup_scope(queue, ['D0001'])


@pytest.mark.parametrize('bad', [[], ['D0002'], ['D9999'], ['D0001', 'D0001'],
                                 ['D0003', 'D0001'], [1], None])
def test_followup_selection_cannot_infer_or_extend_eligible_population(followup_queue, bad):
    queue, _ = followup_queue
    with pytest.raises(ValueError):
        make_followup_scope(queue, bad)


def test_followup_plan_is_exact_and_text_free(followup_queue):
    queue, _ = followup_queue
    scope = make_followup_scope(queue, ['D0003'])
    requests = make_requests(scope)
    plan = make_plan(queue, scope, requests)
    assert plan['selected_followup_count'] == 1
    assert plan['omitted_eligible_followup_count'] == 1
    assert plan['rows'][0]['reference'] == 'D0003'
    assert plan['rows'][0]['request_row_sha256'] == followup.digest(requests['requests'][0])
    assert plan['rows'][0]['collection_permission_granted'] is False
    assert plan['private_requests_bytes_sha256'] == followup.digest(requests)
    raw = followup.canonical(plan)
    assert b'Private human question' not in raw
    assert b'Private evidence description' not in raw
    assert all(plan[field] is False for field in followup.FALSE_FIELDS)


@pytest.mark.parametrize('question,evidence', [
    ('', 'Evidence'), ('Question', ''), (' x ', 'Evidence'),
    ('Question', 'new\nline'), ('x' * 1001, 'Evidence'),
    ('Question', None), (True, 'Evidence'),
])
def test_explicit_followup_text_is_bounded(followup_queue, question, evidence):
    queue, _ = followup_queue
    scope = make_followup_scope(queue, ['D0001'])
    row = scope['rows'][0]
    with pytest.raises(ValueError):
        followup.requests_value(scope, scope[followup.SCOPE_PIN],
                                [(row['reference'], row['reviewed_row_sha256'], question, evidence)])


@pytest.mark.parametrize('attack', ['missing', 'duplicate', 'reorder', 'wrong_row',
                                    'wrong_scope', 'extra_field', 'wrong_format'])
def test_request_file_binds_exact_selected_rows(followup_queue, attack):
    queue, _ = followup_queue
    scope = make_followup_scope(queue)
    requests = make_requests(scope)
    if attack == 'missing':
        requests['requests'].pop()
    elif attack == 'duplicate':
        requests['requests'][1] = deepcopy(requests['requests'][0])
    elif attack == 'reorder':
        requests['requests'].reverse()
    elif attack == 'wrong_row':
        requests['requests'][0]['reviewed_row_sha256'] = '0' * 64
    elif attack == 'wrong_scope':
        requests['branch_followup_scope_sha256'] = '0' * 64
    elif attack == 'extra_field':
        requests['requests'][0]['execution_authorized'] = True
    else:
        requests['format'] = 'unknown'
    with pytest.raises(ValueError):
        make_plan(queue, scope, requests)


@pytest.mark.parametrize('state', followup.RETURN_STATES)
def test_followup_return_is_unverified_human_statement(followup_queue, state):
    queue, _ = followup_queue
    scope = make_followup_scope(queue, ['D0001'])
    plan = make_plan(queue, scope, make_requests(scope))
    returns = make_returns(plan, [state])
    summary = followup.return_summary(plan, plan[followup.PLAN_PIN],
                                     returns, followup.digest(returns))
    assert summary['return_state_counts'][state] == 1
    assert sum(summary['return_state_counts'].values()) == 1
    assert summary['rows'][0]['prior_disposition'] == 'needs_independent_source_check'
    assert summary['rows'][0]['return_state'] == state
    assert summary['rows'][0]['statement_independently_verified'] is False
    assert summary['rows'][0]['private_note_recorded'] is (state != 'not_collected')
    assert summary['omitted_eligible_followup_count'] == 1
    assert b'Private unverified return statement' not in followup.canonical(summary)
    assert all(summary[field] is False for field in followup.FALSE_FIELDS)


@pytest.mark.parametrize('state,note', [
    ('not_collected', 'Claim'), ('not_collected', ''),
    ('material_supplied_unverified', None), ('unavailable', ''),
    ('withdrawn', 'x' * 1001), ('verified', 'Claim'),
    ('approved', 'Claim'), ('source_verified', 'Claim'), (False, None),
])
def test_return_states_cannot_assert_verification(followup_queue, state, note):
    queue, _ = followup_queue
    scope = make_followup_scope(queue, ['D0001'])
    plan = make_plan(queue, scope, make_requests(scope))
    row = plan['rows'][0]
    with pytest.raises(ValueError):
        followup.returns_value(plan, plan[followup.PLAN_PIN],
                               [(row['reference'], row['request_row_sha256'], state, note)])


@pytest.mark.parametrize('attack', ['missing', 'duplicate', 'reorder', 'wrong_request',
                                    'wrong_plan', 'extra_field', 'wrong_format'])
def test_returns_bind_exact_request_occurrence(followup_queue, attack):
    queue, _ = followup_queue
    scope = make_followup_scope(queue)
    plan = make_plan(queue, scope, make_requests(scope))
    returns = make_returns(plan, ['not_collected', 'unavailable'])
    if attack == 'missing':
        returns['returns'].pop()
    elif attack == 'duplicate':
        returns['returns'][1] = deepcopy(returns['returns'][0])
    elif attack == 'reorder':
        returns['returns'].reverse()
    elif attack == 'wrong_request':
        returns['returns'][0]['request_row_sha256'] = '0' * 64
    elif attack == 'wrong_plan':
        returns['branch_followup_plan_sha256'] = '0' * 64
    elif attack == 'extra_field':
        returns['returns'][0]['verified'] = True
    else:
        returns['format'] = 'unknown'
    with pytest.raises(ValueError):
        followup.return_summary(plan, plan[followup.PLAN_PIN], returns, followup.digest(returns))


@pytest.fixture
def retained_followup(retained_review, tmp_path):
    common, roster = retained_review
    entry = retain_observation(common, roster, tmp_path, ['D0001', 'D0002', 'D0003'],
                               ['needs_independent_source_check', 'difference_noted',
                                'needs_separate_human_clarification'], 'followup-original')
    review_args = (*common, *entry[:4])
    args = (review_args, entry[4], entry[5])
    queue = followup.queue_preview(*args, confirmed=True)
    return args, queue


def test_followup_round_trip_through_exact_original_review_and_returns(retained_followup, tmp_path):
    args, queue = retained_followup
    refs = ['D0001', 'D0003']
    scope = followup.scope_preview(*args, refs, confirmed=True)
    scope_path = tmp_path / 'followup-scope.json'
    followup.retain(followup.scope_preview, (*args, refs), followup.SCOPE_PIN,
                    target=scope_path, expected=scope[followup.SCOPE_PIN], confirmed=True)
    requests = make_requests(scope)
    requests_path, requests_pin = save(tmp_path / 'followup-requests.json', requests)
    plan_args = (*args, scope_path, followup.digest(scope), requests_path, requests_pin)
    plan = followup.plan_preview(*plan_args, confirmed=True)
    assert plan == make_plan(queue, scope, requests)
    plan_path = tmp_path / 'followup-plan.json'
    followup.retain(followup.plan_preview, plan_args, followup.PLAN_PIN,
                    target=plan_path, expected=plan[followup.PLAN_PIN], confirmed=True)
    returns = make_returns(plan, ['material_supplied_unverified', 'unavailable'])
    returns_path, returns_pin = save(tmp_path / 'followup-returns.json', returns)
    return_args = (plan_args, plan_path, plan[followup.PLAN_PIN], returns_path, returns_pin)
    summary = followup.return_preview(*return_args, confirmed=True)
    assert summary == followup.return_summary(plan, plan[followup.PLAN_PIN], returns, returns_pin)
    target = tmp_path / 'followup-summary.json'
    with pytest.raises(ValueError):
        followup.retain(followup.return_preview, return_args, followup.SUMMARY_PIN,
                        target=target, expected='0' * 64, confirmed=True)
    assert not target.exists()
    assert followup.retain(followup.return_preview, return_args, followup.SUMMARY_PIN,
                           target=target, expected=summary[followup.SUMMARY_PIN], confirmed=True) == summary
    assert followup.retain(followup.return_preview, return_args, followup.SUMMARY_PIN,
                           target=target, expected=summary[followup.SUMMARY_PIN],
                           verify=True, confirmed=True) == summary
    for original in (scope_path, requests_path, plan_path, returns_path):
        with pytest.raises(ValueError):
            followup.retain(followup.return_preview, return_args, followup.SUMMARY_PIN,
                            target=original, expected=summary[followup.SUMMARY_PIN], confirmed=True)
    requests_path.write_bytes(b'{}')
    with pytest.raises(ValueError):
        followup.return_preview(*return_args, confirmed=True)


@pytest.mark.parametrize('family', ['queue', 'scope', 'plan', 'return'])
def test_followup_pagination_keeps_original_denominator_and_no_text(followup_queue, family):
    queue, _ = followup_queue
    scope = make_followup_scope(queue)
    plan = make_plan(queue, scope, make_requests(scope))
    returns = make_returns(plan, ['not_collected', 'withdrawn'])
    summary = followup.return_summary(plan, plan[followup.PLAN_PIN],
                                     returns, followup.digest(returns))
    value, key = {'queue': (queue, followup.QUEUE_PIN),
                  'scope': (scope, followup.SCOPE_PIN),
                  'plan': (plan, followup.PLAN_PIN),
                  'return': (summary, followup.SUMMARY_PIN)}[family]
    actual, offset = [], 0
    while True:
        page = followup.page(value, value[key], family, offset, 1)
        assert page['original_difference_row_count'] == queue['original_difference_row_count']
        assert page['eligible_followup_count'] == queue['eligible_followup_count']
        assert all(page[field] is False for field in followup.FALSE_FIELDS)
        actual.extend(page['rows'])
        if page['next_offset'] is None:
            break
        offset = page['next_offset']
    assert actual == value['rows']
    assert b'Private human question' not in followup.canonical(actual)
    assert b'Private unverified return statement' not in followup.canonical(actual)


def test_followup_dispatcher_reproduces_original_review(retained_followup, capsys):
    args, queue = retained_followup
    review_args, result_path, result_pin = args
    tree_args, comparison_path, comparison_pin, scope_path, scope_pin, choices_path, choices_pin = review_args
    index_path, index_pin, tree_pin, ordinals = tree_args
    flags = ['--index', str(index_path), '--index-sha256', index_pin,
             '--tree-sha256', tree_pin, '--comparison', str(comparison_path),
             '--comparison-sha256', comparison_pin, '--confirm-local',
             '--review-scope', str(scope_path), '--review-scope-bytes-sha256', scope_pin,
             '--review-choices', str(choices_path), '--review-choices-sha256', choices_pin,
             '--retained-review-result', str(result_path), '--review-result-sha256', result_pin]
    for ordinal in ordinals:
        flags.extend(['--profile-ordinal', str(ordinal)])
    route = 'manual-evidence-profile-branch-followup'
    assert cli.main([route, 'queue-preview', *flags]) == 0
    assert capsys.readouterr().out.strip() == queue[followup.QUEUE_PIN]
    page_flags = ['--followup-sha256', queue[followup.QUEUE_PIN]]
    with pytest.raises(SystemExit) as exc:
        cli.main([route, 'queue-page', *flags, *page_flags])
    assert exc.value.code == 2
    assert cli.main([route, 'queue-page', *flags, *page_flags, '--show-private-json']) == 0
    assert 'eligible_followup_count' in capsys.readouterr().out


@pytest.mark.parametrize('states', [
    ('difference_noted', 'unreviewed', 'needs_independent_source_check'),
    ('needs_separate_human_clarification', 'difference_noted', 'unreviewed'),
])
def test_actual_browser_choices_round_trip_to_authoritative_python_validator(roster_value, states):
    """Use actual Python-produced scope and Node-produced canonical bytes."""
    import json
    from pathlib import Path
    import shutil
    import subprocess
    from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_workbench_operator as workbench

    node = shutil.which('node')
    if node is None:
        pytest.skip('Node is required for the cross-language compatibility regression')
    scope = scope_for(roster_value, ['D0001', 'D0002', 'D0003'])
    reasons = ['Résumé Å 🧪', 'Explicit human clarification', 'Independent source check']
    records = [(row['reference'], row['comparison_row_sha256'], state,
                None if state == 'unreviewed' else reason)
               for row, state, reason in zip(scope['rows'], states, reasons)]
    expected = review.choices_value(scope, scope[review.SCOPE_PIN], records)
    files, _ = workbench.project(scope, review.digest(scope), workbench.MAX_PACKAGE_BYTES)
    html = files[workbench.HTML].decode('utf-8')
    data = json.loads(html.split('<script type="application/json" id="workbench-data">', 1)[1]
                      .split('</script>', 1)[0])
    script_path = Path(workbench.__file__).with_name('pilot_profile_branch_review_workbench.js')
    runner = """
const fs=require('node:fs');
const {createHash}=require('node:crypto');
const api=require(process.argv[1]);
const value=JSON.parse(fs.readFileSync(0,'utf8'));
const hash=async b=>createHash('sha256').update(b).digest('hex');
(async()=>{
  const scope=await api.verified(value.data,hash);
  const rows=api.blank(scope);
  for(let i=0;i<rows.length;i++){
    rows[i].state=value.choices[i].state;
    rows[i].private_reason=value.choices[i].private_reason;
  }
  const output=await api.prepare(value.data,rows,false,hash);
  const restored=await api.restore(value.data,output.bytes,output.sha,hash);
  if(restored.checkpoint||restored.remaining!==0)throw Error('wrong restoration');
  process.stdout.write(Buffer.from(output.bytes));
})().catch(error=>{console.error(error.message);process.exitCode=2;});
"""
    completed = subprocess.run(
        [node, '-e', runner, str(script_path)],
        input=review.canonical({'data': data, 'choices': expected['choices']}),
        capture_output=True, check=True, timeout=30)
    assert completed.stdout == review.canonical(expected)
    choices = json.loads(completed.stdout)
    actual_pin = sha256(completed.stdout).hexdigest()
    assert actual_pin == review.digest(expected)
    assert review.validate_choices(scope, scope[review.SCOPE_PIN], choices, actual_pin) == expected
    result = outcome(roster_value, scope, choices)
    assert result['disposition_counts'] == {
        state: states.count(state) for state in review.STATES
    }
    for reason in reasons:
        assert reason.encode('utf-8') not in review.canonical(result)


def test_followup_return_rejects_resealed_authority_flags(followup_queue):
    queue, _ = followup_queue
    scope = make_followup_scope(queue)
    plan = make_plan(queue, scope, make_requests(scope))
    returns = make_returns(plan, ['not_collected', 'material_supplied_unverified'])
    summary = followup.return_summary(plan, plan[followup.PLAN_PIN],
                                     returns, followup.digest(returns))
    for field in followup.FALSE_FIELDS:
        altered = dict(summary)
        altered.pop(followup.SUMMARY_PIN)
        altered[field] = True
        altered[followup.SUMMARY_PIN] = followup.digest(altered)
        with pytest.raises(ValueError):
            followup.page(altered, altered[followup.SUMMARY_PIN], 'return', 0, 1)


def test_review_observation_pagination_refuses_resealed_authority_flags(roster_value):
    a = observation(roster_value, ['D0001'], ['difference_noted'], 'First')
    b = observation(roster_value, ['D0001'], ['unreviewed'])
    report = observations.project(roster_value, roster_value[review.ROSTER_PIN],
                                  pin('index'), [a, b])
    for field in observations.FALSE_FIELDS:
        altered = dict(report)
        altered.pop(observations.PIN)
        altered[field] = True
        altered[observations.PIN] = observations.digest(altered)
        with pytest.raises(ValueError):
            observations.page(altered, altered[observations.PIN], 'observations', 0, 1)


from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_material_operator as material


def material_descriptor(row, ordinal, raw, kind='private_text'):
    return {'ordinal': ordinal, 'reference': row['reference'],
            'request_row_sha256': row['request_row_sha256'],
            'artifact_bytes_sha256': sha256(raw).hexdigest(),
            'artifact_byte_count': len(raw), 'declared_kind': kind}


@pytest.fixture
def material_summary(followup_queue):
    queue, _ = followup_queue
    scope = make_followup_scope(queue)
    plan = make_plan(queue, scope, make_requests(scope))
    returns = make_returns(plan, ['material_supplied_unverified', 'unavailable'])
    return followup.return_summary(plan, plan[followup.PLAN_PIN], returns, followup.digest(returns))


def test_material_exact_bytes_are_retained_without_claiming_truth(material_summary):
    summary = material_summary
    a = b'Untrusted private document'
    b = b'\x00\xff binary content'
    descriptors = [material_descriptor(summary['rows'][0], 1, a),
                   material_descriptor(summary['rows'][0], 2, b, 'private_other')]
    files, receipt = material.project(summary, summary[followup.SUMMARY_PIN], pin('index'),
                                      descriptors, [a, b], material.MAX_PACKAGE_BYTES)
    assert files[material._name(1)] == a
    assert files[material._name(2)] == b
    assert files[material.RECEIPT] == material.canonical(receipt)
    assert receipt['retained_artifact_count'] == 2
    assert receipt['retained_material_byte_count'] == len(a) + len(b)
    assert receipt['material_supplied_request_count'] == 1
    assert receipt['requests'][0]['exact_artifact_ordinals'] == [1, 2]
    assert receipt['requests'][1]['exact_artifact_ordinals'] == []
    assert receipt['requests'][1]['prior_return_state'] == 'unavailable'
    assert receipt['declared_kind_counts']['private_text'] == 1
    assert receipt['declared_kind_counts']['private_other'] == 1
    assert a not in material.canonical(receipt)
    assert all(receipt[field] is False for field in material.FALSE_FIELDS)


@pytest.mark.parametrize('bad', [
    'wrong_digest', 'wrong_size', 'wrong_reference', 'wrong_request', 'wrong_kind',
    'extra_field', 'duplicate', 'empty', 'wrong_ordinal', 'wrong_bytes', 'over_budget',
])
def test_material_project_rejects_inexact_or_unselected_artifacts(material_summary, bad):
    summary = material_summary
    data = b'local material'
    row = material_descriptor(summary['rows'][0], 1, data)
    descriptors, raws, maximum = [row], [data], material.MAX_PACKAGE_BYTES
    if bad == 'wrong_digest':
        row['artifact_bytes_sha256'] = '0' * 64
    elif bad == 'wrong_size':
        row['artifact_byte_count'] += 1
    elif bad == 'wrong_reference':
        row['reference'] = summary['rows'][1]['reference']
    elif bad == 'wrong_request':
        row['request_row_sha256'] = '0' * 64
    elif bad == 'wrong_kind':
        row['declared_kind'] = 'verified_source'
    elif bad == 'extra_field':
        row['source_path'] = '/private/path'
    elif bad == 'duplicate':
        descriptors.append(dict(row, ordinal=2))
        raws.append(data)
    elif bad == 'empty':
        descriptors.clear()
        raws.clear()
    elif bad == 'wrong_ordinal':
        row['ordinal'] = True
    elif bad == 'wrong_bytes':
        raws[0] = bytearray(data)
    else:
        maximum = len(data)
    with pytest.raises(ValueError):
        material.project(summary, summary[followup.SUMMARY_PIN], pin('index'),
                         descriptors, raws, maximum)


def test_all_material_supplied_rows_must_have_exact_artifacts(followup_queue):
    queue, _ = followup_queue
    scope = make_followup_scope(queue)
    plan = make_plan(queue, scope, make_requests(scope))
    returns = make_returns(plan, ['material_supplied_unverified'] * 2)
    summary = followup.return_summary(plan, plan[followup.PLAN_PIN], returns, followup.digest(returns))
    raw = b'Only one supplied row'
    row = material_descriptor(summary['rows'][0], 1, raw)
    with pytest.raises(ValueError):
        material.project(summary, summary[followup.SUMMARY_PIN], pin('index'), [row],
                         [raw], material.MAX_PACKAGE_BYTES)


def test_material_index_rejects_path_aliases_and_wrong_return_binding(material_summary, tmp_path):
    summary = material_summary
    row = summary['rows'][0]
    target = tmp_path / 'private-original'
    first = (row['reference'], row['request_row_sha256'], target, pin('first'), 10, 'private_text')
    second = (row['reference'], row['request_row_sha256'], target, pin('second'), 10, 'private_text')
    with pytest.raises(ValueError):
        material.index(summary, summary[followup.SUMMARY_PIN], [first, second])
    value = material.index(summary, summary[followup.SUMMARY_PIN], [first])
    descriptors, paths = material.validate_index(value, material.digest(value), summary, summary[followup.SUMMARY_PIN])
    assert paths == [target]
    assert 'artifact_path' not in descriptors[0]
    assert descriptors[0]['artifact_byte_count'] == 10
    for invalid in ('0' * 64, None):
        with pytest.raises(ValueError):
            material.validate_index(value, invalid, summary, summary[followup.SUMMARY_PIN])


@pytest.fixture
def retained_material(retained_followup, tmp_path):
    args, queue = retained_followup
    refs = ['D0001', 'D0003']
    scope = followup.scope_preview(*args, refs, confirmed=True)
    scope_path = tmp_path / 'material-followup-scope.json'
    followup.retain(followup.scope_preview, (*args, refs), followup.SCOPE_PIN,
                    target=scope_path, expected=scope[followup.SCOPE_PIN], confirmed=True)
    requests_path, requests_pin = save(tmp_path / 'material-followup-requests.json', make_requests(scope))
    plan_args = (*args, scope_path, followup.digest(scope), requests_path, requests_pin)
    plan = followup.plan_preview(*plan_args, confirmed=True)
    plan_path = tmp_path / 'material-followup-plan.json'
    followup.retain(followup.plan_preview, plan_args, followup.PLAN_PIN,
                    target=plan_path, expected=plan[followup.PLAN_PIN], confirmed=True)
    returns = make_returns(plan, ['material_supplied_unverified', 'unavailable'])
    returns_path, returns_pin = save(tmp_path / 'material-followup-returns.json', returns)
    return_args = (plan_args, plan_path, plan[followup.PLAN_PIN], returns_path, returns_pin)
    summary = followup.return_preview(*return_args, confirmed=True)
    summary_path = tmp_path / 'material-return-summary.json'
    followup.retain(followup.return_preview, return_args, followup.SUMMARY_PIN,
                    target=summary_path, expected=summary[followup.SUMMARY_PIN], confirmed=True)
    artifact = tmp_path / 'private-original-material.bin'
    original = b'Private supplied material: not semantically verified'
    artifact.write_bytes(original)
    artifact.chmod(0o600)
    row = summary['rows'][0]
    index = material.index(summary, summary[followup.SUMMARY_PIN], [
        (row['reference'], row['request_row_sha256'], artifact,
         sha256(original).hexdigest(), len(original), 'private_text')])
    index_path, index_pin = save(tmp_path / 'material-index.json', index)
    return ((return_args, summary_path, summary[followup.SUMMARY_PIN], index_path,
             index_pin, material.MAX_PACKAGE_BYTES), artifact, original)


def test_material_retention_requires_fresh_confirmation_and_independent_preview(retained_material, tmp_path):
    args, artifact, original = retained_material
    controls = {'confirmed': True, 'material_retention_confirmed': True}
    with pytest.raises(ValueError):
        material.preview(*args, confirmed=True)
    with pytest.raises(ValueError):
        material.preview(*args, material_retention_confirmed=True)
    receipt = material.preview(*args, **controls)
    target = tmp_path / 'material-package'
    with pytest.raises(ValueError):
        material.retain(*args, target=target, expected='0' * 64, **controls)
    assert not target.exists()
    assert material.retain(*args, target=target, expected=receipt[material.PIN], **controls) == receipt
    assert material.retain(*args, target=target, expected=receipt[material.PIN], verify=True,
                           **controls) == receipt
    assert (target / material._name(1)).read_bytes() == original
    assert artifact.read_bytes() == original
    assert str(artifact).encode() not in (target / material.RECEIPT).read_bytes()
    assert set(p.name for p in target.iterdir()) == {material._name(1), material.RECEIPT}
    (target / material._name(1)).write_bytes(original + b'!')
    with pytest.raises(ValueError):
        material.retain(*args, target=target, expected=receipt[material.PIN], verify=True,
                        **controls)


def test_material_replay_refuses_changed_original_bytes_and_summary(retained_material):
    args, artifact, original = retained_material
    controls = {'confirmed': True, 'material_retention_confirmed': True}
    material.preview(*args, **controls)
    artifact.write_bytes(original + b'!')
    with pytest.raises(ValueError):
        material.preview(*args, **controls)
    artifact.write_bytes(original)
    args[1].write_bytes(b'{}')
    with pytest.raises(ValueError):
        material.preview(*args, **controls)


def test_material_rejects_nonprivate_or_linked_original(retained_material, tmp_path):
    import os
    args, artifact, original = retained_material
    controls = {'confirmed': True, 'material_retention_confirmed': True}
    if os.name == 'posix':
        artifact.chmod(0o644)
        with pytest.raises(ValueError):
            material.preview(*args, **controls)
        artifact.chmod(0o600)
        alias = tmp_path / 'hardlink'
        os.link(artifact, alias)
        try:
            with pytest.raises(ValueError):
                material.preview(*args, **controls)
        finally:
            alias.unlink()
    assert material.preview(*args, **controls)['retained_artifact_count'] == 1


@pytest.mark.parametrize('family', ['requests', 'artifacts'])
def test_material_pagination_and_resealed_authority_rejection(material_summary, family):
    summary = material_summary
    raw = b'opaque'
    _, receipt = material.project(summary, summary[followup.SUMMARY_PIN], pin('index'),
                                  [material_descriptor(summary['rows'][0], 1, raw)],
                                  [raw], material.MAX_PACKAGE_BYTES)
    expected = receipt[material.PIN]
    offset, rows = 0, []
    while True:
        page = material.page(receipt, expected, family, offset, 1)
        assert page['material_supplied_request_count'] == 1
        assert page['retained_artifact_count'] == 1
        assert all(page[key] is False for key in material.FALSE_FIELDS)
        rows.extend(page['rows'])
        if page['next_offset'] is None:
            break
        offset = page['next_offset']
    assert rows == receipt[family]
    for key in material.FALSE_FIELDS:
        altered = dict(receipt)
        altered.pop(material.PIN)
        altered[key] = True
        altered[material.PIN] = material.digest(altered)
        with pytest.raises(ValueError):
            material.page(altered, altered[material.PIN], family, 0, 1)


from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_excerpt_operator as excerpt


@pytest.fixture
def excerpt_source(material_summary):
    summary = material_summary
    a = 'Private header\nRésumé 🧪\nPrivate tail'.encode()
    b = b'Unselected artifact'
    c = b'\x00\xff'
    row = summary['rows'][0]
    descriptors = [material_descriptor(row, 1, a),
                   material_descriptor(row, 2, b, 'private_structured_data'),
                   material_descriptor(row, 3, c, 'private_other')]
    files, receipt = material.project(summary, summary[followup.SUMMARY_PIN], pin('index'),
                                      descriptors, [a, b, c], material.MAX_PACKAGE_BYTES)
    return files, receipt, a, b, c


def scope_entry(receipt, files, ordinal, start, end):
    artifact = receipt['artifacts'][ordinal - 1]
    raw = files[artifact['retained_filename']][start:end]
    return (ordinal, artifact['artifact_bytes_sha256'], start, end, sha256(raw).hexdigest())


def test_excerpt_exact_utf8_bytes_and_all_omitted_denominators(excerpt_source):
    import json
    files, receipt, a, b, c = excerpt_source
    start, end = a.index('Résumé'.encode()), a.index(b'\nPrivate tail')
    entries = [scope_entry(receipt, files, 1, start, end)]
    scope = excerpt.scope_value(receipt, receipt[material.PIN], entries)
    output, result = excerpt.project(receipt, receipt[material.PIN], files, scope,
                                      excerpt.digest(scope), excerpt.MAX_PACKAGE_BYTES)
    packet = json.loads(output[excerpt.PACKET_FILE])
    assert packet['excerpts'][0]['text'] == 'Résumé 🧪'
    assert packet['excerpts'][0]['text'].encode() == a[start:end]
    assert packet['excerpts'][0]['excerpt_bytes_sha256'] == sha256(a[start:end]).hexdigest()
    assert packet['excerpts'][0]['request_reference'] == receipt['artifacts'][0]['reference']
    assert packet['excerpts'][0]['untrusted_text'] is True
    assert result['original_artifact_count'] == 3
    assert result['selected_artifact_count'] == 1
    assert result['omitted_artifact_count'] == 2
    assert result['selected_byte_count'] == end - start
    assert result['omitted_material_byte_count'] == len(a) + len(b) + len(c) - (end - start)
    assert result['artifacts'][0]['omitted_byte_count'] == len(a) - (end - start)
    assert result['artifacts'][1]['omitted_byte_count'] == len(b)
    assert result['artifacts'][2]['omitted_byte_count'] == len(c)
    assert all(result[field] is False and packet[field] is False for field in excerpt.FALSE_FIELDS)
    assert 'text' not in result['excerpts'][0]
    assert b'Private header' not in output[excerpt.PACKET_FILE]
    assert b'Private tail' not in output[excerpt.PACKET_FILE]
    assert b'Unselected artifact' not in output[excerpt.PACKET_FILE]


@pytest.mark.parametrize('bad', [
    'wrong_artifact_digest', 'wrong_excerpt_digest', 'zero_length', 'negative_start',
    'end_beyond_artifact', 'bool_ordinal', 'wrong_ordinal', 'nontext_kind',
    'overlap', 'out_of_order', 'split_multibyte', 'wrong_scope_pin', 'budget',
])
def test_excerpt_rejects_bad_explicit_ranges(excerpt_source, bad):
    files, receipt, a, b, c = excerpt_source
    entries = [list(scope_entry(receipt, files, 1, 0, 7))]
    maximum = excerpt.MAX_PACKAGE_BYTES
    with pytest.raises((ValueError, UnicodeError)):
        if bad == 'wrong_artifact_digest':
            entries[0][1] = '0' * 64
        elif bad == 'wrong_excerpt_digest':
            entries[0][4] = '0' * 64
        elif bad == 'zero_length':
            entries[0][3] = 0
        elif bad == 'negative_start':
            entries[0][2] = -1
        elif bad == 'end_beyond_artifact':
            entries[0][3] = len(a) + 1
        elif bad == 'bool_ordinal':
            entries[0][0] = True
        elif bad == 'wrong_ordinal':
            entries[0][0] = 99
        elif bad == 'nontext_kind':
            entries = [scope_entry(receipt, files, 3, 0, len(c))]
        elif bad == 'overlap':
            entries.append(scope_entry(receipt, files, 1, 5, 10))
        elif bad == 'out_of_order':
            entries = [scope_entry(receipt, files, 2, 0, 1),
                       scope_entry(receipt, files, 1, 0, 1)]
        elif bad == 'split_multibyte':
            start = a.index('é'.encode())
            entries = [scope_entry(receipt, files, 1, start, start + 1)]
        elif bad == 'budget':
            maximum = 1
        scope = excerpt.scope_value(receipt, receipt[material.PIN], entries)
        expected = '0' * 64 if bad == 'wrong_scope_pin' else excerpt.digest(scope)
        excerpt.project(receipt, receipt[material.PIN], files, scope, expected, maximum)


def test_adjacent_ranges_and_full_artifact_coverage_are_not_semantic_coverage(excerpt_source):
    files, receipt, a, b, _ = excerpt_source
    scope = excerpt.scope_value(receipt, receipt[material.PIN], [
        scope_entry(receipt, files, 1, 0, 7),
        scope_entry(receipt, files, 1, 7, len(a)),
        scope_entry(receipt, files, 2, 0, len(b))])
    _, result = excerpt.project(receipt, receipt[material.PIN], files, scope,
                                excerpt.digest(scope), excerpt.MAX_PACKAGE_BYTES)
    assert result['artifacts'][0]['entire_artifact_selected']
    assert result['artifacts'][1]['entire_artifact_selected']
    assert not result['artifacts'][2]['entire_artifact_selected']
    assert result['selected_byte_count'] == len(a) + len(b)
    assert not result['excerpt_sufficiency_verified']
    assert not result['source_redaction_verified']
    assert not result['external_distribution_authorized']


@pytest.mark.parametrize('raw', [b' ', b'\xff', b'x\x00y', 'x\u202ey'.encode(), b'\t\n'])
def test_nonempty_utf8_without_control_or_format_characters_required(material_summary, raw):
    summary = material_summary
    files, receipt = material.project(summary, summary[followup.SUMMARY_PIN], pin('index'),
                                      [material_descriptor(summary['rows'][0], 1, raw)], [raw],
                                      material.MAX_PACKAGE_BYTES)
    scope = excerpt.scope_value(receipt, receipt[material.PIN],
                                 [scope_entry(receipt, files, 1, 0, len(raw))])
    with pytest.raises((ValueError, UnicodeError)):
        excerpt.project(receipt, receipt[material.PIN], files, scope,
                        excerpt.digest(scope), excerpt.MAX_PACKAGE_BYTES)


def test_excerpt_rejects_mutation_of_even_unselected_material(excerpt_source):
    files, receipt, a, b, c = excerpt_source
    scope = excerpt.scope_value(receipt, receipt[material.PIN],
                                [scope_entry(receipt, files, 1, 0, 7)])
    changed = dict(files)
    changed[material._name(2)] = b + b'!'
    with pytest.raises(ValueError):
        excerpt.project(receipt, receipt[material.PIN], changed, scope,
                        excerpt.digest(scope), excerpt.MAX_PACKAGE_BYTES)
    changed = dict(files, unexpected=b'new file')
    with pytest.raises(ValueError):
        excerpt.project(receipt, receipt[material.PIN], changed, scope,
                        excerpt.digest(scope), excerpt.MAX_PACKAGE_BYTES)


@pytest.fixture
def retained_excerpt(retained_material, tmp_path):
    material_args, artifact, raw = retained_material
    controls = {'confirmed': True, 'material_retention_confirmed': True}
    receipt = material.preview(*material_args, **controls)
    material_root = tmp_path / 'exact-material-original-package'
    material.retain(*material_args, target=material_root, expected=receipt[material.PIN],
                    **controls)
    selected = raw[:24]
    scope = excerpt.scope_value(receipt, receipt[material.PIN], [
        (1, sha256(raw).hexdigest(), 0, len(selected), sha256(selected).hexdigest())])
    path, scope_pin = save(tmp_path / 'exact-excerpt-scope.json', scope)
    args = (material_args, material_root, receipt[material.PIN], path, scope_pin,
            excerpt.MAX_PACKAGE_BYTES)
    return args, selected, artifact


def test_excerpt_round_trip_and_privacy_boundaries(retained_excerpt, tmp_path):
    import json
    args, selected, artifact = retained_excerpt
    controls = {'confirmed': True, 'local_text_selection_confirmed': True}
    with pytest.raises(ValueError):
        excerpt.preview(*args, confirmed=True)
    with pytest.raises(ValueError):
        excerpt.preview(*args, local_text_selection_confirmed=True)
    receipt = excerpt.preview(*args, **controls)
    root = tmp_path / 'exact-excerpt-package'
    with pytest.raises(ValueError):
        excerpt.retain(*args, target=root, expected='0' * 64, **controls)
    assert not root.exists()
    assert excerpt.retain(*args, target=root, expected=receipt[excerpt.PIN], **controls) == receipt
    assert excerpt.retain(*args, target=root, expected=receipt[excerpt.PIN], verify=True,
                          **controls) == receipt
    assert set(p.name for p in root.iterdir()) == set(excerpt.LIMITS)
    packet_raw = (root / excerpt.PACKET_FILE).read_bytes()
    packet = json.loads(packet_raw)
    assert packet['excerpts'][0]['text'].encode() == selected
    assert str(artifact).encode() not in packet_raw
    assert str(tmp_path).encode() not in (root / excerpt.RECEIPT).read_bytes()
    assert selected not in (root / excerpt.RECEIPT).read_bytes()
    (root / excerpt.PACKET_FILE).write_bytes(packet_raw + b' ')
    with pytest.raises(ValueError):
        excerpt.retain(*args, target=root, expected=receipt[excerpt.PIN], verify=True,
                       **controls)


def test_excerpt_replays_retained_material_package_not_only_original_sources(retained_excerpt):
    args, selected, artifact = retained_excerpt
    controls = {'confirmed': True, 'local_text_selection_confirmed': True}
    assert excerpt.preview(*args, **controls)['selected_byte_count'] == len(selected)
    retained_file = args[1] / material._name(1)
    retained_file.write_bytes(retained_file.read_bytes() + b'!')
    with pytest.raises(ValueError):
        excerpt.preview(*args, **controls)


@pytest.mark.parametrize('family', ['artifacts', 'excerpts'])
def test_excerpt_pages_do_not_print_text_and_preserve_byte_denominators(excerpt_source, family):
    files, receipt, a, b, c = excerpt_source
    scope = excerpt.scope_value(receipt, receipt[material.PIN], [
        scope_entry(receipt, files, 1, 0, 7)])
    _, result = excerpt.project(receipt, receipt[material.PIN], files, scope,
                                excerpt.digest(scope), excerpt.MAX_PACKAGE_BYTES)
    actual, offset = [], 0
    while True:
        page = excerpt.page(result, result[excerpt.PIN], family, offset, 1)
        assert page['original_material_byte_count'] == len(a) + len(b) + len(c)
        assert page['selected_byte_count'] == 7
        assert page['omitted_material_byte_count'] == len(a) + len(b) + len(c) - 7
        assert all(page[key] is False for key in excerpt.FALSE_FIELDS)
        actual.extend(page['rows'])
        if page['next_offset'] is None:
            break
        offset = page['next_offset']
    assert actual == result[family]
    assert all('text' not in row for row in actual)


from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_excerpt_workbench_operator as excerpt_workbench


def test_excerpt_workbench_package_contains_metadata_not_material(excerpt_source):
    import base64
    import json
    files, receipt, a, b, c = excerpt_source
    output, result = excerpt_workbench.project(receipt, receipt[material.PIN],
                                                excerpt_workbench.MAX_PACKAGE_BYTES)
    assert set(output) == set(excerpt_workbench.LIMITS)
    assert output[excerpt_workbench.MATERIAL_RECEIPT] == material.canonical(receipt)
    assert result['eligible_text_artifact_count'] == 2
    assert result['retained_artifact_count'] == 3
    assert result['source_text_embedded'] is False
    assert result['external_distribution_authorized'] is False
    html = output[excerpt_workbench.HTML].decode('utf-8')
    data = json.loads(html.split('<script type="application/json" id="workbench-data">', 1)[1]
                      .split('</script>', 1)[0])
    assert data['receipt'] == receipt
    assert data['receipt_bytes_sha256'] == material.digest(receipt)
    script = html.split('</script><script>', 1)[1].split('</script>', 1)[0]
    csp = base64.b64encode(sha256(script.encode()).digest()).decode()
    assert "'sha256-" + csp + "'" in html
    assert "connect-src 'none'" in html
    assert script == excerpt_workbench._script()
    for raw in (a, b):
        assert raw not in output[excerpt_workbench.HTML]
        assert raw not in output[excerpt_workbench.RECEIPT]
    with pytest.raises(ValueError):
        excerpt_workbench.project(receipt, '0' * 64, excerpt_workbench.MAX_PACKAGE_BYTES)
    with pytest.raises(ValueError):
        excerpt_workbench.project(receipt, receipt[material.PIN], 1)


def test_excerpt_workbench_reproduces_original_material_and_verifies_exact_package(retained_excerpt, tmp_path):
    args, selected, artifact = retained_excerpt
    material_args, original_root, original_pin = args[:3]
    workbench_args = (material_args, original_root, original_pin,
                      excerpt_workbench.MAX_PACKAGE_BYTES)
    with pytest.raises(ValueError):
        excerpt_workbench.preview(*workbench_args)
    receipt = excerpt_workbench.preview(*workbench_args, confirmed=True)
    target = tmp_path / 'exact-private-excerpt-workbench'
    with pytest.raises(ValueError):
        excerpt_workbench.retain(*workbench_args, target=target, expected='0' * 64,
                                 confirmed=True)
    assert not target.exists()
    assert excerpt_workbench.retain(*workbench_args, target=target,
                                    expected=receipt[excerpt_workbench.PIN],
                                    confirmed=True) == receipt
    assert excerpt_workbench.retain(*workbench_args, target=target,
                                    expected=receipt[excerpt_workbench.PIN],
                                    confirmed=True, verify=True) == receipt
    assert (target / excerpt_workbench.MATERIAL_RECEIPT).read_bytes() == (
        original_root / material.RECEIPT).read_bytes()
    assert str(artifact).encode() not in (target / excerpt_workbench.HTML).read_bytes()
    (target / excerpt_workbench.HTML).write_bytes(b'changed')
    with pytest.raises(ValueError):
        excerpt_workbench.retain(*workbench_args, target=target,
                                 expected=receipt[excerpt_workbench.PIN],
                                 confirmed=True, verify=True)


def test_browser_authored_excerpt_scope_matches_authoritative_python_bytes(excerpt_source):
    import json
    from pathlib import Path
    import shutil
    import subprocess
    node = shutil.which('node')
    if node is None:
        pytest.skip('Node required for cross-language canonical byte selection regression')
    files, receipt, a, b, c = excerpt_source
    output, _ = excerpt_workbench.project(receipt, receipt[material.PIN],
                                           excerpt_workbench.MAX_PACKAGE_BYTES)
    html = output[excerpt_workbench.HTML].decode('utf-8')
    data = json.loads(html.split('<script type="application/json" id="workbench-data">', 1)[1]
                      .split('</script>', 1)[0])
    script_path = Path(excerpt_workbench.__file__).with_name('pilot_profile_material_excerpt_workbench.js')
    runner = """
const fs=require('node:fs');
const {createHash}=require('node:crypto');
const api=require(process.argv[1]);
const value=JSON.parse(fs.readFileSync(0,'utf8'));
const hash=async b=>createHash('sha256').update(b).digest('hex');
(async()=>{
  const loaded=await api.load(value.data,1,Uint8Array.from(value.raw),hash);
  const a=loaded.text.indexOf('Résumé'),b=loaded.text.indexOf('\\nPrivate tail');
  const selected=await api.choose(value.data,loaded,a,b,hash);
  const result=await api.prepare(value.data,[selected],hash);
  process.stdout.write(Buffer.from(result.bytes));
})().catch(error=>{console.error(error.message);process.exitCode=2;});
"""
    completed = subprocess.run(
        [node, '-e', runner, str(script_path)],
        input=material.canonical({'data': data, 'raw': list(a)}),
        capture_output=True, check=True, timeout=30)
    start, end = a.index('Résumé'.encode()), a.index(b'\nPrivate tail')
    expected = excerpt.scope_value(receipt, receipt[material.PIN], [
        scope_entry(receipt, files, 1, start, end)])
    assert completed.stdout == excerpt.canonical(expected)
    scope = json.loads(completed.stdout)
    packet, result = excerpt.project(receipt, receipt[material.PIN], files, scope,
                                      sha256(completed.stdout).hexdigest(),
                                      excerpt.MAX_PACKAGE_BYTES)
    assert result['selected_byte_count'] == end - start
    assert json.loads(packet[excerpt.PACKET_FILE])['excerpts'][0]['text'] == 'Résumé 🧪'


from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_mask_operator as masking


@pytest.fixture
def mask_source(excerpt_source):
    files, receipt, a, b, _ = excerpt_source
    scope = excerpt.scope_value(receipt, receipt[material.PIN], [
        scope_entry(receipt, files, 1, 0, len(a)),
        scope_entry(receipt, files, 2, 0, len(b))])
    package, result = excerpt.project(receipt, receipt[material.PIN], files, scope,
                                      excerpt.digest(scope), excerpt.MAX_PACKAGE_BYTES)
    return package, result, a, b


def mask_entry(receipt, ordinal, state, ranges=()):
    row = receipt['excerpts'][ordinal - 1]
    return (row['excerpt_reference'], row['excerpt_bytes_sha256'], state, ranges)


def mask_choices(receipt, entries):
    return masking.choices_value(receipt, receipt[excerpt.PIN], entries)


def masked_package(files, receipt, choices, maximum=masking.MAX_PACKAGE_BYTES):
    return masking.project(receipt, receipt[excerpt.PIN], files, choices,
                           masking.digest(choices), maximum)


def test_mask_replaces_exact_unicode_ranges_and_omits_complete_excerpt(mask_source):
    import json
    files, receipt, a, b = mask_source
    start, end = a.index('Résumé'.encode()), a.index(b'\nPrivate tail')
    choices = mask_choices(receipt, [
        mask_entry(receipt, 1, 'mask_ranges', [(start, end)]),
        mask_entry(receipt, 2, 'omit_entirely')])
    output, result = masked_package(files, receipt, choices)
    candidate = json.loads(output[masking.PACKET_FILE])
    expected = a[:start] + masking.MARKER.encode() + a[end:]
    assert candidate['excerpts'] == [{
        'reference': 'C001', 'text': expected.decode(),
        'contains_explicit_mask_markers': True, 'untrusted_text': True}]
    assert result['original_excerpt_count'] == 2
    assert result['candidate_excerpt_count'] == 1
    assert result['omitted_excerpt_count'] == 1
    assert result['masked_original_byte_count'] == end - start
    assert result['omitted_original_byte_count'] == len(b)
    assert result['retained_original_byte_count'] == len(a) - (end - start)
    assert result['output_text_byte_count'] == len(expected)
    assert result['original_excerpt_byte_count'] == len(a) + len(b)
    assert result['original_unselected_material_byte_count'] == receipt['omitted_material_byte_count']
    assert result['choices'][1]['candidate_reference'] is None
    assert result['candidate_bytes_sha256'] == sha256(output[masking.PACKET_FILE]).hexdigest()
    assert result['candidate_byte_count'] == len(output[masking.PACKET_FILE])
    assert b not in output[masking.PACKET_FILE]
    assert 'Résumé' not in candidate['excerpts'][0]['text']
    for original in receipt['excerpts']:
        assert original['excerpt_bytes_sha256'].encode() not in output[masking.PACKET_FILE]
        assert original['artifact_bytes_sha256'].encode() not in output[masking.PACKET_FILE]
        assert original['request_row_sha256'].encode() not in output[masking.PACKET_FILE]
    assert 'start_byte' not in candidate['excerpts'][0]
    assert 'artifact_ordinal' not in candidate['excerpts'][0]
    assert 'text' not in result['choices'][0]
    assert all(result[field] is False for field in masking.FALSE_FIELDS)
    assert candidate['external_distribution_authorized'] is False
    assert candidate['execution_authorized'] is False


def test_retain_exact_is_explicit_and_never_automatic_disclosure(mask_source):
    import json
    files, receipt, a, b = mask_source
    choices = mask_choices(receipt, [
        mask_entry(receipt, 1, 'retain_exact'),
        mask_entry(receipt, 2, 'retain_exact')])
    output, result = masked_package(files, receipt, choices)
    packet = json.loads(output[masking.PACKET_FILE])
    assert [row['text'].encode() for row in packet['excerpts']] == [a, b]
    assert [row['reference'] for row in packet['excerpts']] == ['C001', 'C002']
    assert not any(row['contains_explicit_mask_markers'] for row in packet['excerpts'])
    assert result['state_counts']['retain_exact'] == 2
    assert result['masked_original_byte_count'] == 0
    assert result['omitted_original_byte_count'] == 0
    assert result['retained_original_byte_count'] == len(a) + len(b)
    assert result['all_sensitive_data_removed_verified'] is False


def test_adjacent_masks_have_deterministic_fixed_markers(mask_source):
    import json
    files, receipt, a, b = mask_source
    choices = mask_choices(receipt, [
        mask_entry(receipt, 1, 'mask_ranges', [(0, 3), (3, 7)]),
        mask_entry(receipt, 2, 'retain_exact')])
    output, result = masked_package(files, receipt, choices)
    packet = json.loads(output[masking.PACKET_FILE])
    assert packet['excerpts'][0]['text'].encode() == masking.MARKER.encode() * 2 + a[7:]
    assert result['mask_range_count'] == 2
    assert result['masked_original_byte_count'] == 7
    assert result['output_text_byte_count'] == len(a) + len(b) - 7 + 2 * len(masking.MARKER)


@pytest.mark.parametrize('bad', [
    'missing', 'duplicate', 'reorder', 'wrong_reference', 'wrong_pin', 'unknown_state',
    'extra_field', 'overlap', 'unordered', 'zero_length', 'negative', 'out_of_bounds',
    'bool_offset', 'mask_empty', 'retain_with_range', 'omit_with_range',
    'mask_entire', 'omit_all', 'wrong_scope_pin', 'wrong_choices_pin',
    'split_multibyte', 'budget',
])
def test_mask_refuses_inexact_or_unbounded_human_choices(mask_source, bad):
    files, receipt, a, b = mask_source
    entries = [list(mask_entry(receipt, 1, 'mask_ranges', [(0, 2)])),
               list(mask_entry(receipt, 2, 'retain_exact'))]
    with pytest.raises((ValueError, UnicodeError)):
        if bad == 'missing':
            entries.pop()
        elif bad == 'duplicate':
            entries[1] = entries[0]
        elif bad == 'reorder':
            entries.reverse()
        elif bad == 'wrong_reference':
            entries[0][0] = 'E999'
        elif bad == 'wrong_pin':
            entries[0][1] = '0' * 64
        elif bad == 'unknown_state':
            entries[0][2] = 'approve_disclosure'
        elif bad == 'overlap':
            entries[0][3] = [(0, 3), (2, 5)]
        elif bad == 'unordered':
            entries[0][3] = [(3, 5), (0, 2)]
        elif bad == 'zero_length':
            entries[0][3] = [(2, 2)]
        elif bad == 'negative':
            entries[0][3] = [(-1, 2)]
        elif bad == 'out_of_bounds':
            entries[0][3] = [(0, len(a) + 1)]
        elif bad == 'bool_offset':
            entries[0][3] = [(False, 2)]
        elif bad == 'mask_empty':
            entries[0][3] = []
        elif bad == 'retain_with_range':
            entries[1][3] = [(0, 1)]
        elif bad == 'omit_with_range':
            entries[0][2] = 'omit_entirely'
        elif bad == 'mask_entire':
            entries[0][3] = [(0, len(a))]
        elif bad == 'omit_all':
            entries = [mask_entry(receipt, n, 'omit_entirely') for n in (1, 2)]
        elif bad == 'split_multibyte':
            start = a.index('é'.encode())
            entries[0][3] = [(start, start + 1)]
        choices = mask_choices(receipt, entries)
        if bad == 'extra_field':
            choices['choices'][0]['authorized'] = True
        elif bad == 'wrong_scope_pin':
            choices['branch_followup_excerpt_package_sha256'] = '0' * 64
        expected = '0' * 64 if bad == 'wrong_choices_pin' else masking.digest(choices)
        masking.project(receipt, receipt[excerpt.PIN], files, choices, expected,
                        1 if bad == 'budget' else masking.MAX_PACKAGE_BYTES)


def test_mask_replays_exact_packet_including_omitted_rows(mask_source):
    import json
    files, receipt, a, b = mask_source
    choices = mask_choices(receipt, [
        mask_entry(receipt, 1, 'retain_exact'),
        mask_entry(receipt, 2, 'omit_entirely')])
    packet = json.loads(files[excerpt.PACKET_FILE])
    packet['excerpts'][1]['text'] += '!'
    altered = dict(files)
    altered[excerpt.PACKET_FILE] = excerpt.canonical(packet)
    with pytest.raises(ValueError):
        masked_package(altered, receipt, choices)
    altered = dict(files, unexpected=b'new file')
    with pytest.raises(ValueError):
        masked_package(altered, receipt, choices)


@pytest.fixture
def retained_mask(retained_excerpt, tmp_path):
    excerpt_args, selected, _ = retained_excerpt
    controls = {'confirmed': True, 'local_text_selection_confirmed': True}
    receipt = excerpt.preview(*excerpt_args, **controls)
    root = tmp_path / 'exact-original-excerpt-package'
    excerpt.retain(*excerpt_args, target=root, expected=receipt[excerpt.PIN], **controls)
    choices = mask_choices(receipt, [
        mask_entry(receipt, 1, 'mask_ranges', [(0, 7)])])
    path, choices_pin = save(tmp_path / 'exact-private-mask-choices.json', choices)
    args = (excerpt_args, root, receipt[excerpt.PIN], path, choices_pin,
            masking.MAX_PACKAGE_BYTES)
    return args, selected


def test_mask_round_trip_private_candidate_and_exact_original_chain(retained_mask, tmp_path):
    import json
    args, selected = retained_mask
    controls = {'confirmed': True, 'mask_choices_confirmed': True}
    with pytest.raises(ValueError):
        masking.preview(*args, confirmed=True)
    with pytest.raises(ValueError):
        masking.preview(*args, mask_choices_confirmed=True)
    receipt = masking.preview(*args, **controls)
    target = tmp_path / 'exact-masked-candidate-package'
    with pytest.raises(ValueError):
        masking.retain(*args, target=target, expected='0' * 64, **controls)
    assert not target.exists()
    assert masking.retain(*args, target=target, expected=receipt[masking.PIN], **controls) == receipt
    assert masking.retain(*args, target=target, expected=receipt[masking.PIN],
                          verify=True, **controls) == receipt
    assert set(p.name for p in target.iterdir()) == set(masking.LIMITS)
    packet_raw = (target / masking.PACKET_FILE).read_bytes()
    packet = json.loads(packet_raw)
    assert packet['excerpts'][0]['text'].encode() == masking.MARKER.encode() + selected[7:]
    assert str(tmp_path).encode() not in packet_raw
    assert selected not in packet_raw
    (target / masking.PACKET_FILE).write_bytes(packet_raw + b' ')
    with pytest.raises(ValueError):
        masking.retain(*args, target=target, expected=receipt[masking.PIN],
                       verify=True, **controls)


def test_mask_refuses_retained_excerpt_mutation(retained_mask):
    args, _ = retained_mask
    controls = {'confirmed': True, 'mask_choices_confirmed': True}
    masking.preview(*args, **controls)
    retained = args[1] / excerpt.PACKET_FILE
    retained.write_bytes(retained.read_bytes() + b' ')
    with pytest.raises(ValueError):
        masking.preview(*args, **controls)


def test_mask_pages_keep_exact_denominators_without_text(mask_source):
    files, receipt, a, b = mask_source
    choices = mask_choices(receipt, [
        mask_entry(receipt, 1, 'mask_ranges', [(0, 3)]),
        mask_entry(receipt, 2, 'omit_entirely')])
    _, result = masked_package(files, receipt, choices)
    rows, offset = [], 0
    while True:
        page = masking.page(result, result[masking.PIN], offset, 1)
        assert page['original_excerpt_byte_count'] == len(a) + len(b)
        assert page['masked_original_byte_count'] == 3
        assert page['omitted_original_byte_count'] == len(b)
        assert all(page[key] is False for key in masking.FALSE_FIELDS)
        rows.extend(page['rows'])
        if page['next_offset'] is None:
            break
        offset = page['next_offset']
    assert rows == result['choices']
    assert all('text' not in row for row in rows)
    with pytest.raises(ValueError):
        masking.page(result, '0' * 64, 0, 1)


from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_mask_workbench_operator as mask_workbench


def test_mask_workbench_metadata_only_and_exact_script_binding(mask_source):
    import base64
    import json
    files, receipt, a, b = mask_source
    output, result = mask_workbench.project(receipt, receipt[excerpt.PIN], files,
                                            mask_workbench.MAX_PACKAGE_BYTES)
    assert set(output) == set(mask_workbench.LIMITS)
    assert output[mask_workbench.ORIGINAL_RECEIPT] == excerpt.canonical(receipt)
    assert result['original_excerpt_count'] == 2
    assert result['original_excerpt_byte_count'] == len(a) + len(b)
    assert not result['source_text_embedded']
    assert not result['source_redaction_verified']
    assert not result['external_distribution_authorized']
    html = output[mask_workbench.HTML].decode('utf-8')
    data = json.loads(html.split('<script type="application/json" id="workbench-data">', 1)[1]
                      .split('</script>', 1)[0])
    assert data['receipt'] == receipt
    assert data['packet_bytes_sha256'] == sha256(files[excerpt.PACKET_FILE]).hexdigest()
    assert data['packet_byte_count'] == len(files[excerpt.PACKET_FILE])
    script = html.split('</script><script>', 1)[1].split('</script>', 1)[0]
    csp = base64.b64encode(sha256(script.encode()).digest()).decode()
    assert "'sha256-" + csp + "'" in html
    assert "connect-src 'none'" in html
    assert script == mask_workbench._script()
    for raw in (a, b):
        assert raw not in output[mask_workbench.HTML]
        assert raw not in output[mask_workbench.RECEIPT]
    with pytest.raises(ValueError):
        mask_workbench.project(receipt, '0' * 64, files, mask_workbench.MAX_PACKAGE_BYTES)
    with pytest.raises(ValueError):
        mask_workbench.project(receipt, receipt[excerpt.PIN], files, 1)


def test_mask_workbench_retains_verified_metadata_not_original_source(retained_mask, tmp_path):
    args, selected = retained_mask
    excerpt_args, root, receipt_pin = args[:3]
    workbench_args = (excerpt_args, root, receipt_pin, mask_workbench.MAX_PACKAGE_BYTES)
    with pytest.raises(ValueError):
        mask_workbench.preview(*workbench_args)
    receipt = mask_workbench.preview(*workbench_args, confirmed=True)
    target = tmp_path / 'exact-private-mask-workbench'
    with pytest.raises(ValueError):
        mask_workbench.retain(*workbench_args, target=target, expected='0' * 64,
                               confirmed=True)
    assert not target.exists()
    assert mask_workbench.retain(*workbench_args, target=target,
                                  expected=receipt[mask_workbench.PIN],
                                  confirmed=True) == receipt
    assert mask_workbench.retain(*workbench_args, target=target,
                                  expected=receipt[mask_workbench.PIN],
                                  confirmed=True, verify=True) == receipt
    assert selected not in (target / mask_workbench.HTML).read_bytes()
    assert (target / mask_workbench.ORIGINAL_RECEIPT).read_bytes() == (
        root / excerpt.RECEIPT).read_bytes()
    (target / mask_workbench.HTML).write_bytes(b'changed')
    with pytest.raises(ValueError):
        mask_workbench.retain(*workbench_args, target=target,
                               expected=receipt[mask_workbench.PIN],
                               confirmed=True, verify=True)


def test_browser_mask_choices_replay_exactly_in_authoritative_python(mask_source):
    import json
    from pathlib import Path
    import shutil
    import subprocess
    node = shutil.which('node')
    if node is None:
        pytest.skip('Node required for cross-language canonical masking regression')
    files, receipt, a, b = mask_source
    output, _ = mask_workbench.project(receipt, receipt[excerpt.PIN], files,
                                       mask_workbench.MAX_PACKAGE_BYTES)
    html = output[mask_workbench.HTML].decode('utf-8')
    data = json.loads(html.split('<script type="application/json" id="workbench-data">', 1)[1]
                      .split('</script>', 1)[0])
    script_path = Path(mask_workbench.__file__).with_name('pilot_profile_material_mask_workbench.js')
    runner = """
const fs=require('node:fs');
const {createHash}=require('node:crypto');
const api=require(process.argv[1]);
const value=JSON.parse(fs.readFileSync(0,'utf8'));
const hash=async b=>createHash('sha256').update(b).digest('hex');
(async()=>{
  const originals=await api.load(value.data,Uint8Array.from(value.raw),hash);
  const rows=api.blank(value.data.receipt);
  const a=originals[0].text.indexOf('Résumé'),b=originals[0].text.indexOf('\\nPrivate tail');
  rows[0].state='mask_ranges';rows[0].ranges=[api.selectRange(originals[0],a,b)];
  rows[1].state='omit_entirely';
  const output=await api.prepare(value.data,originals,rows,false,hash);
  const restored=await api.restore(value.data,originals,output.bytes,output.sha,hash);
  if(restored.checkpoint||restored.unresolved!==0)throw Error('wrong restoration');
  process.stdout.write(Buffer.from(output.bytes));
})().catch(error=>{console.error(error.message);process.exitCode=2;});
"""
    completed = subprocess.run(
        [node, '-e', runner, str(script_path)],
        input=masking.canonical({'data': data, 'raw': list(files[excerpt.PACKET_FILE])}),
        capture_output=True, check=True, timeout=30)
    start, end = a.index('Résumé'.encode()), a.index(b'\nPrivate tail')
    expected = mask_choices(receipt, [
        mask_entry(receipt, 1, 'mask_ranges', [(start, end)]),
        mask_entry(receipt, 2, 'omit_entirely')])
    assert completed.stdout == masking.canonical(expected)
    choices = json.loads(completed.stdout)
    packet, result = masking.project(receipt, receipt[excerpt.PIN], files, choices,
                                      sha256(completed.stdout).hexdigest(),
                                      masking.MAX_PACKAGE_BYTES)
    text = json.loads(packet[masking.PACKET_FILE])['excerpts'][0]['text']
    assert text.encode() == a[:start] + masking.MARKER.encode() + a[end:]
    assert result['masked_original_byte_count'] == end - start
    assert result['omitted_original_byte_count'] == len(b)
