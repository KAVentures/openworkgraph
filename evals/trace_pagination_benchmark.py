"""Synthetic, local-only SQLite trace latency probe; not a production SLO."""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from gateway.db import GatewayDB
from gateway.query import workflow_trace


def run(count: int, repeats: int) -> dict:
    if not 1 <= count <= 1_000_000 or not 1 <= repeats <= 20:
        raise ValueError('events must be 1..1000000 and repeats must be 1..20')
    with TemporaryDirectory(prefix='owg-trace-benchmark-') as root:
        db = GatewayDB('sqlite:///' + root + '/synthetic.db')
        db.init()
        start = datetime(2020, 1, 1, tzinfo=timezone.utc)
        with db.connect() as conn:
            conn.executemany(
                'INSERT INTO evidence_events(event_id,observed_at,organization_id,actor_id,event_type,ingested_at) VALUES (?,?,?,?,?,?)',
                ((str(i), (start + timedelta(seconds=i)).isoformat(), 'synthetic', 'synthetic',
                  'focus_span', '2020-01-01T00:00:00Z') for i in range(count)),
            )
        first = workflow_trace(db, organization_id='synthetic', actor_id='synthetic', limit=100)
        tasks = {
            'first_page': lambda: workflow_trace(db, organization_id='synthetic', actor_id='synthetic', limit=100),
            'recent_100': lambda: db.recent_rows(organization_id='synthetic', actor_id='synthetic', limit=100),
        }
        if first['next_cursor']:
            tasks['second_page'] = lambda: workflow_trace(db, organization_id='synthetic', actor_id='synthetic',
                                                           cursor=first['next_cursor'], limit=100)
        timings = {}
        for name, task in tasks.items():
            samples = []
            for _ in range(repeats):
                before = perf_counter()
                task()
                samples.append(perf_counter() - before)
            timings[name] = {'seconds': samples, 'median_seconds': median(samples)}
        return {'synthetic_events': count, 'repeats': repeats, 'backend': 'temporary_sqlite',
                'production_slo': False, 'timings': timings}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--events', type=int, default=100_000)
    parser.add_argument('--repeats', type=int, default=3)
    args = parser.parse_args()
    print(json.dumps(run(args.events, args.repeats), indent=2))


if __name__ == '__main__':
    main()
