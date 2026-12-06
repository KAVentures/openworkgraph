"""Semantic search retains bounded recall and honest scope metadata."""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException


def test_semantic_activity_honors_today_and_week_for_both_sources(monkeypatch):
    from server import main
    from server.work_profile.accuracy import local_day_since

    calls = []
    monkeypatch.setattr(main, 'semantic_activity',
                        lambda **kw: calls.append(kw) or [])
    monkeypatch.setattr(main, 'redact_for_display', lambda value: value)
    now = datetime.now(timezone.utc)
    for route in (main.get_semantic_activity, main.get_operational_semantic_activity):
        today = route(scope='today')
        assert today['since'] == local_day_since()
        week = route(scope='week')
        assert abs((datetime.fromisoformat(week['since']) - (now - timedelta(days=7))).total_seconds()) < 5
        assert route(scope='all')['since'] is None
        with pytest.raises(HTTPException) as error:
            route(scope='invalid')
        assert error.value.status_code == 422
    assert calls[0]['since'] is not None
    assert calls[3]['operational'] is True


def test_semantic_search_scans_beyond_output_limit_and_reports_sample(monkeypatch):
    from mcp_server import compact
    calls = []
    source = [
        {'app':'Editor', 'label':'Other'},
        {'app':'Browser', 'label':'Invoice review'},
        {'app':'Browser', 'label':'Invoice approval'},
    ]
    def get(path, params):
        calls.append((path, params))
        return {'events':source, 'scope':params['scope'], 'since':'2026-10-10T00:00:00Z'}
    monkeypatch.setattr(compact.core, '_begin', lambda *_: None)
    monkeypatch.setattr(compact.core, '_finish', lambda _name, value: value)
    monkeypatch.setattr(compact.secure_runtime, 'secure_get', get)
    result = compact.search_work(query='invoice', layer='semantic', limit=1, scope='week')
    assert calls[0][1] == {'limit':200, 'scope':'week'}
    assert [row['label'] for row in result['events']] == ['Invoice review']
    assert result['completeness']['semantic_rows_considered'] == 3
    assert result['completeness']['matches_in_sample'] == 2
    assert result['completeness']['more_matches_in_sample'] is True
    assert result['completeness']['complete_for_scope'] is False
    assert result['no_match_is_absence_proof'] is False
    assert result['scope'] == 'week'
