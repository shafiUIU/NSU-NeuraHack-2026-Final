"""External public data collection & reproducible synthetic extension generators.

Extends NeuraHack 2026 Final `Data_Pack/` baselines strictly non-destructively:
- Preserves all original Data_Pack rows verbatim (`data_origin="original_datapack"`).
- Collects real Dhaka daily weather (Open-Meteo Archive) & real OSM critical
  sites/landmarks (Photon API) around the 8 DMA coordinates.
- Generates weather-conditioned, Bangladesh-calendar-aware multi-week telemetry,
  aligned work orders, pressure events, bilingual citizen reports, and an ML
  training matrix without `ground_truth_tag` feature leakage.
"""

from __future__ import annotations

import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import requests

import ingest_cleaner as ic

OPEN_METEO_ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
PHOTON_API_URL = "https://photon.komoot.io/api/"
HTTP_HEADERS = {"User-Agent": "NeuraHack2026-WaterLossCommand/1.0"}


def fetch_openmeteo_dhaka_weather(
    dma_master_df: pd.DataFrame,
    start_date: str = "2025-10-15",
    end_date: str = "2025-12-03",
) -> pd.DataFrame:
    """Fetch real daily temperature and rainfall for Dhaka DMA centroids via Open-Meteo."""
    # Query the network centroid plus distinct DMA locations cleanly
    lat_mid = round(float(dma_master_df["centroid_lat"].mean()), 4)
    lon_mid = round(float(dma_master_df["centroid_lon"].mean()), 4)
    params = {
        "latitude": lat_mid,
        "longitude": lon_mid,
        "start_date": start_date,
        "end_date": end_date,
        "daily": (
            "temperature_2m_max,temperature_2m_min,temperature_2m_mean,"
            "apparent_temperature_max,precipitation_sum,rain_sum"
        ),
        "timezone": "UTC",
    }
    resp = requests.get(OPEN_METEO_ARCHIVE_URL, params=params, headers=HTTP_HEADERS, timeout=20)
    resp.raise_for_status()
    payload = resp.json()
    daily = pd.DataFrame(payload["daily"]).rename(columns={"time": "date"})
    daily["date_dt"] = pd.to_datetime(daily["date"], utc=True)
    daily["temp_14d_mean_c"] = daily["temperature_2m_max"].rolling(14, min_periods=1).mean().round(2)
    daily["heat_anomaly_c"] = (daily["temperature_2m_max"] - daily["temp_14d_mean_c"]).round(2)
    daily["is_hot_day"] = (daily["temperature_2m_max"] >= 33.0) | (daily["heat_anomaly_c"] >= 1.2)
    daily["is_rain_day"] = daily["rain_sum"].fillna(0.0) >= 0.5
    daily["source"] = "open-meteo-archive"
    daily["ref_lat"] = payload.get("latitude", lat_mid)
    daily["ref_lon"] = payload.get("longitude", lon_mid)
    return daily.drop(columns=["date_dt"])


def fetch_osm_critical_sites(
    dma_master_df: pd.DataFrame,
    orig_sites_df: pd.DataFrame,
    max_per_dma: int = 4,
    max_radius_deg: float = 0.011,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Fetch nearby schools, clinics, and hospitals from OSM Photon inside DMA bounds."""
    dma_coords = dma_master_df.set_index("dma_id")[["centroid_lat", "centroid_lon", "name"]].to_dict("index")
    raw_hits: list[dict[str, Any]] = []
    queries = [("hospital", "amenity:hospital"), ("clinic", "amenity:clinic"), ("school", "amenity:school")]

    for dma_id, info in dma_coords.items():
        clat, clon = float(info["centroid_lat"]), float(info["centroid_lon"])
        bbox = f"{clon - 0.014},{clat - 0.014},{clon + 0.014},{clat + 0.014}"
        for q_word, osm_tag in queries:
            try:
                r = requests.get(
                    PHOTON_API_URL,
                    params={"q": q_word, "lat": clat, "lon": clon, "bbox": bbox, "osm_tag": osm_tag, "limit": 8},
                    headers=HTTP_HEADERS,
                    timeout=12,
                )
                if not r.ok:
                    continue
                for feat in r.json().get("features", []):
                    props = feat.get("properties", {})
                    coords = feat.get("geometry", {}).get("coordinates", [])
                    name = ic.normalize_text(props.get("name"))
                    if not name or len(coords) < 2:
                        continue
                    plon, plat = float(coords[0]), float(coords[1])
                    raw_hits.append(
                        {
                            "osm_id": f"{props.get('osm_type', 'N')}:{props.get('osm_id', '')}",
                            "name": name,
                            "site_type": q_word if q_word in {"hospital", "clinic", "school"} else "other",
                            "lat": round(plat, 5),
                            "lon": round(plon, 5),
                            "locality": props.get("district") or props.get("city") or "",
                            "queried_near_dma": dma_id,
                        }
                    )
            except requests.RequestException:
                continue

    raw_df = pd.DataFrame(raw_hits).drop_duplicates(subset=["osm_id", "name"])
    if raw_df.empty:
        out_orig = orig_sites_df.copy()
        out_orig["data_origin"] = "original_datapack"
        return raw_df, out_orig

    # Assign each OSM POI strictly to its single closest DMA within max_radius_deg
    assigned_rows: list[dict[str, Any]] = []
    existing_names = {ic.normalize_text(n).lower() for n in orig_sites_df["name"]}
    for _, row in raw_df.iterrows():
        best_dma, best_d = None, 1e9
        for dma_id, c in dma_coords.items():
            d = math.hypot(row["lat"] - float(c["centroid_lat"]), row["lon"] - float(c["centroid_lon"]))
            if d < best_d:
                best_dma, best_d = dma_id, d
        if best_dma and best_d <= max_radius_deg and row["name"].lower() not in existing_names:
            assigned_rows.append({**row.to_dict(), "dma_id": best_dma, "dist_deg": round(best_d, 5)})

    assigned_df = pd.DataFrame(assigned_rows).sort_values(["dma_id", "dist_deg"]).reset_index(drop=True)
    # Keep top max_per_dma per DMA prioritizing site-type diversity (hospital/clinic/school)
    selected_parts: list[pd.DataFrame] = []
    for dma_id, grp in assigned_df.groupby("dma_id"):
        one_per_type = grp.groupby("site_type", as_index=False).first()
        rest = grp[~grp["osm_id"].isin(one_per_type["osm_id"])]
        combined = pd.concat([one_per_type, rest], ignore_index=True).drop_duplicates(subset=["name"]).head(max_per_dma)
        selected_parts.append(combined)

    ext_sites = pd.concat(selected_parts, ignore_index=True) if selected_parts else pd.DataFrame()
    orig_out = orig_sites_df.copy()
    orig_out["data_origin"] = "original_datapack"
    if ext_sites.empty:
        return raw_df, orig_out

    ext_formatted = pd.DataFrame(
        {
            "site_id": [f"SITE-OSM-{i+1:03d}" for i in range(len(ext_sites))],
            "name": ext_sites["name"].astype(str),
            "site_type": ext_sites["site_type"].astype(str),
            "dma_id": ext_sites["dma_id"].astype(str),
            "lat": ext_sites["lat"].round(4),
            "lon": ext_sites["lon"].round(4),
            "data_origin": "osm_photon_extension",
        }
    )
    return raw_df, pd.concat([orig_out, ext_formatted], ignore_index=True)


def build_extended_gazetteer_and_boundaries(
    dma_master_df: pd.DataFrame,
    orig_gazetteer_df: pd.DataFrame,
    orig_geojson: dict[str, Any],
    ext_sites_df: pd.DataFrame,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Expand landmark aliases with OSM names and generate boundaries for all 8 DMAs."""
    orig_gz = orig_gazetteer_df.copy()
    orig_gz["data_origin"] = "original_datapack"

    # Supplemental Dhaka sub-landmarks & bilingual aliases tied to the 8 DMAs
    extra_landmarks = [
        ("LM-EXT-001", "Bosila Crossing", "বসিলা|Bosila|Basila|Mohammadpur Beribadh|WASA pump", "DMA-GUL-014", 23.7538, 90.3658),
        ("LM-EXT-002", "Satmasjid Road", "সাতমসজিদ রোড|Satmasjid Road|Dhanmondi 15|ধানমন্ডি ১৫|Jigatola|জিগাতলা", "DMA-DHN-003", 23.7445, 90.3792),
        ("LM-EXT-003", "Mirpur 10 Golchattar", "মিরপুর ১০ গোলচত্বর|Mirpur 10 Roundabout|Benarasi Palli|বেনারসি পল্লী|Senpara", "DMA-MDP-007", 23.8069, 90.3687),
        ("LM-EXT-004", "Sector 7 Park", "সেক্টর ৭ পার্ক|Uttara Sector 7 Park|Azampur|আজমপুর|House Building", "DMA-UTT-011", 23.8732, 90.3998),
        ("LM-EXT-005", "Dholaipar Chowrasta", "ধোলাইপাড়|Dholaipar|Jatrabari Flyover|যাত্রাবাড়ী ফ্লাইওভার|Shonir Akhra", "DMA-JTR-002", 23.7089, 90.4408),
        ("LM-EXT-006", "Ray Shaheb Bazar", "রায়সাহেব বাজার|Ray Shaheb Bazar|Luxmibazar|লক্ষ্মীবাজার|Old Dhaka", "DMA-BRD-005", 23.7224, 90.4126),
        ("LM-EXT-007", "Shapla Chattar", "শাপলা চত্বর|Shapla Chattar|Dilkusha|দিলকুশা|Arambagh", "DMA-MOT-012", 23.7296, 90.4192),
        ("LM-EXT-008", "Pallabi Muslim Bazar", "মুসলিম বাজার|Muslim Bazar|Mirpur 11.5|কালশী|Kalshi", "DMA-MDP-019", 23.8245, 90.3592),
    ]
    extra_rows = [
        {
            "landmark_id": lid,
            "landmark": lm,
            "aliases": aliases,
            "dma_id": did,
            "lat": lat,
            "lon": lon,
            "data_origin": "curated_dhaka_extension",
        }
        for lid, lm, aliases, did, lat, lon in extra_landmarks
    ]
    gz_extended = pd.concat([orig_gz, pd.DataFrame(extra_rows)], ignore_index=True)

    # Expand GeoJSON boundaries from 2/8 DMAs to all 8/8 DMAs keeping original features verbatim
    features = []
    existing_ids: set[str] = set()
    for feat in orig_geojson.get("features", []):
        fcopy = json.loads(json.dumps(feat))
        did = fcopy["properties"]["dma_id"]
        existing_ids.add(did)
        fcopy["properties"]["data_origin"] = "original_datapack"
        features.append(fcopy)

    for _, dma in dma_master_df.iterrows():
        did = dma["dma_id"]
        if did in existing_ids:
            continue
        clat, clon = float(dma["centroid_lat"]), float(dma["centroid_lon"])
        # Derive a proportional synthetic bounding box from estimated pipe length (~2.5-3.8m box deg)
        pipe_km = float(dma.get("pipe_km_est") or 12.0)
        half_deg = round(0.0022 + min(0.0025, pipe_km * 0.00011), 5)
        sites_dma = ext_sites_df[ext_sites_df["dma_id"] == did]
        if not sites_dma.empty:
            min_lon = min(clon - half_deg, float(sites_dma["lon"].min()) - 0.0012)
            max_lon = max(clon + half_deg, float(sites_dma["lon"].max()) + 0.0012)
            min_lat = min(clat - half_deg, float(sites_dma["lat"].min()) - 0.0012)
            max_lat = max(clat + half_deg, float(sites_dma["lat"].max()) + 0.0012)
        else:
            min_lon, max_lon = clon - half_deg, clon + half_deg
            min_lat, max_lat = clat - half_deg, clat + half_deg

        ring = [
            [round(min_lon, 5), round(min_lat, 5)],
            [round(max_lon, 5), round(min_lat, 5)],
            [round(max_lon, 5), round(max_lat, 5)],
            [round(min_lon, 5), round(max_lat, 5)],
            [round(min_lon, 5), round(min_lat, 5)],
        ]
        features.append(
            {
                "type": "Feature",
                "properties": {
                    "dma_id": did,
                    "name": dma["name"],
                    "zone_code": dma["zone_code"],
                    "data_origin": "generated_service_polygon",
                },
                "geometry": {"type": "Polygon", "coordinates": [ring]},
            }
        )

    out_geojson = {"type": "FeatureCollection", "features": features}
    return gz_extended, out_geojson


# Baseline profiles anchored to first observed Data_Pack row per DMA
DMA_BASELINE_ANCHORS: dict[str, dict[str, Any]] = {
    "DMA-GUL-014": {"start_orig": "2025-11-28", "metered": 698.0, "night": 18.0, "loss": 33.0, "commercial": False},
    "DMA-DHN-003": {"start_orig": "2025-11-28", "metered": 379.5, "night": 12.2, "loss": 10.0, "commercial": False},
    "DMA-MDP-007": {"start_orig": "2025-11-28", "metered": 508.0, "night": 14.9, "loss": 10.5, "commercial": False},
    "DMA-JTR-002": {"start_orig": "2025-12-01", "metered": 444.0, "night": 14.0, "loss": 15.0, "commercial": False},
    "DMA-UTT-011": {"start_orig": "2025-12-01", "metered": 397.0, "night": 11.1, "loss": 7.5, "commercial": False},
    "DMA-BRD-005": {"start_orig": "2025-12-01", "metered": 376.0, "night": 8.4, "loss": 21.5, "commercial": False},
    "DMA-MOT-012": {"start_orig": "2025-12-01", "metered": 238.0, "night": 7.0, "loss": 11.5, "commercial": True},
    "DMA-MDP-019": {"start_orig": "2025-12-01", "metered": 588.0, "night": 16.0, "loss": 10.5, "commercial": False},
}


def _episode_effect(dma_id: str, date_str: str) -> tuple[str, float, float, float, str]:
    """Return deterministic historical event modifiers (flag, metered_mult, night_mult, loss_add, gt_tag)."""
    # Isolated Oct-Nov episodes that resolve cleanly before 2025-11-25 baseline handoff
    episodes: list[tuple[str, str, str, str, float, float, float, str]] = [
        # Historical physical leaks (multi-day progressive ramp before repair)
        ("DMA-JTR-002", "2025-10-26", "2025-10-31", "ok", 1.01, 1.24, 52.0, "physical_leak_onset"),
        ("DMA-BRD-005", "2025-11-05", "2025-11-09", "ok", 1.01, 1.32, 48.0, "physical_leak_onset"),
        ("DMA-MDP-019", "2025-11-12", "2025-11-16", "ok", 1.02, 1.26, 65.0, "physical_leak_onset"),
        ("DMA-DHN-003", "2025-11-02", "2025-11-05", "ok", 1.00, 1.18, 28.0, "physical_leak_onset"),
        ("DMA-GUL-014", "2025-10-20", "2025-10-24", "ok", 1.01, 1.20, 44.0, "physical_leak_onset"),
        # Historical billing_batch artifacts (negative apparent loss signature)
        ("DMA-UTT-011", "2025-10-30", "2025-10-30", "billing_batch", 1.34, 1.00, 0.0, "billing_batch_artifact"),
        ("DMA-MOT-012", "2025-11-10", "2025-11-10", "billing_batch", 1.40, 1.01, 0.0, "billing_batch_artifact"),
        ("DMA-JTR-002", "2025-11-15", "2025-11-15", "billing_batch", 1.32, 0.99, 0.0, "billing_batch_artifact"),
        ("DMA-MDP-007", "2025-10-29", "2025-10-29", "billing_batch", 1.30, 1.00, 0.0, "billing_batch_artifact"),
        # Historical stale/estimated telemetry days
        ("DMA-MDP-019", "2025-11-22", "2025-11-22", "stale|estimated", 1.00, 1.00, 0.0, ""),
        ("DMA-UTT-011", "2025-11-19", "2025-11-19", "interpolated", 1.00, 1.00, 0.0, ""),
    ]
    for d_id, s_d, e_d, flag, m_mult, n_mult, l_add, gt in episodes:
        if d_id == dma_id and s_d <= date_str <= e_d:
            # Progressive ramp inside leak windows
            cur = datetime.fromisoformat(date_str)
            start = datetime.fromisoformat(s_d)
            span = max(1, (datetime.fromisoformat(e_d) - start).days)
            frac = 0.45 + 0.55 * ((cur - start).days / span) if gt == "physical_leak_onset" else 1.0
            eff_n = 1.0 + (n_mult - 1.0) * frac
            eff_l = l_add * frac
            return flag, m_mult, eff_n, eff_l, gt
    return "ok", 1.0, 1.0, 0.0, ""


def generate_extended_dma_metrics(
    orig_metrics_df: pd.DataFrame,
    weather_df: pd.DataFrame,
    start_date: str = "2025-10-17",
    seed: int = 2026,
) -> pd.DataFrame:
    """Backfill 46-day weather-conditioned DMA history while keeping starter rows unchanged."""
    rng = np.random.default_rng(seed)
    w_lookup = weather_df.set_index("date").to_dict("index")
    mean_tmax = float(weather_df["temperature_2m_max"].mean())

    orig_out = orig_metrics_df.copy()
    orig_out["data_origin"] = "original_datapack"
    orig_keys = set(zip(orig_out["dma_id"], orig_out["ts"]))

    gen_rows: list[dict[str, Any]] = []
    start_dt = datetime.fromisoformat(start_date).replace(tzinfo=timezone.utc)
    end_dt = datetime(2025, 12, 1, tzinfo=timezone.utc)

    for dma_id, cfg in DMA_BASELINE_ANCHORS.items():
        cur_dt = start_dt
        while cur_dt <= end_dt:
            ts_str = ic.to_utc_iso(cur_dt)
            date_str = cur_dt.strftime("%Y-%m-%d")
            if (dma_id, ts_str) in orig_keys or date_str >= cfg["start_orig"]:
                cur_dt += timedelta(days=1)
                continue

            # Bangladesh weekend = Friday (weekday 4) & Saturday (weekday 5)
            is_bd_weekend = cur_dt.weekday() in {4, 5}
            wk_factor = (0.89 if cfg["commercial"] else 1.03) if is_bd_weekend else 1.00

            w = w_lookup.get(date_str, {})
            tmax = float(w.get("temperature_2m_max", mean_tmax))
            rain = float(w.get("rain_sum", 0.0) or 0.0)
            temp_diff = tmax - mean_tmax
            # Demand rises in hotter weather and dips mildly on heavy rain days
            weather_mult = 1.0 + max(-0.04, min(0.11, 0.014 * temp_diff - (0.015 if rain > 1.0 else 0.0)))

            flag, ep_m_mult, ep_n_mult, ep_l_add, ep_gt = _episode_effect(dma_id, date_str)
            if not ep_gt and bool(w.get("is_hot_day", False)) and tmax >= 33.4 and date_str < "2025-11-25":
                ep_gt = "heat_demand_surge"
                ep_m_mult = 1.045

            metered_noise = rng.normal(1.0, 0.012)
            night_noise = rng.normal(1.0, 0.015)
            loss_noise = rng.normal(0.0, 1.2)

            metered = cfg["metered"] * wk_factor * weather_mult * ep_m_mult * metered_noise
            night = cfg["night"] * ep_n_mult * night_noise
            # Keep baseline inflow tied to true hydraulic consumption (uninflated by billing_batch)
            true_demand = cfg["metered"] * wk_factor * weather_mult * metered_noise * (ep_m_mult if flag != "billing_batch" else 1.0)
            inflow = true_demand + cfg["loss"] + ep_l_add + loss_noise
            # Guarantee physical invariant night_flow_kl_h < inflow_kl / 24
            inflow = max(inflow, night * 24.4)

            gen_rows.append(
                {
                    "dma_id": dma_id,
                    "ts": ts_str,
                    "metered_consumption_kl": round(max(10.0, float(metered)), 1),
                    "night_flow_kl_h": round(max(1.0, float(night)), 1),
                    "inflow_kl": round(max(20.0, float(inflow)), 1),
                    "data_quality_flags": flag,
                    "ground_truth_tag": ep_gt or None,
                    "data_origin": "generated_baseline_v1",
                }
            )
            cur_dt += timedelta(days=1)

    combined = pd.concat([pd.DataFrame(gen_rows), orig_out], ignore_index=True)
    combined["_ts"] = pd.to_datetime(combined["ts"], utc=True)
    combined = combined.sort_values(["dma_id", "_ts"]).drop(columns=["_ts"]).reset_index(drop=True)
    return combined


def generate_extended_work_orders_and_pressure(
    orig_wo_df: pd.DataFrame,
    orig_pe_df: pd.DataFrame,
    seed: int = 2026,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Generate aligned historical Oct-Nov work orders and pressure events preserving originals."""
    rng = np.random.default_rng(seed)
    wo_orig = orig_wo_df.copy()
    wo_orig["data_origin"] = "original_datapack"

    pe_orig = orig_pe_df.copy()
    pe_orig["data_origin"] = "original_datapack"

    hist_wo_specs = [
        ("WO-8001", "DMA-GUL-014", "2025-10-21T07:30:00Z", "suspected_leak", "closed", "high", 12, "crew_lead_night", "2025-10-24T22:15:00Z", "leak_repaired", "Service ferrule clamp repaired."),
        ("WO-8002", "DMA-JTR-002", "2025-10-27T09:00:00Z", "suspected_leak", "closed", "high", 18, "crew_lead_day", "2025-10-31T16:40:00Z", "leak_repaired", "Sub-main joint tightened after acoustic fix."),
        ("WO-8003", "DMA-UTT-011", "2025-10-30T11:00:00Z", "meter_audit", "closed", "medium", 60, "meter_audit_team", "2025-10-31T13:20:00Z", "data_artifact", "Confirmed bulk billing batch rollup; no leak."),
        ("WO-8004", "DMA-DHN-003", "2025-11-03T10:15:00Z", "pressure_survey", "closed", "medium", 40, "crew_lead_day", "2025-11-05T15:00:00Z", "leak_repaired", "Minor valve gland seepage repaired."),
        ("WO-8005", "DMA-BRD-005", "2025-11-06T08:00:00Z", "suspected_leak", "closed", "high", 24, "crew_lead_night", "2025-11-09T23:10:00Z", "leak_repaired", "Night acoustic check localized joint leak."),
        ("WO-8006", "DMA-MOT-012", "2025-11-10T12:00:00Z", "meter_audit", "closed", "low", 96, "meter_audit_team", "2025-11-11T10:30:00Z", "data_artifact", "Commercial billing reconciliation batch."),
        ("WO-8007", "DMA-MDP-019", "2025-11-13T07:00:00Z", "suspected_leak", "closed", "high", 20, "zone_engineer_mirpur", "2025-11-16T17:45:00Z", "leak_repaired", "Branch tee replacement completed."),
        ("WO-8008", "DMA-JTR-002", "2025-11-15T14:00:00Z", "meter_audit", "closed", "low", 84, "meter_audit_team", "2025-11-16T11:00:00Z", "data_artifact", "Monthly meter batch artifact verified."),
        ("WO-8009", "DMA-UTT-011", "2025-11-20T09:30:00Z", "illegal_connection_review", "closed", "low", 110, None, "2025-11-23T14:00:00Z", "no_leak_found", "Review category only; field check found metered construction tank."),
        ("WO-8010", "DMA-BRD-005", "2025-11-26T06:00:00Z", "pressure_survey", "in_progress", "medium", 54, "crew_lead_day", None, None, "Routine boundary pressure logger verification."),
        ("WO-8011", "DMA-MDP-019", "2025-11-28T10:00:00Z", "illegal_connection_review", "open", "low", 92, None, None, None, "Review category only; awaiting boundary meter audit."),
    ]
    wo_hist_df = pd.DataFrame(
        hist_wo_specs,
        columns=[
            "wo_id", "dma_id", "opened_at", "type", "status", "priority_hint",
            "sla_hours_remaining", "assignee_role", "closed_at", "resolution_code", "notes",
        ],
    )
    wo_hist_df["data_origin"] = "generated_wo_history_v1"

    hist_pe_specs = [
        ("PE-4101", "DMA-GUL-014", "2025-10-22T15:00:00Z", "2025-10-22T20:00:00Z", "medium", 138, "SNS-GUL-14A", "live"),
        ("PE-4102", "DMA-JTR-002", "2025-10-28T16:30:00Z", "2025-10-28T23:00:00Z", "high", 122, "SNS-JTR-02A", "live"),
        ("PE-4103", "DMA-MDP-007", "2025-10-29T13:00:00Z", "2025-10-29T15:00:00Z", "low", 159, "SNS-MDP-07B", "live"),
        ("PE-4104", "DMA-DHN-003", "2025-11-04T14:00:00Z", "2025-11-04T18:00:00Z", "medium", 141, "SNS-DHN-03", "live"),
        ("PE-4105", "DMA-BRD-005", "2025-11-07T17:00:00Z", "2025-11-08T01:00:00Z", "high", 119, "SNS-BRD-05A", "live"),
        ("PE-4106", "DMA-MDP-019", "2025-11-14T16:00:00Z", "2025-11-14T22:30:00Z", "high", 126, "SNS-MDP-19A", "live"),
        ("PE-4107", "DMA-UTT-011", "2025-11-19T12:00:00Z", "2025-11-19T14:00:00Z", "low", 162, "SNS-UTT-11A", "stale"),
        ("PE-4108", "DMA-MDP-019", "2025-11-22T15:00:00Z", "2025-11-22T19:00:00Z", "medium", 145, "SNS-MDP-19A", "offline"),
        ("PE-4109", "DMA-MOT-012", "2025-11-25T10:00:00Z", "2025-11-25T12:30:00Z", "low", 158, "SNS-MOT-12A", "live"),
        ("PE-4110", "DMA-GUL-014", "2025-11-29T16:00:00Z", "2025-11-29T21:00:00Z", "medium", 144, "SNS-GUL-14A", "live"),
    ]
    pe_hist_df = pd.DataFrame(
        hist_pe_specs,
        columns=["event_id", "dma_id", "ts_start", "ts_end", "severity", "pressure_kpa", "sensor_id", "feed_status"],
    )
    pe_hist_df["data_origin"] = "generated_pe_history_v1"

    wo_all = pd.concat([wo_hist_df, wo_orig], ignore_index=True)
    pe_all = pd.concat([pe_hist_df, pe_orig], ignore_index=True)
    return wo_all, pe_all


def generate_extended_citizen_reports(
    orig_reports_df: pd.DataFrame,
    dma_master_df: pd.DataFrame,
    gazetteer_df: pd.DataFrame,
    metrics_df: pd.DataFrame,
    seed: int = 2026,
) -> pd.DataFrame:
    """Generate realistic multilingual (bn/en/Banglish/mixed) report corpus aligned with events."""
    rng = np.random.default_rng(seed)
    orig_out = orig_reports_df.copy()
    orig_out["data_origin"] = "original_datapack"

    # Per-DMA realistic Bangla / English / Banglish landmarks
    dma_lm = {
        "DMA-GUL-014": ("Beribadh", "বেড়িবাঁধ", "Beribadh"),
        "DMA-DHN-003": ("Dhanmondi 27", "ধানমন্ডি ২৭", "Dhanmondi 27"),
        "DMA-MDP-007": ("Mirpur-10", "মিরপুর-১০", "Mirpur 10"),
        "DMA-UTT-011": ("Uttara Sector 7", "উত্তরা সেক্টর ৭", "Uttara Sector 7"),
        "DMA-JTR-002": ("Jatrabari", "যাত্রাবাড়ী", "Jatrabari"),
        "DMA-BRD-005": ("Johnson Road", "জনসন রোড", "Johnson Road"),
        "DMA-MOT-012": ("Motijheel", "মতিঝিল", "Motijheel"),
        "DMA-MDP-019": ("Mirpur-12", "মিরপুর-১২", "Pallabi Mirpur 12"),
    }
    dma_coords = dma_master_df.set_index("dma_id")[["centroid_lat", "centroid_lon"]].to_dict("index")

    templates = {
        "leak_outage": [
            ("{lm_bn} এলাকায় সকাল থেকে পানির চাপ খুব কম", "bn"),
            ("{lm_bn} লাইনে পানি একদম আসছে না", "bn"),
            ("No water since morning near {lm_en} WASA line", "en"),
            ("Very low pressure around {lm_en} block", "en"),
            ("{lm_bl} e pani ekdom asche na bhai", "en"),  # intentional Banglish labeled en
            ("{lm_bl} road e sokal theke matro trickle", "en"),
            ("{lm_bn} এ রাত থেকে pipe দিয়ে পানি কম পড়ছে", "mixed"),
        ],
        "rumor_burst": [
            ("{lm_bn}-এ একেবারেই পানি নেই, সবাই শেয়ার করুন", "bn"),
            ("{lm_en} WASA main line completely dry!", "en"),
            ("{lm_bl} e kono pani nai puro area te!", "en"),
            ("{lm_bn} এলাকায় চাপ একদম নেই বললেই চলে", "bn"),
        ],
        "drainage_confuser": [
            ("{lm_bn} রাস্তায় জলাবদ্ধতা না, বাসার কলে পানি নেই", "bn"),
            ("Not waterlogging at {lm_en}, tap pressure dropped", "en"),
        ],
        "normal_chatter": [
            ("{lm_bn} এ সন্ধ্যায় কিছুটা কম চাপ ছিল, এখন ঠিক আছে", "bn"),
            ("Mild pressure dip near {lm_en} during peak hour", "en"),
            ("{lm_bl} e halka pressure kom chilo bikal bela", "mixed"),
        ],
    }

    rows: list[dict[str, Any]] = []
    channels = ["app", "social", "call_center", "ward_booth"]
    counter = 1

    # Add event-coupled complaint clusters + baseline background scatter across Oct 18 - Nov 30
    leak_days = metrics_df[metrics_df["ground_truth_tag"] == "physical_leak_onset"]
    for _, mrow in leak_days.iterrows():
        if mrow["ts"] >= "2025-11-28T00:00:00Z":
            continue
        did = mrow["dma_id"]
        lm_canon, lm_bn, lm_bl = dma_lm[did]
        base_dt = pd.to_datetime(mrow["ts"], utc=True) + timedelta(hours=int(rng.integers(10, 19)))
        n_rep = int(rng.integers(3, 6))
        root_id = None
        for idx in range(n_rep):
            tmpl, lang = templates["leak_outage"][int(rng.integers(0, len(templates["leak_outage"])))]
            text = tmpl.format(lm_bn=lm_bn, lm_en=lm_canon, lm_bl=lm_bl)
            rid = f"RPT-E-{counter:04d}"
            counter += 1
            if root_id is None:
                root_id = rid
            dup_col = root_id if (idx > 0 and rng.random() < 0.35) else None
            hide_hint = rng.random() < 0.25
            hide_gps = rng.random() < 0.25
            clat, clon = dma_coords[did]["centroid_lat"], dma_coords[did]["centroid_lon"]
            rows.append(
                {
                    "report_id": rid,
                    "ts": ic.to_utc_iso(base_dt + timedelta(minutes=int(idx * rng.integers(4, 15)))),
                    "channel": channels[int(rng.integers(0, len(channels)))],
                    "text": text,
                    "language": lang,
                    "landmark": lm_canon if rng.random() < 0.85 else None,
                    "dma_id_hint": None if hide_hint else did,
                    "lat": None if hide_gps else round(float(clat + rng.normal(0, 0.0012)), 4),
                    "lon": None if hide_gps else round(float(clon + rng.normal(0, 0.0012)), 4),
                    "duplicate_of": dup_col,
                    "data_origin": "generated_reports_v1",
                }
            )

    # Add historical viral social rumor floods (flat SCADA -> teaches conflict sensitivity)
    rumor_events = [
        ("DMA-UTT-011", "2025-11-08T16:30:00Z", 9),
        ("DMA-MOT-012", "2025-11-18T17:10:00Z", 8),
        ("DMA-DHN-003", "2025-11-23T18:00:00Z", 10),
    ]
    for did, ts0, count in rumor_events:
        lm_canon, lm_bn, lm_bl = dma_lm[did]
        t0 = pd.to_datetime(ts0, utc=True)
        root_id = None
        for idx in range(count):
            pool = templates["drainage_confuser"] if idx == 4 else templates["rumor_burst"]
            tmpl, lang = pool[int(rng.integers(0, len(pool)))]
            rid = f"RPT-E-{counter:04d}"
            counter += 1
            if root_id is None:
                root_id = rid
            clat, clon = dma_coords[did]["centroid_lat"], dma_coords[did]["centroid_lon"]
            rows.append(
                {
                    "report_id": rid,
                    "ts": ic.to_utc_iso(t0 + timedelta(minutes=idx * 3)),
                    "channel": "social" if idx % 4 != 3 else "app",
                    "text": tmpl.format(lm_bn=lm_bn, lm_en=lm_canon, lm_bl=lm_bl),
                    "language": lang,
                    "landmark": lm_canon,
                    "dma_id_hint": None if idx % 3 == 2 else did,
                    "lat": None if idx >= 3 else round(float(clat + rng.normal(0, 0.0005)), 4),
                    "lon": None if idx >= 3 else round(float(clon + rng.normal(0, 0.0005)), 4),
                    "duplicate_of": root_id if idx in {1, 2, 7} else None,
                    "data_origin": "generated_reports_v1",
                }
            )

    # Add background routine reports & intentionally ambiguous bare "Mirpur" cases
    for day_offset in range(0, 42, 2):
        did = list(dma_lm.keys())[day_offset % len(dma_lm)]
        lm_canon, lm_bn, lm_bl = dma_lm[did]
        t0 = datetime(2025, 10, 18, 12, 0, tzinfo=timezone.utc) + timedelta(days=day_offset, minutes=int(rng.integers(0, 180)))
        tmpl, lang = templates["normal_chatter"][day_offset % len(templates["normal_chatter"])]
        rid = f"RPT-E-{counter:04d}"
        counter += 1
        make_ambig = (day_offset % 10 == 0)
        text = "Mirpur e pani kom ekhon" if make_ambig else tmpl.format(lm_bn=lm_bn, lm_en=lm_canon, lm_bl=lm_bl)
        clat, clon = dma_coords[did]["centroid_lat"], dma_coords[did]["centroid_lon"]
        rows.append(
            {
                "report_id": rid,
                "ts": ic.to_utc_iso(t0),
                "channel": channels[day_offset % len(channels)],
                "text": text,
                "language": "en" if make_ambig else lang,
                "landmark": "Mirpur" if make_ambig else lm_canon,
                "dma_id_hint": None if make_ambig else did,
                "lat": None if make_ambig else round(float(clat + rng.normal(0, 0.0015)), 4),
                "lon": None if make_ambig else round(float(clon + rng.normal(0, 0.0015)), 4),
                "duplicate_of": None,
                "data_origin": "generated_reports_v1",
            }
        )

    all_reports = pd.concat([pd.DataFrame(rows), orig_out], ignore_index=True)
    all_reports["_ts"] = pd.to_datetime(all_reports["ts"], utc=True)
    return all_reports.sort_values("_ts").drop(columns=["_ts"]).reset_index(drop=True)


def build_ml_training_matrix(
    metrics_enriched_df: pd.DataFrame,
    weather_df: pd.DataFrame,
    reports_enriched_df: pd.DataFrame,
    work_orders_df: pd.DataFrame,
    pressure_events_df: pd.DataFrame,
    critical_sites_df: pd.DataFrame,
    dma_master_df: pd.DataFrame,
) -> pd.DataFrame:
    """Build daily per-DMA ML training matrix strictly without ground_truth_tag leakage in features."""
    df = metrics_enriched_df.drop(columns=["data_quality_flags_list", "is_schema_valid"], errors="ignore").copy()
    df["date"] = df["ts"].str.slice(0, 10)
    df["_ts_dt"] = pd.to_datetime(df["ts"], utc=True)

    # Strictly causal rolling baseline features per DMA (shifted by 1 day so today isn't inside baseline)
    df = df.sort_values(["dma_id", "_ts_dt"]).reset_index(drop=True)
    parts: list[pd.DataFrame] = []
    for _, grp in df.groupby("dma_id", sort=False):
        g = grp.copy()
        nf_shift = g["night_flow_kl_h"].shift(1)
        nf_mean = nf_shift.rolling(14, min_periods=2).mean().fillna(g["night_flow_kl_h"].iloc[0])
        nf_std = nf_shift.rolling(14, min_periods=2).std().fillna(0.5).clip(lower=0.35)
        g["nf_baseline_14d"] = nf_mean.round(3)
        g["nf_zscore_14d"] = ((g["night_flow_kl_h"] - nf_mean) / nf_std).round(3)
        g["nf_pct_vs_baseline"] = (((g["night_flow_kl_h"] - nf_mean) / nf_mean.clip(lower=1.0)) * 100.0).round(2)

        al_shift = g["apparent_loss_kl"].shift(1)
        al_mean = al_shift.rolling(14, min_periods=2).mean().fillna(g["apparent_loss_kl"].iloc[0])
        al_std = al_shift.rolling(14, min_periods=2).std().fillna(2.5).clip(lower=2.0)
        g["apparent_loss_baseline_14d"] = al_mean.round(3)
        g["apparent_loss_zscore_14d"] = ((g["apparent_loss_kl"] - al_mean) / al_std).round(3)

        # Positive-part rolling CUSUM on night-flow standardized residuals
        cusum_vals = []
        s_pos = 0.0
        for z in g["nf_zscore_14d"].fillna(0.0):
            s_pos = max(0.0, s_pos + float(z) - 0.5)
            cusum_vals.append(round(s_pos, 3))
        g["nf_cusum_pos"] = cusum_vals
        parts.append(g)

    feat = pd.concat(parts, ignore_index=True)

    # Join Open-Meteo weather by date
    w_cols = ["date", "temperature_2m_max", "heat_anomaly_c", "precipitation_sum", "is_hot_day", "is_rain_day"]
    feat = feat.merge(weather_df[w_cols], on="date", how="left")

    # Join static DMA impact context
    crit_counts = critical_sites_df.groupby("dma_id").size().rename("critical_sites_count").reset_index()
    feat = feat.merge(
        dma_master_df[["dma_id", "population_est", "pipe_km_est"]], on="dma_id", how="left"
    ).merge(crit_counts, on="dma_id", how="left")
    feat["critical_sites_count"] = feat["critical_sites_count"].fillna(0).astype(int)

    # Join daily citizen report signals (raw count + deduped distinct clusters)
    rep = reports_enriched_df.copy()
    rep["date"] = rep["ts"].str.slice(0, 10)
    rep_valid = rep.dropna(subset=["resolved_dma_id"])
    rep_agg = (
        rep_valid.groupby(["resolved_dma_id", "date"])
        .agg(
            reports_raw_24h=("report_id", "count"),
            reports_distinct_clusters_24h=("dedup_cluster_id", "nunique"),
            reports_dup_ratio_24h=("is_duplicate_inferred", "mean"),
            reports_ambiguous_geo=("needs_geo_review", "sum"),
        )
        .reset_index()
        .rename(columns={"resolved_dma_id": "dma_id"})
    )
    feat = feat.merge(rep_agg, on=["dma_id", "date"], how="left")
    for col in ("reports_raw_24h", "reports_distinct_clusters_24h", "reports_ambiguous_geo"):
        feat[col] = feat[col].fillna(0).astype(int)
    feat["reports_dup_ratio_24h"] = feat["reports_dup_ratio_24h"].fillna(0.0).round(3)

    # Join active pressure events & work orders active on each day
    pe = pressure_events_df.copy()
    pe["_start"] = pd.to_datetime(pe["ts_start"], utc=True)
    pe["_end"] = pd.to_datetime(pe["ts_end"], utc=True).fillna(pd.Timestamp("2099-01-01T00:00:00Z"))
    sev_map = {"low": 1, "medium": 2, "high": 3}
    pe["_sev_num"] = pe["severity"].map(sev_map).fillna(1)

    wo = work_orders_df.copy()
    wo["_open"] = pd.to_datetime(wo["opened_at"], utc=True)
    wo["_close"] = pd.to_datetime(wo["closed_at"], utc=True).fillna(pd.Timestamp("2099-01-01T00:00:00Z"))

    pe_counts, pe_max_sev, wo_open_cnt, wo_max_age = [], [], [], []
    for _, r in feat.iterrows():
        did = r["dma_id"]
        day_end = r["_ts_dt"] + timedelta(hours=23, minutes=59)
        day_start = r["_ts_dt"]
        pe_sub = pe[(pe["dma_id"] == did) & (pe["_start"] <= day_end) & (pe["_end"] >= day_start)]
        pe_counts.append(int(len(pe_sub)))
        pe_max_sev.append(int(pe_sub["_sev_num"].max()) if len(pe_sub) else 0)

        wo_sub = wo[(wo["dma_id"] == did) & (wo["_open"] <= day_end) & (wo["_close"] > day_start)]
        wo_open_cnt.append(int(len(wo_sub)))
        if len(wo_sub):
            ages = (day_end - wo_sub["_open"]).dt.total_seconds() / 86400.0
            wo_max_age.append(round(float(ages.max()), 2))
        else:
            wo_max_age.append(0.0)

    feat["pressure_events_24h"] = pe_counts
    feat["pressure_max_severity_24h"] = pe_max_sev
    feat["open_work_orders_count"] = wo_open_cnt
    feat["max_open_wo_age_days"] = wo_max_age

    # Clearly isolated offline evaluation targets (NEVER pass target_* columns to inference)
    gt = feat["ground_truth_tag"].fillna("")
    feat["target_ground_truth_tag"] = gt.replace("", "normal")
    feat["target_is_physical_leak"] = (gt == "physical_leak_onset").astype(int)
    feat["target_is_billing_artifact"] = (gt == "billing_batch_artifact").astype(int)
    feat["target_is_heat_surge"] = (gt == "heat_demand_surge").astype(int)

    return feat.drop(columns=["_ts_dt", "ground_truth_tag"])
