"""Offline retained customer review cross-checks arithmetic and provenance."""
from copy import deepcopy
from html.parser import HTMLParser

import pytest

from evals import task_context_pilot_delivery_advisory_customer_pilot_review as review
from evals import task_context_pilot_delivery_advisory_customer_pilot_review_html as html
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_review_operator as operator
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_operator as local
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_acceptance_operator as accepted
from evals import task_context_pilot_delivery_advisory_customer_pilot as pilot
from evals import task_context_pilot_delivery_advisory_customer_pilot_acceptance as acceptance
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_operator import retained, save
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_acceptance_operator import criteria_for


@pytest.fixture
def reports(retained, tmp_path):
    sources, _ = retained
    m = local.preview(*sources, confirmed=True)
    criteria = criteria_for(sources, tmp_path)
    a = accepted.preview(sources, *criteria, confirmed=True)
    spec = local._material(*sources[:2])[0]
    return spec, sources[1], m, m[local.PIN], a, a[accepted.PIN]


class Inspect(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []
        self.attributes = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.attributes.extend(attrs)


def test_private_offline_review_no_active_content(reports):
    value = review.project(*reports)
    raw = html.render(value, value[review.PIN])
    assert raw == html.render(value, value[review.PIN])
    assert b'Not established (incomplete coverage)' in raw
    assert b'not independently verified business truth' in raw
    assert b'Content-Security-Policy' in raw
    assert not value['original_source_bytes_reproduced_in_this_view']
    assert not value['deployment_approved']
    assert not value['roi_established']
    parsed = Inspect()
    parsed.feed(raw.decode('utf-8'))
    assert not set(parsed.tags) & {'script', 'img', 'iframe', 'link', 'form', 'a', 'object'}
    assert all(key not in ('src', 'href') and not key.startswith('on') for key, _ in parsed.attributes)


def test_review_does_not_mutate_sources(reports):
    saved = deepcopy(reports)
    value = review.project(*reports)
    value['arms'][0]['criteria'].clear()
    assert reports == saved


@pytest.mark.parametrize('which', ['measurement_pin', 'acceptance_pin', 'measurement_link', 'gate', 'cost', 'source', 'authority'])
def test_exact_reports_and_arithmetic_required(reports, which):
    args = list(deepcopy(reports))
    m, a = args[2], args[4]
    if which == 'measurement_pin':
        args[3] = '0' * 64
    elif which == 'acceptance_pin':
        args[5] = '0' * 64
    elif which == 'measurement_link':
        a['measurement_report_sha256'] = '0' * 64
    elif which == 'gate':
        nested = a['acceptance']
        nested['arms'][0]['criteria'][0]['observed_yes_count'] += 1
        nested[acceptance.PIN] = review.digest({k: v for k, v in nested.items() if k != acceptance.PIN})
    elif which == 'cost':
        nested = m['measurement']
        nested['arms'][0]['declared_total_cost_microunits']['observed_sum'] = 99999
        nested[pilot.PIN] = review.digest({k: v for k, v in nested.items() if k != pilot.PIN})
        m[local.PIN] = review.digest({k: v for k, v in m.items() if k != local.PIN})
        args[3] = m[local.PIN]
        a['measurement_report_sha256'] = args[3]
    elif which == 'source':
        a['observations_bytes_sha256'] = '0' * 64
    elif which == 'authority':
        a['deployment_approved'] = True
    if which not in ('measurement_pin', 'acceptance_pin'):
        a[accepted.PIN] = review.digest({k: v for k, v in a.items() if k != accepted.PIN})
        args[5] = a[accepted.PIN]
    with pytest.raises(ValueError):
        review.project(*args)


def test_html_round_trip_retained_files_only(reports, tmp_path):
    spec, spec_pin, m, m_pin, a, a_pin = reports
    paths = []
    for name, value in (('specification', spec), ('measurement', m), ('acceptance', a)):
        path, _ = save(tmp_path / (name + '.json'), value)
        paths.append(path)
    args = (paths[0], spec_pin, paths[1], m_pin, paths[2], a_pin)
    result = operator.preview(*args, confirmed=True)
    target = tmp_path / 'review.html'
    assert operator.export(*args, target=target, expected=result['html_bytes_sha256'], confirmed=True) == result
    assert operator.verify(*args, target=target, expected=result['html_bytes_sha256'], confirmed=True) == result
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.verify(*args, target=target, expected=result['html_bytes_sha256'], confirmed=True)
    for path in paths:
        with pytest.raises(ValueError):
            operator.export(*args, target=path, expected=result['html_bytes_sha256'], confirmed=True)
