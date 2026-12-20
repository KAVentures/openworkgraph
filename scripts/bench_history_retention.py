"""Measure cleanup in one synthetic active session. Run as a standalone process."""
import argparse
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import sys
import tempfile
from time import perf_counter


def benchmark(root: Path, size: int) -> dict:
    os.environ.update(WORKFLOW_OBSERVER_DATA=str(root), WORKFLOW_OBSERVER_AUTH_DIR=str(root / "auth"),
                      WORKFLOW_OBSERVER_CONFIG=str(root / "config.json"))
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from server import db
    from server.history_retention import cleanup_expired_history
    from shared.history_policy import initialize_policy, update_retention

    if db.DATA_DIR.resolve() != root.resolve():
        raise RuntimeError("Expected disposable storage")
    db.init_db()
    initialize_policy(has_existing_evidence=False)
    update_retention(human_mode="days", human_days=7, agent_mode="days", agent_days=7,
                     onboarding_complete=True)
    now = datetime.now(timezone.utc)
    old, fresh = (now - timedelta(days=30)).isoformat(), now.isoformat()
    # Direct SQL isolates cleanup from title processing and capture throughput.
    tables = ("events", "normalized_events", "context_events")
    with db.connect() as conn, (root / "events.jsonl").open("x", encoding="utf-8") as journal:
        for start in range(0, size, 1000):
            rows = []
            for i in range(start, min(size, start + 1000)):
                token = i % 5000 + (2500 if i >= size // 2 else 0)
                metadata = {"resource_ref": f"owg:r:{token:032x}"}
                at = old if i < size // 2 else fresh
                rows.append((str(i), at, json.dumps(metadata)))
                print(json.dumps(dict(event_id=str(i), session_id="active", observed_at=at,
                                      source="desktop", metadata=metadata)), file=journal)
            for table in tables:
                extra = "" if table == "context_events" else ", event_type"
                value = "" if not extra else ", 'focus_span'"
                conn.executemany(
                    f"INSERT INTO {table}(event_id, observed_at, metadata_json, device_id, session_id{extra}) "
                    f"VALUES (?, ?, ?, 'fixture', 'active'{value})", rows)
            conn.commit()

    report = {"events": size, "expired": size // 2}
    for startup in (False, True):
        start = perf_counter()
        if startup:
            db.init_db()
        result = cleanup_expired_history(startup=startup)
        report["restart_db_and_cleanup_s" if startup else "cleanup_s"] = round(perf_counter() - start, 3)
        count = sum(item.get("events_deleted", 0) for item in result["cleanups"])
        if count != (0 if startup else size // 2):
            raise RuntimeError("Unexpected deletion count")
    with db.connect() as conn:
        for table in tables:
            count, current = conn.execute(f"SELECT count(*), sum(observed_at=?) FROM {table}", (fresh,)).fetchone()
            if count != size - size // 2 or current != count:
                raise RuntimeError(f"Incorrect survivors in {table}")
    with (root / "events.jsonl").open(encoding="utf-8") as journal:
        for expected in range(size // 2, size):
            if json.loads(next(journal))["event_id"] != str(expected):
                raise RuntimeError("Unexpected journal survivor")
        if next(journal, None) is not None:
            raise RuntimeError("Unexpected journal length")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events", type=int, default=300000)
    args = parser.parse_args()
    if args.events < 2:
        parser.error("Use at least two events")
    with tempfile.TemporaryDirectory(prefix="owg-retention-") as directory:
        print(json.dumps(benchmark(Path(directory), args.events)))
