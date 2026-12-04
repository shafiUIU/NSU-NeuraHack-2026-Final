# Sosta WASA by ResooL (Water Loss & Leak Prioritization Command Platform) — Rehearsal Master Guide

This guide has **two halves** to help you ace both executive storytelling and deep technical judge Q&A:
- **Part 1 — Non-Technical Demonstration (Plain English):** Walk anyone (a utility director, mayor, or non-technical judge) through every feature without jargon.
- **Part 2 — Exhaustive Technical Reference (Every Minute Detail):** Exact formulas, thresholds, feature lists, hyperparameters, schemas, regexes, SQLite tables, API contracts, UI behaviors, tests, and deployment configs verified straight from the repository.

---

# Part 1: Non-Technical Feature Walkthrough (Plain-English Story)

Imagine it is **6:00 PM on a busy evening in Dhaka**. A city water control room overlooks eight neighborhood water zones (**DMAs**). Water pipes run underground—when a pipe bursts or leaks silently at night, thousands of liters of treated drinking water vanish into the ground before reaching anyone's tap. Meanwhile, the utility only has **one acoustic check crew (`CREW-N1`, capacity 2 jobs)** free tonight because the repair crew (`CREW-N2`, capacity 1 job) is already out fixing an active job (`DMA-GUL-014` `WO-8831`), and all day crews (`CREW-D1/D2/D3`) are off shift.

Behind the scenes, the platform runs locally as a single **FastAPI + SQLite + single-file HTML SPA (`Sosta WASA by ResooL.html`)** serving **8 Dhaka DMAs** built by merging the untouched `Data_Pack` starter baseline (`17` daily rows) with a seeded **46-day multi-week history (`368` DMA-day rows)**, **`37` critical sites** (`5` starter + `32` deduplicated OpenStreetMap Photon POIs), **`153` citizen complaints**, and **`50` days of Open-Meteo Dhaka weather (`2025-10-15` to `2025-12-03`)**. At the same time, noisy data floods the control room:
- Some neighborhoods have **silent night-time leaks**.
- Elsewhere, a **monthly billing update** makes meter totals spike overnight even though no extra water entered the pipes.
- On social media and hotlines, **dozens of repeated posts** suddenly claim *"no water!"*—mixing English, Bangla, and Romanized Banglish—often repeating the exact same rumor near a popular landmark without GPS coordinates.
- A **hot day** pushes up daytime drinking and cooling usage while hiding an underlying pipe leak underneath.
- Mid-shift, **pressure sensors go stale or offline** in two busy zones.

**What our platform does:** Instead of showing a sea of scary red lights or guessing blindly, it acts like a calm, transparent operations partner. It brings four independent CPU intelligence modules together under one policy "referee," ranks where the limited crew should go first, formats evidence-bound alerts in plain English and **বাংলা**, forces human verification via strict crew/shift guardrails (`HTTP 409`/`503`), and lowers confidence automatically whenever data is missing, late, or contradictory.

---

### Feature 1: The Smart Priority Queue, Role Switcher & Crew Reality Check (`Queue`)

When an operator first opens **Sosta WASA by ResooL**, they immediately **choose their operator role** via a 3-card opening overlay (`#role-gate`, skipped automatically on deep-link URLs like `#case-GUL`), and a fixed **middle-bottom frosted-glass pill dock (`#role-dock`)** lets them switch roles anytime (tagging every API transition with `Acting as: <role>`). Based on the selected role, the UI strictly reveals only that role's capabilities:
- **Control-room coordinator:** Sees ranked priorities, `Crews tonight (crews.csv)` live slot availability calculated dynamically against SQLite state, **`Fits tonight's crew`** eligibility badges (matching `CREW-N1` vs `CREW-N2` slots and flagging verify-first blocks), and full dispatch + resolution controls (**Assign**, **Acknowledge**, **Escalate**, **Close case**).
- **Field crew lead:** Fleet capacity and fleet `Assign`/`Escalate` controls are hidden; assigned field cases automatically sort to the top with an **`Assigned to field`** badge, an extra **`Next step:`** tactical line appears on every queue card explaining *where to inspect* (e.g., *"Verify first: send 1 check crew for acoustic/pressure check, no excavation"*), and Case controls focus strictly on **Acknowledge** and **Close case**.
- **NRW analyst:** Fleet capacity and dispatch controls (**Assign**, **Acknowledge**, **Escalate**, **Close**) are hidden; an extra **`Caveat / check:`** line highlights billing glitches, stale feeds, and verification caveats on every queue card, `Why this rank` displays an analyst signal-conflict banner, and Case provides a dedicated **Document a false positive** panel (`POST /api/cases/{dma_id}/fp`) instead of dispatch controls.
- *Tiny Technical Detail — Queue Ordering Engine:* Active cases sort by `70%` multi-criteria operational score + `30%` LightGBM leak risk (`raw_priority_score`), while `Closed` and `False positive` cases drop automatically to the bottom—except under sensor outages (**Scenario C**), where `baseline_rank_order` locks positions (`Rank frozen`) so silent feeds never drop critical zones.

---

### Feature 2: Interactive Neighborhood Ward Map (`Ward map` + `Offline SVG`)

Clicking **`Ward map`** renders the entire city operationally on a live **`Leaflet 1.9.4 + OpenStreetMap`** canvas with zero external build dependencies:
- **All 8/8 neighborhood boundaries:** Renders GeoJSON polygons from `dma_boundaries_extended.geojson`, preserving the utility's `2` original polygons (`DMA-GUL-014`, `DMA-MDP-007`) as solid outlines (`data_origin="original_datapack"`) and displaying the `6` generated service zones as dashed outlines.
- **37 Critical Community Sites:** Hospitals, clinics, and schools (`5` utility starter sites + `32` deduplicated OpenStreetMap Photon POIs within ~`1.2 km`) appear as amber markers weighted directly inside the Impact Ranker (`hospital: 38`, `clinic: 28`, `school: 20`).
- **4-Stage Landmark Geo-Linked Citizen Complaints:** Purple complaint markers render safely **without exposing raw complaint text** (`report_points` strips `text` at the API boundary). Even when citizens omit GPS coordinates, `link_report_to_dma` resolves their pin across 4 ordered tiers: (1) valid `dma_id_hint` (`0.96` confidence), (2) word-boundary longest alias match against `landmark_gazetteer` (`0.85`), (3) raw `(lat, lon)` nearest-centroid match within `0.025°` (`0.70`), or (4) gazetteer centroid imputation (`coords_imputed=True`, flagging ambiguous bare tokens like plain `"Mirpur"`).
- **One-Click Case Jump & Zero-Internet Failsafe (`Offline SVG` button):** Clicking any DMA bubble opens its score, confidence, pattern, and **`Open case`** button. If conference Wi-Fi or map tile servers go offline, clicking **`Offline SVG`** draws a self-contained browser vector map whose **`svgFallbackHtml` label placer** runs a **greedy 8-candidate bounding-box collision avoider** (`right`, `left`, `top`, `bottom`, and diagonals) with `3px` white stroke halos so all 8 central Dhaka labels remain 100% readable at desktop (`1280×800`) and mobile (`375×812`) sizes.

---

### Feature 3: Inside a Case — Evidence, Impact, Bilingual Alert & Weather (`Case`)

Clicking any zone opens a single unified **Case Briefing** modeled on how utility shift engineers audit and sign off work orders:
- **Titled Evidence Bullets (`evLineHtml`):** Every evidence bullet opens with a bold domain title pulled directly from Roles 1–4 (such as **`Night-time flow vs baseline:`**, **`Lost liters per day (apparent loss):`**, **`Citizen complaints:`**, **`Pressure alert:`**, **`Open work order:`**, and **`Nearby critical site(s):`**)—strictly computed from stored CSV/JSON values, never invented prose.
- **Impact, Next step & Caveat:** Quantifies estimated apparent loss (`inflow_kl - metered_consumption_kl`), names nearby critical facilities, gives non-destructive physical instructions (acoustic listening before digging), and surfaces uncertainties honestly (stale timestamps, conflicting sensors, or attribution split warnings).
- **Evidence-Bound Bilingual Operator Alert (`English` / `বাংলা`):** A one-click switch translates alerts via `_format_bn_alert` in `fusion.py` using `Hind Siliguri` typography and exact Bengali numerals (`০-৯`), strictly substituting stored values (`conf`, `night_flow_kl_h`, `nf_pct_vs_baseline`, `metered_kl`, `inflow_kl`, `raw_count`, `distinct_clusters`, and `feed_status`) without generative hallucinations or theft accusations.
- **Dhaka Weather & Rainfall Disambiguation (`Open-Meteo`):** Right below the alert (and mirrored in **Why this rank**) sits `weatherCardHtml(c)`, displaying **Observation-day rainfall**, **7-day cumulative rainfall**, **Daily max temperature**, and **14-day heat anomaly** from `dhaka_weather_openmeteo_2025.csv` (`23.77°N, 90.39°E`). `compute_causal_series_features` precomputes a causal time-indexed `7D` rolling rainfall window (`rain_7d_mm`) and joins by date (with NaN-safe fallbacks for unseen future uploads). When `rain_7d_mm <= 0.2` (like Scenario **B**'s **`0.0 mm`** over 7 days), operators immediately confirm dry weather so monsoon rainwater logging cannot explain citizen flood/outage chatter.

---

### Feature 4: "Why This Rank?" — The 4 ML Specialists, Training & Fusion (`Signals and fusion`)

When a judge asks *"Which ML models did you use, how were they trained without cheating, and how do scores combine?"*, click **`Why this rank`** right in the top bar (or **`Why this rank? (4 AI roles) →`** in the Case header) and switch across any of the 8 DMAs using the zone selector (`#sig-dma-select`):
1. **5 Visual Score Bars:** Shows exact multi-criteria weights (`FACTOR_WEIGHTS`): **Night-flow uplift (`30%`)**, **Citizen reports (`20%`)**, **Critical sites nearby (`20%`)**, **Work-order age (`15%`)**, and **SLA pressure (`15%`)**.
2. **How Our Models Were Trained (`backend/engine/train.py`, Zero-Leakage Temporal Split):**
   - We enforce a strict chronological holdout: **trained exclusively on `< 2025-11-28` (`336` DMA-day rows, `25` physical leaks)** and evaluated untouched on **`>= 2025-11-28` original `Data_Pack` rows (`32` rows, `3` physical leaks)** plus completed holdout injections (`DMA-BRD-005` positive leak vs `DMA-UTT-011` negative control).
   - `ground_truth_tag` and all `target_*` columns are strictly excluded from `TEMPORAL_FEATURES`, `HYDRAULIC_FEATURES`, and `RANKER_FEATURES` (enforced by automated unit test `test_no_ground_truth_leakage_in_feature_lists`), and every rolling statistic calls `.shift(1)` so future days never leak backward.
3. **The 4 Independent Intelligence Roles (`backend/engine/roles/`):**
   - **Temporal anomaly (Water-Meter Historian — Causal Rolling + CUSUM + `IsolationForest`):** Compares tonight's overnight flow against each zone's strictly shifted `.shift(1)` **14-day baseline** and positive **CUSUM drift accumulator** (`alpha=0.85, slack=0.45`), scores multivariate anomaly probability with **`StandardScaler` + `IsolationForest(n_estimators=200, contamination=0.05)`** fitted *solely* on normal non-leak training rows (`target_ground_truth_tag == "normal"`), cross-checks Open-Meteo `rain_7d_mm` & heat co-jumps (`metered +4.5%` and `inflow +4.0%` with flat night flow), and isolates **billing-batch glitches** (`billing_batch` flag or negative `apparent_loss_kl < -5.0` with flat night flow).
   - **Hydraulic stress (Pressure & Ticket Tracker — Calibrated `LogisticRegression` + Feed Monitor):** Scores 72-hour recent pressure alarms (`low=1, medium=2, high=3`), open work-order age (`max_open_wo_age_days`), and SLA countdown using **`StandardScaler` + balanced `LogisticRegression(class_weight="balanced", max_iter=500)`** (`55%` ML stress + `45%` backlog age), while tracking per-sensor `live` / `stale` / `offline` status independently and preserving original metric timestamps (`metric obs ... retained`).
   - **Citizen reports (Bilingual Reader — Dual-Mode Embeddings + Union-Find Clustering):** Normalizes Unicode `NFC` + Bangla numerals (`০-৯ → 0-9`), detects Banglish mislabelled as `"en"` using a **`31`-token Banglish lexicon**, catches drainage negations (`জলাবদ্ধতা না` / `not waterlog`) via regex, resolves landmarks across 4 geo stages, encodes text via **`istiaqfuad/triBne-e5-small`** (`384`-d GPU) or deterministic concept-expanded **`TfidfVectorizer(char_wb, ngram 3–5)`** (`WATERLOSS_PREFER_GPU=0` CPU default), and merges duplicates within `<= 120 min` at `cosine >= 0.56` via **Union-Find** so 10 viral reposts become distinct clusters. It *never* infers leak causes alone.
   - **Impact ranker (Community Impact + Leak Risk Estimator — `LGBMClassifier` + Deterministic Rule Fallback):** Evaluates **`LGBMClassifier(n_estimators=120, lr=0.06, max_depth=4, num_leaves=12)`** across **20 leakage-free features**, achieving **`0.9483` unseen temporal ROC-AUC** (`99.96%` risk on holdout leak `DMA-BRD-005` vs `0.04%` on normal `DMA-UTT-011`). Final ranking blends **`70%` 5-factor operational criteria + `30%` LightGBM leak probability**—and switches instantaneously to deterministic **`fallback-rules v0.1`** (`60%` night flow + `40%` critical sites) if the ML service goes down.
4. **The Referee (`Fusion policy` — `fusion.py`, 7-Level Precedence + Uncertainty Caps):** Adjudicates conflicts across all 4 roles (rather than blindly averaging), enforces automatic **confidence caps and `Review required` safety gates** (`stale <= 35%`, `offline <= 25%`, `model_down <= 40%`, `role_down -12%`, any `conf < 50% -> review=True`), generates counterfactual **`Alternatives considered`** explaining what ruled out billing errors or rain runoff, and emits the **multi-cause overlap narrative** when heat and leaks collide.

---

### Feature 5: Replaying Real-World Drama Scenarios (`A`–`E`)

The top bar replays 5 reproducible crisis bundles directly from `Data_Pack/scenarios/` (`POST /api/scenarios/{id}/replay`), recomputing all 4 roles + fusion live:
- **Scenario A — Billing Batch Spike (`DMA-JTR-002`):** Metered consumption jumps to `612 kL`, while inflow stays flat (`462 kL`), yielding **negative** unbilled water (`-150 kL`) with `nf_zscore_14d < 1.2` and `billing_batch` flag. Temporal flags an artifact (`temporal_score=22`), Fusion overrides Roles 2 & 3 to `conflicts`, sets confidence to **`52%`**, turns on **`Review required`**, routes to **NRW analyst**, and API guardrails actively reject field crew assignment (`HTTP 409`).
- **Scenario B — Report Flood vs. Flat Meters (`DMA-DHN-003`):** Injects 10 Dhanmondi burst posts + 1 baseline = **11 recent complaints** across Bangla, English, and Banglish (`report_points` map pins jump from `5` to `15`). Role 3 resolves landmarks to `DMA-DHN-003` and `Union-Find` compresses `8` cross-lingual duplicates (`dup_ratio = 0.727`) into **3 distinct clusters**. Meanwhile, night flow stays flat (`nf_z < 1.0`, `< +6%`) and Open-Meteo proves **`0.0 mm` rain today and over the past 7 days**. Fusion flags **`Report-driven suspicion (verify-first)`**, drops confidence to **`38%`**, turns on **`Review required`**, blocks heavy excavation crews (`HTTP 409`), and instructs **`CREW-N1`**: *acoustic/pressure verification only—no digging.*
- **Scenario C — Stale & Offline Pressure Sensors (`DMA-GUL-014` & `DMA-MDP-007`):** Applies `pressure_feed_status.json` via `hydraulic.py` without mutating `metrics_df`: `SNS-GUL-14A` is marked **stale** (`last_live_at = 14:32 UTC`) and `SNS-MDP-007B` **offline** (`10:05 UTC`), preserving original observation clocks (`metric obs 2025-12-01 00:00 UTC retained` alongside `overlay 18:00 UTC`). Fusion caps confidence at **`35%`** (stale) and **`25%`** (offline), mandates **`Review required`**, blocks excavation (`HTTP 409`), and **freezes the priority order (`Rank frozen`)** to `baseline_rank_order`.
- **Scenario D — Heat Wave + Real Leak Overlap (`DMA-MDP-007`):** Both elevated overnight leakage (`nf_z >= 2.0` / `24.3 kL/h`) and daytime heat co-jump (`metered +6.4%`) trigger Rule #4 (`Heat demand surge + suspected leak overlap`), attaching an Open-Meteo dry-weather note (`2025-12-03`, `0.0 mm` rain) and a **Multi-cause Narrative** separating daytime demand from persistent night loss (`64%` confidence).
- **Scenario E — Clean Repair & Crew Release (`DMA-GUL-014` / `WO-8831`):** `apply_scenario_e_update` schema-validates `work_order_update.json` onto `WO-8831` (`status="closed"`, `resolution_code="leak_repaired"`). Because overnight flow settled below threshold (`nf_z < 1.5` and `< +12%`), Fusion promotes Rule #1 (`Closed: metrics normalizing after repair`, `conf = 88%`), **preserves `owner="crew_lead_night"`** in the audit log, frees **`CREW-N2`** back to `available`, drops `DMA-GUL-014` to the bottom (`Rank #8`), and schedules 72h monitoring.

---

### Feature 6: Human-Owned Workflow, Crew Constraints & Audit (`Case` — Below Operator Alert)

Automation **never** closes valves, alters customer bills, or dispatches trucks on its own:
- Right below **Operator alert** inside every Case sits **Ownership, crew constraints & workflow**: persisted in ACID SQLite (`case_state` with `(scenario, dma_id)` composite key via `ON CONFLICT DO UPDATE` + append-only `case_audit` table with UTC `HH:MM` timestamps). **`Export audit JSON`** (`GET /api/cases/{dma_id}/audit`) downloads `{dma_id}_audit.json` containing `model_version`, `policy_version`, confidence, `review_required`, and every human transition.
- **5 Enforced Operational Constraints (`_validate_crew_assignment` → `HTTP 409`):** Both UI dropdowns and backend routes strictly block:
  1. **Off-shift crews:** Day crews (`CREW-D1/D2/D3`, `status="off_shift"`) cannot be dispatched at night (`409`).
  2. **Over-capacity crews:** Assigning past `max_jobs_per_shift` (`CREW-N2` `1/1` or `CREW-N1` once `2/2` filled) is blocked (`409`); closing or reassigning immediately frees the slot cleanly.
  3. **Verify-first excavation guard:** Heavy excavation crews (`excavation_repair`, `CREW-N2`) are blocked (`409`) whenever `review=True` (`Scenario B`/`C`) until acoustic verification clears it.
  4. **Billing artifact guard:** Field dispatch is blocked (`409`) when `"billing artifact"` is suspected (`Scenario A`); only analyst false-positive documentation or audit proceeds.
  5. **State lock guard:** Already `Closed` or `False positive` cases cannot be modified (`409`), and `Unassigned` cases cannot be acknowledged or closed (`409`).
- **Safety, Fairness & Ethics Boundaries:** Work orders tagged `illegal_connection_review` never trigger accusations and explicitly print *"Review category only (not theft proof)"*. Operator notes pass through `_redact()` before SQLite insertion.

---

### Feature 7: Surviving Failures & Bad Data (`System status` — Validation, Chaos & Testing)

Inside **`System status`**, operators and judges can inspect ingest defense, toggle live failures, and review observability & load resilience:
1. **How Startup & Live Upload Block All 6 Bad Rows (`invalid_ingest.csv` Gatekeeper in `backend/engine/ingest.py`):**
   Every CSV upload (`/api/ingest/csv`, `/api/ingest/csv_text`) and startup test (`Data_Pack/samples/invalid_ingest.csv`) passes through a strict **4-stage validation pipeline** that catches and quarantines all **6 bad rows** (`accepted=0, rejected=6`):
   - **Stage 1 — Type & Null Coercion (`clean_float`, `clean_nullable_str`):** Rejects non-finite text such as **`Row #5`** (`DMA-MDP-007`, `metered_consumption_kl="abc"`) and converts blank/`"null"` strings cleanly.
   - **Stage 2 — Draft 2020-12 JSON Schema + ISO `date-time` `FormatChecker`:** Validates every row against `Data_Pack/schemas/*.schema.json`—catching **`Row #1`** (`metered_consumption_kl=-50.0`, violates schema `minimum: 0`), **`Row #2`** (`ts="not-a-timestamp"`, fails timezone-aware ISO-8601 `FormatChecker`), **`Row #4`** (`data_quality_flags="unknown_flag"`, split via `parse_quality_flags` and rejected by schema enum against `VALID_QUALITY_FLAGS`), and **`Row #6`** (blank `dma_id`, fails required property check).
   - **Stage 3 — Foreign-Key & Physical Invariant Checks:** Catches **`Row #3`** (`DMA-XXX-999`, valid schema types, rejected because it is absent from `valid_dma_ids` loaded from `dma_master.csv`) and enforces physical flow logic (`night_flow_kl_h < inflow_kl / 24.0`).
   - **Stage 4 — Quarantine & Automatic Regex PII Scrubbing (`_redact_row_for_log`):** Logs every rejected row's exact reason into **Rejected ingest log** while automatically masking Bangladesh mobile numbers (`(?:\+?880?|0)1[3-9]\d{8}` → `[REDACTED_PHONE]`), emails (`[REDACTED_EMAIL]`), and complaint text (`[REDACTED_TEXT:<len>ch]`).
2. **3 Live Failure Toggles (Chaos Buttons via `POST /api/resilience`):**
   - **`Simulate: model service down` (`model_down=True`):** Disables LightGBM; `impact_ranker.py` runs **`fallback-rules v0.1`** (`60%` night flow + `40%` critical sites), caps confidence at `40%`, and mandates `Review required`.
   - **`Simulate: citizen-report role down` (`role_down=True`):** Shuts off Role 3 NLP; fuses cleanly from Temporal, Hydraulic & Impact roles, drops confidence by `12%` (floor `12%`), and displays a visible **`Gap:`** warning explaining missing complaint visibility.
   - **`Simulate: DB failure (read-only cache)` (`db_down=True`):** Triggers `DatabaseUnavailableError` on SQLite calls; `GET /api/state` still serves the live in-memory cached queue (`200 OK`, `db_degraded=True, read_only=True`), while write controls lock cleanly and API mutations return **`HTTP 503`** so zero audit entries can be lost silently.
3. **Production Observability, Testing & Load Proof (`/health`, `/metrics`, `tests/run_tests.py`, `load_test/run_load_test.py`):**
   - **Live Telemetry:** `/metrics` aggregates rolling `p50`/`p95` latencies over the last `500` requests plus an 80-entry PII-redacted JSON event ring buffer.
   - **16 Automated Tests (`tests/run_tests.py`):** Verifies zero `ground_truth_tag` leakage, `6/6` ingest rejection, PII masking, Scenarios `A`–`E`, crew `409` constraints, `db_down` `503` protection, Open-Meteo `0.0 mm` weather exposure, and holdout injection elevation (`16 passed, 0 failed`).
   - **Concurrent Load Benchmark (`load_test/run_load_test.py`):** Runs `httpx.AsyncClient` bursts against an isolated live `uvicorn` server on port `8011` (`GET /api/state`: `200` reqs @ concurrency `20` → **`456.6 RPS`**, `p95 = 53.69 ms`, **`0%` errors**; Scenario B full 4-role recompute + invalid CSV rejection both **`0%` errors**).

---
---

# Part 2: Exhaustive Technical Reference (Minute-Level Details)

Every path, constant, formula, parameter, threshold, SQLite schema, endpoint, and metric below is verified directly against the repository.

---

## 1. Repository Layout & Runtime Architecture

```text
Data_Pack/                           # Read-only hackathon starter pack (untouched)
├── schemas/*.schema.json            # 10 Draft 2020-12 JSON Schemas
├── samples/                         # 8 starter tables + dma_boundaries.geojson + invalid_ingest.csv + holdout_injection.csv
└── scenarios/                       # Replay bundles A-E
data/
├── external/
│   ├── dhaka_weather_openmeteo_2025.csv   # 50 daily rows (2025-10-15..2025-12-03)
│   └── osm_dhaka_pois.csv                 # 138 raw OSM POIs -> 32 deduplicated sites
├── extended/                        # Multi-week seeded baseline (seed=2026) + embeddings
├── cleaned/                         # Schema-cleaned tables & scenarios JSON/CSV
└── app_state.sqlite                 # SQLite case ownership + immutable audit store
backend/
├── app/
│   ├── main.py                      # FastAPI app, RuntimeMetrics, PII log redactor, REST routes
│   └── db.py                        # CaseStore SQLite + outage simulation
└── engine/
    ├── service.py                   # WaterLossEngine orchestrator & CLI (`python -m backend.engine.service`)
    ├── ingest.py                    # Draft 2020-12 validator, quirk normalization, geo-linking, NLP clustering
    ├── fusion.py                    # Policy adjudication, Scenario B/C/D/E logic, EN/BN templates
    ├── train.py                     # Strict temporal split model trainer -> models_bundle.joblib + validation doc
    ├── artifacts/models_bundle.joblib
    └── roles/
        ├── temporal.py              # Role 1: 14d causal baselines, CUSUM, IsolationForest
        ├── hydraulic.py             # Role 2: Pressure/WO age stress + LogisticRegression + feed status
        ├── citizen_nlp.py           # Role 3: Multilingual NLP + triBne-e5-small / TF-IDF dedup
        └── impact_ranker.py         # Role 4: LGBMClassifier + multi-criteria weights + rule fallback
Sosta WASA by ResooL.html              # Single-file zero-build operator SPA (Leaflet + OSM + Offline SVG)
load_test/run_load_test.py           # Async httpx benchmark writing docs/LOAD_TEST.md & OBSERVABILITY.md
tests/                               # run_tests.py (16 assertions across ingest, roles/scenarios, API)
Dockerfile / docker-compose.yml      # Clean-machine CPU container (port 8000, HEALTHCHECK)
.github/workflows/ci.yml             # GitHub Actions 2-job CI (tests + CLI + Docker compose smoke)
```

### Startup Environment Variables ([`backend/app/main.py`](../backend/app/main.py#L26-L27))
- `WATERLOSS_DB_PATH`: defaults to `data/app_state.sqlite` locally and `/app/data/app_state.sqlite` in Docker.
- `WATERLOSS_PREFER_GPU`: `"0"` (default in `main.py` & Docker) forces the deterministic bilingual TF-IDF CPU backend for Citizen NLP; `"1"` enables `istiaqfuad/triBne-e5-small` via `SentenceTransformer(..., local_files_only=True)` on CUDA/CPU if cached.

---

## 2. Extended Dataset & Provenance ([`docs/DATA_NOTE.md`](DATA_NOTE.md))

| Entity / Artifact | File (`data/...`) | Exact Counts & Details |
|---|---|---|
| Baseline Metrics | `extended/dma_metrics_extended.csv` | **368 daily rows** across **8 DMAs × 46 days** (`2025-10-17` to `2025-12-01`). `night_flow_kl_h < inflow_kl / 24.0` holds on **368/368 (100%)**. Preserves all 17 starter rows verbatim (`data_origin="original_datapack"`). |
| Training Features Matrix | `extended/ml_training_features.csv` | `368 × 43` causal feature matrix (`date < "2025-11-28"` train vs `>= "2025-11-28"` unseen original `Data_Pack` rows). |
| Open-Meteo Weather | `external/dhaka_weather_openmeteo_2025.csv` | **50 days** (`2025-10-15..2025-12-03`) at `(23.77°N, 90.39°E)`: `temperature_2m_max/min/mean`, `apparent_temperature_max`, `precipitation_sum`, `rain_sum`, 14d `heat_anomaly_c`, `is_hot_day` (13 days), `is_rain_day` (10 days). Confirms `0.0 mm` rainfall `2025-11-28..2025-12-03`. |
| Critical Sites | `extended/critical_sites_extended.csv` | **37 sites** (**5** starter sites across 4 DMAs + **32** OSM Photon POIs deduplicated within `0.011°` / ~1.2 km from 138 raw hits), covering **8/8 DMAs**. |
| Citizen Reports & Embeddings | `extended/citizen_reports_extended.csv` & `.npy` | **153 reports** compressed into **94 distinct clusters** (`(153, 384)` L2-normalized `triBne-e5-small` vectors on GPU); **43** Banglish-as-`en` mismatches, **3** drainage disambiguations, **5** bare `"Mirpur"` geo-review rows. |
| Work Orders & Pressure Events | `extended/work_orders_extended.csv`, `pressure_events_extended.csv` | **15** work orders (closed historical repairs + active open tickets) and **13** pressure events. |
| DMA Polygons | `extended/dma_boundaries_extended.geojson` | **8/8 GeoJSON polygons**: preserves `2` original (`DMA-GUL-014`, `DMA-MDP-007`, `data_origin="original_datapack"`) + generates `6` (`data_origin="generated_service_polygon"`). |

### Exact 8 DMAs (`Data_Pack/samples/dma_master.csv`) & Night Crews (`crews.csv`)
- **8 DMAs:** `DMA-GUL-014` (*Mohammadpur Beribadh*, `GUL`, pop `42,000`, `18.2 km`), `DMA-DHN-003` (*Dhanmondi Rd 27 West*, `DHN`, `31,000`, `12.4 km`), `DMA-MDP-007` (*Mirpur-10 Block A*, `MDP`, `55,000`, `22.0 km`), `DMA-UTT-011` (*Uttara Sector 7*, `UTT`, `38,000`, `15.1 km`), `DMA-JTR-002` (*Jatrabari Kadamtali*, `JTR`, `47,000`, `19.6 km`), `DMA-BRD-005` (*Johnson Road*, `BRD`, `29,000`, `11.0 km`), `DMA-MOT-012` (*Motijheel Commercial*, `MOT`, `12,000`, `8.3 km`), `DMA-MDP-019` (*Mirpur-12 Pallabi*, `MDP`, `61,000`, `24.5 km`).
- **Crews (`crews.csv`):** `CREW-N1` (*Night Acoustic Crew 1*, `acoustic_survey`, `night` shift, `available`, `max_jobs_per_shift=2`); `CREW-N2` (*Night Repair Crew 1*, `excavation_repair`, `night` shift, initially `busy` on `DMA-GUL-014` `WO-8831`, `max=1`); Day crews `CREW-D1` (`max=2`), `CREW-D2` (*Mirpur Pressure Survey Team*, `max=2`), `CREW-D3` (*Meter Audit Team*, `max=3`) are all `off_shift`.

---

## 3. Schema Ingest, Quirk Handling & PII Redaction ([`backend/engine/ingest.py`](../backend/engine/ingest.py))

1. **Draft 2020-12 Schema Validation:** Loads all `*.schema.json` validators with a custom `FormatChecker` on `"date-time"` (`_is_iso_datetime`: requires timezone-aware ISO-8601 `Z` or offset; returns `True` for non-strings so JSON Schema `type` governs nullable fields like ongoing `PE-4401` `ts_end=null`).
2. **CSV Normalization & Coercion:**
   - `clean_nullable_str()`: NFC-normalizes strings and coerces `""`, `"null"`, `"none"`, `"nan"`, `"na"`, `"n/a"` to Python `None` (handling literal `"null"` in `WO-9100` / `WO-9155`).
   - `clean_float()` / `clean_int()`: rejects `NaN`, `Inf`, and non-numeric strings (`"abc"`).
   - `_drop_none_optional()`: drops `None` keys before schema validation when JSON Schema marks the field optional-but-non-nullable.
   - `parse_quality_flags()`: splits CSV pipe-separated strings (`"stale|estimated"` → `["stale", "estimated"]`) into schema-valid arrays, then re-joins with `"|"` post-validation.
3. **Domain & Physical Invariants beyond JSON Schema:**
   - Foreign-key check against `valid_dma_ids` for `dma_metrics`, `work_orders`, `pressure_events`, `critical_sites`, `landmark_gazetteer`.
   - `dma_metrics` requires non-empty `data_quality_flags` AND `night_flow_kl_h < inflow_kl / 24.0` when `inflow_kl > 0`.
4. **Exact 6 Rejected Rows in `Data_Pack/samples/invalid_ingest.csv`:**
   - Row #1 (`DMA-GUL-014`): `metered_consumption_kl = -50.0` (schema minimum violation).
   - Row #2 (`DMA-GUL-014`): `ts = "not-a-timestamp"` (`date-time` format violation).
   - Row #3 (`DMA-XXX-999`): valid format, fails FK check (`Unknown dma_id 'DMA-XXX-999' absent from dma_master`).
   - Row #4 (`DMA-DHN-003`): `data_quality_flags = "unknown_flag"` (enum violation).
   - Row #5 (`DMA-MDP-007`): `metered_consumption_kl = "abc"` (finite float coercion error).
   - Row #6 (blank `dma_id`): missing required `dma_id`.
5. **PII Redaction (`_redact_row_for_log` & `main.py::_redact`):**
   - Phone regex: `(?:\+?880?|0)1[3-9]\d{8}` → `[REDACTED_PHONE]`.
   - Email regex: `[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}` → `[REDACTED_EMAIL]`.
   - Any `"text"` field on rejected rows → `f"[REDACTED_TEXT:{len(str(v))}ch]"`.
6. **Derived Columns (`enrich_metrics_frame`):** `is_intraday_overlay` (`hour != 0 or minute != 0`), `avg_hourly_inflow_kl_h = inflow_kl / 24.0`, `apparent_loss_kl = inflow_kl - metered_consumption_kl`, `apparent_loss_pct`, `night_to_avg_ratio = night_flow_kl_h / avg_hourly_inflow_kl_h`, `is_billing_batch_flag`, `is_stale_or_estimated`, `is_negative_apparent_loss`, `invariant_night_below_avg_inflow`.

---

## 4. Exact Specifications of the 4 Intelligence Roles

### Role 1: Temporal / NRW Anomaly ([`backend/engine/roles/temporal.py`](../backend/engine/roles/temporal.py))
- **7 Exact Features (`TEMPORAL_FEATURES`):** `nf_zscore_14d`, `nf_pct_vs_baseline`, `nf_cusum_pos`, `apparent_loss_kl`, `apparent_loss_zscore_14d`, `night_to_avg_ratio`, `flow_vs_metered_gap_pct`.
- **Causal Rolling Baseline (strictly no future leakage):**
  - Uses `night_flow_kl_h.shift(1).rolling(14, min_periods=2)` for mean (`nf_baseline_14d`) and std (`clip(lower=0.35)`).
  - Uses `apparent_loss_kl.shift(1).rolling(14, min_periods=2)` for std (`clip(lower=2.0)`).
  - **Positive CUSUM drift accumulator:**
    $$\text{cusum}_t = \begin{cases} \max(0,\, 0.85 \cdot \text{cusum}_{t-1} + z_t - 0.45) & \text{if } z_t > -0.5 \\ \max(0,\, 0.40 \cdot \text{cusum}_{t-1}) & \text{otherwise} \end{cases}$$
- **Isolation Forest:** `StandardScaler` + `IsolationForest(n_estimators=200, contamination=0.05, random_state=2026)` trained solely on `< 2025-11-28` rows where `target_ground_truth_tag == "normal"`. Raw decision score converted via sigmoid: $p_{\text{iso}} = 1 / (1 + \exp(6.0 \cdot \text{dec}))$.
- **Billing Artifact Rule:** `is_billing = ("billing_batch" in flags) or (apparent_loss_kl < -5.0 and nf_zscore_14d < 1.2)` → `temporal_score = 22`, `night_factor = min(82, round(35 + abs(app_z) * 4.5))`, pill `"warn"`, tag `"artifact"`.
- **Daytime Heat Co-Jump Rule:** `is_co_jump = (metered_1d_pct >= 4.5 and inflow_1d_pct >= 4.0 and abs(night_1d_pct) < 3.0)`.
- **Weather & Rainfall Disambiguation Context (`compute_causal_series_features` + `TemporalSignal`):**
  - Precomputes causal time-indexed trailing **7-day cumulative rainfall** (`rain_7d_mm`) per calendar date directly from `dhaka_weather_openmeteo_2025.csv` using `pd.Series(...).rolling("7D", min_periods=1).sum().round(1)` before left-joining onto `metrics_df` by `"date"`.
  - Exposes NaN-safe fields on `TemporalSignal` (fallback defaults `temp_max=29.0`, `heat_anom=0.0`, `precip_mm=0.0`, `rain_7d=precip_mm`, `is_rain=False`, `is_hot=False` if unseen future dates are uploaded): `temperature_2m_max`, `heat_anomaly_c`, `precipitation_mm`, `rain_7d_mm`, `is_rain_day`, and deterministic `weather_context_note`:
    - `rain_7d_mm <= 0.2 and not is_rain_day` → `"Dry spell (X.X mm today, X.X mm past 7d): surface complaints unlikely rain waterlogging"`
    - `is_rain_day or precip_mm >= 1.0` → `"Rain active (...): check stormwater drainage vs pressurized pipe leak"`
    - Otherwise → `"Trace rainfall (...); max XX.X °C"`
- **Normal Temporal Night Factor & Score:**
  $$\text{raw\_score} = \text{clip}\big(12.0 + \max(0, \text{nf\_pct})\cdot 1.45 + \min(28.0, \text{cusum}\cdot 3.8) + \max(0, \text{app\_z})\cdot 4.2 + p_{\text{iso}}\cdot 18.0,\; 10.0,\; 98.0\big)$$
  - `agrees` (`ok`): `nf_z >= 2.2 or nf_pct >= 14.0`; `partial` (`warn`): `nf_z >= 0.9 or nf_pct >= 5.0`; else `nominal` (`ok`).

### Role 2: Hydraulic & Operational Stress ([`backend/engine/roles/hydraulic.py`](../backend/engine/roles/hydraulic.py))
- **4 Exact Features (`HYDRAULIC_FEATURES`):** `pressure_events_24h`, `pressure_max_severity_24h` (`low=1, medium=2, high=3`), `open_work_orders_count`, `max_open_wo_age_days`.
- **Lookback Window:** Pressure events ongoing (`ts_end` null) or started within **72 hours** of `reference_ts` (`2025-12-01T18:00:00Z` baseline/C; `18:30Z` B; `2025-12-02T06:00Z` A/E; `2025-12-03T06:00Z` D).
- **Stress Probability & Composite Score:** `StandardScaler` + `LogisticRegression(class_weight="balanced", max_iter=500, random_state=2026)` predicts $P(\text{stress}) \times 100$.
  - `wo_factor = min(92, round(open_cnt * 24 + min(52.0, max_age_days * 4.0)))`
  - `sla_factor`: if `open_cnt == 0`, `0` (closed) or `10`; else `round(clamp(105.0 - min_sla * 0.65, 20.0, 95.0))` (or `45` if SLA is null).
  - `hydraulic_score = round(min(96.0, 0.55 * ml_stress + 0.45 * wo_factor))`.
- **Sensor Feed Freshness & Safety:** `pressure_feed_status.json` overrides `feed_status` (`live`/`stale`/`offline`), `sensor_id`, `last_live_at`, and `overlay_applied_at` cleanly without altering metric values. Open `work_orders` with `type == "illegal_connection_review"` set `has_review_only_wo = True` (never a verdict). Recently closed work orders on `>= 2025-12-01T00:00:00Z` (Scenario E `WO-8831`) remain visible as `closed` with preserved `assignee_role`.

### Role 3: Citizen Reports NLP & Cross-Lingual Deduplication ([`backend/engine/roles/citizen_nlp.py`](../backend/engine/roles/citizen_nlp.py) + [`ingest.py`](../backend/engine/ingest.py))
- **Window:** `[reference_ts - 96h, reference_ts + 24h]`.
- **Multilingual Normalization:** Unicode `NFC`, Bangla numeral mapping `০১২৩৪৫৬৭৮৯ → 0123456789`, whitespace collapse. Checks `[\u0980-\u09FF]` + `BANGLISH_LEXICON` (`31` Romanized Bengali tokens like `pani`, `chap`, `kom`, `ashche`, `nai`, `paip`, `fata`, `bondho`, `jalaboddhota`) to catch Banglish mislabelled as `"en"`.
- **Drainage Negation Detection:** Matches `(জলাবদ্ধতা\s*না|waterlog.*not|not\s+waterlog|drainage\s+na)` and overrides zero-shot intent to `water_outage_or_no_water`.
- **4-Stage Landmark → DMA Geo-Resolution (`link_report_to_dma`):**
  1. Valid `dma_id_hint` → confidence `0.96` (`0.72` if text says bare `"mirpur"`/`"মিরপুর"` without `10`/`12`/`pallabi`).
  2. Word-boundary longest alias match against `landmark_gazetteer` (`aliases` split on `"|"` + `landmark`) unless `bare_mirpur`; unique DMA → `0.85`; tie across multiple DMAs (`top_len - 2`) → unresolved + `needs_geo_review=True` (`0.35`).
  3. Raw `(lat, lon)` nearest-centroid fallback within Euclidean degree distance `<= 0.025` → `0.70` (else `unresolved_out_of_bounds`, `0.20`, `needs_geo_review=True`).
  4. Otherwise unresolved (`needs_geo_review=True`, `0.20`). Missing `(lat, lon)` resolved via DMA/gazetteer coordinates sets `coords_imputed=True`.
- **Dual-Mode Semantic Clustering (`clean_and_deduplicate_reports`):**
  - Input per report: `f"{landmark_clean} | {text_clean}"` (if landmark present).
  - **GPU/Transformer Mode (`prefer_gpu=True`):** `istiaqfuad/triBne-e5-small` (384-d L2-normalized embeddings, `batch_size=64`, `local_files_only=True`).
  - **Clean Container CPU Mode (`prefer_gpu=False`):** `_expand_bilingual_concepts` appends shared canonical tags (`tok_outage`, `tok_low_pressure`, `tok_dhn27`, `tok_beribadh`, `tok_mirpur`, `tok_drainage`, `tok_water`) before `TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), lowercase=True)` + L2 normalization (`tfidf_bilingual_cpu`).
  - **Union-Find Clustering:** Earliest report timestamp becomes cluster root `CLU-{root_rid}`. Unions via explicit `duplicate_of` first, OR if same resolved DMA (when both known), time delta `<= 120` minutes, and cosine similarity `>= 0.56`.
- **Prototype Intent & Urgency:** Cosine similarity against 3 trilingual centroid prototypes (`water_outage_or_no_water`, `low_pressure_or_trickle`, `drainage_or_waterlogging_note`).
  $$\text{report\_factor} = \min\big(96,\; \text{round}(\max(15.0,\; \text{distinct\_clusters}\cdot 22.0 + \min(22.0, \text{outage\_cnt}\cdot 4.5) + \min(14.0, \text{raw\_cnt}\cdot 1.5)))\big)$$
  - Burst tag (`warn`, `burst · deduped`): `raw_count >= 6 and dup_ratio >= 0.45`.

### Role 4: Impact Ranker + Fallback ([`backend/engine/roles/impact_ranker.py`](../backend/engine/roles/impact_ranker.py))
- **Multi-Criteria Weights (`FACTOR_WEIGHTS`):** `night: 0.30`, `reports: 0.20`, `critical: 0.20`, `wo: 0.15`, `sla: 0.15`.
- **Critical Site Factor (`critical_factor`):** `hospital: 38`, `clinic: 28`, `school: 20`, `other: 12` (summed across original starter sites) + `ext_bonus = min(22, ext_osm_count * 5)` + `pop_bonus = min(14.0, population_est / 5000.0)`, clamped `[15, 95]` (`min(25, 10 + pop/6000)` if zero sites).
- **20 Exact LightGBM Features (`RANKER_FEATURES`) — Zero Target Leakage:**
  `nf_zscore_14d`, `nf_pct_vs_baseline`, `nf_cusum_pos`, `apparent_loss_kl`, `apparent_loss_zscore_14d`, `night_to_avg_ratio`, `is_billing_batch_flag`, `is_negative_apparent_loss`, `temperature_2m_max`, `heat_anomaly_c`, `pressure_events_24h`, `pressure_max_severity_24h`, `open_work_orders_count`, `max_open_wo_age_days`, `reports_raw_24h`, `reports_distinct_clusters_24h`, `reports_dup_ratio_24h`, `population_est`, `pipe_km_est`, `critical_sites_count`.
- **LightGBM Hyperparameters (`train.py`):** `LGBMClassifier(n_estimators=120, learning_rate=0.06, max_depth=4, num_leaves=12, min_child_samples=8, class_weight="balanced", random_state=2026)`.
- **Combined Priority Score:**
  - Normal: `raw_priority_score = round(0.70 * multi_criteria + 0.30 * ml_risk_pct)` (`model_version = "impact-ranker-lgbm v1.0"`).
  - When `model_down=True`: skips ML completely (`p_leak_ml = 0.0`, `raw_priority_score = round(0.60 * bars["night"] + 0.40 * bars["critical"])`, `model_version = "fallback-rules v0.1"`).

---

## 5. Fusion Policy Engine & Exact Scenario Logic ([`backend/engine/fusion.py`](../backend/engine/fusion.py))

Evaluated per DMA in exact priority order (`POLICY_VERSION = "fusion-policy v1.0"`):

| Precedence | Exact Condition | Pattern Assigned | Base Conf | `review` | Key Policy Action |
|---|---|---|---|---|---|
| 1 | `wo_status == "closed"` & `nf_z < 1.5` & `nf_pct < 12.0` | `Closed: metrics normalizing after repair` | `0.88` | `False` | Status `Closed`, preserves owner, 72h monitor note (Scenario **E**) |
| 2 | `t.is_billing_artifact` | `Consumption spike: billing artifact suspected` | `0.52` | `True` | Marks Roles 2 & 3 `conflicts`, routes to NRW analyst audit (Scenario **A**) |
| 3 | `r != None` & (`raw >= 5 or clu >= 2`) & `nf_z < 1.0` & `nf_pct < 6.0` | `Report-driven suspicion (verify-first)` | `0.38` | `True` | Marks Roles 1 & 2 `conflicts`, Role 3 `strong · uncorroborated`; no excavation (Scenario **B**) |
| 4 | (`nf_z >= 2.0 or nf_pct >= 20.0`) & (`is_co_jump or is_hot_day`) | `Heat demand surge + suspected leak overlap` | `0.64` | `False` | Emits multi-cause `narr` explaining daytime + night split (Scenario **D**) |
| 5 | `nf_z >= 1.5 or nf_pct >= 12.0 or cusum >= 2.0` | `Night-flow uplift + report cluster` / `Post-surge...` / `Sustained...` | `0.78` / `0.72` | `False` | Physical-loss priority; `CREW-N1` acoustic check next step |
| 6 | Open non-closed WO | `Open leak work order near critical site` / `backlog monitoring` | `0.74` / `0.66` | `False` | Enforces `"Review category only (not theft proof)"` if `has_review_only_wo` |
| 7 | Else | `Nominal baseline` | `0.84` | `False` | Automated baseline monitoring |

**Mandatory Post-Branch Safety Overrides:**
1. **Scenario C Stale / Offline Caps:** `feed_status == "stale"` → `any_degraded=True`, `conf = min(conf, 0.35)`, `review=True`; `feed_status == "offline"` → `any_degraded=True`, `conf = min(conf, 0.25)`, `review=True`. Preserves `last_live_at` in caveat and exposes `metric obs 2025-12-01 00:00 UTC retained` + `overlay 18:00 UTC` via `reading_ts_map` inside `hydraulic.py`.
2. **Role Outage (`role_down=True`):** `conf = max(0.12, round(conf - 0.12, 2))`, attaches explicit `gap` string, Role 3 row shows `Role unavailable — gap surfaced` (`down`).
3. **Model Outage (`model_down=True`):** `conf = min(conf, 0.40)`, `review=True`, switches caveat to deterministic fallback warning.
4. **Low-Confidence Gate:** Any `conf < 0.50` enforces `review = True`.
5. **Queue Ordering:** If `any_degraded and baseline_rank_order`, sorts by frozen `baseline_rank_order` and marks affected DMAs `frozen=True`. Otherwise sorts `(status in {"Closed", "False positive"}, -score, id)`.
6. **Evidence-Bound বাংলা Alert (`_format_bn_alert`):** Formats Bengali numerals (`_BN_DIGITS`) strictly using computed `conf`, `night_flow_kl_h`, `nf_pct_vs_baseline`, `metered_kl`, `inflow_kl`, `raw_count`, `distinct_clusters`, and `feed_status` clauses.
7. **Weather Payload (`fusion.py` per case):** Every fused DMA case includes a structured `"weather"` object (`date`, `temp_max_c`, `heat_anomaly_c`, `precip_mm`, `rain_7d_mm`, `is_hot_day`, `is_rain_day`, `context`, `source: "Open-Meteo Dhaka Archive (CC-BY 4.0)"`). Note that baseline/Scenario B/C resolve on `2025-12-01` (`28.8 °C`, `-0.81 °C`, `0.0 mm` today, `0.0 mm` 7d) and Scenario D resolves on `2025-12-03` (`27.7 °C`, `-1.44 °C`, `0.0 mm` today, `0.0 mm` 7d).

---

## 6. Zero-Leakage Training & Holdout Validation ([`backend/engine/train.py`](../backend/engine/train.py) & [`docs/INTELLIGENCE_VALIDATION.md`](INTELLIGENCE_VALIDATION.md))

- **Strict Temporal Split:**
  - Train (`date < "2025-11-28"`): **336** generated baseline rows (`25` physical leaks).
  - Unseen Evaluation (`date >= "2025-11-28"`): **32** original `Data_Pack` rows (`3` physical leaks).
  - Measured unseen LightGBM performance: **`ROC-AUC = 0.9483`**, **`PR-AUC = 0.5000`**, **`F1 (thr=0.50) = 0.6667`**.
- **Top LightGBM Split Importances:** `nf_zscore_14d` (`176`), `nf_pct_vs_baseline` (`149`), `nf_cusum_pos` (`6`), `apparent_loss_kl` (`4`), `heat_anomaly_c` (`4`), `apparent_loss_zscore_14d` (`3`), `reports_raw_24h` (`1`).
- **Holdout Injection Self-Test (`samples/holdout_injection.csv`):**
  - Missing columns (`metered_consumption_kl`, `inflow_kl`, `data_quality_flags`) completed against baseline in `complete_holdout_injection()`.
  - Positive leak `DMA-BRD-005` (`night_flow=14.2`): **Rank #3**, score **`66`**, ML leak risk **`99.96%`**.
  - Negative control `DMA-UTT-011` (`night_flow=11.1`): **Rank #7**, score **`9`**, ML leak risk **`0.04%`**.

---

## 7. FastAPI Server, SQLite Workflow & Observability ([`backend/app/`](../backend/app))

### SQLite Schema ([`backend/app/db.py`](../backend/app/db.py))
- `case_state (scenario, dma_id, owner, status, resolution_code, notes, updated_at, PRIMARY KEY (scenario, dma_id))` via `ON CONFLICT DO UPDATE` preserving `COALESCE` fields.
- `case_audit (id AUTOINCREMENT, scenario, dma_id, ts [HH:MM UTC], actor, action)` — append-only per transition.
- **Outage Behavior (`db_down=True`):** `_connect()` raises `DatabaseUnavailableError`. `GET /api/state` catches it, serves cached `engine` output with `db_degraded=True, read_only=True`, and logs `db_fallback_served`. Every workflow write endpoint returns **`HTTP 503`** with `{"detail": ..., "read_only": true}`.

### Complete HTTP API Surface ([`backend/app/main.py`](../backend/app/main.py))
| Endpoint | Purpose |
|---|---|
| `GET /` | Serves [`Sosta WASA by ResooL.html`](../Sosta%20WASA%20by%20ResooL.html). |
| `GET /health` | Returns `status` (`"ok"` or `"degraded"`), `engine_loaded`, `db_status`, `model_version`, `policy_version`, `scenario`. |
| `GET /metrics` | Returns `uptime_s`, `requests_total`, `errors_total`, `ingest_accepted_total`, `ingest_rejected_total`, `case_transitions_total`, `latency_ms_avg`, `latency_ms_p50`, `latency_ms_p95` (from last 500 requests), `recent_logs` (last 20 PII-redacted JSON events from 80-entry ring buffer), and resilience flags (`model_down`, `role_down`, `db_down`, `degraded_mode`). |
| `GET /api/state` | Merges cached 4-role fusion state with persisted SQLite overrides/audits and dynamically adjusts `crews` capacity (`jobs`/`status`/`on`). |
| `POST /api/scenarios/{id}/replay` | Replays `base`, `A`, `B`, `C`, `D`, or `E`, resets scenario overrides in SQLite, recomputes cache. |
| `POST /api/ingest/csv`, `/api/ingest/csv_text` | Validates uploaded CSV against Draft 2020-12 (`dma_metrics`, `citizen_reports`, `work_orders`, `pressure_events`), updates metrics counters, logs redacted counts, refreshes cache. |
| `POST /api/ingest/json` | Validates & applies `pressure_feed_status` or `work_order_update` JSON payloads. |
| `POST /api/resilience` | Toggles `model_down`, `role_down`, and/or `db_down` live. |
| `POST /api/cases/{dma_id}/assign\|ack\|escalate\|close\|fp` | Persists human transitions to SQLite (notes sanitized via `_redact()`). Enforces `503` on `db_down` and `409` on constraint violations (`off_shift`, `jobs >= max`, `billing artifact`, `excavation_repair` under `review_required`, `closed/fp` lock, or `Unassigned` ack/close). |
| `GET /api/cases/{dma_id}/audit` | Returns full downloadable JSON audit package with `model_version`, `policy_version`, `confidence`, `review_required`, and `audit_log`. |

---

## 8. Operator UI Implementation ([`Sosta WASA by ResooL.html`](../Sosta%20WASA%20by%20ResooL.html))

- **Unified SPA Flow & Top-Nav Promotion:** Standalone SPA (`#queue`, `#map`, `#signals-{code}`, `#case-{code}`, `#system`; legacy `#workflow-{code}` hashes redirect cleanly into `#case-{code}`), inline SVG favicon, and `IBM Plex Sans` + `Hind Siliguri`. **`Case` view** flows cleanly top-to-bottom: Case Brief (rendering bold titled evidence lines via `evLineHtml()`, e.g., `Lost liters per day (apparent loss):` and `Night-time flow vs baseline:`) → Operator Alert (EN/বাংলা) → **Ownership, Crew Constraints & Workflow** → Audit History (`Export audit JSON`) → Weather Card. **`Why this rank`** sits directly in the top nav (`.ctl-nav`) with `#sig-dma-select` to inspect all 8 DMAs' factor bars, 4 AI roles, and Fusion policy.
- **Role-Aware Controls & Floating Bottom Dock:** Starts cleanly on a 3-card **Select your operator role** entry chooser (`roleGateHtml()`, skipped automatically on direct hash deep-links) paired with a fixed **middle-bottom frosted-glass `#role-dock`**. Role views enforce strict capability separation (`Coordinator`: capacity + `Assign`/`Ack`/`Escalate`/`Close`; `Crew lead`: `Next step:` cues, assigned-first sort, `Ack`/`Close` only; `NRW analyst`: `Caveat / check:` cues, `Why this rank` signal conflict banner, `Mark false positive` audit panel only with dispatch controls hidden). `#ctl` displays `Acting as: <role>`.
- **Dual-Mode Map:**
  - `Leaflet 1.9.4 + OpenStreetMap` renders `8/8` GeoJSON polygons, `37` amber critical sites, `report_points` (purple circles with landmark/cluster popups and **no raw text exposed**), and clickable DMA status markers (`Open case` button).
  - `Offline SVG` (`svgFallbackHtml`) runs a greedy **8-candidate bounding-box collision avoider** (`right`, `left`, `top`, `bottom`, diagonals) with a `3px` stroke halo so all 8 central Dhaka labels render with zero overlaps on desktop (`1280×800`) and narrow mobile (`375×812`).
- **Weather & Rainfall UI Card (`weatherCardHtml(c)`):** Shared component rendered in both **`Case`** view and **`Why this rank` (`Signals and fusion`)**, using `.kv-grid` + `.kv-box` tiles (`Observation-day rainfall`, `7-day cumulative rain`, `Daily max temperature`, `14d heat anomaly`) plus a status pill (`0.0 mm dry spell` vs `Rain context`) and Open-Meteo source citation.
- **Responsive Overflow Protection:** CSS Grid tracks use `minmax(0, 1fr)` / `minmax(180px, max-content)` + `overflow-wrap: anywhere` + `< 600px` single-column stacking so `Rejected ingest log` and `Recent structured JSON logs` stay cleanly bounded inside `.panel`.

---

## 9. Testing, Load Testing, Docker & CI Verification

1. **Automated Suite ([`tests/run_tests.py`](../tests/run_tests.py)) — 16 Passed, 0 Failed:**
   - **Ingest (4 tests, [`test_ingest.py`](../tests/test_ingest.py)):** starter sample validation, `6/6` rejection on `invalid_ingest.csv`, phone/email/text PII redaction, `"null"` assignee normalization + `WO-8831` Scenario E owner preservation.
   - **Roles & Scenarios (9 tests, [`test_roles_and_scenarios.py`](../tests/test_roles_and_scenarios.py)):** zero `ground_truth_tag`/`target_*` leakage in feature lists, Scenarios A–E assertions, `model_down`/`role_down` fallbacks, `holdout_injection` (`DMA-BRD-005 > DMA-UTT-011`), and `test_weather_and_rainfall_context_exposed` verifying `0.0 mm` day/7-day Open-Meteo weather exposure in Scenario B.
   - **API Integration (3 tests, [`test_api.py`](../tests/test_api.py)):** `/health`, `/api/state`, Scenarios B & C, live CSV `invalid_ingest` upload, `assign → audit → db_down (503) → restore`, multi-slot crew capacity freeing `CREW-N2`, `409` blocking `CREW-D1` (`off_shift`), `409` exceeding `CREW-N1` (`2/2`), and `409` blocking `CREW-N2` excavation on Scenario **B**.
2. **Concurrent HTTP Load Test ([`load_test/run_load_test.py`](../load_test/run_load_test.py) → [`docs/LOAD_TEST.md`](LOAD_TEST.md)):**
   - `GET /api/state` (`200` reqs, conc `20`): **`456.6 RPS`**, `p50=41.32 ms`, `p95=53.69 ms`, `max=68.65 ms`, **`0%` errors**.
   - `GET /health` (`100` reqs, conc `20`): **`524.1 RPS`**, `p50=27.78 ms`, `p95=85.78 ms`, **`0%` errors**.
   - `POST /api/scenarios/B/replay` (`12` reqs, conc `3`): **`1.0 RPS`**, `p50=2966.47 ms`, `p95=3047.75 ms`, **`0%` errors**.
   - `POST /api/ingest/csv_text` (`20` reqs of 6 invalid rows, conc `5`): **`3.2 RPS`**, `p50=1541.48 ms`, `p95=1723.79 ms`, **`0%` errors**.
3. **Docker & CI ([`Dockerfile`](../Dockerfile), [`.github/workflows/ci.yml`](../.github/workflows/ci.yml)):**
   - Base `python:3.12-slim` + `libgomp1` (for LightGBM) + `curl` `HEALTHCHECK` (`30s` interval, `5s` timeout), running `scikit-learn 1.9.1` cleanly with zero unpickling mismatch.
   - Two CI jobs on `ubuntu-latest`: (1) Python 3.12 test suite (`tests/run_tests.py`) + CLI assertions (`--scenario B` contains `DMA-DHN-003`, `--scenario C` contains `DMA-GUL-014`), and (2) live `docker compose up --build -d` waiting on `/health` (`"engine_loaded":true`), verifying Scenarios B & C + `/metrics`, dumping container logs on failure, and tearing down cleanly.

---

## 10. Rapid Judge Q&A Cheat-Sheet

- **Q: Why does LightGBM get `ROC-AUC 0.9483` while `PR-AUC` is `0.5000` on unseen rows?**  
  *A:* The unseen starter evaluation window (`>= 2025-11-28`) has only **32 total rows** and only **3 positive leak days** (class imbalance ~9%), so a single borderline day swings PR-AUC and thresholded F1 (`0.6667`) heavily even though ranking discrimination (`ROC-AUC 0.9483`) and holdout contrast (`99.96%` positive vs `0.04%` negative control) are sharp. That is also why we **blend** ML risk (`30%`) with deterministic multi-criteria operational rules (`70%`) and add policy caps.
- **Q: How do you prove no label leakage (`ground_truth_tag`)?**  
  *A:* `TEMPORAL_FEATURES`, `HYDRAULIC_FEATURES`, and `RANKER_FEATURES` exclude `ground_truth_tag` and all `target_*` columns, enforced by `test_no_ground_truth_leakage_in_feature_lists`. Rolling baselines strictly call `.shift(1)` before computing 14-day windows.
- **Q: How does citizen NLP work on CPU containers without downloading huge HuggingFace weights at runtime?**  
  *A:* In offline/CPU containers (`WATERLOSS_PREFER_GPU=0`), `compute_semantic_embeddings` uses our deterministic concept-expanded character n-gram TF-IDF (`_expand_bilingual_concepts` + `TfidfVectorizer(char_wb, 3-5)`) + 120-minute same-DMA union-find clustering (`cosine >= 0.56`), clustering Scenario B's 11 recent Dhanmondi posts (10 mixed BN/EN/Banglish burst posts + 1 baseline post) cleanly into 3 distinct clusters (`8` duplicates removed) in milliseconds.
- **Q: Why freeze rank order in Scenario C instead of re-sorting?**  
  *A:* If `DMA-GUL-014`'s pressure sensor goes stale and `DMA-MDP-007`'s goes offline, re-sorting on incomplete telemetry could drop genuinely critical zones below healthier zones just because data stopped arriving. Freezing order to `baseline_rank_order` and capping confidence (`<= 0.35` / `<= 0.25`) + forcing `review_required=True` prevents silent blind spots.
