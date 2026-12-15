"""Reference-only metadata projection rejects ambiguous and fabricated identities."""
from __future__ import annotations

import json
import sqlite3

import pytest

from server.recent_resource_references import reference_tail, sanitized_pointers

REF = "owg:r:" + "a" * 32
FILE = "owg:f:" + "b" * 24
AT = "2026-10-14T10:00:00Z"


@pytest.mark.parametrize("value", [12, True, [], {}, "a" * 120 + "/private", "a" * 121,
                                  "github\n", "github ", "https://private/path", "secret?token"])
def test_malformed_hint_does_not_become_a_valid_prefix(value):
    meta = {"resource_reference": {"resource_ref": REF, "provider": value, "resource_kind": "issue"}}
    assert sanitized_pointers(json.dumps(meta)) == {
        "resource_reference": {"resource_ref": REF, "resource_kind": "issue"},
    }


@pytest.mark.parametrize("metadata", [
    None, 123, b'{}', [], "", "{", '[]', "null",
    "[" * 2000 + "0" + "]" * 2000,
    '{"resource_reference":{"resource_ref":"a","resource_ref":"' + REF + '"}}',
    '{"resource_reference":{"resource_ref":"' + REF + '","provider":"github","provider":"jira"}}',
    '{"resource_reference":{"resource_ref":"' + REF + '"},"resource_reference":{}}',
    '{"resource_reference":{"resource_ref":"' + REF + '"},"other":{"x":1,"x":2}}',
])
def test_ambiguous_or_malformed_metadata_never_supplies_a_pointer(metadata):
    assert sanitized_pointers(metadata) == {}


@pytest.mark.parametrize("value", [True, 123, [REF], {"ref": REF}, REF + "\n", " " + REF, REF + "suffix"])
def test_invalid_resource_identity_does_not_hide_independent_valid_file(value):
    raw = json.dumps({
        "resource_reference": {"resource_ref": value},
        "file_reference": {"file_ref": FILE, "path": "/private/file"},
    })
    assert sanitized_pointers(raw) == {"file_reference": {"file_ref": FILE}}


@pytest.mark.parametrize("value", [None, "", 42, "a b", "a\tb", "a\nb", "a\0b", "a\x7fb", "a" * 201])
def test_bad_event_id_keeps_observation_without_creating_a_citation(value):
    # No TEXT affinity on event_id: ensure a nonstring stored value is not
    # coerced by SQLite before the projection can validate it.
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE events(id INTEGER PRIMARY KEY, event_id, observed_at TEXT, metadata_json TEXT)")
    conn.execute("INSERT INTO events VALUES(1,?,?,?)",
                 (value, AT, json.dumps({"resource_reference": {"resource_ref": REF}})))
    result = reference_tail(conn, lease={"mode": "all_saved"})
    assert result["returned"] == 1
    assert result["recent_evidence"][0]["event_id"] == ""
    assert result["reference_rows_without_exact_event_id"] == 1
    assert result["distinct_references_returned"] == 1
    conn.close()


def test_malformed_rows_do_not_abort_scan_or_pollute_valid_pointer_projection():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE events(id INTEGER PRIMARY KEY, event_id TEXT, observed_at TEXT, metadata_json TEXT)")
    valid = json.dumps({
        "resource_reference": {"resource_ref": REF, "provider": "github", "resource_kind": "issue",
                               "host": "github.com", "resolution": "observed", "resolver_locator": "private"},
        "file_reference": {"file_ref": FILE, "path": "/private"},
        "secret": "do not return",
    })
    duplicate = '{"resource_reference":{"resource_ref":"' + REF + '"},"resource_reference":{}}'
    deep = '{"resource_reference":' + "[" * 2000 + "0" + "]" * 2000 + "}"
    conn.executemany("INSERT INTO events VALUES(?,?,?,?)", [
        (1, "valid-id", AT, valid), (2, "duplicate", AT, duplicate), (3, "deep", AT, deep),
    ])
    result = reference_tail(conn, lease={"mode": "all_saved"})
    assert result["reference_rows_examined"] == 3
    assert result["reference_rows_invalid"] == 2
    assert result["recent_evidence"] == [{
        "event_id": "valid-id", "observed_at": AT,
        "metadata": {
            "resource_reference": {"resource_ref": REF, "provider": "github", "resource_kind": "issue",
                                   "host": "github.com", "resolution": "observed"},
            "file_reference": {"file_ref": FILE},
        },
    }]
    conn.close()
