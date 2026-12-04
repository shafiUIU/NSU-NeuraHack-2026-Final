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
  "uptime_s": 23.1,
  "requests_total": 334,
  "errors_total": 0,
  "ingest_accepted_total": 0,
  "ingest_rejected_total": 126,
  "case_transitions_total": 0,
  "latency_ms_avg": 236.89,
  "latency_ms_p50": 28.44,
  "latency_ms_p95": 1901.83,
  "recent_logs": [
    {
      "ts": "2026-12-04T10:11:36Z",
      "event": "http_request",
      "method": "POST",
      "path": "/api/ingest/csv_text",
      "status": 200,
      "latency_ms": 1963.95
    },
    {
      "ts": "2026-12-04T10:11:36Z",
      "event": "csv_ingested",
      "source": "loadtest_invalid.csv",
      "accepted": 0,
      "rejected": 6
    },
    {
      "ts": "2026-12-04T10:11:36Z",
      "event": "http_request",
      "method": "POST",
      "path": "/api/ingest/csv_text",
      "status": 200,
      "latency_ms": 2008.15
    },
    {
      "ts": "2026-12-04T10:11:36Z",
      "event": "csv_ingested",
      "source": "loadtest_invalid.csv",
      "accepted": 0,
      "rejected": 6
    },
    {
      "ts": "2026-12-04T10:11:36Z",
      "event": "http_request",
      "method": "POST",
      "path": "/api/ingest/csv_text",
      "status": 200,
      "latency_ms": 2024.54
    },
    {
      "ts": "2026-12-04T10:11:36Z",
      "event": "csv_ingested",
      "source": "loadtest_invalid.csv",
      "accepted": 0,
      "rejected": 6
    },
    {
      "ts": "2026-12-04T10:11:36Z",
      "event": "http_request",
      "method": "POST",
      "path": "/api/ingest/csv_text",
      "status": 200,
      "latency_ms": 1900.13
    },
    {
      "ts": "2026-12-04T10:11:37Z",
      "event": "csv_ingested",
      "source": "loadtest_invalid.csv",
      "accepted": 0,
      "rejected": 6
    },
    {
      "ts": "2026-12-04T10:11:37Z",
      "event": "http_request",
      "method": "POST",
      "path": "/api/ingest/csv_text",
      "status": 200,
      "latency_ms": 2081.42
    },
    {
      "ts": "2026-12-04T10:11:38Z",
      "event": "csv_ingested",
      "source": "loadtest_invalid.csv",
      "accepted": 0,
      "rejected": 6
    },
    {
      "ts": "2026-12-04T10:11:38Z",
      "event": "http_request",
      "method": "POST",
      "path": "/api/ingest/csv_text",
      "status": 200,
      "latency_ms": 1774.33
    },
    {
      "ts": "2026-12-04T10:11:38Z",
      "event": "csv_ingested",
      "source": "loadtest_invalid.csv",
      "accepted": 0,
      "rejected": 6
    },
    {
      "ts": "2026-12-04T10:11:38Z",
      "event": "csv_ingested",
      "source": "loadtest_invalid.csv",
      "accepted": 0,
      "rejected": 6
    },
    {
      "ts": "2026-12-04T10:11:38Z",
      "event": "http_request",
      "method": "POST",
      "path": "/api/ingest/csv_text",
      "status": 200,
      "latency_ms": 1850.29
    },
    {
      "ts": "2026-12-04T10:11:38Z",
      "event": "http_request",
      "method": "POST",
      "path": "/api/ingest/csv_text",
      "status": 200,
      "latency_ms": 1780.8
    },
    {
      "ts": "2026-12-04T10:11:38Z",
      "event": "csv_ingested",
      "source": "loadtest_invalid.csv",
      "accepted": 0,
      "rejected": 6
    },
    {
      "ts": "2026-12-04T10:11:38Z",
      "event": "csv_ingested",
      "source": "loadtest_invalid.csv",
      "accepted": 0,
      "rejected": 6
    },
    {
      "ts": "2026-12-04T10:11:38Z",
      "event": "http_request",
      "method": "POST",
      "path": "/api/ingest/csv_text",
      "status": 200,
      "latency_ms": 1806.16
    },
    {
      "ts": "2026-12-04T10:11:38Z",
      "event": "http_request",
      "method": "POST",
      "path": "/api/ingest/csv_text",
      "status": 200,
      "latency_ms": 1679.06
    },
    {
      "ts": "2026-12-04T10:11:38Z",
      "event": "http_request",
      "method": "GET",
      "path": "/health",
      "status": 200,
      "latency_ms": 0.62
    }
  ],
  "model_down": false,
  "role_down": false,
  "db_down": false,
  "degraded_mode": false
}
```
