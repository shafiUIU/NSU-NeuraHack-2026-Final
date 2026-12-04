# Load Test Report

Measured using [`load_test/run_load_test.py`](../load_test/run_load_test.py) (`httpx.AsyncClient` against live `uvicorn backend.app.main:app`, CPU mode `WATERLOSS_PREFER_GPU=0`).

## Workload Results
| Endpoint Path | Requests | Concurrency | Duration (s) | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Max (ms) | Errors (%) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `GET /api/state (prioritization queue)` | 200 | 20 | 0.438 | 456.6 | 41.32 | 53.69 | 66.28 | 68.65 | 0 (0.0%) |
| `GET /health (liveness probe)` | 100 | 20 | 0.191 | 524.1 | 27.78 | 85.78 | 120.93 | 161.4 | 0 (0.0%) |
| `POST /api/scenarios/B/replay (full 4-role + NLP recompute)` | 12 | 3 | 11.869 | 1.0 | 2966.47 | 3047.75 | 3065.23 | 3069.61 | 0 (0.0%) |
| `POST /api/ingest/csv_text (invalid_ingest schema rejection)` | 20 | 5 | 6.303 | 3.2 | 1541.48 | 1723.79 | 1728.53 | 1729.72 | 0 (0.0%) |

## Key Takeaways
- **Zero HTTP 4xx/5xx errors (`0%` error rate)** across all concurrent read, replay, and schema-rejection workloads.
- **Read queue path (`GET /api/state`)** serves fused 8-DMA rankings from the engine cache + SQLite workflow merge with low millisecond latency.
- **Full AI recompute path (`POST /api/scenarios/B/replay`)** re-validates CSVs and runs all 4 roles + fusion on CPU cleanly under modest concurrency.
