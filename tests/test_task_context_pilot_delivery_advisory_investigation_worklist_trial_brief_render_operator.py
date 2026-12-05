"""Exact private offline HTML export protects original retained sources."""
from pathlib import Path

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_worklist_trial_brief_render_operator as operator
from evals import task_context_pilot_delivery_advisory_investigation_worklist_trial_brief_operator as retained
from evals import task_context_pilot_delivery_advisory_trial_brief as brief
from test_task_context_pilot_delivery_advisory_investigation_worklist_trial_brief_operator import brief_source
from test_task_context_pilot_delivery_advisory_investigation_worklist_trial_policy_operator import criteria_source
from test_task_context_pilot_delivery_advisory_investigation_worklist_trial_resolution_operator import original
from test_task_context_pilot_delivery_advisory_investigation_worklist_trial_agreement_operator import roster
from test_task_context_pilot_delivery_advisory_investigation_worklist_trial_adjudication_operator import preparation, selection_source
from test_task_context_pilot_delivery_advisory_investigation_worklist_trial_operator import observed_trial, frozen_trial
from test_task_context_pilot_delivery_advisory_investigation_worklist_exchange_operator import prepared
from test_task_context_pilot_delivery_advisory_investigation_lineage_scope_operator import scope_source
from test_task_context_pilot_delivery_advisory_investigation_lineage_query_operator import query_source
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_progress_operator import retained_progress
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_operator import retained_chain, save


@pytest.fixture
def html_source(brief_source, tmp_path):
    args, roster, artifact, calls = brief_source
    value = retained.preview(*args, confirmed=True)
    path = tmp_path / 'brief.json'
    pin = value[brief.PIN]
    retained.export(*args, path, pin, confirmed=True)
    declared = brief.declaration(value, pin, 'owner')
    declared['arms'][0].update(state='collect_more_evidence', declared_date='2027-01-08',
                               private_reason='Private owner reasoning')
    declaration_path, declaration_pin = save(tmp_path / 'disposition.json', declared)
    return (args, path, pin, declaration_path, declaration_pin), roster, artifact, calls


def test_private_offline_html_round_trip(html_source, tmp_path):
    args, roster, artifact, calls = html_source
    result = operator.preview(*args, confirmed=True)
    assert result['retained_sources_reproduced']
    assert not result['external_resources_loaded']
    assert not result['external_distribution_authorized']
    target = tmp_path / 'pilot.html'
    pin = result['html_bytes_sha256']
    assert operator.export(*args, target, pin, confirmed=True) == result
    assert operator.verify(*args, target, pin, confirmed=True) == result
    raw = target.read_bytes()
    assert b'Collect more evidence' in raw
    assert b'Private owner reasoning' not in raw
    assert str(artifact).encode() not in raw
    assert b'<script' not in raw
    assert len(calls) == 3


@pytest.mark.parametrize('which', ['brief', 'disposition', 'artifact', 'tariff', 'reviewer'])
def test_exact_sources_required(html_source, which):
    args, roster, artifact, calls = html_source
    target = {'brief': args[1], 'disposition': args[3], 'artifact': artifact,
              'tariff': args[0][-4], 'reviewer': Path(roster['declarations'][0]['path'])}[which]
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.preview(*args, confirmed=True)
    assert len(calls) == 3


def test_output_alias_and_altered_html_refused(html_source, tmp_path):
    args, roster, artifact, calls = html_source
    result = operator.preview(*args, confirmed=True)
    pin = result['html_bytes_sha256']
    for path in (args[1], args[3], args[0][-4], artifact, Path(roster['declarations'][0]['path'])):
        with pytest.raises(ValueError):
            operator.export(*args, path, pin, confirmed=True)
    target = tmp_path / 'pilot.html'
    operator.export(*args, target, pin, confirmed=True)
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        operator.verify(*args, target, pin, confirmed=True)
    assert len(calls) == 3


def test_preview_requires_local_confirmation(html_source):
    args, _, _, calls = html_source
    with pytest.raises(ValueError):
        operator.preview(*args)
    assert len(calls) == 3
