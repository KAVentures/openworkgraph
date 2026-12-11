"""Offline HTML is deterministic, escaped and nonauthorizing."""
from copy import deepcopy
from html.parser import HTMLParser

import pytest

from evals import task_context_pilot_delivery_advisory_trial_brief as brief
from evals import task_context_pilot_delivery_advisory_trial_brief_render as render
from test_task_context_pilot_delivery_advisory_trial_brief import material, p


class Inspect(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []
        self.attributes = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.attributes.extend((tag, key, value) for key, value in attrs)


def value():
    return brief.project(*material())


def test_complete_readable_offline_view_with_no_active_content():
    original = value()
    raw = render.render(original, original[brief.PIN])
    assert raw.startswith(b'<!doctype html>')
    assert b'Private advisory pilot review' in raw
    assert b'Frozen arms in declared order; not ranked' in raw
    assert b'Actual billed cost' in raw
    assert b'Not established' in raw
    assert b'not confidence intervals' in raw
    assert b'No separate human disposition declaration supplied' in raw
    assert b'Private review note' not in raw
    parsed = Inspect()
    parsed.feed(raw.decode('utf-8'))
    assert not set(parsed.tags) & {'script', 'iframe', 'object', 'embed', 'form', 'img', 'link', 'a'}
    assert all(key not in ('src', 'href') and not key.startswith('on') for _, key, _ in parsed.attributes)
    assert b"Content-Security-Policy" in raw
    assert raw == render.render(original, original[brief.PIN])
    receipt = render.receipt(original, original[brief.PIN])
    assert receipt['html_byte_count'] == len(raw)
    assert not receipt['external_distribution_authorized']
    assert not receipt['deployment_approved']


def test_markup_in_private_labels_is_escaped_even_with_resigned_projection():
    original = value()
    arm = original['arms'][0]
    arm['model'] = '<script>alert("private")</script>'
    arm['endpoint'] = 'https://example.test/?x=<img src=x onerror=alert(1)>'
    arm['arm_review_row_sha256'] = p({key: value for key, value in arm.items() if key != 'arm_review_row_sha256'})
    original[brief.PIN] = p({key: value for key, value in original.items() if key != brief.PIN})
    raw = render.render(original, original[brief.PIN])
    assert b'<script>' not in raw and b'<img' not in raw
    assert b'&lt;script&gt;' in raw and b'&lt;img' in raw


def test_explicit_disposition_reason_is_not_disclosed():
    original = value()
    pin = original[brief.PIN]
    declaration = brief.declaration(original, pin, 'owner')
    declaration['arms'][0].update(state='refer_for_separate_governance_review', declared_date='2027-01-08',
                                  private_reason='secret reasoning')
    raw = render.render(original, pin, declaration, p(declaration))
    assert b'Refer for separate governance review' in raw
    assert b'governance referral with outstanding criteria' in raw
    assert b'secret reasoning' not in raw
    assert b'No provider ranking' in raw


def test_very_small_nonzero_cost_preserves_exact_fraction():
    assert 'exact 1/1000000000000' in render._amount({'numerator': 1, 'denominator': 1000000000000}, 'USD')


@pytest.mark.parametrize('which', ['pin', 'declaration', 'wrong_declaration_pin', 'partial'])
def test_exact_source_and_optional_declaration_required(which):
    original = value()
    pin = original[brief.PIN]
    declared = brief.declaration(original, pin, 'owner')
    if which == 'pin':
        pin = '0' * 64
    elif which == 'declaration':
        declared['arms'][0]['state'] = 'approve'
    declared_pin = '0' * 64 if which == 'wrong_declaration_pin' else p(declared)
    if which == 'partial':
        declared_pin = None
    with pytest.raises(ValueError):
        render.render(original, pin, declared, declared_pin)


def test_render_does_not_mutate_sources():
    original = value()
    saved = deepcopy(original)
    render.render(original, original[brief.PIN])
    assert original == saved
