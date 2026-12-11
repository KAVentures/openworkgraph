"""Explicit delivery disclosure retains failed decisions without small-panel numbers."""

import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_brief as brief
from evals import task_context_pilot_delivery_brief_release as release
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_delivery_brief import example
from test_task_context_pilot_delivery_handoff import freeze, complete, review
from test_task_context_pilot_input_lineage import chain, build
from test_task_context_pilot_context_evidence import approved
from test_task_context_pilot_enrollment import setup


def policy(report, minimum=2, mode='numeric_if_all_panels_meet_minimum'):
    value = release.specification(*(report[k] for k in release.PINS), minimum, mode)
    return value, ab.digest(value)


def rehash(report):
    report['decision_brief_sha256'] = ab.digest({
        k: v for k, v in report.items() if k != 'decision_brief_sha256'})
    return report


def with_strata(report, sizes):
    member = report['members'][0]
    groups = []
    for i, size in enumerate(sizes, 1):
        groups.append({'kind': 'family', 'ordinal_identity': {'family_ordinal': i},
                       'explicitly_required_intersection': None, 'case_count': size,
                       'minimum_cases': 1, 'arms': None, 'paired_candidate_minus_control': None,
                       'unrecorded_attempts_by_arm': None,
                       'gates': {'case_count': 'met' if size else 'not_met',
                                 'any_wrong': 'unresolved'},
                       'decision': 'additional_evidence_required' if size else 'criteria_not_met'})
    member['output_strata'] = {'scope': 'original_output_only_strata',
                               'group_gates_decision': 'criteria_not_met' if 0 in sizes
                               else 'additional_evidence_required', 'groups': groups}
    return rehash(report)


def projected(report, minimum=2, mode='numeric_if_all_panels_meet_minimum'):
    return release._project(report, *policy(report, minimum, mode))


def assert_suppressed(result):
    assert result['numeric_detail_suppressed']
    assert result['numeric_detail'] is None
    assert 'unique_holdout_cases' not in result
    for m in result['members']:
        assert m['numeric_detail'] is None
        if m['joint_evidence'] is not None:
            assert m['joint_evidence']['source_case_count'] is None
        if m['output_strata'] is not None:
            assert all(g['numeric_detail'] is None for g in m['output_strata']['groups'])
    assert not result['anonymization_verified']
    assert not result['external_distribution_performed']
    assert not result['execution_authorized']
    assert not result['differential_privacy_verified']
    assert 'All numeric result tables suppressed' in release.render_html(result).decode()


@pytest.mark.parametrize('which', ['explicit', 'holdout', 'source', 'small_group', 'empty_group'])
def test_all_numeric_suppressed_but_original_failure_stays_visible(which):
    report = brief._project(*example('joint_required' if which == 'source' else 'output_only'))
    if which in ('small_group', 'empty_group'):
        report = with_strata(report, [2, 1 if which == 'small_group' else 0])
    result = projected(report, minimum=3 if which == 'holdout' else 2,
                       mode='decisions_only' if which == 'explicit' else 'numeric_if_all_panels_meet_minimum')
    assert_suppressed(result)
    assert result['original_suite_decision'] == 'criteria_not_met'
    assert result['delivery_disposition'] == 'blocked'
    assert result['review_action_types_present'] == ['review_missing_required_attempt']
    assert 'missing' in result['required_receipt_categories_present']
    assert result['members'][0]['declared_effort_gate'] == 'unresolved'
    if which == 'source':
        assert result['members'][0]['joint_evidence']['document_coverage_gates']['augmented'] == 'unresolved'
    elif which in ('small_group', 'empty_group'):
        groups = result['members'][0]['output_strata']['groups']
        assert len(groups) == 2 and groups[1]['gates']['any_wrong'] == 'unresolved'
        assert groups[0]['numeric_detail'] is None
        if which == 'empty_group':
            assert groups[1]['decision'] == 'criteria_not_met'
    assert 'blocked' in release.render_html(result).decode()
    for secret in ('secret-provider', 'secret-company', 'secret-model', 'sensitive-slot', 'sensitive-case'):
        assert secret not in str(result) and secret not in release.render_html(result).decode()


def test_explicit_numeric_permission_preserves_unknown_and_known_zero():
    report = brief._project(*example())
    result = projected(report)
    assert not result['numeric_detail_suppressed']
    assert result['numeric_detail']['unique_holdout_cases'] == 2
    m = result['members'][0]['numeric_detail']
    assert m['arms'] == report['members'][0]['arms']
    assert m['arms']['augmented']['declared_cost_per_qualified_success_minor'] is None
    assert m['arms']['observed']['declared_cost_per_qualified_success_minor']['numerator'] == 0
    assert m['arms']['augmented']['stable_success']['unknown'] == 1
    assert m['arms']['augmented']['implementation_effort']['complete_declared_person_minutes'] is None
    html = release.render_html(result).decode()
    assert '3/2' in html and 'Unknown' in html
    assert '<script' not in html and 'https://' not in html
    assert not result['execution_authorized']


def test_all_groups_meet_minimum_numeric_group_detail_retained():
    report = with_strata(brief._project(*example()), [2, 2])
    result = projected(report)
    groups = result['members'][0]['output_strata']['groups']
    assert all(g['numeric_detail']['case_count'] == 2 for g in groups)
    assert not result['numeric_detail_suppressed']


@pytest.mark.parametrize('which', ['policy_pin', 'changed_policy', 'wrong_brief_pin', 'wrong_suite_pin',
                                  'altered_report', 'bad_counts', 'bad_mode', 'bool_minimum'])
def test_invalid_policy_or_original_projection_refused(which):
    report = brief._project(*example())
    p, pin = policy(report)
    if which == 'policy_pin':
        pin = '0'*64
    elif which == 'changed_policy':
        p['minimum_cases_for_numeric_detail'] = 1
    elif which == 'wrong_brief_pin':
        p['decision_brief_sha256'] = '0'*64
        pin = ab.digest(p)
    elif which == 'wrong_suite_pin':
        p['suite_sha256'] = '0'*64
        pin = ab.digest(p)
    elif which == 'altered_report':
        report['delivery_disposition'] = 'independent_implementation_review_required'
    elif which == 'bad_counts':
        report['required_receipt_counts']['planned'] = 8
        rehash(report)
        p, pin = policy(report)
    elif which == 'bad_mode':
        p['mode'] = 'public'
        pin = ab.digest(p)
    else:
        p['minimum_cases_for_numeric_detail'] = True
        pin = ab.digest(p)
    with pytest.raises(ValueError):
        release._project(report, p, pin)


def actual(chain, tmp_path):
    args, _, _ = complete(freeze(chain), tmp_path, development=False, blocks=1)
    original = review(args)
    combined = (*args, original['delivery_handoff_review_sha256'])
    report = brief.review(*combined, confirmed=True)
    return combined, report


def test_recomputed_original_bundle_and_changed_artifact(chain, tmp_path):
    args, report = actual(chain, tmp_path)
    p, pin = policy(report, minimum=3)
    target = tmp_path / 'release'
    opts = {'policy': p, 'policy_pin': pin, 'destination': target, 'confirmed': True}
    receipt = release.export(*args, **opts)
    result = ws.load_json(target / 'disclosure.json')
    assert_suppressed(result)
    assert result['delivery_disposition'] == report['delivery_disposition']
    assert set(f.name for f in target.iterdir()) == set(release.FILES)
    assert release.verify(*args, bundle_pin=receipt['delivery_disclosure_bundle_sha256'], **opts) == receipt
    (target / 'disclosure.html').write_bytes(b'changed')
    with pytest.raises(ValueError):
        release.verify(*args, bundle_pin=receipt['delivery_disclosure_bundle_sha256'], **opts)


def test_refuse_wrong_independent_basis_before_output(chain, tmp_path):
    args, report = actual(chain, tmp_path)
    p, _ = policy(report)
    p['decision_brief_sha256'] = '0'*64
    target = tmp_path / 'release'
    with pytest.raises(ValueError):
        release.export(*args, policy=p, policy_pin=ab.digest(p), destination=target, confirmed=True)
    assert not target.exists()


def test_cli_policy_export_and_verify(chain, tmp_path, capsys):
    args, report = actual(chain, tmp_path)
    roots, frozen, prep, policies, plan, plan_pin, ri, inputs, entries, evidence, delivery_pin = args
    def write(name, value):
        path = tmp_path / (name + '.json')
        collector.save(path, ws.json_bytes(value))
        return str(path)
    target_policy = tmp_path / 'policy.json'
    assert release.main(['specification', '--suite-sha256', frozen['suite_sha256'],
                         '--suite-review-sha256', report['suite_review_sha256'],
                         '--delivery-review-sha256', delivery_pin,
                         '--brief-sha256', report['decision_brief_sha256'],
                         '--mode', 'decisions_only', '--minimum-cases', '3',
                         '--output', str(target_policy), '--confirm-local']) == 0
    pin = capsys.readouterr().out.strip()
    common = ['--members', str(next(iter(roots.values())).parent.parent),
              '--suite', write('suite', frozen), '--confirm-local']
    for name in ('enrollment_spec', 'evidence_spec', 'context_plan', 'request_plan',
                 'enrollment_plan', 'pins'):
        common.extend(('--' + name.replace('_', '-'), write(name, prep[name])))
    for name, path in prep['paths'].items():
        common.extend(('--' + name, str(path)))
    for mid, value in inputs.items():
        collector.save(roots[mid].parent / 'review.json', ws.json_bytes(value))
    index = {eid: {k: str(v) if k in ('exchange', 'returns') else write(eid + '-' + k, v)
                   for k, v in entry.items()} for eid, entry in entries.items()}
    target = tmp_path / 'release'
    flags = [*common, '--policies', write('policies', policies),
             '--delivery-plan', write('plan', plan), '--delivery-plan-sha256', plan_pin,
             '--review-inputs', write('review-inputs', ri), '--closure-index', write('index', index),
             '--operational-evidence', str(evidence), '--delivery-review-sha256', delivery_pin,
             '--disclosure-policy', str(target_policy), '--disclosure-policy-sha256', pin,
             '--bundle', str(target)]
    assert release.main(['export', *flags]) == 0
    bundle_pin = capsys.readouterr().out.strip()
    assert bundle_pin == ws.load_json(target / 'disclosure-receipt.json')['delivery_disclosure_bundle_sha256']
    assert release.main(['verify', *flags, '--bundle-sha256', bundle_pin]) == 0
    assert capsys.readouterr().out.strip() == bundle_pin
