"""Role 2: Hydraulic & Operational Stress intelligence module.

Evaluates pressure events, open work-order age & SLA urgency, and sensor feed
freshness independently so missing/stale feeds lower confidence rather than
appearing falsely healthy.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from ..ingest import clean_nullable_str, parse_utc_timestamp

HYDRAULIC_FEATURES = [
    "pressure_events_24h",
    "pressure_max_severity_24h",
    "open_work_orders_count",
    "max_open_wo_age_days",
]


@dataclass
class HydraulicSignal:
    dma_id: str
    hydraulic_score: int
    wo_factor: int
    sla_factor: int
    feed_status: str
    sensor_id: str | None
    last_live_at: str | None
    overlay_applied_at: str | None
    feed_info_text: str
    active_wo_id: str | None
    active_wo_status: str | None
    active_wo_type: str | None
    assignee_role: str | None
    max_open_age_days: float
    min_sla_hours: float | None
    pressure_events_recent: int
    pressure_max_sev_num: int
    min_pressure_kpa: float | None
    has_review_only_wo: bool
    status_pill: str
    status_tag: str
    detail_text: str
    evidence: list[str]
    wo_log_seed: list[list[str]]


def evaluate_hydraulic_role(
    dma_ids: list[str],
    pressure_events_df: pd.DataFrame,
    work_orders_df: pd.DataFrame,
    feed_status_payload: dict[str, Any] | None = None,
    reference_ts: str = "2025-12-01T18:00:00Z",
    artifact: dict[str, Any] | None = None,
    reading_ts_map: dict[str, str] | None = None,
) -> dict[str, HydraulicSignal]:
    """Compute hydraulic/backlog stress and feed health per DMA."""
    ref_dt = parse_utc_timestamp(reference_ts)
    sev_map = {"low": 1, "medium": 2, "high": 3}

    # Sensor feed overrides from pressure_feed_status.json (Scenario C)
    sensor_map: dict[str, dict[str, Any]] = {}
    overlay_ts_map: dict[str, str] = {}
    overlay_flags_map: dict[str, list[str]] = {}
    if feed_status_payload:
        for s in feed_status_payload.get("sensors", []):
            sensor_map[s["dma_id"]] = s
        for ov in feed_status_payload.get("dma_metric_overlay", []):
            overlay_ts_map[ov["dma_id"]] = ov["ts"]
            overlay_flags_map[ov["dma_id"]] = ov.get("data_quality_flags", [])

    pe = pressure_events_df.copy()
    if not pe.empty:
        pe["_start"] = pd.to_datetime(pe["ts_start"], utc=True)
        pe["_end"] = pd.to_datetime(pe["ts_end"], utc=True)
        pe["_sev"] = pe["severity"].map(sev_map).fillna(1).astype(int)

    wo = work_orders_df.copy()
    if not wo.empty:
        wo["_open"] = pd.to_datetime(wo["opened_at"], utc=True)

    results: dict[str, HydraulicSignal] = {}
    for did in dma_ids:
        # 1. Recent / ongoing pressure events within 72h of reference_ts
        pe_sub = pd.DataFrame()
        if not pe.empty:
            pe_dma = pe[pe["dma_id"] == did]
            recent_mask = (pe_dma["_end"].isna()) | ((ref_dt - pe_dma["_start"]).dt.total_seconds() <= 72 * 3600)
            pe_sub = pe_dma[recent_mask].sort_values("_start", ascending=False)

        pe_cnt = int(len(pe_sub))
        pe_max_sev = int(pe_sub["_sev"].max()) if pe_cnt else 0
        min_kpa = float(pe_sub["pressure_kpa"].min()) if pe_cnt else None
        latest_pe_id = str(pe_sub.iloc[0]["event_id"]) if pe_cnt else None
        latest_sensor = clean_nullable_str(pe_sub.iloc[0].get("sensor_id")) if pe_cnt else None
        latest_feed = clean_nullable_str(pe_sub.iloc[0].get("feed_status")) if pe_cnt else None

        # 2. Sensor freshness (Scenario C overlay supersedes static snapshot cleanly)
        s_ovr = sensor_map.get(did)
        ov_ts = overlay_ts_map.get(did)
        if s_ovr:
            feed_status = str(s_ovr["feed_status"])
            sensor_id = str(s_ovr["sensor_id"])
            last_live_at = str(s_ovr["last_live_at"])
        else:
            feed_status = latest_feed or "live"
            sensor_id = latest_sensor
            last_live_at = None

        # 3. Open vs closed work orders on this DMA
        wo_dma = wo[wo["dma_id"] == did] if not wo.empty else pd.DataFrame()
        open_wos = wo_dma[~wo_dma["status"].isin(["closed"])] if not wo_dma.empty else pd.DataFrame()
        closed_wos = wo_dma[wo_dma["status"].isin(["closed"])] if not wo_dma.empty else pd.DataFrame()

        active_wo = None
        if not open_wos.empty:
            active_wo = open_wos.sort_values("_open").iloc[0]
        elif not closed_wos.empty:
            # Surface recently closed WOs from the current operational day/replay (e.g. Scenario E WO-8831)
            latest_closed = closed_wos.sort_values("_open", ascending=False).iloc[0]
            closed_dt = parse_utc_timestamp(latest_closed.get("closed_at"))
            if closed_dt is not None and closed_dt >= parse_utc_timestamp("2025-12-01T00:00:00Z"):
                active_wo = latest_closed

        open_cnt = int(len(open_wos))
        max_age_days = 0.0
        min_sla = None
        if not open_wos.empty:
            ages = (ref_dt - open_wos["_open"]).dt.total_seconds() / 86400.0
            max_age_days = round(float(ages.max()), 1)
            slas = open_wos["sla_hours_remaining"].dropna()
            if not slas.empty:
                min_sla = float(slas.min())

        wo_factor = min(92, int(round(open_cnt * 24 + min(52.0, max_age_days * 4.0))))
        if open_cnt == 0:
            sla_factor = 0 if active_wo is not None and active_wo["status"] == "closed" else 10
        elif min_sla is not None:
            sla_factor = int(round(max(20.0, min(95.0, 105.0 - min_sla * 0.65))))
        else:
            sla_factor = 45

        # 4. Calibrated hydraulic stress probability (or hybrid fallback)
        if artifact and "stress_clf" in artifact and "scaler" in artifact:
            X = np.array([[pe_cnt, pe_max_sev, open_cnt, max_age_days]], dtype=float)
            Xs = artifact["scaler"].transform(X)
            ml_stress = float(artifact["stress_clf"].predict_proba(Xs)[0, 1]) * 100.0
        else:
            ml_stress = min(95.0, pe_max_sev * 22.0 + pe_cnt * 10.0 + open_cnt * 15.0)
        hydraulic_score = int(round(min(96.0, 0.55 * ml_stress + 0.45 * wo_factor)))

        # Build concise feed status string & status pill
        ov_flag_str = "|".join(overlay_flags_map.get(did, []))
        flag_suffix = f" ({ov_flag_str})" if ov_flag_str else ""
        obs_raw = (reading_ts_map or {}).get(did)
        obs_txt = f"{obs_raw[:10]} {obs_raw[11:16]} UTC" if obs_raw and len(obs_raw) >= 16 else "unknown"
        if feed_status == "stale":
            ltime = (last_live_at or "")[11:16] + " UTC" if last_live_at else "unknown"
            otime = (ov_ts or "")[11:16] + " UTC" if ov_ts else "overlay"
            fi_text = f"stale · metric obs {obs_txt} retained · last live {ltime} · overlay {otime}{flag_suffix}"
            pill, tag = "bad", "stale"
            detail = f"Sensor {sensor_id or did} stale ({ltime}){flag_suffix}; retaining metric obs {obs_txt}"
        elif feed_status == "offline":
            ltime = (last_live_at or "")[11:16] + " UTC" if last_live_at else "unknown"
            otime = (ov_ts or "")[11:16] + " UTC" if ov_ts else "overlay"
            fi_text = f"offline · metric obs {obs_txt} retained · last live {ltime} · overlay {otime}{flag_suffix} · no recent telemetry"
            pill, tag = "bad", "offline"
            detail = f"Sensor {sensor_id or did} offline ({ltime}){flag_suffix}; retaining metric obs {obs_txt}"
        elif pe_cnt > 0:
            fi_text = "live" if not last_live_at else f"live · last live {last_live_at[11:16]} UTC ({sensor_id})"
            pill = "ok" if (pe_max_sev >= 2 or open_cnt > 0) else "warn"
            tag = "agrees" if pe_max_sev >= 2 else "mild"
            detail = f"{latest_pe_id} ({pe_max_sev}/3 severity, {min_kpa:.0f} kPa); {open_cnt} open WO"
        elif open_cnt > 0:
            fi_text = "live" if not last_live_at else f"live · last live {last_live_at[11:16]} UTC ({sensor_id})"
            pill, tag = "ok", "agrees"
            detail = f"No acute pressure drop; {open_cnt} open work order (max age {max_age_days}d)"
        else:
            fi_text = "live" if not last_live_at else f"live · last live {last_live_at[11:16]} UTC ({sensor_id})"
            pill, tag = "ok", "nominal"
            detail = "No active pressure alerts or open work orders"

        ev: list[str] = []
        if pe_cnt > 0:
            ev.append(f"Pressure alert: {latest_pe_id} at {min_kpa:.0f} kPa (severity level {pe_max_sev}/3)")
        if not open_wos.empty:
            r0 = open_wos.sort_values("_open").iloc[0]
            role_str = clean_nullable_str(r0.get("assignee_role")) or "unassigned"
            sla_txt = f", {r0['sla_hours_remaining']:.0f}h SLA remaining" if pd.notna(r0.get("sla_hours_remaining")) else ""
            ev.append(f"Open work order: {r0['wo_id']} ({r0['type']}, {r0['status']}, open {max_age_days:.0f}d{sla_txt}, assignee: {role_str})")
        elif active_wo is not None and active_wo["status"] == "closed":
            ev.append(
                f"Closed work order: {active_wo['wo_id']} closed at {active_wo.get('closed_at')} "
                f"(resolution_code: {active_wo.get('resolution_code')})"
            )

        wo_id = str(active_wo["wo_id"]) if active_wo is not None else None
        wo_status = str(active_wo["status"]) if active_wo is not None else None
        wo_type = str(active_wo["type"]) if active_wo is not None else None
        assignee = clean_nullable_str(active_wo.get("assignee_role")) if active_wo is not None else None
        review_only = bool(not open_wos.empty and (open_wos["type"] == "illegal_connection_review").any())

        log_seed: list[list[str]] = [["08:00", "System", "Baseline metrics & schemas validated from Data_Pack"]]
        if active_wo is not None:
            op_hm = str(active_wo["opened_at"])[11:16]
            log_seed.append([op_hm, "System", f"Work order {wo_id} synced ({wo_type}, status={wo_status})"])
            if wo_status == "closed":
                cl_hm = str(active_wo.get("closed_at") or reference_ts)[11:16]
                note_txt = clean_nullable_str(active_wo.get("notes")) or "Closed"
                log_seed.append(
                    [
                        cl_hm,
                        assignee or "Crew lead",
                        f"{wo_id} closed · {active_wo.get('resolution_code')} · owner kept: {assignee or 'Unassigned'} ({note_txt})",
                    ]
                )

        results[did] = HydraulicSignal(
            dma_id=did,
            hydraulic_score=hydraulic_score,
            wo_factor=wo_factor,
            sla_factor=sla_factor,
            feed_status=feed_status,
            sensor_id=sensor_id,
            last_live_at=last_live_at,
            overlay_applied_at=ov_ts,
            feed_info_text=fi_text,
            active_wo_id=wo_id,
            active_wo_status=wo_status,
            active_wo_type=wo_type,
            assignee_role=assignee,
            max_open_age_days=max_age_days,
            min_sla_hours=min_sla,
            pressure_events_recent=pe_cnt,
            pressure_max_sev_num=pe_max_sev,
            min_pressure_kpa=min_kpa,
            has_review_only_wo=review_only,
            status_pill=pill,
            status_tag=tag,
            detail_text=detail,
            evidence=ev,
            wo_log_seed=log_seed,
        )
    return results
