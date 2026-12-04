"""Automated tests for schema validation, quirk handling, PII redaction, and invalid_ingest rejection."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.engine import ingest as ic

DATA_PACK = REPO_ROOT / "Data_Pack"


def test_all_starter_samples_validate_cleanly() -> None:
    validators = ic.load_schemas(DATA_PACK / "schemas")
    dma_res = ic.validate_table(
        ic.read_raw_csv_rows(DATA_PACK / "samples" / "dma_master.csv"),
        "dma_master",
        validators["dma_master"],
        "samples/dma_master.csv",
    )
    assert len(dma_res.valid_records) == 8
    assert len(dma_res.rejected_records) == 0
    valid_ids = {r["dma_id"] for r in dma_res.valid_records}

    for fname, ename in [
        ("samples/dma_metrics.csv", "dma_metrics"),
        ("samples/citizen_reports.csv", "citizen_reports"),
        ("samples/work_orders.csv", "work_orders"),
        ("samples/pressure_events.csv", "pressure_events"),
        ("samples/critical_sites.csv", "critical_sites"),
        ("samples/crews.csv", "crews"),
        ("samples/landmark_gazetteer.csv", "landmark_gazetteer"),
    ]:
        out = ic.validate_table(ic.read_raw_csv_rows(DATA_PACK / fname), ename, validators[ename], fname, valid_ids)
        assert len(out.rejected_records) == 0, f"Unexpected error in {fname}: {out.rejected_records}"


def test_invalid_ingest_rows_all_rejected_and_logged() -> None:
    validators = ic.load_schemas(DATA_PACK / "schemas")
    dma_res = ic.validate_table(
        ic.read_raw_csv_rows(DATA_PACK / "samples" / "dma_master.csv"),
        "dma_master",
        validators["dma_master"],
        "samples/dma_master.csv",
    )
    valid_ids = {r["dma_id"] for r in dma_res.valid_records}
    raw_bad = ic.read_raw_csv_rows(DATA_PACK / "samples" / "invalid_ingest.csv")
    out = ic.validate_table(raw_bad, "dma_metrics", validators["dma_metrics"], "samples/invalid_ingest.csv", valid_ids)
    assert len(out.valid_records) == 0
    assert len(out.rejected_records) == 6


def test_pii_redaction_on_rejected_citizen_report() -> None:
    validators = ic.load_schemas(DATA_PACK / "schemas")
    bad_reports = [
        {
            "report_id": "RPT-BAD-1",
            "ts": "bad-ts",
            "channel": "call_center",
            "text": "Call me at 01712345678 or user@example.com in Mirpur",
            "language": "en",
        }
    ]
    out = ic.validate_table(bad_reports, "citizen_reports", validators["citizen_reports"], "unit_test")
    assert len(out.rejected_records) == 1
    payload = out.rejected_records[0]["raw_payload_json"]
    assert "01712345678" not in payload
    assert "user@example.com" not in payload
    assert "[REDACTED_TEXT" in payload


def test_work_orders_null_assignee_and_scenario_e_preserve() -> None:
    validators = ic.load_schemas(DATA_PACK / "schemas")
    wo_raw = ic.read_raw_csv_rows(DATA_PACK / "samples" / "work_orders.csv")
    wo_res = ic.validate_table(wo_raw, "work_orders", validators["work_orders"], "samples/work_orders.csv")
    wo_df = pd.DataFrame(wo_res.valid_records)
    assert pd.isna(wo_df.loc[wo_df["wo_id"] == "WO-9100", "assignee_role"].iloc[0])

    upd = json.loads(
        (DATA_PACK / "scenarios" / "scenario_e_case_closure" / "work_order_update.json").read_text(encoding="utf-8")
    )
    merged, audit = ic.apply_scenario_e_update(wo_df, upd, validators["work_order_update"])
    row_8831 = merged[merged["wo_id"] == "WO-8831"].iloc[0]
    assert row_8831["status"] == "closed"
    assert row_8831["assignee_role"] == "crew_lead_night"
    assert audit["preserved_assignee_role"] == "crew_lead_night"
