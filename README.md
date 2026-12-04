# Water Loss & Leak Prioritization Command Platform

*NSUCEC NeuraHack 2026 Final — Build. Fuse. Prioritize. Deploy. Observe.*

An end-to-end decision-support command platform for municipal Non-Revenue Water (NRW) and leak triage across 8 synthetic DMAs. Combines schema-strict multi-source ingest, **4 distinct AI/ML/NLP intelligence roles**, a **conflict- & staleness-aware Fusion Policy Engine**, human-owned case workflows, interactive operator UI + ward map, resilience toggles, observability endpoints, and load testing.

---

## Quick Start (One Command)

### Option A — Docker Compose (Recommended Clean-Machine Launch)
```bash
docker compose up --build
```
Then open **http://localhost:8000/** for the Operator UI and verify health:
```bash
curl http://localhost:8000/health
```

### Option B — Local Python (`uvicorn`)
```bash
pip install -r requirements.txt
uvicorn backend.app.main:app --host 0.0.0.0 --port 8000
```
*(Optional: set `WATERLOSS_PREFER_GPU=1` on a CUDA laptop to use locally cached `istiaqfuad/triBne-e5-small`; default `0` uses the Banglish-normalized CPU TF-IDF fallback inside clean containers.)*

---

## How `Data_Pack` & Extended History Are Loaded
1. On startup, `backend/app/main.py` initializes `WaterLossEngine` (`backend/engine/service.py`), validates and loads all 8 baseline files from `Data_Pack/samples/` + clearly labelled multi-week extensions from `data/extended/` + Open-Meteo Dhaka weather from `data/external/`.
2. Every original `Data_Pack` row is preserved verbatim (`data_origin="original_datapack"`).
3. On boot, `Data_Pack/samples/invalid_ingest.csv` is audited automatically through the validator, rejecting all 6 malformed rows and logging them (PII-redacted) into **System status**.

### Scenario Replay (CLI or HTTP API or UI Bar)
- **UI:** Click `Live baseline`, `A · Billing spike`, `B · Report flood`, `C · Stale pressure`, `D · Heat + leak`, or `E · Case closure` in the top bar (or upload custom CSVs inside **System status**).
- **CLI:**
  ```bash
  python -m backend.engine.service --scenario B
  python -m backend.engine.service --scenario C
  ```
- **API:** `POST /api/scenarios/B/replay`, `POST /api/scenarios/C/replay`, `POST /api/ingest/csv`, `POST /api/resilience`.

---

## Intelligence Roles & Project Layout
- `backend/engine/ingest.py` — Draft 2020-12 schema validation, quirk normalization, PII redaction, Scenario C/E overlays.
- `backend/engine/roles/`:
  1. `temporal.py` — 14d causal rolling baseline, CUSUM, `IsolationForest`, billing-artifact vs. demand-surge separation.
  2. `hydraulic.py` — `LogisticRegression` stress scoring, pressure alerts, WO SLA age, separate `live`/`stale`/`offline` freshness.
  3. `citizen_nlp.py` — Bangla/English/Banglish normalization, landmark gazetteer resolution, semantic clustering (`triBne-e5-small` / concept-expanded TF-IDF CPU fallback).
  4. `impact_ranker.py` — `LGBMClassifier` leak risk + critical sites + crew shift limits (`crews.csv`) + deterministic rule fallback (`model_down`).
- `backend/engine/fusion.py` — Conflict resolution (Scenario B verify-first), rank freeze & confidence capping (Scenario C), overlap attribution (Scenario D), EN/বাংলা evidence-bound alerts.
- `backend/app/` — FastAPI + SQLite workflow persistence with read-only cached fallback (`db_down`), `/health`, `/metrics`, redacted structured JSON logs.
- `Water Loss Command.html` — Operator UI (`Queue`, `Ward map` with Leaflet+OSM + Offline SVG fallback, `Case`, `Signals`, `Ownership & Audit`, `System status`).

---

## Testing, Training & Evidence Docs
```bash
# Re-train models (strict < 2025-11-28 train / >= 2025-11-28 unseen test split)
python backend/engine/train.py

# Run full unit & API integration tests
python tests/run_tests.py

# Run concurrent load test & refresh docs/LOAD_TEST.md + docs/OBSERVABILITY.md
python load_test/run_load_test.py
```

### Deliverable Documentation Index
- Data generation, external sources (Open-Meteo, OpenStreetMap Photon) & limitations: [`docs/DATA_NOTE.md`](docs/DATA_NOTE.md)
- Intelligence validation & unseen holdout metrics: [`docs/INTELLIGENCE_VALIDATION.md`](docs/INTELLIGENCE_VALIDATION.md)
- Responsible-design & human-review boundaries: [`docs/RESPONSIBLE_DESIGN.md`](docs/RESPONSIBLE_DESIGN.md)
- Observability evidence (`/health`, `/metrics`, logs): [`docs/OBSERVABILITY.md`](docs/OBSERVABILITY.md)
- Concurrent load-test report: [`docs/LOAD_TEST.md`](docs/LOAD_TEST.md)
- Architecture diagram: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) ([`docs/architecture.png`](docs/architecture.png))
- Automated CI pipeline: [`.github/workflows/ci.yml`](.github/workflows/ci.yml) (`tests/run_tests.py` + `docker compose` build & `/health` smoke check)
- 4-minute judge demonstration runbook: [`docs/DEMO_SCRIPT.md`](docs/DEMO_SCRIPT.md)
