"""Author a comparable declared customer pilot environment.

Native AI and native AI plus OWG use the same declared base client, model,
source-access policy, documentation and execution environment. Optional raw
evidence assistance is a distinct arm. Digests bind declarations, not proof
that the real client or source system used that configuration.
"""
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_customer_pilot as pilot
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-design.v1'
CONFIG = 'openworkgraph.delivery-advisory-customer-pilot-arm-config.v1'
REPORT = 'openworkgraph.delivery-advisory-customer-pilot-design-report.v1'
PIN = 'advisory_customer_pilot_design_sha256'
MAX_BYTES = 512 * 1024
ASSIGNMENT = ('paired_declared_cases', 'paired_randomized_order_declared')
COMMON_FIELDS = ('client_configuration_sha256', 'model_configuration_sha256',
                 'source_access_policy_sha256', 'company_documentation_sha256',
                 'execution_environment_sha256', 'human_review_protocol_sha256')
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def environment(**bindings):
    matrix.exact(bindings, COMMON_FIELDS)
    for pin in bindings.values():
        pilot._pin(pin)
    return dict(bindings)


def arm(arm_id, mode, assistance_configuration_sha256):
    matrix.label(arm_id)
    require(mode in pilot.MODES, 'Supported declared comparison mode required')
    if mode == pilot.MODES[0]:
        require(assistance_configuration_sha256 is None, 'Native AI baseline cannot declare additional assistance')
    else:
        pilot._pin(assistance_configuration_sha256)
    return {'arm_id': arm_id, 'mode': mode, 'assistance_configuration_sha256': assistance_configuration_sha256}


def configuration(common, declared_arm):
    environment(**common)
    matrix.exact(declared_arm, ('arm_id', 'mode', 'assistance_configuration_sha256'))
    arm(**declared_arm)
    return {'format': CONFIG, 'common_environment': deepcopy(common),
            'declared_arm': deepcopy(declared_arm)}


def validate(value, expected):
    matrix.exact(value, ('format', 'study_id', 'currency', 'assignment_method', 'common_environment',
                         'cases', 'arms'))
    require(value['format'] == FORMAT and matrix.pin(expected) and digest(value) == expected
            and len(canonical(value)) <= MAX_BYTES, 'Exact private customer pilot design required')
    require(value['assignment_method'] in ASSIGNMENT, 'Explicit declared assignment method required')
    common = value['common_environment']
    environment(**common)
    rows = value['arms']
    require(isinstance(rows, list) and 2 <= len(rows) <= pilot.MAX_ARMS,
            'Native and OWG-assisted declared configurations required')
    for row in rows:
        matrix.exact(row, ('arm_id', 'mode', 'assistance_configuration_sha256'))
        arm(**row)
    require(len({row['assistance_configuration_sha256'] for row in rows}) == len(rows),
            'Distinct assistance configuration identities required')
    # Reuse the authoritative frozen pilot specification validator for all
    # case, mode, currency and population constraints.
    return pilot.specification(value['study_id'], value['currency'], value['cases'], [
        pilot.arm(row['arm_id'], row['mode'], digest(configuration(common, row))) for row in rows])


def design(study_id, currency, assignment_method, common, cases, arms):
    value = {'format': FORMAT, 'study_id': study_id, 'currency': currency,
             'assignment_method': assignment_method, 'common_environment': deepcopy(common),
             'cases': deepcopy(list(cases)), 'arms': deepcopy(list(arms))}
    validate(value, digest(value))
    return value


def project(value, expected):
    spec = validate(value, expected)
    common = value['common_environment']
    rows = []
    for declared, frozen in zip(value['arms'], spec['arms']):
        config = configuration(common, declared)
        require(digest(config) == frozen['configuration_sha256'], 'Arm configuration binding differs')
        rows.append({'arm_id': frozen['arm_id'], 'mode': frozen['mode'],
                     'configuration': config, 'configuration_sha256': frozen['configuration_sha256']})
    result = {'format': REPORT, 'design_bytes_sha256': expected, 'frozen_specification': spec,
              'frozen_specification_sha256': digest(spec), 'declared_assignment_method': value['assignment_method'],
              'common_environment_sha256': digest(common), 'arm_configurations': rows,
              'declared_common_environment_equal_across_arms': True,
              'real_client_configuration_verified': False, 'real_source_access_verified': False,
              'documentation_availability_verified': False, 'random_assignment_independently_verified': False,
              'representativeness_verified': False, 'preregistration_time_verified': False,
              'causal_effect_established': False, 'deployment_approved': False,
              'execution_authorized': False, 'external_distribution_authorized': False}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private pilot design report exceeds byte budget')
    return result


def template():
    return {'format': FORMAT, 'study_id': None, 'currency': None, 'assignment_method': None,
            'common_environment': dict.fromkeys(COMMON_FIELDS),
            'cases': [{'case_id': None, 'workflow_family': None, 'source_scope_sha256': None,
                       'outcome_contract_sha256': None}],
            'arms': [{'arm_id': None, 'mode': mode, 'assistance_configuration_sha256': None}
                     for mode in pilot.MODES[:2]]}
