"""Role 4: Impact Ranker (LightGBM + Multi-Criteria + Crew Constraints + Fallback).

Combines learned leak probability (`P_leak_ml` from LightGBM trained strictly
without ground_truth_tag) with critical-site proximity, population exposure, and
available shift crew slots. Includes a deterministic rule-based fallback ranker
when `model_down=True`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from .citizen_nlp import CitizenNLPSignal
from .hydraulic import HydraulicSignal
from .temporal import TemporalSignal

RANKER_FEATURES = [
    "nf_zscore_14d",
    "nf_pct_vs_baseline",
    "nf_cusum_pos",
    "apparent_loss_kl",
    "apparent_loss_zscore_14d",
    "night_to_avg_ratio",
    "is_billing_batch_flag",
    "is_negative_apparent_loss",
    "temperature_2m_max",
    "heat_anomaly_c",
    "pressure_events_24h",
    "pressure_max_severity_24h",
    "open_work_orders_count",
    "max_open_wo_age_days",
    "reports_raw_24h",
    "reports_distinct_clusters_24h",
    "reports_dup_ratio_24h",
    "population_est",
    "pipe_km_est",
    "critical_sites_count",
]

FACTOR_WEIGHTS = {
    "night": 0.30,
    "reports": 0.20,
    "wo": 0.15,
    "critical": 0.20,
    "sla": 0.15,
}


@dataclass
class ImpactSignal:
    dma_id: str
    area: str
    zone_code: str
    lat: float
    lon: float
    population_est: int
    pipe_km_est: float
    critical_factor: int
    critical_site_names: list[str]
    p_leak_ml: float
    ml_risk_score: int
    factor_bars: dict[str, int]
    raw_priority_score: int
    fallback_active: bool
    model_version: str
    status_pill: str
    status_tag: str
    detail_text: str


def evaluate_impact_role(
    dma_master_df: pd.DataFrame,
    critical_sites_df: pd.DataFrame,
    temporal_signals: dict[str, TemporalSignal],
    hydraulic_signals: dict[str, HydraulicSignal],
    nlp_signals: dict[str, CitizenNLPSignal] | None,
    artifact: dict[str, Any] | None = None,
    model_down: bool = False,
) -> dict[str, ImpactSignal]:
    """Compute critical-site impact, LightGBM leak score, and fallback rule rank."""
    site_weights = {"hospital": 38, "clinic": 28, "school": 20, "other": 12}

    results: dict[str, ImpactSignal] = {}
    for _, dma in dma_master_df.iterrows():
        did = str(dma["dma_id"])
        t = temporal_signals[did]
        h = hydraulic_signals[did]
        r = nlp_signals[did] if nlp_signals and did in nlp_signals else None

        sites_sub = critical_sites_df[critical_sites_df["dma_id"] == did] if not critical_sites_df.empty else pd.DataFrame()
        # Separate original starter sites vs extended OSM sites in scoring visibility
        if not sites_sub.empty:
            orig_sub = sites_sub[sites_sub.get("data_origin", "original_datapack") == "original_datapack"] if "data_origin" in sites_sub.columns else sites_sub
            ext_count = len(sites_sub) - len(orig_sub)
            base_crit = sum(site_weights.get(str(tp), 12) for tp in orig_sub["site_type"])
            ext_bonus = min(22, ext_count * 5)
            pop_bonus = min(14.0, float(dma.get("population_est") or 30000) / 5000.0)
            critical_factor = min(95, int(round(max(15.0, base_crit + ext_bonus + pop_bonus))))
            site_names = list(orig_sub["name"].astype(str)) or list(sites_sub["name"].astype(str).head(2))
        else:
            critical_factor = min(25, int(round(10 + float(dma.get("population_est") or 20000) / 6000.0)))
            site_names = []

        reports_factor = r.report_factor if r is not None else 0
        bars = {
            "night": t.night_factor,
            "reports": reports_factor,
            "wo": h.wo_factor,
            "critical": critical_factor,
            "sla": h.sla_factor,
        }

        if model_down:
            p_leak_ml = 0.0
            ml_risk = 0
            raw_score = int(round(0.60 * bars["night"] + 0.40 * bars["critical"]))
            m_ver = "fallback-rules v0.1"
            pill, tag = "warn", "fallback"
            detail = f"Model service unavailable; deterministic fallback (night {bars['night']}, critical {bars['critical']})"
        else:
            raw_rep = r.raw_count if r is not None else 0
            dist_clu = r.distinct_clusters if r is not None else 0
            dup_rat = r.dup_ratio if r is not None else 0.0
            feat_map = {
                "nf_zscore_14d": t.nf_zscore_14d,
                "nf_pct_vs_baseline": t.nf_pct_vs_baseline,
                "nf_cusum_pos": t.nf_cusum_pos,
                "apparent_loss_kl": t.apparent_loss_kl,
                "apparent_loss_zscore_14d": t.apparent_loss_zscore_14d,
                "night_to_avg_ratio": t.features_row.get("night_to_avg_ratio", 0.65),
                "is_billing_batch_flag": float("billing_batch" in t.quality_flags),
                "is_negative_apparent_loss": float(t.apparent_loss_kl < 0),
                "temperature_2m_max": t.features_row.get("temperature_2m_max", 29.0),
                "heat_anomaly_c": t.features_row.get("heat_anomaly_c", 0.0),
                "pressure_events_24h": float(h.pressure_events_recent),
                "pressure_max_severity_24h": float(h.pressure_max_sev_num),
                "open_work_orders_count": float(1 if h.active_wo_id and h.active_wo_status != "closed" else 0),
                "max_open_wo_age_days": h.max_open_age_days,
                "reports_raw_24h": float(raw_rep),
                "reports_distinct_clusters_24h": float(dist_clu),
                "reports_dup_ratio_24h": dup_rat,
                "population_est": float(dma.get("population_est") or 30000),
                "pipe_km_est": float(dma.get("pipe_km_est") or 12.0),
                "critical_sites_count": float(len(sites_sub)),
            }

            if artifact and "lgbm_model" in artifact:
                X = pd.DataFrame([[feat_map[c] for c in RANKER_FEATURES]], columns=RANKER_FEATURES)
                p_leak_ml = float(artifact["lgbm_model"].predict_proba(X)[0, 1])
                m_ver = str(artifact.get("model_version", "impact-ranker-lgbm v1.0"))
            else:
                # Calibrated pre-training heuristic prior before train.py saves lgbm artifact
                logit = (t.nf_zscore_14d * 0.8 + (t.apparent_loss_kl / 40.0) - (3.5 if t.is_billing_artifact else 0.0) - 1.5)
                p_leak_ml = float(1.0 / (1.0 + np.exp(-logit)))
                m_ver = "impact-ranker-prior v0.3"

            ml_risk = int(round(p_leak_ml * 100.0))
            multi_criteria = sum(FACTOR_WEIGHTS[k] * bars[k] for k in FACTOR_WEIGHTS)
            # Blend calibrated LightGBM physical-leak risk with operational impact criteria
            raw_score = int(round(0.70 * multi_criteria + 0.30 * ml_risk))

            pill = "ok"
            tag = "agrees"
            if site_names:
                extra_txt = f" (+{len(sites_sub) - len(site_names)} OSM sites)" if len(sites_sub) > len(site_names) else ""
                detail = f"{'; '.join(site_names[:2])}{extra_txt} · ML leak risk {ml_risk}%"
            else:
                detail = f"Pop {int(dma.get('population_est') or 0):,}; {len(sites_sub)} OSM critical sites · ML risk {ml_risk}%"

        results[did] = ImpactSignal(
            dma_id=did,
            area=str(dma["name"]),
            zone_code=str(dma["zone_code"]),
            lat=float(dma["centroid_lat"]),
            lon=float(dma["centroid_lon"]),
            population_est=int(dma.get("population_est") or 0),
            pipe_km_est=float(dma.get("pipe_km_est") or 0.0),
            critical_factor=critical_factor,
            critical_site_names=site_names,
            p_leak_ml=round(p_leak_ml, 4),
            ml_risk_score=ml_risk,
            factor_bars=bars,
            raw_priority_score=raw_score,
            fallback_active=model_down,
            model_version=m_ver,
            status_pill=pill,
            status_tag=tag,
            detail_text=detail,
        )
    return results
