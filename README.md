# Sosta WASA by ResooL

*Water Loss & Leak Prioritization Command Platform · NSUCEC NeuraHack 2026 Final (`NSU-NeuraHack-2026-Final`)*

An end-to-end decision-support command platform for municipal Non-Revenue Water (NRW) and leak triage across 8 District Metered Areas (DMAs) in Dhaka. Built to operate cleanly on CPU without auto-shutoff valves, auto-billing changes, or water-theft verdicts: it combines Draft 2020-12 schema-strict multi-source ingest, **4 independent CPU intelligence roles**, a **conflict- & staleness-aware Fusion Policy Engine**, **Open-Meteo weather/rainfall disambiguation**, human-owned SQLite case workflows, interactive operator UI + OpenStreetMap/Offline-SVG ward map, chaos-resilience toggles, observability endpoints (`/health`, `/metrics`, PII-redacted JSON logs), and CI + load-test evidence.

---

## 1. Quick Start (Clean-Machine Launch)

### Option A — Docker Compose (Recommended One-Command Launch)
**Prerequisites:** Docker Engine + Docker Compose v2 (`docker compose`). No GPU or manual pre-cleaning required.

```bash
git clone https://github.com/shafiUIU/NSU-NeuraHack-2026-Final.git
cd NSU-NeuraHack-2026-Final
docker compose up --build -d
```

Verify container health and open **`http://localhost:8000/`**:
```bash
docker compose ps
curl -fsS http://127.0.0.1:8000/health
curl -fsS http://127.0.0.1:8000/metrics
```
Expected `/health` output:
`{"status":"ok","engine_loaded":true,"db_status":"ok","model_version":"impact-ranker-lgbm v1.0","policy_version":"fusion-policy v1.0","scenario":"base"}`

### Option B — Local Python (`uvicorn`)
**Prerequisites:** Python `3.12+`.
```bash
pip install -r requirements.txt
uvicorn backend.app.main:app --host 0.0.0.0 --port 8000
```
- `WATERLOSS_PREFER_GPU=0` *(default in Docker & API)*: runs deterministic concept-expanded char-ngram TF-IDF (`tfidf_bilingual_cpu`) on CPU with zero large weight downloads.
- `WATERLOSS_PREFER_GPU=1` *(optional on CUDA machines with cached HuggingFace snapshot)*: enables local `istiaqfuad/triBne-e5-small` (`384`-d embeddings).
- `WATERLOSS_DB_PATH`: overrides SQLite state location (defaults to `data/app_state.sqlite` locally and `/app/data/app_state.sqlite` inside Docker).

---

## 2. Deliverables & Verification Summary (Problem Statement Sections 13–14)

| Requirement / Track | Status | Repo Implementation & Verified Evidence |
|---|---|---|
| **1. Working end-to-end app** | Verified | [`backend/engine/`](backend/engine/) + [`backend/app/`](backend/app/) + [`Sosta WASA by ResooL.html`](Sosta%20WASA%20by%20ResooL.html) |
| **2. Clean-machine deploy & CI** | Verified | [`Dockerfile`](Dockerfile), [`docker-compose.yml`](docker-compose.yml), [`requirements.txt`](requirements.txt), [`.github/workflows/ci.yml`](.github/workflows/ci.yml) |
| **3. Architecture diagram** | Verified | [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) + [`docs/architecture.png`](docs/architecture.png) |
| **4. ≥3 AI roles & zero-leakage validation** | Verified | 4 roles in [`backend/engine/roles/`](backend/engine/roles/) + [`docs/INTELLIGENCE_VALIDATION.md`](docs/INTELLIGENCE_VALIDATION.md) (`ROC-AUC 0.9483` unseen temporal split) |
| **5. Operator UI (queue, roles, map, cases, EN/বাংলা)** | Verified | Opening `#role-gate` + bottom floating `#role-dock` (`Coordinator`, `Crew lead`, `NRW analyst`), `Queue`, top-nav `Why this rank`, `Leaflet+OSM` / `Offline SVG` map (`8` polygons, `37` sites, landmark citizen markers), titled `Evidence`, EN & বাংলা (`Hind Siliguri`) alerts, crew constraints (`409`) |
| **6. Data note & Responsible design** | Verified | [`docs/DATA_NOTE.md`](docs/DATA_NOTE.md) + [`docs/RESPONSIBLE_DESIGN.md`](docs/RESPONSIBLE_DESIGN.md) |
| **7. Observability (`/health`, `/metrics`, logs)** | Verified | [`docs/OBSERVABILITY.md`](docs/OBSERVABILITY.md) + PII-redacted JSON event stream |
| **8. Resilience (`model_down`, `role_down`, `db_down`, B/C, `invalid_ingest`)** | Verified | Fallback rule ranker (`v0.1`), 3-role gap surfacing, `503` cached read-only DB mode, `6/6` invalid CSV rejection |
| **9. Concurrent HTTP load test** | Verified | `GET /api/state`: **`456.6 RPS`** (`p50=41.32 ms`, `p95=53.69 ms`, **`0%` errors**) → [`docs/LOAD_TEST.md`](docs/LOAD_TEST.md) |
| **10. Judge demo runbook** | Verified | 4-minute Person 1 + Person 2 walkthrough → [`docs/DEMO_SCRIPT.md`](docs/DEMO_SCRIPT.md) |
| *Recommended extras* | Verified | **`16/16`** automated tests ([`tests/run_tests.py`](tests/run_tests.py)), `model_version`/`policy_version` API metadata, per-case `Export audit JSON` (`/api/cases/{dma_id}/audit`) |
| *Optional bonus (Section 6)* | Verified | **Open-Meteo Dhaka weather & 7-day rainfall disambiguation (`0.0 mm` dry-spell check)** on every Case & Signals view |

---

## 3. Data Pack Loading, Quirks & Extension Provenance

All files inside [`Data_Pack/`](Data_Pack/) remain strictly untouched. On startup (`WaterLossEngine.load_baseline()` in [`backend/engine/service.py`](backend/engine/service.py)):
1. Validates all 8 starter tables (`dma_master`, `dma_metrics`, `citizen_reports`, `work_orders`, `pressure_events`, `critical_sites`, `crews`, `landmark_gazetteer`) and Scenario **C** / **E** JSON overlays against all 10 Draft 2020-12 schemas in `Data_Pack/schemas/`.
2. Merges clearly provenance-tagged extensions from `data/extended/` (`46`-day multi-week history across all `8` DMAs = `368` daily metric rows with `night_flow_kl_h < inflow_kl/24.0` invariant holding on `368/368` rows; `37` critical sites = `5` starter + `32` OSM Photon sites; `8/8` GeoJSON polygons) and [`data/external/dhaka_weather_openmeteo_2025.csv`](data/external/dhaka_weather_openmeteo_2025.csv) (`50` daily Dhaka observations). Original rows are preserved verbatim (`data_origin="original_datapack"`).
3. Handles raw starter quirks cleanly in [`backend/engine/ingest.py`](backend/engine/ingest.py): splits pipe-separated `data_quality_flags` into schema arrays, converts literal `"null"` in `assignee_role`, catches Banglish tagged `"en"`, flags bare ambiguous `"Mirpur"` mentions, parses `Z`/offset ISO timestamps while respecting nullable `ts_end`, and scrubs Bangladesh mobile numbers (`[REDACTED_PHONE]`), emails (`[REDACTED_EMAIL]`), and complaint text (`[REDACTED_TEXT:<len>ch]`).
4. Automatically audits [`Data_Pack/samples/invalid_ingest.csv`](Data_Pack/samples/invalid_ingest.csv) on startup, rejecting and logging all **6 malformed rows** into **System status**.

---

## 4. Architecture, 4 Intelligence Roles & Scenarios (A–E)

![Sosta WASA by ResooL Architecture Diagram](docs/architecture.png)

<details>
<summary><b>Interactive Mermaid Flowchart &amp; 6-Stage Data Flow (`ingest → roles → fusion → app → monitoring`)</b></summary>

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
    UI["Sosta WASA by ResooL UI"]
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

</details>

| Stage | Module(s) | Core Responsibility |
|---|---|---|
| **1. Data & Replay** | `Data_Pack/`, `data/extended/`, `data/external/` | 8 starter tables + 46-day extended history (`368` metric rows) + Open-Meteo Dhaka weather + Scenarios **A–E** |
| **2. Ingest & Validation** | [`backend/engine/ingest.py`](backend/engine/ingest.py) | Draft 2020-12 validation, pipe-flag & `"null"` normalization, PII redaction, `6/6` `invalid_ingest.csv` quarantine |
| **3. Intelligence Roles** | [`backend/engine/roles/`](backend/engine/roles/) | 4 CPU-ready roles (`temporal`, `hydraulic`, `citizen_nlp`, `impact_ranker`) + deterministic `fallback-rules v0.1` |
| **4. Fusion Policy** | [`backend/engine/fusion.py`](backend/engine/fusion.py) | Cross-role conflict resolution, Scenario **C** stale/offline rank freeze + caps, evidence-bound EN/বাংলা alerts |
| **5. App & Workflow** | [`backend/app/`](backend/app/), [`Sosta WASA by ResooL.html`](Sosta%20WASA%20by%20ResooL.html) | FastAPI REST API, SQLite ownership/audit + `503` cached read-only fallback, Queue + Ward map + Case UI |
| **6. Monitoring & Load** | `/health`, `/metrics`, [`load_test/run_load_test.py`](load_test/run_load_test.py) | PII-redacted JSON logs, runtime latency/error telemetry, concurrent benchmarks ([`docs/LOAD_TEST.md`](docs/LOAD_TEST.md)) |

Full stage-by-stage walkthrough: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

- **Role 1 — Temporal / NRW Anomaly ([`temporal.py`](backend/engine/roles/temporal.py)):** Strict causal `shift(1)` 14-day rolling baselines, positive CUSUM drift tracking, `IsolationForest(n_estimators=200)` fitted strictly on normal history, billing-batch negative apparent-loss separation, and Open-Meteo `rain_7d_mm` trailing 7-day rainfall + `heat_anomaly_c` context.
- **Role 2 — Hydraulic & WO Stress ([`hydraulic.py`](backend/engine/roles/hydraulic.py)):** 72h recent pressure alerts, calibrated `LogisticRegression`, open work-order age & SLA urgency, `illegal_connection_review` audit-only safety labeling, and per-DMA `live`/`stale`/`offline` sensor health retaining original observation timestamps (`metric obs ... retained`).
- **Role 3 — Citizen Reports NLP ([`citizen_nlp.py`](backend/engine/roles/citizen_nlp.py)):** Unicode NFC + Bangla numeral normalization (`০-৯ → 0-9`), drainage negation disambiguation (`জলাবদ্ধতা না`), 4-tier gazetteer/centroid linking, and union-find deduplication (`120 min`, cosine `>= 0.56`) via `triBne-e5-small` (GPU) or concept-expanded char-ngram TF-IDF (`tfidf_bilingual_cpu`).
- **Role 4 — Impact Ranker + Fallback ([`impact_ranker.py`](backend/engine/roles/impact_ranker.py)):** `LGBMClassifier` leak risk (`30%`) blended with multi-criteria impact weights (`70%`: night-flow `30%`, reports `20%`, critical sites `20%`, WO age `15%`, SLA `15%`) and `crews.csv` night capacity—switching automatically to deterministic `fallback-rules v0.1` (`night 60% + critical 40%`) when `model_down=True`.
- **Fusion Policy Layer ([`fusion.py`](backend/engine/fusion.py)):** Adjudicates conflicts, freezes rank order on Scenario **C** sensor outages, emits confidence caps + `review_required`, generates evidence-bound **English & বাংলা** operator alerts, and feeds human-owned SQLite workflows ([`backend/app/db.py`](backend/app/db.py)).

### 3 Strictly Separated Operator Roles (`#role-gate` + Floating `#role-dock`)
Starts on a 3-card role chooser (`#role-gate`, skipped on direct hash deep-links) synced with a fixed middle-bottom floating dock (`#role-dock`), enforcing strict per-role visibility and `HTTP 409` crew/state guards:
- **Control-room coordinator (`Coordinator`):** Sees `#1–#8` ranked priorities, `Crews tonight` slot capacity (`CREW-N1` `2` acoustic slots, `CREW-N2` `1` excavation slot), **`Fits tonight's crew`** badges, and full **Assign / Acknowledge / Escalate / Close case** controls (`409` blocks off-shift day crews, capacity overflow, billing artifacts, and excavation under `review_required`).
- **Field crew lead (`Crew lead`):** Assigned field cases surface first (**`Assigned to field`**), every queue card displays a **`Next step:`** inspection instruction, fleet dispatch controls hide, and Case focuses on **Acknowledge** and **Close case**.
- **NRW analyst (`NRW analyst`):** Every queue card displays a **`Caveat / check:`** warning (billing glitches, stale/offline sensors, attribution notes), top-nav **`Why this rank`** highlights signal conflicts, and Case replaces dispatch controls with **Document a false positive** (`/api/cases/{dma_id}/fp`).

### Scenario Replay Summary (UI Bar, API, or CLI)
| Scenario | Focus DMA | Expected Behavior Verified Live |
|---|---|---|
| **A · Billing spike** | `DMA-JTR-002` | Negative apparent loss (`-150 kL`) with flat inflow → flagged `billing_batch` artifact (`conf=0.52`, `review=True`), not a physical leak |
| **B · Report flood** | `DMA-DHN-003` | `11` recent posts (`10` burst + `1` baseline) clustered into `3` clusters across Bangla/English/Banglish vs flat SCADA + `0.0 mm` 7d rain → `verify-first` acoustic check (`conf=0.38`, `review=True`) |
| **C · Stale pressure** | `DMA-GUL-014`, `DMA-MDP-007` | `SNS-GUL-14A` `stale` (`conf=0.35`) & `SNS-MDP-007B` `offline` (`conf=0.25`); original `2025-12-01 00:00 UTC` obs kept alongside `last_live_at` & `18:00 UTC` overlay; rank frozen (`Rank frozen`) |
| **D · Heat + leak** | `DMA-MDP-007` | Daytime heat demand surge + persistent overnight leak explained via multi-cause narrative (`conf=0.64`) + weather context (`2025-12-03`, `0.0 mm`) |
| **E · Case closure** | `DMA-GUL-014` (`WO-8831`) | Preserves `owner=crew_lead_night`, closes audit log (`leak_repaired`), frees `CREW-N2` to `available`, drops DMA to Rank #8 (`Closed`) |

**Replay via CLI or HTTP API:**
```bash
# CLI scenarios
python -m backend.engine.service --scenario B
python -m backend.engine.service --scenario C

# API scenario replay & resilience toggles
curl -X POST http://127.0.0.1:8000/api/scenarios/B/replay
curl -X POST http://127.0.0.1:8000/api/scenarios/C/replay
curl -X POST http://127.0.0.1:8000/api/resilience -H "Content-Type: application/json" -d '{"model_down":true}'
```

---

## 5. Tests, Training, Benchmarks & Documentation Index

```bash
# Re-train IsolationForest, LogisticRegression & LightGBM (strict unseen evaluation, zero leakage)
python backend/engine/train.py

# Run full unit & API integration suite (16 tests)
python tests/run_tests.py

# Run concurrent HTTP load test & refresh docs/LOAD_TEST.md + docs/OBSERVABILITY.md
python load_test/run_load_test.py
```

### Complete Documentation Index
- Architecture diagram & stage walkthrough: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) ([`docs/architecture.png`](docs/architecture.png))
- Data generation, external sources (Open-Meteo, OpenStreetMap Photon) & limitations: [`docs/DATA_NOTE.md`](docs/DATA_NOTE.md)
- Intelligence validation, unseen temporal split & holdout results: [`docs/INTELLIGENCE_VALIDATION.md`](docs/INTELLIGENCE_VALIDATION.md)
- Responsible-design, PII redaction & human-review guardrails: [`docs/RESPONSIBLE_DESIGN.md`](docs/RESPONSIBLE_DESIGN.md)
- Observability evidence (`/health`, `/metrics`, PII-redacted JSON logs): [`docs/OBSERVABILITY.md`](docs/OBSERVABILITY.md)
- Concurrent HTTP load-test report (`0%` error rate): [`docs/LOAD_TEST.md`](docs/LOAD_TEST.md)
- Automated GitHub Actions CI pipeline: [`.github/workflows/ci.yml`](.github/workflows/ci.yml)
- 4-minute judge demonstration runbook (Section 14 aligned): [`docs/DEMO_SCRIPT.md`](docs/DEMO_SCRIPT.md)
- Plain-English non-technical system overview: [`docs/NON_TECHNICAL_OVERVIEW.md`](docs/NON_TECHNICAL_OVERVIEW.md)
- Plain-language judge pitch cheat sheet (Word): [`docs/Judge_Pitch_Sosta_WASA_by_ResooL.docx`](docs/Judge_Pitch_Sosta_WASA_by_ResooL.docx)
- Complete walkthrough & technical guide (architecture rationale, 3 roles, model choices, navigation, Part 2 reference): [`docs/REHEARSAL_WALKTHROUGH.md`](docs/REHEARSAL_WALKTHROUGH.md) · PDF export: [`docs/WASA-ResooL.pdf`](docs/WASA-ResooL.pdf)
