"""Import bounded normalized customer telemetry without guessing field mappings.

The CSV format is intentionally narrow. An authorized source-system export
or local operator must provide opaque occurrence and record IDs, a fixed
role, explicit unit and one canonical value. CSV bytes are evidence, not
proof that the original source system actually emitted truthful data.
Duplicate candidate observations are never summed or silently selected.
"""
import csv
import io
import re
from collections import defaultdict, Counter
from copy import deepcopy
from hashlib import sha256

from . import task_context_pilot_delivery_advisory_customer_pilot as pilot
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

CATALOG = 'openworkgraph.delivery-advisory-customer-pilot-telemetry-catalog.v1'
CATALOG_PIN = 'advisory_customer_pilot_telemetry_catalog_sha256'
DECLARATION = 'openworkgraph.delivery-advisory-customer-pilot-telemetry-selection.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-telemetry-import.v1'
PIN = 'advisory_customer_pilot_telemetry_import_sha256'
HEADER = ('occurrence_id', 'source_record_id', 'role', 'unit', 'value')
METRIC_ROLES = tuple('metrics.' + name for name in pilot.METRICS)
COST_ROLES = tuple('costs_microunits.' + name for name in pilot.COSTS)
ROLES = (*METRIC_ROLES, *COST_ROLES, 'outcome', 'safety')
MAX_SOURCE_BYTES = 2 * 1024 * 1024
MAX_TOTAL_SOURCE_BYTES = 32 * 1024 * 1024
MAX_SOURCES = 32
MAX_ROWS = 8192
MAX_BYTES = 8 * 1024 * 1024
STATES = ('missing', 'single_source_selected', 'ambiguous_pending', 'explicitly_selected', 'explicitly_omitted')
CHOICES = ('pending', 'select', 'omit')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def unit(role, currency):
    require(role in ROLES, 'Unsupported normalized telemetry role')
    if role in COST_ROLES:
        return currency + '_microunits'
    if role in ('outcome', 'safety'):
        return 'state'
    metric = role.split('.', 1)[1]
    if metric.endswith('_minutes'):
        return 'minutes'
    if metric.endswith('_tokens'):
        return 'tokens'
    return 'count'


def _value(role, text):
    require(isinstance(text, str), 'Explicit normalized value string required')
    if role == 'outcome':
        require(text in pilot.OUTCOMES, 'Unsupported declared outcome state')
        return text
    if role == 'safety':
        require(text in pilot.SAFETY, 'Unsupported declared safety state')
        return text
    require(re.fullmatch(r'0|[1-9][0-9]{0,12}', text) is not None, 'Canonical nonnegative integer required')
    return matrix.integer(int(text), 0, pilot.MAX_METRIC)


def _parsed(spec, spec_pin, raw, expected, label):
    require(isinstance(raw, bytes) and 0 < len(raw) <= MAX_SOURCE_BYTES
            and matrix.pin(expected) and sha256(raw).hexdigest() == expected,
            'Exact bounded normalized telemetry source bytes required')
    matrix.label(label)
    slots = {row['occurrence_id'] for row in pilot.slots(spec, spec_pin)}
    text = raw.decode('utf-8', errors='strict')
    require(not text.startswith('\ufeff') and '\x00' not in text, 'Canonical UTF-8 telemetry text required')
    rows = []
    seen = set()
    try:
        reader = csv.reader(io.StringIO(text, newline=''), strict=True)
        require(tuple(next(reader, ())) == HEADER, 'Exact normalized telemetry header required')
        for record_number, row in enumerate(reader, 1):
            require(record_number <= MAX_ROWS and len(row) == len(HEADER), 'Normalized telemetry row exceeds schema or budget')
            ident, record_id, role, declared_unit, value = row
            require(ident in slots and role in ROLES, 'Unknown frozen occurrence or telemetry role')
            matrix.label(record_id)
            require(declared_unit == unit(role, spec['currency']), 'Explicit telemetry unit differs from frozen role')
            key = (ident, record_id.casefold(), role)
            require(key not in seen, 'Duplicate normalized source record for exact occurrence role')
            seen.add(key)
            candidate = {'occurrence_id': ident, 'source_label': label, 'source_bytes_sha256': expected,
                         'source_record_number': record_number, 'source_record_id': record_id,
                         'role': role, 'unit': declared_unit, 'value': _value(role, value)}
            candidate['candidate_sha256'] = digest(candidate)
            rows.append(candidate)
    except csv.Error as exc:
        raise ValueError('Malformed normalized telemetry CSV') from exc
    return rows


def catalog(spec, spec_pin, sources):
    """Sources are explicit (label, independent byte digest, exact bytes) tuples."""
    slots = pilot.slots(spec, spec_pin)
    require(isinstance(sources, (list, tuple)) and len(sources) <= MAX_SOURCES,
            'Bounded normalized telemetry source roster required')
    rows = []
    headers = []
    seen_labels, seen_pins = set(), set()
    total_bytes = 0
    for item in sources:
        require(isinstance(item, (list, tuple)) and len(item) == 3, 'Explicit normalized source tuple required')
        label, pin, raw = item
        matrix.label(label)
        require(matrix.pin(pin) and isinstance(raw, bytes), 'Exact normalized source bytes required')
        require(label.casefold() not in seen_labels and pin not in seen_pins,
                'Duplicate source label or exact normalized source bytes')
        seen_labels.add(label.casefold())
        seen_pins.add(pin)
        total_bytes += len(raw)
        require(total_bytes <= MAX_TOTAL_SOURCE_BYTES, 'Combined normalized telemetry source bytes exceed budget')
        parsed = _parsed(spec, spec_pin, raw, pin, label)
        rows.extend(parsed)
        require(len(rows) <= MAX_ROWS, 'Combined normalized telemetry row population exceeds budget')
        headers.append({'source_label': label, 'source_bytes_sha256': pin, 'byte_count': len(raw),
                        'record_count': len(parsed)})
    grouped = defaultdict(list)
    for row in rows:
        grouped[row['occurrence_id'], row['role']].append(row)
    groups = []
    for slot in slots:
        for role in ROLES:
            selected = grouped[slot['occurrence_id'], role]
            pins = [row['candidate_sha256'] for row in selected]
            groups.append({**slot, 'role': role, 'unit': unit(role, spec['currency']),
                           'candidate_count': len(selected), 'candidate_sha256s': pins,
                           'candidate_roster_sha256': digest(pins),
                           'distinct_value_count': len({row['value'] for row in selected}),
                           'multiple_candidate_sources_require_review': len(selected) > 1})
    value = {'format': CATALOG, 'frozen_specification_sha256': spec_pin,
             'currency': spec['currency'], 'source_count': len(headers),
             'source_byte_count': total_bytes, 'source_record_count': len(rows),
             'sources': headers, 'candidates': rows, 'groups': groups,
             'frozen_occurrence_count': len(slots), 'frozen_field_count': len(groups),
             'multiple_candidate_field_count': sum(row['candidate_count'] > 1 for row in groups),
             'source_system_identity_verified': False, 'source_truth_verified': False,
             'independent_source_count_established': False, 'deployment_approved': False,
             'execution_authorized': False, 'external_distribution_authorized': False}
    value[CATALOG_PIN] = digest(value)
    require(len(canonical(value)) <= MAX_BYTES, 'Normalized telemetry catalog exceeds byte budget')
    return value


def _catalog(spec, spec_pin, value, expected):
    slots = pilot.slots(spec, spec_pin)
    require(isinstance(value, dict) and value.get('format') == CATALOG
            and matrix.pin(expected) and value.get(CATALOG_PIN) == expected
            and digest({key: item for key, item in value.items() if key != CATALOG_PIN}) == expected
            and value['frozen_specification_sha256'] == spec_pin and value['currency'] == spec['currency']
            and all(value[key] is False for key in ('source_system_identity_verified', 'source_truth_verified',
                'independent_source_count_established', 'deployment_approved', 'execution_authorized',
                'external_distribution_authorized')), 'Exact nonauthorizing normalized telemetry catalog required')
    source_rows = value['sources']
    require(isinstance(source_rows, list) and len(source_rows) <= MAX_SOURCES
            and value['source_count'] == len(source_rows), 'Retained normalized source population differs')
    matrix._names(source_rows, 'source_label')
    by_pin = {}
    for row in source_rows:
        matrix.exact(row, ('source_label', 'source_bytes_sha256', 'byte_count', 'record_count'))
        pin = pilot._pin(row['source_bytes_sha256'])
        require(pin not in by_pin, 'Duplicate retained normalized source identity')
        matrix.integer(row['byte_count'], 1, MAX_SOURCE_BYTES)
        matrix.integer(row['record_count'], 0, MAX_ROWS)
        by_pin[pin] = row
    require(value['source_byte_count'] == sum(row['byte_count'] for row in source_rows)
            and value['source_byte_count'] <= MAX_TOTAL_SOURCE_BYTES,
            'Retained normalized source byte total differs')
    candidates = value['candidates']
    require(isinstance(candidates, list) and len(candidates) <= MAX_ROWS
            and value['source_record_count'] == len(candidates), 'Retained candidate population differs')
    candidate_pins, source_keys = set(), set()
    grouped = defaultdict(list)
    known_slots = {row['occurrence_id'] for row in slots}
    counts = Counter()
    for row in candidates:
        matrix.exact(row, ('occurrence_id', 'source_label', 'source_bytes_sha256', 'source_record_number',
                           'source_record_id', 'role', 'unit', 'value', 'candidate_sha256'))
        ident, role = row['occurrence_id'], row['role']
        require(ident in known_slots and role in ROLES and row['unit'] == unit(role, spec['currency']),
                'Retained normalized candidate role differs')
        matrix.label(row['source_record_id'])
        pin = row['source_bytes_sha256']
        require(pin in by_pin and row['source_label'] == by_pin[pin]['source_label'],
                'Candidate does not bind retained normalized source')
        counts[pin] += 1
        require(row['source_record_number'] == counts[pin] and type(row['source_record_number']) is int,
                'Retained normalized source record number differs')
        source_key = (pin, ident, row['source_record_id'].casefold(), role)
        candidate_pin = row['candidate_sha256']
        require(source_key not in source_keys and candidate_pin not in candidate_pins
                and digest({key: item for key, item in row.items() if key != 'candidate_sha256'}) == candidate_pin,
                'Repeated or invalid retained normalized candidate identity')
        source_keys.add(source_key)
        candidate_pins.add(candidate_pin)
        if role in ('outcome', 'safety'):
            _value(role, row['value'])
        else:
            matrix.integer(row['value'], 0, pilot.MAX_METRIC)
        grouped[ident, role].append(row)
    require(all(counts[pin] == row['record_count'] for pin, row in by_pin.items()),
            'Retained normalized source record counts differ')
    groups = []
    for slot in slots:
        for role in ROLES:
            rows = grouped[slot['occurrence_id'], role]
            pins = [row['candidate_sha256'] for row in rows]
            groups.append({**slot, 'role': role, 'unit': unit(role, spec['currency']),
                           'candidate_count': len(rows), 'candidate_sha256s': pins,
                           'candidate_roster_sha256': digest(pins),
                           'distinct_value_count': len({row['value'] for row in rows}),
                           'multiple_candidate_sources_require_review': len(rows) > 1})
    require(value['groups'] == groups and value['frozen_occurrence_count'] == len(slots)
            and value['frozen_field_count'] == len(groups)
            and value['multiple_candidate_field_count'] == sum(row['candidate_count'] > 1 for row in groups),
            'Retained normalized field roster or count differs')
    return grouped


def selection_template(spec, spec_pin, value, expected, reviewer):
    _catalog(spec, spec_pin, value, expected)
    matrix.label(reviewer)
    return {'format': DECLARATION, 'frozen_specification_sha256': spec_pin,
            'telemetry_catalog_sha256': expected, 'private_reviewer_label': reviewer,
            'fields': [{'occurrence_id': row['occurrence_id'], 'role': row['role'],
                        'candidate_roster_sha256': row['candidate_roster_sha256'],
                        'state': 'pending', 'selected_candidate_sha256': None, 'private_reason': None}
                       for row in value['groups'] if row['candidate_count'] > 1]}


def _selections(spec, spec_pin, value, expected, declaration, declaration_pin):
    if declaration is None:
        require(declaration_pin is None, 'Complete optional normalized selection declaration required')
        return {}
    template = selection_template(spec, spec_pin, value, expected, declaration['private_reviewer_label'])
    matrix.exact(declaration, template)
    require(matrix.pin(declaration_pin) and digest(declaration) == declaration_pin
            and all(declaration[key] == template[key] for key in template if key != 'fields')
            and len(canonical(declaration)) <= MAX_BYTES, 'Exact normalized selection declaration required')
    rows = declaration['fields']
    require(isinstance(rows, list) and len(rows) == len(template['fields']), 'Every ambiguous field requires an explicit selection state')
    groups = {(row['occurrence_id'], row['role']): row for row in value['groups']}
    result = {}
    for row, original in zip(rows, template['fields']):
        matrix.exact(row, original)
        key = (row['occurrence_id'], row['role'])
        require(all(row[k] == original[k] for k in ('occurrence_id', 'role', 'candidate_roster_sha256'))
                and row['state'] in CHOICES, 'Selection does not bind original ambiguous field')
        selected = row['selected_candidate_sha256']
        reason = row['private_reason']
        if row['state'] == 'pending':
            require(row == original, 'Pending selection cannot contain invented decision')
        else:
            require(isinstance(reason, str) and 0 < len(reason) <= 2000 and bool(reason.strip())
                    and all(c in '\n\t' or (ord(c) >= 32 and not 0xD800 <= ord(c) <= 0xDFFF) for c in reason),
                    'Explicit bounded private selection reason required')
            require(selected in groups[key]['candidate_sha256s'] if row['state'] == 'select' else selected is None,
                    'Selection does not identify an original retained candidate')
        result[key] = row
    return result


def _assign(observation, role, candidate):
    value, pin = candidate['value'], candidate['source_bytes_sha256']
    if role in ('outcome', 'safety'):
        observation[role] = pilot.judgment(value, 'source_linked', pin)
    else:
        section, name = role.split('.', 1)
        observation[section][name] = pilot.measurement(value, 'source_linked', pin)


def project(spec, spec_pin, value, expected, declaration=None, declaration_pin=None):
    grouped = _catalog(spec, spec_pin, value, expected)
    selections = _selections(spec, spec_pin, value, expected, declaration, declaration_pin)
    observations = []
    fields = []
    for slot in pilot.slots(spec, spec_pin):
        ident = slot['occurrence_id']
        observed = pilot.observation(ident, metrics=dict.fromkeys(pilot.METRICS), costs=dict.fromkeys(pilot.COSTS))
        for role in ROLES:
            candidates = grouped[ident, role]
            row = selections.get((ident, role))
            chosen = None
            if not candidates:
                state = STATES[0]
            elif len(candidates) == 1:
                chosen, state = candidates[0], STATES[1]
            elif row is None or row['state'] == 'pending':
                state = STATES[2]
            elif row['state'] == 'omit':
                state = STATES[4]
            else:
                chosen = next(candidate for candidate in candidates if candidate['candidate_sha256'] == row['selected_candidate_sha256'])
                state = STATES[3]
            # Safety is conservative: retain the first exact adverse candidate
            # in frozen source order even when selection is pending, omitted,
            # or favorable. Selection still remains visible as a declaration.
            adverse_rows = [item for item in candidates if role == 'safety' and item['value'] == pilot.SAFETY[1]]
            adverse = bool(adverse_rows)
            effective = adverse_rows[0] if adverse else chosen
            if effective is not None:
                _assign(observed, role, effective)
            fields.append({**slot, 'role': role, 'state': state, 'candidate_count': len(candidates),
                           'candidate_roster_sha256': digest([item['candidate_sha256'] for item in candidates]),
                           'selected_candidate_sha256': chosen['candidate_sha256'] if chosen is not None else None,
                           'selected_source_bytes_sha256': chosen['source_bytes_sha256'] if chosen is not None else None,
                           'original_critical_failure_candidate_present': adverse,
                           'effective_candidate_sha256': effective['candidate_sha256'] if effective is not None else None,
                           'effective_source_bytes_sha256': effective['source_bytes_sha256'] if effective is not None else None,
                           'critical_failure_preserved_over_selection': adverse and effective != chosen,
                           'private_selection_reason_sha256': digest(row['private_reason'])
                               if row is not None and row['private_reason'] is not None else None})
        observations.append(observed)
    observation_value = pilot.observations(spec, spec_pin, observations)
    counts = Counter(row['state'] for row in fields)
    result = {'format': FORMAT, 'frozen_specification_sha256': spec_pin, 'telemetry_catalog_sha256': expected,
              'selection_declaration_bytes_sha256': declaration_pin,
              'observations_bytes_sha256': digest(observation_value), 'observations': observation_value,
              'frozen_occurrence_count': len(observations), 'frozen_field_count': len(fields),
              'field_state_counts': {state: counts[state] for state in STATES},
              'original_critical_failure_candidate_field_count': sum(
                  row['original_critical_failure_candidate_present'] for row in fields),
              'fields': fields, 'source_truth_verified': False,
              'source_system_identity_verified': False, 'reviewer_identity_verified': False,
              'independent_source_count_established': False, 'deployment_approved': False,
              'execution_authorized': False, 'external_distribution_authorized': False}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Normalized telemetry import exceeds private byte budget')
    return result
