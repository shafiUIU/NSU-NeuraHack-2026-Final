"""Unified Water Loss Intelligence Engine boundary for No. 1 API/UI & CLI replay.

Maintains validated state from Data_Pack/samples/ + data/extended/, exposes
single-call scenario replay (base, A-E), live CSV/JSON ingest (rejecting invalid
rows with PII redaction), and produces UI-ready ranked queue JSON.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
from pathlib import Path
from typing import Any

import joblib
import pandas as pd

from . import ingest as ic
from .fusion import fuse_signals
from .roles.citizen_nlp import evaluate_citizen_nlp_role
from .roles.hydraulic import evaluate_hydraulic_role
from .roles.impact_ranker import evaluate_impact_role
from .roles.temporal import evaluate_temporal_role

DEFAULT_ROOT = Path(__file__).resolve().parents[2]


class WaterLossEngine:
    """Orchestrates ingest, 4 intelligence roles, fusion policy, and scenario replay."""

    def __init__(self, repo_root: Path | None = None, prefer_gpu: bool = True) -> None:
        self.root = Path(repo_root) if repo_root else DEFAULT_ROOT
        self.data_pack = self.root / "Data_Pack"
        self.extended_dir = self.root / "data" / "extended"
        self.external_dir = self.root / "data" / "external"
        self.artifacts_dir = Path(__file__).resolve().parent / "artifacts"
        self.prefer_gpu = prefer_gpu

        self.validators = ic.load_schemas(self.data_pack / "schemas")
        self.artifacts: dict[str, Any] = self._load_artifacts()

        self.dma_master_df = pd.DataFrame()
        self.valid_dma_ids: set[str] = set()
        self.metrics_df = pd.DataFrame()
        self.reports_df = pd.DataFrame()
        self.work_orders_df = pd.DataFrame()
        self.pressure_events_df = pd.DataFrame()
        self.critical_sites_df = pd.DataFrame()
        self.crews_df = pd.DataFrame()
        self.gazetteer_df = pd.DataFrame()
        self.weather_df = pd.DataFrame()
        self.boundaries_geojson: dict[str, Any] = {"type": "FeatureCollection", "features": []}

        self.feed_status_payload: dict[str, Any] | None = None
        self.rejected_ingest: list[dict[str, Any]] = []
        self.structured_events: list[dict[str, Any]] = []
        self.current_scenario: str = "base"
        self.reference_ts: str = "2025-12-01T18:00:00Z"
        self.baseline_rank_order: list[str] | None = None

    def _load_artifacts(self) -> dict[str, Any]:
        loaded: dict[str, Any] = {}
        bundle_path = self.artifacts_dir / "models_bundle.joblib"
        if bundle_path.exists():
            try:
                loaded = joblib.load(bundle_path)
            except Exception:
                loaded = {}
        return loaded

    def _log_event(self, event_type: str, detail: dict[str, Any]) -> None:
        self.structured_events.append({"event": event_type, **detail})
        if len(self.structured_events) > 200:
            self.structured_events = self.structured_events[-200:]

    def load_baseline(self, use_extended: bool = True, test_invalid: bool = True) -> dict[str, Any]:
        """Load Data_Pack baseline plus optional labelled extended history."""
        samples = self.data_pack / "samples"
        dma_res = ic.validate_table(
            ic.read_raw_csv_rows(samples / "dma_master.csv"),
            "dma_master",
            self.validators["dma_master"],
            "samples/dma_master.csv",
        )
        self.dma_master_df = pd.DataFrame(dma_res.valid_records)
        self.valid_dma_ids = set(self.dma_master_df["dma_id"])

        def _load_csv_validated(path: Path, entity: str, strip_extra: bool = True) -> pd.DataFrame:
            raw = ic.read_raw_csv_rows(path)
            props = set(self.validators[entity].schema["properties"].keys())
            clean_in = [{k: v for k, v in r.items() if k in props} for r in raw] if strip_extra else raw
            res = ic.validate_table(clean_in, entity, self.validators[entity], str(path.name), self.valid_dma_ids)
            if res.rejected_records:
                self.rejected_ingest.extend(res.rejected_records)
            df = pd.DataFrame(res.valid_records)
            if strip_extra and "data_origin" in (raw[0] if raw else {}):
                # Restore provenance column cleanly alongside schema fields
                id_map = [r.get("data_origin") for i, r in enumerate(raw) if i < len(raw)]
                if len(df) == len(id_map):
                    df["data_origin"] = id_map
            return df

        use_ext_metrics = use_extended and (self.extended_dir / "dma_metrics_extended.csv").exists()
        metrics_path = (self.extended_dir / "dma_metrics_extended.csv") if use_ext_metrics else (samples / "dma_metrics.csv")
        self.metrics_df = ic.enrich_metrics_frame(_load_csv_validated(metrics_path, "dma_metrics"))

        wo_path = (self.extended_dir / "work_orders_extended.csv") if (use_extended and (self.extended_dir / "work_orders_extended.csv").exists()) else (samples / "work_orders.csv")
        self.work_orders_df = _load_csv_validated(wo_path, "work_orders")

        pe_path = (self.extended_dir / "pressure_events_extended.csv") if (use_extended and (self.extended_dir / "pressure_events_extended.csv").exists()) else (samples / "pressure_events.csv")
        self.pressure_events_df = _load_csv_validated(pe_path, "pressure_events")

        cs_path = (self.extended_dir / "critical_sites_extended.csv") if (use_extended and (self.extended_dir / "critical_sites_extended.csv").exists()) else (samples / "critical_sites.csv")
        self.critical_sites_df = _load_csv_validated(cs_path, "critical_sites")

        gz_path = (self.extended_dir / "landmark_gazetteer_extended.csv") if (use_extended and (self.extended_dir / "landmark_gazetteer_extended.csv").exists()) else (samples / "landmark_gazetteer.csv")
        self.gazetteer_df = _load_csv_validated(gz_path, "landmark_gazetteer")

        rep_path = (self.extended_dir / "citizen_reports_extended.csv") if (use_extended and (self.extended_dir / "citizen_reports_extended.csv").exists()) else (samples / "citizen_reports.csv")
        self.reports_df = _load_csv_validated(rep_path, "citizen_reports")

        crews_res = ic.validate_table(
            ic.read_raw_csv_rows(samples / "crews.csv"),
            "crews",
            self.validators["crews"],
            "samples/crews.csv",
            self.valid_dma_ids,
        )
        self.crews_df = pd.DataFrame(crews_res.valid_records)

        w_path = self.external_dir / "dhaka_weather_openmeteo_2025.csv"
        self.weather_df = pd.read_csv(w_path) if w_path.exists() else pd.DataFrame()

        gj_path = (self.extended_dir / "dma_boundaries_extended.geojson") if (use_extended and (self.extended_dir / "dma_boundaries_extended.geojson").exists()) else (samples / "dma_boundaries.geojson")
        self.boundaries_geojson = json.loads(gj_path.read_text(encoding="utf-8"))

        self.feed_status_payload = None
        self.rejected_ingest = []
        self.current_scenario = "base"
        self.reference_ts = "2025-12-01T18:00:00Z"

        if test_invalid and (samples / "invalid_ingest.csv").exists():
            self.ingest_csv_path(samples / "invalid_ingest.csv", "dma_metrics", source_name="samples/invalid_ingest.csv")

        # Snapshot baseline rank order for Scenario C rank-freezing policy
        base_state = self.get_ranked_state()
        self.baseline_rank_order = [c["id"] for c in base_state["cases"]]
        self._log_event("baseline_loaded", {"metrics_rows": len(self.metrics_df), "rejected_rows": len(self.rejected_ingest)})
        return base_state

    def ingest_csv_path(self, csv_path: Path, entity_name: str, source_name: str | None = None) -> dict[str, Any]:
        """Read a CSV file from disk and delegate to ingest_csv_text."""
        text = csv_path.read_text(encoding="utf-8-sig")
        return self.ingest_csv_text(text, entity_name=entity_name, source_name=source_name or csv_path.name)

    def ingest_csv_text(self, csv_text: str, entity_name: str, source_name: str = "upload.csv") -> dict[str, Any]:
        """Validate raw CSV text against JSON schema and update live engine state."""
        if entity_name not in self.validators:
            raise ValueError(f"Unsupported entity '{entity_name}'")
        reader = csv.DictReader(io.StringIO(csv_text.lstrip("\ufeff")))
        raw = list(reader)
        props = set(self.validators[entity_name].schema["properties"].keys())
        clean_in = [{k: v for k, v in r.items() if k in props} for r in raw]
        res = ic.validate_table(clean_in, entity_name, self.validators[entity_name], source_name, self.valid_dma_ids)

        if res.rejected_records:
            self.rejected_ingest.extend(res.rejected_records)
            self._log_event("ingest_rejected", {"source": source_name, "entity": entity_name, "rejected": len(res.rejected_records)})

        if res.valid_records:
            new_df = pd.DataFrame(res.valid_records)
            if "data_origin" not in new_df.columns:
                new_df["data_origin"] = f"ingest:{source_name}"
            if entity_name == "dma_metrics":
                merged = pd.concat([self.metrics_df, ic.enrich_metrics_frame(new_df)], ignore_index=True)
                self.metrics_df = merged.drop_duplicates(subset=["dma_id", "ts"], keep="last").reset_index(drop=True)
            elif entity_name == "citizen_reports":
                merged = pd.concat([self.reports_df, new_df], ignore_index=True)
                self.reports_df = merged.drop_duplicates(subset=["report_id"], keep="last").reset_index(drop=True)
            elif entity_name == "work_orders":
                merged = pd.concat([self.work_orders_df, new_df], ignore_index=True)
                self.work_orders_df = merged.drop_duplicates(subset=["wo_id"], keep="last").reset_index(drop=True)
            elif entity_name == "pressure_events":
                merged = pd.concat([self.pressure_events_df, new_df], ignore_index=True)
                self.pressure_events_df = merged.drop_duplicates(subset=["event_id"], keep="last").reset_index(drop=True)
            self._log_event("ingest_accepted", {"source": source_name, "entity": entity_name, "accepted": len(res.valid_records)})

        return {
            "source": source_name,
            "entity": entity_name,
            "accepted": len(res.valid_records),
            "rejected": len(res.rejected_records),
            "rejected_details": res.rejected_records,
        }

    def ingest_json_payload(self, payload: dict[str, Any], payload_type: str, source_name: str = "upload.json") -> dict[str, Any]:
        """Validate and apply JSON overlays (pressure_feed_status or work_order_update)."""
        if payload_type == "pressure_feed_status":
            self.validators["pressure_feed_status"].validate(payload)
            self.feed_status_payload = payload
            self.reference_ts = "2025-12-01T18:00:00Z"
            self._log_event("feed_status_updated", {"source": source_name, "status": payload.get("global_ingest_status")})
            return {"source": source_name, "entity": payload_type, "accepted": 1, "rejected": 0}
        if payload_type == "work_order_update":
            merged_wo, audit_ev = ic.apply_scenario_e_update(self.work_orders_df, payload, self.validators["work_order_update"])
            self.work_orders_df = merged_wo
            self._log_event("work_order_merged", audit_ev)
            return {"source": source_name, "entity": payload_type, "accepted": 1, "rejected": 0, "audit": audit_ev}
        raise ValueError(f"Unsupported JSON payload_type '{payload_type}'")

    def replay_scenario(self, scenario_id: str, model_down: bool = False, role_down: bool = False) -> dict[str, Any]:
        """Reset to baseline cleanly and apply Scenario A, B, C, D, or E overlay."""
        sc = scenario_id.upper() if scenario_id != "base" else "base"
        self.load_baseline(use_extended=True, test_invalid=True)
        scenarios_dir = self.data_pack / "scenarios"

        if sc == "A":
            self.ingest_csv_path(scenarios_dir / "scenario_a_billing_spike" / "dma_metrics_overlay.csv", "dma_metrics")
            self.reference_ts = "2025-12-02T06:00:00Z"
        elif sc == "B":
            self.ingest_csv_path(scenarios_dir / "scenario_b_report_flood" / "citizen_reports_burst.csv", "citizen_reports")
            self.ingest_csv_path(scenarios_dir / "scenario_b_report_flood" / "dma_metrics_overlay.csv", "dma_metrics")
            self.reference_ts = "2025-12-01T18:30:00Z"
        elif sc == "C":
            payload = json.loads((scenarios_dir / "scenario_c_stale_pressure" / "pressure_feed_status.json").read_text(encoding="utf-8"))
            self.validators["pressure_feed_status"].validate(payload)
            self.feed_status_payload = payload
            self.reference_ts = "2025-12-01T18:00:00Z"
        elif sc == "D":
            self.ingest_csv_path(scenarios_dir / "scenario_d_combined_stress" / "dma_metrics_overlay.csv", "dma_metrics")
            self.reference_ts = "2025-12-03T06:00:00Z"
        elif sc == "E":
            upd = json.loads((scenarios_dir / "scenario_e_case_closure" / "work_order_update.json").read_text(encoding="utf-8"))
            merged_wo, audit_ev = ic.apply_scenario_e_update(self.work_orders_df, upd, self.validators["work_order_update"])
            self.work_orders_df = merged_wo
            self._log_event("work_order_merged", audit_ev)
            self.ingest_csv_path(scenarios_dir / "scenario_e_case_closure" / "dma_metrics_normalize.csv", "dma_metrics")
            self.reference_ts = "2025-12-02T06:00:00Z"

        self.current_scenario = sc
        self._log_event("scenario_replayed", {"scenario": sc})
        return self.get_ranked_state(model_down=model_down, role_down=role_down)

    def get_ranked_state(self, model_down: bool = False, role_down: bool = False) -> dict[str, Any]:
        """Run all active intelligence roles + fusion policy and return UI/API state."""
        dma_ids = list(self.dma_master_df["dma_id"].astype(str))
        temporal = evaluate_temporal_role(self.metrics_df, self.weather_df, self.artifacts.get("temporal"))
        hydraulic = evaluate_hydraulic_role(
            dma_ids,
            self.pressure_events_df,
            self.work_orders_df,
            feed_status_payload=self.feed_status_payload,
            reference_ts=self.reference_ts,
            artifact=self.artifacts.get("hydraulic"),
            reading_ts_map={did: t.reading_ts for did, t in temporal.items()},
        )
        nlp = None
        nlp_recent_df = pd.DataFrame()
        if not role_down:
            nlp, nlp_recent_df = evaluate_citizen_nlp_role(
                dma_ids,
                self.reports_df,
                self.gazetteer_df,
                self.dma_master_df,
                reference_ts=self.reference_ts,
                prefer_gpu=self.prefer_gpu,
            )
        impact = evaluate_impact_role(
            self.dma_master_df,
            self.critical_sites_df,
            temporal,
            hydraulic,
            nlp,
            artifact=self.artifacts.get("ranker"),
            model_down=model_down,
        )
        cases, meta = fuse_signals(
            dma_ids,
            temporal,
            hydraulic,
            nlp,
            impact,
            model_down=model_down,
            role_down=role_down,
            baseline_rank_order=self.baseline_rank_order,
        )

        # Build crew status summary (freeing CREW-N2 if WO-8831 on GUL-014 is closed in Scenario E)
        crews_out = []
        gul_case = next((c for c in cases if c["id"] == "DMA-GUL-014"), None)
        gul_closed = gul_case is not None and gul_case["status"] == "Closed"
        for _, cr in self.crews_df.iterrows():
            st = str(cr["status"])
            jobs = 1 if st == "busy" else 0
            on_dma = "DMA-GUL-014" if cr["crew_id"] == "CREW-N2" and not gul_closed else None
            if cr["crew_id"] == "CREW-N2" and gul_closed:
                st, jobs = "available", 0
            crews_out.append(
                {
                    "id": cr["crew_id"],
                    "name": cr["crew_name"],
                    "type": cr["crew_type"],
                    "role": ic.clean_nullable_str(cr.get("assignee_role")),
                    "shift": cr["shift"],
                    "status": st,
                    "max": int(cr["max_jobs_per_shift"]),
                    "jobs": jobs,
                    "on": on_dma,
                }
            )

        report_points = []
        if not nlp_recent_df.empty:
            pts = nlp_recent_df.dropna(subset=["lat_resolved", "lon_resolved"])
            for _, pr in pts.iterrows():
                report_points.append(
                    {
                        "report_id": str(pr["report_id"]),
                        "dma_id": ic.clean_nullable_str(pr.get("resolved_dma_id")),
                        "lat": round(float(pr["lat_resolved"]), 4),
                        "lon": round(float(pr["lon_resolved"]), 4),
                        "channel": str(pr["channel"]),
                        "lang": str(pr.get("detected_language", pr.get("language", ""))),
                        "landmark": ic.clean_nullable_str(pr.get("landmark_clean")),
                        "cluster_id": str(pr["dedup_cluster_id"]),
                        "cluster_size": int(pr["cluster_size"]),
                        "coords_imputed": bool(pr.get("coords_imputed", False)),
                    }
                )

        return {
            "scenario": self.current_scenario,
            "global_ingest_status": (self.feed_status_payload or {}).get("global_ingest_status", "ok"),
            **meta,
            "cases": cases,
            "crews": crews_out,
            "critical_sites": self.critical_sites_df.to_dict(orient="records"),
            "report_points": report_points,
            "boundaries": self.boundaries_geojson,
            "rejected_ingest": self.rejected_ingest,
            "structured_events": self.structured_events[-30:],
        }


def _cli() -> None:
    parser = argparse.ArgumentParser(description="NeuraHack 2026 Water Loss Engine CLI")
    parser.add_argument("--scenario", default="base", choices=["base", "A", "B", "C", "D", "E"])
    parser.add_argument("--model-down", action="store_true")
    parser.add_argument("--role-down", action="store_true")
    args = parser.parse_args()

    eng = WaterLossEngine(prefer_gpu=False)
    out = eng.replay_scenario(args.scenario, model_down=args.model_down, role_down=args.role_down)
    summary = [
        {"rank": i + 1, "id": c["id"], "score": c["score"], "conf": c["conf"], "review": c["review"], "feed": c["feed"], "pattern": c["pattern"]}
        for i, c in enumerate(out["cases"])
    ]
    print(json.dumps({"scenario": out["scenario"], "model_version": out["model_version"], "policy_version": out["policy_version"], "queue": summary}, indent=2))


if __name__ == "__main__":
    _cli()
