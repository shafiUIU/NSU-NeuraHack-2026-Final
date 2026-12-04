# Load Test Report

Measured using [`load_test/run_load_test.py`](../load_test/run_load_test.py) (`httpx.AsyncClient` against live `uvicorn backend.app.main:app`, CPU mode `WATERLOSS_PREFER_GPU=0`).

## Workload Results
| Endpoint Path | Requests | Concurrency | Duration (s) | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Max (ms) | Errors (%) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `GET /api/state (prioritization queue)` | 200 | 20 | 0.425 | 470.4 | 41.02 | 53.21 | 62.9 | 71.94 | 0 (0.0%) |
| `GET /health (liveness probe)` | 100 | 20 | 0.163 | 615.3 | 24.68 | 62.71 | 95.27 | 98.59 | 0 (0.0%) |
| `POST /api/scenarios/B/replay (full 4-role + NLP recompute)` | 12 | 3 | 12.075 | 1.0 | 2976.3 | 3262.42 | 3282.85 | 3287.96 | 0 (0.0%) |
| `POST /api/ingest/csv_text (invalid_ingest schema rejection)` | 20 | 5 | 7.433 | 2.7 | 1809.04 | 2036.82 | 2082.87 | 2094.38 | 0 (0.0%) |

## Key Takeaways
- **Zero HTTP 4xx/5xx errors (`0%` error rate)** across all concurrent read, replay, and schema-rejection workloads.
- **Read queue path (`GET /api/state`)** serves fused 8-DMA rankings from the engine cache + SQLite workflow merge with low millisecond latency.
- **Full AI recompute path (`POST /api/scenarios/B/replay`)** re-validates CSVs and runs all 4 roles + fusion on CPU cleanly under modest concurrency.
