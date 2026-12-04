"""Role 3: Citizen Reports NLP & Deduplication intelligence module.

Processes Bangla, English, and Banglish reports cleanly without trusting noisy
declared `language` tags, resolves missing `dma_id_hint` via gazetteer aliases
(flagging ambiguous areas), deduplicates across scripts (`triBne-e5-small` CUDA
with bilingual concept-expanded TF-IDF CPU fallback), and NEVER hardcodes scenario
classes inside NLP (cross-signal conflicts belong strictly to Fusion).
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from ..ingest import clean_and_deduplicate_reports, parse_utc_timestamp


@dataclass
class CitizenNLPSignal:
    dma_id: str
    report_factor: int
    raw_count: int
    distinct_clusters: int
    duplicate_removed: int
    dup_ratio: float
    ambiguous_geo_count: int
    drainage_disambig_count: int
    banglish_mismatch_count: int
    sample_report_ids: list[str]
    matched_landmarks: list[str]
    embed_backend: str
    status_pill: str
    status_tag: str
    detail_text: str
    evidence: list[str]


def evaluate_citizen_nlp_role(
    dma_ids: list[str],
    reports_df: pd.DataFrame,
    gazetteer_df: pd.DataFrame,
    dma_master_df: pd.DataFrame,
    reference_ts: str = "2025-12-01T18:00:00Z",
    lookback_hours: int = 96,
    prefer_gpu: bool = True,
) -> tuple[dict[str, CitizenNLPSignal], pd.DataFrame]:
    """Run bilingual cleaning, landmark linking, and deduplication across recent reports."""
    ref_dt = parse_utc_timestamp(reference_ts)
    if reports_df.empty:
        cleaned_all = pd.DataFrame()
        recent = pd.DataFrame()
        backend = "empty"
    else:
        rep = reports_df.copy()
        rep["_ts"] = pd.to_datetime(rep["ts"], utc=True)
        min_dt = ref_dt - pd.Timedelta(hours=lookback_hours)
        recent_raw = rep[(rep["_ts"] >= min_dt) & (rep["_ts"] <= ref_dt + pd.Timedelta(hours=24))].drop(
            columns=["_ts"]
        )
        cleaned_all, _, backend = clean_and_deduplicate_reports(
            recent_raw, gazetteer_df, dma_master_df, prefer_gpu=prefer_gpu
        )
        recent = cleaned_all

    ambiguous_total = int(recent["needs_geo_review"].sum()) if not recent.empty else 0

    results: dict[str, CitizenNLPSignal] = {}
    for did in dma_ids:
        if recent.empty:
            sub = pd.DataFrame()
        else:
            sub = recent[recent["resolved_dma_id"] == did]

        raw_cnt = int(len(sub))
        if raw_cnt == 0:
            results[did] = CitizenNLPSignal(
                dma_id=did,
                report_factor=0,
                raw_count=0,
                distinct_clusters=0,
                duplicate_removed=0,
                dup_ratio=0.0,
                ambiguous_geo_count=0,
                drainage_disambig_count=0,
                banglish_mismatch_count=0,
                sample_report_ids=[],
                matched_landmarks=[],
                embed_backend=backend,
                status_pill="ok",
                status_tag="nominal",
                detail_text="No recent citizen reports in window",
                evidence=[],
            )
            continue

        distinct_clu = int(sub["dedup_cluster_id"].nunique())
        dups_removed = raw_cnt - distinct_clu
        dup_ratio = round(dups_removed / max(1, raw_cnt), 3)
        banglish_cnt = int(sub["language_mismatch"].sum())
        drain_cnt = int(sub["has_drainage_disambiguation"].sum())
        ambig_dma = int(sub["needs_geo_review"].sum())
        sample_ids = list(sub["report_id"].astype(str).head(4))
        landmarks = sorted({str(x) for x in sub["landmark_clean"].dropna().tolist()})

        # Outage complaints carry stronger urgency than mild chatter; distinct clusters dominate duplicates
        outage_cnt = int((sub["predicted_nlp_intent"] == "water_outage_or_no_water").sum()) if "predicted_nlp_intent" in sub.columns else distinct_clu
        raw_urgency = distinct_clu * 22.0 + min(22.0, outage_cnt * 4.5) + min(14.0, raw_cnt * 1.5)
        report_factor = min(96, int(round(max(15.0, raw_urgency))))

        if raw_cnt >= 6 and dup_ratio >= 0.45:
            pill, tag = "warn", "burst · deduped"
            detail = (
                f"{raw_cnt} burst posts ({dups_removed} cross-lingual duplicates removed → {distinct_clu} distinct cluster"
                f"{'s' if distinct_clu != 1 else ''}); landmarks: {', '.join(landmarks) or 'gazetteer'}"
            )
        elif raw_cnt >= 2:
            pill, tag = "ok", "agrees"
            detail = (
                f"{raw_cnt} reports → {distinct_clu} distinct cluster(s) "
                f"({', '.join(landmarks) or 'DMA mapped'})"
            )
        else:
            pill, tag = "warn" if banglish_cnt > 0 else "ok", "banglish" if banglish_cnt > 0 else "single"
            detail = f"1 report ({sample_ids[0]}) mapped ({', '.join(landmarks) or 'landmark'})"

        ev = [
            f"Citizen complaints: {raw_cnt} report(s) mapped ({', '.join(sample_ids)}), {distinct_clu} distinct after cross-lingual dedup"
        ]
        if banglish_cnt > 0:
            ev.append(f"Language mismatch: {banglish_cnt} Banglish report(s) mislabelled as 'en'")
        if drain_cnt > 0:
            ev.append(f"Drainage vs supply clarification: {drain_cnt} report(s) clarified not waterlogging / low tap supply")
        if ambiguous_total > 0 and ambig_dma > 0:
            ev.append(f"Ambiguous landmark: {ambig_dma} ambiguous area mention(s) flagged for review")

        results[did] = CitizenNLPSignal(
            dma_id=did,
            report_factor=report_factor,
            raw_count=raw_cnt,
            distinct_clusters=distinct_clu,
            duplicate_removed=dups_removed,
            dup_ratio=dup_ratio,
            ambiguous_geo_count=ambig_dma,
            drainage_disambig_count=drain_cnt,
            banglish_mismatch_count=banglish_cnt,
            sample_report_ids=sample_ids,
            matched_landmarks=landmarks,
            embed_backend=backend,
            status_pill=pill,
            status_tag=tag,
            detail_text=detail,
            evidence=ev,
        )
    return results, recent
