# Sosta WASA by ResooL — Master Walkthrough & Technical Guide

- **Part 1 — Feature Walkthrough, Operator Roles, Architecture & Navigation:** Exact screen navigation, what each role/model does and why it was chosen, where models run, and where to find the optional weather feature.
- **Part 2 — Compact Reference:** Verified stack, file paths, equations, Fusion table, SQLite/API guards, tests, and load metrics.

---

# Part 1: Architecture, Roles, Models & Step-by-Step Navigation

## System Architecture & Why We Chose It

![Sosta WASA by ResooL Architecture Diagram](./architecture.png)

- **How to navigate:** Runs as a single server (`http://localhost:8000/`) combining **FastAPI + SQLite + single-file HTML SPA** ([Sosta WASA by ResooL.html](../Sosta%20WASA%20by%20ResooL.html)) across **8 Dhaka DMAs** (`368` daily telemetry rows across `46` days, `37` critical hospitals/clinics/schools, `153` citizen complaints, `50` Open-Meteo weather days).
- **The 6 Architectural Stages (`architecture.png`):**
  1. **Data Sources & Upload:** Untouched `Data_Pack` baseline + extended data + live CSV/JSON upload & A–E scenario replay.
  2. **Ingest & Validation:** Strict Draft 2020-12 JSON Schema gatekeeper & quirk normalizer; bad rows divert into **`Rejected Log`** before touching any model.
  3. **4 Independent Intelligence Roles (CPU):** Temporal Anomaly, Hydraulic Stress, Citizen NLP, and Impact Ranker evaluate each zone separately.
  4. **Fusion Policy:** Cross-role referee sets confidence, freezes ranks on sensor loss, enforces `Review required`, and generates evidence-bound EN/বাংলা alerts.
  5. **App & Workflow (`FastAPI + SQLite + SPA`):** Serves priorities from in-memory cache while saving human case transitions to ACID SQLite.
  6. **Monitoring & Load:** Exposes `/health`, `/metrics`, redacted logs, and async `httpx` stress verification.
- **Why we chose this 6-stage layered architecture:**
  - **Contains bad data before AI runs:** Putting **Ingest** in front ensures malformed CSVs and personal phone/email strings are scrubbed (`[REDACTED_PHONE]`) before reaching ML models or logs.
  - **No single point of failure or blind spots:** Running **4 separate roles** under a separate **Fusion referee** stops social-media rumors (Scenario B) or silent sensors (Scenario C) from secretly scrambling priorities—individual models stay clean and auditable while Fusion handles disagreements and confidence caps.
  - **Survives database & model outages independently:** Keeping the **ranked engine cache** separate from **SQLite** lets the dashboard remain readable (`200 OK`, `read_only=True`) if storage fails while blocking writes (`HTTP 503`) to protect audit integrity.
  - **Zero-GPU, single-container simplicity:** CPU-first libraries (`LightGBM`, `scikit-learn`, `TF-IDF`) + single-file SPA mean one `docker compose up` launch anywhere without frontend build chains or GPU downloads.

---

### Feature 1: Priority Queue, The 3 Operator Roles & Crew Limits (`Queue`)
- **How to navigate:**
  1. On first visit (`http://localhost:8000/`), pick a card on the opening **Select your operator role to begin** screen (`#role-gate` — bypassed automatically on direct `#case-...` / `#signals-...` URLs).
  2. Switch anytime using the fixed **middle-bottom floating dock (`Coordinator` · `Crew lead` · `NRW analyst`)**.
  3. Click top bar **`Queue`** anytime to return to the ranked `#1–#8` list.
- **What the 3 Roles Are About & Why Separated:**
  - **Control-room coordinator (`Coordinator`):** *Shift dispatcher at utility HQ.* Sees `#1–#8` priorities, live night slot capacity in **`Crews tonight`** (`CREW-N1` 2 acoustic slots free; `CREW-N2` 1 excavation slot busy on `DMA-GUL-014`; day crews `CREW-D1/D2/D3` off shift), **`Fits tonight's crew`** badges, and full **Assign / Acknowledge / Escalate / Close case** controls.
  - **Field crew lead (`Crew lead`):** *Engineer on the street inspecting pipes and valves.* Sees active field assignments pinned first (**`Assigned to field`**) and a tactical **`Next step:`** line on every queue card showing *where & how to inspect* (e.g., *"Verify first: send 1 check crew for acoustic/pressure check, no excavation"*). Fleet `Assign`/`Escalate` clutter is hidden; Case limits actions to **Acknowledge** and **Close case**.
  - **NRW analyst (`NRW analyst`):** *Data & non-revenue-water auditor hunting false alarms.* Sees a **`Caveat / check:`** line on every card highlighting billing spikes, stale sensors, and verification risks; **`Why this rank`** shows an analyst conflict banner; dispatch controls are hidden and replaced inside Case with **Document a false positive** (`POST /api/cases/{dma_id}/fp`).
- **Models Used & Why Here (`Impact ranker` inside `Queue`):**
  - **Where & What:** Orders the `#1–#8` queue using **`LGBMClassifier`** (`30%`) blended with transparent **5-factor multi-criteria weights (`70%`)** (`Night-flow uplift 30%`, `Citizen reports 20%`, `Critical sites 20%`, `WO age 15%`, `SLA pressure 15%`). `Closed` and `False positive` cases drop automatically to the bottom unless **Scenario C** freezes ranks (**`Rank frozen`**).
  - **Why `LGBMClassifier` + Linear Blend?** Fast CPU gradient-boosted trees (`depth=4`, `12` leaves) capture non-linear combinations (e.g., moderate leak flow + aging open work order + hospital nearby), while keeping `70%` explicit policy weights makes the ranking intuitive and switchable to **`fallback-rules v0.1`** (`60%` night flow + `40%` critical sites) if the ML service goes down.

---

### Feature 2: Neighborhood Ward Map & Offline Backup (`Ward map` + `Offline SVG`)
- **How to navigate:** Click **`Ward map`** in the top navigation bar. Click any zone pin -> **`Open case`** to jump straight to that neighborhood's Case view. Click **`Offline SVG`** inside the map header if internet/map tiles drop.
- **What Is Shown:** All **8/8 DMA zones** (`2` solid starter outlines + `6` dashed extended zones), **37 amber critical sites** (`5` starter + `32` OpenStreetMap Photon POIs within ~`1.2 km`), and **purple citizen complaint dots** (with **zero raw complaint text** exposed in `/api/state` `report_points`).
- **Model / Method Used & Why Here:**
  - **Where & What:** Uses **4-stage deterministic geo-linking** (`dma_id_hint` `0.96` -> word-boundary longest alias in `landmark_gazetteer` `0.85` -> nearest GPS centroid within `0.025 deg` `0.70` -> DMA centroid fill) plus an **8-candidate greedy SVG collision avoider** (`right`, `left`, `top`, `bottom`, diagonals + `3px` white stroke halo) for **`Offline SVG`**.
  - **Why Rule + Gazetteer Matching Without External Geocoders?** Resolves missing-GPS Dhaka landmarks (e.g., *Dhanmondi 27*, *Beribadh*) in milliseconds completely offline, flags ambiguous `"Mirpur"` mentions (`needs_geo_review=True`) instead of guessing Mirpur-10 vs Mirpur-12, and never leaks personal text.

---

### Feature 3: Inside a Case — Evidence, Alerts & Weather (`Case`)
- **How to navigate:** From **`Queue`**, click any neighborhood card (`DMA-GUL-014`, `DMA-DHN-003`, etc.) **OR** on **`Ward map`**, click a zone marker -> **`Open case`**. Inside `Case`, click **`বাংলা` / `English`** on **Operator alert**, scroll down for **Ownership, crew constraints & workflow**, and keep scrolling to the **Dhaka weather & rainfall context** card.
- **What Is Shown:**
  - **Titled Evidence (`evLineHtml`):** Every evidence bullet opens with a bold prefix (`Night-time flow vs baseline:`, `Lost liters per day (apparent loss):`, `Citizen complaints:`, `Pressure alert:`, `Open work order:`, `Nearby critical site(s):`).
  - **Bilingual Alert & Weather Card:** Instant EN/বাংলা alert switch + weather tiles showing **Observation-day rainfall**, **7-day cumulative rain**, **Daily max temperature**, and **14d heat anomaly**.
- **Method Used & Why Here:**
  - **Evidence-Bound Multilingual Formatter (`_format_bn_alert` in `fusion.py`):** Renders `Hind Siliguri` Bengali (`০-৯`) directly from verified numeric fields rather than a generative LLM—**preventing hallucinated volumes, invented sensor values, or false water-theft claims**.

---

### Optional Bonus Feature (Section 6): Open-Meteo Weather & Rainfall Disambiguation
- **Where It Lives:** Integrated directly into Role 1 (`temporal.py`) and Fusion (`fusion.py`), and displayed in the **`Dhaka weather & rainfall context`** card (`weatherCardHtml(c)`).
- **How to Navigate Directly to It (2 Ways):**
  1. **Inside Case View:** Top bar scenario pill **`B · Report flood`** (or **`D · Heat + leak`**) -> click card **`DMA-DHN-003`** (or **`DMA-MDP-007`**) in **`Queue`** -> scroll to the bottom card **`Dhaka weather & rainfall context`** (shows **`0.0 mm dry spell`** green pill, `0.0 mm` today, `0.0 mm` 7-day rain).
  2. **Inside Why This Rank:** Top bar **`Why this rank`** -> pick zone in dropdown -> scroll below **`Alternatives considered`** to the same **`Dhaka weather & rainfall context`** card.
- **What Method It Uses & Why:** Computes a causal time-indexed **`7D` rolling precipitation sum (`rain_7d_mm`)** + **14-day temperature anomaly (`heat_anomaly_c`)** across `50` days of Open-Meteo Dhaka archive data (`23.77 N, 90.39 E`). In dry spells (`rain_7d_mm <= 0.2`, e.g., `0.0 mm` in Scenario **B**), it proves monsoon rain runoff did not trigger flooding complaints; on warm spikes (Scenario **D**), it helps separate daytime cooling water demand from persistent underground overnight loss.

---

### Feature 4: "Why This Rank?" — All 4 Intelligence Models, Why Each Was Chosen & Fusion (`Signals and fusion`)
- **How to navigate:** Click **`Why this rank`** in the top bar (or **`Why this rank? (4 AI roles) →`** inside any Case header) and switch between all 8 DMAs using the top dropdown (`#sig-dma-select`).
- **The 4 Specialist Models — Exact Model, Why Chosen & Where Used:**
  1. **Role 1 — Temporal anomaly (`backend/engine/roles/temporal.py`, feeds Night-Flow score & billing/heat detection):**
     - **Model / Method:** **`IsolationForest`** (`StandardScaler` + `200` trees, `contamination=0.05`) paired with causal `.shift(1)` **14-day rolling baseline**, **positive CUSUM drift**, and negative apparent-loss billing rules.
     - **Why this model?** Unsupervised `IsolationForest` needs **zero leak labels**—trained strictly on normal water rhythm, it detects unusual multi-feature days alongside CUSUM (which accumulates small persistent leaks across days before single-day spikes trigger).
  2. **Role 2 — Hydraulic stress (`backend/engine/roles/hydraulic.py`, feeds Work-Order/SLA scores & Sensor Health):**
     - **Model / Method:** Balanced **`LogisticRegression`** (`StandardScaler`, `class_weight="balanced"`, `max_iter=500`) across 72h pressure alerts & open work-order age (`55%` ML stress + `45%` backlog stress) plus independent `live` / `stale` / `offline` feed monitor.
     - **Why this model?** Pressure alarms and repair backlogs have very few positive samples and skewed class counts; balanced logistic regression produces stable, well-calibrated probabilities without overfitting `4` structured features.
  3. **Role 3 — Citizen reports (`backend/engine/roles/citizen_nlp.py` + `ingest.py`, feeds Report score & map clusters):**
     - **Model / Method:** Dual embeddings (**`istiaqfuad/triBne-e5-small`** `384`-d GPU / concept-expanded **`TfidfVectorizer(char_wb, ngram 3-5)`** CPU default) + **Union-Find graph clustering** (`<= 120 min`, `cosine >= 0.56`) + Unicode/Bangla-digit normalization + `31`-token Banglish-in-`en` detector + regex drainage negation (`জলাবদ্ধতা না`).
     - **Why these choices?** `triBne-e5-small` captures cross-lingual Bangla+English semantics natively when GPU is present; concept-expanded character n-gram TF-IDF survives typos/Romanized Banglish (`pani`/`paani`) and starts in milliseconds on clean CPU containers with zero runtime model downloads. Union-Find collapses repost storms into distinct clusters without inferring leak causes alone.
  4. **Role 4 — Impact ranker (`backend/engine/roles/impact_ranker.py`, builds final Queue rank):**
     - **Model / Method:** **`LGBMClassifier`** (`120` trees, `lr=0.06`, `depth=4`, `12` leaves across `20` leakage-free features; `0.9483` unseen ROC-AUC) blended `30%` with **`70%` 5-factor criteria** + **`fallback-rules v0.1`** (`60%` night flow + `40%` critical sites).
     - **Why this model?** Lightweight CPU gradient boosting captures non-linear combinations across telemetry, citizen clusters, weather, and critical hospitals/clinics/schools while keeping split importances inspectable.
- **The Referee (`Fusion policy` — `fusion.py`):** Evaluates 7 priority rules across the 4 specialists, enforces honest confidence caps (`stale <= 35%`, `offline <= 25%`, `model_down <= 40%`, `role_down -12%`, any `conf < 50% -> review_required`), shows rejected counterfactuals in **`Alternatives considered`**, and surfaces heat+leak narratives.

---

### Feature 5: Replaying Crisis Scenarios (`A`–`E`)
- **How to navigate:** Click any pill along the top-right scenario bar (**`Live baseline`** · **`A · Billing spike`** · **`B · Report flood`** · **`C · Stale pressure`** · **`D · Heat + leak`** · **`E · Case closure`**), then view **`Queue`**, **`Ward map`**, **`Case`**, or **`Why this rank`**.
- **What Happens Under Each:**
  - **A — Billing Spike (`DMA-JTR-002`):** Metered `612 kL` vs flat `462 kL` inflow (`-150 kL` apparent loss, `billing_batch`) triggers artifact policy (`52%` conf, `Review required`, NRW audit, blocks field crew dispatch `HTTP 409`).
  - **B — Report Flood (`DMA-DHN-003`):** **11 complaints** (purple map dots `5 -> 15`) collapse via Union-Find into **3 distinct clusters** (`dup_ratio = 0.727`), flat night meters + **`0.0 mm` 7d rain** -> **`38%` conf**, **`Review required`**, blocks excavation (`HTTP 409`), routes **`CREW-N1`** for acoustic check only.
  - **C — Stale / Offline Sensors (`DMA-GUL-014`, `DMA-MDP-007`):** `pressure_feed_status.json` marks `SNS-GUL-14A` **stale** (`14:32 UTC`) & `SNS-MDP-007B` **offline** (`10:05 UTC`), preserves `metric obs 2025-12-01 00:00 UTC retained` + `overlay 18:00 UTC`, caps confidence at **`35%`** / **`25%`**, sets `Review required`, and freezes order (**`Rank frozen`**).
  - **D — Heat + Leak (`DMA-MDP-007`):** Daytime jump (`+6.4%`) + persistent night loss (`24.3 kL/h`) generates **Multi-cause Narrative** (`64%` conf).
  - **E — Case Closure (`DMA-GUL-014` / `WO-8831`):** Closes `WO-8831` (`leak_repaired`), preserves `owner="crew_lead_night"`, frees **`CREW-N2`**, moves to **`Closed`** (`88%` conf, Rank #8), schedules 72h monitor.

#### Deep Meaning of Scenario B vs. Scenario C (Water Physics, Failure Modes & AI Logic)
Scenario **B** and Scenario **C** sit on **opposite boundaries of trustworthy decision intelligence** (which is why judges pick one or ask to combine both on a tie):

- **Scenario B (`B · Report flood`) — False-Positive Trap: *Loud Social Noise vs. Calm Pipe Physics***
  - **What Physically Happened (`citizen_reports_burst.csv` + `dma_metrics_overlay.csv`):** Inside just `18` minutes (`17:00–17:18 UTC`), **10 sudden complaints** arrive around Dhanmondi 27 (`DMA-DHN-003`) mixing Bangla (`"ধানমন্ডি ২৭-এ পানি নেই"`), English (`"Dhanmondi 27 no water"`), and a tricky negation (`RPT-B-0006`: `"জলাবদ্ধতা না পানি নেই"` = *NOT rain waterlogging — no water*), with missing GPS/hints on 3 rows. Meanwhile, at `18:00 UTC`, bulk pipe meters show **zero hydraulic anomaly** (`inflow_kl = 391.5`, `night_flow_kl_h = 12.4 kL/h`, `metered = 382.0` — identical to baseline) and Open-Meteo records **`0.0 mm` rain over 7 days**.
  - **Why Naive AI Gets Tricked:**
    1. *Volume Illusion:* Counting raw posts (`11` total) makes 1 localized complaint echoed 8 times look **10× more severe** than a silent main break near a hospital. Keyword filters also misread `"জলাবদ্ধতা"` as rain flooding instead of catching the negation `"না"`.
    2. *Physics Contradiction:* A major underground pipe rupture cannot leak thousands of liters without lifting zone `inflow_kl` and `night_flow_kl_h`. When citizens report dry taps while bulk meters stay flat, the real cause is a viral echo, a small local shut valve, or a tiny service-line fault below DMA meter sensitivity—**tearing up the street with excavators wastes an entire night shift**.
  - **How We Solve It:** Role 3 normalizes text, catches Banglish tagged `"en"`, overrides drainage negation, maps landmarks, and deduplicates via **Union-Find** (`11 -> 3` clusters, `dup_ratio = 0.727`). **Fusion** spots the contradiction (`reports` high vs `night_flow` flat), lowers certainty (`Confidence 38%`), flips `review_required = True`, hard-blocks heavy digging (`CREW-N2`, `HTTP 409`), and sends a light acoustic verification crew (`CREW-N1`) first.
  - **Demo Clicks:** **`B · Report flood`** -> **`Queue`** (`DMA-DHN-003`) -> **`Ward map`** (`5 -> 15` pins) -> **`Why this rank`** + **`Dhaka weather`** (`0.0 mm`).

- **Scenario C (`C · Stale pressure`) — False-Negative & Timestamp Trap: *Broken Telemetry vs. Truthful Uncertainty***
  - **What Physically Happened (`pressure_feed_status.json`):** At `18:00 UTC`, `SNS-GUL-14A` (`DMA-GUL-014`) stopped reporting at **`14:32 UTC`** (`stale`), `SNS-MDP-007B` (`DMA-MDP-007`) went dead at **`10:05 UTC`** (`offline`), and only `SNS-DHN-03` is `live`. Crucially, the overlay packet contains **status flags only—zero new flow numbers**, while the last true water measurements are from `00:00 UTC` (`18h` old)—and **those exact two silent zones happen to be the #1 and #2 biggest active leaks in the city**.
  - **Why Naive AI Fails Catastrophically:**
    1. *"Silent Sensors = Safe Zone" Fallacy:* If a ranker replaces missing telemetry with `0` or re-sorts strictly by active live feeds, **the two worst leaking DMAs sink to the bottom simply because their cell/SCADA modem disconnected**.
    2. *The "Timestamp Lie" Bug:* Overwriting the observation clock to `18:00 UTC` (or forward-filling stale values at `80%` confidence) tricks operators into thinking an 18-hour-old measurement happened right now.
  - **How We Solve It:** `hydraulic.py` keeps both clocks visibly separated (**`metric obs 2025-12-01 00:00 UTC retained`**, **`last live 14:32 UTC` / `10:05 UTC`**, **`overlay 18:00 UTC`**); `fusion.py` enforces hard uncertainty ceilings (`<= 35%` stale, `<= 25%` offline, `review_required = True`), **freezes queue priority (`Rank frozen` via `baseline_rank_order`)**, blocks automatic excavation (`HTTP 409`), and sets `/health` `"status": "degraded"`.
  - **Demo Clicks:** **`C · Stale pressure`** -> **`Queue`** (`Rank frozen`, `Confidence 35%` / `25%`) -> **`DMA-GUL-014`** (`Pressure feed`) -> **`System status`**.

- **Summary Comparison & Tie-Breaker Combo:** Scenario **B** prevents **Type I panic** (*noisy crowd, calm pipes → verify before digging*); Scenario **C** prevents **Type II blindness** (*dead sensors on active leaks → never drop rank, never fake 18:00 UTC certainty*). To replay **B + C together live**: click **`B · Report flood`** -> **`System status`** -> **`Live CSV / JSON ingest`** -> select **`pressure_feed_status (JSON)`** -> upload `Data_Pack/scenarios/scenario_c_stale_pressure/pressure_feed_status.json`.

---

### Feature 6: Human-Owned Workflow, Constraints & Audit (`Case` — Below Alert)
- **How to navigate:** Switch to **`Coordinator`** (bottom floating dock) -> open any Case -> scroll directly below **Operator alert** to **Ownership, crew constraints & workflow** and click **`Export audit JSON`** below the audit log. Switch to **`NRW analyst`** to reveal **Document a false positive**.
- **How Persistence & Safety Guards Work:**
  - Persisted in ACID SQLite (`case_state` + append-only `case_audit`, `backend/app/db.py`); no valves, bills, or dispatches trigger automatically.
  - **`_validate_crew_assignment` (`HTTP 409`)** blocks: (1) off-shift day crews (`CREW-D1/D2/D3`), (2) full crews (`CREW-N2` `1/1`, `CREW-N1` `2/2`—closing/reassigning frees slots immediately), (3) `excavation_repair` under `review_required` (`Scenario B/C`), (4) field dispatch on billing artifacts (`Scenario A`), and (5) editing `Closed`/`False positive` or ack/closing `Unassigned`.
  - `illegal_connection_review` explicitly prints *"Review category only (not theft proof)"*; notes scrub PII via `_redact()`.

---

### Feature 7: Surviving Bad Data & System Failures (`System status`)
- **How to navigate:** Click **`System status`** in the top navigation bar. Inspect **Rejected ingest log**, upload CSV/JSON in the ingest box, or click **`Simulate: model service down`**, **`Simulate: citizen-report role down`**, or **`Simulate: DB failure (read-only cache)`** (click again to **`Restore: ...`**). Scroll down for **`Recent structured JSON logs`**.
- **How Startup & Uploads Block All 6 Bad Rows (`invalid_ingest.csv` in `backend/engine/ingest.py`):**
  Every CSV enters a strict **4-stage gatekeeper** (`Why schema validation instead of fuzzy cleanup?` Ensures bad sensor files fail loudly with explicit per-row reasons instead of silently skewing ML scores):
  1. **Type Coercion (`clean_float`, `clean_nullable_str`):** Rejects **Row #5** (`DMA-MDP-007`, `metered_consumption_kl="abc"`).
  2. **Draft 2020-12 JSON Schema + ISO `FormatChecker`:** Rejects **Row #1** (`-50.0 < minimum 0`), **Row #2** (`"not-a-timestamp"` invalid ISO-8601), **Row #4** (`"unknown_flag"` invalid `VALID_QUALITY_FLAGS` enum), and **Row #6** (blank required `dma_id`).
  3. **Foreign-Key & Physics Invariants:** Rejects **Row #3** (`DMA-XXX-999` missing from `dma_master`) and enforces `night_flow_kl_h < inflow_kl / 24.0`.
  4. **Quarantine + Regex PII Scrubbing:** Logs rejection reason while masking BD phones (`[REDACTED_PHONE]`), emails (`[REDACTED_EMAIL]`), and raw `"text"` (`[REDACTED_TEXT:<len>ch]`).

- **3 Live Failure Modes (`POST /api/resilience`) & Telemetry:**
  - `model_down=True`: switches to `fallback-rules v0.1`, caps conf at `40%`, sets `Review required`.
  - `role_down=True`: fuses remaining 3 roles, lowers conf by `12%` (floor `12%`), prints **`Gap:`** notice.
  - `db_down=True`: keeps in-memory queue readable (`200 OK`, `read_only=True`), blocks mutations cleanly with **`HTTP 503`**.
  - `/metrics` tracks rolling `p50`/`p95` latency (`500`-req window) + 80-entry PII-redacted JSON log buffer; **`16` automated tests** (`tests/run_tests.py`) and **`load_test/run_load_test.py`** verify **`456.6 RPS`** (`p95 = 53.69 ms`, **`0%` errors**) on `GET /api/state`.

---

# Part 2: Compact Technical Reference

## 1. Repository Map & Env Vars
```text
Data_Pack/                  # Starter pack (10 Draft 2020-12 schemas, samples, A-E)
data/
├── external/               # Open-Meteo Dhaka weather (50d), OSM POIs (32 unique)
├── extended/               # 46d telemetry (368 rows), 37 sites, 153 reports, 8 polygons
└── app_state.sqlite        # Case ownership + immutable audit store
backend/
├── app/{main.py, db.py}    # FastAPI REST API, RuntimeMetrics, PII redactor, SQLite CaseStore
└── engine/
    ├── service.py, ingest.py, fusion.py, train.py
    ├── artifacts/models_bundle.joblib
    └── roles/{temporal.py, hydraulic.py, citizen_nlp.py, impact_ranker.py}
Sosta WASA by ResooL.html     # Single-file SPA (Leaflet + OSM + Offline SVG)
load_test/run_load_test.py  # Async httpx benchmark -> LOAD_TEST.md, OBSERVABILITY.md
tests/                      # run_tests.py (16 tests: ingest, roles/scenarios, API)
Dockerfile, docker-compose.yml, .github/workflows/ci.yml
```
- `WATERLOSS_DB_PATH`: `data/app_state.sqlite` locally; `/app/data/app_state.sqlite` in Docker.
- `WATERLOSS_PREFER_GPU`: `"0"` default (CPU bilingual char-ngram TF-IDF); `"1"` loads cached `istiaqfuad/triBne-e5-small`.

## 2. Zones, Crews & Extended Provenance
- **8 DMAs (`dma_master.csv`):** `DMA-GUL-014` (*Mohammadpur Beribadh*, `GUL`, `42k`), `DMA-DHN-003` (*Dhanmondi Rd 27 West*, `DHN`, `31k`), `DMA-MDP-007` (*Mirpur-10 Block A*, `MDP`, `55k`), `DMA-UTT-011` (*Uttara Sector 7*, `UTT`, `38k`), `DMA-JTR-002` (*Jatrabari Kadamtali*, `JTR`, `47k`), `DMA-BRD-005` (*Johnson Road*, `BRD`, `29k`), `DMA-MOT-012` (*Motijheel Commercial*, `MOT`, `12k`), `DMA-MDP-019` (*Mirpur-12 Pallabi*, `MDP`, `61k`).
- **Crews (`crews.csv`):** Night `CREW-N1` (*Acoustic 1*, `available`, `max=2`), Night `CREW-N2` (*Repair 1*, `busy` on `DMA-GUL-014` `WO-8831`, `max=1`), Day `CREW-D1` (`max=2`), `CREW-D2` (`max=2`), `CREW-D3` (`max=3`) all `off_shift`.
- **Extended Counts:** `368` daily metric rows (`100%` satisfy `night_flow_kl_h < inflow_kl/24.0`), `37` critical sites (`8/8` DMAs), `153` reports -> `94` clusters (`43` Banglish mismatches, `3` drainage negations, `5` bare `"Mirpur"`), `50` weather days (`0.0 mm` dry spell late Nov–Dec 3).

## 3. Ingest Cleaning & PII Redaction (`backend/engine/ingest.py`)
- **Quirk Fixes:** Splits pipe-separated `data_quality_flags` into arrays for Draft 2020-12 checks; converts literal `"null"` in `WO-9100`/`WO-9155`; accepts nullable `ts_end` on ongoing events (`PE-4401`); drops optional `None` keys prior to validation.
- **PII Regexes (`_redact_row_for_log`, `main.py::_redact`):** Phone `(?:\+?880?|0)1[3-9]\d{8}` -> `[REDACTED_PHONE]`; Email `[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}` -> `[REDACTED_EMAIL]`; rejected `"text"` -> `[REDACTED_TEXT:<len>ch]`.
- **Derived Telemetry:** `apparent_loss_kl = inflow_kl - metered_consumption_kl`, `night_to_avg_ratio = night_flow_kl_h / (inflow_kl / 24.0)`, `is_billing_batch_flag`, `is_negative_apparent_loss`.

## 4. Intelligence Role Formulas & Trained Models
- **Role 1 — `temporal.py` (`StandardScaler` + `IsolationForest(n_estimators=200, contamination=0.05)`):**
  - Strictly causal `.shift(1)` 14-day mean/std + positive **CUSUM**:
    $$\text{cusum}_t = \begin{cases} \max(0,\, 0.85 \cdot \text{cusum}_{t-1} + z_t - 0.45) & \text{if } z_t > -0.5 \\ \max(0,\, 0.40 \cdot \text{cusum}_{t-1}) & \text{otherwise} \end{cases}$$
  - Sigmoid anomaly $p_{\text{iso}} = 1 / (1 + \exp(6.0 \cdot \text{dec}))$; Open-Meteo 7-day rolling `rain_7d_mm`; co-jump check (`metered_1d >= 4.5%`, `inflow_1d >= 4.0%`, `|night_1d| < 3.0%`).
  - Score:
    $$\text{raw\_score} = \text{clip}\big(12.0 + \max(0, \text{nf\_pct})\cdot 1.45 + \min(28.0, \text{cusum}\cdot 3.8) + \max(0, \text{app\_z})\cdot 4.2 + p_{\text{iso}}\cdot 18.0,\; 10.0,\; 98.0\big)$$
- **Role 2 — `hydraulic.py` (`StandardScaler` + `LogisticRegression(class_weight="balanced", max_iter=500)`):**
  - 72h recent pressure alarms + open WO count/age (`wo_factor`, `sla_factor`), $P(\text{stress}) \times 100$ (`hydraulic_score = 0.55*ml + 0.45*wo`). Applies `pressure_feed_status.json` without editing telemetry values.
- **Role 3 — `citizen_nlp.py` + `ingest.py` (`triBne-e5-small` GPU / `TfidfVectorizer(char_wb, 3-5)` CPU):**
  - Window `[ref - 96h, ref + 24h]`, `NFC` + Bangla digits `0-9`, `31`-token Banglish detector, drainage-negation override, 4-stage geo-linker (`0.96 -> 0.85 -> 0.70 -> imputed`), Union-Find (`<= 120 min`, `cosine >= 0.56`):
    $$\text{report\_factor} = \min\big(96,\; \text{round}(\max(15.0,\; \text{distinct\_clusters}\cdot 22.0 + \min(22.0, \text{outage\_cnt}\cdot 4.5) + \min(14.0, \text{raw\_cnt}\cdot 1.5)))\big)$$
- **Role 4 — `impact_ranker.py` (`LGBMClassifier(n_estimators=120, lr=0.06, max_depth=4, num_leaves=12)`):**
  - Site weights (`hospital=38, clinic=28, school=20, other=12`), `FACTOR_WEIGHTS` (`night 0.30, reports 0.20, critical 0.20, wo 0.15, sla 0.15`), **`raw_priority_score = 0.70*multi_criteria + 0.30*ml_risk`** (or `0.60*night + 0.40*critical` on `fallback-rules v0.1`).
  - Evaluated unseen (`ROC-AUC = 0.9483`, `PR-AUC = 0.5000`, `F1 = 0.6667`) + holdout (`DMA-BRD-005` `99.96%` Rank #3 vs `DMA-UTT-011` `0.04%` Rank #7). Top splits: `nf_zscore_14d` (`176`), `nf_pct_vs_baseline` (`149`), `nf_cusum_pos` (`6`).

## 5. Fusion Policy Table (`backend/engine/fusion.py`)
| Rule | Condition | Pattern | Base Conf | Review | Action |
|---|---|---|---|---|---|
| 1 | `wo_status == "closed"` & low night flow | `Closed: metrics normalizing after repair` | `0.88` | `False` | `Closed`, owner kept (Scenario **E**) |
| 2 | `t.is_billing_artifact` | `Consumption spike: billing artifact suspected` | `0.52` | `True` | Roles 2/3 conflict, NRW audit (Scenario **A**) |
| 3 | Reports burst (`>=5` or `>=2 clu`) & flat pipes | `Report-driven suspicion (verify-first)` | `0.38` | `True` | Acoustic check only (Scenario **B**) |
| 4 | High night flow & heat co-jump / hot day | `Heat demand surge + suspected leak overlap` | `0.64` | `False` | Multi-cause `narr` (Scenario **D**) |
| 5 | `nf_z >= 1.5` or `nf_pct >= 12%` or `cusum >= 2.0` | `Night-flow uplift...` / `Sustained...` | `0.78` / `0.72` | `False` | Priority acoustic sweep (`CREW-N1`) |
| 6 | Open non-closed WO | `Open leak work order...` / `backlog` | `0.74` / `0.66` | `False` | Review-only note on `illegal_connection_review` |
| 7 | Else | `Nominal baseline` | `0.84` | `False` | Continue monitoring |

- **Caps & Sort:** `stale <= 0.35` (`frozen`), `offline <= 0.25` (`frozen`), `model_down <= 0.40`, `role_down -0.12`, `conf < 0.50 -> review=True`. Sorts by frozen `baseline_rank_order` if degraded, else `(Closed/FP, -score, id)`.

## 6. SQLite, API & UI Contracts
- **SQLite (`db.py`):** `case_state (scenario, dma_id, owner, status, resolution_code, notes, updated_at)` + append-only `case_audit (id, scenario, dma_id, ts, actor, action)`. `db_down=True` throws `DatabaseUnavailableError` -> `GET /api/state` serves cache (`read_only=True`), writes fail `HTTP 503`.
- **Key Routes (`main.py`):** `GET /`, `/health`, `/metrics`, `/api/state`, `/api/cases/{dma_id}/audit`; `POST /api/scenarios/{id}/replay`, `/api/ingest/{csv,csv_text,json}`, `/api/resilience`, `/api/cases/{dma_id}/{assign,ack,escalate,close,fp}` (`409` constraint guards).
- **UI (`Sosta WASA by ResooL.html`):** `#role-gate` + bottom `#role-dock`, `#queue`, `#map` (`Leaflet` + `Offline SVG`), `#signals-{code}` (`#sig-dma-select`), `#case-{code}` (`evLineHtml`, EN/বাংলা toggle, workflow + audit below alert, `weatherCardHtml`), `#system`. Responsive `< 600px` stacking.

## 7. Verification, Load Test & CI
- **Tests (`tests/run_tests.py`):** `16` passed (`test_ingest.py` `4`, `test_roles_and_scenarios.py` `9`, `test_api.py` `3`).
- **Load Test (`load_test/run_load_test.py`):** `GET /api/state` `456.6 RPS` (`p95=53.69 ms`), `GET /health` `524.1 RPS` (`p95=85.78 ms`), `Scenario B` replay `1.0 RPS` (`p95=3047.75 ms`), `invalid_ingest` `3.2 RPS` (`p95=1723.79 ms`) — **`0%` errors across all batches**.
- **Container & CI:** `python:3.12-slim` + `libgomp1` (`HEALTHCHECK` on `/health`); GitHub Actions runs `tests/run_tests.py`, CLI scenarios B/C, and `docker compose` smoke tests.

## 8. Quick Judge Q&A
- **Why does LightGBM have `0.9483` ROC-AUC and `0.5000` PR-AUC on unseen rows?** Unseen rows have only `3` positive leak days out of `32`, so thresholded PR/F1 moves sharply on single borderline days even though ranking contrast is strong (`99.96%` leak vs `0.04%` clean). Blending `30%` ML with `70%` operational weights + policy caps stabilizes triage.
- **How do you guarantee no target leakage?** `ground_truth_tag` and all `target_*` columns are banned from feature lists (enforced by unit test) and all rolling baselines use `.shift(1)`.
- **How does Citizen NLP run fast offline on CPU?** Character n-gram `TfidfVectorizer` with bilingual concept expansion (`WATERLOSS_PREFER_GPU=0`) + `120 min` / `cosine >= 0.56` Union-Find clusters all 11 Dhanmondi Scenario B posts into 3 clusters in milliseconds.
- **Why freeze ranks in Scenario C?** Re-sorting on silent telemetry could push an active leak down just because its sensor stopped talking. Freezing `baseline_rank_order` and capping confidence forces human verification first.
