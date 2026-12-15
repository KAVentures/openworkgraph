# Connector ingestion scale benchmarks (#1572)

Synthetic workloads that run the real ingestion code paths. They describe the machine they ran on, not a
customer deployment. Re-run them on target hardware before sizing anything.

## How to run

```
python scripts/benchmark_rest_feed.py [events_per_window] [windows] [page_size] [--crash] [--concurrent] [--profiles=N] [--cancel]
python scripts/benchmark_sql_feed.py  [events_per_window] [windows] [page_size] [--postgres]
python scripts/benchmark_salesforce_feed.py [history_rows_per_object_per_window] [windows]
python scripts/benchmark_hubspot_feed.py [records_per_object] [versions_per_record_per_window] [windows]
python scripts/benchmark_google_audit_feed.py [activities_per_day] [windows] [documents]
python scripts/benchmark_slack_audit_feed.py [entries_per_day] [windows] [entities]
```

Both print JSON with the settings, events added and retained, wall time, events per second, peak RSS, the machine
(Python, platform, CPU count), correctness checks and what was not measured. They exit non-zero if a check fails.
`--postgres` needs `OWG_SQL_TEST_ADMIN_DSN`, an admin DSN with `sslmode=verify-full`; it creates and then drops a
throwaway read-only role and schema.

## Workload

- Events on one fixed synthetic timeline, spread evenly over each 24 h window; ingestion advances window by window
  with a 60 min overlap, so overlapping windows re-serve the same event IDs as a real source would.
- REST and Salesforce: served by an in-process HTTP transport (no network; Salesforce reuses its connector test
  fixtures for the OAuth grant). SQL: a temporary SQLite file, or PostgreSQL over TLS.
- Bounded by the connectors' own limits: at most 500 records per page, 20 pages and 10,000 rows per window.

## Results (2026-12-05)

Hardware: cloud container, 4 vCPUs, Linux x86_64, Python 3.13. PostgreSQL 16 on the same host, TLS to localhost.

| Benchmark | Workload | Result |
|---|---|---|
| REST feed | 3 windows × 9,500 events, page 500 | 28,500 events in 8.3 s (≈3,450/s), peak RSS 207 MB, each event retained once |
| REST, 8 feeds in parallel | 8 × 2,000 events, page 500 | 16,000 events in 7.3 s (≈2,190/s), all 8 succeeded |
| REST, crash mid-window | 1,000 × 2 windows, page 200, HTTP 503 on page 2 | failed run kept **no** partial events; retry completed the window, each event once |
| REST, two simultaneous runs | one feed, 400 events | one run ingested, the other refused (`rest_run_in_progress`) |
| REST, cancel by disabling | 1,000 events, page 100, 0.3 s per page | stopped 0.40 s after the request (`rest_run_invalidated`), no partial events |
| SQL feed, SQLite | 3 × 9,500 rows, page 500 | 28,500 events in 6.4 s (≈4,460/s), peak RSS 200 MB, each row once |
| Salesforce field history | 5 objects × 200 rows × 3 windows | 3,000 events in 3.6 s (≈820/s), peak RSS 143 MB, each row once |
| HubSpot property history | 4 objects × 100 records × 5 versions/day × 3 windows | 6,000 events in 4.3 s (≈1,390/s), peak RSS 153 MB, each in-window version once |
| Google Workspace audit (Reports API, Drive, document cases) | 8,000 activities/day × 3 windows, 500-row pages | 24,000 events in 8.4 s (≈2,860/s), peak RSS 204 MB, each activity once |
| Slack Enterprise audit log (entity cases) | 8,000 entries/day × 3 windows, 500-row pages | 24,001 events in 6.8 s (≈3,550/s), peak RSS 201 MB, each entry once |
| SQL feed, PostgreSQL TLS | 3 × 9,500 rows, page 500 | 28,500 events in 7.4 s (≈3,870/s), peak RSS 221 MB, each row once |

**HubSpot limit found:** HubSpot returns a record's whole property history, and the connector counts every returned
version (inside the window or not) against the 10,000-row read budget. With 100 records on each of the 4 objects
and 10 status changes a day, a window failed with `provider_row_budget_exceeded` once the history passed about
four days. A fixed selection whose history keeps growing will eventually fail every window. Fewer records per
profile avoids it today; counting only in-window versions, or splitting selections, would fix it. Not changed here.

Running 8 REST feeds in parallel gave lower total throughput than one feed alone; the cause was not investigated.

## Not measured

Real provider latency and rate limits, remote database or network latency, multi-host workers, long-running soak
tests, Salesforce paging beyond one page per object, and other connectors (ServiceNow, SAP, Google Workspace,
Slack and so on).
