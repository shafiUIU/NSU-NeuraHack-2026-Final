# Sosta WASA by ResooL — UI & Implementation Notes

## 1. Role Switcher (`Coordinator` / `Crew lead` / `NRW analyst`)
- **Current state:** Role only controls action buttons inside **Ownership and audit** (`Assign`, `Acknowledge`, `Escalate`, `Close case`, `Mark false positive`) and records the actor name in the audit log.
- **For the final system (two options):**
  - **Option A — Keep Role global & make it useful everywhere:**
    - *Coordinator:* sees crew capacity, "Fits tonight's crew" badge, and dispatch controls.
    - *Crew lead:* prioritizes assigned cases, highlights "Where & next step" (acoustic/pressure verification brief), and focuses on Acknowledge / Close.
    - *NRW analyst:* highlights `Signals and fusion` disagreements, false-positive candidates (e.g., `billing_batch` in Scenario A), and "Mark false positive".
  - **Option B — Simplify UI (allowed by Problem Statement Section 4):**
    - Move `Acting as: Role` inside **Ownership and audit** so there is no top-level dropdown that looks inactive on Queue, Map, or Case views.

## 2. Ward Map Interactivity (Later Upgrade)
- **Why it is static now:** Currently renders an offline SVG from `dma_master.csv`, `dma_boundaries.geojson`, and `critical_sites.csv`; shapes only have hover `<title>` tooltips and clicks are handled via the ranked list beside the map.
- **Planned upgrade with Leaflet + OpenStreetMap:**
  - Integrate **Leaflet** using OpenStreetMap tiles (allowed with citation under Problem Statement Section 12).
  - Render clickable DMA polygons (`dma_boundaries.geojson`) and clickable DMA centroids (`dma_master.csv`) that open the case or highlight it in a popup.
  - Plot clickable markers for `critical_sites.csv` (clinics, schools, hospitals) and geocoded `citizen_reports.csv` points.
  - Keep the offline SVG as an automatic fallback if map tiles fail to load during the live demo.

## 3. Data & NLP Pipeline Reminders
- Do **not** remove Banglish or pre-clean raw CSVs manually—handle BN/EN/Banglish and mislabelled `language` tags in ingest/NLP.
- Do **not** classify citizen reports into Scenarios A–E; use the Citizen Reports role for **normalization, landmark→DMA resolution (`landmark_gazetteer.csv`), TF-IDF deduplication/clustering, and symptom scoring**, and let the **Fusion layer** detect cross-signal conflicts (Scenarios A–E).
