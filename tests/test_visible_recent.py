from gateway.auth import Principal
from gateway.db import GatewayDB
from gateway.visible_recent import visible_recent


def test_visible_recent_reports_scan_limit_without_claiming_absence(tmp_path):
    db = GatewayDB('sqlite:///' + str(tmp_path / 'recent.db'))
    db.init()
    owner = Principal('device', 'device', 'org', 'alice', 'device', frozenset())
    db.insert_events(owner, [{'event_id': str(i), 'observed_at': f'2026-10-08T08:00:0{i}Z',
        'event_type': 'focus_span', 'app': 'Slack'} for i in range(5)])
    result = visible_recent(db, organization_id='org', actor_id='alice', device_id='other',
                            since=None, limit=1, scan_limit=3)
    assert result['rows'] == []
    assert result['coverage']['candidates_scanned'] == 3
    assert result['coverage']['candidate_scan_limit_reached'] is True
    assert result['coverage']['recent_window_is_complete_history'] is False
