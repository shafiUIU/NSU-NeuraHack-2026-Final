# Load Test Report

Measured using [`load_test/run_load_test.py`](../load_test/run_load_test.py) (`httpx.AsyncClient` against live `uvicorn backend.app.main:app`, CPU mode `WATERLOSS_PREFER_GPU=0`).

## Workload Results
| Endpoint Path | Requests | Concurrency | Duration (s) | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Max (ms) | Errors (%) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `GET /api/state (prioritization queue)` | 200 | 20 | 0.424 | 472.1 | 40.13 | 53.71 | 65.16 | 70.45 | 0 (0.0%) |
| `GET /health (liveness probe)` | 100 | 20 | 0.153 | 654.8 | 21.05 | 56.46 | 85.74 | 94.0 | 0 (0.0%) |
| `POST /api/scenarios/B/replay (full 4-role + NLP recompute)` | 12 | 3 | 11.448 | 1.0 | 2818.28 | 3027.19 | 3031.87 | 3033.04 | 0 (0.0%) |
| `POST /api/ingest/csv_text (invalid_ingest schema rejection)` | 20 | 5 | 6.228 | 3.2 | 1553.16 | 1592.93 | 1598.7 | 1600.14 | 0 (0.0%) |

## Key Takeaways
- **Zero HTTP 4xx/5xx errors (`0%` error rate)** across all concurrent read, replay, and schema-rejection workloads.
- **Read queue path (`GET /api/state`)** serves fused 8-DMA rankings from the engine cache + SQLite workflow merge with low millisecond latency.
- **Full AI recompute path (`POST /api/scenarios/B/replay`)** re-validates CSVs and runs all 4 roles + fusion on CPU cleanly under modest concurrency.
