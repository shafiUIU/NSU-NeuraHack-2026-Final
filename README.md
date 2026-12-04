# Sosta WASA by ResooL

**Water Loss & Leak Prioritization Command Platform** — An end-to-end decision-support platform for municipal Non-Revenue Water (NRW) monitoring and leak triage across **8 District Metered Areas (DMAs)** in Dhaka (`Data_Pack` + 46-day extended telemetry + Open-Meteo weather + OpenStreetMap critical facilities).

Built for **CPU-first execution** with human-in-the-loop governance (zero autonomous valve shutoffs, billing edits, or theft accusations): combines Draft 2020-12 schema validation, **4 independent intelligence modules (`IsolationForest`, calibrated `LogisticRegression`, bilingual SentenceTransformer/TF-IDF + Union-Find clustering, regularized `LGBMClassifier`)**, a **conflict- and uncertainty-aware Fusion Policy Engine**, ACID SQLite case workflows, interactive role-gated UI (`Coordinator`, `Crew lead`, `NRW analyst`), Leaflet/OSM + Offline SVG mapping, chaos resilience controls, and `/health` + `/metrics` observability.

---

## 1. Quick Start

### Docker Compose (Recommended)
```bash
git clone https://github.com/shafiUIU/NSU-NeuraHack-2026-Final.git
cd NSU-NeuraHack-2026-Final
docker compose up --build -d
```
Verify live endpoints and open **`http://localhost:8000/`**:
```bash
docker compose ps
curl -fsS http://127.0.0.1:8000/health
curl -fsS http://127.0.0.1:8000/metrics
```

### Local Python (`uvicorn`)
```bash
pip install -r requirements.txt
uvicorn backend.app.main:app --host 0.0.0.0 --port 8000
```
- `WATERLOSS_PREFER_GPU`: `"0"` *(default in API & Docker)* selects CPU deterministic concept-expanded `TfidfVectorizer` (`tfidf_bilingual_cpu`); `"1"` loads locally cached `istiaqfuad/triBne-e5-small` (`384`-d embeddings on CUDA/CPU).
- `WATERLOSS_DB_PATH`: overrides SQLite workflow storage (defaults to `data/app_state.sqlite` locally and `/app/data/app_state.sqlite` in Docker).

---

## 2. System Architecture

![Sosta WASA by ResooL Architecture Diagram](docs/architecture.png)

<details>
<summary><b>Interactive Mermaid Architecture (`ingest → roles → fusion → app → monitoring`)</b></summary>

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

**Why this 6-stage layered separation:**
- **Quarantine before inference:** Every baseline row, scenario overlay, and runtime upload passes through `backend/engine/ingest.py` before reaching ML models—scrubbing PII (`[REDACTED_PHONE]`, `[REDACTED_EMAIL]`) and diverting malformed telemetry so dirty feeds never skew feature scalers or trees.
- **Model modularity:** The 4 intelligence roles score orthogonal modalities independently and output structured signals (`TemporalSignal`, `HydraulicSignal`, `CitizenNLPSignal`, `ImpactSignal`). Cross-modal contradictions (burst citizen complaints vs. flat night flow in Scenario B) and sensor dropouts (Scenario C) are resolved strictly inside `fusion.py` rather than entangled inside ML weights.
- **Cache-backed fault isolation:** FastAPI serves ranked outputs from an in-memory engine snapshot while SQLite persists human transitions (`case_state`, `case_audit`), allowing read-only continuity (`200 OK`) if storage fails while blocking mutations cleanly (`HTTP 503`).

---

## 3. Intelligence Pipeline, Model Training, Hyperparameter Tuning & Why

All supervised and unsupervised models are trained and saved into `backend/engine/artifacts/models_bundle.joblib` via [`backend/engine/train.py`](backend/engine/train.py).

### 3.1 Dataset Construction, Causal Windows & Zero-Leakage Protocol
1. **Training Matrix & Non-Destructive Extension (`368 × 43`):**
   - `Data_Pack/samples/dma_metrics.csv` contains only `17` rows across `4` days (`2025-11-28..2025-12-01`)—insufficient for 14-day rolling baselines or gradient-boosted training.
   - [`src/dataset_generator.py`](src/dataset_generator.py) preserves all `17` starter rows verbatim (`data_origin="original_datapack"`) while generating a `42`-day prior history (`2025-10-17..2025-11-27`, `seed=2026`) conditioned on real Open-Meteo Dhaka weather (`dhaka_weather_openmeteo_2025.csv`, `50` daily observations at `23.77°N, 90.39°E`), yielding **`368` DMA-day rows** (`8` DMAs × `46` days) where `night_flow_kl_h < inflow_kl / 24.0` holds on `368/368 (100%)` rows.
2. **Strict Chronological Holdout Split (Zero Temporal or Label Leakage):**
   - **Train window (`< 2025-11-28`):** `336` DMA-day rows (`25` physical leak rows).
   - **Unseen evaluation window (`>= 2025-11-28`):** `32` DMA-day rows (`3` original physical leak rows on Nov 30 & Dec 1).
   - **Causal feature isolation:** Rolling baselines (`nf_baseline_14d`, `nf_zscore_14d`, `nf_pct_vs_baseline`, `apparent_loss_zscore_14d`) call `.shift(1)` prior to `.rolling(14, min_periods=2)` so Day *t* never observes Day *t* or future statistics. `ground_truth_tag` and all `target_*` columns are strictly excluded from `TEMPORAL_FEATURES`, `HYDRAULIC_FEATURES`, and `RANKER_FEATURES` (asserted in CI via [`tests/test_roles_and_scenarios.py`](tests/test_roles_and_scenarios.py)).

---

### 3.2 Role 1 — Temporal / NRW Anomaly ([`backend/engine/roles/temporal.py`](backend/engine/roles/temporal.py))
- **Model & Preprocessing:** `StandardScaler` + **`IsolationForest(n_estimators=200, contamination=0.05, random_state=2026)`** combined with causal 14-day rolling statistics and a positive cumulative sum (**CUSUM**) drift accumulator.
- **How Trained:** Fitted **unsupervised on clean baseline days only** (`train_df[train_df["target_ground_truth_tag"] == "normal"]`) over `7` causal features (`TEMPORAL_FEATURES`: `nf_zscore_14d`, `nf_pct_vs_baseline`, `nf_cusum_pos`, `apparent_loss_kl`, `apparent_loss_zscore_14d`, `night_to_avg_ratio`, `flow_vs_metered_gap_pct`).
- **Tuning & Mathematical Design:**
  - `contamination=0.05` and `n_estimators=200` balance false-alarm rate against ensemble stability across normal seasonal variance.
  - Raw tree `decision_function` scores map smoothly into anomaly probability via calibrated sigmoid compression:
    `p_iso = 1 / (1 + exp(6.0 * dec))`.
  - Positive **CUSUM** accumulates multi-day positive z-score shifts:
    `cusum_t = max(0, 0.85 * cusum_{t-1} + z_t - 0.45)` when `z_t > -0.5` *(decaying `0.40 * cusum_{t-1}` when flow drops cleanly)*, catching gradual creeping leaks earlier than single-day thresholds.
  - Causal `7D` rolling rainfall (`rain_7d_mm`) joins by date from Open-Meteo, while co-jump physics (`metered_1d_pct >= 4.5%`, `inflow_1d_pct >= 4.0%`, `|night_1d_pct| < 3.0%`) and billing detection (`"billing_batch"` flag or `apparent_loss_kl < -5.0` with `nf_zscore_14d < 1.2`) separate metering artifacts (`temporal_score = 22`) and warm daytime demand from real leaks.
- **Why this model:** Physical pipe leaks evolve differently across DMAs (abrupt burst vs slow joint weep). Fitting `IsolationForest` strictly on `"normal"` days avoids overfitting the small labeled leak subset (`25` rows) while detecting any multivariate departure from normal hydraulic balance.

---

### 3.3 Role 2 — Hydraulic & Operational Stress ([`backend/engine/roles/hydraulic.py`](backend/engine/roles/hydraulic.py))
- **Model & Preprocessing:** `StandardScaler` + calibrated **`LogisticRegression(class_weight="balanced", max_iter=500, random_state=2026)`** alongside deterministic backlog/SLA equations and sensor-feed status overlays.
- **How Trained:** Supervised fit on the `< 2025-11-28` matrix predicting `target_is_physical_leak` from `4` low-dimensional operational features (`HYDRAULIC_FEATURES`: `pressure_events_24h` over 72h lookback, `pressure_max_severity_24h` `{low:1, medium:2, high:3}`, `open_work_orders_count`, `max_open_wo_age_days`).
- **Tuning & Calibration Details:**
  - `class_weight="balanced"` offsets sparse leak days (`25 / 336` ~ `7.4%`) so rare acute pressure drops retain clean sensitivity; `L2` regularization (`C=1.0`, default) with `max_iter=500` guarantees smooth convergence on `4` standardized inputs.
  - Predicted stress `P(stress) * 100` blends cleanly (`0.55 * ml_stress + 0.45 * wo_factor`, capped at `96`) with backlog aging (`wo_factor`) and remaining SLA decay (`sla_factor = clamp(105 - 0.65 * min_sla, 20, 95)`).
  - Applies `pressure_feed_status.json` (`live`/`stale`/`offline`, `last_live_at`, `overlay_applied_at`) without overwriting raw telemetry values (`metric obs ... retained`).
- **Why this model:** With only `4` discrete/count operational inputs and imbalanced pressure alarms, balanced `LogisticRegression` avoids overfitting while producing calibrated linear log-odds rather than brittle tree step thresholds.

---

### 3.4 Role 3 — Citizen Reports NLP & Deduplication ([`backend/engine/roles/citizen_nlp.py`](backend/engine/roles/citizen_nlp.py) & [`backend/engine/ingest.py`](backend/engine/ingest.py))
- **Architecture (Dual-Mode Representation — No Supervised Weight Fine-Tuning):**
  1. **Normalization & Language Profile:** Unicode `NFC`, Bangla numeral normalization (`০-৯ → 0-9`), script profile classification catching Romanized Banglish mislabelled as `"en"` via a `31`-token `BANGLISH_LEXICON` (`pani`, `chap`, `kom`, `ashche`, `nai`, `paip`, `fata`, `bondho`, etc.), plus regex drainage-negation handling (`জলাবদ্ধতা না` / `not waterlog`).
  2. **4-Stage Deterministic Geo-Linking (`link_report_to_dma`):** Resolves missing coordinates/hints via valid `dma_id_hint` (`0.96`) -> longest word-boundary alias match against `landmark_gazetteer.csv` (`0.85`) -> nearest DMA centroid within `0.025°` (`0.70`) -> flagged ambiguity (`needs_geo_review=True`, e.g., bare `"Mirpur"` without `10`/`12`/`Pallabi`).
  3. **Cross-Lingual Embedding & Vectorization (`compute_semantic_embeddings`):**
     - **Transformer Mode (`WATERLOSS_PREFER_GPU=1`):** Offline cached **`istiaqfuad/triBne-e5-small`** (`384`-d L2-normalized dense embeddings, `batch_size=64`, `local_files_only=True`).
     - **CPU Container Mode (`WATERLOSS_PREFER_GPU=0`, default):** `_expand_bilingual_concepts` augments Bangla, English, and Banglish synonyms (`tok_outage`, `tok_low_pressure`, `tok_dhn27`, `tok_beribadh`, `tok_mirpur`, `tok_drainage`, `tok_water`) prior to **`TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), lowercase=True)`** + row-wise L2 normalization (`tfidf_bilingual_cpu`).
  4. **Zero-Shot Prototype Intent + Union-Find Clustering:** Scores cosine similarity against L2-normalized mean centroids of `9` trilingual prototype statements across `3` intents (`water_outage_or_no_water`, `low_pressure_or_trickle`, `drainage_or_waterlogging_note`), and clusters reports sharing resolved DMA within `<= 120` minutes at `cosine >= 0.56` via path-compressed **Union-Find** (earliest timestamp becomes cluster root `CLU-{rid}`).
- **Why this design instead of fine-tuning a classifier:** Real hotline/social feeds mix Bangla, English, and phonetic Banglish spellings (`"pani"`/`"paani"`, `"chap kom"`) across small bursts. Supervised fine-tuning on a few dozen noisy examples overfits phrasing quickly; combining pretrained cross-lingual prototypes + concept-expanded `char_wb (3-5)` TF-IDF handles spelling variation deterministically on CPU containers in milliseconds with zero runtime HF downloads—and strictly keeps NLP decoupled from leak-etiology verdicts.

---

### 3.5 Role 4 — Impact Ranker, Regularization & Hybrid Score ([`backend/engine/roles/impact_ranker.py`](backend/engine/roles/impact_ranker.py))
- **Model Architecture & Hyperparameter Tuning:** **`LGBMClassifier`** configured with explicit small-sample regularization:
  - `n_estimators=120`, `learning_rate=0.06`, `max_depth=4`, `num_leaves=12`, `min_child_samples=8`, `class_weight="balanced"`, `random_state=2026`.
- **20 Leakage-Free Features (`RANKER_FEATURES`):**
  - *Temporal/Meter:* `nf_zscore_14d`, `nf_pct_vs_baseline`, `nf_cusum_pos`, `apparent_loss_kl`, `apparent_loss_zscore_14d`, `night_to_avg_ratio`, `is_billing_batch_flag`, `is_negative_apparent_loss`.
  - *Weather:* `temperature_2m_max`, `heat_anomaly_c`.
  - *Hydraulic/WO:* `pressure_events_24h`, `pressure_max_severity_24h`, `open_work_orders_count`, `max_open_wo_age_days`.
  - *Citizen NLP:* `reports_raw_24h`, `reports_distinct_clusters_24h`, `reports_dup_ratio_24h`.
  - *DMA Exposure:* `population_est`, `pipe_km_est`, `critical_sites_count`.
- **Why these hyperparameters:** Training on `336` rows (`25` positive leaks) causes default LightGBM trees (`num_leaves=31`, unconstrained depth) to overfit individual DMAs. Capping **`max_depth=4`** + **`num_leaves=12`** + **`min_child_samples=8`** + **`learning_rate=0.06`** + balanced class weights restricts splits to robust signal interactions while keeping feature attributions inspectable.
- **Validation Performance ([`docs/INTELLIGENCE_VALIDATION.md`](docs/INTELLIGENCE_VALIDATION.md)):**
  - Unseen window (`>= 2025-11-28`, `32` rows, `3` physical leaks): **`ROC-AUC = 0.9483`**, **`PR-AUC = 0.5000`**, **`F1 (thr=0.50) = 0.6667`**.
  - Top LightGBM split importances: `nf_zscore_14d` (`176`), `nf_pct_vs_baseline` (`149`), `nf_cusum_pos` (`6`), `apparent_loss_kl` (`4`), `heat_anomaly_c` (`4`), `apparent_loss_zscore_14d` (`3`), `reports_raw_24h` (`1`).
  - Holdout self-test (`samples/holdout_injection.csv`): elevates leak injection `DMA-BRD-005` (`night_flow=14.2`) to **Rank #3** (score `66`, **`99.96%` ML risk**) vs negative control `DMA-UTT-011` (`night_flow=11.1`) at **Rank #7** (score `9`, **`0.04%` ML risk**).
- **Hybrid Ranking Formula & Resilience Fallback:**
  - Criticality factor sums original facility weights (`hospital=38, clinic=28, school=20, other=12`) + OSM bonus (`min(22, 5 * ext_count)`) + population bonus (`min(14, pop / 5000)`), clamped `[15, 95]`.
  - Multi-criteria weights (`FACTOR_WEIGHTS`): `night: 0.30`, `reports: 0.20`, `critical: 0.20`, `wo: 0.15`, `sla: 0.15`.
  - **Normal mode:** `raw_priority_score = round(0.70 * multi_criteria + 0.30 * (p_leak_ml * 100))` (`impact-ranker-lgbm v1.0`). Blending stabilizes priority ordering across sparse unseen leak prevalence while factoring hospital/SLA urgency that telemetry classification does not model.
  - **Fallback (`model_down=True`):** Drops ML completely and computes deterministic `fallback-rules v0.1` (`round(0.60 * night + 0.40 * critical)`).

---

### 3.6 Fusion Policy Engine, Uncertainty Governance & Constraints ([`backend/engine/fusion.py`](backend/engine/fusion.py))
Instead of blind score averaging, `fusion-policy v1.0` applies 7 ordered rules, post-branch uncertainty caps, and evidence-bound EN/বাংলা alert synthesis:

| Precedence | Condition | Assigned Pattern | Base Conf | Review | Action |
|---|---|---|---|---|---|
| 1 | `wo_status == "closed"` & `nf_z < 1.5` & `nf_pct < 12%` | `Closed: metrics normalizing after repair` | `0.88` | `False` | `Closed`, preserves owner, 72h monitor (**E**) |
| 2 | `t.is_billing_artifact` | `Consumption spike: billing artifact suspected` | `0.52` | `True` | Roles 2/3 marked `conflicts`, analyst audit (**A**) |
| 3 | Reports burst (`raw >= 5` or `clu >= 2`) & flat night flow (`nf_z < 1.0`, `< 6%`) | `Report-driven suspicion (verify-first)` | `0.38` | `True` | Non-invasive acoustic check, no excavation (**B**) |
| 4 | High night flow (`nf_z >= 2.0` or `>= 20%`) & co-jump / hot day | `Heat demand surge + suspected leak overlap` | `0.64` | `False` | Emits daytime + night split narrative (**D**) |
| 5 | `nf_z >= 1.5` or `nf_pct >= 12%` or `cusum >= 2.0` | `Night-flow uplift + report cluster` / `Post-surge...` / `Sustained...` | `0.78` / `0.72` | `False` | Priority acoustic sweep (`CREW-N1`) |
| 6 | Open non-closed WO | `Open leak work order...` / `backlog monitoring` | `0.74` / `0.66` | `False` | Explicit `"Review category only (not theft proof)"` if `illegal_connection_review` |
| 7 | Else | `Nominal baseline` | `0.84` | `False` | Routine automated baseline monitoring |

- **Post-Branch Safety Overrides:** `feed == "stale"` → `conf = min(conf, 0.35)`, `review=True`; `feed == "offline"` → `conf = min(conf, 0.25)`, `review=True`; `model_down` → `conf = min(conf, 0.40)`, `review=True`; `role_down` → `conf = max(0.12, conf - 0.12)` + explicit `gap` banner; any `conf < 0.50` → `review=True`. When any feed degrades with `baseline_rank_order`, queue sorting freezes (`frozen=True`).

---

## 4. Ingest Validation, Workflow Guards & Operator UI

- **Schema Gatekeeper & Quirk Normalization ([`backend/engine/ingest.py`](backend/engine/ingest.py)):** Validates against all 10 Draft 2020-12 schemas with custom timezone-aware ISO-8601 `FormatChecker` (supporting nullable `ts_end`), coerces non-finite strings / `"null"` assignees (`WO-9100`), splits pipe-delimited `data_quality_flags`, checks DMA foreign keys + `night_flow_kl_h < inflow_kl / 24.0`, quarantines all **6 invalid rows** of `Data_Pack/samples/invalid_ingest.csv`, and scrubs PII via regex (`[REDACTED_PHONE]`, `[REDACTED_EMAIL]`, `[REDACTED_TEXT:<len>ch]`).
- **Role-Gated Operator SPA ([`Sosta WASA by ResooL.html`](Sosta%20WASA%20by%20ResooL.html)):** Plain-language operator UI with 3-card opening `#role-gate`, middle-bottom floating `#role-dock` (`Coordinator` / `Crew lead` / `NRW analyst`), `Priority list`, `City map` (`Leaflet + OSM` / collision-avoiding `Offline map`), `Why this rank` (`5` weighted bars + `4` checks + weather + safety decision), `Case` view (`What we see` titled bullets, EN/বাংলা alerts, workflow & audit below alert, `Dhaka weather`), and `System health` (`3` live chaos buttons + upload + `/metrics`).
- **Crew & Storage Constraints ([`backend/app/main.py`](backend/app/main.py), [`backend/app/db.py`](backend/app/db.py)):** Persists `case_state` + append-only `case_audit` in SQLite; `HTTP 409` enforces off-shift day-crew blocks, multi-slot capacity limits (`CREW-N1` max `2`, `CREW-N2` max `1`), billing-artifact dispatch lock, excavation blocks under `review_required`, and closed/FP immutability; `db_down=True` keeps `/api/state` read-only (`200 OK`) and returns `HTTP 503` on writes.

---

## 5. Training, Tests, Load Benchmarks & Scenario Replay

```bash
# Re-train IsolationForest, LogisticRegression & LGBMClassifier + regenerate docs/INTELLIGENCE_VALIDATION.md
python backend/engine/train.py

# Run full automated unit, role, scenario & API suite (16 tests)
WATERLOSS_PREFER_GPU=0 python tests/run_tests.py

# Run standalone concurrent HTTP load test (spawns temporary server on port 8011, refreshes docs/LOAD_TEST.md)
python load_test/run_load_test.py

# Or fire the live load burst directly against running Docker container on port 8000 without modifying docs
python load_test/run_load_test.py --url http://127.0.0.1:8000 --no-write-docs

# CLI & HTTP scenario replay
python -m backend.engine.service --scenario B
python -m backend.engine.service --scenario C
curl -X POST http://127.0.0.1:8000/api/scenarios/B/replay
curl -X POST http://127.0.0.1:8000/api/resilience -H "Content-Type: application/json" -d '{"model_down":true}'
```

### Documentation Index
- Architecture diagram & Mermaid spec: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) ([`docs/architecture.png`](docs/architecture.png))
- Data provenance, external sources & limitations: [`docs/DATA_NOTE.md`](docs/DATA_NOTE.md)
- Intelligence validation metrics & holdout evidence: [`docs/INTELLIGENCE_VALIDATION.md`](docs/INTELLIGENCE_VALIDATION.md)
- Responsible design, PII scrubbing & human guardrails: [`docs/RESPONSIBLE_DESIGN.md`](docs/RESPONSIBLE_DESIGN.md)
- Observability snapshots (`/health`, `/metrics`, logs): [`docs/OBSERVABILITY.md`](docs/OBSERVABILITY.md)
- Concurrent HTTP load-test results (`0%` errors): [`docs/LOAD_TEST.md`](docs/LOAD_TEST.md)
- Master walkthrough & technical reference: [`docs/REHEARSAL_WALKTHROUGH.md`](docs/REHEARSAL_WALKTHROUGH.md) · PDF: [`docs/WASA-ResooL.pdf`](docs/WASA-ResooL.pdf)
- Plain-English non-technical overview: [`docs/NON_TECHNICAL_OVERVIEW.md`](docs/NON_TECHNICAL_OVERVIEW.md)
- Live 4-minute judge runbook: [`docs/DEMO_SCRIPT.md`](docs/DEMO_SCRIPT.md) · Pitch cheat-sheet: [`docs/Judge_Pitch_Sosta_WASA_by_ResooL.docx`](docs/Judge_Pitch_Sosta_WASA_by_ResooL.docx)
- Automated CI workflow: [`.github/workflows/ci.yml`](.github/workflows/ci.yml)
