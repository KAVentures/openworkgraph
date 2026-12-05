"""Hosted goal probes inspect only projected evidence and expose scan limits."""
from gateway.plugin_redaction import PublicRedactor
from gateway.public_plugin_mcp import _visible_text_contains
from gateway.visible_goal_context import VisibleGoalDB


def test_visible_goal_probe_is_bounded_and_never_queries_raw_text():
    class Source:
        def __init__(self):
            self.rows = [{'event_id': f'event-{i}', 'observed_at': f'2026-01-01T00:00:0{i}Z',
                          'event_type': 'focus_span', 'window_title': 'open invoice' if i == 4 else 'noise'}
                         for i in range(5)]
        def trace_rows(self, **kw):
            assert kw.get('query') is None
            assert kw['organization_id'] == 'org' and kw['actor_id'] == 'alice'
            rows = self.rows
            if kw.get('after_event_id'):
                rows = rows[int(kw['after_event_id'].split('-')[-1]) + 1:]
            return rows[:kw['limit']]
    adapter = VisibleGoalDB(Source(), PublicRedactor(secret='synthetic', principal='alice'), _visible_text_contains)
    adapter.SCAN_LIMIT = 3
    adapter.CHUNK_SIZE = 2
    assert adapter.trace_rows(organization_id='org', actor_id='alice', query='invoice', limit=2) == []
    assert adapter.probe_scan_capped is True
    assert adapter.probe_candidates_scanned == 3


def test_visible_goal_probe_preserves_internal_cursor_id_without_searching_it():
    class Source:
        def trace_rows(self, **kw):
            assert kw.get('query') is None
            return [{'event_id': 'private/path', 'observed_at': '2026-01-01T00:00:00Z',
                     'event_type': 'focus_span', 'window_title': 'open invoice'}]
    adapter = VisibleGoalDB(Source(), PublicRedactor(secret='synthetic', principal='alice'), _visible_text_contains)
    assert adapter.trace_rows(organization_id='org', actor_id='alice', query='private/path', limit=2) == []
    rows = adapter.trace_rows(organization_id='org', actor_id='alice', query='invoice', limit=1)
    assert rows[0]['event_id'] == 'private/path'
