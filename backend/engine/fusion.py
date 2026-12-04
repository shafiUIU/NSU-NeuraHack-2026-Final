"""Mandatory Fusion Policy Layer & EN/Bengali Evidence-Bound Explainer.

Combines all active intelligence role outputs (Roles 1-4), resolves conflicts
(Scenario A billing artifact, Scenario B burst-vs-flat-SCADA verify-first,
Scenario C stale/offline degraded rank freeze, Scenario D heat+leak overlap,
Scenario E normalized case closure), handles resilience modes (`model_down`,
`role_down`), and emits grounded EN/Bangla operator alerts.
"""

from __future__ import annotations

from typing import Any

from .roles.citizen_nlp import CitizenNLPSignal
from .roles.hydraulic import HydraulicSignal
from .roles.impact_ranker import FACTOR_WEIGHTS, ImpactSignal
from .roles.temporal import TemporalSignal

POLICY_VERSION = "fusion-policy v1.0"
_BN_DIGITS = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")


def _to_bn_digits(value: Any) -> str:
    return str(value).translate(_BN_DIGITS)


def _format_bn_alert(
    dma_id: str,
    area: str,
    pattern: str,
    status: str,
    conf: float,
    feed_status: str,
    review_required: bool,
    t: TemporalSignal,
    r: CitizenNLPSignal | None,
) -> str:
    """Build an evidence-bound Bengali alert without inventing readings or theft claims."""
    conf_pct = _to_bn_digits(f"{round(conf * 100)}%")
    if status == "Closed":
        return f"{dma_id} ({area}) এলাকার কেসটি বন্ধ করা হয়েছে। রাতের প্রবাহ {_to_bn_digits(t.night_flow_kl_h)} kL/h; ৭২ ঘণ্টা পর্যবেক্ষণ চলবে।"
    if t.is_billing_artifact:
        return (
            f"{dma_id} ({area}) এলাকায় মিটার ব্যবহার বেড়েছে ({_to_bn_digits(t.metered_kl)} kL), "
            f"কিন্তু ইনফ্লো {_to_bn_digits(t.inflow_kl)} kL অপরিবর্তিত (অ্যাপারেন্ট লস ঋণাত্মক)। "
            f"এটি বিলিং ব্যাচের তথ্য অসঙ্গতি হতে পারে, লিক নয়। আস্থা {conf_pct}।"
        )

    nf_pct_txt = _to_bn_digits(f"{t.nf_pct_vs_baseline:+.0f}%")
    rep_clause = (
        f" এবং {_to_bn_digits(r.raw_count)}টি নাগরিক অভিযোগ ({_to_bn_digits(r.distinct_clusters)}টি স্বতন্ত্র ক্লাস্টার) পাওয়া গেছে"
        if r and r.raw_count > 0
        else ""
    )
    stale_clause = (
        " চাপের সেন্সর তথ্য পুরনো বা অনুপস্থিত, তাই আস্থা কম ও র‍্যাংক স্থগিত রাখা হয়েছে।"
        if feed_status in {"stale", "offline"}
        else ""
    )
    review_clause = (
        " মানব পর্যালোচনা ছাড়া কোনো দল পাঠানো হবে না।"
        if review_required
        else " দল পাঠানোর চূড়ান্ত সিদ্ধান্ত সমন্বয়কারী নেবেন।"
    )
    return (
        f"{dma_id} ({area}) এলাকায় পানির সন্দেহজনক ক্ষতির লক্ষণ ({pattern}): "
        f"রাতের প্রবাহ বেসলাইনের চেয়ে {nf_pct_txt}{rep_clause}। আস্থা {conf_pct}।{stale_clause}{review_clause}"
    )


def fuse_signals(
    dma_ids: list[str],
    temporal_signals: dict[str, TemporalSignal],
    hydraulic_signals: dict[str, HydraulicSignal],
    nlp_signals: dict[str, CitizenNLPSignal] | None,
    impact_signals: dict[str, ImpactSignal],
    model_down: bool = False,
    role_down: bool = False,
    baseline_rank_order: list[str] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Apply fusion policy across all DMAs and return UI-compatible cases + metadata."""
    cases: list[dict[str, Any]] = []
    any_degraded = False
    model_version = "fallback-rules v0.1" if model_down else "impact-ranker v1.0"

    for did in dma_ids:
        t = temporal_signals[did]
        h = hydraulic_signals[did]
        r = nlp_signals.get(did) if (nlp_signals and not role_down) else None
        imp = impact_signals[did]
        model_version = imp.model_version

        ev: list[str] = list(t.evidence)
        if r and r.evidence:
            ev.extend(r.evidence)
        if h.evidence:
            ev.extend(h.evidence)
        if imp.critical_site_names:
            ev.append(f"Nearby critical site(s): {', '.join(imp.critical_site_names[:2])}")

        # Build the 4 inspectable role rows for UI Signals panel
        sig_rows: list[list[str]] = [
            ["Temporal anomaly", t.detail_text, t.status_pill, t.status_tag],
            ["Hydraulic stress", h.detail_text, h.status_pill, h.status_tag],
        ]
        if role_down:
            sig_rows.append(["Citizen reports", "Role unavailable — gap surfaced", "bad", "down"])
        elif r is not None:
            sig_rows.append(["Citizen reports", r.detail_text, r.status_pill, r.status_tag])
        sig_rows.append(["Impact ranker", imp.detail_text, imp.status_pill, imp.status_tag])

        # Determine physical vs conflict vs degraded pattern from signals
        review = False
        narr: str | None = None
        gap: str | None = None
        alt: list[str] = []
        status = "Monitoring"
        owner = h.assignee_role or "Unassigned"
        if h.active_wo_status in {"open", "assigned", "in_progress", "escalated"}:
            status = {"open": "New", "assigned": "Assigned", "in_progress": "Acknowledged", "escalated": "Escalated"}[
                h.active_wo_status
            ]

        is_closed_recovered = (h.active_wo_status == "closed") and (t.nf_zscore_14d < 1.5) and (t.nf_pct_vs_baseline < 12.0)

        # Case scoring & policy adjudication
        score = imp.raw_priority_score
        if is_closed_recovered:
            status = "Closed"
            pattern = "Closed: metrics normalizing after repair"
            conf = 0.88
            impact_txt = f"Apparent loss recovered to {t.apparent_loss_kl:.1f} kL/day (night flow {t.night_flow_kl_h:.1f} kL/h)"
            next_step = "Monitor for 72 h; reopen case if overnight flow climbs above baseline"
            caveat = f"Resolution code: leak_repaired · owner preserved ({owner})"
            alt = ["Residual seepage: monitor over next 3 nights to confirm stability"]

        elif t.is_billing_artifact:
            pattern = "Consumption spike: billing artifact suspected"
            conf = 0.52
            review = True
            sig_rows[1] = ["Hydraulic stress", "Inflow steady, no matching leak pressure drop", "bad", "conflicts"]
            sig_rows[2] = ["Citizen reports", "No corroborating report burst", "bad", "conflicts"]
            sig_rows[3] = ["Impact ranker", "Physical-loss urgency suppressed by billing_batch policy", "ok", "agrees"]
            impact_txt = "Low physical-loss probability; apparent loss negative (metering review)"
            next_step = "NRW analyst: verify billing batch before dispatching any crew"
            caveat = "Spike appears on metered side only; physical leak confidence lowered"
            alt = [
                f"Physical leak: unlikely, inflow stayed flat ({t.inflow_kl:.1f} kL) while apparent loss is {t.apparent_loss_kl:.1f} kL",
                "Meter rollup / calibration error: possible, route to meter audit",
            ]

        elif (r is not None and (r.raw_count >= 5 or r.distinct_clusters >= 2)) and (t.nf_zscore_14d < 1.0 and t.nf_pct_vs_baseline < 6.0):
            pattern = "Report-driven suspicion (verify-first)"
            conf = 0.38
            review = True
            # Surface cross-signal disagreement cleanly
            sig_rows[0] = ["Temporal anomaly", f"Night flow flat at {t.night_flow_kl_h:.1f} kL/h, no CUSUM alarm", "bad", "conflicts"]
            sig_rows[1] = ["Hydraulic stress", "Inflow & pressure stable at latest check", "bad", "conflicts"]
            sig_rows[2] = ["Citizen reports", r.detail_text, "warn", "strong · uncorroborated"]
            impact_txt = (
                f"Elevated verification need ({r.distinct_clusters} cluster(s) from {r.raw_count} posts); "
                + (f"{imp.critical_site_names[0]} nearby" if imp.critical_site_names else "residential zone")
            )
            next_step = "Verify first: send 1 check crew for acoustic/pressure check, no excavation"
            caveat = "Citizen reports spike while SCADA & night flow stay flat; hydraulic confidence lowered"
            alt = [
                "Localized service-line leak below DMA meter resolution: possible, verify first",
                f"Viral social repost echo: likely ({r.duplicate_removed} cross-lingual duplicates filtered)",
                "Scheduled valve / zone maintenance: verify against field log",
            ]

        elif (t.nf_zscore_14d >= 2.0 or t.nf_pct_vs_baseline >= 20.0) and (t.is_heat_demand_co_jump or t.is_hot_day):
            pattern = "Heat demand surge + suspected leak overlap"
            conf = 0.64
            narr = (
                f"Two causes overlap in {imp.area}. Daytime demand jumped alongside warmer load, "
                f"while night flow ({t.night_flow_kl_h:.1f} kL/h, {t.nf_pct_vs_baseline:+.0f}% vs 14d baseline) "
                f"and apparent loss ({t.apparent_loss_kl:.1f} kL/day) persist and indicate suspected physical loss."
            )
            impact_txt = f"High suspected loss (~{t.apparent_loss_kl:.0f} kL/day)" + (
                f"; {imp.critical_site_names[0]} inside DMA" if imp.critical_site_names else ""
            )
            next_step = "Acoustic survey on main line; include daytime demand split in crew brief"
            caveat = "Cause attribution split (heat demand vs suspected leak) is an estimate"
            alt = [
                "Heat demand only: rejected, elevated night flow and high apparent loss persist",
                "Leak only: rejected, daytime metered consumption & inflow climbed together",
            ]

        elif t.nf_zscore_14d >= 1.5 or t.nf_pct_vs_baseline >= 12.0 or t.nf_cusum_pos >= 2.0:
            has_rep = r is not None and r.raw_count > 0
            has_pe = h.pressure_events_recent > 0
            if has_rep:
                pattern = "Night-flow uplift + report cluster"
            elif has_pe:
                pattern = "Post-surge night-flow jump + pressure stress"
            else:
                pattern = "Sustained night-flow uplift suspected"
            conf = 0.78 if (has_pe or has_rep) else 0.72
            impact_txt = f"Suspected physical loss (~{max(0.0, t.apparent_loss_kl):.0f} kL/day)" + (
                f"; {', '.join(imp.critical_site_names[:2])} nearby" if imp.critical_site_names else ""
            )
            next_step = (
                "Coordinate acoustic survey (CREW-N1) before any excavation"
                if h.assignee_role != "zone_engineer_mirpur"
                else "Coordinate acoustic & pressure survey with Mirpur zone team"
            )
            caveat = (
                f"Pressure alert active ({h.min_pressure_kpa:.0f} kPa); verify physically before digging"
                if h.min_pressure_kpa
                else f"Baseline computed across {t.history_days}d history ({t.data_origin})"
            )
            alt = [
                f"Billing artifact: rejected, inflow rose with positive apparent loss ({t.apparent_loss_kl:.1f} kL/day)",
                "Daytime demand surge alone: unlikely, overnight minimum flow climbed steadily",
                "Boundary meter drift: plausible, acoustic sweep will confirm",
            ]

        elif h.active_wo_id and h.active_wo_status != "closed":
            pattern = (
                "Open leak work order near critical site"
                if imp.critical_site_names
                else "Open work-order backlog monitoring"
            )
            conf = 0.74 if t.history_days >= 14 else 0.66
            impact_txt = f"Apparent loss {t.apparent_loss_kl:.1f} kL/day" + (
                f"; {imp.critical_site_names[0]} inside DMA" if imp.critical_site_names else ""
            )
            next_step = (
                "Review work order & schedule acoustic check if night crew has capacity"
                if h.active_wo_type != "meter_audit"
                else "Route open meter_audit work order to Day Meter Audit Team"
            )
            caveat = (
                "Review category only (not theft proof); verify meter records before action"
                if h.has_review_only_wo
                else f"Night flow stable ({t.night_flow_kl_h:.1f} kL/h); monitoring for drift"
            )
            alt = ["Immediate excavation: rejected, night-flow CUSUM remains below alarm"]

        else:
            pattern = "Nominal baseline"
            conf = 0.84
            impact_txt = f"Nominal apparent loss ({t.apparent_loss_kl:.1f} kL/day)"
            next_step = "No dispatch required; continue automated baseline monitoring"
            caveat = f"Evaluated on {t.history_days}d rolling history"
            alt = ["No active physical-loss signals detected"]

        # Scenario C: Degraded / Stale / Offline sensor overlay supersedes confidence safely
        if h.feed_status == "stale":
            any_degraded = True
            conf = min(conf, 0.35)
            review = True
            caveat = f"Sensor {h.sensor_id or did} stale since {h.last_live_at}; last known readings retained, rank frozen"
        elif h.feed_status == "offline":
            any_degraded = True
            conf = min(conf, 0.25)
            review = True
            caveat = f"Sensor {h.sensor_id or did} offline since {h.last_live_at}; no live hydraulic evidence"

        # Resilience policy overrides
        if role_down:
            conf = max(0.12, round(conf - 0.12, 2))
            gap = "Citizen-report NLP role is down. Fused from remaining temporal, hydraulic & impact roles."
        if model_down:
            conf = min(conf, 0.40)
            review = True
            caveat = "Model service down: deterministic rule-based fallback ranker active, manual review required"
        if conf < 0.50:
            review = True

        bn_text = _format_bn_alert(did, imp.area, pattern, status, conf, h.feed_status, review, t, r)

        cases.append(
            {
                "id": did,
                "area": imp.area,
                "zone": imp.zone_code,
                "lat": imp.lat,
                "lon": imp.lon,
                "pop": imp.population_est,
                "km": imp.pipe_km_est,
                "wo": h.active_wo_id,
                "pattern": pattern,
                "f": imp.factor_bars,
                "score": score,
                "conf": round(conf, 2),
                "review": review,
                "feed": h.feed_status,
                "fi": h.feed_info_text,
                "frozen": False,
                "fallback": model_down,
                "p_leak_ml": imp.p_leak_ml,
                "ev": ev,
                "impact": impact_txt,
                "next": next_step,
                "caveat": caveat,
                "narr": narr,
                "gap": gap,
                "sig": sig_rows,
                "alt": alt,
                "bn": bn_text,
                "weather": {
                    "date": str(t.reading_ts)[:10],
                    "temp_max_c": t.temperature_2m_max,
                    "heat_anomaly_c": t.heat_anomaly_c,
                    "precip_mm": t.precipitation_mm,
                    "rain_7d_mm": t.rain_7d_mm,
                    "is_hot_day": t.is_hot_day,
                    "is_rain_day": t.is_rain_day,
                    "context": t.weather_context_note,
                    "source": "Open-Meteo Dhaka Archive (CC-BY 4.0)",
                },
                "owner": owner,
                "status": status,
                "log": h.wo_log_seed,
            }
        )

    # Sort queue: if degraded mode active & pre-degraded baseline order supplied, freeze rank order
    if any_degraded and baseline_rank_order:
        order_idx = {did: i for i, did in enumerate(baseline_rank_order)}
        cases.sort(key=lambda c: order_idx.get(c["id"], 999))
        for c in cases:
            if c["feed"] != "live":
                c["frozen"] = True
    else:
        cases.sort(key=lambda c: (c["status"] in {"Closed", "False positive"}, -c["score"], c["id"]))

    meta = {
        "model_version": model_version,
        "policy_version": POLICY_VERSION,
        "weights": FACTOR_WEIGHTS,
        "degraded_mode": any_degraded,
        "model_down": model_down,
        "role_down": role_down,
    }
    return cases, meta
