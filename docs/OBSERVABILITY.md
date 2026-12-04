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
  "uptime_s": 22.2,
  "requests_total": 334,
  "errors_total": 0,
  "ingest_accepted_total": 0,
  "ingest_rejected_total": 126,
  "case_transitions_total": 0,
  "latency_ms_avg": 218.28,
  "latency_ms_p50": 29.43,
  "latency_ms_p95": 1605.08,
  "recent_logs": [
    {
      "ts": "2026-12-04T08:16:37Z",
      "event": "http_request",
      "method": "POST",
      "path": "/api/ingest/csv_text",
      "status": 200,
      "latency_ms": 1600.26
    },
    {
      "ts": "2026-12-04T08:16:37Z",
      "event": "csv_ingested",
      "source": "loadtest_invalid.csv",
      "accepted": 0,
      "rejected": 6
    },
    {
      "ts": "2026-12-04T08:16:37Z",
      "event": "http_request",
      "method": "POST",
      "path": "/api/ingest/csv_text",
      "status": 200,
      "latency_ms": 1614.04
    },
    {
      "ts": "2026-12-04T08:16:37Z",
      "event": "csv_ingested",
      "source": "loadtest_invalid.csv",
      "accepted": 0,
      "rejected": 6
    },
    {
      "ts": "2026-12-04T08:16:37Z",
      "event": "http_request",
      "method": "POST",
      "path": "/api/ingest/csv_text",
      "status": 200,
      "latency_ms": 1718.33
    },
    {
      "ts": "2026-12-04T08:16:37Z",
      "event": "csv_ingested",
      "source": "loadtest_invalid.csv",
      "accepted": 0,
      "rejected": 6
    },
    {
      "ts": "2026-12-04T08:16:37Z",
      "event": "csv_ingested",
      "source": "loadtest_invalid.csv",
      "accepted": 0,
      "rejected": 6
    },
    {
      "ts": "2026-12-04T08:16:37Z",
      "event": "http_request",
      "method": "POST",
      "path": "/api/ingest/csv_text",
      "status": 200,
      "latency_ms": 1726.62
    },
    {
      "ts": "2026-12-04T08:16:37Z",
      "event": "http_request",
      "method": "POST",
      "path": "/api/ingest/csv_text",
      "status": 200,
      "latency_ms": 1680.42
    },
    {
      "ts": "2026-12-04T08:16:38Z",
      "event": "csv_ingested",
      "source": "loadtest_invalid.csv",
      "accepted": 0,
      "rejected": 6
    },
    {
      "ts": "2026-12-04T08:16:38Z",
      "event": "http_request",
      "method": "POST",
      "path": "/api/ingest/csv_text",
      "status": 200,
      "latency_ms": 1533.71
    },
    {
      "ts": "2026-12-04T08:16:38Z",
      "event": "csv_ingested",
      "source": "loadtest_invalid.csv",
      "accepted": 0,
      "rejected": 6
    },
    {
      "ts": "2026-12-04T08:16:38Z",
      "event": "http_request",
      "method": "POST",
      "path": "/api/ingest/csv_text",
      "status": 200,
      "latency_ms": 1592.01
    },
    {
      "ts": "2026-12-04T08:16:38Z",
      "event": "csv_ingested",
      "source": "loadtest_invalid.csv",
      "accepted": 0,
      "rejected": 6
    },
    {
      "ts": "2026-12-04T08:16:38Z",
      "event": "csv_ingested",
      "source": "loadtest_invalid.csv",
      "accepted": 0,
      "rejected": 6
    },
    {
      "ts": "2026-12-04T08:16:38Z",
      "event": "http_request",
      "method": "POST",
      "path": "/api/ingest/csv_text",
      "status": 200,
      "latency_ms": 1510.87
    },
    {
      "ts": "2026-12-04T08:16:38Z",
      "event": "http_request",
      "method": "POST",
      "path": "/api/ingest/csv_text",
      "status": 200,
      "latency_ms": 1469.49
    },
    {
      "ts": "2026-12-04T08:16:38Z",
      "event": "csv_ingested",
      "source": "loadtest_invalid.csv",
      "accepted": 0,
      "rejected": 6
    },
    {
      "ts": "2026-12-04T08:16:38Z",
      "event": "http_request",
      "method": "POST",
      "path": "/api/ingest/csv_text",
      "status": 200,
      "latency_ms": 1487.76
    },
    {
      "ts": "2026-12-04T08:16:38Z",
      "event": "http_request",
      "method": "GET",
      "path": "/health",
      "status": 200,
      "latency_ms": 0.66
    }
  ],
  "model_down": false,
  "role_down": false,
  "db_down": false,
  "degraded_mode": false
}
```
