from __future__ import annotations


def test_url_reference_parser_keeps_real_id_only_in_local_lookup(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    monkeypatch.setenv("WORKFLOW_OBSERVER_AUTH_DIR", str(tmp_path / "auth"))
    from resource_references import resource_reference_from_url
    from server.local_reference_lookup import resolve_resource_reference

    ref = resource_reference_from_url(
        "https://github.com/KAVentures/openworkgraph/pull/123?token=SECRET#frag",
        include_locator=False,
        remember_locator=True,
    )
    assert ref
    assert ref["provider"] == "github"
    assert ref["resource_kind"] == "pull_request"
    assert ref["host"] == "github.com"
    assert ref["resource_ref"].startswith("owg:r:")
    assert "resolver_locator" not in ref
    resolved = resolve_resource_reference(ref["resource_ref"])
    assert resolved["resolver_locator"] == "KAVentures/openworkgraph/pull/123"
    blob = (tmp_path / ".local_reference_lookup.json").read_text(encoding="utf-8")
    assert "SECRET" not in blob
    assert "#frag" not in blob


def test_file_reference_has_path_hash_and_no_contents(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path / "data"))
    from collector.business_context import _file_reference
    from server.local_reference_lookup import resolve_file_reference

    document = tmp_path / "one" / "Bank_A_Rates_Oct.xlsx"
    document.parent.mkdir()
    document.write_bytes(b"rate-sheet-test")
    ref = _file_reference(str(document))
    assert ref
    assert ref["path"] == str(document.resolve())
    assert len(ref["sha256"]) == 64
    assert ref["contents_stored"] is False
    stored = resolve_file_reference(ref["file_ref"])
    assert stored["path"] == str(document.resolve())
    assert stored["sha256"] == ref["sha256"]


def test_same_filename_in_two_folders_produces_distinct_file_refs(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path / "data"))
    from collector.business_context import _file_reference

    refs = []
    for folder in ("a", "b"):
        document = tmp_path / folder / "Rates.xlsx"
        document.parent.mkdir()
        document.write_bytes(b"same bytes")
        refs.append(_file_reference(str(document)))
    assert refs[0]["path"] != refs[1]["path"]
    assert refs[0]["file_ref"] != refs[1]["file_ref"]


def test_google_and_salesforce_ids_parse_without_query_strings(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    monkeypatch.setenv("WORKFLOW_OBSERVER_AUTH_DIR", str(tmp_path / "auth"))
    from resource_references import resource_reference_from_url
    from server.local_reference_lookup import resolve_resource_reference

    urls = [
        (
            "https://docs.google.com/spreadsheets/d/1ABCdefghijkLMNOP/edit?gid=123",
            "spreadsheet:1ABCdefghijkLMNOP",
        ),
        (
            "https://acme.my.salesforce.com/lightning/r/Opportunity/006ABCDEF123456/view?x=secret",
            "Opportunity:006ABCDEF123456",
        ),
    ]
    for url, locator in urls:
        ref = resource_reference_from_url(url, remember_locator=True)
        assert ref and "resolver_locator" not in ref
        assert resolve_resource_reference(ref["resource_ref"])["resolver_locator"] == locator


def test_compact_trace_row_exposes_hostname():
    from mcp_server.compact_hardening import _compact_trace_row

    row = _compact_trace_row({
        "event_id": "e1",
        "observed_at": "2026-10-03T10:00:00+00:00",
        "app": "Google Chrome",
        "event_type": "focus_span",
        "page_host": "example.com",
    })
    assert row["page_host"] == "example.com"


def test_macos_browser_detail_uses_extension_without_native_queries(monkeypatch):
    from collector import business_context
    import subprocess

    def forbidden(*args, **kwargs):
        raise AssertionError("browser context attempted a process or native lookup")
    monkeypatch.setattr(business_context.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(business_context, "_mac_ax_document", forbidden)
    monkeypatch.setattr(subprocess, "run", forbidden)
    business_context._CACHE.clear()
    for app in ("Safari", "Google Chrome", "Firefox"):
        for title in ("Invoice Acme Q4", "Private Browsing", "Incognito"):
            assert business_context.capture_business_context(app, title) == {}


def test_native_document_file_uri_is_local_and_portable(tmp_path):
    from collector.business_context import _file_path_from_document

    # pathlib.as_uri() uses /C:/... on Windows and /... on macOS/Linux.
    # The Accessibility mock runs on the CI host OS, not just macOS.
    document = tmp_path / "Invoice Q4 #1.xlsx"
    document.write_bytes(b"synthetic work document")
    assert _file_path_from_document(document.as_uri()) == str(document)
    assert _file_path_from_document(str(document)) == str(document)
    assert _file_path_from_document("file://remote-host/shared/document.xlsx") == ""
    assert _file_path_from_document(document.as_uri() + "?auth=private") == ""
    assert _file_path_from_document(document.as_uri() + "#fragment") == ""


def test_macos_native_document_reference_needs_only_accessibility(tmp_path, monkeypatch):
    import sys
    import types
    import subprocess
    from collector import business_context

    document = tmp_path / "Invoice Acme Q4.xlsx"
    document.write_bytes(b"synthetic work document")
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path/'data'))
    monkeypatch.setenv("WORKFLOW_OBSERVER_AUTH_DIR", str(tmp_path/'auth'))
    calls = []
    def attribute(obj, key, unused):
        calls.append(key)
        return (0, {'AXFocusedWindow':'focused-window','AXTitle':'Invoice Acme Q4','AXDocument':document.as_uri()}[key])
    monkeypatch.setitem(sys.modules, 'AppKit', types.SimpleNamespace(
        NSWorkspace=types.SimpleNamespace(sharedWorkspace=lambda: types.SimpleNamespace(
            frontmostApplication=lambda: types.SimpleNamespace(processIdentifier=lambda: 42,
                localizedName=lambda: 'Microsoft Excel')))))
    ax = types.SimpleNamespace(AXIsProcessTrusted=lambda: True,
                              AXUIElementCreateApplication=lambda pid: ('app',pid),
                              AXUIElementCopyAttributeValue=attribute)
    monkeypatch.setitem(sys.modules, 'ApplicationServices', ax)
    monkeypatch.setattr(business_context.platform, 'system', lambda: 'Darwin')
    def forbidden(*args, **kwargs):
        raise AssertionError('native document lookup spawned a child process')
    monkeypatch.setattr(subprocess, 'run', forbidden)
    business_context._CACHE.clear()
    captured=business_context.capture_business_context('Microsoft Excel','Invoice Acme Q4')
    assert captured['file_reference']['path'] == str(document.resolve())
    assert captured['file_reference']['contents_stored'] is False
    assert calls == ['AXFocusedWindow', 'AXTitle', 'AXDocument', 'AXFocusedWindow', 'AXTitle']
    ax.AXIsProcessTrusted=lambda: False
    calls.clear(); business_context._CACHE.clear()
    assert business_context.capture_business_context('Microsoft Excel','Invoice Acme Q4') == {}
    assert not calls
    # macOS Outlook selection is deliberately unsupported without Automation;
    # ordinary title capture remains in collector.platform.
    business_context._CACHE.clear()
    assert business_context.capture_business_context('Microsoft Outlook','Inbox') == {}


def test_browser_reference_extension_explicitly_skips_incognito_tabs():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    source = (
        root / "browser_extension" / "resource_reference_enrichment.js"
    ).read_text(encoding="utf-8")
    assert "if (!captureAllowed(epoch) || currentTab?.incognito) return;" in source
    assert "if (!captureAllowed(epoch) || tab?.incognito) return;" in source


def test_local_reference_lookup_can_forget_resolvers(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    monkeypatch.setenv("WORKFLOW_OBSERVER_AUTH_DIR", str(tmp_path / "auth"))

    from resource_references import resource_reference_from_url
    from server.local_reference_lookup import (
        forget_references,
        resolve_resource_reference,
    )

    ref = resource_reference_from_url(
        "https://github.com/KAVentures/openworkgraph/pull/321",
        remember_locator=True,
    )
    assert ref
    token = ref["resource_ref"]
    assert resolve_resource_reference(token)
    assert forget_references({token}) == 1
    assert resolve_resource_reference(token) is None


def test_file_fingerprint_rejects_replacement_between_stat_and_open(tmp_path, monkeypatch):
    from collector import business_context
    import os

    document = tmp_path / "report.xlsx"
    replacement = tmp_path / "replacement.xlsx"
    document.write_bytes(b"first")
    replacement.write_bytes(b"other")
    original_open = os.open
    real = document.resolve()
    observed = []

    def replace_before_open(path, flags, *args, **kwargs):
        if str(path) == str(real):
            os.replace(replacement, document)
        return original_open(path, flags, *args, **kwargs)

    monkeypatch.setattr(business_context, "remember_file_reference", lambda *a, **kw: observed.append(kw))
    business_context._FILE_HASH_CACHE.clear()
    monkeypatch.setattr(business_context.os, "open", replace_before_open)
    assert business_context._file_reference(str(document)) is None
    assert observed == []


def test_file_fingerprint_rejects_inplace_mutation_during_read(tmp_path, monkeypatch):
    from collector import business_context
    import os

    document = tmp_path / "report.xlsx"
    document.write_bytes(b"x" * (1024 * 1024 + 8))
    original_read = os.read
    observed = []
    calls = 0

    def mutate_after_read(fd, size):
        nonlocal calls
        chunk = original_read(fd, size)
        if calls == 0:
            with document.open("ab") as handle:
                handle.write(b"changed")
        calls += 1
        return chunk

    business_context._FILE_HASH_CACHE.clear()
    monkeypatch.setattr(business_context, "remember_file_reference", lambda *a, **kw: observed.append(kw))
    monkeypatch.setattr(business_context.os, "read", mutate_after_read)
    assert business_context._file_reference(str(document)) is None
    assert observed == []
    assert not business_context._FILE_HASH_CACHE


def test_same_size_timestamp_replacement_invalidates_fingerprint_cache(tmp_path, monkeypatch):
    from collector import business_context
    import hashlib
    import os

    document = tmp_path / "report.xlsx"
    document.write_bytes(b"first")
    business_context._FILE_HASH_CACHE.clear()
    monkeypatch.setattr(business_context, "remember_file_reference", lambda *a, **kw: None)
    first = business_context._file_reference(str(document))
    old = document.stat()
    replacement = tmp_path / "replacement.xlsx"
    replacement.write_bytes(b"other")
    os.utime(replacement, ns=(old.st_atime_ns, old.st_mtime_ns))
    os.replace(replacement, document)
    second = business_context._file_reference(str(document))
    assert first and second
    assert first["file_ref"] == second["file_ref"]
    assert first["sha256"] == hashlib.sha256(b"first").hexdigest()
    assert second["sha256"] == hashlib.sha256(b"other").hexdigest()


def test_native_same_title_documents_are_observed_independently(tmp_path, monkeypatch):
    from collector import business_context
    import hashlib

    first = tmp_path / "first" / "report.xlsx"
    second = tmp_path / "second" / "report.xlsx"
    for path, body in [(first, b"one"), (second, b"two")]:
        path.parent.mkdir()
        path.write_bytes(body)
    pointers = iter([str(first), str(second), ""])
    monkeypatch.setattr(business_context.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(business_context, "_mac_ax_document", lambda *_: next(pointers))
    monkeypatch.setattr(business_context, "remember_file_reference", lambda *a, **kw: None)
    business_context._CACHE.clear()
    business_context._FILE_HASH_CACHE.clear()
    for path, body in [(first, b"one"), (second, b"two")]:
        value = business_context.capture_business_context("Microsoft Excel", "report.xlsx")
        assert value["file_reference"]["path"] == str(path.resolve())
        assert value["file_reference"]["sha256"] == hashlib.sha256(body).hexdigest()
    assert business_context.capture_business_context("Microsoft Excel", "report.xlsx") == {}


def test_file_reference_rejects_explicit_network_paths_without_stat(tmp_path, monkeypatch):
    from collector import business_context

    def forbidden(*args, **kwargs):
        raise AssertionError("Explicit network path must not be resolved or opened")

    monkeypatch.setattr(business_context.Path, "resolve", forbidden)
    assert business_context._file_reference("//remote-host/share/report.xlsx") is None
    assert business_context._file_reference(r"\\remote-host\share\report.xlsx") is None


def test_file_version_cache_is_bounded_and_reuses_stable_bytes(tmp_path, monkeypatch):
    from collector import business_context
    import os

    business_context._FILE_HASH_CACHE.clear()
    monkeypatch.setattr(business_context, "remember_file_reference", lambda *a, **kw: None)
    for i in range(40):
        document = tmp_path / f"report-{i}.xlsx"
        document.write_bytes(str(i).encode("ascii"))
        assert business_context._file_reference(str(document))
    assert len(business_context._FILE_HASH_CACHE) == 32
    last = tmp_path / "report-39.xlsx"
    def forbidden(*args, **kwargs):
        raise AssertionError("Stable bytes should be cached")
    monkeypatch.setattr(business_context.os, "open", forbidden)
    assert business_context._file_reference(str(last))


def _document_state(title="report.xlsx", ref="", *, fingerprint="a"*64, excluded=False):
    from collector.boundaries import document_key
    return {"app": "Microsoft Excel", "window_title": title, "document_key": document_key(title),
            "excluded": excluded, "business_context": {"file_reference": {
                "file_ref": ref, "sha256": fingerprint}} if ref else {}}


def test_file_identity_separates_same_title_documents_and_not_new_versions():
    from collector.boundaries import document_boundary_candidate

    first, second = "owg:f:"+"1"*24, "owg:f:"+"2"*24
    old = _document_state(ref=first)
    assert document_boundary_candidate(old, _document_state(ref=second)) == (
        ("file", second), "document_change")
    assert document_boundary_candidate(old, _document_state(ref=first, fingerprint="b"*64)) is None
    assert document_boundary_candidate(old, _document_state("report.xlsx — Edited", ref=first)) is None


def test_reference_coverage_boundaries_do_not_assert_a_new_document():
    from collector.boundaries import document_boundary_candidate

    ref = "owg:f:"+"1"*24
    unknown = _document_state()
    observed = _document_state(ref=ref)
    assert document_boundary_candidate(unknown, observed) == (("file", ref), "document_reference_observed")
    assert document_boundary_candidate(observed, unknown) == (
        ("reference_unavailable", "report.xlsx"), "document_reference_unavailable")
    assert document_boundary_candidate(unknown, unknown) is None
    assert document_boundary_candidate(observed, _document_state(ref="untrusted label")) == (
        ("reference_unavailable", "report.xlsx"), "document_reference_unavailable")


def test_title_only_legacy_document_boundaries_and_exclusions_are_preserved():
    from collector.boundaries import document_boundary_candidate

    old = _document_state()
    assert document_boundary_candidate(old, _document_state("Other.xlsx")) == (
        ("title", "other.xlsx"), "document_change")
    assert document_boundary_candidate(old, _document_state("")) is None
    assert document_boundary_candidate(old, _document_state("Other.xlsx", excluded=True)) is None
    assert document_boundary_candidate(_document_state(excluded=True), old) is None


def test_explicit_application_only_and_hidden_title_modes_do_not_track_document_boundaries():
    from collector.main import _document_tracking

    state = _document_state(ref="owg:f:"+"1"*24)
    assert _document_tracking(state, {"change_detection": "application_and_document"})
    assert _document_tracking(state, {"change_detection": "application"})
    for mode in ("application_only", "application_and_title"):
        assert not _document_tracking(state, {"change_detection": mode})
    assert not _document_tracking(state, {"window_title_mode": "none"})
    assert not _document_tracking(dict(state, excluded=True), {})
    assert not _document_tracking(dict(state, app="Google Chrome"), {})


def test_macos_document_lookup_refuses_foreground_mismatch_before_reading_pointer(monkeypatch):
    import sys
    import types
    from collector import business_context

    calls = []
    current = types.SimpleNamespace(processIdentifier=lambda: 42, localizedName=lambda: "Other App")
    monkeypatch.setitem(sys.modules, "AppKit", types.SimpleNamespace(
        NSWorkspace=types.SimpleNamespace(sharedWorkspace=lambda: types.SimpleNamespace(
            frontmostApplication=lambda: current))))
    monkeypatch.setitem(sys.modules, "ApplicationServices", types.SimpleNamespace(
        AXIsProcessTrusted=lambda: True,
        AXUIElementCreateApplication=lambda pid: calls.append(pid)))
    assert business_context._mac_ax_document("Microsoft Excel", "report.xlsx") == ""
    assert not calls


def test_macos_document_lookup_rejects_late_focus_or_title_change(monkeypatch):
    import sys
    import types
    from collector import business_context

    for changed in ("process", "window", "title", "initial_title"):
        calls = []
        first = types.SimpleNamespace(processIdentifier=lambda: 42, localizedName=lambda: "Microsoft Excel")
        second = types.SimpleNamespace(processIdentifier=lambda: 43, localizedName=lambda: "Other App")
        foreground = iter([first, second if changed == "process" else first])
        windows = iter(["first", "second" if changed == "window" else "first"])
        titles = iter(["other" if changed == "initial_title" else "report.xlsx",
                       "other" if changed == "title" else "report.xlsx"])
        def attribute(obj, key, unused):
            calls.append(key)
            if key == "AXFocusedWindow":
                return 0, next(windows)
            if key == "AXTitle":
                return 0, next(titles)
            return 0, "file:///synthetic/report.xlsx"
        monkeypatch.setitem(sys.modules, "AppKit", types.SimpleNamespace(
            NSWorkspace=types.SimpleNamespace(sharedWorkspace=lambda: types.SimpleNamespace(
                frontmostApplication=lambda: next(foreground)))))
        monkeypatch.setitem(sys.modules, "ApplicationServices", types.SimpleNamespace(
            AXIsProcessTrusted=lambda: True, AXUIElementCreateApplication=lambda pid: ("app", pid),
            AXUIElementCopyAttributeValue=attribute))
        assert business_context._mac_ax_document("Microsoft Excel", "report.xlsx") == ""
        assert ("AXDocument" in calls) is (changed != "initial_title")


def test_resolver_coalesces_identical_observations_but_refreshes_changes_and_deletions(tmp_path, monkeypatch):
    from server import local_reference_lookup as lookup

    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    actual_write = lookup._write
    writes = []
    def count_write(value):
        writes.append(1)
        actual_write(value)
    monkeypatch.setattr(lookup, "_write", count_write)

    file_ref = "owg:f:"+"1"*24
    resource_ref = {"resource_ref":"owg:r:"+"2"*32, "provider":"github",
                    "resource_kind":"issue", "host":"github.com"}
    def remember_file(digest="a"*64):
        lookup.remember_file_reference(file_ref, path=str(tmp_path/"report.xlsx"),
                                       sha256=digest, size=1, mtime_ns=1)
    for _ in range(50):
        remember_file()
        lookup.remember_resource_reference(resource_ref,"example/repo/issues/1")
    assert len(writes)==2
    assert lookup.resolve_file_reference(file_ref)["sha256"]=="a"*64
    remember_file("b"*64)
    assert len(writes)==3
    assert lookup.resolve_file_reference(file_ref)["sha256"]=="b"*64
    lookup.remember_resource_reference(resource_ref,"example/repo/issues/2")
    assert len(writes)==4
    assert lookup.resolve_resource_reference(resource_ref["resource_ref"])["resolver_locator"]=="example/repo/issues/2"
    assert lookup.forget_references({file_ref,resource_ref["resource_ref"]})==2
    assert lookup.resolve_file_reference(file_ref) is None
    assert lookup.resolve_resource_reference(resource_ref["resource_ref"]) is None
    remember_file("b"*64)
    lookup.remember_resource_reference(resource_ref,"example/repo/issues/2")
    assert len(writes)==7


def test_resolver_unchanged_entries_refresh_after_interval_or_invalid_timestamp(tmp_path, monkeypatch):
    from datetime import datetime, timedelta, timezone
    from server import local_reference_lookup as lookup

    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    ref="owg:f:"+"3"*24
    def remember():
        lookup.remember_file_reference(ref,path=str(tmp_path/"report.xlsx"),sha256="c"*64,size=1,mtime_ns=1)
    remember()
    for timestamp in (
        (datetime.now(timezone.utc)-timedelta(seconds=lookup._REFRESH_SECONDS+1)).isoformat(),
        (datetime.now(timezone.utc)+timedelta(days=1)).isoformat(),
        "invalid",
    ):
        state=lookup._read()
        state["files"][ref]["updated_at"]=timestamp
        lookup._write(state)
        remember()
        result=lookup.resolve_file_reference(ref)
        assert result["updated_at"]!=timestamp
        assert result["sha256"]=="c"*64


def test_resolver_concurrent_process_writes_do_not_lose_disjoint_observations(tmp_path, monkeypatch):
    import os
    from pathlib import Path
    import subprocess
    import sys
    from server import local_reference_lookup as lookup

    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    root=Path(__file__).resolve().parents[1]
    code=r"""
import sys,time
from server import local_reference_lookup as lookup
lookup._REMEMBER_LOCK_SECONDS=5
read=lookup._read
def slow_read():
    value=read()
    time.sleep(.015)
    return value
lookup._read=slow_read
offset=int(sys.argv[1])
for i in range(offset,offset+12):
    lookup.remember_file_reference("owg:f:"+format(i,"024x"),path="/synthetic/"+str(i),
        sha256="a"*64,size=1,mtime_ns=1)
    lookup.remember_resource_reference({"resource_ref":"owg:r:"+format(i,"032x"),
        "provider":"github","resource_kind":"issue","host":"github.com"},"example/repo/issues/"+str(i))
"""
    children=[]
    try:
        for offset in (1,13):
            children.append(subprocess.Popen([sys.executable,"-c",code,str(offset)],cwd=root,
                env=os.environ.copy(),stdout=subprocess.PIPE,stderr=subprocess.PIPE))
        for child in children:
            out,err=child.communicate(timeout=30)
            assert child.returncode==0,(out,err)
    finally:
        for child in children:
            if child.poll() is None:
                child.kill()
                child.communicate()
    state=lookup._read()
    assert set(state["files"])=={"owg:f:"+format(i,"024x") for i in range(1,25)}
    assert set(state["resources"])=={"owg:r:"+format(i,"032x") for i in range(1,25)}


def test_resolver_contention_is_best_effort_for_enrichment_but_explicit_for_deletion(tmp_path, monkeypatch):
    import os
    from pathlib import Path
    import subprocess
    import sys
    import time
    import pytest
    from server import local_reference_lookup as lookup

    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    monkeypatch.setattr(lookup,"_REMEMBER_LOCK_SECONDS",.05)
    monkeypatch.setattr(lookup,"_FORGET_LOCK_SECONDS",.05)
    existing="owg:f:"+"1"*24
    new="owg:f:"+"2"*24
    def remember(ref):
        lookup.remember_file_reference(ref,path="/synthetic/report.xlsx",sha256="a"*64,size=1,mtime_ns=1)
    remember(existing)
    marker=tmp_path/"held"
    code=r"""
import sys
from pathlib import Path
from server import local_reference_lookup as lookup
with lookup._mutation_lock(5):
    Path(sys.argv[1]).touch()
    sys.stdin.buffer.read(1)
"""
    child=subprocess.Popen([sys.executable,"-c",code,str(marker)],
        cwd=Path(__file__).resolve().parents[1],env=os.environ.copy(),stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    try:
        deadline=time.monotonic()+10
        while not marker.exists() and child.poll() is None and time.monotonic()<deadline:
            time.sleep(.01)
        assert marker.exists()
        remember(new)
        assert lookup.resolve_file_reference(new) is None
        with pytest.raises(TimeoutError,match="mutation lock unavailable"):
            lookup.forget_references({existing})
        assert lookup.resolve_file_reference(existing)
        out,err=child.communicate(input=b"x",timeout=10)
        assert child.returncode==0,(out,err)
    finally:
        if child.poll() is None:
            child.kill()
            child.communicate()
    remember(new)
    assert lookup.resolve_file_reference(new)
    assert lookup.forget_references({existing})==1
    assert lookup.resolve_file_reference(existing) is None


def test_resolver_thread_contention_uses_same_bounded_wait(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    import pytest
    from server import local_reference_lookup as lookup

    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA",str(tmp_path))
    monkeypatch.setattr(lookup,"_REMEMBER_LOCK_SECONDS",.05)
    monkeypatch.setattr(lookup,"_FORGET_LOCK_SECONDS",.05)
    entered,release=Event(),Event()
    ref="owg:f:"+"1"*24
    def hold():
        with lookup._mutation_lock(1):
            entered.set()
            assert release.wait(5)
    def remember():
        lookup.remember_file_reference(ref,path="/synthetic/report.xlsx",sha256="a"*64,size=1,mtime_ns=1)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future=pool.submit(hold)
        try:
            assert entered.wait(5)
            remember()
            assert lookup.resolve_file_reference(ref) is None
            with pytest.raises(TimeoutError):
                lookup.forget_references({ref})
        finally:
            release.set()
        future.result(timeout=5)
    remember()
    assert lookup.resolve_file_reference(ref)
    assert lookup.forget_references({ref})==1
