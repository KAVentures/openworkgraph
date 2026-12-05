"""Branch comparison preserves exact ancestry without source disclosure."""
from copy import deepcopy
from hashlib import sha256

import pytest

from evals import advisory_investigation as cli
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_tree_operator as tree
from evals import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_operator as branch


def pin(value):
    return sha256(value.encode()).hexdigest()


def bindings(stage, root):
    result = {}
    for flag, field in profile.fields(stage).items():
        if field.kind == 'path':
            result[flag] = str(root / 'private-source' / flag[2:])
        elif field.kind == 'pin':
            result[flag] = pin(flag)
        elif field.kind == 'positive_int':
            result[flag] = 1000000
        elif field.kind == 'enum':
            result[flag] = field.choices[0]
        else:
            raise AssertionError('Unknown profile contract field')
    return result


def extend(parent, stage, root, overrides=None):
    additions = {name: value for name, value in bindings(stage, root).items()
                 if name not in parent['bindings']}
    additions.update(overrides or {})
    return profile.extend(parent, profile.digest(parent), stage, additions)


@pytest.fixture
def population(tmp_path):
    tmp_path.chmod(0o700)
    root = profile.profile('question-package', bindings('question-package', tmp_path))
    stage = 'returned-analysis-import'
    extra = {name: field for name, field in profile.fields(stage).items()
             if name not in root['bindings']}
    differing = next(name for name, field in extra.items() if field.kind == 'pin')
    left = extend(root, stage, tmp_path, {differing: pin('left private response')})
    right = extend(root, stage, tmp_path, {differing: pin('right private response')})
    comparison = extend(root, 'returned-comparison', tmp_path)
    scope = extend(comparison, 'comparison-review-scope', tmp_path)
    values = [root, left, right, comparison, scope]
    return values, [profile.digest(v) for v in values], differing


def project(population, selected):
    values, pins, _ = population
    return branch.project(values, pins, pin('private index'), selected)


def test_same_stage_sibling_difference_and_explicit_selection(population, tmp_path):
    report = project(population, [2, 3])
    values, pins, differing = population
    assert report['common_ancestor_ordinal'] == 1
    assert report['selected_profile_count'] == 2
    assert report['omitted_profile_count'] == 3
    assert report['divergent_pair_count'] == 1
    pair = report['pair_comparison'][0]
    assert pair['relationship'] == 'divergent'
    assert pair['same_source_contract']
    assert not pair['same_exact_binding_population']
    assert pair['different_shared_flags'] == [differing]
    assert pair['left_only_flags'] == pair['right_only_flags'] == []
    assert pair['common_ancestor_binding_count'] == len(values[0]['bindings'])
    assert pair['equal_shared_binding_count'] + 1 == len(values[1]['bindings'])
    assert report['different_binding_flag_count'] == 1
    field = next(row for row in report['field_comparison'] if row['flag'] == differing)
    assert field['exact_binding_groups'] == [[2], [3]]
    assert not field['inherited_from_common_ancestor']
    raw = branch.canonical(report)
    for value in values:
        for name, binding in value['bindings'].items():
            kind = profile.fields(value['stage'])[name].kind
            if kind in ('path', 'pin'):
                assert binding.encode() not in raw
    assert str(tmp_path).encode() not in raw
    assert all(report[key] is False for key in branch.FALSE_FIELDS)


def test_cross_contract_comparison_and_ancestor_pairs(population):
    report = project(population, [2, 4, 5])
    pairs = {(row['left_profile_ordinal'], row['right_profile_ordinal']): row
             for row in report['pair_comparison']}
    assert report['common_ancestor_ordinal'] == 1
    assert report['pair_count'] == 3
    assert report['divergent_pair_count'] == 2
    assert pairs[4, 5]['relationship'] == 'left_is_ancestor'
    assert pairs[4, 5]['common_ancestor_ordinal'] == 4
    assert pairs[4, 5]['left_edges_from_common_ancestor'] == 0
    assert pairs[4, 5]['right_edges_from_common_ancestor'] == 1
    assert not pairs[4, 5]['different_shared_flags']
    assert not pairs[4, 5]['left_only_flags']
    assert pairs[4, 5]['right_only_flags']
    assert not pairs[2, 4]['same_source_contract']
    assert report['partially_present_flag_count'] > 0
    assert report['selected_binding_membership_count'] == sum(
        row['binding_count'] for row in report['selected_profiles'])
    for row in report['field_comparison']:
        assert sorted(row['present_profile_ordinals'] + row['absent_profile_ordinals']) == [2, 4, 5]
        assert sorted(x for group in row['exact_binding_groups'] for x in group) == row['present_profile_ordinals']
        assert row['distinct_exact_binding_group_count'] == len(row['exact_binding_groups'])


@pytest.mark.parametrize('bad', [[], [1], [1, 1], [2, 1], [0, 2],
                                 [1, 6], [True, 2], ['1', 2], None])
def test_bad_explicit_selection_refused(population, bad):
    with pytest.raises(ValueError):
        project(population, bad)


def test_unselected_tampered_node_still_refused(population):
    values, pins, differing = population
    altered = deepcopy(values)
    altered[4]['parent_profile_bytes_sha256'] = pins[1]
    altered_pins = [profile.digest(value) for value in altered]
    with pytest.raises(ValueError):
        branch.project(altered, altered_pins, pin('private index'), [2, 3])


@pytest.mark.parametrize('family', branch.FAMILIES)
def test_pagination_covers_exact_rows_and_preserves_denominators(population, family):
    report = project(population, [1, 2, 3, 4, 5])
    expected = report[branch.PIN]
    offset, actual = 0, []
    while True:
        page = branch.page(report, expected, family, offset, 2)
        assert page['selected_profile_count'] == 5
        assert page['original_row_count'] == len(report[family])
        assert all(page[key] is False for key in branch.FALSE_FIELDS)
        actual.extend(page['rows'])
        if page['next_offset'] is None:
            break
        offset = page['next_offset']
    assert actual == report[family]
    empty = branch.page(report, expected, family, len(actual), 1)
    assert empty['rows'] == []
    assert empty['remaining_row_count'] == 0
    assert empty['next_offset'] is None


def test_wrong_report_pin_and_resealed_authority_refused(population):
    report = project(population, [2, 3])
    with pytest.raises(ValueError):
        branch.page(report, '0' * 64, 'pair_comparison', 0, 1)
    for field in branch.FALSE_FIELDS:
        altered = dict(report)
        altered.pop(branch.PIN)
        altered[field] = True
        altered[branch.PIN] = branch.digest(altered)
        with pytest.raises(ValueError):
            branch.page(altered, altered[branch.PIN], 'pair_comparison', 0, 1)


def save(path, value):
    path.write_bytes(profile.canonical(value))
    path.chmod(0o600)
    return path, profile.digest(value)


@pytest.fixture
def retained(population, tmp_path):
    values, pins, _ = population
    entries = [save(tmp_path / ('profile-%d.json' % i), value)
               for i, value in enumerate(values)]
    index = tree.index(entries)
    index_path, index_pin = save(tmp_path / 'index.json', index)
    tree_report = tree.preview(index_path, index_pin, confirmed=True)
    return (index_path, index_pin, tree_report[tree.PIN], [2, 3]), entries


def test_round_trip_requires_independent_tree_and_report_pins(retained, tmp_path):
    args, entries = retained
    target = tmp_path / 'comparison.json'
    with pytest.raises(ValueError):
        branch.preview(*args)
    with pytest.raises(ValueError):
        branch.preview(args[0], args[1], '0' * 64, args[3], confirmed=True)
    report = branch.preview(*args, confirmed=True)
    expected = report[branch.PIN]
    with pytest.raises(ValueError):
        branch.retain(*args, target=target, expected='0' * 64, confirmed=True)
    assert not target.exists()
    assert branch.retain(*args, target=target, expected=expected, confirmed=True) == report
    original = target.read_bytes()
    assert branch.retain(*args, target=target, expected=expected, verify=True, confirmed=True) == report
    assert target.read_bytes() == original
    assert all(sha256(path.read_bytes()).hexdigest() == digest for path, digest in entries)
    target.write_bytes(original + b' ')
    with pytest.raises(ValueError):
        branch.retain(*args, target=target, expected=expected, verify=True, confirmed=True)


def test_unselected_original_mutation_refused(retained):
    args, entries = retained
    entries[-1][0].write_bytes(b'{}')
    with pytest.raises(ValueError):
        branch.preview(*args, confirmed=True)


def test_source_and_index_target_aliases_refused(retained, population):
    args, entries = retained
    values, _, _ = population
    report = branch.preview(*args, confirmed=True)
    path_flag = next(name for name, field in profile.fields(values[0]['stage']).items()
                     if field.kind == 'path')
    for target in [args[0], entries[0][0], values[0]['bindings'][path_flag]]:
        with pytest.raises(ValueError):
            branch.retain(*args, target=target, expected=report[branch.PIN], confirmed=True)


def test_dispatcher_explicit_private_disclosure(retained, capsys):
    args, _ = retained
    flags = ['--index', str(args[0]), '--index-sha256', args[1],
             '--tree-sha256', args[2], '--profile-ordinal', '2',
             '--profile-ordinal', '3', '--confirm-local']
    route = 'manual-evidence-profile-branch-comparison'
    report = branch.preview(*args, confirmed=True)
    assert cli.main([route, 'preview', *flags]) == 0
    assert capsys.readouterr().out.strip() == report[branch.PIN]
    page_flags = ['--comparison-sha256', report[branch.PIN],
                  '--family', 'pair_comparison']
    with pytest.raises(SystemExit) as exc:
        cli.main([route, 'page', *flags, *page_flags])
    assert exc.value.code == 2
    assert cli.main([route, 'page', *flags, *page_flags, '--show-private-json']) == 0
    assert 'pair_comparison' in capsys.readouterr().out
