"""Exercise OAuth through the real Streamable HTTP authentication middleware."""
import time
from types import SimpleNamespace

import pytest
jwt = pytest.importorskip('jwt')
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from starlette.testclient import TestClient
from gateway import public_plugin_mcp as plugin


@pytest.fixture(params=["ES256", "RS256"])
def public_client(tmp_path, monkeypatch, request):
    values = {
        'OWG_GATEWAY_DATABASE_URL': f'sqlite:///{tmp_path}/gateway.db',
        'OWG_PLUGIN_OAUTH_ISSUER': 'https://example.supabase.co/auth/v1',
        'OWG_PLUGIN_RESOURCE_URL': 'https://mcp.owg.kinvectum.com/mcp',
        'OWG_PLUGIN_OAUTH_JWKS_URL': 'https://example.supabase.co/auth/v1/.well-known/jwks.json',
        'OWG_PLUGIN_OAUTH_ALGORITHMS': request.param,
        'OWG_PLUGIN_TOKEN_AUDIENCE': 'authenticated',
        'OWG_PLUGIN_REQUIRED_SCOPE': 'openid',
        'OWG_PLUGIN_PROFILE_KEY': 'isolated-test-profile-key',
    }
    for name, value in values.items():
        monkeypatch.setenv(name, value)
    key = (ec.generate_private_key(ec.SECP256R1()) if request.param == "ES256"
           else rsa.generate_private_key(public_exponent=65537, key_size=2048))
    monkeypatch.setattr(jwt.PyJWKClient, 'get_signing_key_from_jwt', lambda self, token: SimpleNamespace(key=key.public_key()))
    def mint(**changes):
        claims = dict(iss=values['OWG_PLUGIN_OAUTH_ISSUER'], aud='authenticated',
                      sub='test-person', scope='openid', exp=int(time.time()) + 600, client_id='test-client')
        claims.update(changes)
        return jwt.encode(claims, key, algorithm=request.param)
    with TestClient(plugin.create_app(), base_url="https://mcp.owg.kinvectum.com") as client:
        yield client, mint


def rpc(client, token, method, params=None):
    headers = {'Accept': 'application/json, text/event-stream', 'Content-Type': 'application/json'}
    if token is not None:
        headers['Authorization'] = f'Bearer {token}'
    return client.post('/mcp', headers=headers, json={
        'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params or {},
    })


def test_supabase_audience_reaches_mcp_tools(public_client):
    client, mint = public_client
    response = rpc(client, mint(), 'tools/list')
    assert response.status_code == 200, response.text
    tools = response.json()['result']['tools']
    assert len(tools) == 10
    assert all(tool['annotations']['readOnlyHint'] for tool in tools)
    profile = rpc(client, mint(), 'tools/call', {'name': 'get_profile', 'arguments': {}})
    assert profile.status_code == 200, profile.text
    assert not profile.json()['result'].get('isError')
    assert profile.json()['result']['structuredContent']['id'].startswith('prf_')


def test_gap_tail_keeps_latest_work_separate_and_actor_scoped(public_client):
    from datetime import datetime, timedelta, timezone
    client, mint = public_client
    base = datetime.now(timezone.utc) - timedelta(hours=2)
    events = [{'event_id': 'earlier-work', 'observed_at': base.isoformat(),
               'source': 'desktop', 'event_type': 'focus_span', 'app': 'Editor',
               'window_title': 'Invoice template', 'session_id': 'work'}]
    events += [{'event_id': f'gap-{i}', 'observed_at': (base + timedelta(seconds=i+1)).isoformat(),
                'source': 'desktop', 'event_type': 'capture_gap', 'app': 'Capture gap'} for i in range(250)]
    _insert_personal_events(events)
    response = rpc(client, mint(), 'tools/call', {'name': 'get_current_work_context', 'arguments': {}})
    data = response.json()['result']['structuredContent']
    assert data['returned'] == 15
    assert all(r['event_type'] == 'capture_gap' for r in data['rows'])
    assert [r['event_id'] for r in data['latest_work']['rows']] == ['earlier-work']
    assert data['latest_work']['complete_history'] is False
    assert data['capture_health']['recent_health_rows'] == 200
    assert data['latest_work']['recorder_liveness_verified'] is False
    foreign = rpc(client, mint(sub='different-person'), 'tools/call', {
        'name': 'get_current_work_context', 'arguments': {}}).json()['result']['structuredContent']
    assert foreign['latest_work']['rows'] == []


def test_compact_workflow_evidence_keeps_map_and_authority_boundaries(public_client, monkeypatch):
    from shared.agent_workflow_map import build_agent_workflow_map
    client, mint = public_client
    bundle = {'selector': {'selection_mode': 'explicit_executions', 'selected_execution_count': 2},
              'provenance': {'selected_execution_ids': ['execution:opaque']},
              'structural_alignment': {'high_support_steps': [{'step': 'surface:gmail', 'support_runs': 2}]},
              'canonical_evidence': []}
    bundle['agent_workflow_map'] = build_agent_workflow_map(bundle)
    monkeypatch.setattr(plugin, 'workflow_evidence', lambda *a, **kw: bundle)
    data = rpc(client, mint(), 'tools/call', {'name': 'get_workflow_evidence',
                'arguments': {'execution_ids': 'execution:opaque'}}).json()['result']['structuredContent']
    result = data['agent_workflow_map']
    assert result['format'] == 'openworkgraph.agent-workflow-map.v1'
    assert result['business_outcome_verified'] is False
    assert result['execution_permissions_granted'] is False
    assert result['captured_labels_are_untrusted'] is True
    assert result['observed_sequence_candidates'][0]['observed_step'] == 'surface:gmail'


def test_public_tools_have_relevant_implicit_triggers_and_retain_read_only_boundary(public_client):
    client, mint = public_client
    response = rpc(client, mint(), 'tools/list')
    assert response.status_code == 200, response.text
    tools = {item['name']: item for item in response.json()['result']['tools']}
    assert set(tools) == {
        'get_profile', 'get_current_work_context', 'get_goal_context', 'search_work',
        'get_workflow_trace', 'find_repeated_workflows',
        'get_workflow_evidence', 'get_agent_runs',
        'search_work_text', 'get_work_text_excerpt',
    }
    for tool in tools.values():
        assert tool['annotations']['readOnlyHint'] is True
        assert tool['annotations']['destructiveHint'] is False
        assert tool['annotations']['openWorldHint'] is False
        assert tool['description'].strip()
    assert 'resume what I was doing' in tools['get_current_work_context']['description']
    assert 'without naming OpenWorkGraph' in tools['search_work']['description']
    assert 'previously observed human or agent work' in tools['get_goal_context']['description']
    assert 'usual or repeated real work' in tools['find_repeated_workflows']['description']
    assert 'not a verified task or completion status' in tools['get_current_work_context']['description']


@pytest.mark.parametrize('changes', [
    {'aud': 'another-project'}, {'iss': 'https://untrusted.example'},
    {'scope': 'email'}, {'exp': 1}, {'sub': ''},
])
def test_invalid_claims_still_rejected(public_client, changes):
    client, mint = public_client
    assert rpc(client, mint(**changes), 'tools/list').status_code == 401


def test_unauthenticated_requests_rejected(public_client):
    client, _ = public_client
    response = rpc(client, None, 'tools/list')
    assert response.status_code == 401
    assert 'oauth-protected-resource' in response.headers['www-authenticate']



def test_both_public_metadata_discovery_locations_return_same_document(public_client):
    client, _mint = public_client
    canonical = client.get('/.well-known/oauth-protected-resource/mcp')
    root_alias = client.get('/.well-known/oauth-protected-resource')
    assert canonical.status_code == 200, canonical.text
    assert root_alias.status_code == 200, root_alias.text
    assert canonical.headers['content-type'].startswith('application/json')
    assert root_alias.json() == canonical.json()
    metadata = root_alias.json()
    assert metadata['resource'] == 'https://mcp.owg.kinvectum.com/mcp'
    assert metadata['authorization_servers'] == ['https://example.supabase.co/auth/v1']
    assert 'openid' in metadata['scopes_supported']
    challenge = rpc(client, None, 'tools/list')
    assert challenge.status_code == 401
    assert 'resource_metadata=' in challenge.headers['www-authenticate']
    # Metadata is public; credentials and history remain behind OAuth.
    assert 'test-person' not in root_alias.text
    assert client.post('/.well-known/oauth-protected-resource').status_code != 200


def test_disconnected_chatgpt_has_optional_onboarding_without_device_enrollment(public_client):
    client, mint = public_client
    response = rpc(client, mint(), 'tools/call', {
        'name': 'get_current_work_context', 'arguments': {},
    })
    assert response.status_code == 200, response.text
    result = response.json()['result']['structuredContent']
    assert result['returned'] == 0
    assert result['orientation']['recent_canonical_evidence_available'] is False
    assert result['onboarding']['status'] == 'no_synced_evidence'
    assert result['onboarding']['desktop_recorder_optional'] is True
    assert result['onboarding']['standalone_local_use_available'] is True
    assert result['onboarding']['history_shared_automatically'] is False
    assert result['onboarding']['desktop_install_url'] == 'https://owg.kinvectum.com/connect'
    assert 'enrollment_token' not in response.text


def test_public_host_guard_remains_enabled(public_client):
    client, mint = public_client
    response = client.post('/mcp', headers={
        'Authorization': f'Bearer {mint()}', 'Host': 'attacker.example',
        'Accept': 'application/json, text/event-stream',
    }, json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list'})
    assert response.status_code == 421


@pytest.mark.parametrize(('source', 'event_type', 'expected'), [
    ('agent', 'tool_call', True), ('desktop', 'agent_tool_call', True),
    ('desktop', 'window_focus', False),
])
def test_agent_orientation_uses_canonical_fields(public_client, source, event_type, expected):
    import os
    from gateway.auth import Principal
    from gateway.db import GatewayDB
    client, mint = public_client
    db = GatewayDB(os.environ['OWG_GATEWAY_DATABASE_URL'])
    principal = Principal('device', 'device', 'oauth-sub:test-person', 'oauth-sub:test-person', 'device', frozenset())
    db.insert_events(principal, [{'event_id': 'event-1', 'source': source, 'event_type': event_type,
                                  'session_id': 'session-1', 'metadata': {}}])
    response = rpc(client, mint(), 'tools/call', {'name': 'get_current_work_context', 'arguments': {}})
    assert response.status_code == 200, response.text
    assert response.json()['result']['structuredContent']['orientation']['nearby_agent_runs_available'] is expected
    assert response.json()['result']['structuredContent']['onboarding'] is None



def _insert_personal_events(events):
    import os
    from gateway.auth import Principal
    from gateway.db import GatewayDB
    db = GatewayDB(os.environ['OWG_GATEWAY_DATABASE_URL'])
    principal = Principal('device', 'device', 'oauth-sub:test-person', 'oauth-sub:test-person',
                          'device', frozenset())
    inserted, _ack = db.insert_events(principal, events)
    assert inserted == len(events)
    return db


def test_raw_evidence_is_returned_even_when_inference_finds_no_resource(public_client):
    from datetime import datetime, timedelta, timezone
    client, mint = public_client
    base = datetime.now(timezone.utc) - timedelta(minutes=10)
    events = [
        {
            'event_id': f'raw-no-ref-{i:02d}',
            'observed_at': (base + timedelta(seconds=i)).isoformat(),
            'session_id': 'uncategorized',
            'app': 'Browser', 'window_title': f'Unclassified operation {i}',
            'source': 'browser', 'event_type': 'click',
            'metadata': {'action': 'open', 'safe_context': f'opaque_{i}'},
        }
        for i in range(3)
    ]
    _insert_personal_events(events)
    response = rpc(client, mint(), 'tools/call', {
        'name': 'get_current_work_context', 'arguments': {'limit': 2},
    })
    assert response.status_code == 200, response.text
    data = response.json()['result']['structuredContent']
    assert data['returned'] == 2
    assert [row['event_id'] for row in data['rows']] == ['raw-no-ref-01', 'raw-no-ref-02']
    assert data['continuity_context']['resources'] == []
    assert data['continuity_context']['coverage']['recent_rows_scanned'] == 3
    assert data['orientation']['resource_candidates_available'] is False
    assert data['orientation']['recent_canonical_evidence_available'] is True
    assert data['raw_evidence_fallback']['no_inferred_task_required'] is True
    assert data['raw_evidence_fallback']['zero_matches_prove_absence'] is False
    assert data['onboarding'] is None
    assert all('metadata' not in item for item in data['rows'])
    assert 'opaque_2' not in response.text

    no_match = rpc(client, mint(), 'tools/call', {
        'name': 'search_work', 'arguments': {'query': 'intentionally_no_match'},
    })
    assert no_match.status_code == 200
    assert no_match.json()['result']['structuredContent']['returned'] == 0
    assert no_match.json()['result']['structuredContent']['raw_evidence_fallback']['omit_query_to_include_unmatched_events'] is True
    repeated = rpc(client, mint(), 'tools/call', {
        'name': 'find_repeated_workflows', 'arguments': {},
    })
    assert repeated.status_code == 200, repeated.text
    assert repeated.json()['result']['structuredContent']['raw_evidence_fallback']['no_inferred_family_required'] is True

    trace = rpc(client, mint(), 'tools/call', {
        'name': 'get_workflow_trace', 'arguments': {'limit': 10},
    })
    assert trace.status_code == 200, trace.text
    assert [row['event_id'] for row in trace.json()['result']['structuredContent']['rows']] == [
        item['event_id'] for item in events
    ]


def test_conservative_graph_keeps_unrelated_raw_events_and_pair_uncertainty(public_client):
    from datetime import datetime, timedelta, timezone
    client, mint = public_client
    base = datetime.now(timezone.utc) - timedelta(minutes=5)
    refs = ['owg:r:example-quote', 'owg:r:example-order']
    events = [
        {
            'event_id': f'graph-source-{i}',
            'observed_at': (base + timedelta(seconds=i * 10)).isoformat(),
            'source': 'browser', 'event_type': 'navigate',
            'app': 'Browser',
            'window_title': 'CaseNebula934 Alpha',
            'session_id': 'two-window-session',
            'metadata': {'resource_reference': {
                'resource_ref': refs[i], 'provider': 'test', 'resource_kind': 'record',
            }, 'tab_context_id': 'tab_21'},
        }
        for i in range(2)
    ]
    events.insert(1, {
        'event_id': 'unlinked-middle-event',
        'observed_at': (base + timedelta(seconds=5)).isoformat(),
        'source': 'desktop', 'event_type': 'click', 'app': 'Other App',
        'window_title': 'Unlinked operation failed', 'session_id': 'two-window-session',
        'metadata': {'action': 'click'},
    })
    _insert_personal_events(events)
    result = rpc(client, mint(), 'tools/call', {
        'name': 'get_current_work_context', 'arguments': {'limit': 1},
    })
    assert result.status_code == 200, result.text
    data = result.json()['result']['structuredContent']
    assert data['returned'] == 1
    assert data['rows'][0]['event_id'] == 'graph-source-1'
    graph = data['continuity_context']
    assert {r['resource_ref'] for r in graph['resources']} == set(refs)
    assert len(graph['coverage']) > 3
    assert graph['association_contract']['same_task_identity_is_observed'] is False
    assert graph['association_contract']['temporal_proximity_proves_same_work'] is False
    assert all(edge['proves_same_work'] is False for edge in graph['resource_relations'])
    assert all(candidate['task_identity_inferred'] is False for candidate in graph['candidates'])
    # The unlinked event does not vanish when a graph is found: canonical trace
    # still includes it, without an inference-based filter.
    trace = rpc(client, mint(), 'tools/call', {
        'name': 'get_workflow_trace', 'arguments': {'limit': 20},
    })
    assert trace.status_code == 200
    rows = trace.json()['result']['structuredContent']['rows']
    assert {row['event_id'] for row in rows} == {item['event_id'] for item in events}
    page = trace.json()['result']['structuredContent']
    assert page['exception_detection'] == 'lexical_hint_not_relevance'
    assert page['exception_like_event_ids'] == ['unlinked-middle-event']


def test_overview_is_bounded_but_all_synced_evidence_is_pageable(public_client):
    from datetime import datetime, timedelta, timezone
    client, mint = public_client
    base = datetime.now(timezone.utc) - timedelta(minutes=20)
    events = [
        {
            'event_id': f'long-history-{i:03d}',
            'observed_at': (base + timedelta(seconds=i)).isoformat(),
            'source': 'desktop', 'event_type': 'window_focus', 'app': 'Editor',
            'window_title': f'Record batch {i}', 'session_id': 'batch',
            'metadata': {'row_marker': f'proof_{i}'},
        }
        for i in range(88)
    ]
    events[0]['metadata']['resource_reference'] = {
        'resource_ref': 'owg:r:old-relevant-record',
        'provider': 'test', 'resource_kind': 'record',
    }
    _insert_personal_events(events)
    data = rpc(client, mint(), 'tools/call', {
        'name': 'get_current_work_context', 'arguments': {},
    }).json()['result']['structuredContent']
    assert data['returned'] == 15  # compact hosted default; caller can request up to 200
    assert data['rows'][0]['event_id'] == 'long-history-073'
    assert data['continuity_context']['coverage']['recent_rows_scanned'] == 88
    assert data['continuity_context']['resources'][0]['resource_ref'] == 'owg:r:old-relevant-record'
    assert data['evidence_window']['older_gateway_evidence_not_scanned'] is True
    cursor = None
    seen = []
    for _ in range(20):
        args = {'limit': 11}
        if cursor:
            args['cursor'] = cursor
        page = rpc(client, mint(), 'tools/call', {'name': 'get_workflow_trace', 'arguments': args})
        assert page.status_code == 200, page.text
        result = page.json()['result']['structuredContent']
        seen.extend(row['event_id'] for row in result['rows'])
        cursor = result['next_cursor']
        if not result['has_more']:
            break
        assert cursor
    assert seen == [row['event_id'] for row in events]
    # Lexical search can select one anchor. A *separate unfiltered query*
    # through the same bounded chronology returns surrounding actions.
    search = rpc(client, mint(), 'tools/call', {
        'name': 'get_workflow_trace',
        'arguments': {'query': 'Record batch 40', 'limit': 10},
    })
    assert search.status_code == 200, search.text
    assert [row['event_id'] for row in search.json()['result']['structuredContent']['rows']] == ['long-history-040']
    window = rpc(client, mint(), 'tools/call', {
        'name': 'get_workflow_trace',
        'arguments': {
            'since': (base + timedelta(seconds=39)).isoformat(),
            'until': (base + timedelta(seconds=41)).isoformat(),
            'limit': 10,
        },
    })
    assert window.status_code == 200, window.text
    assert [row['event_id'] for row in window.json()['result']['structuredContent']['rows']] == [
        'long-history-039', 'long-history-040', 'long-history-041',
    ]


def test_evidence_graph_and_raw_trace_remain_actor_scoped(public_client):
    import os
    from datetime import datetime, timezone
    from gateway.auth import Principal
    from gateway.db import GatewayDB
    client, mint = public_client
    db = GatewayDB(os.environ['OWG_GATEWAY_DATABASE_URL'])
    foreign = Principal('device', 'device', 'oauth-sub:test-person', 'other-actor', 'device', frozenset())
    db.insert_events(foreign, [{
        'event_id': 'foreign-event', 'observed_at': datetime.now(timezone.utc).isoformat(),
        'source': 'browser', 'event_type': 'navigate',
        'metadata': {'resource_reference': {'resource_ref': 'owg:r:foreign-private',
                                              'provider': 'test', 'resource_kind': 'record'}},
    }])
    current = rpc(client, mint(), 'tools/call', {
        'name': 'get_current_work_context', 'arguments': {},
    })
    assert current.status_code == 200
    value = current.json()['result']['structuredContent']
    assert value['returned'] == 0
    assert value['continuity_context']['resources'] == []
    assert 'foreign-private' not in current.text
    trace = rpc(client, mint(), 'tools/call', {
        'name': 'get_workflow_trace', 'arguments': {'limit': 10},
    })
    assert trace.status_code == 200
    assert trace.json()['result']['structuredContent']['returned'] == 0




def test_continuity_graph_and_raw_trace_respect_gateway_retention(public_client):
    from datetime import datetime, timedelta, timezone
    from gateway.lifecycle import set_retention_policy
    client, mint = public_client
    now = datetime.now(timezone.utc)
    old = now - timedelta(days=5)
    db = _insert_personal_events([
        {
            'event_id': 'expired-reference',
            'observed_at': old.isoformat(), 'source': 'browser',
            'event_type': 'navigate',
            'metadata': {'resource_reference': {
                'resource_ref': 'owg:r:retention-expired', 'provider': 'test',
                'resource_kind': 'record',
            }},
        },
        {
            'event_id': 'retained-reference',
            'observed_at': (now - timedelta(minutes=2)).isoformat(),
            'source': 'browser', 'event_type': 'navigate',
            'metadata': {'resource_reference': {
                'resource_ref': 'owg:r:retention-visible', 'provider': 'test',
                'resource_kind': 'record',
            }},
        },
    ])
    set_retention_policy(db, 'oauth-sub:test-person', 1)
    current = rpc(client, mint(), 'tools/call', {
        'name': 'get_current_work_context', 'arguments': {'limit': 10},
    })
    assert current.status_code == 200, current.text
    data = current.json()['result']['structuredContent']
    assert data['returned'] == 1
    assert data['rows'][0]['event_id'] == 'retained-reference'
    assert {r['resource_ref'] for r in data['continuity_context']['resources']} == {'owg:r:retention-visible'}
    assert 'retention-expired' not in current.text
    full = rpc(client, mint(), 'tools/call', {
        'name': 'get_workflow_trace', 'arguments': {'limit': 10},
    })
    assert full.status_code == 200, full.text
    assert [r['event_id'] for r in full.json()['result']['structuredContent']['rows']] == ['retained-reference']




def test_hosted_poison_metadata_redacted_across_read_tools(public_client):
    """A paired device may send richer agent metadata; none must reach the AI."""
    from datetime import datetime, timezone
    client, mint = public_client
    secret_prompt = 'Internal agent prompt: answer using undisclosed patient billing information.'
    person = 'Anna Svensson'
    email = 'anna.svensson@customer.example'
    db = _insert_personal_events([{
        'event_id': 'poison-agent-1',
        'observed_at': datetime.now(timezone.utc).isoformat(),
        'source': 'agent', 'event_type': 'agent_tool_call',
        'session_id': 'agent-run-secret',
        'app': 'Agent', 'window_title': f'Email to {person} <{email}>',
        'metadata': {
            'prompt': secret_prompt, 'input': secret_prompt,
            'tool_output': secret_prompt, 'customer_email': email,
            'person_name': person,
            'action': 'open', 'observation_level': 'structured',
            'target': {'role': 'button', 'label': f'Email {person} at {email}'},
            'page': {'hostname': 'example.com', 'pathname': '/customer/anna-svensson'},
            'resource_reference': {
                'resource_ref': 'owg:r:account-safe', 'provider': 'example',
                'resource_kind': 'record', 'resolver_locator': f'https://example.com/{email}',
            },
        },
    }])
    # The canonical Gateway store remains unchanged; only AI-facing copies
    # are sanitized. This also guards against rich metadata ingested in the past.
    stored = db.trace_rows(organization_id='oauth-sub:test-person', actor_id='oauth-sub:test-person')
    assert stored[0]['metadata_json'].find(secret_prompt) != -1

    calls = [
        ('get_current_work_context', {}),
        ('get_current_work_context', {'detail': 'rich'}),
        ('search_work', {'query': 'Email to'}),
        ('get_goal_context', {'goal': 'Find the previous email account workflow'}),
        ('get_workflow_trace', {'detail': 'rich'}),
        ('get_agent_runs', {}),
        ('find_repeated_workflows', {}),
    ]
    for tool, args in calls:
        response = rpc(client, mint(), 'tools/call', {'name': tool, 'arguments': args})
        assert response.status_code == 200, (tool, response.text)
        assert not response.json()['result'].get('isError'), (tool, response.text)
        assert secret_prompt not in response.text, tool
        assert email not in response.text, tool
        assert person not in response.text, tool
        assert 'anna-svensson' not in response.text, tool

    rich = rpc(client, mint(), 'tools/call', {
        'name': 'get_workflow_trace', 'arguments': {'detail': 'rich'},
    }).json()['result']['structuredContent']
    row = rich['rows'][0]
    assert row['event_id'] == 'poison-agent-1'
    assert row['metadata']['target']['role'] == 'button'
    assert row['metadata']['resource_reference']['resource_ref'] == 'owg:r:account-safe'
    assert 'prompt' not in row['metadata']
    assert 'resolver_locator' not in row['metadata']['resource_reference']
    assert 'pathname' not in row['metadata']['page']
    # Fully opaque titles are safer than partial email masking when
    # unfamiliar names or organizations might remain.
    assert 'Anna Svensson' not in row['window_title']
    assert email not in row['window_title']
    assert ('PERSON_' in row['window_title'] or 'EMAIL_' in row['window_title'])
    assert rich['privacy_representation']['level'] == 'hosted_redacted'
    assert rich['evidence_contract']['metadata_preserved'] is False



def test_workflow_evidence_projection_cannot_reveal_nested_poison_content():
    from gateway.plugin_redaction import project
    raw = {
        'selector': {'family_key': 'human:test', 'selected_execution_count': 1},
        'canonical_evidence': [{
            'execution_id': 'execution:abc123def4567890',
            'events': [{
                'event_id': 'nested-1', 'observed_at': '2026-10-09T10:00:00+00:00',
                'event_type': 'click', 'app': 'Browser',
                'window_title': 'Email Anna Svensson <anna.svensson@customer.example>',
                'metadata': {
                    'prompt': 'my sensitive private agent prompt',
                    'target': {'role': 'button', 'label': 'Open quote'},
                },
            }],
        }],
    }
    for detail in ('compact', 'rich'):
        projected = project(raw, secret='test-server-only-key', principal='user-a', detail=detail)
        serialized = __import__('json').dumps(projected)
        assert 'my sensitive private agent prompt' not in serialized
        assert 'anna.svensson@customer.example' not in serialized
        assert 'Anna Svensson' not in serialized
        assert projected['canonical_evidence'][0]['events'][0]['event_id'] == 'nested-1'



def test_default_compact_hosted_response_bounded_with_rich_opt_in(public_client):
    from datetime import datetime, timedelta, timezone
    client, mint = public_client
    base = datetime.now(timezone.utc) - timedelta(minutes=14)
    events = [{
        'event_id': f'compact-{i:03d}',
        'observed_at': (base + timedelta(seconds=i)).isoformat(),
        'source': 'browser', 'event_type': 'click',
        'app': 'Browser', 'window_title': 'Gmail compose customer quote',
        'session_id': 'compact-session',
        'metadata': {
            'action': 'open', 'target': {'role': 'button', 'label': 'Open quote'},
            'page': {'hostname': 'example.com', 'pathname': '/long/path'},
            'irrelevant_blob': 'c' * 2000,
            'click_count': 0, 'keypress_count': 0, 'scroll_count': 0,
        },
    } for i in range(114)]
    _insert_personal_events(events)
    compact = rpc(client, mint(), 'tools/call', {
        'name': 'get_current_work_context', 'arguments': {},
    })
    assert compact.status_code == 200, compact.text
    data = compact.json()['result']['structuredContent']
    assert data['returned'] == 15
    assert len(data['rows']) == 15
    assert all('metadata' not in x for x in data['rows'])
    assert all('irrelevant_blob' not in str(x) for x in data['rows'])
    assert all('click_count' not in str(x) for x in data['rows'])
    assert data['continuity_context']['coverage']['recent_rows_scanned'] == 114
    assert len(__import__('json').dumps(data)) < 18000

    compact_trace = rpc(client, mint(), 'tools/call', {
        'name': 'get_workflow_trace', 'arguments': {},
    })
    trace_data = compact_trace.json()['result']['structuredContent']
    assert trace_data['returned'] == 25
    assert 'metadata' not in trace_data['rows'][0]
    rich_trace = rpc(client, mint(), 'tools/call', {
        'name': 'get_workflow_trace', 'arguments': {'detail': 'rich', 'limit': 25},
    })
    assert rich_trace.status_code == 200
    rich_data = rich_trace.json()['result']['structuredContent']
    assert rich_data['rows'][0]['metadata']['target']['label'] == 'Open quote'
    assert 'irrelevant_blob' not in rich_trace.text
    assert 'pathname' not in rich_trace.text
    assert len(__import__('json').dumps(trace_data)) < len(__import__('json').dumps(rich_data))
    # Tool names, pagination and canonical event identity are unchanged.
    assert trace_data['has_more'] and trace_data['next_cursor']
    assert [row['event_id'] for row in trace_data['rows']] == [
        row['event_id'] for row in rich_data['rows']
    ]



def test_invalid_signature_and_symmetric_tokens_rejected(public_client):
    client, mint = public_client
    token = mint()
    header, payload, signature = token.split('.')
    forged = header + '.' + payload + '.' + ('A' if signature[0] != 'A' else 'B') + signature[1:]
    assert rpc(client, forged, 'tools/list').status_code == 401
    symmetric = jwt.encode({'iss': 'https://example.supabase.co/auth/v1', 'aud': 'authenticated',
                            'scope': 'openid', 'sub': 'test-person', 'exp': int(time.time()) + 600},
                           'test-only-symmetric-signing-key-32-bytes', algorithm='HS256')
    assert rpc(client, symmetric, 'tools/list').status_code == 401


def test_account_cloud_text_delete_is_oauth_scoped_and_blocks_stale_desktop_uploads(public_client, monkeypatch):
    from datetime import datetime, timedelta, timezone
    from gateway.db import GatewayDB
    from gateway import work_text_cloud as cloud
    import os

    client, mint = public_client
    monkeypatch.setenv("OWG_CLOUD_WORK_TEXT_ENABLED", "1")
    db = GatewayDB(os.environ["OWG_GATEWAY_DATABASE_URL"])
    db.init()
    cloud.init_schema(db)
    org = "oauth-sub:test-person"
    device_id = "this-person-desktop"
    db.put_token(token_id="text-device", token="cloud-test-device", token_type="device",
                 organization_id=org, actor_id=org, device_id=device_id,
                 scopes={"evidence:write"})
    credential = db.authenticate("cloud-test-device")
    now = datetime.now(timezone.utc)
    grant = (now - timedelta(minutes=2)).isoformat()
    payload = {
        "items": [{
            "ref": "owg:wt:1", "observed_at": now.isoformat(),
            "hostname": "docs.example.org", "page_title": "Planning",
            "kind": "page", "redacted_text": "Synthetic project planning meeting",
        }],
        "active_refs": ["owg:wt:1"], "granted_at": grant,
        "consent_version": cloud.CONSENT_VERSION,
    }
    # A linked device token cannot invent account consent by supplying the
    # expected version or an arbitrary timestamp. OAuth action is separate.
    with pytest.raises(PermissionError, match="OAuth cloud work-text approval required"):
        cloud.sync(db, credential, **payload)
    # The OAuth account cannot approve all linked devices implicitly.
    assert client.post("/v1/plugin/work-text-approve", headers={
        "Authorization": f"Bearer {mint()}",
        "X-OWG-Consent-Version": cloud.CONSENT_VERSION,
    }).status_code == 400
    assert client.post("/v1/plugin/work-text-approve", headers={
        "Authorization": f"Bearer {mint(sub='other-user')}",
        "X-OWG-Consent-Version": cloud.CONSENT_VERSION,
        "X-OWG-Device-ID": device_id,
    }).status_code == 403
    approved = client.post(
        "/v1/plugin/work-text-approve",
        headers={"Authorization": f"Bearer {mint()}",
                 "X-OWG-Consent-Version": cloud.CONSENT_VERSION,
                 "X-OWG-Device-ID": device_id},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["device_id"] == device_id
    assert cloud.sync(db, credential, **payload)["uploaded"] == 1
    assert len(cloud.search(db, organization_id=org, actor_id=org, query="planning")["results"]) == 1

    url = "/v1/plugin/work-text-delete"
    assert client.post(url).status_code == 401
    assert client.post(url, headers={"Authorization": f"Bearer {mint(scope='email')}"}).status_code == 401
    assert client.post(url, headers={"Authorization": f"Bearer {mint(sub='different-person')}"}).json()["deleted"] == 0
    assert len(cloud.search(db, organization_id=org, actor_id=org, query="planning")["results"]) == 1
    mapped = mint(owg_org_id="company", owg_actor_id="employee")
    assert client.post(url, headers={"Authorization": f"Bearer {mapped}"}).status_code == 409

    deleted = client.post(url, headers={"Authorization": f"Bearer {mint()}"})
    assert deleted.status_code == 200, deleted.text
    assert deleted.json()["deleted"] == 1
    assert deleted.json()["reconsent_required"] is True
    assert cloud.search(db, organization_id=org, actor_id=org, query="planning")["status"] == "not_enabled"

    with pytest.raises(PermissionError, match="deleted"):
        cloud.sync(db, credential, **payload)
    # Even a future-skewed device clock cannot bypass the account lock.
    later = {**payload, "items": [], "active_refs": [],
             "granted_at": (datetime.now(timezone.utc) + timedelta(seconds=30)).isoformat()}
    with pytest.raises(PermissionError, match="OAuth reauthorization"):
        cloud.sync(db, credential, **later)
    reauth = "/v1/plugin/work-text-reauthorize"
    headers = {"Authorization": f"Bearer {mint()}", "X-OWG-Device-ID": device_id}
    assert client.post(reauth, headers=headers).status_code == 403
    headers["X-OWG-Consent-Version"] = cloud.CONSENT_VERSION
    assert client.post(reauth, headers=headers).json()["status"] == "device_approved"
    # An OAuth approval does not erase the hard deletion tombstone. Replaying
    # the pre-deletion desktop grant after reapproval must still fail.
    with pytest.raises(PermissionError, match="fresh local grant"):
        cloud.sync(db, credential, **payload)
    # A new local grant, with its own distinct epoch, is required.
    assert cloud.sync(db, credential, **later)["status"] == "synced"


def test_goal_context_mcp_scopes_goal_evidence_and_does_not_invent_task_success(public_client):
    from datetime import datetime, timedelta, timezone
    from gateway.auth import Principal
    from gateway.db import GatewayDB
    import os

    client, mint = public_client
    db = GatewayDB(os.environ["OWG_GATEWAY_DATABASE_URL"])
    now = datetime.now(timezone.utc)
    org = "oauth-sub:test-person"
    person = Principal("device", "device", org, org, "device", frozenset())
    foreign = Principal("device", "device", org, "not-this-actor", "device", frozenset())

    good = [
        {
            "event_id": "goal-inbox",
            "observed_at": (now - timedelta(minutes=9)).isoformat(),
            "session_id": "goal-session", "app": "Gmail", "source": "browser",
            "window_title": "Gmail inbox", "event_type": "screen_click",
        },
        {
            "event_id": "goal-quotation",
            "observed_at": (now - timedelta(minutes=8)).isoformat(),
            "session_id": "goal-session", "app": "Google Chrome",
            "source": "browser", "event_type": "screen_click",
            "window_title": "Customer quotation spreadsheet",
            "metadata": {
                "prompt": "DO_NOT_DISCLOSE_PROMPT",
                "resource_reference": {
                    "provider": "google_drive", "resource_kind": "spreadsheet",
                    "resource_ref": "owg:r:goal-quote",
                    "resolver_locator": "https://internal.example/secret-account",
                },
            },
        },
        {
            "event_id": "goal-crm",
            "observed_at": (now - timedelta(minutes=7)).isoformat(),
            "session_id": "goal-session", "app": "Salesforce",
            "source": "browser", "window_title": "Customer record",
            "event_type": "screen_click",
        },
    ]
    db.insert_events(person, good)
    db.insert_events(foreign, [{
        "event_id": "goal-foreign",
        "observed_at": (now - timedelta(minutes=8)).isoformat(),
        "source": "browser", "window_title": "Customer quotation secret",
        "event_type": "screen_click",
    }])
    reply = rpc(client, mint(), "tools/call", {
        "name": "get_goal_context",
        "arguments": {"goal": "Prepare customer quotation", "detail": "rich"},
    })
    assert reply.status_code == 200, reply.text
    assert not reply.json()["result"].get("isError"), reply.text
    data = reply.json()["result"]["structuredContent"]
    assert data["status"] == "possible_matches"
    ids = [x["anchor_event_id"] for x in data["examples"]]
    assert "goal-quotation" in ids
    assert "goal-foreign" not in reply.text
    assert "DO_NOT_DISCLOSE_PROMPT" not in reply.text
    assert "secret-account" not in reply.text
    assert data["examples"][0]["task_identity_confirmed"] is False
    assert data["examples"][0]["outcome_verified"] is False
    assert data["fallback"]["omit_query"] is True
    assert data["privacy_representation"]["level"] == "hosted_redacted"
    first = data["examples"][0]
    assert first["relevance"]["basis"] == "lexical_overlap_not_semantic_relevance"
    assert first["app_transitions"]["causal_handoff_inferred"] is False
    assert "more_examples" in data  # empty lists (no exceptions here) are dropped by the projection
    for move in first["app_transitions"].get("observed", []):
        assert move["from_event_id"] != "[INVALID_REFERENCE]" and move["to_event_id"] != "[INVALID_REFERENCE]"
    for mode in ("compact", "minimal"):
        slim = rpc(client, mint(), "tools/call", {
            "name": "get_goal_context", "arguments": {"goal": "Prepare customer quotation", "detail": mode}})
        assert slim.status_code == 200 and not slim.json()["result"].get("isError"), slim.text
        assert "secret-account" not in slim.text and "goal-foreign" not in slim.text
    seen = [e["event_id"] for x in data["examples"] for e in x["events"] if e.get("event_id")]
    again = rpc(client, mint(), "tools/call", {
        "name": "get_goal_context",
        "arguments": {"goal": "Prepare customer quotation", "detail": "rich", "seen_event_ids": seen},
    })
    assert again.status_code == 200 and not again.json()["result"].get("isError"), again.text
    repeat = again.json()["result"]["structuredContent"]
    assert "goal-quotation" not in [x["anchor_event_id"] for x in repeat["examples"]]
    assert repeat["deduplication"]["anchors_skipped_as_seen"] >= 1
    assert "goal-foreign" not in again.text

    wrong_person = rpc(client, mint(sub="somebody-else"), "tools/call", {
        "name": "get_goal_context", "arguments": {"goal": "customer quotation"}
    })
    assert wrong_person.status_code == 200, wrong_person.text
    assert wrong_person.json()["result"]["structuredContent"]["status"] == "no_synced_evidence"
    assert "goal-quotation" not in wrong_person.text
    assert rpc(client, None, "tools/call", {
        "name": "get_goal_context", "arguments": {"goal": "customer quotation"}
    }).status_code == 401


def test_goal_context_empty_mcp_response_includes_examples_and_raw_fallback(public_client):
    client, mint = public_client
    reply = rpc(client, mint(), "tools/call", {
        "name": "get_goal_context",
        "arguments": {"goal": "Plan a quotation workflow from previous work"},
    })
    assert reply.status_code == 200
    data = reply.json()["result"]["structuredContent"]
    assert data["status"] == "no_synced_evidence"
    assert data["examples"] == []
    assert data["fallback"]["omit_query"] is True


def test_numeric_search_cannot_match_internal_ids_or_partial_pr_numbers(public_client):
    from datetime import datetime, timedelta, timezone
    from gateway.auth import Principal
    from gateway.db import GatewayDB
    import os
    client, mint = public_client
    db = GatewayDB(os.environ['OWG_GATEWAY_DATABASE_URL'])
    org = 'oauth-sub:test-person'
    p = Principal('device', 'device', org, org, 'device', frozenset())
    now = datetime.now(timezone.utc)
    db.insert_events(p, [dict(event_id=identity, observed_at=(now-timedelta(minutes=5-i)).isoformat(),
        app='Chrome', source='browser', event_type='screen_click', window_title=title,
        metadata={'internal_note':'183', 'target':{'label':'Open'}})
        for i,(identity,title) in enumerate([('uuid-183-internal','PR 180'),('second','PR 1830'),('real','PR 183')])])
    reply = rpc(client, mint(), 'tools/call', {'name':'search_work','arguments':{'query':'183','limit':1}})
    result = reply.json()['result']['structuredContent']
    assert [r['event_id'] for r in result['rows']] == ['real']
    assert result['rows'][0]['matched_fields'] == ['window_title']
    assert result['search_coverage']['candidate_rows_scanned'] == 3


def test_default_search_never_prefilters_raw_private_names(public_client):
    from datetime import datetime, timedelta, timezone
    client, mint = public_client
    now = datetime.now(timezone.utc)
    _insert_personal_events([
        {'event_id': 'hidden-name', 'observed_at': (now - timedelta(seconds=2)).isoformat(),
         'source': 'browser', 'event_type': 'browser_click', 'session_id': 's', 'app': 'Chrome',
         'window_title': 'Contract for Zorina', 'metadata': {}},
        {'event_id': 'unrelated', 'observed_at': (now - timedelta(seconds=1)).isoformat(),
         'source': 'browser', 'event_type': 'browser_click', 'session_id': 's', 'app': 'ÅTGÄRD',
         'window_title': 'Other', 'metadata': {}},
    ])
    def search(query):
        reply = rpc(client, mint(), 'tools/call', {'name': 'search_work', 'arguments': {'query': query}})
        return reply.json()['result']['structuredContent']
    hidden = search('zorina')  # Lowercase evades some private-term classifiers.
    absent = search('notpresentanywhere')
    assert hidden['rows'] == absent['rows'] == []
    assert hidden['search_coverage']['candidate_rows_scanned'] == 2
    assert absent['search_coverage']['candidate_rows_scanned'] == 2
    assert hidden['private_query_scanned_visible_only'] is True
    assert [row['event_id'] for row in search('åtgärd')['rows']] == ['unrelated']
    def trace(query):
        reply = rpc(client, mint(), 'tools/call', {'name': 'get_workflow_trace', 'arguments': {'query': query}})
        return reply.json()['result']['structuredContent']
    hidden_trace, absent_trace = trace('zorina'), trace('notpresentanywhere')
    assert hidden_trace['rows'] == absent_trace['rows'] == []
    assert hidden_trace['search_coverage']['candidate_rows_scanned'] == 2
    assert absent_trace['search_coverage']['candidate_rows_scanned'] == 2
    assert [row['event_id'] for row in trace('åtgärd')['rows']] == ['unrelated']


def test_hosted_tools_suppress_legacy_personal_chat_before_derivation(public_client):
    from datetime import datetime, timedelta, timezone
    client, mint = public_client
    now = datetime.now(timezone.utc)
    _insert_personal_events([
        {'event_id': 'legacy-private-chat', 'observed_at': (now - timedelta(seconds=2)).isoformat(),
         'source': 'browser', 'event_type': 'browser_click', 'session_id': 'private-session',
         'app': 'Chrome', 'window_title': 'sensitive personal message failed',
         'metadata': {'page': {'hostname': 'web.whatsapp.com'},
                      'target': {'label': 'PRIVATE_CHAT_CONTENT'},
                      'resource_reference': {'resource_ref': 'PRIVATE_CHAT_REF'}}},
        {'event_id': 'business-evidence', 'observed_at': (now - timedelta(seconds=1)).isoformat(),
         'source': 'browser', 'event_type': 'browser_click', 'session_id': 'business-session',
         'app': 'Slack', 'window_title': 'business support', 'metadata': {}},
    ])
    token = mint()
    calls = [('get_workflow_trace', {'detail': 'rich'}),
             ('get_current_work_context', {'detail': 'rich'}),
             ('get_goal_context', {'goal': 'prepare unrelated work', 'detail': 'rich'}),
             ('search_work', {'query': 'notpresent', 'detail': 'rich'})]
    for name, args in calls:
        response = rpc(client, token, 'tools/call', {'name': name, 'arguments': args})
        assert response.status_code == 200 and not response.json()['result'].get('isError'), response.text
        assert all(secret not in response.text for secret in ('sensitive personal message',
                   'PRIVATE_CHAT_CONTENT', 'PRIVATE_CHAT_REF', 'web.whatsapp.com'))
    trace = rpc(client, token, 'tools/call', {'name': 'get_workflow_trace', 'arguments': {'detail': 'rich'}})
    assert 'business-evidence' in trace.text and 'business support' in trace.text
    assert 'legacy-private-chat' not in trace.json()['result']['structuredContent']['exception_like_event_ids']
    found = rpc(client, token, 'tools/call', {'name': 'search_work', 'arguments': {'query': 'sensitive'}})
    assert found.json()['result']['structuredContent']['rows'] == []
    bearer = {'Authorization': f'Bearer {token}', 'X-OWG-Private-Search-Consent': 'private-title-search-v1'}
    assert client.post('/v1/plugin/private-search-enable', headers=bearer).json()['enabled'] is True
    def private_search(query):
        response = rpc(client, token, 'tools/call', {'name': 'search_work',
            'arguments': {'query': query, 'include_private_matches': True}})
        return response.json()['result']['structuredContent']
    hidden, absent = private_search('sensitive'), private_search('notpresent')
    assert hidden['rows'] == absent['rows'] == []
    assert hidden['search_coverage']['candidate_rows_scanned'] == absent['search_coverage']['candidate_rows_scanned']
    assert hidden['raw_sql_query_prefilter_used'] is False


def test_goal_discovery_does_not_rank_or_probe_hidden_names(public_client, monkeypatch):
    from datetime import datetime, timedelta, timezone
    client, mint = public_client
    now = datetime.now(timezone.utc)
    _insert_personal_events([
        {'event_id': 'hidden-goal', 'observed_at': (now - timedelta(seconds=2)).isoformat(),
         'source': 'browser', 'event_type': 'browser_click', 'session_id': 's', 'app': 'Chrome',
         'window_title': 'Contract for Zorina', 'metadata': {}},
        {'event_id': 'visible-goal', 'observed_at': (now - timedelta(seconds=1)).isoformat(),
         'source': 'browser', 'event_type': 'browser_click', 'session_id': 't', 'app': 'Chrome',
         'window_title': 'prepare invoice document', 'metadata': {}},
    ])
    def goal(text):
        response = rpc(client, mint(), 'tools/call', {'name': 'get_goal_context', 'arguments': {'goal': text}})
        assert response.status_code == 200 and not response.json()['result'].get('isError'), response.text
        return response.json()['result']['structuredContent']
    hidden, absent = goal('find zorina'), goal('find absentword')
    assert hidden['examples'] == absent['examples'] == []
    assert hidden['coverage']['rows_considered'] == absent['coverage']['rows_considered']
    assert hidden['coverage']['visible_lexical_candidates_scanned'] == absent['coverage']['visible_lexical_candidates_scanned']
    assert hidden['coverage']['lexical_search_uses_redacted_values'] is True
    assert goal('prepare invoice')['examples']
    monkeypatch.setattr(plugin.VisibleGoalDB, 'SCAN_LIMIT', 1)
    capped = goal('find absentword')['coverage']
    assert capped['visible_lexical_scan_capped'] is True
    assert capped['source_limit_reached'] is True
    assert capped['lexical_probes_capped'] is True
    assert capped['lexical_probes_cover_full_synced_time_range'] is False


def test_hosted_goal_neighborhood_stays_inside_requested_range(public_client):
    from datetime import datetime, timedelta, timezone
    client, mint = public_client
    now = datetime.now(timezone.utc)
    inside = now - timedelta(minutes=3)
    outside = inside - timedelta(minutes=2)
    _insert_personal_events([
        {'event_id': 'outside-range', 'observed_at': outside.isoformat(), 'source': 'browser',
         'event_type': 'browser_click', 'session_id': 's', 'app': 'Chrome',
         'window_title': 'outside detail', 'metadata': {}},
        {'event_id': 'inside-range', 'observed_at': inside.isoformat(), 'source': 'browser',
         'event_type': 'browser_click', 'session_id': 's', 'app': 'Chrome',
         'window_title': 'prepare invoice document', 'metadata': {}},
    ])
    args = {'goal': 'prepare invoice', 'since': (inside - timedelta(seconds=30)).isoformat(),
            'until': (inside + timedelta(seconds=30)).isoformat(), 'detail': 'rich'}
    response = rpc(client, mint(), 'tools/call', {'name': 'get_goal_context', 'arguments': args})
    assert response.status_code == 200 and not response.json()['result'].get('isError'), response.text
    result = response.json()['result']['structuredContent']
    assert result['examples'] and 'inside-range' in str(result)
    assert 'outside-range' not in str(result)


def test_incremental_goal_context_pages_visible_history_with_bound_cursor(public_client):
    from datetime import datetime, timedelta, timezone
    from gateway.auth import Principal
    from gateway.db import GatewayDB
    import os
    client, mint = public_client
    now = datetime.now(timezone.utc)
    events = [{'event_id': f'goal-page-{i}', 'observed_at': (now - timedelta(seconds=5-i)).isoformat(),
        'source': 'browser', 'event_type': 'browser_click', 'session_id': f's{i}', 'app': 'Chrome',
        'window_title': 'prepare invoice document', 'metadata': {}} for i in range(2)]
    events.append({'event_id': 'excluded-page', 'observed_at': (now - timedelta(seconds=2)).isoformat(),
        'source': 'browser', 'event_type': 'browser_click', 'session_id': 'private', 'app': 'WhatsApp',
        'window_title': 'PRIVATE_PERSONAL_MESSAGE', 'metadata': {}})
    _insert_personal_events(events)
    db = GatewayDB(os.environ['OWG_GATEWAY_DATABASE_URL'])
    outsider = Principal('device', 'foreign', 'oauth-sub:test-person', 'other', 'device', frozenset())
    db.insert_events(outsider, [{'event_id': 'foreign-goal-page', 'observed_at': now.isoformat(),
        'event_type': 'browser_click', 'window_title': 'prepare invoice document'}])
    token = mint()
    start = (now - timedelta(minutes=1)).isoformat()
    def call(**kwargs):
        args = {'goal': 'prepare invoice', 'incremental': True, 'event_limit': 1} | kwargs
        return rpc(client, token, 'tools/call', {'name': 'get_goal_context', 'arguments': args}).json()['result']
    first = call(since=start)['structuredContent']
    assert first['examples'][0]['anchor_event_id'] == 'goal-page-0'
    assert first['more_examples']['scope'] == 'current_page_only'
    assert first['representativeness']['scope'] == 'current_page_only'
    assert first['context_budget']['incremental_wrapper_excluded_from_answer_bytes'] is True
    assert first['incremental_page']['has_more'] and first['incremental_page']['source_rows'] == 1
    assert first['incremental_page']['neighborhoods_may_cross_page_boundaries'] is True
    boundary = first['incremental_page']['boundary_review']['next']
    assert boundary['available'] and boundary['omit_query']
    drilldown = rpc(client, token, 'tools/call', {'name': 'get_workflow_trace',
        'arguments': boundary['trace_window']}).json()['result']['structuredContent']
    assert {'goal-page-0', 'goal-page-1'} <= {row['event_id'] for row in drilldown['rows']}
    cursor = first['incremental_page']['next_cursor']
    second = call(cursor=cursor, seen_event_ids=['goal-page-0'])['structuredContent']
    assert second['examples'][0]['anchor_event_id'] == 'goal-page-1'
    assert second['deduplication']['seen_event_ids_given'] == 1
    third = call(cursor=second['incremental_page']['next_cursor'])['structuredContent']
    assert third['incremental_page']['has_more'] is False
    assert 'PRIVATE_PERSONAL_MESSAGE' not in str(third) and 'foreign-goal-page' not in str(third)
    assert call(goal='different goal', cursor=cursor).get('isError') is True
    assert call(cursor=cursor, since=(now - timedelta(seconds=3)).isoformat()).get('isError') is True
    assert call(cursor=cursor, incremental=False).get('isError') is True
    assert call(event_limit=201).get('isError') is True
    foreign = rpc(client, mint(sub='another-person'), 'tools/call', {'name': 'get_goal_context',
        'arguments': {'goal': 'prepare invoice', 'incremental': True, 'cursor': cursor}}).json()['result']
    assert foreign.get('isError') is True


def test_incremental_goal_context_rechecks_retention_between_pages(public_client):
    from datetime import datetime, timedelta, timezone
    from gateway.db import GatewayDB
    from gateway.lifecycle import set_retention_policy
    import os
    client, mint = public_client
    now = datetime.now(timezone.utc)
    _insert_personal_events([{'event_id': key, 'observed_at': when.isoformat(), 'source': 'browser',
        'event_type': 'browser_click', 'session_id': key, 'app': 'Chrome',
        'window_title': 'prepare invoice document', 'metadata': {}} for key, when in (
            ('old-first', now - timedelta(days=2)), ('old-second', now - timedelta(days=2, seconds=-1)),
            ('recent', now - timedelta(hours=1)))])
    token = mint()
    def call(cursor=None):
        args = {'goal': 'prepare invoice', 'incremental': True, 'event_limit': 1}
        if cursor:
            args['cursor'] = cursor
        return rpc(client, token, 'tools/call', {'name': 'get_goal_context', 'arguments': args}).json()['result']['structuredContent']
    first = call()
    assert first['examples'][0]['anchor_event_id'] == 'old-first'
    db = GatewayDB(os.environ['OWG_GATEWAY_DATABASE_URL'])
    set_retention_policy(db, 'oauth-sub:test-person', 1)
    follow = call(first['incremental_page']['next_cursor'])
    assert follow['examples'][0]['anchor_event_id'] == 'recent'
    assert 'old-second' not in str(follow)


def test_incremental_goal_context_reaches_matches_beyond_first_page(public_client):
    from datetime import datetime, timedelta, timezone
    client, mint = public_client
    start = datetime.now(timezone.utc) - timedelta(days=1)
    _insert_personal_events([{'event_id': f'goal-scan-{i:03}',
        'observed_at': (start + timedelta(seconds=i)).isoformat(), 'source': 'browser',
        'event_type': 'browser_click', 'session_id': f's{i}', 'app': 'Chrome',
        'window_title': 'prepare invoice document' if i == 200 else 'inbox', 'metadata': {}}
        for i in range(201)])
    token = mint()
    def call(cursor=None):
        args = {'goal': 'prepare invoice', 'incremental': True, 'event_limit': 200}
        if cursor:
            args['cursor'] = cursor
        return rpc(client, token, 'tools/call', {'name': 'get_goal_context', 'arguments': args}).json()['result']['structuredContent']
    first = call()
    assert first['examples'] == [] and first['incremental_page']['has_more']
    assert first['incremental_page']['uncited_source_rows'] == 200
    assert first['incremental_page']['review_page_before_advancing'] is True
    second = call(first['incremental_page']['next_cursor'])
    assert second['examples'][0]['anchor_event_id'] == 'goal-scan-200'
    assert second['incremental_page']['has_more'] is False


def test_incremental_goal_page_review_reaches_unreturned_examples(public_client):
    from datetime import datetime, timedelta, timezone
    client, mint = public_client
    now = datetime.now(timezone.utc)
    _insert_personal_events([{'event_id': f'page-review-{i}',
        'observed_at': (now - timedelta(seconds=5-i)).isoformat(), 'source': 'browser',
        'event_type': 'browser_click', 'session_id': f's{i}', 'app': 'Chrome',
        'window_title': 'prepare invoice document', 'metadata': {}} for i in range(5)])
    token = mint()
    args = {'goal': 'prepare invoice', 'incremental': True, 'event_limit': 5, 'max_examples': 1}
    response = rpc(client, token, 'tools/call', {'name': 'get_goal_context', 'arguments': args})
    result = response.json()['result']['structuredContent']
    assert result['more_examples']['has_more'] and result['incremental_page']['review_page_before_advancing']
    assert result['more_examples']['next_call']['omit_cursor_for_first_page'] is True
    seen = [event['event_id'] for example in result['examples'] for event in example['events']]
    again = rpc(client, token, 'tools/call', {'name': 'get_goal_context',
        'arguments': args | {'seen_event_ids': seen}}).json()['result']['structuredContent']
    assert again['examples'] and again['examples'][0]['anchor_event_id'] not in seen
    review = result['incremental_page']['boundary_review']['page']
    assert review['available'] and review['omit_query'] and review['follow_next_cursor']
    trace = rpc(client, token, 'tools/call', {'name': 'get_workflow_trace',
        'arguments': review['trace_window']}).json()['result']['structuredContent']
    assert {row['event_id'] for row in trace['rows']} == {f'page-review-{i}' for i in range(5)}


def test_search_cursor_is_bound_to_person_query_and_privacy_mode(public_client):
    import base64
    from datetime import datetime, timedelta, timezone
    client, mint = public_client
    now = datetime.now(timezone.utc)
    _insert_personal_events([{'event_id': f'cursor-search-{i}',
        'observed_at': (now - timedelta(seconds=3-i)).isoformat(),
        'source': 'browser', 'event_type': 'browser_click', 'session_id': 's',
        'app': 'Chrome', 'window_title': 'Example', 'metadata': {}} for i in range(3)])
    def search(token, query, cursor=None):
        arguments = {'query': query, 'limit': 1}
        if cursor:
            arguments['cursor'] = cursor
        return rpc(client, token, 'tools/call', {'name': 'search_work', 'arguments': arguments}).json()['result']
    first = search(mint(), 'Chrome')['structuredContent']
    assert first['has_more'] and first['next_cursor']
    cursor = first['next_cursor']
    context = dict(key='isolated-test-profile-key', organization_id='oauth-sub:test-person',
                   actor_id='oauth-sub:test-person', query='chrome', private=False, visible_only=True)
    inner = plugin._open_search_cursor(cursor, **context)
    state = plugin._decode_cursor(inner)
    assert 'query' not in state and 'actor_id' not in state
    second = search(mint(), 'Chrome', cursor)['structuredContent']
    assert first['rows'][0]['event_id'] != second['rows'][0]['event_id']
    assert search(mint(), 'Example', cursor).get('isError') is True
    assert search(mint(sub='another-person'), 'Chrome', cursor).get('isError') is True
    assert search(mint(), 'Chrome', cursor[:-1] + ('A' if cursor[-1] != 'A' else 'B')).get('isError') is True
    context = dict(key='test-key', organization_id='org', actor_id='alice',
                   query='private-name', private=False, visible_only=True)
    state['after_event_id'] = 'person@example.com'
    wrapped = plugin._search_cursor(plugin._encode_cursor(state), **context)
    decoded = base64.urlsafe_b64decode(wrapped + '=' * (-len(wrapped) % 4))
    assert b'private-name' not in decoded and b'alice' not in decoded and b'person@example.com' not in decoded
    assert plugin._decode_cursor(plugin._open_search_cursor(wrapped, **context))['after_event_id'] == 'person@example.com'
    with pytest.raises(ValueError, match='restart pagination'):
        plugin._open_search_cursor(wrapped, **(context | {'private': True}))


def test_private_search_continuation_rechecks_owner_consent(public_client):
    from datetime import datetime, timedelta, timezone
    client, mint = public_client
    now = datetime.now(timezone.utc)
    _insert_personal_events([{'event_id': f'private-cursor-{i}',
        'observed_at': (now - timedelta(seconds=2-i)).isoformat(),
        'source': 'browser', 'event_type': 'browser_click', 'session_id': 's',
        'app': 'Chrome', 'window_title': 'Contract for Zorina', 'metadata': {}} for i in range(2)])
    token = mint()
    bearer = {'Authorization': f'Bearer {token}'}
    consent = {**bearer, 'X-OWG-Private-Search-Consent': 'private-title-search-v1'}
    assert client.post('/v1/plugin/private-search-enable', headers=consent).json()['enabled'] is True
    args = {'query': 'Zorina', 'limit': 1, 'include_private_matches': True}
    first = rpc(client, token, 'tools/call', {'name': 'search_work', 'arguments': args})
    cursor = first.json()['result']['structuredContent']['next_cursor']
    assert cursor and 'Zorina' not in first.text
    assert client.post('/v1/plugin/private-search-disable', headers=bearer).json()['enabled'] is False
    follow = rpc(client, token, 'tools/call', {'name': 'search_work', 'arguments': args | {'cursor': cursor}})
    assert follow.json()['result'].get('isError') is True


def test_trace_cursor_cannot_smuggle_private_query_or_cross_tool_scope(public_client):
    from datetime import datetime, timedelta, timezone
    from gateway.query import _encode_cursor
    client, mint = public_client
    now = datetime.now(timezone.utc)
    _insert_personal_events([{'event_id': f'trace-cursor-{i}',
        'observed_at': (now - timedelta(seconds=3-i)).isoformat(),
        'source': 'browser', 'event_type': 'browser_click', 'session_id': 's',
        'app': 'Chrome', 'window_title': 'Contract for Zorina', 'metadata': {}} for i in range(3)])
    token = mint()
    def call(tool, **args):
        return rpc(client, token, 'tools/call', {'name': tool, 'arguments': args}).json()['result']
    forged = _encode_cursor({'version': 2, 'snapshot_until': now.isoformat(),
        'after_at': (now - timedelta(seconds=5)).isoformat(), 'after_event_id': 'anchor',
        'query': 'Zorina'})
    assert call('get_workflow_trace', cursor=forged).get('isError') is True
    assert call('get_workflow_trace', query='Zorina').get('isError') is True
    first = call('get_workflow_trace', query='Chrome', limit=1)['structuredContent']
    assert first['next_cursor']
    second = call('get_workflow_trace', query='Chrome', cursor=first['next_cursor'], limit=1)
    assert second['structuredContent']['rows'][0]['event_id'] != first['rows'][0]['event_id']
    assert call('get_workflow_trace', cursor=first['next_cursor']).get('isError') is True
    search = call('search_work', query='Chrome', limit=1)['structuredContent']
    assert call('get_workflow_trace', query='Chrome', cursor=search['next_cursor']).get('isError') is True
    assert call('search_work', query='Chrome', cursor=first['next_cursor']).get('isError') is True
    since = (now - timedelta(minutes=1)).isoformat()
    bounded = call('get_workflow_trace', since=since, session_id='s', limit=1)['structuredContent']
    assert bounded['next_cursor']
    assert call('get_workflow_trace', cursor=bounded['next_cursor'], session_id='s', since=since, limit=1).get('isError') is not True
    assert call('get_workflow_trace', cursor=bounded['next_cursor'], session_id='other').get('isError') is True
    assert call('get_workflow_trace', cursor=bounded['next_cursor'], session_id='').get('isError') is True
    assert call('get_workflow_trace', cursor=bounded['next_cursor'], since=(now - timedelta(seconds=2)).isoformat()).get('isError') is True


def test_filtered_trace_pages_past_empty_bounded_scan(public_client):
    from datetime import datetime, timedelta, timezone
    client, mint = public_client
    start = datetime.now(timezone.utc) - timedelta(days=1)
    _insert_personal_events([{'event_id': f'bounded-trace-{i:04}',
        'observed_at': (start + timedelta(seconds=i)).isoformat(), 'source': 'browser',
        'event_type': 'browser_click', 'session_id': 's', 'app': 'Chrome',
        'window_title': 'open specialword detail' if i == 2001 else 'inbox', 'metadata': {}}
        for i in range(2002)])
    token = mint()
    def trace(cursor=None):
        args = {'query': 'specialword', 'limit': 500}
        if cursor:
            args['cursor'] = cursor
        return rpc(client, token, 'tools/call', {'name': 'get_workflow_trace', 'arguments': args}).json()['result']['structuredContent']
    first = trace()
    assert first['rows'] == [] and first['has_more'] and first['search_coverage']['scan_limit_reached']
    second = trace(first['next_cursor'])
    assert [row['event_id'] for row in second['rows']] == ['bounded-trace-2001']
    assert second['has_more'] is False


def test_context_reports_server_catalog_and_unknown_local_capture_state(public_client):
    client,mint=public_client
    result=rpc(client,mint(),'tools/call',{'name':'get_current_work_context','arguments':{}}).json()['result']['structuredContent']
    assert result['server_capabilities']['tool_count'] == 10
    assert result['capture_status']['local_recorder_state'] == 'unknown_to_hosted_connector'
    assert result['capture_status']['latest_observed_at'] is None
    assert result['capture_status']['cloud_work_text']['status'] == 'operator_disabled'


def test_context_combines_fresh_authenticated_recorder_state_with_evidence_freshness(
    public_client, monkeypatch,
):
    """Regression for #198 merge: liveness and evidence age are complementary."""
    client, mint = public_client
    monkeypatch.setattr(
        plugin, "_reported_recorder_state",
        lambda _db, *, organization_id, actor_id: {
            "local_recorder_state": "recording",
            "fresh_authenticated_device_report": True,
            "last_device_report_age_seconds": 3,
            "desktop_collector_heartbeat_verified": True,
            "recorder_state_is_based_on_event_timestamp": False,
            "status_report_contains_work_content": False,
            "stale_report_is_not_proof_recorder_stopped": True,
        },
    )
    reply = rpc(client, mint(), "tools/call", {
        "name": "get_current_work_context", "arguments": {"limit": 2},
    })
    assert reply.status_code == 200, reply.text
    data = reply.json()["result"]["structuredContent"]
    state = data["capture_status"]
    assert state["local_recorder_state"] == "recording"
    assert state["desktop_collector_heartbeat_verified"] is True
    assert state["fresh_authenticated_device_report"] is True
    assert state.get("last_evidence_age_seconds") is None  # null fields may be omitted in compact responses
    assert state["evidence_freshness"] == "unknown"
    assert state["freshness_is_not_recorder_liveness"] is True
    assert state["latest_observed_at"] is None
    assert data["contract_version"] == "hosted-evidence-v3"
    assert data["server_capabilities"]["contract_version"] == "hosted-evidence-v3"


def test_local_capture_to_authenticated_cloud_excerpt_keeps_page_and_coverage(public_client, monkeypatch, tmp_path):
    from gateway import work_text_cloud as cloud
    from gateway.db import GatewayDB
    from server import work_text_capture as wt, ai_access, capture_exclusions
    from shared import capture_control
    import os
    client,mint=public_client
    monkeypatch.setenv('OWG_CLOUD_WORK_TEXT_ENABLED','1')
    monkeypatch.setattr(wt,'_POLICY',tmp_path/'text-policy.json')
    monkeypatch.setattr(wt,'_DB',tmp_path/'local-text.db')
    monkeypatch.setattr(ai_access,'ai_access_enabled',lambda:True)
    monkeypatch.setattr(capture_control,'read_state',lambda:{'state':'recording'})
    monkeypatch.setattr(capture_exclusions,'current',lambda:{'hosts':[],'title_words':[],'apps':[],'defaults':{}})
    db=GatewayDB(os.environ['OWG_GATEWAY_DATABASE_URL'])
    org='oauth-sub:test-person'
    db.put_token(token_id='text-device', token='synthetic-secret',token_type='device',
        organization_id=org,actor_id=org,device_id='synthetic-device',scopes={'evidence:write'})
    wt.set_policy({'capture_enabled':True,'ai_read_enabled':True})
    wt.ingest({'hostname':'docs.example.org','pathname':'/private-project','title':'Planning',
        'kind':'page','text':'Old local-only planning'})
    wt.set_policy({'cloud_read_enabled':True,'cloud_ack_version':wt.CLOUD_ACK_VERSION})
    wt.ingest({'hostname':'docs.example.org','pathname':'/private-project','title':'Planning',
        'kind':'page','text':'Planning '+('bounded content '*220),
        'context':{'selection':'viewport_then_page','capture_truncated':True,'inspected_characters':9000}})
    snapshot=wt.cloud_sync_snapshot()
    assert len(snapshot['items']) == 1
    approved=client.post('/v1/plugin/work-text-approve',headers={'Authorization':'Bearer '+mint(),
        'X-OWG-Device-ID':'synthetic-device','X-OWG-Consent-Version':cloud.CONSENT_VERSION})
    assert approved.status_code == 200
    principal=db.authenticate('synthetic-secret')
    cloud.sync(db,principal,**snapshot,active_refs=[item['ref'] for item in snapshot['items']])
    def tool(name,arguments):
        result=rpc(client,mint(),'tools/call',{'name':name,'arguments':arguments}).json()['result']
        assert not result.get('isError')
        return result['structuredContent']
    result=tool('search_work_text',{'query':'planning'})
    assert len(result['results']) == 1
    context=result['results'][0]['context']
    assert context['capture_truncated'] is True and context['sync_truncated'] is True
    joined=tool('search_work_text',{'query':context['page_ref']})
    assert joined['results'][0]['reference'] == result['results'][0]['reference']
    excerpt=tool('get_work_text_excerpt',{'reference':joined['results'][0]['reference']})
    assert excerpt['excerpt']['context']['page_ref'] == context['page_ref']
    assert 'Old local-only' not in str(excerpt) and '/private-project' not in str(excerpt)
    assert len(excerpt['excerpt']['redacted_text']) <= 1220
    assert tool('get_current_work_context',{})['capture_status']['cloud_work_text']['status'] == 'ready'
    assert client.post('/v1/plugin/work-text-delete',headers={'Authorization':'Bearer '+mint()}).status_code == 200
    assert tool('get_work_text_excerpt',{'reference':joined['results'][0]['reference']})['status'] == 'not_enabled'


def test_cloud_account_screen_is_scoped_and_nonce_protected(public_client, monkeypatch):
    from gateway.db import GatewayDB
    import os
    client, mint = public_client
    shell=client.get('/work-text')
    assert shell.status_code == 200
    assert shell.headers['cache-control'] == 'no-store'
    assert "frame-ancestors 'none'" in shell.headers['content-security-policy']
    assert '__NONCE__' not in shell.text and '__CONFIG__' not in shell.text
    assert 'example.supabase.co/auth/v1' in shell.text
    path='/v1/plugin/work-text-status'
    assert client.get(path).status_code == 401
    assert client.get(path,headers={'Authorization':'Bearer '+mint(scope='email')}).status_code == 401
    db=GatewayDB(os.environ['OWG_GATEWAY_DATABASE_URL'])
    for actor,device in [('oauth-sub:test-person','my-computer'),('oauth-sub:foreign','foreign-computer')]:
        db.put_token(token_id=device,token=device,token_type='device',organization_id=actor,actor_id=actor,
            device_id=device,scopes={'evidence:write'})
    response=client.get(path,headers={'Authorization':'Bearer '+mint()})
    assert response.status_code == 200
    assert response.json()['devices'] == [{'device_id':'my-computer','approved':False}]
    assert 'foreign' not in response.text
    assert response.json()['operator_available'] is False


def test_authenticated_owner_profile_and_window_titles_share_redaction_policy(public_client):
    """Synthetic OAuth identity never leaks in either ChatGPT or Claude transport."""
    from datetime import datetime, timezone

    client, mint = public_client
    token = mint(name="Uniqueowner Surname", given_name="Uniqueowner",
                 email="uniqueowner.surname@example.invalid")
    profile = rpc(client, token, "tools/call", {
        "name": "get_profile", "arguments": {},
    })
    assert profile.status_code == 200, profile.text
    info = profile.json()["result"]["structuredContent"]
    assert info["id"].startswith("prf_")
    assert info["name"].startswith("OWNER_")
    assert info.get("email") is None
    _insert_personal_events([{
        "event_id": "owner-title-1", "observed_at": datetime.now(timezone.utc).isoformat(),
        "app": "Chrome", "window_title": "Chrome – Uniqueowner",
        "event_type": "focus_span", "session_id": "owner-title-s1", "source": "desktop",
    }])
    trace = rpc(client, token, "tools/call", {
        "name": "get_workflow_trace", "arguments": {"limit": 10},
    })
    assert trace.status_code == 200, trace.text
    row = next(item for item in trace.json()["result"]["structuredContent"]["rows"]
               if item["event_id"] == "owner-title-1")
    assert row["window_title"] == "Chrome – " + info["name"]
    assert "Uniqueowner" not in trace.text


def test_minimal_detail_is_additive_and_preserves_cursor(public_client):
    from datetime import datetime, timezone
    client, mint = public_client
    token = mint()
    _insert_personal_events([{
        "event_id": f"minimal-{i}",
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "app": "Editor", "window_title": "Synthetic test",
        "event_type": "focus_span", "source": "desktop",
    } for i in range(3)])
    response = rpc(client, token, "tools/call", {
        "name": "get_workflow_trace", "arguments": {"limit": 1, "detail": "minimal"},
    })
    assert response.status_code == 200, response.text
    data = response.json()["result"]["structuredContent"]
    assert data["returned"] == 1
    assert data["has_more"] is True
    assert data["next_cursor"]
    assert data["contract_version"] == "hosted-evidence-v3"
    assert "privacy_representation" not in data
    follow = rpc(client, token, "tools/call", {
        "name": "get_workflow_trace",
        "arguments": {"cursor": data["next_cursor"], "limit": 2, "detail": "minimal"},
    })
    assert follow.status_code == 200, follow.text
    assert follow.json()["result"]["structuredContent"]["rows"]


def test_private_title_remains_searchable_without_returning_third_party_caption(public_client):
    """Authorized exact search matches raw permitted title, output remains opaque."""
    from datetime import datetime, timezone
    client, mint = public_client
    _insert_personal_events([{
        "event_id": "private-title-search-1",
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "source": "browser", "event_type": "browser_click",
        "session_id": "private-title-search",
        "app": "Chrome",
        "window_title": "Contract for Zorina at Sample Nordic AB",
        "metadata": {"target": {"role": "button",
                                "label": "Open contract for Zorina"}},
    }])
    token = mint()
    # Default matching never uses private original names as a yes/no oracle.
    normal = rpc(client, token, "tools/call", {
        "name": "search_work", "arguments": {"query": "Zorina", "limit": 5},
    })
    assert normal.status_code == 200, normal.text
    normal_data = normal.json()["result"]["structuredContent"]
    assert normal_data["private_title_match_enabled"] is False
    assert normal_data["private_query_requires_opt_in"] is True
    # The raw trace tool cannot bypass the private-name search decision.
    blocked_trace = rpc(client, token, "tools/call", {
        "name": "get_workflow_trace", "arguments": {"query": "Zorina"},
    })
    assert blocked_trace.status_code == 200, blocked_trace.text
    assert blocked_trace.json()["result"].get("isError") is True
    assert not any(row["event_id"] == "private-title-search-1"
                   for row in normal_data["rows"])
    # The AI-controlled flag alone cannot grant private-title search.
    unapproved = rpc(client, token, "tools/call", {
        "name": "search_work", "arguments": {
            "query": "Zorina", "include_private_matches": True},
    })
    assert unapproved.status_code == 200
    assert unapproved.json()["result"].get("isError") is True

    # A separate OAuth-authenticated user account setting must be enabled.
    status_url = "/v1/plugin/private-search-status"
    enable_url = "/v1/plugin/private-search-enable"
    disable_url = "/v1/plugin/private-search-disable"
    bearer = {"Authorization": f"Bearer {token}"}
    assert client.get(status_url, headers=bearer).json()["enabled"] is False
    assert client.post(enable_url, headers=bearer).status_code == 400
    assert client.post(enable_url, headers={
        **bearer, "X-OWG-Private-Search-Consent": "private-title-search-v1",
    }).json()["enabled"] is True

    # Explicit owner-scoped opt-in knowingly discloses name existence but
    # must still never return raw title or target label text.
    response = rpc(client, token, "tools/call", {
        "name": "search_work", "arguments": {
            "query": "Zorina", "limit": 5, "include_private_matches": True},
    })
    assert response.status_code == 200, response.text
    data = response.json()["result"]["structuredContent"]
    found = [row for row in data["rows"]
             if row["event_id"] == "private-title-search-1"]
    assert len(found) == 1
    assert found[0]["window_title"].startswith("Contract for ")
    assert "PERSON_" in found[0]["window_title"]
    assert data["private_match_discloses_term_existence"] is True
    assert data["query"] != "Zorina"
    assert "Zorina" not in response.text
    assert "Sample Nordic" not in response.text
    trace = rpc(client, token, "tools/call", {
        "name": "get_workflow_trace", "arguments": {"limit": 15},
    })
    assert trace.status_code == 200, trace.text
    trace_data = trace.json()["result"]["structuredContent"]
    assert any(row["event_id"] == "private-title-search-1"
               for row in trace_data["rows"])
    assert "Zorina" not in trace.text
    assert client.post(disable_url, headers=bearer).json()["enabled"] is False
    revoked = rpc(client, token, "tools/call", {
        "name": "search_work", "arguments": {
            "query": "Zorina", "include_private_matches": True},
    })
    assert revoked.json()["result"].get("isError") is True
    # Consent belongs to the OAuth actor, not everybody in the same backend.
    outsider = {"Authorization": f"Bearer {mint(sub='different-person')}"}
    assert client.get(status_url, headers=outsider).json()["enabled"] is False
    mapped = {"Authorization": f"Bearer {mint(owg_org_id='company', owg_actor_id='employee')}"}
    assert client.post(enable_url, headers={
        **mapped, "X-OWG-Private-Search-Consent": "private-title-search-v1",
    }).status_code == 409


def test_city_like_private_query_still_finds_model_visible_history(public_client):
    """No yes/no private-name oracle, but normal geography remains searchable."""
    from datetime import datetime, timezone
    client, mint = public_client
    _insert_personal_events([{
        "event_id": "city-visible-1",
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "source": "browser", "event_type": "browser_click",
        "app": "Chrome", "window_title": "Customer follow-up in Sollefteå",
        "session_id": "city-search-session",
    }])
    response = rpc(client, mint(), "tools/call", {
        "name": "search_work", "arguments": {"query": "Sollefteå", "limit": 5},
    })
    assert response.status_code == 200, response.text
    data = response.json()["result"]["structuredContent"]
    assert data["private_query_scanned_visible_only"] is True
    assert data["private_title_match_enabled"] is False
    assert any(row["event_id"] == "city-visible-1" for row in data["rows"])
    assert "Sollefteå" in str(data["rows"])


def test_hosted_search_skips_seen_event_ids(public_client):
    from datetime import datetime, timedelta, timezone
    from gateway.auth import Principal
    from gateway.db import GatewayDB
    import os
    client, mint = public_client
    db = GatewayDB(os.environ['OWG_GATEWAY_DATABASE_URL'])
    org = 'oauth-sub:test-person'
    p = Principal('device', 'device', org, org, 'device', frozenset())
    now = datetime.now(timezone.utc)
    db.insert_events(p, [dict(event_id=f'inv-{i}', observed_at=(now-timedelta(minutes=5-i)).isoformat(),
        app='Chrome', source='browser', event_type='screen_click', window_title=f'Invoice review {i}',
        metadata={}) for i in range(3)])
    first = rpc(client, mint(), 'tools/call', {'name':'search_work','arguments':{'query':'invoice'}}).json()['result']['structuredContent']
    assert {r['event_id'] for r in first['rows']} == {'inv-0', 'inv-1', 'inv-2'} and 'deduplication' not in first
    again = rpc(client, mint(), 'tools/call', {'name':'search_work','arguments':{
        'query':'invoice', 'seen_event_ids':['inv-0', 'inv-2']}}).json()['result']['structuredContent']
    assert [r['event_id'] for r in again['rows']] == ['inv-1']
    assert again['deduplication'] == {'seen_event_ids_given': 2, 'rows_skipped_as_seen': 2}
    db.insert_events(p, [dict(event_id='unrelated', observed_at=now.isoformat(),
        app='Chrome', source='browser', event_type='screen_click', window_title='Calendar', metadata={})])
    unrelated = rpc(client, mint(), 'tools/call', {'name':'search_work','arguments':{
        'query':'invoice', 'seen_event_ids':['inv-0', 'unrelated']}}).json()['result']['structuredContent']
    assert unrelated['deduplication'] == {'seen_event_ids_given': 2, 'rows_skipped_as_seen': 1}


def test_hosted_cursor_cannot_reinstate_private_sql_filter(public_client):
    from datetime import datetime, timedelta, timezone
    from gateway.query import _encode_cursor
    client, mint = public_client
    now = datetime.now(timezone.utc)
    _insert_personal_events([
        {"event_id": "private-cursor-control", "observed_at": (now-timedelta(seconds=10)).isoformat(),
         "source": "browser", "event_type": "browser_click", "app": "Chrome",
         "window_title": "Contract for Zorina at Sample Nordic AB"},
        {"event_id": "visible-cursor-control", "observed_at": (now-timedelta(seconds=5)).isoformat(),
         "source": "browser", "event_type": "browser_click", "app": "Chrome",
         "window_title": "Customer follow-up in Sollefteå"},
    ])
    cursor = _encode_cursor({
        "snapshot_until": now.isoformat(),
        "after_at": (now-timedelta(minutes=1)).isoformat(),
        "after_event_id": "earlier-anchor",
        "query": "Zorina",
    })
    token = mint()
    denied = rpc(client, token, "tools/call", {
        "name": "get_workflow_trace", "arguments": {"cursor": cursor},
    })
    assert denied.status_code == 200
    assert denied.json()["result"].get("isError") is True
    # A caller-controlled raw cursor is refused even with a safe query:
    # public continuations must be authenticated and bound to the query.
    allowed = rpc(client, token, "tools/call", {
        "name": "get_workflow_trace", "arguments": {"query": "Customer", "cursor": cursor},
    })
    assert allowed.status_code == 200
    result = allowed.json()["result"]
    assert result.get("isError") is True

    # A visible-only search must not use a raw private filter supplied
    # by a cursor, even when the explicit search term is different.
    response = rpc(client, token, "tools/call", {
        "name": "search_work", "arguments": {"query": "Sollefteå", "cursor": cursor, "limit": 5},
    })
    assert response.status_code == 200, response.text
    result = response.json()["result"]
    assert result.get("isError") is True
    fresh = rpc(client, token, "tools/call", {
        "name": "search_work", "arguments": {"query": "Sollefteå", "limit": 5},
    })
    data = fresh.json()["result"]["structuredContent"]
    assert data["private_query_scanned_visible_only"] is True
    assert [row["event_id"] for row in data["rows"]] == ["visible-cursor-control"]


def test_hosted_search_matches_projected_tokens_and_ignores_hidden_sql_fields(public_client):
    from datetime import datetime, timedelta, timezone
    import re
    from gateway.query import _decode_cursor

    client, mint = public_client
    token = mint()
    now = datetime.now(timezone.utc) - timedelta(minutes=1)
    events = [
        {"event_id": "token-first", "observed_at": now.isoformat(),
         "event_type": "browser_click", "app": "Chrome",
         "window_title": "Contract for Zorina", "source": "browser"},
        {"event_id": "hidden-only", "observed_at": (now+timedelta(seconds=1)).isoformat(),
         "event_type": "browser_click", "app": "Chrome", "window_title": "Open contract",
         "metadata": {"internal_note": "intentionally_no_match"}, "source": "browser"},
        {"event_id": "token-second", "observed_at": (now+timedelta(seconds=2)).isoformat(),
         "event_type": "browser_click", "app": "Chrome",
         "window_title": "Contract for Zorina", "source": "browser"},
    ]
    _insert_personal_events(events)

    def call(tool, **arguments):
        reply = rpc(client, token, "tools/call", {"name":tool, "arguments":arguments})
        assert reply.status_code == 200, reply.text
        return reply.json()["result"]

    trace = call("get_workflow_trace", limit=3)["structuredContent"]
    caption = trace["rows"][0]["window_title"]
    person_token = re.search(r"PERSON_[A-Z0-9]{10}", caption).group()
    first = call("search_work", query=person_token, limit=1)["structuredContent"]
    assert [row["event_id"] for row in first["rows"]] == ["token-first"]
    assert first["rows"][0]["matched_fields"] == ["window_title"]
    assert first["source_sql_prefilter_used"] is False
    assert first["search_coverage"]["candidate_rows_scanned"] == 3
    cursor = first["next_cursor"]
    state = _decode_cursor(cursor)
    # Hosted continuations are authenticated encrypted envelopes, not raw trace state.
    assert state == {} and person_token not in cursor
    assert call("get_workflow_trace", cursor=cursor).get("isError") is True
    second = call("search_work", query=person_token.lower(), cursor=cursor, limit=1)["structuredContent"]
    assert [row["event_id"] for row in second["rows"]] == ["token-second"]
    assert not second["has_more"]
    assert call("search_work", query="contract", cursor=cursor).get("isError") is True

    missing = call("search_work", query="intentionally_no_match")["structuredContent"]
    assert missing["rows"] == []
    assert missing["search_coverage"]["candidate_rows_scanned"] == 3
    bounded = call("search_work", query=person_token, since=events[2]["observed_at"],
                   until=events[2]["observed_at"])["structuredContent"]
    assert [row["event_id"] for row in bounded["rows"]] == ["token-second"]


def test_approved_private_search_cursor_does_not_encode_raw_query(public_client):
    from datetime import datetime, timedelta, timezone
    from gateway.query import _decode_cursor
    client, mint = public_client
    token = mint()
    now = datetime.now(timezone.utc) - timedelta(minutes=1)
    _insert_personal_events([
        {"event_id": f"private-page-{i}", "observed_at": (now+timedelta(seconds=i)).isoformat(),
         "event_type": "browser_click", "source": "browser", "app": "Chrome",
         "window_title": "Contract for Zorina"}
        for i in range(2)
    ])
    bearer = {"Authorization":f"Bearer {token}"}
    assert client.post("/v1/plugin/private-search-enable", headers={
        **bearer,"X-OWG-Private-Search-Consent":"private-title-search-v1",
    }).json()["enabled"] is True
    args = {"query":"Zorina","limit":1,"include_private_matches":True}
    reply = rpc(client, token, "tools/call", {"name":"search_work","arguments":args})
    first = reply.json()["result"]["structuredContent"]
    assert [row["event_id"] for row in first["rows"]] == ["private-page-0"]
    assert "Zorina" not in reply.text
    state = _decode_cursor(first["next_cursor"])
    assert state == {} and "Zorina" not in first["next_cursor"]
    args["cursor"] = first["next_cursor"]
    # A mode change requires a fresh cursor; revoking consent independently
    # blocks even a correctly scoped continuation.
    changed = rpc(client, token, "tools/call", {"name":"search_work",
        "arguments":{**args,"include_private_matches":False}})
    assert changed.json()["result"].get("isError") is True
    second = rpc(client, token, "tools/call", {"name":"search_work","arguments":args})
    assert [row["event_id"] for row in second.json()["result"]["structuredContent"]["rows"]] == ["private-page-1"]
    assert client.post("/v1/plugin/private-search-disable", headers=bearer).json()["enabled"] is False
    revoked = rpc(client, token, "tools/call", {"name":"search_work","arguments":args})
    assert revoked.json()["result"].get("isError") is True


def test_agent_run_recall_selects_recent_evidence_before_deriving_runs(public_client):
    from datetime import datetime, timedelta, timezone
    client, mint = public_client
    base = datetime.now(timezone.utc) - timedelta(hours=2)

    def lifecycle(index, run, action):
        return {
            "event_id": f"agent-recall-{index:04}", "observed_at": (base+timedelta(seconds=index)).isoformat(),
            "event_type": f"browser_agent_run_{action}", "source": "browser_extension",
            "app": "Chrome", "session_id": "work-session",
            "metadata": {"agent_run_id": run, "agent_provider": "chatgpt"},
        }

    events = [lifecycle(0,"web-old-run-001","started")]
    events.extend(dict(lifecycle(i,"web-old-run-001","finished"),
                       event_type="browser_agent_approval_requested") for i in range(1,649))
    events.append(lifecycle(649,"web-old-run-001","finished"))
    new_start = lifecycle(650,"web-new-run-001","started")
    events.extend([new_start, lifecycle(651,"web-new-run-001","finished")])
    # Recent ordinary work must not push the latest agent run out of a
    # targeted 100-observation agent recall budget.
    events.extend({
        "event_id": f"ordinary-{i:04}", "observed_at": (base+timedelta(seconds=i)).isoformat(),
        "event_type": "focus_span", "app": "Editor", "source": "desktop",
    } for i in range(652, 952))
    _insert_personal_events(events)

    response = rpc(client, mint(), "tools/call", {"name":"get_agent_runs",
        "arguments":{"max_events":100,"limit":5}})
    assert response.status_code == 200, response.text
    result = response.json()["result"]
    assert not result.get("isError"), response.text
    data = result["structuredContent"]
    assert data["returned"] == 1
    run = data["executions"][0]
    assert run["source"] == "browser_ai_lifecycle"
    assert run["started_at"] == new_start["observed_at"]
    assert run["outcome_status"] == "unknown"
    assert run["authoritative"] is False
    coverage = data["coverage"]
    assert coverage["selection_order"] == "newest_first"
    assert coverage["evidence_selection"] == "agent_lifecycle_and_browser_references"
    assert coverage["ordinary_work_events_intentionally_excluded"] is True
    assert coverage["run_boundaries_verified"] is False
    assert coverage["source_event_rows_considered"] == 100
    assert coverage["source_limit_reached"] is True
    assert coverage["earlier_events_omitted_by_limit"] is True
    assert coverage["later_events_omitted_by_limit"] is False
    assert coverage["complete_work_history"] is False

    entire = rpc(client, mint(), "tools/call", {"name":"get_agent_runs",
        "arguments":{"max_events":1000,"limit":1}}).json()["result"]["structuredContent"]
    assert entire["returned"] == 1
    assert entire["executions"][0]["execution_id"] == run["execution_id"]
    assert entire["coverage"]["source_limit_reached"] is False
    assert entire["coverage"]["source_event_rows_considered"] == 652
    assert entire["coverage"]["derived_runs_found"] == 2
    assert entire["coverage"]["derived_runs_omitted_by_output_limit"] == 1


def test_scoped_hosted_search_combines_date_bounds_cursor_and_seen_events(public_client):
    from datetime import datetime, timedelta, timezone
    client, mint = public_client
    token = mint()
    now = datetime.now(timezone.utc) - timedelta(minutes=5)
    events = [
        {"event_id": f"scoped-seen-{i}", "observed_at": (now+timedelta(seconds=i)).isoformat(),
         "event_type": "focus_span", "app": "Invoice Editor", "window_title": "Invoice review"}
        for i in range(5)
    ]
    _insert_personal_events(events)
    def search(**kwargs):
        reply = rpc(client, token, "tools/call", {"name":"search_work","arguments":{
            "query":"invoice","limit":1,**kwargs}})
        assert reply.status_code == 200, reply.text
        result = reply.json()["result"]
        assert not result.get("isError"), reply.text
        return result["structuredContent"]
    first = search(since=events[1]["observed_at"], until=events[3]["observed_at"],
                   seen_event_ids=["scoped-seen-1"])
    assert [row["event_id"] for row in first["rows"]] == ["scoped-seen-2"]
    assert first["has_more"]
    assert first["deduplication"]["rows_skipped_as_seen"] == 1
    for changed in ({"since": events[2]["observed_at"]}, {"until": events[4]["observed_at"]}):
        response = rpc(client, token, "tools/call", {"name": "search_work", "arguments": {
            "query": "invoice", "cursor": first["next_cursor"], **changed}})
        assert response.json()["result"].get("isError") is True
    repeated = search(cursor=first["next_cursor"], since=events[1]["observed_at"],
                      until=events[3]["observed_at"])
    assert [row["event_id"] for row in repeated["rows"]] == ["scoped-seen-3"]
    second = search(cursor=first["next_cursor"],
                    seen_event_ids=["scoped-seen-1","scoped-seen-2"])
    assert [row["event_id"] for row in second["rows"]] == ["scoped-seen-3"]
    assert not second["has_more"]
    assert second["source_sql_prefilter_used"] is False


def test_hosted_search_cursor_retains_requested_window_under_retention(public_client):
    from datetime import datetime, timedelta, timezone
    from gateway.db import GatewayDB
    from gateway.lifecycle import set_retention_policy
    import os

    client, mint = public_client
    now = datetime.now(timezone.utc)
    _insert_personal_events([
        {"event_id": f"retained-search-{i}",
         "observed_at": (now - timedelta(minutes=3-i)).isoformat(),
         "event_type": "focus_span", "app": "Invoice Editor"}
        for i in range(3)
    ])
    db = GatewayDB(os.environ['OWG_GATEWAY_DATABASE_URL'])
    set_retention_policy(db, 'oauth-sub:test-person', 1)
    since = (now - timedelta(days=3)).isoformat()
    token = mint()

    def call(**kwargs):
        return rpc(client, token, 'tools/call', {'name': 'search_work', 'arguments': {
            'query': 'invoice', 'limit': 1, **kwargs}}).json()['result']

    first = call(since=since)['structuredContent']
    second = call(cursor=first['next_cursor'], since=since)['structuredContent']
    third = call(cursor=second['next_cursor'], since=since)['structuredContent']
    assert [first['rows'][0]['event_id'], second['rows'][0]['event_id'],
            third['rows'][0]['event_id']] == [f'retained-search-{i}' for i in range(3)]
    assert call(cursor=first['next_cursor'], since=(now - timedelta(days=2)).isoformat()).get('isError') is True


def test_hosted_trace_and_goal_cursors_keep_requested_window_under_retention(public_client):
    from datetime import datetime, timedelta, timezone
    from gateway.db import GatewayDB
    from gateway.lifecycle import set_retention_policy
    import os

    client, mint = public_client
    now = datetime.now(timezone.utc)
    _insert_personal_events([
        {"event_id": f"retained-context-{i}",
         "observed_at": (now - timedelta(minutes=3-i)).isoformat(),
         "event_type": "focus_span", "app": "Invoice Editor", "window_title": "Prepare invoice"}
        for i in range(3)
    ])
    set_retention_policy(GatewayDB(os.environ['OWG_GATEWAY_DATABASE_URL']), 'oauth-sub:test-person', 1)
    since = (now - timedelta(days=3)).isoformat()
    changed = (now - timedelta(days=2)).isoformat()
    token = mint()

    def call(name, **kwargs):
        return rpc(client, token, 'tools/call', {'name': name, 'arguments': kwargs}).json()['result']

    trace = call('get_workflow_trace', since=since, limit=1)['structuredContent']
    trace2 = call('get_workflow_trace', since=since, limit=1, cursor=trace['next_cursor'])['structuredContent']
    assert trace['rows'][0]['event_id'] != trace2['rows'][0]['event_id']
    assert call('get_workflow_trace', since=changed, cursor=trace['next_cursor']).get('isError') is True
    goal_args = {'goal': 'prepare invoice', 'incremental': True, 'event_limit': 1}
    first = call('get_goal_context', **goal_args, since=since)['structuredContent']
    goal_cursor = first['incremental_page']['next_cursor']
    second = call('get_goal_context', **goal_args, since=since, cursor=goal_cursor)['structuredContent']
    assert first['examples'][0]['anchor_event_id'] != second['examples'][0]['anchor_event_id']
    assert call('get_goal_context', **goal_args, since=changed, cursor=goal_cursor).get('isError') is True
