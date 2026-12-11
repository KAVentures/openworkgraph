"""Allowlisted numeric and categorical facts for a private release handoff.

The caller verifies exact source custody and supplies packet-local aliases.
Never copy arbitrary source labels, dates, source pins, paths, or prose.
This projection is not a disclosure authorization or measurement verifier.
"""
from fractions import Fraction
import re

KINDS = ('release', 'group_release', 'case_release', 'case_transition')
UNITS = ('count', 'milliseconds', 'bytes', 'basis_points')
DISPOSITIONS = ('report_not_retained', 'not_comparable', 'minimum_change_not_met',
                'followup_threshold_not_met', 'declared_change_criterion_met')
CHANGES = ('report_absent_both', 'report_first_retained', 'report_no_longer_retained',
           'same_exact_report', 'source_changed_same_endpoint', 'endpoint_changed')
MAX_CASES = 128
MAX_RELEASES = 12
MAX_VALUE = 10 ** 12
ALIAS = re.compile(r'[gc][0-9]{3}\Z')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def integer(value, low=0, high=MAX_VALUE):
    require(type(value) is int and low <= value <= high, 'Invalid bounded release fact integer')
    return value


def boolean(value):
    require(type(value) is bool, 'Expected explicit categorical boolean')
    return value


def pin(value):
    return isinstance(value, str) and len(value) == 64 and all(c in '0123456789abcdef' for c in value)


def alias(value, prefix):
    require(isinstance(value, str) and ALIAS.fullmatch(value) and value[0] == prefix
            and 1 <= int(value[1:]) <= MAX_CASES,
            'Expected bounded packet-local opaque alias')
    return value


def group_facts(group, group_alias):
    name = alias(group_alias, 'g')
    unit = group['unit']
    direction = group['direction']
    require(unit in UNITS and direction in ('increase', 'decrease'),
            'Unsupported release group metric semantics')
    limit = 10000 if unit == 'basis_points' else MAX_VALUE
    return {'group': name, 'unit': unit, 'direction': direction,
            'minimum_improvement': integer(group['minimum_improvement'], high=limit),
            'require_followup_threshold_met': boolean(group['require_followup_threshold_met'])}


def _ordinal(value):
    return integer(value, 1, MAX_RELEASES)


def _counts(frozen, retained, comparable):
    frozen = integer(frozen, 1, MAX_CASES)
    retained = integer(retained, 0, frozen)
    comparable = integer(comparable, 0, retained)
    return {'frozen_case_count': frozen, 'retained_report_count': retained,
            'missing_report_count': frozen - retained, 'comparable_case_count': comparable,
            'noncomparable_case_count': frozen - comparable}


def _fraction(value, denominator):
    if denominator == 0:
        require(value is None, 'Zero comparable denominator must remain null')
        return None, None
    require(isinstance(value, dict) and set(value) == {'numerator', 'denominator'},
            'Expected exact retained rational fraction')
    numerator = integer(value['numerator'], 0, denominator)
    divisor = integer(value['denominator'], 1, denominator)
    fraction = Fraction(numerator, divisor)
    require(fraction.numerator == numerator and fraction.denominator == divisor
            and 0 <= fraction <= 1,
            'Fraction must be canonical, reduced and bounded')
    successes = fraction * denominator
    require(successes.denominator == 1, 'Fraction does not reconcile with frozen denominator')
    return {'numerator': numerator, 'denominator': divisor}, successes.numerator


def _release(row, frozen):
    counts = _counts(frozen, row['retained_report_case_count'], row['comparable_case_count'])
    require(integer(row['missing_report_case_count'], 0, frozen) == counts['missing_report_count'],
            'Original release report population differs')
    all_comparable = boolean(row['all_frozen_cases_comparable'])
    all_success = boolean(row['all_frozen_declared_change_criteria_met'])
    require(all_comparable == (counts['comparable_case_count'] == frozen)
            and (not all_success or all_comparable), 'Original release coverage flags differ')
    return {'release_number': _ordinal(row['release_number']), **counts,
            'all_frozen_cases_comparable': all_comparable,
            'all_frozen_declared_change_criteria_met': all_success}


def _group_release(row, group, group_alias):
    semantic = group_facts(group, group_alias)
    require(row['group_id'] == group['group_id'] and row['metric'] == group['metric']
            and row['unit'] == semantic['unit'], 'Original group metric correspondence differs')
    counts = _counts(row['frozen_case_count'], row['retained_report_count'], row['comparable_case_count'])
    all_fraction, successes = _fraction(row['declared_success_fraction_all_frozen_cases'],
                                         counts['frozen_case_count'])
    comparable_fraction, comparable_successes = _fraction(
        row['declared_success_fraction_comparable_cases_only'], counts['comparable_case_count'])
    require(successes <= counts['comparable_case_count']
            and (successes == comparable_successes if comparable_successes is not None else successes == 0),
            'Declared success fractions do not reconcile')
    return {**semantic, 'release_number': _ordinal(row['release_number']), **counts,
            'declared_success_count': successes,
            'declared_success_fraction_all_frozen_cases': all_fraction,
            'declared_success_fraction_comparable_cases_only': comparable_fraction}


def _case_release(row, group, group_alias, case_alias):
    semantic = group_facts(group, group_alias)
    require(row['group_id'] == group['group_id'], 'Original case group correspondence differs')
    retained = row['outcome_report_sha256'] is not None
    comparable = boolean(row['pair_comparable'])
    state = row['disposition']
    require(state in DISPOSITIONS, 'Unknown declared case disposition')
    if retained:
        require(all(pin(row[key]) for key in ('outcome_report_sha256', 'baseline_snapshot_sha256',
                                             'followup_snapshot_sha256'))
                and state != DISPOSITIONS[0], 'Retained case requires exact endpoint pins')
    else:
        require(row['baseline_snapshot_sha256'] is None and row['followup_snapshot_sha256'] is None
                and state == DISPOSITIONS[0], 'Missing case report cannot carry retained endpoint pins')
    require(comparable == (state in DISPOSITIONS[2:]), 'Original case comparability differs')
    change = row['directional_improvement']
    if comparable:
        limit = 10000 if semantic['unit'] == 'basis_points' else MAX_VALUE
        integer(change, -limit, limit)
        enough = change >= semantic['minimum_improvement']
        require(enough == (state != DISPOSITIONS[2])
                and (state != DISPOSITIONS[3] or semantic['require_followup_threshold_met']),
                'Original directional change disposition differs')
    else:
        require(change is None, 'Noncomparable case improvement must remain null')
    return {**semantic, 'case': alias(case_alias, 'c'),
            'release_number': _ordinal(row['release_number']), 'report_retained': retained,
            'pair_comparable': comparable, 'disposition': state, 'directional_improvement': change}


def _transition(row, group, group_alias, case_alias):
    semantic = group_facts(group, group_alias)
    require(row['group_id'] == group['group_id'], 'Original transition group correspondence differs')
    before, after = _ordinal(row['from_release_number']), _ordinal(row['to_release_number'])
    require(after == before + 1 and row['change'] in CHANGES,
            'Expected adjacent original release transition')
    reappeared = boolean(row['reappeared_after_unretained_release'])
    different = boolean(row['different_report_after_unretained_release'])
    prior = row['last_previously_retained_report_sha256']
    require((not reappeared or row['change'] == CHANGES[1]) and (not different or reappeared)
            and (pin(prior) if reappeared else prior is None),
            'Original reappearance and replacement correspondence differs')
    return {**semantic, 'case': alias(case_alias, 'c'), 'from_release_number': before,
            'to_release_number': after, 'change': row['change'],
            'reappeared_after_unretained_release': reappeared,
            'different_report_after_unretained_release': different}


def fact(kind, row, *, frozen_case_count=None, group=None, group_alias=None, case_alias=None):
    """Produce only explicit allowed categorical facts, never copy a source row wholesale."""
    require(kind in KINDS and isinstance(row, dict), 'Explicit supported release fact kind required')
    if kind == 'release':
        require(group is None and group_alias is None and case_alias is None,
                'Release-wide fact cannot contain group or case identity')
        body = _release(row, frozen_case_count)
    else:
        require(isinstance(group, dict) and frozen_case_count is None,
                'Explicit original group semantics required for selected row')
        if kind == 'group_release':
            require(case_alias is None, 'Group-wide fact cannot contain a case alias')
            body = _group_release(row, group, group_alias)
        elif kind == 'case_release':
            body = _case_release(row, group, group_alias, case_alias)
        else:
            body = _transition(row, group, group_alias, case_alias)
    return {'kind': kind, **body}
