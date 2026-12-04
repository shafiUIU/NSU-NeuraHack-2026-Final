# Observability Evidence (`/health`, `/metrics`, PII-Redacted Logs)

## 1. `/health` Snapshot (Normal vs. Scenario C Degraded)
### Baseline (`ok`)
```json
{
  "status": "ok",
  "engine_loaded": true,
  "db_status": "ok",
  "model_version": "impact-ranker-lgbm v1.0",
  "policy_version": "fusion-policy v1.0",
  "scenario": "B"
}
```

### Scenario C (`degraded` sensor feeds)
```json
{
  "status": "degraded",
  "engine_loaded": true,
  "db_status": "ok",
  "model_version": "impact-ranker-lgbm v1.0",
  "policy_version": "fusion-policy v1.0",
  "scenario": "C"
}
```

## 2. `/metrics` Snapshot After Concurrent Load Test
```json
{
  "uptime_s": 21.6,
  "requests_total": 334,
  "errors_total": 0,
  "ingest_accepted_total": 0,
  "ingest_rejected_total": 126,
  "case_transitions_total": 0,
  "latency_ms_avg": 213.16,
  "latency_ms_p50": 28.08,
  "latency_ms_p95": 1567.64,
  "recent_logs": [
    {
      "ts": "2026-12-04T06:59:08Z",
      "event": "http_request",
      "method": "POST",
      "path": "/api/ingest/csv_text",
      "status": 200,
      "latency_ms": 1536.01
    },
    {
      "ts": "2026-12-04T06:59:08Z",
      "event": "csv_ingested",
      "source": "loadtest_invalid.csv",
      "accepted": 0,
      "rejected": 6
    },
    {
      "ts": "2026-12-04T06:59:08Z",
      "event": "csv_ingested",
      "source": "loadtest_invalid.csv",
      "accepted": 0,
      "rejected": 6
    },
    {
      "ts": "2026-12-04T06:59:08Z",
      "event": "http_request",
      "method": "POST",
      "path": "/api/ingest/csv_text",
      "status": 200,
      "latency_ms": 1547.28
    },
    {
      "ts": "2026-12-04T06:59:08Z",
      "event": "http_request",
      "method": "POST",
      "path": "/api/ingest/csv_text",
      "status": 200,
      "latency_ms": 1520.74
    },
    {
      "ts": "2026-12-04T06:59:08Z",
      "event": "csv_ingested",
      "source": "loadtest_invalid.csv",
      "accepted": 0,
      "rejected": 6
    },
    {
      "ts": "2026-12-04T06:59:08Z",
      "event": "http_request",
      "method": "POST",
      "path": "/api/ingest/csv_text",
      "status": 200,
      "latency_ms": 1549.11
    },
    {
      "ts": "2026-12-04T06:59:08Z",
      "event": "csv_ingested",
      "source": "loadtest_invalid.csv",
      "accepted": 0,
      "rejected": 6
    },
    {
      "ts": "2026-12-04T06:59:09Z",
      "event": "http_request",
      "method": "POST",
      "path": "/api/ingest/csv_text",
      "status": 200,
      "latency_ms": 1587.85
    },
    {
      "ts": "2026-12-04T06:59:10Z",
      "event": "csv_ingested",
      "source": "loadtest_invalid.csv",
      "accepted": 0,
      "rejected": 6
    },
    {
      "ts": "2026-12-04T06:59:10Z",
      "event": "csv_ingested",
      "source": "loadtest_invalid.csv",
      "accepted": 0,
      "rejected": 6
    },
    {
      "ts": "2026-12-04T06:59:10Z",
      "event": "http_request",
      "method": "POST",
      "path": "/api/ingest/csv_text",
      "status": 200,
      "latency_ms": 1522.32
    },
    {
      "ts": "2026-12-04T06:59:10Z",
      "event": "http_request",
      "method": "POST",
      "path": "/api/ingest/csv_text",
      "status": 200,
      "latency_ms": 1587.27
    },
    {
      "ts": "2026-12-04T06:59:10Z",
      "event": "csv_ingested",
      "source": "loadtest_invalid.csv",
      "accepted": 0,
      "rejected": 6
    },
    {
      "ts": "2026-12-04T06:59:10Z",
      "event": "http_request",
      "method": "POST",
      "path": "/api/ingest/csv_text",
      "status": 200,
      "latency_ms": 1513.87
    },
    {
      "ts": "2026-12-04T06:59:10Z",
      "event": "csv_ingested",
      "source": "loadtest_invalid.csv",
      "accepted": 0,
      "rejected": 6
    },
    {
      "ts": "2026-12-04T06:59:10Z",
      "event": "http_request",
      "method": "POST",
      "path": "/api/ingest/csv_text",
      "status": 200,
      "latency_ms": 1571.92
    },
    {
      "ts": "2026-12-04T06:59:10Z",
      "event": "csv_ingested",
      "source": "loadtest_invalid.csv",
      "accepted": 0,
      "rejected": 6
    },
    {
      "ts": "2026-12-04T06:59:10Z",
      "event": "http_request",
      "method": "POST",
      "path": "/api/ingest/csv_text",
      "status": 200,
      "latency_ms": 1485.8
    },
    {
      "ts": "2026-12-04T06:59:10Z",
      "event": "http_request",
      "method": "GET",
      "path": "/health",
      "status": 200,
      "latency_ms": 0.75
    }
  ],
  "model_down": false,
  "role_down": false,
  "db_down": false,
  "degraded_mode": false
}
```
