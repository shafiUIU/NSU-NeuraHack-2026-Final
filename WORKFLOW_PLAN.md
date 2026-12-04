# Two-Person Build Division — Water Loss Command Platform

A flexible split so both of you can build in parallel in separate Antigravity sessions without stepping on each other's files, while staying free to adjust details as you go.

---

## What You Should Build (App, API, Workflow, Map, Deploy & Testing)

Since you already designed [Water Loss Command.html](file:///Users/afnanmehmud/Documents/NSU-NeuraHack-2026-Final/Water%20Loss%20Command.html), you own everything from the API outward and the operational/deployment setup:

1. **Backend API & Case State (`backend/app/`)**
   - Build a lightweight API server (e.g., FastAPI + SQLite) that stores cases, crew assignments (`crews.csv`), and audit history.
   - Core endpoints to expose:
     - Fetch ranked DMAs / queue + system/feed status + versions (`model_version`, `policy_version`).
     - Trigger scenario replays (`base`, `A`–`E`) and file/data ingest (calling your teammate's ingest/engine functions).
     - Case transitions: `assign`, `acknowledge`, `escalate`, `close`, `mark false positive` (preserving owner, updating crew capacity, appending audit log).
     - Export case audit history (JSON/CSV).
     - Resilience toggles (model down, role down) and an in-memory cached snapshot fallback if the DB fails (degraded read-only mode).

2. **Live UI & Map (`frontend/`)**
   - Connect [Water Loss Command.html](file:///Users/afnanmehmud/Documents/NSU-NeuraHack-2026-Final/Water%20Loss%20Command.html) to your API instead of hardcoded JS arrays.
   - Decide whether `Role` adapts the Queue/Case views or lives inside **Ownership and audit** (per [UI_NOTES.md](file:///Users/afnanmehmud/Documents/NSU-NeuraHack-2026-Final/UI_NOTES.md)).
   - Upgrade **Ward map** to interactive **Leaflet + OpenStreetMap** (clickable DMA polygons from `dma_boundaries.geojson`, DMA centroids, `critical_sites.csv`, and report markers), keeping the offline SVG as fallback.

3. **Observability, Deployment & Load Testing (`deploy/`, `load_test/`)**
   - Add `/health`, `/metrics` (or structured JSON logs for API, ingest, fusion, and case events—with PII redacted).
   - Package everything with `Dockerfile` + `docker-compose.yml` so `docker compose up` starts the whole system cleanly.
   - Run a load test against one meaningful path (e.g., queue or ingest API) at modest concurrency and save latency + error results.

4. **Docs**
   - Setup/run instructions (`README.md`), architecture diagram (`ingest → roles → fusion → app → monitoring`), and responsible-design note (human review boundaries, no auto-dispatch/billing/valves).

---

## What He Should Build (Data, Ingest, Intelligence Roles & Fusion)

He owns everything inside `Data_Pack/`, data validation, ML/NLP/statistics, and the decision-fusion logic:

1. **Extend Baseline Data & Data Note (`docs/DATA_NOTE.md`)**
   - Extend `dma_metrics.csv` into a multi-week baseline for all 8 DMAs. Keep original rows untouched and clearly flag generated rows.
   - Document how the synthetic history was generated, key assumptions, and limitations.

2. **Schema-Validated Ingest & Scenario Replay (`backend/engine/`)**
   - Load and validate all `Data_Pack/samples/` CSVs/GeoJSON against `Data_Pack/schemas/*.json`.
   - Handle the known quirks cleanly in code:
     - Pipe-separated `data_quality_flags`
     - Literal `"null"` for `assignee_role`
     - Missing `dma_id_hint` and mislabelled `language` tags (Banglish marked `en`)
     - Never feed `ground_truth_tag` into runtime ranking logic
   - Reject and log bad rows (`samples/invalid_ingest.csv`) with PII redacted in logs.
   - Implement replay logic for **Scenarios A–E** (plus a documented CLI or API ingest hook), paying special attention to:
     - **Scenario B:** Burst reports + flat metrics.
     - **Scenario C:** Apply `pressure_feed_status.json` flags while retaining last-known readings and original timestamps.
     - **Scenario E:** Merge `work_order_update.json` by `wo_id`, preserve owner, ingest normalizing metrics.
   - Run `holdout_injection.csv` as an offline self-test.

3. **4 Distinct Intelligence Roles (`backend/engine/roles/`)**
   - **Temporal / NRW anomaly:** Baseline / CUSUM / rolling check on `night_flow_kl_h` + apparent loss (`inflow_kl - metered_consumption_kl`) to detect leaks vs `billing_batch` negative apparent loss vs heat demand.
   - **Hydraulic / stress:** Combine `pressure_events.csv`, open `work_orders.csv` age/SLA remaining, and sensor feed status (`live` / `stale` / `offline`).
   - **Citizen reports NLP:** Normalize Bangla / English / Banglish (ignoring wrong `language` tags), map landmarks via `landmark_gazetteer.csv` (flagging ambiguous ones like `"Mirpur"` alone for review), and deduplicate/cluster burst reports (`duplicate_of` + TF-IDF similarity).
   - **Impact ranker + Fallback ranker:** Combine risk signals with `critical_sites.csv` and `crews.csv` limits; include a simple rule-based fallback ranker when the model service is unavailable.

4. **Fusion Policy & Explanations (`backend/engine/`)**
   - Combine outputs from all active roles into a single ranked outcome.
   - Handle conflicts and missing data explicitly (e.g., reports spike + flat SCADA → `verify-first`, lower confidence, `review_required = true`; stale/offline feed → freeze rank and cap confidence; one role down → fuse remaining roles and surface the gap).
   - Output evidence bullets, alternatives considered, and EN + বাংলা operator alerts bound to real computed numbers.
   - Add automated tests proving ingest validation, `invalid_ingest.csv` rejections, and Scenarios A–E behavior.

---

## Where You Two Meet (Minimal Handoff)

- **Separate folders so you never conflict:**
  - Yours: `backend/app/`, `frontend/`, `deploy/`, `load_test/`, `README.md`
  - His: `backend/engine/`, `tests/`, `docs/DATA_NOTE.md`
- **One shared Python/JSON boundary:**
  - He gives you functions/methods to load baseline, replay a scenario (`base`, `A`..`E`) or ingest files, and return the ranked list of DMAs with scores, factors, role signals, confidence, `review_required`, feed status, and EN/বাংলা explanations.
  - While he builds the real models, you can mock that JSON response in your API/UI and swap his real module in whenever it's ready.
