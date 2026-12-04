# Two-Person Build Division — Water Loss Command Platform

A flexible split so both of you can build in parallel in separate Antigravity sessions without stepping on each other's files, while covering **every required & recommended deliverable** from Section 13 of the problem statement.

---

## Deliverables Ownership (Section 13 Checklist)

| # | Deliverable (from PDF Section 13) | Owner | Output / Artifact |
|---|---|---|---|
| 1 | Working end-to-end application | **Shared** | His `backend/engine/` plugged into your `backend/app/` + `frontend/` |
| 2 | Setup & deployment instructions (dependencies, how to run) | **You** (+ his engine deps) | `README.md`, `Dockerfile`, `docker-compose.yml` (`docker compose up`) |
| 3 | Architecture diagram (`ingest → roles → fusion → app → monitoring`) | **You** (he reviews `roles → fusion`) | `docs/ARCHITECTURE.md` |
| 4 | Evidence for ≥3 intelligence roles & validation approach | **Him** | `docs/INTELLIGENCE_VALIDATION.md` + `tests/` (`holdout_injection.csv`, A–E) |
| 5 | Operator UI (queue and/or map, cases, explanations) | **You** | `frontend/Water Loss Command.html` (Queue, Ward map, Case, Signals, Workflow) |
| 6a | Data note (extended history, assumptions, limitations) | **Him** | `docs/DATA_NOTE.md` |
| 6b | Responsible-design note (human review boundaries, safe wording) | **You** | `docs/RESPONSIBLE_DESIGN.md` |
| 7 | Observability evidence (metrics / logs / dashboards) | **You** (he emits engine events) | `/health`, `/metrics`, PII-redacted structured logs + screenshots/samples in `docs/OBSERVABILITY.md` |
| 8 | Resilience demonstration | **Shared** | **Him:** fallback ranker, role-down fusion, Scenario C degraded mode, `invalid_ingest` reject · **You:** DB cache fallback + API/UI resilience demo |
| 9 | Load-test method and results | **You** | `load_test/` script + `docs/LOAD_TEST.md` (concurrency, latency, errors) |
| 10 | Live demonstration ready (rehearse **B** & **C** + Section 14 checklist) | **Shared** | Both verify live replay of Scenarios B & C, case flow, resilience, and load evidence |
| *Rec.* | Automated ingest tests | **Him** | `tests/test_ingest.py` (`invalid_ingest.csv` + schemas) |
| *Rec.* | `model_version` / `policy_version` in API | **Shared** | Returned by his engine, exposed in your API + `System status` |
| *Rec.* | Case audit export | **You** | API endpoint + `Export audit JSON` in UI |

---

## What You Should Build (App, API, Map, Deploy, Observability & Load Test)

You own everything from the API outward, the UI/Map, deployment, observability, load testing, and operational/governance docs:

1. **Backend API, Persistence & Case Workflow (`backend/app/`)**
   - Build a lightweight API server (e.g., FastAPI + SQLite) storing cases, crew assignments (`crews.csv`), and audit history.
   - Expose endpoints for:
     - Ranked queue + `model_version` / `policy_version` + feed status.
     - Scenario replay (`base`, `A`–`E`) and ingest (calling his `backend/engine/`).
     - Case transitions: `assign`, `acknowledge`, `escalate`, `close`, `false_positive` (preserving owner, updating crew capacity, logging audit events) + **case audit export**.
     - Resilience toggles (`model_down`, `role_down`) and an **in-memory cached snapshot fallback** if the DB fails (degraded read-only mode).

2. **Operator UI & Interactive Ward Map (`frontend/`)**
   - Wire [Water Loss Command.html](file:///Users/afnanmehmud/Documents/NSU-NeuraHack-2026-Final/Water%20Loss%20Command.html) to your API instead of hardcoded JS objects.
   - Finalize `Role` behavior per [UI_NOTES.md](file:///Users/afnanmehmud/Documents/NSU-NeuraHack-2026-Final/UI_NOTES.md).
   - Upgrade **Ward map** to interactive **Leaflet + OpenStreetMap** (clickable `dma_boundaries.geojson` polygons, DMA centroids, `critical_sites.csv`, and report markers), keeping the offline SVG as fallback.

3. **Deployment, Observability & Load Testing (`deploy/`, `load_test/`)**
   - **Deliverable #2:** `Dockerfile` + `docker-compose.yml` (`docker compose up` launches app + loads `Data_Pack/`) + `README.md` setup/run/health instructions.
   - **Deliverable #7:** `/health`, `/metrics` (or Prometheus/JSON counters + latency), structured JSON logs (API, ingest, fusion, case events) with **PII redacted**, plus saved observability evidence (`docs/OBSERVABILITY.md` or screenshots/log excerpts).
   - **Deliverable #9:** Load-test one documented API path (e.g., `GET /api/queue` or `POST /api/ingest`) at modest concurrency and write `docs/LOAD_TEST.md` with method, concurrency, `p50`/`p95` latency, and error rate.

4. **Architecture & Responsible-Design Docs (`docs/`)**
   - **Deliverable #3:** `docs/ARCHITECTURE.md` with the end-to-end diagram (`ingest → roles → fusion → app → monitoring`).
   - **Deliverable #6b:** `docs/RESPONSIBLE_DESIGN.md` covering human-in-the-loop review boundaries, no auto-dispatch/billing/valves, safe wording, PII redaction, and false-positive safeguards.

---

## What He Should Build (Data, Ingest, Intelligence Roles, Fusion & Validation)

He owns `Data_Pack/` ingestion, extending history, the ML/NLP/statistical roles, fusion policy, resilience at the model/ingest layer, and validation evidence:

1. **Extend Baseline Data & Data Note (`docs/DATA_NOTE.md`)**
   - **Deliverable #6a:** Extend `dma_metrics.csv` into a multi-week baseline for all 8 DMAs, keeping original rows untouched and clearly marking generated rows. Document generation logic, assumptions, false-positive patterns, and limitations in `docs/DATA_NOTE.md`.

2. **Schema-Validated Ingest & Scenario Replay (`backend/engine/`)**
   - Validate all `Data_Pack/samples/` files against `Data_Pack/schemas/*.json`.
   - Handle data quirks in code: pipe-split `data_quality_flags`, literal `"null"` `assignee_role`, missing `dma_id_hint`, mislabelled `language` (`en` on Banglish), and exclude `ground_truth_tag` from runtime ranking.
   - Reject & log `samples/invalid_ingest.csv` (with PII redacted in logs).
   - Implement replay for **Scenarios A–E** (plus a documented CLI or API ingest hook), especially:
     - **Scenario B:** Burst reports + flat metrics.
     - **Scenario C:** Apply `pressure_feed_status.json` flags while retaining last-known readings and original timestamps.
     - **Scenario E:** Merge `work_order_update.json` by `wo_id`, preserve owner, ingest normalizing metrics.

3. **4 Distinct Intelligence Roles (`backend/engine/roles/`)**
   - **Temporal / NRW anomaly:** Baseline / CUSUM / rolling check on `night_flow_kl_h` + apparent loss (`inflow_kl - metered_consumption_kl`) to catch leaks vs `billing_batch` negative apparent loss vs heat demand.
   - **Hydraulic / stress:** Combine `pressure_events.csv`, open `work_orders.csv` age/SLA remaining, and sensor freshness (`live` / `stale` / `offline`).
   - **Citizen reports NLP:** Normalize Bangla / English / Banglish (ignoring wrong `language` labels), resolve landmarks via `landmark_gazetteer.csv` (flagging ambiguous ones like `"Mirpur"` alone for review), and deduplicate/cluster bursts (`duplicate_of` + TF-IDF similarity).
   - **Impact ranker + Fallback ranker:** Combine signals with `critical_sites.csv` and `crews.csv` limits; include a deterministic rule-based **fallback ranker** when `model_down=True` (**Deliverable #8**).

4. **Fusion Policy, Explanations & Validation Evidence (`tests/`, `docs/`)**
   - Combine all active roles into a single ranked outcome; handle conflicts (`verify-first` on Scenario B), stale/offline feeds (freeze rank + cap confidence on Scenario C), multi-cause overlap (Scenario D), and `role_down=True` (fuse remaining roles + surface gap).
   - Generate EN + বাংলা alerts strictly bound to stored metrics + alternatives considered, plus `model_version` & `policy_version`.
   - **Deliverable #4 + Rec.:** Write automated tests (`tests/` covering `invalid_ingest.csv`, schemas, `holdout_injection.csv`, Scenarios A–E) and `docs/INTELLIGENCE_VALIDATION.md` showing evidence for the 4 roles and validation results.

---

## Where You Two Meet (Minimal Handoff)

- **Separate folders so you never conflict:**
  - Yours: `backend/app/`, `frontend/`, `deploy/`, `load_test/`, `README.md`, `docs/ARCHITECTURE.md`, `docs/RESPONSIBLE_DESIGN.md`, `docs/OBSERVABILITY.md`, `docs/LOAD_TEST.md`
  - His: `backend/engine/`, `tests/`, `docs/DATA_NOTE.md`, `docs/INTELLIGENCE_VALIDATION.md`
- **One shared Python/JSON boundary:**
  - His engine exposes methods to load baseline, replay a scenario (`base`, `A`–`E`) or ingest files, and return ranked DMAs (scores, factors, role outputs, confidence, `review_required`, feed status, EN/বাংলা alerts, versions, and structured ingest/fusion log events).
  - While he builds the real engine, you mock that JSON in your API/UI and swap in his real module when ready.
- **Final Deliverable #10 (Jointly before demo):** Rehearse the Section 14 checklist together—live **Scenario B**, **Scenario C**, one full case transition (`assign → ack → close/escalate`), one resilience demo, and showing your observability + load-test results.
