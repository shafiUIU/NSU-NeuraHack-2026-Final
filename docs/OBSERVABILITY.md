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
  "uptime_s": 22.3,
  "requests_total": 334,
  "errors_total": 0,
  "ingest_accepted_total": 0,
  "ingest_rejected_total": 126,
  "case_transitions_total": 0,
  "latency_ms_avg": 228.45,
  "latency_ms_p50": 27.36,
  "latency_ms_p95": 1621.87,
  "recent_logs": [
    {
      "ts": "2026-12-04T06:31:45Z",
      "event": "http_request",
      "method": "POST",
      "path": "/api/ingest/csv_text",
      "status": 200,
      "latency_ms": 1509.37
    },
    {
      "ts": "2026-12-04T06:31:45Z",
      "event": "csv_ingested",
      "source": "loadtest_invalid.csv",
      "accepted": 0,
      "rejected": 6
    },
    {
      "ts": "2026-12-04T06:31:45Z",
      "event": "csv_ingested",
      "source": "loadtest_invalid.csv",
      "accepted": 0,
      "rejected": 6
    },
    {
      "ts": "2026-12-04T06:31:45Z",
      "event": "csv_ingested",
      "source": "loadtest_invalid.csv",
      "accepted": 0,
      "rejected": 6
    },
    {
      "ts": "2026-12-04T06:31:45Z",
      "event": "http_request",
      "method": "POST",
      "path": "/api/ingest/csv_text",
      "status": 200,
      "latency_ms": 1546.53
    },
    {
      "ts": "2026-12-04T06:31:45Z",
      "event": "csv_ingested",
      "source": "loadtest_invalid.csv",
      "accepted": 0,
      "rejected": 6
    },
    {
      "ts": "2026-12-04T06:31:45Z",
      "event": "http_request",
      "method": "POST",
      "path": "/api/ingest/csv_text",
      "status": 200,
      "latency_ms": 1517.11
    },
    {
      "ts": "2026-12-04T06:31:45Z",
      "event": "http_request",
      "method": "POST",
      "path": "/api/ingest/csv_text",
      "status": 200,
      "latency_ms": 1584.67
    },
    {
      "ts": "2026-12-04T06:31:45Z",
      "event": "http_request",
      "method": "POST",
      "path": "/api/ingest/csv_text",
      "status": 200,
      "latency_ms": 1569.18
    },
    {
      "ts": "2026-12-04T06:31:46Z",
      "event": "csv_ingested",
      "source": "loadtest_invalid.csv",
      "accepted": 0,
      "rejected": 6
    },
    {
      "ts": "2026-12-04T06:31:46Z",
      "event": "http_request",
      "method": "POST",
      "path": "/api/ingest/csv_text",
      "status": 200,
      "latency_ms": 1584.58
    },
    {
      "ts": "2026-12-04T06:31:46Z",
      "event": "csv_ingested",
      "source": "loadtest_invalid.csv",
      "accepted": 0,
      "rejected": 6
    },
    {
      "ts": "2026-12-04T06:31:46Z",
      "event": "csv_ingested",
      "source": "loadtest_invalid.csv",
      "accepted": 0,
      "rejected": 6
    },
    {
      "ts": "2026-12-04T06:31:46Z",
      "event": "http_request",
      "method": "POST",
      "path": "/api/ingest/csv_text",
      "status": 200,
      "latency_ms": 1550.15
    },
    {
      "ts": "2026-12-04T06:31:46Z",
      "event": "http_request",
      "method": "POST",
      "path": "/api/ingest/csv_text",
      "status": 200,
      "latency_ms": 1561.5
    },
    {
      "ts": "2026-12-04T06:31:46Z",
      "event": "csv_ingested",
      "source": "loadtest_invalid.csv",
      "accepted": 0,
      "rejected": 6
    },
    {
      "ts": "2026-12-04T06:31:46Z",
      "event": "http_request",
      "method": "POST",
      "path": "/api/ingest/csv_text",
      "status": 200,
      "latency_ms": 1586.25
    },
    {
      "ts": "2026-12-04T06:31:46Z",
      "event": "csv_ingested",
      "source": "loadtest_invalid.csv",
      "accepted": 0,
      "rejected": 6
    },
    {
      "ts": "2026-12-04T06:31:46Z",
      "event": "http_request",
      "method": "POST",
      "path": "/api/ingest/csv_text",
      "status": 200,
      "latency_ms": 1589.43
    },
    {
      "ts": "2026-12-04T06:31:46Z",
      "event": "http_request",
      "method": "GET",
      "path": "/health",
      "status": 200,
      "latency_ms": 0.71
    }
  ],
  "model_down": false,
  "role_down": false,
  "db_down": false,
  "degraded_mode": false
}
```
