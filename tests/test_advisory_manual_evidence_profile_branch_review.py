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
    html = (target / workbench.HTML).read_text(encoding='utf-8')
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
    (target / workbench.HTML).write_text(html + ' ', encoding='utf-8')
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


from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_analysis_handoff_operator as analysis_handoff
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_analysis_return_operator as analysis_return


@pytest.fixture
def candidate_source(mask_source):
    files, receipt, a, b = mask_source
    choices = mask_choices(receipt, [
        mask_entry(receipt, 1, 'mask_ranges', [(0, 7)]),
        mask_entry(receipt, 2, 'retain_exact')])
    output, result = masked_package(files, receipt, choices)
    return output, result, a, b


def declare(receipt, files, references, question='What is supported by the selected material?'):
    return analysis_handoff.declaration_value(
        receipt, receipt[masking.PIN], files, question, references,
        exact_candidate_reviewed=True, separate_policy_checked=True)


def handoff_package(receipt, files, declaration, maximum=analysis_handoff.MAX_PACKAGE_BYTES):
    return analysis_handoff.project(receipt, receipt[masking.PIN], files, declaration,
                                     analysis_handoff.digest(declaration), maximum)


def test_handoff_requires_explicit_review_and_separate_policy_assertions(candidate_source):
    files, receipt, _, _ = candidate_source
    args = (receipt, receipt[masking.PIN], files, 'Human question', ['C001'])
    with pytest.raises(ValueError):
        analysis_handoff.declaration_value(*args)
    with pytest.raises(ValueError):
        analysis_handoff.declaration_value(*args, exact_candidate_reviewed=True)
    with pytest.raises(ValueError):
        analysis_handoff.declaration_value(*args, separate_policy_checked=True)
    declaration = declare(receipt, files, ['C001'])
    assert declaration['human_asserts_exact_candidate_and_question_reviewed_locally'] is True
    assert declaration['human_asserts_separate_disclosure_policy_check_completed'] is True
    assert declaration['external_distribution_authorized'] is False
    assert declaration['execution_authorized'] is False


def test_portable_request_contains_selected_text_not_private_provenance(candidate_source):
    import json
    files, receipt, a, b = candidate_source
    question = 'What does the explicitly selected excerpt say?'
    declaration = declare(receipt, files, ['C001'], question)
    output, result = handoff_package(receipt, files, declaration)
    request = json.loads(output[analysis_handoff.REQUEST_FILE])
    assert request['human_question'] == question
    assert request['evidence'] == [{
        'reference': 'A001',
        'text': (masking.MARKER.encode() + a[7:]).decode(),
        'contains_explicit_mask_markers': True,
        'untrusted_data': True,
    }]
    assert result['original_candidate_count'] == 2
    assert result['selected_candidate_count'] == 1
    assert result['omitted_candidate_count'] == 1
    assert result['omitted_candidate_text_bytes'] == len(b)
    assert result['private_reference_map'][0]['candidate_reference'] == 'C001'
    assert result['portable_request_bytes_sha256'] == sha256(output[analysis_handoff.REQUEST_FILE]).hexdigest()
    assert result['portable_request_byte_count'] == len(output[analysis_handoff.REQUEST_FILE])
    assert receipt[masking.PIN].encode() not in output[analysis_handoff.REQUEST_FILE]
    assert receipt['candidate_bytes_sha256'].encode() not in output[analysis_handoff.REQUEST_FILE]
    assert b not in output[analysis_handoff.REQUEST_FILE]
    assert question.encode() not in output[analysis_handoff.RECEIPT]
    assert request['response_contract']['format'] == analysis_handoff.RESPONSE_FORMAT
    assert request['response_contract']['request_digest_supplied_separately_by_operator'] is True
    assert request['response_contract']['observations_and_interpretations_require_citations'] is True
    assert all(result[field] is False for field in analysis_handoff.FALSE_FIELDS)


@pytest.mark.parametrize('bad', [
    'missing_refs', 'wrong_ref', 'duplicate', 'reorder', 'empty_question', 'long_question',
    'control_question', 'padded_question', 'wrong_candidate_pin', 'wrong_declaration_pin',
    'wrong_mask_pin', 'extra_field', 'false_review', 'false_policy', 'true_execution', 'budget',
])
def test_handoff_refuses_implicit_or_changed_declarations(candidate_source, bad):
    files, receipt, _, _ = candidate_source
    refs, question = ['C001', 'C002'], 'Human question'
    with pytest.raises(ValueError):
        if bad == 'missing_refs':
            refs = []
        elif bad == 'wrong_ref':
            refs = ['C999']
        elif bad == 'duplicate':
            refs = ['C001', 'C001']
        elif bad == 'reorder':
            refs.reverse()
        elif bad == 'empty_question':
            question = ''
        elif bad == 'long_question':
            question = '🧪' * 1001
        elif bad == 'control_question':
            question = 'Human\u0000question'
        elif bad == 'padded_question':
            question = ' Human question '
        declaration = declare(receipt, files, refs, question)
        if bad == 'wrong_candidate_pin':
            declaration['candidate_bytes_sha256'] = '0' * 64
        elif bad == 'wrong_mask_pin':
            declaration['branch_followup_mask_package_sha256'] = '0' * 64
        elif bad == 'extra_field':
            declaration['send_to_provider'] = True
        elif bad == 'false_review':
            declaration['human_asserts_exact_candidate_and_question_reviewed_locally'] = False
        elif bad == 'false_policy':
            declaration['human_asserts_separate_disclosure_policy_check_completed'] = False
        elif bad == 'true_execution':
            declaration['execution_authorized'] = True
        expected = '0' * 64 if bad == 'wrong_declaration_pin' else analysis_handoff.digest(declaration)
        analysis_handoff.project(receipt, receipt[masking.PIN], files, declaration,
                                 expected, 1 if bad == 'budget' else analysis_handoff.MAX_PACKAGE_BYTES)


@pytest.fixture
def handoff_source(candidate_source):
    files, receipt, a, b = candidate_source
    declaration = declare(receipt, files, ['C001', 'C002'])
    output, result = handoff_package(receipt, files, declaration)
    return output, result, a, b


def response_value(receipt, outcome='claims_returned', claims=None):
    if claims is None:
        claims = [{
            'kind': 'observation',
            'statement': 'An unverified statement about the material.',
            'citations': [{'reference': 'A001', 'quote': 'Résumé 🧪'}],
            'limitations': ['Literal excerpt only; no source verification.'],
        }] if outcome == 'claims_returned' else []
    return {'format': analysis_handoff.RESPONSE_FORMAT,
            'request_bytes_sha256': receipt['portable_request_bytes_sha256'],
            'outcome': outcome, 'claims': claims,
            'limitations': ['External analysis remains unverified.']}


def returned_package(files, receipt, value, maximum=analysis_return.MAX_PACKAGE_BYTES):
    raw = analysis_return.canonical(value)
    return analysis_return.project(receipt, receipt[analysis_handoff.PIN], files,
                                     raw, sha256(raw).hexdigest(), maximum)


def test_import_formatted_json_and_exact_unicode_citation_without_semantic_claim(handoff_source):
    import json
    files, receipt, _, _ = handoff_source
    value = response_value(receipt)
    raw = json.dumps(value, ensure_ascii=False, indent=2).encode('utf-8')
    output, result = analysis_return.project(receipt, receipt[analysis_handoff.PIN], files,
                                             raw, sha256(raw).hexdigest(),
                                             analysis_return.MAX_PACKAGE_BYTES)
    normalized = json.loads(output[analysis_return.RESPONSE_FILE])
    assert result['original_response_bytes_sha256'] == sha256(raw).hexdigest()
    assert result['original_response_byte_count'] == len(raw)
    assert result['normalized_response_bytes_sha256'] == sha256(output[analysis_return.RESPONSE_FILE]).hexdigest()
    assert result['claim_count'] == 1
    assert result['claim_kind_counts']['observation'] == 1
    assert result['cited_evidence_count'] == 1
    assert result['uncited_evidence_count'] == 1
    assert result['citation_count'] == 1
    assert result['claims'][0]['claim_reference'] == 'R001'
    assert result['claims'][0]['all_supplied_quotes_present'] is True
    assert normalized['claims'][0]['citations'][0]['quote'] == 'Résumé 🧪'
    assert normalized['claims'][0]['citations'][0]['exact_quote_present_in_candidate'] is True
    assert normalized['claims'][0]['citations'][0]['semantic_support_verified'] is False
    assert normalized['claims'][0]['claim_truth_verified'] is False
    assert normalized['all_text_is_untrusted_model_output'] is True
    assert all(result[field] is False and normalized[field] is False for field in analysis_return.FALSE_FIELDS)
    assert b'An unverified statement' not in output[analysis_return.RECEIPT]
    assert b'External analysis remains unverified' not in output[analysis_return.RECEIPT]


def test_uncited_hypotheses_remain_explicitly_unverified(handoff_source):
    files, receipt, _, _ = handoff_source
    value = response_value(receipt, claims=[{
        'kind': 'hypothesis', 'statement': 'A hypothesis to investigate separately.',
        'citations': [], 'limitations': ['No supplied supporting quote.'],
    }])
    _, result = returned_package(files, receipt, value)
    assert result['claim_kind_counts']['hypothesis'] == 1
    assert result['citation_count'] == 0
    assert result['all_supplied_quotes_exactly_present'] is None
    assert result['claims'][0]['all_supplied_quotes_present'] is None
    assert result['uncited_evidence_count'] == 2
    assert result['claim_truth_verified'] is False


@pytest.mark.parametrize('outcome', ['insufficient_evidence', 'declined'])
def test_nonclaim_outcomes_preserve_entire_evidence_denominator(handoff_source, outcome):
    files, receipt, _, _ = handoff_source
    value = response_value(receipt, outcome)
    _, result = returned_package(files, receipt, value)
    assert result['response_outcome'] == outcome
    assert result['claim_count'] == 0
    assert result['claims'] == []
    assert result['uncited_evidence_count'] == 2
    assert result['cited_evidence_count'] == 0
    assert result['evidence_sufficiency_verified'] is False
    assert result['all_supplied_quotes_exactly_present'] is None


@pytest.mark.parametrize('bad', [
    'wrong_request', 'wrong_format', 'bad_outcome', 'empty_claims', 'claims_with_decline',
    'unknown_kind', 'empty_statement', 'overlong_statement', 'no_observation_citation',
    'wrong_reference', 'invented_quote', 'masked_original_quote', 'duplicate_citation',
    'empty_quote', 'no_limitation', 'empty_claim_limitations', 'duplicate_limitation',
    'claim_authorized', 'response_authorized', 'too_many_claims', 'too_many_citations',
    'wrong_original_pin', 'budget',
])
def test_return_refuses_malformed_invented_or_unauthorized_claims(handoff_source, bad):
    files, receipt, _, _ = handoff_source
    value = response_value(receipt)
    claim = value['claims'][0]
    citation = claim['citations'][0]
    if bad == 'wrong_request':
        value['request_bytes_sha256'] = '0' * 64
    elif bad == 'wrong_format':
        value['format'] = 'unknown'
    elif bad == 'bad_outcome':
        value['outcome'] = 'verified'
    elif bad == 'empty_claims':
        value['claims'] = []
    elif bad == 'claims_with_decline':
        value['outcome'] = 'declined'
    elif bad == 'unknown_kind':
        claim['kind'] = 'verified_fact'
    elif bad == 'empty_statement':
        claim['statement'] = ''
    elif bad == 'overlong_statement':
        claim['statement'] = 'x' * (analysis_return.MAX_STATEMENT_BYTES + 1)
    elif bad == 'no_observation_citation':
        claim['citations'] = []
    elif bad == 'wrong_reference':
        citation['reference'] = 'A999'
    elif bad == 'invented_quote':
        citation['quote'] = 'Unobserved assertion'
    elif bad == 'masked_original_quote':
        citation['quote'] = 'Private'
        # The selected candidate starts with a fixed mask, but "Private tail"
        # is still present. Ask for the exact removed prefix instead.
        citation['quote'] = 'Private header'
    elif bad == 'duplicate_citation':
        claim['citations'].append(dict(citation))
    elif bad == 'empty_quote':
        citation['quote'] = ''
    elif bad == 'no_limitation':
        value['limitations'] = []
    elif bad == 'empty_claim_limitations':
        claim['limitations'] = []
    elif bad == 'duplicate_limitation':
        claim['limitations'] *= 2
    elif bad == 'claim_authorized':
        claim['execution_authorized'] = True
    elif bad == 'response_authorized':
        value['execution_authorized'] = True
    elif bad == 'too_many_claims':
        value['claims'] *= analysis_handoff.MAX_OUTPUT_CLAIMS + 1
    elif bad == 'too_many_citations':
        claim['citations'] *= analysis_return.MAX_CITATIONS + 1
    raw = analysis_return.canonical(value)
    expected = '0' * 64 if bad == 'wrong_original_pin' else sha256(raw).hexdigest()
    with pytest.raises(ValueError):
        analysis_return.project(receipt, receipt[analysis_handoff.PIN], files, raw, expected,
                                 1 if bad == 'budget' else analysis_return.MAX_PACKAGE_BYTES)


@pytest.mark.parametrize('raw', [
    b'{"format":"x","format":"y"}', b'{"value":NaN}', b'{"value":Infinity}',
    b'\xff', b'not JSON', b'', b'{} trailing',
])
def test_external_json_import_fails_closed_on_duplicate_or_invalid_bytes(raw):
    with pytest.raises((ValueError, UnicodeError)):
        analysis_return._decode(raw)


@pytest.fixture
def retained_analysis_handoff(retained_mask, tmp_path):
    mask_args, _ = retained_mask
    controls = {'confirmed': True, 'mask_choices_confirmed': True}
    receipt = masking.preview(*mask_args, **controls)
    root = tmp_path / 'exact-masked-candidate-for-analysis'
    masking.retain(*mask_args, target=root, expected=receipt[masking.PIN], **controls)
    files = {name: (root / name).read_bytes() for name in masking.LIMITS}
    declaration = declare(receipt, files, ['C001'])
    path, declaration_pin = save(tmp_path / 'private-analysis-declaration.json', declaration)
    args = (mask_args, root, receipt[masking.PIN], path, declaration_pin,
            analysis_handoff.MAX_PACKAGE_BYTES)
    return args


def test_handoff_exact_retained_chain_and_mutation(retained_analysis_handoff, tmp_path):
    args = retained_analysis_handoff
    controls = {'confirmed': True, 'manual_handoff_confirmed': True}
    with pytest.raises(ValueError):
        analysis_handoff.preview(*args, confirmed=True)
    result = analysis_handoff.preview(*args, **controls)
    target = tmp_path / 'exact-analysis-handoff'
    with pytest.raises(ValueError):
        analysis_handoff.retain(*args, target=target, expected='0' * 64, **controls)
    assert not target.exists()
    assert analysis_handoff.retain(*args, target=target, expected=result[analysis_handoff.PIN],
                                    **controls) == result
    assert analysis_handoff.retain(*args, target=target, expected=result[analysis_handoff.PIN],
                                    verify=True, **controls) == result
    assert set(p.name for p in target.iterdir()) == set(analysis_handoff.LIMITS)
    assert str(tmp_path).encode() not in (target / analysis_handoff.REQUEST_FILE).read_bytes()
    (target / analysis_handoff.REQUEST_FILE).write_bytes(b'changed')
    with pytest.raises(ValueError):
        analysis_handoff.retain(*args, target=target, expected=result[analysis_handoff.PIN],
                                verify=True, **controls)


def test_analysis_return_round_trip_exact_raw_bytes_and_private_normalization(retained_analysis_handoff, tmp_path):
    import json
    args = retained_analysis_handoff
    controls = {'confirmed': True, 'manual_handoff_confirmed': True}
    receipt = analysis_handoff.preview(*args, **controls)
    root = tmp_path / 'exact-handoff-for-return'
    analysis_handoff.retain(*args, target=root, expected=receipt[analysis_handoff.PIN],
                            **controls)
    request = json.loads((root / analysis_handoff.REQUEST_FILE).read_bytes())
    quote = request['evidence'][0]['text']
    value = response_value(receipt, claims=[{
        'kind': 'observation', 'statement': 'Unverified external observation.',
        'citations': [{'reference': 'A001', 'quote': quote}],
        'limitations': ['Not a verified source fact.'],
    }])
    raw = json.dumps(value, ensure_ascii=False, indent=2).encode('utf-8')
    path = tmp_path / 'original-private-external-response.json'
    path.write_bytes(raw)
    path.chmod(0o600)
    return_args = (args, root, receipt[analysis_handoff.PIN], path,
                   sha256(raw).hexdigest(), analysis_return.MAX_PACKAGE_BYTES)
    return_controls = {'confirmed': True, 'untrusted_response_confirmed': True}
    with pytest.raises(ValueError):
        analysis_return.preview(*return_args, confirmed=True)
    result = analysis_return.preview(*return_args, **return_controls)
    target = tmp_path / 'exact-private-return-package'
    with pytest.raises(ValueError):
        analysis_return.retain(*return_args, target=target, expected='0' * 64, **return_controls)
    assert not target.exists()
    assert analysis_return.retain(*return_args, target=target, expected=result[analysis_return.PIN],
                                   **return_controls) == result
    assert analysis_return.retain(*return_args, target=target, expected=result[analysis_return.PIN],
                                   verify=True, **return_controls) == result
    assert path.read_bytes() == raw
    assert set(p.name for p in target.iterdir()) == set(analysis_return.LIMITS)
    assert str(tmp_path).encode() not in (target / analysis_return.RECEIPT).read_bytes()
    path.write_bytes(raw + b' ')
    with pytest.raises(ValueError):
        analysis_return.preview(*return_args, **return_controls)


@pytest.mark.parametrize('family', ['claims', 'evidence'])
def test_analysis_return_pages_keep_uncited_denominator_and_no_claim_text(handoff_source, family):
    files, receipt, _, _ = handoff_source
    _, result = returned_package(files, receipt, response_value(receipt))
    offset, rows = 0, []
    while True:
        page = analysis_return.page(result, result[analysis_return.PIN], family, offset, 1)
        assert page['cited_evidence_count'] == 1
        assert page['uncited_evidence_count'] == 1
        assert page['selected_candidate_count'] == 2
        assert page['claim_count'] == 1
        assert all(page[key] is False for key in analysis_return.FALSE_FIELDS)
        rows.extend(page['rows'])
        if page['next_offset'] is None:
            break
        offset = page['next_offset']
    assert rows == result[family]
    assert b'Unverified external' not in analysis_return.canonical(rows)
    assert all('statement' not in row and 'quote' not in row for row in rows)


from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_analysis_workbench_operator as analysis_workbench


def test_analysis_workbench_metadata_only_and_explicit_review_controls(candidate_source):
    import base64
    import json
    files, receipt, a, b = candidate_source
    output, result = analysis_workbench.project(receipt, receipt[masking.PIN], files,
                                                analysis_workbench.MAX_PACKAGE_BYTES)
    assert set(output) == set(analysis_workbench.LIMITS)
    assert output[analysis_workbench.ORIGINAL_RECEIPT] == masking.canonical(receipt)
    assert result['candidate_excerpt_count'] == 2
    assert result['candidate_text_byte_count'] == receipt['output_text_byte_count']
    assert result['candidate_text_embedded'] is False
    assert result['human_question_embedded'] is False
    assert result['selection_or_question_edits_clear_review_assertions'] is True
    assert result['execution_authorized'] is False
    assert result['external_distribution_authorized'] is False
    html = output[analysis_workbench.HTML].decode('utf-8')
    data = json.loads(html.split('<script type="application/json" id="workbench-data">', 1)[1]
                      .split('</script>', 1)[0])
    assert data['receipt'] == receipt
    assert data['candidate_bytes_sha256'] == sha256(files[masking.PACKET_FILE]).hexdigest()
    script = html.split('</script><script>', 1)[1].split('</script>', 1)[0]
    csp = base64.b64encode(sha256(script.encode()).digest()).decode()
    assert "'sha256-" + csp + "'" in html
    assert "connect-src 'none'" in html
    assert script == analysis_workbench._script()
    assert b not in output[analysis_workbench.HTML]
    assert b not in output[analysis_workbench.RECEIPT]
    with pytest.raises(ValueError):
        analysis_workbench.project(receipt, '0' * 64, files, analysis_workbench.MAX_PACKAGE_BYTES)
    with pytest.raises(ValueError):
        analysis_workbench.project(receipt, receipt[masking.PIN], files, 1)


def test_analysis_workbench_retained_exact_original_mask_and_package_verification(retained_analysis_handoff, tmp_path):
    args = retained_analysis_handoff
    mask_args, mask_root, mask_pin = args[:3]
    workbench_args = (mask_args, mask_root, mask_pin, analysis_workbench.MAX_PACKAGE_BYTES)
    with pytest.raises(ValueError):
        analysis_workbench.preview(*workbench_args)
    receipt = analysis_workbench.preview(*workbench_args, confirmed=True)
    target = tmp_path / 'exact-private-analysis-workbench'
    with pytest.raises(ValueError):
        analysis_workbench.retain(*workbench_args, target=target, expected='0' * 64,
                                   confirmed=True)
    assert not target.exists()
    assert analysis_workbench.retain(*workbench_args, target=target,
                                      expected=receipt[analysis_workbench.PIN],
                                      confirmed=True) == receipt
    assert analysis_workbench.retain(*workbench_args, target=target,
                                      expected=receipt[analysis_workbench.PIN],
                                      confirmed=True, verify=True) == receipt
    assert (target / analysis_workbench.ORIGINAL_RECEIPT).read_bytes() == (
        mask_root / masking.RECEIPT).read_bytes()
    assert str(tmp_path).encode() not in (target / analysis_workbench.HTML).read_bytes()
    (target / analysis_workbench.HTML).write_bytes(b'changed')
    with pytest.raises(ValueError):
        analysis_workbench.retain(*workbench_args, target=target,
                                   expected=receipt[analysis_workbench.PIN],
                                   confirmed=True, verify=True)


def test_browser_analysis_declaration_matches_authoritative_python(candidate_source):
    import json
    from pathlib import Path
    import shutil
    import subprocess
    node = shutil.which('node')
    if node is None:
        pytest.skip('Node required for cross-language canonical declaration regression')
    files, receipt, a, b = candidate_source
    output, _ = analysis_workbench.project(receipt, receipt[masking.PIN], files,
                                           analysis_workbench.MAX_PACKAGE_BYTES)
    html = output[analysis_workbench.HTML].decode('utf-8')
    data = json.loads(html.split('<script type="application/json" id="workbench-data">', 1)[1]
                      .split('</script>', 1)[0])
    script_path = Path(analysis_workbench.__file__).with_name('pilot_profile_material_analysis_workbench.js')
    question = 'What does the supplied résumé 🧪 say?'
    runner = """
const fs=require('node:fs');
const {createHash}=require('node:crypto');
const api=require(process.argv[1]);
const value=JSON.parse(fs.readFileSync(0,'utf8'));
const hash=async b=>createHash('sha256').update(b).digest('hex');
(async()=>{
  const candidate=await api.load(value.data,Uint8Array.from(value.raw),hash);
  const output=await api.prepare(value.data,candidate,value.question,['C001'],true,true,hash);
  process.stdout.write(Buffer.from(output.bytes));
})().catch(error=>{console.error(error.message);process.exitCode=2;});
"""
    completed = subprocess.run(
        [node, '-e', runner, str(script_path)],
        input=analysis_handoff.canonical({'data': data, 'raw': list(files[masking.PACKET_FILE]),
                                         'question': question}),
        capture_output=True, check=True, timeout=30)
    expected = declare(receipt, files, ['C001'], question)
    assert completed.stdout == analysis_handoff.canonical(expected)
    declaration = json.loads(completed.stdout)
    packet, result = analysis_handoff.project(
        receipt, receipt[masking.PIN], files, declaration,
        sha256(completed.stdout).hexdigest(), analysis_handoff.MAX_PACKAGE_BYTES)
    request = json.loads(packet[analysis_handoff.REQUEST_FILE])
    assert request['human_question'] == question
    assert request['evidence'][0]['text'].encode() == masking.MARKER.encode() + a[7:]
    assert result['omitted_candidate_text_bytes'] == len(b)
    assert not result['disclosure_permission_independently_verified']


from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_analysis_review_operator as analysis_review


@pytest.fixture
def analysis_review_source(handoff_source):
    files, receipt, _, _ = handoff_source
    claims = [{
        'kind': 'observation', 'statement': 'An unverified observation.',
        'citations': [{'reference': 'A001', 'quote': 'Résumé 🧪'}],
        'limitations': ['Literal excerpt only.'],
    }, {
        'kind': 'interpretation', 'statement': 'An unverified interpretation.',
        'citations': [{'reference': 'A002', 'quote': 'Unselected artifact'}],
        'limitations': ['Requires separate semantic review.'],
    }, {
        'kind': 'hypothesis', 'statement': 'An unverified hypothesis.',
        'citations': [], 'limitations': ['No supporting quote supplied.'],
    }]
    output, result = returned_package(files, receipt, response_value(receipt, claims=claims))
    return output, result


def human_review_choices(roster, states, reason='Private human review reason'):
    records = [(row['claim_reference'], row['private_claim_row_sha256'], state,
                None if state == 'unreviewed' else reason)
               for row, state in zip(roster['rows'], states)]
    return analysis_review.choices_value(roster, roster[analysis_review.ROSTER_PIN], records)


def test_analysis_review_roster_contains_exact_claim_identities_not_text(analysis_review_source):
    import json
    files, receipt = analysis_review_source
    roster = analysis_review.roster(receipt, receipt[analysis_return.PIN], files)
    normalized = json.loads(files[analysis_return.RESPONSE_FILE])
    assert roster['original_claim_count'] == 3
    assert roster['citation_count'] == 2
    assert roster['cited_evidence_count'] == 2
    assert roster['uncited_evidence_count'] == 0
    assert [row['claim_reference'] for row in roster['rows']] == ['R001', 'R002', 'R003']
    for row, original in zip(roster['rows'], normalized['claims']):
        assert row['private_claim_row_sha256'] == analysis_review.digest(original)
        assert row['kind'] == original['kind']
        assert row['semantic_support_verified'] is False
        assert original['statement'].encode() not in analysis_review.canonical(roster)
    assert all(roster[field] is False for field in analysis_review.FALSE_FIELDS)


def test_human_dispositions_keep_unreviewed_distinct_and_never_approve(analysis_review_source):
    files, receipt = analysis_review_source
    roster = analysis_review.roster(receipt, receipt[analysis_return.PIN], files)
    states = ['declined', 'requires_independent_verification', 'unreviewed']
    choices = human_review_choices(roster, states)
    result = analysis_review.project(roster, roster[analysis_review.ROSTER_PIN],
                                     choices, analysis_review.digest(choices))
    assert result['original_claim_count'] == 3
    assert result['disposition_recorded_count'] == 2
    assert result['explicitly_unreviewed_claim_count'] == 1
    assert result['all_original_claims_have_explicit_dispositions']
    assert not result['all_original_claims_have_recorded_review']
    assert [row['state'] for row in result['rows']] == states
    assert result['disposition_counts'] == {state: states.count(state) for state in analysis_review.STATES}
    assert [row['private_reason_recorded'] for row in result['rows']] == [True, True, False]
    assert b'Private human review reason' not in analysis_review.canonical(result)
    assert result['rows'][2]['all_supplied_quotes_present'] is None
    assert all(result[field] is False for field in analysis_review.FALSE_FIELDS)


def test_candidate_disposition_does_not_authorize_action_or_verify_truth(analysis_review_source):
    files, receipt = analysis_review_source
    roster = analysis_review.roster(receipt, receipt[analysis_return.PIN], files)
    choices = human_review_choices(roster, ['candidate_for_separate_human_evaluation'] * 3)
    result = analysis_review.project(roster, roster[analysis_review.ROSTER_PIN],
                                     choices, analysis_review.digest(choices))
    assert result['all_original_claims_have_recorded_review']
    assert result['disposition_counts']['candidate_for_separate_human_evaluation'] == 3
    assert result['human_review_completed'] is False
    assert result['candidate_is_authorized_action'] is False
    assert result['claim_truth_verified'] is False


@pytest.mark.parametrize('bad', [
    'missing', 'extra', 'reorder', 'wrong_ref', 'wrong_row_pin', 'wrong_roster',
    'extra_field', 'unknown_state', 'no_reason', 'unreviewed_reason', 'overlong_reason',
    'multiline_reason', 'padded_reason', 'wrong_choices_pin',
])
def test_review_rejects_inexact_or_unbounded_human_dispositions(analysis_review_source, bad):
    files, receipt = analysis_review_source
    roster = analysis_review.roster(receipt, receipt[analysis_return.PIN], files)
    choices = human_review_choices(roster, ['declined', 'requires_independent_verification', 'unreviewed'])
    rows = choices['choices']
    if bad == 'missing':
        rows.pop()
    elif bad == 'extra':
        rows.append(dict(rows[0]))
    elif bad == 'reorder':
        rows.reverse()
    elif bad == 'wrong_ref':
        rows[0]['claim_reference'] = 'R999'
    elif bad == 'wrong_row_pin':
        rows[0]['private_claim_row_sha256'] = '0' * 64
    elif bad == 'wrong_roster':
        choices['branch_analysis_claim_roster_sha256'] = '0' * 64
    elif bad == 'extra_field':
        rows[0]['execution_authorized'] = True
    elif bad == 'unknown_state':
        rows[0]['state'] = 'verified'
    elif bad == 'no_reason':
        rows[0]['private_reason'] = None
    elif bad == 'unreviewed_reason':
        rows[2]['private_reason'] = 'Not permitted'
    elif bad == 'overlong_reason':
        rows[0]['private_reason'] = 'x' * (analysis_review.MAX_REASON_BYTES + 1)
    elif bad == 'multiline_reason':
        rows[0]['private_reason'] = 'Line\nbreak'
    elif bad == 'padded_reason':
        rows[0]['private_reason'] = ' padded '
    expected = '0' * 64 if bad == 'wrong_choices_pin' else analysis_review.digest(choices)
    with pytest.raises(ValueError):
        analysis_review.project(roster, roster[analysis_review.ROSTER_PIN], choices, expected)


def test_no_claim_outcome_roster_is_valid_but_not_a_completed_review(handoff_source):
    files, receipt, _, _ = handoff_source
    output, result = returned_package(files, receipt, response_value(receipt, 'insufficient_evidence'))
    roster = analysis_review.roster(result, result[analysis_return.PIN], output)
    assert roster['rows'] == []
    assert roster['response_outcome'] == 'insufficient_evidence'
    assert roster['original_claim_count'] == 0
    assert roster['human_review_completed'] is False
    with pytest.raises(ValueError):
        analysis_review.choices_value(roster, roster[analysis_review.ROSTER_PIN], [])


def test_claim_roster_refuses_mutated_normalized_return(analysis_review_source):
    files, receipt = analysis_review_source
    changed = dict(files)
    changed[analysis_return.RESPONSE_FILE] += b' '
    with pytest.raises(ValueError):
        analysis_review.roster(receipt, receipt[analysis_return.PIN], changed)
    changed = dict(files, unexpected=b'new file')
    with pytest.raises(ValueError):
        analysis_review.roster(receipt, receipt[analysis_return.PIN], changed)


@pytest.fixture
def retained_human_analysis_review(retained_analysis_handoff, tmp_path):
    import json
    args = retained_analysis_handoff
    controls = {'confirmed': True, 'manual_handoff_confirmed': True}
    receipt = analysis_handoff.preview(*args, **controls)
    root = tmp_path / 'exact-analysis-handoff-for-human-review'
    analysis_handoff.retain(*args, target=root, expected=receipt[analysis_handoff.PIN],
                            **controls)
    request = json.loads((root / analysis_handoff.REQUEST_FILE).read_bytes())
    value = response_value(receipt, claims=[{
        'kind': 'observation', 'statement': 'Unverified external observation.',
        'citations': [{'reference': 'A001', 'quote': request['evidence'][0]['text']}],
        'limitations': ['Not a verified source fact.'],
    }])
    raw = analysis_return.canonical(value)
    path = tmp_path / 'private-original-analysis-for-human-review.json'
    path.write_bytes(raw)
    path.chmod(0o600)
    return_args = (args, root, receipt[analysis_handoff.PIN], path,
                   sha256(raw).hexdigest(), analysis_return.MAX_PACKAGE_BYTES)
    return_controls = {'confirmed': True, 'untrusted_response_confirmed': True}
    result = analysis_return.preview(*return_args, **return_controls)
    target = tmp_path / 'private-analysis-return-for-human-review'
    analysis_return.retain(*return_args, target=target, expected=result[analysis_return.PIN],
                           **return_controls)
    common = (return_args, target, result[analysis_return.PIN])
    roster = analysis_review.roster_preview(*common, confirmed=True)
    return common, roster


def test_human_review_round_trip_preserves_original_chain_and_private_reasons(retained_human_analysis_review, tmp_path):
    common, roster = retained_human_analysis_review
    choices = human_review_choices(roster, ['requires_independent_verification'])
    path, choices_pin = save(tmp_path / 'private-human-analysis-choices.json', choices)
    args = (*common, path, choices_pin)
    with pytest.raises(ValueError):
        analysis_review.result_preview(*args)
    result = analysis_review.result_preview(*args, confirmed=True)
    target = tmp_path / 'private-human-analysis-summary.json'
    with pytest.raises(ValueError):
        analysis_review.retain(analysis_review.result_preview, args, analysis_review.PIN,
                               target=target, expected='0' * 64, confirmed=True)
    assert not target.exists()
    assert analysis_review.retain(analysis_review.result_preview, args, analysis_review.PIN,
                                  target=target, expected=result[analysis_review.PIN],
                                  confirmed=True) == result
    assert analysis_review.retain(analysis_review.result_preview, args, analysis_review.PIN,
                                  target=target, expected=result[analysis_review.PIN],
                                  verify=True, confirmed=True) == result
    assert b'Private human review reason' not in target.read_bytes()
    assert str(tmp_path).encode() not in target.read_bytes()
    path.write_bytes(b'{}')
    with pytest.raises(ValueError):
        analysis_review.result_preview(*args, confirmed=True)


@pytest.mark.parametrize('family', ['roster', 'result'])
def test_analysis_review_pages_preserve_exact_claim_denominators(analysis_review_source, family):
    files, receipt = analysis_review_source
    roster = analysis_review.roster(receipt, receipt[analysis_return.PIN], files)
    choices = human_review_choices(roster, ['declined', 'requires_independent_verification', 'unreviewed'])
    result = analysis_review.project(roster, roster[analysis_review.ROSTER_PIN],
                                     choices, analysis_review.digest(choices))
    value, key = (roster, analysis_review.ROSTER_PIN) if family == 'roster' else (result, analysis_review.PIN)
    offset, rows = 0, []
    while True:
        page = analysis_review.page(value, value[key], family, offset, 1)
        assert page['original_claim_count'] == 3
        assert page['citation_count'] == 2
        assert page['cited_evidence_count'] == 2
        assert page['uncited_evidence_count'] == 0
        assert all(page[key] is False for key in analysis_review.FALSE_FIELDS)
        rows.extend(page['rows'])
        if page['next_offset'] is None:
            break
        offset = page['next_offset']
    assert rows == value['rows']
    assert b'Private human review reason' not in analysis_review.canonical(rows)


from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_replay_operator as branch_replay


def replay_test_bindings(stage, root):
    values = {}
    for flag, field in branch_replay.fields(stage).items():
        if field.kind == 'path':
            values[flag] = str(root / flag[2:])
        elif field.kind == 'pin':
            values[flag] = pin(flag)
        elif field.kind == 'positive_int':
            values[flag] = 1000000
        elif field.kind == 'context_bytes':
            values[flag] = 32
        elif field.kind == 'occurrence_limit':
            values[flag] = 4
        elif field.kind == 'profile_ordinals':
            values[flag] = [2, 3, 5]
        else:
            raise AssertionError('Unknown test field kind')
    return values


@pytest.mark.parametrize('stage', list(branch_replay.STAGES))
def test_replay_schema_is_fixed_and_never_stores_fresh_authority(stage, tmp_path):
    bindings = replay_test_bindings(stage, tmp_path)
    definition = branch_replay.STAGES[stage]
    schema = branch_replay.schema(stage)
    value = branch_replay.binding_value(stage, bindings)
    expected = branch_replay.digest(value)
    assert schema['source_binding_count'] == len(bindings)
    assert schema['fresh_confirmation_flags'] == list(definition.confirmations)
    assert set(schema['operations']) == set(definition.operations)
    assert all(value[field] is False and schema[field] is False for field in branch_replay.FALSE_FIELDS)
    assert set(value['bindings']) == set(bindings)
    assert not set(bindings) & set(branch_replay.CONFIRMATIONS)
    assert '--output' not in bindings
    assert '--show-private-json' not in bindings
    assert '--expected-sha256' not in bindings
    assert branch_replay.validate(value, expected) == value
    summary = branch_replay.describe(value, expected)
    assert summary['source_values_not_printed']
    assert str(tmp_path).encode() not in branch_replay.canonical(summary)
    assert not summary['source_profile_tree_member']


@pytest.mark.parametrize('stage', list(branch_replay.STAGES))
def test_replay_invocations_require_every_fresh_confirmation(stage, tmp_path):
    bindings = replay_test_bindings(stage, tmp_path)
    value = branch_replay.binding_value(stage, bindings)
    expected = branch_replay.digest(value)
    definition = branch_replay.STAGES[stage]
    operation = definition.operations[0]
    controls = list(definition.confirmations)
    with pytest.raises(ValueError):
        branch_replay.invocation(value, expected, operation, {})
    with pytest.raises(ValueError):
        branch_replay.invocation(value, expected, operation, {}, confirmations=controls[:-1])
    with pytest.raises(ValueError):
        branch_replay.invocation(value, expected, operation, {}, confirmations=[*controls, controls[0]])
    with pytest.raises(ValueError):
        branch_replay.invocation(value, expected, operation, {}, confirmations=[*controls, '--send'])
    argv = branch_replay.invocation(value, expected, operation, {}, confirmations=controls)
    assert argv[:2] == [definition.route, operation]
    assert argv[-len(controls):] == controls
    assert [flag for flag in argv if flag.startswith('--profile-ordinal=')] == [
        '--profile-ordinal=2', '--profile-ordinal=3', '--profile-ordinal=5']
    assert '--show-private-json' not in argv
    assert all(isinstance(arg, str) for arg in argv)
    for name, binding in bindings.items():
        if not isinstance(binding, list):
            assert name + '=' + str(binding) in argv


@pytest.mark.parametrize('stage', list(branch_replay.STAGES))
def test_replay_retention_uses_independent_fresh_destination_and_pin(stage, tmp_path):
    bindings = replay_test_bindings(stage, tmp_path)
    value = branch_replay.binding_value(stage, bindings)
    expected = branch_replay.digest(value)
    definition = branch_replay.STAGES[stage]
    operation = next(name for name in definition.operations if name.endswith('export'))
    controls = definition.confirmations
    target = str(tmp_path / 'new-private-output')
    fresh = {'--output': target, '--expected-sha256': pin('preview')}
    argv = branch_replay.invocation(value, expected, operation, fresh, confirmations=controls)
    assert '--output=' + target in argv
    assert '--expected-sha256=' + pin('preview') in argv
    for invalid in ({}, {'--output': target}, {**fresh, '--confirm-local': True},
                    {**fresh, '--index': target}, {**fresh, '--expected-sha256': 'wrong'}):
        with pytest.raises(ValueError):
            branch_replay.invocation(value, expected, operation, invalid, confirmations=controls)


@pytest.mark.parametrize('stage', [stage for stage, spec in branch_replay.STAGES.items()
                                  if spec.page_pin_flag])
def test_replay_page_controls_are_fresh_bound_and_require_disclosure(stage, tmp_path):
    value = branch_replay.binding_value(stage, replay_test_bindings(stage, tmp_path))
    expected = branch_replay.digest(value)
    definition = branch_replay.STAGES[stage]
    operation = next(name for name in definition.operations if name.endswith('page'))
    fresh = {'--page-pin': pin('report'), '--offset': 0, '--limit': 1}
    if definition.families:
        fresh['--family'] = definition.families[0]
    controls = definition.confirmations
    with pytest.raises(ValueError):
        branch_replay.invocation(value, expected, operation, fresh, confirmations=controls)
    argv = branch_replay.invocation(value, expected, operation, fresh, confirmations=controls,
                                    show_private_json=True)
    assert definition.page_pin_flag + '=' + pin('report') in argv
    assert '--offset=0' in argv and '--limit=1' in argv
    assert argv[-1] == '--show-private-json'
    with pytest.raises(ValueError):
        branch_replay.invocation(value, expected, operation, {**fresh, '--family': 'unknown'},
                                 confirmations=controls, show_private_json=True)
    for bad in (0, 101, True):
        with pytest.raises(ValueError):
            branch_replay.invocation(value, expected, operation, {**fresh, '--limit': bad},
                                     confirmations=controls, show_private_json=True)


@pytest.mark.parametrize('bad', [
    'missing', 'extra', 'relative_path', 'wrong_pin', 'bool_limit', 'zero_limit',
    'duplicate_ordinals', 'reorder_ordinals', 'bool_ordinal', 'too_many_ordinals',
    'stored_operation', 'stored_authority', 'stored_output',
])
def test_replay_bindings_fail_closed_on_unexpected_source_or_control_shape(tmp_path, bad):
    stage = 'analysis-return'
    bindings = replay_test_bindings(stage, tmp_path)
    if bad == 'missing':
        bindings.pop('--index')
    elif bad == 'extra':
        bindings['--unexpected'] = 'value'
    elif bad == 'relative_path':
        bindings['--index'] = 'relative/file'
    elif bad == 'wrong_pin':
        bindings['--tree-sha256'] = 'not a pin'
    elif bad == 'bool_limit':
        bindings['--max-analysis-return-bytes'] = True
    elif bad == 'zero_limit':
        bindings['--max-analysis-return-bytes'] = 0
    elif bad == 'duplicate_ordinals':
        bindings['--profile-ordinal'] = [2, 2]
    elif bad == 'reorder_ordinals':
        bindings['--profile-ordinal'] = [3, 2]
    elif bad == 'bool_ordinal':
        bindings['--profile-ordinal'] = [True, 2]
    elif bad == 'too_many_ordinals':
        bindings['--profile-ordinal'] = list(range(1, 18))
    elif bad == 'stored_operation':
        bindings['--local-operation'] = 'export'
    elif bad == 'stored_authority':
        bindings['--confirm-local'] = True
    elif bad == 'stored_output':
        bindings['--output'] = str(tmp_path / 'output')
    with pytest.raises(ValueError):
        branch_replay.binding_value(stage, bindings)


def test_replay_manifest_remains_private_and_cannot_override_or_join_source_tree(tmp_path, monkeypatch):
    stage = 'mask'
    bindings = replay_test_bindings(stage, tmp_path)
    input_path, input_pin = save(tmp_path / 'replay-input.json',
                                 branch_replay.input_value(stage, bindings))
    value = branch_replay.create_preview(stage, input_path, input_pin, confirmed=True)
    expected = branch_replay.digest(value)
    target = tmp_path / 'private-replay.json'
    with pytest.raises(ValueError):
        branch_replay.retain(stage, input_path, input_pin, target=target,
                             expected='0' * 64, confirmed=True)
    assert not target.exists()
    assert branch_replay.retain(stage, input_path, input_pin, target=target,
                                expected=expected, confirmed=True) == value
    assert branch_replay.retain(stage, input_path, input_pin, target=target,
                                expected=expected, verify=True, confirmed=True) == value
    with pytest.raises(ValueError):
        comparison.profile.validate(value, expected)
    with pytest.raises(ValueError):
        branch_replay.retain(stage, input_path, input_pin, target=bindings['--index'],
                             expected=expected, confirmed=True)
    captured = []
    monkeypatch.setattr(branch_replay.dispatcher, 'main', lambda argv: captured.append(argv) or 0)
    controls = branch_replay.STAGES[stage].confirmations
    assert branch_replay.run(target, expected, 'preview', {}, confirmations=controls) == 0
    assert len(captured) == 1
    assert captured[0][:2] == ['manual-evidence-profile-branch-mask', 'preview']
    with pytest.raises(ValueError):
        branch_replay.run(target, expected, 'export', {
            '--output': str(target), '--expected-sha256': pin('result')}, confirmations=controls)
    with pytest.raises(ValueError):
        branch_replay.run(target, expected, 'preview', {'--index': str(tmp_path / 'different')},
                          confirmations=controls)
    assert len(captured) == 1


def material_replay_bindings(args):
    return_args, summary_path, summary_pin, index_path, index_pin, max_material = args
    plan_args, plan_path, plan_pin, returns_path, returns_pin = return_args
    original, review_result, review_result_pin, followup_scope, followup_scope_pin, requests, requests_pin = plan_args
    tree, comparison_path, comparison_pin, review_scope, review_scope_pin, review_choices, review_choices_pin = original
    tree_index, tree_index_pin, tree_pin, ordinals = tree
    values = {
        '--index': tree_index, '--index-sha256': tree_index_pin, '--tree-sha256': tree_pin,
        '--profile-ordinal': ordinals, '--comparison': comparison_path, '--comparison-sha256': comparison_pin,
        '--review-scope': review_scope, '--review-scope-bytes-sha256': review_scope_pin,
        '--review-choices': review_choices, '--review-choices-sha256': review_choices_pin,
        '--retained-review-result': review_result, '--review-result-sha256': review_result_pin,
        '--followup-scope': followup_scope, '--followup-scope-bytes-sha256': followup_scope_pin,
        '--followup-requests': requests, '--followup-requests-sha256': requests_pin,
        '--retained-followup-plan': plan_path, '--followup-plan-sha256': plan_pin,
        '--followup-returns': returns_path, '--followup-returns-sha256': returns_pin,
        '--retained-return-summary': summary_path, '--return-summary-sha256': summary_pin,
        '--material-index': index_path, '--material-index-sha256': index_pin,
        '--max-material-package-bytes': max_material,
    }
    fields = branch_replay.fields('material')
    return {name: str(value) if fields[name].kind == 'path' else value
            for name, value in values.items()}


def test_replay_dispatches_actual_material_preview_with_fresh_explicit_controls(retained_material, tmp_path, capsys):
    args, artifact, raw = retained_material
    controls = {'confirmed': True, 'material_retention_confirmed': True}
    receipt = material.preview(*args, **controls)
    value = branch_replay.binding_value('material', material_replay_bindings(args))
    path, expected = save(tmp_path / 'material-replay.json', value)
    confirmations = branch_replay.STAGES['material'].confirmations
    cli_args = ['manual-evidence-profile-branch-replay', 'run',
                '--replay-bindings', str(path), '--replay-bindings-sha256', expected,
                '--local-operation', 'preview']
    for control in confirmations:
        cli_args.append('--confirm-control=' + control)
    assert cli.main(cli_args) == 0
    assert capsys.readouterr().out.strip() == receipt[material.PIN]
    artifact.write_bytes(raw + b'!')
    with pytest.raises(SystemExit) as exc:
        cli.main(cli_args)
    assert exc.value.code == 2
