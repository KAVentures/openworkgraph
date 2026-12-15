"""Exact matched declared measurements without imputation or causal inference."""
UNITS = ('count', 'milliseconds', 'bytes', 'basis_points')
DIRECTIONS = ('increase', 'decrease')
ENDPOINT_STATES = ('report_unobserved', 'observation_missing', 'observed')
DISPOSITIONS = ('not_comparable', 'minimum_change_not_met', 'followup_threshold_not_met',
                'declared_change_criterion_met')
MAX_VALUE = 10 ** 12


def require(condition, message):
    if not condition:
        raise ValueError(message)


def pin(value):
    return isinstance(value, str) and len(value) == 64 and all(c in '0123456789abcdef' for c in value)


def integer(value, low=0, high=MAX_VALUE):
    require(type(value) is int and low <= value <= high, 'Invalid bounded declared measurement')
    return value


def _limit(unit):
    require(unit in UNITS, 'Unsupported declared measurement unit')
    return 10000 if unit == 'basis_points' else MAX_VALUE


def endpoint(value, unit):
    """Normalize an observed criterion without interpreting absent values as zero."""
    limit = _limit(unit)
    if value is None:
        return {'state': ENDPOINT_STATES[0], 'value': None, 'threshold_disposition': None,
                'observation_artifact_bytes_sha256': None}
    require(isinstance(value, dict) and set(value) == {
        'declared_observed_value', 'disposition', 'observation_artifact_bytes_sha256'},
        'Unexpected exact declared endpoint fields')
    observed = value['declared_observed_value']
    state = value['disposition']
    artifact = value['observation_artifact_bytes_sha256']
    if observed is None:
        require(state == 'missing_observation' and artifact is None,
                'Missing declared observation must have null artifact digest')
        return {'state': ENDPOINT_STATES[1], 'value': None, 'threshold_disposition': state,
                'observation_artifact_bytes_sha256': None}
    integer(observed, high=limit)
    require(state in ('threshold_met', 'threshold_not_met') and pin(artifact),
            'Observed endpoint requires exact declared threshold state and artifact digest')
    return {'state': ENDPOINT_STATES[2], 'value': observed, 'threshold_disposition': state,
            'observation_artifact_bytes_sha256': artifact}


def compare(before, after, unit, direction, minimum_improvement, require_followup_threshold_met):
    """Compare only two explicit observations for the same original metric."""
    limit = _limit(unit)
    require(direction in DIRECTIONS and type(require_followup_threshold_met) is bool,
            'Explicit declared comparison direction and threshold requirement required')
    integer(minimum_improvement, high=limit)
    baseline, followup = endpoint(before, unit), endpoint(after, unit)
    comparable = baseline['state'] == followup['state'] == ENDPOINT_STATES[2]
    change = improvement = threshold = change_met = same_bytes = None
    if not comparable:
        disposition = DISPOSITIONS[0]
    else:
        change = followup['value'] - baseline['value']
        improvement = change if direction == 'increase' else -change
        change_met = improvement >= minimum_improvement
        threshold = followup['threshold_disposition'] == 'threshold_met'
        same_bytes = baseline['observation_artifact_bytes_sha256'] == followup['observation_artifact_bytes_sha256']
        require(not same_bytes or baseline['value'] == followup['value']
                and baseline['threshold_disposition'] == followup['threshold_disposition'],
                'Identical observation bytes cannot declare different values or threshold states')
        disposition = (DISPOSITIONS[1] if not change_met else DISPOSITIONS[2]
                       if require_followup_threshold_met and not threshold else DISPOSITIONS[3])
    return {
        'unit': unit, 'direction': direction, 'minimum_improvement': minimum_improvement,
        'require_followup_threshold_met': require_followup_threshold_met,
        'baseline': baseline, 'followup': followup, 'pair_comparable': comparable,
        'followup_minus_baseline': change, 'directional_improvement': improvement,
        'minimum_improvement_met': change_met, 'followup_threshold_met': threshold,
        'same_observation_artifact_bytes': same_bytes, 'disposition': disposition,
        'measurement_truth_verified': False, 'causal_effect_established': False,
    }
