# Gateway ingestion scale benchmark

`scripts/benchmark_gateway_ingest.py [devices] [events_per_device] [batch_size] [--postgres URL]` drives the real
`GatewayDB.insert_events` path from many simulated recorder devices at once (16 concurrent uploaders), re-sends every
batch as a recorder does after a lost acknowledgement, pages one person's whole day through `trace_rows`, and runs a
text query. Each run checks every event is stored once, the re-send adds nothing, paging is complete without
duplicates, and the query finds matches.

Measured on a 4-CPU Linux container, Python 3.13, 200 devices × 2,000 events (400,000 events, 100 people), batches of 200:

| Backend | Ingest | Re-send (all duplicates) | Page one person's day (4,000 rows, 8 pages) | Text query | Peak RSS |
|---|---|---|---|---|---|
| SQLite | 16.1 s (≈24,800 events/s) | 3.4 s | 0.06 s | 0.21 s | 336 MB |
| PostgreSQL 16, TLS, local, per-row inserts (before) | 127.2 s (≈3,140/s) | 121.0 s | 0.14 s | 0.06 s | 341 MB |
| PostgreSQL 16, TLS, local, batched inserts (after) | 34.1 s (≈11,750/s) | 33.2 s | — | — | 360 MB |

PostgreSQL inserts were one round trip per event. They now go as one statement per 500 events with
`ON CONFLICT DO NOTHING RETURNING`, which counts only new rows; SQLite is unchanged.

Not measured: the HTTP/TLS layer and authentication in front of the database, network latency to a remote database,
and the desktop recorder. The database is local; a remote one adds a round trip per statement.
