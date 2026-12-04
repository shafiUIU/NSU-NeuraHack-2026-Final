# Data Note — Water Loss & Leak Prioritization Command Platform

*Prepared for NSUCEC NeuraHack 2026 Final (`NSU-NeuraHack-2026-Final`)*  
*Reproducible pipeline:* [`../notebooks/01_clean_and_generate_datasets.ipynb`](../notebooks/01_clean_and_generate_datasets.ipynb)  
*Shared modules:* [`../backend/engine/ingest.py`](../backend/engine/ingest.py), [`../src/dataset_generator.py`](../src/dataset_generator.py)

---

## 1. Starter Data Preservation Policy
All raw files under [`../Data_Pack/`](../Data_Pack/) remain strictly unmodified. Every extended table under `data/extended/` carries a `data_origin` provenance column:
- `original_datapack`: starter rows preserved verbatim from `Data_Pack/samples/`.
- `generated_baseline_v1` / `generated_wo_history_v1` / `generated_pe_history_v1` / `generated_reports_v1`: deterministic seeded (`seed=2026`) multi-week extensions.
- `osm_photon_extension` / `curated_dhaka_extension` / `generated_service_polygon`: spatial extensions anchored to `dma_master.csv` coordinates.
- `open-meteo-archive`: real historical Dhaka meteorological series.

---

## 2. Schema Validation & Quirk Resolution (`data/cleaned/`)
All starter tables (`samples/`) and scenario files (`scenarios/`) are validated against all 10 Draft 2020-12 schemas in `Data_Pack/schemas/` (including an explicit ISO-8601 UTC `date-time` format checker that permits `null` where allowed by schema, such as ongoing `PE-4401` with `ts_end = null`).

| Quirk in `Data_Pack/` | Implemented Cleaning Rule | Verified Result |
|---|---|---|
| `data_quality_flags` is pipe-separated in CSV, array in schema | Split on `\|` during schema validation; re-serialized consistently (`is_billing_batch_flag`, `is_stale_or_estimated`) | 17/17 starter metric rows valid; 6/6 invalid rows rejected |
| `invalid_ingest.csv` bad rows | Validated schema bounds, ISO UTC timestamps, enum flags, numeric finite checks, and `dma_master` FK | All 6 rows rejected & logged in `data/cleaned/rejected_ingest_log.{csv,json}` |
| `billing_batch` negative apparent loss | Computes `apparent_loss_kl = inflow_kl - metered_consumption_kl` and flags `is_negative_apparent_loss` | Scenario A `DMA-JTR-002`: `-150.0 kL`; `DMA-DHN-003` Nov 30: `-129.3 kL` |
| `work_orders.csv` literal `"null"` string | `clean_nullable_str()` converts `"null"` to true null; SLA urgency and open age computed vs `2025-12-01T18:00:00Z` | `WO-9100`, `WO-9155` normalized cleanly; `illegal_connection_review` marked review-only |
| Scenario C flags-only overlay | Keeps last known readings & `reading_ts` intact, appends `feed_status`, `last_live_at`, and caps confidence in fusion | `DMA-GUL-014` stale (`conf <= 0.35`), `DMA-MDP-007` offline (`conf <= 0.25`) |
| Scenario E partial WO update | Merges `work_order_update.json` into `WO-8831` preserving `assignee_role=crew_lead_night` and emits audit diff | Audited in `data/cleaned/scenarios/scenario_e_audit_event.json` |
| Bilingual / Banglish & mislabelled `language` | NFC Unicode normalization, Bangla numeral mapping (`০-৯ → 0-9`), script/Banglish lexicon detector, drainage negation flag (`RPT-B-0006`) | Catches Banglish tagged `en` (`RPT-1010`, `RPT-1020`) |
| Missing `dma_id_hint`, GPS & `duplicate_of` | Bilingual alias matcher + centroid fallback + `istiaqfuad/triBne-e5-small` (`CUDA RTX 4060`) time/DMA clustering (`120 min`, cosine `>= 0.56`) | Scenario B 10 burst reports → **10/10 resolved to `DMA-DHN-003`**, **2 distinct clusters**; ambiguous `"Mirpur"` flagged `needs_geo_review=True` |
| Partial `holdout_injection.csv` | Completed missing `metered_consumption_kl`, `inflow_kl`, and `data_quality_flags` from latest baseline for offline self-test | Exported to `data/cleaned/holdout_injection_completed.csv` |

---

## 3. Public External Datasets Collected & Citations

1. **Open-Meteo Historical Weather Archive API** (`data/external/dhaka_weather_openmeteo_2025.csv`)  
   - **Coverage:** `2025-10-15` to `2025-12-03` (50 daily observations) queried at Dhaka DMA network centroid (`23.77°N, 90.39°E`).  
   - **Fields:** `temperature_2m_max`, `temperature_2m_min`, `temperature_2m_mean`, `apparent_temperature_max`, `precipitation_sum`, `rain_sum`, rolling 14-day `heat_anomaly_c`, `is_hot_day` (13 days), `is_rain_day` (10 days).  
   - **Role:** Conditions baseline consumption variability, models heat demand surges, and confirms `0.0 mm` rainfall during `2025-11-28..2025-12-03` (useful rainfall disambiguation context).  
   - **Citation:** Open-Meteo Historical Weather API (`https://archive-api.open-meteo.com/v1/archive`), CC-BY 4.0 / ERA5 reanalysis.

2. **OpenStreetMap POIs via Photon Geocoding API** (`data/external/osm_dhaka_pois.csv`)  
   - **Coverage:** 138 raw OSM school, clinic, and hospital hits queried inside tight bounding boxes (`±0.014°`) around each of the 8 `dma_master.csv` centroids.  
   - **Deduplication & Assignment:** Each OSM POI is strictly assigned to its single nearest DMA within `0.011°` (~1.2 km) and deduplicated by `osm_id` & name. Extends [`critical_sites_extended.csv`](../data/extended/critical_sites_extended.csv) from **5 starter sites (covering 4 DMAs)** to **37 sites (5 original + 32 OSM) covering all 8/8 DMAs** cleanly against `critical_sites.schema.json`.  
   - **Citation:** OpenStreetMap contributors (`ODbL`) accessed via Komoot Photon API (`https://photon.komoot.io/api/`).

---

## 4. Synthetic Multi-Week Extension Design (`data/extended/`)

Because starter metrics cover only 4 days for 3 DMAs and 1 day for 5 DMAs, the baseline is extended cleanly backward to cover **46 days (`2025-10-17` to `2025-12-01`) across all 8 DMAs (`368` daily rows)**:

- **Calendar & Weather Alignment:** Consumption follows Bangladesh's Sunday–Thursday workweek vs. Friday–Saturday weekend (notably lowering demand in commercial `DMA-MOT-012` on Fri/Sat) plus Open-Meteo daily temperature anomalies (`0.014` per °C above mean).
- **Controlled Historical Episodes (`2025-10-20` to `2025-11-22`, resolved before `2025-11-25` handoff):**
  - `physical_leak_onset` (28 total rows across historical + starter bursts): progressive multi-day uplift in `night_flow_kl_h` (+18% to +42%) and widening `apparent_loss_kl`.
  - `billing_batch_artifact` (5 total rows): sudden `+30–40%` jump in `metered_consumption_kl` only (`inflow_kl` flat → negative apparent loss, flagged `billing_batch`).
  - `heat_demand_surge` (87 rows aligned with warmest Oct–Nov days + starter `DMA-MDP-007`): simultaneous rise in `metered_consumption_kl` and `inflow_kl`, `night_flow_kl_h` stable.
  - `stale|estimated` / `interpolated` telemetry episodes so baseline statistics handle non-`ok` quality flags.
- **Physical Invariant Guarantee:** `night_flow_kl_h < inflow_kl / 24.0` holds on **368 / 368 (100%)** rows.
- **Aligned Supporting Entities:**
  - `work_orders_extended.csv` (15 rows) & `pressure_events_extended.csv` (13 rows): historical closed repairs (`leak_repaired`, `data_artifact`, `no_leak_found`), SLA aging, and `illegal_connection_review` audit-only examples.
  - `citizen_reports_extended.csv` (153 rows) + `citizen_reports_embeddings.npy` (`(153, 384)` L2-normalized `triBne-e5-small` vectors on RTX 4060): bilingual BN/EN/Banglish/mixed reports covering true outage clusters, viral social rumor bursts with missing `duplicate_of`, Banglish mislabelled as `en` (43 rows flagged), drainage disambiguation notes (3 rows), and bare `"Mirpur"` geo-ambiguity review prompts (5 rows), compressed into **94 distinct clusters**.
  - `dma_boundaries_extended.geojson`: preserves the 2 original polygons (`DMA-GUL-014`, `DMA-MDP-007`) and extends service-area polygons cleanly to **all 8 of 8 DMAs**.
  - `ml_training_features.csv` (`368 × 43`): causal rolling 14-day baselines (shifted by 1 day), CUSUM (`nf_cusum_pos`), z-scores, weather, deduplicated report counts, active pressure/WO stress, and critical-site counts.

---

## 5. Assumptions, Guardrails & Honest Limitations

1. **No `ground_truth_tag` Leakage:** Target labels live exclusively in `target_*` columns inside `ml_training_features.csv` and `ground_truth_tag` for offline evaluation; inference, clustering, and fusion logic never read them.
2. **Non-Punitive Policy:** `work_orders.type = illegal_connection_review` is retained solely as a human-review audit category and is never mapped to theft verdicts.
3. **Synthetic Units & Geographic Abstraction:** As specified in `Data_Pack/README.md`, zone codes (e.g., `GUL` on Mohammadpur Beribadh) and kL ranges are synthetic; OSM sites attached within centroid radii model *impact proximity*, not real WASA pipe topology.
4. **NLP Prototype Limits:** Cross-lingual zero-shot intent scoring separates outage vs. low pressure vs. road/drainage phrasing well (`69 / 59 / 25`), but English Banglish phrases containing `"road"` can occasionally align toward street-drainage prototypes; downstream fusion uses continuous similarity scores alongside hydraulic metrics rather than hard NLP class overrides.
5. **UI Integration Note:** [`Sosta WASA by ResooL.html`](../Sosta%20WASA%20by%20ResooL.html) is wired directly to the FastAPI backend (`GET /api/state`, scenario replay `A-E`, live CSV/JSON ingest, resilience toggles, Leaflet + OSM ward map with offline SVG fallback, and SQLite audit history across all 8 DMAs, with Scenario B targeting `DMA-DHN-003`).
