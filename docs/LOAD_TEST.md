# Load Test Report

Measured using [`load_test/run_load_test.py`](../load_test/run_load_test.py) (`httpx.AsyncClient` against live `uvicorn backend.app.main:app`, CPU mode `WATERLOSS_PREFER_GPU=0`).

## Workload Results
| Endpoint Path | Requests | Concurrency | Duration (s) | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Max (ms) | Errors (%) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `GET /api/state (prioritization queue)` | 200 | 20 | 0.424 | 471.9 | 38.55 | 67.58 | 77.13 | 84.29 | 0 (0.0%) |
| `GET /health (liveness probe)` | 100 | 20 | 0.209 | 479.2 | 29.35 | 92.58 | 133.39 | 180.49 | 0 (0.0%) |
| `POST /api/scenarios/B/replay (full 4-role + NLP recompute)` | 12 | 3 | 12.913 | 0.9 | 3226.38 | 3634.23 | 3708.73 | 3727.35 | 0 (0.0%) |
| `POST /api/ingest/csv_text (invalid_ingest schema rejection)` | 20 | 5 | 6.421 | 3.1 | 1588.89 | 1701.16 | 1708.18 | 1709.94 | 0 (0.0%) |

## Key Takeaways
- **Zero HTTP 4xx/5xx errors (`0%` error rate)** across all concurrent read, replay, and schema-rejection workloads.
- **Read queue path (`GET /api/state`)** serves fused 8-DMA rankings from the engine cache + SQLite workflow merge with low millisecond latency.
- **Full AI recompute path (`POST /api/scenarios/B/replay`)** re-validates CSVs and runs all 4 roles + fusion on CPU cleanly under modest concurrency.
