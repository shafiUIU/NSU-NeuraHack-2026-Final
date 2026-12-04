"""Schema-strict ingest, validation, and NLP/telemetry cleaning utilities.

Designed around NeuraHack 2026 Final `Data_Pack/` schemas and quirks without
mutating raw starter files. Supports both GPU-accelerated cross-lingual report
deduplication (`istiaqfuad/triBne-e5-small`) and deterministic CPU fallback.
"""

from __future__ import annotations

import csv
import json
import math
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from jsonschema import Draft202012Validator, FormatChecker
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

BN_DIGIT_TABLE = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
VALID_QUALITY_FLAGS = frozenset({"ok", "estimated", "stale", "interpolated", "billing_batch"})

# Common Romanized Bengali (Banglish) water/civic tokens used to catch language-tag drift.
BANGLISH_LEXICON = frozenset(
    {
        "pani",
        "paani",
        "paani",
        "kom",
        "nai",
        "nei",
        "ashche",
        "asche",
        "ashe",
        "matro",
        "beshi",
        "khub",
        "ekdom",
        "puro",
        "raat",
        "rat",
        "shokal",
        "sokal",
        "bikal",
        "jibon",
        "jalaboddhota",
        "jolaboddhota",
        "paip",
        "fata",
        "fete",
        "bondho",
        "naki",
        "kothay",
        "kono",
        "chap",
        "ekhono",
    }
)

AMBIGUOUS_GENERIC_AREA_TOKENS = frozenset({"mirpur", "dhaka", "wasa", "road", "block", "sector"})


def _build_format_checker() -> FormatChecker:
    checker = FormatChecker()

    @checker.checks("date-time", ValueError)
    def _is_iso_datetime(value: object) -> bool:
        # Nulls/non-strings are governed by JSON Schema `type`, not `format`.
        if not isinstance(value, str):
            return True
        text = value.strip()
        if not text:
            return False
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        dt = datetime.fromisoformat(text)
        return dt.tzinfo is not None

    return checker


FORMAT_CHECKER = _build_format_checker()
_EMBEDDING_MODEL_CACHE: dict[str, Any] = {}


def parse_utc_timestamp(value: Any) -> datetime | None:
    """Parse an ISO-8601 timestamp string into a UTC-aware datetime, or None."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    text = str(value).strip()
    if not text or text.lower() in {"nan", "null", "none", "nat"}:
        return None
    normalized = text[:-1] + "+00:00" if text.endswith("Z") else text
    try:
        dt = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    if dt.tzinfo is None:
        return None
    return dt.astimezone(timezone.utc)


def to_utc_iso(dt: datetime) -> str:
    """Format a timezone-aware datetime consistently as YYYY-MM-DDTHH:MM:SSZ."""
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def clean_nullable_str(value: Any) -> str | None:
    """Normalize CSV blanks and literal 'null'/'nan' strings into None."""
    if value is None:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    text = unicodedata.normalize("NFC", str(value)).strip()
    if not text or text.lower() in {"null", "none", "nan", "na", "n/a"}:
        return None
    return text


def clean_float(value: Any) -> float | None:
    """Safely convert numeric values while rejecting NaN/non-numeric strings."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        if math.isnan(float(value)) or math.isinf(float(value)):
            return None
        return float(value)
    text = str(value).strip()
    if not text or text.lower() in {"nan", "null", "none"}:
        return None
    try:
        num = float(text)
    except ValueError:
        return None
    if math.isnan(num) or math.isinf(num):
        return None
    return num


def clean_int(value: Any) -> int | None:
    """Safely parse integer CSV cells (including '42000.0' float strings)."""
    num = clean_float(value)
    if num is None or not float(num).is_integer():
        return None
    return int(num)


def parse_quality_flags(raw_flags: Any) -> list[str]:
    """Convert CSV pipe-separated quality flags or list values into a clean list."""
    if isinstance(raw_flags, list):
        return [str(x).strip() for x in raw_flags if str(x).strip()]
    cleaned = clean_nullable_str(raw_flags)
    if cleaned is None:
        return []
    return [tok.strip() for tok in cleaned.split("|") if tok.strip()]


def load_schemas(schema_dir: Path) -> dict[str, Draft202012Validator]:
    """Load all Draft 2020-12 JSON schemas from Data_Pack/schemas."""
    validators: dict[str, Draft202012Validator] = {}
    for path in sorted(schema_dir.glob("*.schema.json")):
        schema = json.loads(path.read_text(encoding="utf-8"))
        name = path.name.replace(".schema.json", "")
        validators[name] = Draft202012Validator(schema, format_checker=FORMAT_CHECKER)
    return validators


def read_raw_csv_rows(csv_path: Path) -> list[dict[str, str]]:
    """Read CSV rows preserving exact raw string values for strict schema auditing."""
    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        return list(reader)


@dataclass
class ValidationOutcome:
    """Container separating schema-valid rows from logged rejections."""

    valid_records: list[dict[str, Any]]
    rejected_records: list[dict[str, Any]]


def _convert_numeric_fields(record: dict[str, Any], float_fields: tuple[str, ...], int_fields: tuple[str, ...] = ()) -> list[str]:
    """Attempt numeric parsing cleanly and collect coercion errors."""
    errors: list[str] = []
    for col in float_fields:
        raw = record.get(col)
        if clean_nullable_str(raw) is None:
            record[col] = None
            continue
        parsed = clean_float(raw)
        if parsed is None:
            errors.append(f"Field '{col}' is not a valid finite float: {raw!r}")
        else:
            record[col] = parsed

    for col in int_fields:
        raw = record.get(col)
        if clean_nullable_str(raw) is None:
            record[col] = None
            continue
        parsed = clean_int(raw)
        if parsed is None:
            errors.append(f"Field '{col}' is not a valid integer: {raw!r}")
        else:
            record[col] = parsed
    return errors


_PII_PHONE_RE = re.compile(r"(?:\+?880?|0)1[3-9]\d{8}")
_PII_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

_CONCEPT_SYNONYMS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(পানি\s*নেই|পানি\s*আসে\s*না|pani\s*n[ae]i|pani\s*asche\s*na|no\s*water|line\s*dry)", re.I), " tok_outage tok_water "),
    (re.compile(r"(চাপ.*কম|পানির\s*চাপ|chap.*kom|pani\s*kom|low\s*pressure|trickle)", re.I), " tok_low_pressure tok_water "),
    (re.compile(r"(ধানমন্ডি\s*[২2][৭7]|dhanmondi\s*27|dhanmondi)", re.I), " tok_dhn27 "),
    (re.compile(r"(বেড়িবাঁধ|বেড়িবাধ|মোহাম্মদপুর|beribadh|mohammadpur)", re.I), " tok_beribadh "),
    (re.compile(r"(মিরপুর|mirpur)", re.I), " tok_mirpur "),
    (re.compile(r"(জলাবদ্ধতা|waterlog|flood|drain)", re.I), " tok_drainage "),
)


def _redact_row_for_log(raw: dict[str, Any]) -> dict[str, Any]:
    """Redact potential phone numbers, emails, and free-text bodies before logging."""
    redacted: dict[str, Any] = {}
    for k, v in raw.items():
        if k == "text" and v is not None:
            redacted[k] = f"[REDACTED_TEXT:{len(str(v))}ch]"
        elif isinstance(v, str):
            s = _PII_PHONE_RE.sub("[REDACTED_PHONE]", v)
            s = _PII_EMAIL_RE.sub("[REDACTED_EMAIL]", s)
            redacted[k] = s
        else:
            redacted[k] = v
    return redacted


def _expand_bilingual_concepts(text: str) -> str:
    """Append canonical cross-lingual tokens so CPU TF-IDF clusters BN/EN/Banglish consistently."""
    norm = normalize_text(text)
    extra = [tok for pat, tok in _CONCEPT_SYNONYMS if pat.search(norm)]
    return f"{norm} {' '.join(extra)}".strip()


def _drop_none_optional(record: dict[str, Any], optional_non_nullable: tuple[str, ...]) -> dict[str, Any]:
    """Remove optional keys whose JSON schema does not explicitly allow null."""
    cleaned = dict(record)
    for key in optional_non_nullable:
        if key in cleaned and cleaned[key] is None:
            del cleaned[key]
    return cleaned


def validate_table(
    raw_rows: list[dict[str, Any]],
    entity_name: str,
    validator: Draft202012Validator,
    source_name: str,
    valid_dma_ids: set[str] | None = None,
) -> ValidationOutcome:
    """Clean CSV/dict coercions, validate Draft 2020-12 schema & FK constraints, and log errors."""
    valid_records: list[dict[str, Any]] = []
    rejected_records: list[dict[str, Any]] = []
    now_iso = to_utc_iso(datetime.now(timezone.utc))

    for idx, raw in enumerate(raw_rows, start=1):
        rec = {k: clean_nullable_str(v) if isinstance(v, str) or v is None else v for k, v in raw.items()}
        coercion_errors: list[str] = []

        if entity_name == "dma_master":
            coercion_errors += _convert_numeric_fields(
                rec, ("centroid_lat", "centroid_lon", "pipe_km_est"), ("population_est",)
            )
            schema_rec = _drop_none_optional(rec, ("population_est", "pipe_km_est"))
        elif entity_name == "dma_metrics":
            coercion_errors += _convert_numeric_fields(
                rec, ("metered_consumption_kl", "night_flow_kl_h", "inflow_kl")
            )
            rec["data_quality_flags_list"] = parse_quality_flags(raw.get("data_quality_flags"))
            schema_rec = _drop_none_optional(
                {k: v for k, v in rec.items() if k != "data_quality_flags_list"},
                ("inflow_kl", "metered_consumption_kl", "night_flow_kl_h"),
            )
            schema_rec["data_quality_flags"] = rec["data_quality_flags_list"]
        elif entity_name == "citizen_reports":
            coercion_errors += _convert_numeric_fields(rec, ("lat", "lon"))
            schema_rec = dict(rec)
        elif entity_name == "work_orders":
            coercion_errors += _convert_numeric_fields(rec, ("sla_hours_remaining",))
            schema_rec = _drop_none_optional(rec, ("priority_hint", "sla_hours_remaining"))
        elif entity_name == "pressure_events":
            coercion_errors += _convert_numeric_fields(rec, ("pressure_kpa",))
            schema_rec = _drop_none_optional(rec, ("sensor_id", "feed_status", "pressure_kpa"))
        elif entity_name == "critical_sites":
            coercion_errors += _convert_numeric_fields(rec, ("lat", "lon"))
            schema_rec = _drop_none_optional(rec, ("lat", "lon"))
        elif entity_name == "crews":
            coercion_errors += _convert_numeric_fields(rec, (), ("max_jobs_per_shift",))
            schema_rec = _drop_none_optional(rec, ("max_jobs_per_shift",))
        elif entity_name == "landmark_gazetteer":
            coercion_errors += _convert_numeric_fields(rec, ("lat", "lon"))
            schema_rec = _drop_none_optional(rec, ("lat", "lon"))
        else:
            schema_rec = dict(rec)

        schema_errors = [err.message for err in validator.iter_errors(schema_rec)]

        # Referential integrity & physical sanity rules beyond pure JSON Schema
        domain_errors: list[str] = []
        if valid_dma_ids is not None and entity_name in {"dma_metrics", "work_orders", "pressure_events", "critical_sites", "landmark_gazetteer"}:
            dma_val = rec.get("dma_id")
            if dma_val is not None and dma_val not in valid_dma_ids:
                domain_errors.append(f"Unknown dma_id '{dma_val}' absent from dma_master")

        if entity_name == "dma_metrics":
            if not rec.get("data_quality_flags_list"):
                domain_errors.append("Missing required data_quality_flags")
            inflow = rec.get("inflow_kl")
            night = rec.get("night_flow_kl_h")
            if inflow is not None and night is not None and inflow > 0 and night >= (inflow / 24.0):
                domain_errors.append(
                    f"Physical invariant violated: night_flow_kl_h ({night}) >= inflow_kl/24 ({inflow/24.0:.2f})"
                )

        all_errors = coercion_errors + schema_errors + domain_errors
        if all_errors:
            redacted = _redact_row_for_log(raw)
            rejected_records.append(
                {
                    "source_file": source_name,
                    "entity": entity_name,
                    "row_index": idx,
                    "dma_id": redacted.get("dma_id"),
                    "error_count": len(all_errors),
                    "error_reasons": " | ".join(all_errors),
                    "raw_payload_json": json.dumps(redacted, ensure_ascii=False),
                    "rejected_at": now_iso,
                }
            )
            continue

        if entity_name == "dma_metrics":
            flags_list = rec.pop("data_quality_flags_list")
            rec["data_quality_flags"] = "|".join(flags_list)
        valid_records.append(rec)

    return ValidationOutcome(valid_records=valid_records, rejected_records=rejected_records)


def enrich_metrics_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Clean types and derive non-leaky hydraulic summary columns on dma_metrics rows."""
    out = df.copy()
    if out.empty:
        return out
    out["ts_dt"] = pd.to_datetime(out["ts"], utc=True)
    out = out.sort_values(["dma_id", "ts_dt"]).reset_index(drop=True)
    out["ts"] = out["ts_dt"].dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    out["is_intraday_overlay"] = (out["ts_dt"].dt.hour != 0) | (out["ts_dt"].dt.minute != 0)
    out["avg_hourly_inflow_kl_h"] = (out["inflow_kl"] / 24.0).round(4)
    out["apparent_loss_kl"] = (out["inflow_kl"] - out["metered_consumption_kl"]).round(4)
    out["apparent_loss_pct"] = np.where(
        out["inflow_kl"] > 0, (out["apparent_loss_kl"] / out["inflow_kl"]).round(4), np.nan
    )
    out["night_to_avg_ratio"] = np.where(
        out["avg_hourly_inflow_kl_h"] > 0,
        (out["night_flow_kl_h"] / out["avg_hourly_inflow_kl_h"]).round(4),
        np.nan,
    )
    flags_split = out["data_quality_flags"].fillna("ok").apply(parse_quality_flags)
    out["is_billing_batch_flag"] = flags_split.apply(lambda fs: "billing_batch" in fs)
    out["is_stale_or_estimated"] = flags_split.apply(
        lambda fs: any(f in {"stale", "estimated", "interpolated"} for f in fs)
    )
    out["is_negative_apparent_loss"] = out["apparent_loss_kl"] < 0
    out["invariant_night_below_avg_inflow"] = out["night_flow_kl_h"] < out["avg_hourly_inflow_kl_h"]
    return out.drop(columns=["ts_dt"])


def normalize_text(text: Any) -> str:
    """Unicode NFC normalize text, convert Bangla numerals to ASCII, and collapse spaces."""
    cleaned = clean_nullable_str(text)
    if not cleaned:
        return ""
    norm = cleaned.translate(BN_DIGIT_TABLE)
    norm = re.sub(r"\s+", " ", norm).strip()
    return norm


def detect_script_and_language(text_norm: str, declared_lang: str | None) -> tuple[str, bool, bool]:
    """Detect actual script/language profile and catch Banglish labeled as 'en'."""
    has_bn = bool(re.search(r"[\u0980-\u09FF]", text_norm))
    tokens = re.findall(r"[a-z]+", text_norm.lower())
    banglish_hits = [tok for tok in tokens if tok in BANGLISH_LEXICON]
    has_latin = bool(tokens)

    if has_bn and has_latin:
        detected = "mixed"
    elif has_bn:
        detected = "bn"
    elif banglish_hits:
        detected = "banglish"
    else:
        detected = "en"

    mismatch = (declared_lang == "en" and detected == "banglish") or (
        declared_lang in {"bn", "en"} and detected != declared_lang
    )
    drainage_disambiguation = bool(
        re.search(r"(জলাবদ্ধতা\s*না|waterlog.*not|not\s+waterlog|drainage\s+na)", text_norm, re.IGNORECASE)
    )
    return detected, mismatch, drainage_disambiguation


def link_report_to_dma(
    row: dict[str, Any],
    gazetteer_df: pd.DataFrame,
    dma_master_df: pd.DataFrame,
) -> dict[str, Any]:
    """Resolve landmark/text to DMA when dma_id_hint is missing and flag ambiguous names."""
    text_norm = normalize_text(row.get("text"))
    landmark_norm = normalize_text(row.get("landmark"))
    hint = clean_nullable_str(row.get("dma_id_hint"))
    lat = clean_float(row.get("lat"))
    lon = clean_float(row.get("lon"))

    dma_coords = dma_master_df.set_index("dma_id")[["centroid_lat", "centroid_lon"]].to_dict("index")

    alias_matches: list[tuple[str, str, int, float, float]] = []
    combined_lower = f"{landmark_norm} || {text_norm}".lower()
    for _, gz in gazetteer_df.iterrows():
        aliases = [normalize_text(a).lower() for a in str(gz["aliases"]).split("|") if a.strip()]
        aliases.append(normalize_text(str(gz["landmark"])).lower())
        best_len = 0
        for alias in aliases:
            if not alias:
                continue
            if re.search(rf"(?<!\w){re.escape(alias)}(?!\w)", combined_lower):
                best_len = max(best_len, len(alias))
        if best_len > 0:
            alias_matches.append((gz["dma_id"], gz["landmark"], best_len, float(gz["lat"]), float(gz["lon"])))

    text_lower_tokens = set(re.findall(r"[a-z]+", text_norm.lower())) | set(re.findall(r"[\u0980-\u09FF]+", text_norm))
    bare_mirpur = ("mirpur" in text_lower_tokens or "মিরপুর" in text_lower_tokens) and not re.search(
        r"(10|12|১০|১২|pallabi|পল্লবী)", text_norm, re.IGNORECASE
    )

    if hint in dma_coords:
        resolved_dma = hint
        method = "dma_id_hint"
        conf = 0.96 if not bare_mirpur else 0.72
        needs_review = False
        ref_lat = float(dma_coords[hint]["centroid_lat"])
        ref_lon = float(dma_coords[hint]["centroid_lon"])
    elif alias_matches and not bare_mirpur:
        # Longest specific alias wins; multiple distinct DMAs lower confidence -> review
        alias_matches.sort(key=lambda x: x[2], reverse=True)
        top_dma = alias_matches[0][0]
        distinct_dmas = {m[0] for m in alias_matches if m[2] >= alias_matches[0][2] - 2}
        resolved_dma = top_dma if len(distinct_dmas) == 1 else None
        method = "gazetteer_alias" if len(distinct_dmas) == 1 else "ambiguous_alias"
        conf = 0.85 if len(distinct_dmas) == 1 else 0.35
        needs_review = len(distinct_dmas) > 1
        ref_lat, ref_lon = alias_matches[0][3], alias_matches[0][4]
    elif lat is not None and lon is not None:
        best_dma, best_d = None, 1e9
        for dma_id, c in dma_coords.items():
            d = math.hypot(lat - float(c["centroid_lat"]), lon - float(c["centroid_lon"]))
            if d < best_d:
                best_dma, best_d = dma_id, d
        resolved_dma = best_dma if best_d <= 0.025 else None
        method = "nearest_centroid" if resolved_dma else "unresolved_out_of_bounds"
        conf = 0.70 if resolved_dma else 0.20
        needs_review = resolved_dma is None or bare_mirpur
        ref_lat = float(dma_coords[resolved_dma]["centroid_lat"]) if resolved_dma else np.nan
        ref_lon = float(dma_coords[resolved_dma]["centroid_lon"]) if resolved_dma else np.nan
    else:
        resolved_dma = None
        method = "ambiguous_text_review" if bare_mirpur else "unresolved_landmark"
        conf = 0.20
        needs_review = True
        ref_lat, ref_lon = np.nan, np.nan

    coords_imputed = (lat is None or lon is None) and not math.isnan(ref_lat)
    out_lat = lat if lat is not None else (round(ref_lat, 4) if not math.isnan(ref_lat) else None)
    out_lon = lon if lon is not None else (round(ref_lon, 4) if not math.isnan(ref_lon) else None)

    return {
        "resolved_dma_id": resolved_dma,
        "geo_resolution_method": method,
        "geo_resolution_confidence": round(conf, 2),
        "needs_geo_review": bool(needs_review),
        "coords_missing_raw": lat is None or lon is None,
        "coords_imputed": bool(coords_imputed),
        "lat_resolved": out_lat,
        "lon_resolved": out_lon,
    }


def compute_semantic_embeddings(
    texts: list[str],
    model_name: str = "istiaqfuad/triBne-e5-small",
    prefer_gpu: bool = True,
) -> tuple[np.ndarray, str]:
    """Encode multilingual citizen reports on CUDA (if available) with TF-IDF CPU fallback."""
    if not texts:
        return np.zeros((0, 1), dtype=np.float32), "empty"
    if prefer_gpu:
        try:
            import torch
            from sentence_transformers import SentenceTransformer

            device = "cuda" if torch.cuda.is_available() else "cpu"
            cache_key = f"{model_name}@{device}"
            model = _EMBEDDING_MODEL_CACHE.get(cache_key)
            if model is None:
                model = SentenceTransformer(model_name, device=device, local_files_only=True)
                _EMBEDDING_MODEL_CACHE[cache_key] = model
            emb = model.encode(texts, batch_size=64, normalize_embeddings=True, show_progress_bar=False)
            return np.asarray(emb, dtype=np.float32), cache_key
        except Exception:
            pass

    expanded = [_expand_bilingual_concepts(t) for t in texts]
    vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), lowercase=True)
    mat = vec.fit_transform(expanded).toarray().astype(np.float32)
    norms = np.linalg.norm(mat, axis=1, keepdims=True) + 1e-12
    return mat / norms, "tfidf_bilingual_cpu"


def clean_and_deduplicate_reports(
    reports_df: pd.DataFrame,
    gazetteer_df: pd.DataFrame,
    dma_master_df: pd.DataFrame,
    prefer_gpu: bool = True,
    sim_threshold: float = 0.56,
    time_window_minutes: int = 120,
) -> tuple[pd.DataFrame, np.ndarray, str]:
    """Clean citizen reports, resolve landmarks, detect Banglish drift, and cluster duplicates."""
    if reports_df.empty:
        return reports_df.copy(), np.zeros((0, 1), dtype=np.float32), "empty"

    records: list[dict[str, Any]] = []
    for _, raw_row in reports_df.iterrows():
        row = raw_row.to_dict()
        text_norm = normalize_text(clean_nullable_str(row.get("text")))
        landmark_norm = normalize_text(clean_nullable_str(row.get("landmark")))
        detected_lang, lang_mismatch, drainage_flag = detect_script_and_language(
            text_norm, clean_nullable_str(row.get("language"))
        )
        geo = link_report_to_dma(row, gazetteer_df, dma_master_df)
        records.append(
            {
                **row,
                "text_clean": text_norm,
                "landmark_clean": landmark_norm or None,
                "detected_language": detected_lang,
                "language_mismatch": lang_mismatch,
                "has_drainage_disambiguation": drainage_flag,
                "explicit_duplicate_of": clean_nullable_str(row.get("duplicate_of")),
                **geo,
            }
        )

    out = pd.DataFrame(records)
    out["_ts_dt"] = pd.to_datetime(out["ts"], utc=True)
    out = out.sort_values("_ts_dt").reset_index(drop=True)

    # Concatenate normalized text + landmark context for cleaner cross-lingual clustering
    embed_inputs = [
        f"{r['landmark_clean']} | {r['text_clean']}" if r["landmark_clean"] else r["text_clean"]
        for _, r in out.iterrows()
    ]
    embeddings, embed_backend = compute_semantic_embeddings(embed_inputs, prefer_gpu=prefer_gpu)
    sim_matrix = cosine_similarity(embeddings)

    n = len(out)
    parent = list(range(n))
    id_to_idx = {rid: idx for idx, rid in enumerate(out["report_id"])}
    inferred_parent: list[str | None] = [None] * n
    best_sim_to_parent: list[float] = [1.0] * n

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            # Earliest report timestamp becomes cluster canonical root
            if ra < rb:
                parent[rb] = ra
            else:
                parent[ra] = rb

    for i in range(n):
        explicit_dup = out.loc[i, "explicit_duplicate_of"]
        if explicit_dup and explicit_dup in id_to_idx:
            j = id_to_idx[explicit_dup]
            union(i, j)
            inferred_parent[i] = explicit_dup
            best_sim_to_parent[i] = round(float(sim_matrix[i, j]), 4)
            continue

        dma_i = out.loc[i, "resolved_dma_id"]
        ts_i = out.loc[i, "_ts_dt"]
        best_j = -1
        best_s = -1.0
        for j in range(i):
            dma_j = out.loc[j, "resolved_dma_id"]
            if dma_i and dma_j and dma_i != dma_j:
                continue
            dt_min = abs((ts_i - out.loc[j, "_ts_dt"]).total_seconds()) / 60.0
            if dt_min > time_window_minutes:
                continue
            s = float(sim_matrix[i, j])
            if s >= sim_threshold and s > best_s:
                best_j = j
                best_s = s
        if best_j >= 0:
            union(i, best_j)
            root_idx = find(best_j)
            inferred_parent[i] = str(out.loc[root_idx, "report_id"])
            best_sim_to_parent[i] = round(best_s, 4)

    cluster_roots = [find(i) for i in range(n)]
    root_to_cluster_id: dict[int, str] = {}
    for root in sorted(set(cluster_roots)):
        root_rid = out.loc[root, "report_id"]
        root_to_cluster_id[root] = f"CLU-{root_rid}"

    out["inferred_duplicate_of"] = inferred_parent
    out["dedup_similarity"] = best_sim_to_parent
    out["is_duplicate_inferred"] = out["inferred_duplicate_of"].notna()
    out["dedup_cluster_id"] = [root_to_cluster_id[r] for r in cluster_roots]
    cluster_sizes = out["dedup_cluster_id"].value_counts().to_dict()
    out["cluster_size"] = out["dedup_cluster_id"].map(cluster_sizes)
    out["embedding_backend"] = embed_backend

    # Multi-example cross-lingual centroids per intent in the normalized embedding space
    prototype_groups = {
        "water_outage_or_no_water": [
            "লাইনে পানি নেই, বাসায় পানি আসছে না",
            "No water at home since morning, WASA tap completely dry",
            "basay pani ekdom asche na, puro line bondho",
        ],
        "low_pressure_or_trickle": [
            "পানির চাপ খুব কম, ফোঁটায় ফোঁটায় পানি পড়ে",
            "Very low water pressure and weak trickle from tap",
            "shower e pani kom, chap ekdom kom matro trickle",
        ],
        "drainage_or_waterlogging_note": [
            "রাস্তায় বৃষ্টির পানি জমে জলাবদ্ধতা হয়েছে",
            "Heavy rain waterlogging and street flooding overflow drain",
            "rastay brishtir pani jome ase, drain block",
        ],
    }
    proto_keys = list(prototype_groups.keys())
    centroid_vecs: list[np.ndarray] = []
    valid_dim = True
    for key in proto_keys:
        ex_emb, _ = compute_semantic_embeddings(prototype_groups[key], prefer_gpu=prefer_gpu)
        if ex_emb.shape[1] != embeddings.shape[1]:
            valid_dim = False
            break
        mean_vec = ex_emb.mean(axis=0)
        mean_vec = mean_vec / (np.linalg.norm(mean_vec) + 1e-12)
        centroid_vecs.append(mean_vec.astype(np.float32))

    if valid_dim and len(out) > 0:
        proto_matrix = np.vstack(centroid_vecs)
        scores = embeddings @ proto_matrix.T
        for j, key in enumerate(proto_keys):
            out[f"score_{key}"] = np.round(scores[:, j], 4)
        intents = [proto_keys[int(idx)] for idx in np.argmax(scores, axis=1)]
        # Negation-aware override for phrases such as "জলাবদ্ধতা না পানি নেই" ("not waterlogging, no water")
        out["predicted_nlp_intent"] = [
            "water_outage_or_no_water" if bool(out.loc[i, "has_drainage_disambiguation"]) else intents[i]
            for i in range(len(out))
        ]

    return out.drop(columns=["_ts_dt"]), embeddings, embed_backend


def enrich_work_orders_frame(
    wo_df: pd.DataFrame,
    crews_df: pd.DataFrame,
    reference_ts: str = "2025-12-01T18:00:00Z",
) -> pd.DataFrame:
    """Standardize work orders, check crew assignee roles, and compute SLA age features."""
    out = wo_df.copy()
    if out.empty:
        return out
    ref_dt = parse_utc_timestamp(reference_ts)
    opened_dt = pd.to_datetime(out["opened_at"], utc=True)
    out["opened_age_days"] = ((ref_dt - opened_dt).dt.total_seconds() / 86400.0).round(2)
    out["assignee_role_clean"] = out["assignee_role"].apply(clean_nullable_str)
    valid_roles = set(crews_df["assignee_role"].dropna().astype(str))
    out["assignee_role_known"] = out["assignee_role_clean"].isin(valid_roles)
    out["is_open_or_active"] = ~out["status"].isin(["closed"])
    out["is_sla_urgent"] = out["is_open_or_active"] & (out["sla_hours_remaining"].fillna(999) <= 48)
    out["is_review_only_type"] = out["type"] == "illegal_connection_review"
    return out


def apply_scenario_c_overlay(
    metrics_df: pd.DataFrame,
    feed_status_payload: dict[str, Any],
    validator: Draft202012Validator,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Validate Scenario C feed JSON and attach stale/offline metadata without mutating values."""
    validator.validate(feed_status_payload)
    sensors_df = pd.DataFrame(feed_status_payload["sensors"])
    overlay_df = pd.DataFrame(feed_status_payload["dma_metric_overlay"])

    latest = (
        metrics_df.assign(_ts=pd.to_datetime(metrics_df["ts"], utc=True))
        .sort_values("_ts")
        .groupby("dma_id", as_index=False)
        .tail(1)
        .drop(columns=["_ts"])
        .copy()
    )
    latest["reading_ts"] = latest["ts"]
    merged = latest.merge(
        sensors_df[["dma_id", "sensor_id", "feed_status", "last_live_at"]],
        on="dma_id",
        how="left",
    ).merge(
        overlay_df.rename(columns={"ts": "overlay_applied_at", "data_quality_flags": "overlay_flags"}),
        on="dma_id",
        how="left",
    )
    merged["feed_status"] = merged["feed_status"].fillna("live")

    def _combine_flags(row: pd.Series) -> str:
        base = parse_quality_flags(row["data_quality_flags"])
        extra = row["overlay_flags"] if isinstance(row["overlay_flags"], list) else []
        merged_flags = list(dict.fromkeys([f for f in base if f != "ok"] + extra)) or base
        return "|".join(merged_flags)

    merged["original_quality_flags"] = merged["data_quality_flags"]
    merged["effective_quality_flags"] = merged.apply(_combine_flags, axis=1)
    merged["data_quality_flags"] = merged["effective_quality_flags"]
    merged["degraded_mode_active"] = merged["feed_status"].isin(["stale", "offline"])
    merged["is_stale_or_estimated"] = merged["data_quality_flags"].apply(
        lambda s: any(f in {"stale", "estimated", "interpolated"} for f in parse_quality_flags(s))
    )
    merged["confidence_cap"] = np.where(
        merged["feed_status"] == "offline", 0.30, np.where(merged["feed_status"] == "stale", 0.45, 0.90)
    )
    return merged.drop(columns=["overlay_flags"]), sensors_df


def apply_scenario_e_update(
    work_orders_df: pd.DataFrame,
    wo_update_payload: dict[str, Any],
    validator: Draft202012Validator,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Merge Scenario E partial work-order update while preserving owner and creating audit event."""
    validator.validate(wo_update_payload)
    wo_id = wo_update_payload["wo_id"]
    out = work_orders_df.copy()
    mask = out["wo_id"] == wo_id
    if not mask.any():
        raise ValueError(f"Scenario E work_order_update references unknown wo_id={wo_id}")
    prev_row = out.loc[mask].iloc[0].to_dict()
    for field in ("status", "closed_at", "resolution_code", "notes"):
        if field in wo_update_payload:
            out.loc[mask, field] = wo_update_payload[field]
    if "is_open_or_active" in out.columns:
        out["is_open_or_active"] = ~out["status"].isin(["closed"])
    if "is_sla_urgent" in out.columns and "sla_hours_remaining" in out.columns:
        out["is_sla_urgent"] = (~out["status"].isin(["closed"])) & (out["sla_hours_remaining"].fillna(999) <= 48)
    audit_event = {
        "wo_id": wo_id,
        "dma_id": prev_row["dma_id"],
        "preserved_assignee_role": clean_nullable_str(prev_row.get("assignee_role")),
        "previous_status": prev_row["status"],
        "new_status": wo_update_payload["status"],
        "closed_at": wo_update_payload.get("closed_at"),
        "resolution_code": wo_update_payload.get("resolution_code"),
        "notes": wo_update_payload.get("notes"),
    }
    return out, audit_event


def complete_holdout_injection(
    holdout_df: pd.DataFrame,
    baseline_metrics_df: pd.DataFrame,
) -> pd.DataFrame:
    """Complete partial rows from samples/holdout_injection.csv for offline self-testing."""
    latest = (
        baseline_metrics_df.assign(_ts=pd.to_datetime(baseline_metrics_df["ts"], utc=True))
        .sort_values("_ts")
        .groupby("dma_id", as_index=False)
        .tail(1)
        .set_index("dma_id")
    )
    completed_rows: list[dict[str, Any]] = []
    for _, row in holdout_df.iterrows():
        dma_id = row["dma_id"]
        ref = latest.loc[dma_id]
        new_nf = float(row["night_flow_kl_h"])
        old_nf = float(ref["night_flow_kl_h"])
        old_metered = float(ref["metered_consumption_kl"])
        old_inflow = float(ref["inflow_kl"])
        nf_delta = new_nf - old_nf
        # Keep metered consumption near baseline while reflecting persistent leakage over 14 equiv hours
        est_inflow = round(max(old_inflow + max(0.0, nf_delta) * 14.0, new_nf * 24.5), 2)
        completed_rows.append(
            {
                "dma_id": dma_id,
                "ts": row["ts"],
                "metered_consumption_kl": round(old_metered + max(0.0, nf_delta * 0.3), 2),
                "night_flow_kl_h": round(new_nf, 2),
                "inflow_kl": est_inflow,
                "data_quality_flags": "ok",
                "ground_truth_tag": clean_nullable_str(row.get("ground_truth_tag")),
                "notes_for_team_validation": clean_nullable_str(row.get("notes_for_team_validation")),
                "data_origin": "holdout_injection_completed",
            }
        )
    return enrich_metrics_frame(pd.DataFrame(completed_rows))

