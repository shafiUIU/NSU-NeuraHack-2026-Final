# Two-Person Build Division & Remaining Work — Water Loss Command Platform

*Updated at Final Day Checkpoint — core build, ML/NLP engine, FastAPI backend, UI, docs, and load test code are implemented; below tracks completed items and divides all remaining verification, container testing, cleanup, and demo prep cleanly between both team members.*

---

## Current Status — Section 13 Deliverables

| # | Deliverable (from PDF Section 13) | Current Status | Repo Artifact |
|---|---|---|---|
| 1 | Working end-to-end application | **Built (needs browser + Docker E2E test)** | `backend/engine/` + `backend/app/` + `Water Loss Command.html` |
| 2 | Setup & deployment instructions | **Built (Docker build untested locally)** | `README.md`, `Dockerfile`, `docker-compose.yml`, `requirements.txt` |
| 3 | Architecture diagram (`ingest → roles → fusion → app → monitoring`) | **Done** | `docs/ARCHITECTURE.md` + `docs/architecture.png` |
| 4 | Evidence for ≥3 intelligence roles & validation approach | **Done (`15/15` tests passing)** | `backend/engine/train.py`, `tests/`, `docs/INTELLIGENCE_VALIDATION.md` |
| 5 | Operator UI (queue + map + cases + explanations) | **Built (needs browser UI click-through)** | `Water Loss Command.html` (Queue, Leaflet+OSM / SVG map, Case, Signals, Workflow, System) |
| 6a | Data note (extended history, external sources, limitations) | **Done** | `docs/DATA_NOTE.md`, `data/extended/`, `notebooks/01_clean_and_generate_datasets.ipynb` |
| 6b | Responsible-design note | **Done** | `docs/RESPONSIBLE_DESIGN.md` |
| 7 | Observability evidence (`/health`, `/metrics`, JSON logs) | **Built (refresh after latest UI/API edits)** | `docs/OBSERVABILITY.md`, `/health`, `/metrics` |
| 8 | Resilience demonstration (`model_down`, `role_down`, `db_down`, Scenario C, `invalid_ingest`) | **Verified via API tests (needs UI demo check)** | `POST /api/resilience`, `backend/app/db.py`, `backend/engine/fusion.py` |
| 9 | Load-test method and results | **Ran prior to `report_points` edit (needs 30s re-run)** | `load_test/run_load_test.py` → `docs/LOAD_TEST.md` |
| 10 | Live demonstration ready (Section 14 checklist) | **Remaining** | Joint live walkthrough of Scenarios **B** & **C** |
| *Rec.* | Automated ingest & API tests | **Done (`15/15` passing)** | `tests/test_ingest.py`, `tests/test_roles_and_scenarios.py`, `tests/test_api.py` |
| *Rec.* | `model_version` / `policy_version` in API | **Done** | `impact-ranker-lgbm v1.0` + `fusion-policy v1.0` |
| *Rec.* | Case audit export | **Done** | `GET /api/cases/{dma_id}/audit` + UI `Export audit JSON` |

---

## Remaining Work Split (From 12:51 PM to Demo)

### Person 1 (Afnan) — Container Build, Visual Browser QA & Map/Tiles Check

1. **Docker Clean-Machine Verification (Priority #1)**
   - Pull latest `main` once Person 2 pushes.
   - Run `docker compose up --build` on your machine (Docker is not available on Person 2's Windows laptop).
   - Verify container starts cleanly in CPU mode (`WATERLOSS_PREFER_GPU=0`), passes Docker `HEALTHCHECK`, and serves `http://localhost:8000/`.
   - Run quick curl checks: `curl http://localhost:8000/health` and `curl http://localhost:8000/metrics`.

2. **Interactive Browser UI & Map Verification (`http://localhost:8000/`)**
   - Visually test **Queue + Role Switcher** (`Coordinator` / `Crew lead` / `NRW analyst`) across desktop & mobile widths.
   - Visually verify **Ward map**: Leaflet + OpenStreetMap tiles load, all `8/8` polygons, `37` critical sites, and citizen report markers appear, popups open each case cleanly, and **Offline SVG** toggle renders cleanly if tiles fail.
   - Visually verify **বাংলা alert** script rendering (`Hind Siliguri` font) and **Export audit JSON** file download (`*_audit.json`).
   - Verify duplicate root docs cleanup decision if desired (`architecture/` mirror & `README_Afnan.md`).

3. **Live Demo Ownership (UI + Deploy Walkthrough)**
   - Prepare to drive the browser & terminal showing `docker compose up`, `/health`, `/metrics`, **Ward map**, and **Case workflow (`Assign → Ack → Close`)**.

---

### Person 2 (Shafiul) — Git Sync, Refreshed Benchmarks, Validation & Resilience QA

1. **Commit, Push & Repo Hygiene (Priority #1 — Unblocks Person 1)**
   - Push latest verified changes (`docs/architecture.png`, `docs/ARCHITECTURE.md`, `README.md`, `Water Loss Command.html`, `backend/engine/service.py`, `tests/test_api.py`) so Person 1 has the exact final state.
   - Remove redundant root `DATA_NOTE.md` only if both agree `docs/DATA_NOTE.md` is the canonical copy (otherwise keep synchronized).

2. **Refresh Post-Edit Benchmarks & CLI Checks (`~2 minutes`)**
   - Re-run `python load_test/run_load_test.py` against the updated server (`report_points` + `/api/ingest/json`) so `docs/LOAD_TEST.md` and `docs/OBSERVABILITY.md` reflect the exact final build.
   - Re-run `python tests/run_tests.py` (`15/15`) and test CLI scenario commands (`python -m backend.engine.service --scenario B` and `--scenario C`).
   - *(Optional)* Soften LGBM regularization in `backend/engine/train.py` if smoother risk probability calibration is desired; keep zero `ground_truth_tag` leakage verified.

3. **Live Browser / API Resilience & Upload QA**
   - Test uploading `Data_Pack/samples/invalid_ingest.csv` (`accepted=0, rejected=6`) and `Data_Pack/scenarios/scenario_c_stale_pressure/pressure_feed_status.json` live via **System status → Upload & Validate**.
   - Test clicking all 3 resilience toggles (`model_down`, `role_down`, `db_down`) and verify write actions (`Assign`/`Close`) return `503` cleanly with the read-only banner.

4. **Live Demo Ownership (Data, Roles, Fusion & Scenarios Explainer)**
   - Prepare to walk judges through extended history provenance (`docs/DATA_NOTE.md`), the 4 roles (`backend/engine/roles/`), Scenarios **B** vs. **C** fusion logic, and `docs/INTELLIGENCE_VALIDATION.md`.

---

### Shared Final Rehearsal (Both — 30 Min Before Judging, Section 14 Pre-Demo Checklist)

Run together from a freshly booted `docker compose up` instance:
- [ ] `>=2` ingest sources operational & `invalid_ingest.csv` rejected/logged (`6/6`)
- [ ] `>=3` intelligence roles inspectable in **Signals and fusion** + affect rank
- [ ] **Scenario B** replayed live: `DMA-DHN-003` verify-first, conflict pills, cross-lingual dedup clusters, report markers on map
- [ ] **Scenario C** replayed live: `DMA-GUL-014` stale (`35%`), `DMA-MDP-007` offline (`25%`), rank frozen, original timestamps shown
- [ ] **Case workflow**: at least one full transition (`Assign → Acknowledge → Close/Escalate`) + `Export audit JSON`
- [ ] **Resilience demo**: toggle `model_down` fallback ranker, `role_down` gap, or `db_down` read-only cache
- [ ] **Observability & Load Test**: show `/health`, `/metrics`, PII-redacted structured logs (`docs/OBSERVABILITY.md`), and `docs/LOAD_TEST.md`
- [ ] **Guardrails check**: confirm safe wording everywhere (no theft verdicts, no auto-dispatch/billing/valves)
