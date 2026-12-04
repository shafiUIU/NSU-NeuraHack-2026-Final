"""Role 1: Temporal / NRW Anomaly intelligence module.

Combines causal 14-day rolling baselines, positive CUSUM drift tracking,
optional Ridge weather/calendar night-flow expectation, Isolation Forest anomaly
scoring, and physics-based discrimination of billing-batch artifacts vs. heat
demand surges vs. sustained physical leaks (never reading ground_truth_tag).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

TEMPORAL_FEATURES = [
    "nf_zscore_14d",
    "nf_pct_vs_baseline",
    "nf_cusum_pos",
    "apparent_loss_kl",
    "apparent_loss_zscore_14d",
    "night_to_avg_ratio",
    "flow_vs_metered_gap_pct",
]


@dataclass
class TemporalSignal:
    dma_id: str
    reading_ts: str
    metered_kl: float
    night_flow_kl_h: float
    inflow_kl: float
    apparent_loss_kl: float
    nf_baseline_14d: float
    nf_pct_vs_baseline: float
    nf_zscore_14d: float
    nf_cusum_pos: float
    apparent_loss_zscore_14d: float
    iso_anomaly_prob: float
    is_billing_artifact: bool
    is_heat_demand_co_jump: bool
    is_hot_day: bool
    temperature_2m_max: float
    heat_anomaly_c: float
    precipitation_mm: float
    rain_7d_mm: float
    is_rain_day: bool
    weather_context_note: str
    temporal_score: int
    night_factor: int
    quality_flags: str
    detail_text: str
    status_pill: str
    status_tag: str
    evidence: list[str]
    history_days: int
    data_origin: str
    features_row: dict[str, float]


def compute_causal_series_features(
    metrics_df: pd.DataFrame,
    weather_df: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Compute strict causal rolling baselines and CUSUM per DMA without label leakage."""
    df = metrics_df.copy()
    df["_ts_dt"] = pd.to_datetime(df["ts"], utc=True)
    df["date"] = df["ts"].str.slice(0, 10)
    df = df.sort_values(["dma_id", "_ts_dt"]).reset_index(drop=True)

    if weather_df is not None and not weather_df.empty:
        w = weather_df.drop_duplicates(subset=["date"]).copy()
        w["_w_dt"] = pd.to_datetime(w["date"], utc=True)
        w = w.sort_values("_w_dt").reset_index(drop=True)
        if "precipitation_sum" in w.columns:
            p_ser = pd.Series(w["precipitation_sum"].fillna(0.0).to_numpy(dtype=float), index=w["_w_dt"])
            w["rain_7d_mm"] = p_ser.rolling("7D", min_periods=1).sum().round(1).to_numpy()
        else:
            w["precipitation_sum"] = 0.0
            w["rain_7d_mm"] = 0.0
        w_cols = [
            "date",
            "temperature_2m_max",
            "heat_anomaly_c",
            "precipitation_sum",
            "rain_7d_mm",
            "is_hot_day",
            "is_rain_day",
        ]
        avail = [c for c in w_cols if c in w.columns]
        df = df.merge(w[avail], on="date", how="left")
    else:
        df["temperature_2m_max"] = 29.5
        df["heat_anomaly_c"] = 0.0
        df["precipitation_sum"] = 0.0
        df["rain_7d_mm"] = 0.0
        df["is_hot_day"] = False
        df["is_rain_day"] = False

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

        met_prev = g["metered_consumption_kl"].shift(1).fillna(g["metered_consumption_kl"].iloc[0])
        inf_prev = g["inflow_kl"].shift(1).fillna(g["inflow_kl"].iloc[0])
        nf_prev = g["night_flow_kl_h"].shift(1).fillna(g["night_flow_kl_h"].iloc[0])
        g["metered_1d_pct"] = (((g["metered_consumption_kl"] - met_prev) / met_prev.clip(lower=1.0)) * 100.0).round(2)
        g["inflow_1d_pct"] = (((g["inflow_kl"] - inf_prev) / inf_prev.clip(lower=1.0)) * 100.0).round(2)
        g["night_1d_pct"] = (((g["night_flow_kl_h"] - nf_prev) / nf_prev.clip(lower=0.5)) * 100.0).round(2)
        g["flow_vs_metered_gap_pct"] = (
            ((g["inflow_kl"] - g["metered_consumption_kl"]) / g["inflow_kl"].clip(lower=1.0)) * 100.0
        ).round(2)

        cusum_vals: list[float] = []
        s_pos = 0.0
        for _, r in g.iterrows():
            z = float(r["nf_zscore_14d"])
            # Reset slowly toward zero if observation falls cleanly back near baseline
            s_pos = max(0.0, s_pos * 0.85 + z - 0.45) if z > -0.5 else max(0.0, s_pos * 0.4)
            cusum_vals.append(round(s_pos, 3))
        g["nf_cusum_pos"] = cusum_vals
        g["history_days"] = len(g)
        parts.append(g)

    out = pd.concat(parts, ignore_index=True)
    return out.drop(columns=["_ts_dt"])


def evaluate_temporal_role(
    metrics_df: pd.DataFrame,
    weather_df: pd.DataFrame | None = None,
    artifact: dict[str, Any] | None = None,
) -> dict[str, TemporalSignal]:
    """Score latest observation per DMA for night-flow drift, billing artifacts & demand surges."""
    feat_df = compute_causal_series_features(metrics_df, weather_df)
    feat_df["_ts"] = pd.to_datetime(feat_df["ts"], utc=True)
    latest = feat_df.sort_values("_ts").groupby("dma_id", as_index=False).tail(1).drop(columns=["_ts"])

    iso_probs = np.full(len(latest), 0.15, dtype=float)
    if artifact and "iso_forest" in artifact and "scaler" in artifact:
        X = latest[TEMPORAL_FEATURES].fillna(0.0).to_numpy(dtype=float)
        Xs = artifact["scaler"].transform(X)
        raw_dec = artifact["iso_forest"].decision_function(Xs)
        # Convert negative decision score (outlier) smoothly into [0, 1] anomaly probability
        iso_probs = 1.0 / (1.0 + np.exp(6.0 * raw_dec))

    results: dict[str, TemporalSignal] = {}
    for idx, (_, row) in enumerate(latest.iterrows()):
        did = str(row["dma_id"])
        nf = float(row["night_flow_kl_h"])
        nf_base = float(row["nf_baseline_14d"])
        nf_pct = float(row["nf_pct_vs_baseline"])
        nf_z = float(row["nf_zscore_14d"])
        cusum = float(row["nf_cusum_pos"])
        app_loss = float(row["apparent_loss_kl"])
        app_z = float(row["apparent_loss_zscore_14d"])
        metered = float(row["metered_consumption_kl"])
        inflow = float(row["inflow_kl"])
        flags = str(row["data_quality_flags"] or "ok")
        met_1d = float(row["metered_1d_pct"])
        inf_1d = float(row["inflow_1d_pct"])
        nf_1d = float(row["night_1d_pct"])
        is_hot_raw = row.get("is_hot_day", False)
        is_hot = False if pd.isna(is_hot_raw) else bool(is_hot_raw)
        is_rain_raw = row.get("is_rain_day", False)
        is_rain = False if pd.isna(is_rain_raw) else bool(is_rain_raw)
        temp_max = float(row.get("temperature_2m_max")) if pd.notna(row.get("temperature_2m_max")) else 29.0
        heat_anom = float(row.get("heat_anomaly_c")) if pd.notna(row.get("heat_anomaly_c")) else 0.0
        precip_mm = float(row.get("precipitation_sum")) if pd.notna(row.get("precipitation_sum")) else 0.0
        rain_7d = float(row.get("rain_7d_mm")) if pd.notna(row.get("rain_7d_mm")) else precip_mm
        if rain_7d <= 0.2 and not is_rain:
            w_note = f"Dry spell ({precip_mm:.1f} mm today, {rain_7d:.1f} mm past 7d): surface complaints unlikely rain waterlogging"
        elif is_rain or precip_mm >= 1.0:
            w_note = f"Rain active ({precip_mm:.1f} mm today, {rain_7d:.1f} mm past 7d): check stormwater drainage vs pressurized pipe leak"
        else:
            w_note = f"Trace rainfall ({precip_mm:.1f} mm today, {rain_7d:.1f} mm past 7d); max {temp_max:.1f} °C"
        iso_p = float(iso_probs[idx])

        is_billing = ("billing_batch" in flags) or (app_loss < -5.0 and nf_z < 1.2)
        is_co_jump = (met_1d >= 4.5 and inf_1d >= 4.0 and abs(nf_1d) < 3.0)

        if is_billing:
            # High telemetry deviation, but explicitly flagged as non-leak artifact signal
            night_factor = min(82, int(round(35 + abs(app_z) * 4.5)))
            temporal_score = 22
            status_pill, status_tag = "warn", "artifact"
            detail = f"Metered jump (+{met_1d:.0f}%), apparent loss {app_loss:.1f} kL, night flow flat ({nf:.1f} kL/h)"
            ev = [
                f"Water balance (billing check): Metered consumption {metered:.1f} kL vs inflow {inflow:.1f} kL (apparent loss {app_loss:.1f} kL)",
                f"Data quality flag: {flags} (billing-batch signature, not a physical leak)",
                f"Night-time flow baseline: {nf:.1f} kL/h ({nf_pct:+.1f}% vs 14d baseline)",
            ]
        else:
            uplift_term = max(0.0, nf_pct) * 1.45
            cusum_term = min(28.0, cusum * 3.8)
            loss_term = max(0.0, app_z) * 4.2
            iso_term = iso_p * 18.0
            raw_score = min(98.0, max(10.0, 12.0 + uplift_term + cusum_term + loss_term + iso_term))
            night_factor = int(round(raw_score))
            temporal_score = night_factor

            if nf_z >= 2.2 or nf_pct >= 14.0:
                status_pill, status_tag = "ok", "agrees"
                detail = f"Night flow {nf:.1f} kL/h ({nf_pct:+.1f}% vs {nf_base:.1f} kL/h 14d baseline; CUSUM {cusum:.1f})"
                ev = [
                    f"Night-time flow vs baseline: {nf:.1f} kL/h ({nf_pct:+.1f}% vs 14d baseline {nf_base:.1f} kL/h; CUSUM {cusum:.1f})",
                    f"Lost liters per day (apparent loss): {round(app_loss * 1000):,} L/day ({app_loss:.1f} kL/day; inflow {inflow:.1f} vs metered {metered:.1f} kL)",
                ]
            elif nf_z >= 0.9 or nf_pct >= 5.0:
                status_pill, status_tag = "warn", "partial"
                detail = f"Mild uplift ({nf_pct:+.1f}% vs baseline), below strong leak threshold"
                ev = [
                    f"Night-time flow vs baseline: {nf:.1f} kL/h ({nf_pct:+.1f}% vs 14d baseline)",
                    f"Lost liters per day (apparent loss): {round(app_loss * 1000):,} L/day ({app_loss:.1f} kL/day; inflow {inflow:.1f} vs metered {metered:.1f} kL)",
                ]
            else:
                status_pill, status_tag = "ok", "nominal"
                detail = f"Within baseline ({nf:.1f} kL/h, {nf_pct:+.1f}% vs 14d baseline)"
                ev = [
                    f"Night-time flow baseline: {nf:.1f} kL/h ({nf_pct:+.1f}% vs 14d baseline)",
                    f"Lost liters per day (apparent loss): {round(app_loss * 1000):,} L/day ({app_loss:.1f} kL/day; inflow {inflow:.1f} vs metered {metered:.1f} kL)",
                ]

        if is_co_jump:
            ev.append(
                f"Daytime demand surge: Concurrent 1-day jump — metered {met_1d:+.1f}% & inflow {inf_1d:+.1f}% while night step {nf_1d:+.1f}%"
            )

        feat_dict = {k: float(row[k]) for k in TEMPORAL_FEATURES if k in row}
        feat_dict["iso_anomaly_prob"] = round(iso_p, 4)
        feat_dict["is_billing_artifact"] = float(is_billing)
        feat_dict["is_heat_demand_co_jump"] = float(is_co_jump)
        feat_dict["is_hot_day"] = float(is_hot)
        feat_dict["temperature_2m_max"] = temp_max
        feat_dict["heat_anomaly_c"] = heat_anom
        feat_dict["precipitation_sum"] = precip_mm
        feat_dict["rain_7d_mm"] = rain_7d

        results[did] = TemporalSignal(
            dma_id=did,
            reading_ts=str(row["ts"]),
            metered_kl=round(metered, 1),
            night_flow_kl_h=round(nf, 1),
            inflow_kl=round(inflow, 1),
            apparent_loss_kl=round(app_loss, 1),
            nf_baseline_14d=round(nf_base, 2),
            nf_pct_vs_baseline=round(nf_pct, 1),
            nf_zscore_14d=round(nf_z, 2),
            nf_cusum_pos=round(cusum, 2),
            apparent_loss_zscore_14d=round(app_z, 2),
            iso_anomaly_prob=round(iso_p, 3),
            is_billing_artifact=is_billing,
            is_heat_demand_co_jump=is_co_jump,
            is_hot_day=is_hot,
            temperature_2m_max=round(temp_max, 1),
            heat_anomaly_c=round(heat_anom, 2),
            precipitation_mm=round(precip_mm, 1),
            rain_7d_mm=round(rain_7d, 1),
            is_rain_day=is_rain,
            weather_context_note=w_note,
            temporal_score=temporal_score,
            night_factor=night_factor,
            quality_flags=flags,
            detail_text=detail,
            status_pill=status_pill,
            status_tag=status_tag,
            evidence=ev,
            history_days=int(row["history_days"]),
            data_origin=str(row.get("data_origin", "original_datapack")),
            features_row=feat_dict,
        )
    return results
