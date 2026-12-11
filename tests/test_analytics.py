from collections import Counter

from collector.privacy import should_exclude, title_for_mode


def test_privacy_exclusions():
    assert should_exclude("1Password", "Vault", ["1Password"], [])
    assert should_exclude("Chrome", "Private customer password", [], ["password"])
    assert not should_exclude("Excel", "Quarterly plan", ["1Password"], ["password"])


def test_title_modes():
    assert title_for_mode("Secret", "none") == ""
    assert title_for_mode("Secret", "full") == "Secret"
    assert title_for_mode("Secret", "hash") != "Secret"


def test_browser_titles_become_distinct_workflow_steps(monkeypatch):
    from server import analytics
    sample = [
        {"session_id":"s1","observed_at":"2026-01-01T00:00:00Z","app":"Google Chrome","window_title":"Gmail - Inbox","duration_seconds":10},
        {"session_id":"s1","observed_at":"2026-01-01T00:00:10Z","app":"Google Chrome","window_title":"Salesforce","duration_seconds":12},
        {"session_id":"s1","observed_at":"2026-01-01T00:00:22Z","app":"Google Chrome","window_title":"Google Sheets","duration_seconds":15},
        {"session_id":"s1","observed_at":"2026-01-01T00:00:37Z","app":"Google Chrome","window_title":"Gmail - Inbox","duration_seconds":8},
        {"session_id":"s1","observed_at":"2026-01-01T00:00:45Z","app":"Google Chrome","window_title":"Salesforce","duration_seconds":9},
        {"session_id":"s1","observed_at":"2026-01-01T00:00:54Z","app":"Google Chrome","window_title":"Google Sheets","duration_seconds":11},
    ]
    monkeypatch.setattr(analytics, "_event_rows", lambda limit=10000, since=None: sample)
    out = analytics.summary()
    assert out["transitions"][0]["from"].startswith("Google Chrome · ")
    assert any("Salesforce" in x["to"] for x in out["transitions"])
    assert any(len(x["sequence"]) == 3 and x["count"] >= 2 for x in out["frequent_sequences"])


def test_screen_interactions_are_counted_separately(monkeypatch):
    from server import analytics
    sample = [
        {"session_id":"s1","observed_at":"2026-01-01T00:00:00Z","app":"Safari","window_title":"CRM","event_type":"focus_span","duration_seconds":10,"metadata":{}},
        {"session_id":"s1","observed_at":"2026-01-01T00:00:03Z","app":"Safari","window_title":"CRM","event_type":"screen_click","duration_seconds":0,"metadata":{"action":"click","target":{"role":"AXButton","title":"Save"}}},
        {"session_id":"s1","observed_at":"2026-01-01T00:00:04Z","app":"Safari","window_title":"CRM","event_type":"screen_scroll","duration_seconds":0,"metadata":{"action":"scroll"}},
    ]
    monkeypatch.setattr(analytics, "_event_rows", lambda limit=10000, since=None: sample)
    out = analytics.summary()
    assert out["focus_events"] == 1
    assert out["screen_interactions"] == 2
    assert out["recent_interactions"][0]["action"] == "scroll"
    assert any("Save" in x["label"] for x in out["recent_interactions"])


def test_effort_is_split_by_browser_work_surface(monkeypatch):
    from server import analytics
    sample = [
        {"session_id":"s1","observed_at":"2026-01-01T00:00:00Z","app":"Google Chrome","window_title":"Inbox - Gmail","event_type":"focus_span","duration_seconds":30,"metadata":{"activity":{"engaged_seconds":25,"idle_seconds":5,"active_input_seconds":10,"keypress_count":20,"click_count":2,"scroll_count":1}}},
        {"session_id":"s1","observed_at":"2026-01-01T00:00:30Z","app":"Google Chrome","window_title":"Project plan - Google Docs","event_type":"focus_span","duration_seconds":45,"metadata":{"activity":{"engaged_seconds":40,"idle_seconds":5,"active_input_seconds":20,"keypress_count":120,"click_count":3,"scroll_count":2}}},
        {"session_id":"s1","observed_at":"2026-01-01T00:01:15Z","app":"Google Chrome","window_title":"Lovable","event_type":"focus_span","duration_seconds":20,"metadata":{"activity":{"engaged_seconds":18,"idle_seconds":2,"active_input_seconds":8,"keypress_count":50,"click_count":4,"scroll_count":0}}},
    ]
    monkeypatch.setattr(analytics, "_event_rows", lambda limit=10000, since=None: sample)
    out = analytics.summary()
    surfaces = {x["surface"]: x for x in out["surfaces"]}
    assert surfaces["Gmail"]["keypress_count"] == 20
    assert surfaces["Google Docs"]["keypress_count"] == 120
    assert surfaces["Lovable"]["keypress_count"] == 50
    assert all(x["container_app"] == "Google Chrome" for x in surfaces.values())
    assert out["apps"][0]["app"] == "Google Chrome"
    assert out["apps"][0]["keypress_count"] == 190


def test_effort_uses_browser_hostname_when_available(monkeypatch):
    from server import analytics
    sample = [
        {"session_id":"s1","observed_at":"2026-01-01T00:00:00Z","app":"Google Chrome","window_title":"Untitled spreadsheet","event_type":"focus_span","duration_seconds":20,"metadata":{"activity":{"engaged_seconds":19,"keypress_count":40}}},
        {"session_id":"s1","observed_at":"2026-01-01T00:00:00.200Z","app":"Google Chrome","window_title":"Untitled spreadsheet","event_type":"browser_tab_activated","duration_seconds":0,"metadata":{"action":"tab_activated","page":{"hostname":"docs.google.com","pathname":"/spreadsheets/d/abc","title":"Untitled spreadsheet"},"target":{}}},
    ]
    monkeypatch.setattr(analytics, "_event_rows", lambda limit=10000, since=None: sample)
    out = analytics.summary()
    assert out["surfaces"][0]["surface"] == "Google Sheets"
    assert out["surfaces"][0]["keypress_count"] == 40


def test_friendly_browser_surface_uses_shared_product_and_hostname_identity():
    from server.analytics import _friendly_browser_surface

    assert _friendly_browser_surface("acme.zendesk.com") == "Zendesk"
    assert _friendly_browser_surface(
        "acme.atlassian.net",
        "/jira/software/c/projects/OPS",
        "",
    ) == "Jira"
    assert _friendly_browser_surface("pricing.internal.acme.se") == "pricing.internal.acme.se"


def test_indexed_browser_attribution_matches_legacy_sorted_session_rules(monkeypatch):
    from datetime import datetime, timedelta, timezone
    import random
    from server import analytics

    base = datetime(2026,1,1,tzinfo=timezone.utc)
    rng = random.Random(1663)
    raw = []
    for i in range(1000):
        at = base+timedelta(seconds=rng.randrange(2000)/10)
        raw.append({"event_type":"browser_click","session_id":f"s{i%3}",
                    "observed_at":at.astimezone(timezone(timedelta(hours=(i%3)*2))).isoformat(),
                    "metadata":{"page":{"hostname":f"host-{i}.example","title":f"title-{i%5}"}}})
    rng.shuffle(raw)
    sessions = analytics._browser_context_by_session(raw)
    monkeypatch.setattr(analytics,"_friendly_browser_surface",lambda host,path,title:host)
    monkeypatch.setattr(analytics,"_surface_from_title",lambda title:"fallback:"+title)

    for i in range(1000):
        start = base+timedelta(seconds=rng.randrange(2600)/10)
        event = {"session_id":f"s{i%4}","app":"Google Chrome",
                 "observed_at":start.isoformat(),"duration_seconds":rng.randrange(100)/10,
                 "window_title":f"title-{rng.randrange(8)}" if i%2 else ""}
        stamp = start.timestamp()
        end = stamp+event["duration_seconds"]
        candidates = sessions.get(event["session_id"],[])
        inside = [(ts,p) for ts,p in candidates if stamp-1<=ts<=end+.75]
        if inside:
            matched = [x for x in inside if x[1]["title"].lower()==event["window_title"].lower()
                       and event["window_title"]]
            expected = (matched[0] if matched else inside[0])[1]["hostname"]
        else:
            prior = [(ts,p) for ts,p in candidates if ts<=stamp and stamp-ts<=8]
            expected = prior[-1][1]["hostname"] if prior else "fallback:"+event["window_title"]
        assert analytics._effort_surface(event,sessions)==(expected,"Google Chrome")


def test_browser_attribution_seeks_without_scanning_unrelated_history(monkeypatch):
    from datetime import datetime, timedelta, timezone
    from server import analytics

    class IndexedOnly(list):
        def __iter__(self):
            raise AssertionError("Browser surface lookup scanned entire session")
    base = datetime(2026,1,1,tzinfo=timezone.utc)
    stamp = base.timestamp()
    candidates = IndexedOnly([(stamp+i,{"hostname":str(i),"title":"same"})
                              for i in range(10000)])
    monkeypatch.setattr(analytics,"_friendly_browser_surface",lambda host,path,title:host)
    focus = {"app":"Google Chrome","session_id":"s","window_title":"same",
             "observed_at":(base+timedelta(seconds=5000)).isoformat(),"duration_seconds":2}
    assert analytics._effort_surface(focus,{"s":candidates})==("4999","Google Chrome")
    focus["observed_at"]=(base+timedelta(seconds=10003)).isoformat()
    assert analytics._effort_surface(focus,{"s":candidates})==("9999","Google Chrome")


def test_indexed_browser_attribution_nan_duration_cannot_select_future_observations(monkeypatch):
    from datetime import datetime, timezone
    from server import analytics
    stamp = datetime(2026,1,1,tzinfo=timezone.utc).timestamp()
    candidates = [(stamp-3,{"hostname":"prior.example","title":"old"}),
                  (stamp+3,{"hostname":"future.example","title":"match"})]
    monkeypatch.setattr(analytics,"_friendly_browser_surface",lambda host,path,title:host)
    focus = {"app":"Google Chrome","session_id":"s","window_title":"match",
             "observed_at":"2026-01-01T00:00:00Z","duration_seconds":float("nan")}
    assert analytics._effort_surface(focus,{"s":candidates})==("prior.example","Google Chrome")
