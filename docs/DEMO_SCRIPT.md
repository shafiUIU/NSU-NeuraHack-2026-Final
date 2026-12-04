# Live Judge Demo Runbook (4 Minutes — Section 14 Aligned)

**Target URL:** `http://localhost:8000/` (served from Docker Compose CPU build `WATERLOSS_PREFER_GPU=0`)  
**Roles:**
- **Person 1 (Deploy, UI, Workflow & Observability):** Drives the terminal, UI views, case transitions, audit download, and `/health` + `/metrics`.
- **Person 2 (Data, 4 AI/NLP Roles, Fusion & Guardrails):** Explains extended data provenance, role outputs, Scenarios B & C fusion policy, and responsible-design guarantees.

---

## Pre-Demo Check (2 Minutes Before Judging)

1. Confirm Docker container is healthy on a clean terminal:
   ```bash
   docker compose up --build -d
   docker compose ps
   curl -fsS http://127.0.0.1:8000/health
   ```
   Verify `status: "ok"`, `engine_loaded: true`, `db_status: "ok"`, `scenario: "base"`.
2. Open `http://localhost:8000/` in the browser, ensure Scenario is set to **`Live baseline`**, Role is **`Coordinator`**, and all 3 resilience toggles in **System status** are off (buttons read `Simulate: ...`).
3. Keep a second tab or terminal ready for [`docs/LOAD_TEST.md`](LOAD_TEST.md) and `/metrics` if judges inspect raw JSON.

---

## 0:00 – 0:45 | Operator Queue, Roles & Ward Map

| Step | Action in UI / Terminal | Speaking Cue |
|---|---|---|
| 1 | Pick **`Control-room coordinator`** from the opening role chooser (or stay on **`Queue`** `8 of 8 DMAs`), scan ranked zones and tonight's `crews.csv` capacity banner. | **Person 1:** *"We start by selecting an operator role—here as Coordinator—to see our live command queue built with FastAPI, SQLite, and CPU AI models running in Docker across 46-day Data_Pack history and tonight's night-shift crew capacity."* |
| 2 | Switch roles via the **bottom-center floating Role Dock**: `Coordinator` → `Crew lead` → `NRW analyst` → back to `Coordinator`. | **Person 1:** *"Notice every role sees only its own tools: Coordinator manages fleet capacity & full dispatch, Crew lead gets prioritized field Next steps and Ack/Close only, and NRW analyst sees signal caveats plus False-Positive audit controls without dispatch buttons."* |
| 3 | Click **`Ward map`**. Point out `8/8 polygons`, `37 critical sites` (amber), and purple citizen reports on OpenStreetMap tiles. Click one DMA marker popup → **`Open case`**, then switch back and briefly toggle **`Offline SVG`** → **`Leaflet + OSM`**. | **Person 1:** *"Our Ward map renders all 8 DMA boundaries, 37 critical sites, and geocoded citizen reports on Leaflet/OSM, with one-click case navigation and an automatic offline SVG vector fallback if tiles drop."* |
| 4 | Highlight intelligence pipeline link ([`ARCHITECTURE.md`](ARCHITECTURE.md)). | **Person 2:** *"Under the hood, four CPU roles score every DMA: Temporal NRW anomaly (`IsolationForest` + 14d baseline), Hydraulic stress (`LogisticRegression`), Citizen NLP (`triBne-e5-small` / concept-expanded TF-IDF fallback), and Impact Ranker (`LGBMClassifier`) before reaching our Fusion policy."* |

---

## 0:45 – 1:35 | Scenario B — Report Flood vs. Flat SCADA

| Step | Action in UI | Speaking Cue |
|---|---|---|
| 1 | Click **`B · Report flood`** in the top scenario bar. | **Person 1:** *"Now we replay Scenario B: a social-media and hotline burst hits Dhanmondi."* |
| 2 | Click **`Ward map`** briefly to show purple citizen report markers jump from `5` to `15`, then open **`DMA-DHN-003`** (show **`Dhaka weather & rainfall context`** `0.0 mm dry spell`), then click **`Why this rank`** (in Case header or top navigation bar). | **Person 2:** *"Our Citizen NLP role deduplicates 11 recent posts (10 burst + 1 baseline) around Dhanmondi 27 across Bangla, English, and Banglish into 3 distinct clusters using our landmark gazetteer—while Temporal and Hydraulic SCADA feeds remain flat, and Open-Meteo confirms `0.0 mm` 7-day rainfall so surface complaints aren't monsoon flooding."* |
| 3 | Point to **`Confidence 38%`**, **`Review required`** badge, and click **`বাংলা`** in **`Operator alert (evidence-bound)`**. | **Person 2:** *"Instead of dispatching excavation crews blindly on viral noise, the Fusion policy flags the cross-role conflict, caps confidence at 38%, mandates `Review required`, and outputs a verify-first acoustic check in both English and evidence-bound বাংলা."* |

---

## 1:35 – 2:15 | Scenario C — Stale & Offline Pressure Feeds

| Step | Action in UI | Speaking Cue |
|---|---|---|
| 1 | Click **`C · Stale pressure`** in the top bar. Stay on **`Queue`** and point out **`DMA-GUL-014`** and **`DMA-MDP-007`**. | **Person 1:** *"Next, Scenario C replays `pressure_feed_status.json` where field pressure sensors degrade mid-shift."* |
| 2 | Open **`System status`** → **`Pressure & ingest feeds`**, pointing to `SNS-GUL-14A` (`stale`) and `SNS-MDP-007B` (`offline`). | **Person 2:** *"Look at the hard safety response: `DMA-GUL-014` drops to a `35%` confidence cap (`metric obs 2025-12-01 00:00 UTC retained`, `last live 14:32 UTC`, `overlay 18:00 UTC`) and `DMA-MDP-007` drops to `25%` (`10:05 UTC` last live), both with `Rank frozen` and `Review required`. Stale feeds never invent high certainty or overwrite original observation timestamps."* |

---

## 2:15 – 3:05 | Human Case Workflow + Audit Export + Guardrails

| Step | Action in UI | Speaking Cue |
|---|---|---|
| 1 | Click **`Live baseline`**, open **`#1 DMA-GUL-014`**, and scroll directly below **`Operator alert`** to **`Ownership, crew constraints & workflow`**. | **Person 1:** *"Back on live baseline, dispatch and audit sit directly inside the Case below the EN/বাংলা alert. Notice shift and safety constraints are enforced live: off-shift day crews and busy/incompatible crews stay disabled."* |
| 2 | With Role = **`Coordinator`**, select `CREW-N1` and click **`Assign`** (watch `CREW-N2` free up cleanly). Switch Role = **`Crew lead`** → click **`Acknowledge`**. Enter resolution code `leak_repaired`, add note, and click **`Close case`**. | **Person 1:** *"We assign the night crew, field lead acknowledges on arrival, and closes the case with a resolution code persisted to SQLite—freeing crew slots automatically."* |
| 3 | Click **`Export audit JSON`** (`/api/cases/DMA-GUL-014/audit` → `DMA-GUL-014_audit.json`). Open downloaded JSON briefly. | **Person 1:** *"Every step appends an immutable audit trail with timestamps, actor role, model version, and policy version."* |
| 4 | State Section 15 guardrails ([`RESPONSIBLE_DESIGN.md`](RESPONSIBLE_DESIGN.md)). | **Person 2:** *"Across the entire platform, we enforce no accusations or theft verdicts—`illegal_connection_review` stays an audit label only—no autonomous valve/billing actuation, and unit-tested separation keeping `ground_truth_tag` out of all training features."* |

---

## 3:05 – 4:00 | Resilience Toggles, Rejected Ingest & Observability

| Step | Action in UI / Docs | Speaking Cue |
|---|---|---|
| 1 | Click **`System status`** and scroll to **`Rejected ingest log (6 rows · PII-redacted)`**. | **Person 1:** *"On startup—and on any live CSV or JSON upload right above—`invalid_ingest.csv` is schema-validated against Draft 2020-12: all 6 malformed rows are rejected cleanly with phones, emails, and complaint bodies PII-redacted."* |
| 2 | Toggle **`Simulate: model service down`** → show fallback ranker → restore.<br>Toggle **`Simulate: citizen-report role down`** → restore.<br>Toggle **`Simulate: DB failure (read-only cache)`** → point out `degraded_cached (read-only)` & `503` write block → **Restore**. | **Person 1:** *"Each failure mode degrades safely: `model_down` swaps in our deterministic rule ranker (`fallback-rules v0.1`), `role_down` fuses the 3 healthy roles with an explicit gap note, and `db_down` freezes mutations cleanly with `503` while serving cached reads."* |
| 3 | Show **`Runtime observability (/metrics)`** tiles + **`Recent structured JSON logs`**, then briefly show [`docs/LOAD_TEST.md`](LOAD_TEST.md) and [`.github/workflows/ci.yml`](../.github/workflows/ci.yml). | **Person 1 & Person 2:** *"Our `/health` and `/metrics` endpoints track latency and errors live. Under concurrent load testing (`load_test/run_load_test.py`), `GET /api/state` achieved `456.6 RPS` (`p50 = 41.32 ms`, `p95 = 53.69 ms`, `0%` errors) and CI automates both unit tests and `docker compose` smoke verification."* |

---

## Emergency Recovery During Live Demo

- Reset engine state anytime cleanly without restarting Docker: click **`Live baseline`** (or `POST /api/scenarios/base/replay`).
- Make sure all 3 toggles in **`System status`** read **`Simulate: ...`** (none reading `Restore: ...`) before switching scenarios.
- If external OSM tile servers are throttled on conference Wi-Fi, click **`Offline SVG`** in **Ward map** for zero-dependency vector polygons, 37 critical sites, and citizen report points.
