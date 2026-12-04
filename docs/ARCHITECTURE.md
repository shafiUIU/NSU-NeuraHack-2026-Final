# Water Loss & Leak Prioritization Command Platform — Architecture

> Drop your exported PNG diagram into this folder as `architecture.png` (`docs/architecture.png`).

![Architecture Diagram](./architecture.png)

---

## Mermaid Source (`flowchart TD`)

```mermaid
flowchart TD
  subgraph S["1. Data Sources & Upload"]
    DP["Data_Pack + Extended + Weather"]
    UP["Upload / Replay (UI, API, CLI)"]
  end

  subgraph I["2. Ingest & Validation"]
    ING["Schema Validator & Quirk Handler"]
    REJ[("Rejected Log (invalid_ingest.csv)")]
  end

  subgraph R["3. Intelligence Roles (CPU)"]
    R1["Temporal / NRW Anomaly"]
    R2["Hydraulic & WO Stress"]
    R3["Citizen Reports NLP"]
    R4["Impact Ranker + Fallback"]
  end

  subgraph F["4. Fusion Policy"]
    FUS["Conflict & Uncertainty Policy (Confidence, review_required, EN/BN)"]
  end

  subgraph A["5. App & Workflow"]
    API["FastAPI + SQLite (+ Cache Fallback)"]
    UI["Water Loss Command UI"]
  end

  subgraph M["6. Monitoring & Load"]
    OBS["/health, /metrics, Logs"]
    LT["Load Test (Latency & Errors)"]
  end

  DP --> ING
  UP --> ING
  ING -->|invalid| REJ
  ING -->|valid| R1 & R2 & R3 & R4
  R1 & R2 & R3 & R4 --> FUS
  FUS --> API
  API --> UI
  API --> OBS
  API -.->|benchmarked by| LT
```

---

## Detailed Stage-by-Stage Walkthrough (Top to Bottom)

### Stage 1: Data Sources and Upload (`DP` & `UP`)

#### `DP` — `Data_Pack` + Extended History + Weather (`Data_Pack/samples/`, `data/extended/`, `data/external/`)
- **Non-technical:** The utility's starting world state—8 city water zones (DMAs), pipe meter readings, pressure events, open repair work orders, citizen reports, clinics/schools/hospitals, landmark nicknames, crew shifts, and Dhaka weather context.
- **Technical:** `backend/app/main.py` initializes `WaterLossEngine` (`backend/engine/service.py`), validating and loading all 8 baseline files from `Data_Pack/samples/` alongside labelled multi-week baseline extensions in `data/extended/` and Open-Meteo Dhaka weather in `data/external/` (original rows preserved verbatim with `data_origin="original_datapack"`).

#### `UP` — Upload / Scenario Replay (`UI, API, CLI`)
- **Non-technical:** The trigger for new incoming events—uploading custom CSVs in **System status** or replaying judge scenarios (`A`–`E`, especially **B** and **C**).
- **Technical:** Three documented paths:
  1. **UI:** Top scenario bar (`Live baseline`, `A`–`E`) and CSV upload inside **System status**.
  2. **API:** `POST /api/scenarios/{id}/replay` and `POST /api/ingest/csv`.
  3. **CLI:** `python -m backend.engine.service --scenario B` (or `--scenario C`).

---

### Stage 2: Ingest and Validation (`ING` → `REJ`)

#### `ING` — Schema Validator & Quirk Handler (`backend/engine/ingest.py`)
- **Non-technical:** The gatekeeper checking incoming feeds against strict rules, normalizing messy formats, and hiding citizen PII before logging.
- **Technical:**
  - Validates rows against `Data_Pack/schemas/*.json` (Draft 2020-12).
  - Normalizes quirks (`data_quality_flags` pipe splitting, literal `"null"` `assignee_role`, Banglish language labels, stripping `ground_truth_tag` from runtime features).
  - Handles **Scenario C** flag-only overlays (`pressure_feed_status.json`) while retaining last-known readings and original timestamps, and **Scenario E** updates (`work_order_update.json`) merged by `wo_id` while preserving owner.
  - Redacts PII in logs.

#### `REJ` — Rejected Log (`invalid_ingest.csv`)
- **Non-technical:** Quarantine log for invalid rows so bad data is visible without breaking the pipeline.
- **Technical:** Audits `Data_Pack/samples/invalid_ingest.csv` automatically on boot (rejecting all 6 malformed rows) and logs any invalid uploaded rows into **System status** and structured logs.

---

### Stage 3: Intelligence Roles (`R1`, `R2`, `R3`, `R4`)

Four distinct CPU-friendly modules inside `backend/engine/roles/`:

#### `R1` — Temporal / NRW Anomaly (`temporal.py`)
- **Non-technical:** Compares each zone's overnight flow and water balance against its own multi-week history to distinguish leaks from billing glitches and heat surges.
- **Technical:** 14-day causal rolling baseline, CUSUM, and `IsolationForest`, separating physical loss from `billing_batch` negative apparent-loss artifacts (Scenario A) and daytime heat surges (Scenario D).

#### `R2` — Hydraulic & Work-Order Stress (`hydraulic.py`)
- **Non-technical:** Tracks pressure drops, overdue repair tickets, and whether pressure sensors are live, stale, or offline.
- **Technical:** `LogisticRegression` stress scoring combined with `pressure_events.csv`, open `work_orders.csv` SLA age, and per-DMA `live`/`stale`/`offline` sensor freshness.

#### `R3` — Citizen Reports NLP (`citizen_nlp.py`)
- **Non-technical:** Reads Bangla, English, and Banglish reports, resolves landmarks to zones, and deduplicates viral repost floods.
- **Technical:** Bangla/English/Banglish normalization, `landmark_gazetteer.csv` resolution (flagging ambiguous landmarks for review), and semantic clustering using concept-expanded CPU TF-IDF fallback (or locally cached `istiaqfuad/triBne-e5-small` when `WATERLOSS_PREFER_GPU=1`).

#### `R4` — Impact Ranker + Fallback (`impact_ranker.py`)
- **Non-technical:** Prioritizes zones using critical sites and tonight's crew limits—and switches to a deterministic rule fallback if the model fails.
- **Technical:** `LGBMClassifier` leak risk combined with `critical_sites.csv` and `crews.csv` shift capacity, plus a deterministic rule-based fallback (`model_down`).

---

### Stage 4: Fusion Policy (`FUS` — `backend/engine/fusion.py`)

- **Non-technical:** Cross-checks the 4 specialists for agreement or conflict, lowers confidence when feeds are stale or contradictory, and enforces human review before dispatch.
- **Technical:** Resolves cross-role conflict (Scenario B report flood + flat SCADA → `verify-first`, lower confidence, `review_required=True`), freezes ranks and caps confidence on stale/offline feeds (Scenario C), explains overlapping causes (Scenario D), fuses remaining roles on `role_down`, and generates EN + বাংলা alerts strictly bound to stored metrics.

---

### Stage 5: App & Workflow (`API` → `UI`)

#### `API` — FastAPI + SQLite (+ Cache Fallback) (`backend/app/main.py`, `backend/app/db.py`)
- **Non-technical:** Connects the intelligence engine to the dashboard, persists human case ownership and audit logs, and serves a cached read-only snapshot if the database fails.
- **Technical:** Exposes queue, scenario replay, CSV ingest, resilience toggles (`POST /api/resilience` for `model_down`, `role_down`, `db_down`), case workflow transitions (`assign`, `ack`, `escalate`, `close`, `false_positive`), and case audit JSON export.

#### `UI` — `Water Loss Command.html`
- **Non-technical:** Operator console for triage, inspection, crew assignment, and resilience testing.
- **Technical:** Displays ranked Queue, Ward Map (Leaflet + OpenStreetMap with offline SVG fallback), Case details + EN/বাংলা alert, Signals & Fusion breakdown, Ownership & Audit workflow, and System Status (feed freshness, rejected rows, CSV upload, resilience toggles).

---

### Stage 6: Monitoring and Load (`OBS` & `LT`)

#### `OBS` — `/health`, `/metrics`, JSON Logs (`docs/OBSERVABILITY.md`)
- **Non-technical:** Shows service health, ingest/fusion counts, and PII-safe operational logs.
- **Technical:** `/health` and `/metrics` endpoints plus redacted structured JSON logs, launched reproducibly via `docker compose up --build`.

#### `LT` — Load Test (`load_test/run_load_test.py`, `docs/LOAD_TEST.md`)
- **Non-technical:** Verifies the platform stays fast and error-free under concurrent requests.
- **Technical:** Benchmarks concurrent API traffic and writes latency (`p50`/`p95`) and error-rate results to `docs/LOAD_TEST.md`.

---

## Section 13 Deliverables Map

| Deliverable | Repo Location |
|---|---|
| 1. Working end-to-end app | `backend/engine/` + `backend/app/` + `Water Loss Command.html` |
| 2. Setup & deploy instructions | `README.md`, `Dockerfile`, `docker-compose.yml` |
| 3. Architecture diagram | `docs/ARCHITECTURE.md` + `docs/architecture.png` |
| 4. Intelligence roles & validation | `backend/engine/roles/` + `tests/` + `docs/INTELLIGENCE_VALIDATION.md` |
| 5. Operator UI | `Water Loss Command.html` |
| 6. Data & Responsible-design notes | `docs/DATA_NOTE.md` + `docs/RESPONSIBLE_DESIGN.md` |
| 7. Observability evidence | `/health`, `/metrics` + `docs/OBSERVABILITY.md` |
| 8. Resilience demo | `POST /api/resilience` (`model_down`, `role_down`, `db_down`) + Scenario C + `invalid_ingest.csv` |
| 9. Load-test method & results | `load_test/run_load_test.py` + `docs/LOAD_TEST.md` |
| 10. Live demo ready | Rehearsed Scenarios **B** & **C**, case workflow, resilience, and load evidence |
