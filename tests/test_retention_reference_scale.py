import sqlite3

from server.local_reference_lookup import unreferenced_tokens


def test_retention_checks_all_references_in_one_scan():
    candidates = {f"owg:r:{i:032x}" for i in range(5000)}
    shared = {"owg:f:" + "f" * 24, "owg:r:" + "a" * 32}
    with sqlite3.connect(":memory:") as conn:
        conn.execute("CREATE TABLE events(metadata_json TEXT)")
        conn.executemany("INSERT INTO events VALUES (?)", [("{}",), (" ".join(shared).upper(),)])
        statements = []
        conn.set_trace_callback(statements.append)
        assert unreferenced_tokens(conn, set()) == set()
        assert statements == []
        assert unreferenced_tokens(conn, candidates | shared) == candidates
        assert len(statements) == 1
