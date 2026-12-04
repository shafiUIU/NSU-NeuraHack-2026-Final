"""End-to-end API tests covering Scenarios B/C, invalid CSV upload rejection, case persistence, and DB outage fallback."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import os

# Isolate test SQLite DB cleanly in temporary storage
_TMP_DB = Path(tempfile.gettempdir()) / "waterloss_test_api.sqlite"
if _TMP_DB.exists():
    _TMP_DB.unlink()
os.environ["WATERLOSS_DB_PATH"] = str(_TMP_DB)

from backend.app.main import app  # noqa: E402


def test_api_health_state_and_scenarios() -> None:
    with TestClient(app) as client:
        h = client.get("/health")
        assert h.status_code == 200
        assert h.json()["engine_loaded"] is True

        st = client.get("/api/state").json()
        assert len(st["cases"]) == 8
        assert len(st["boundaries"]["features"]) == 8
        assert len(st["rejected_ingest"]) == 6

        sb = client.post("/api/scenarios/B/replay")
        assert sb.status_code == 200
        sb_json = sb.json()
        dhn = next(c for c in sb_json["cases"] if c["id"] == "DMA-DHN-003")
        assert "verify-first" in dhn["pattern"].lower()
        assert dhn["review"] is True
        # Ensure geocoded citizen report markers are exposed cleanly without free text
        assert len(sb_json["report_points"]) >= 10
        assert all("text" not in rp and "lat" in rp and "lon" in rp for rp in sb_json["report_points"])

        # Verify live JSON upload endpoint (/api/ingest/json) with Scenario C payload
        import json as _json
        scen_c_json = _json.loads((REPO_ROOT / "Data_Pack" / "scenarios" / "scenario_c_stale_pressure" / "pressure_feed_status.json").read_text(encoding="utf-8"))
        j_resp = client.post("/api/ingest/json", json={"payload_type": "pressure_feed_status", "payload": scen_c_json, "source_name": "pressure_feed_status.json"})
        assert j_resp.status_code == 200
        assert j_resp.json()["state"]["degraded_mode"] is True

        sc = client.post("/api/scenarios/C/replay")
        assert sc.status_code == 200
        assert sc.json()["degraded_mode"] is True


def test_api_live_csv_upload_rejects_invalid_ingest() -> None:
    bad_path = REPO_ROOT / "Data_Pack" / "samples" / "invalid_ingest.csv"
    with TestClient(app) as client:
        with bad_path.open("rb") as f:
            resp = client.post(
                "/api/ingest/csv",
                files={"file": ("invalid_ingest.csv", f, "text/csv")},
                data={"entity_name": "dma_metrics"},
            )
        assert resp.status_code == 200
        body = resp.json()
        assert body["ingest"]["accepted"] == 0
        assert body["ingest"]["rejected"] == 6


def test_api_case_workflow_and_db_outage_fallback() -> None:
    with TestClient(app) as client:
        client.post("/api/scenarios/base/replay")
        r1 = client.post("/api/cases/DMA-GUL-014/assign", json={"crew": "CREW-N1 (Night Acoustic Crew 1)", "actor": "Coordinator"})
        assert r1.status_code == 200
        gul = next(c for c in r1.json()["cases"] if c["id"] == "DMA-GUL-014")
        assert gul["status"] == "Assigned"
        assert gul["owner"] == "CREW-N1 (Night Acoustic Crew 1)"

        # Export audit JSON
        aud = client.get("/api/cases/DMA-GUL-014/audit")
        assert aud.status_code == 200
        assert any("Assigned to CREW-N1" in x["action"] for x in aud.json()["audit_log"])

        # Simulate SQLite DB down -> /api/state serves cached read-only 200; mutations fail safely 503
        res_on = client.post("/api/resilience", json={"db_down": True})
        assert res_on.status_code == 200
        assert res_on.json()["db_degraded"] is True
        assert res_on.json()["read_only"] is True

        blocked = client.post("/api/cases/DMA-GUL-014/ack", json={"actor": "Crew lead"})
        assert blocked.status_code == 503

        # Restore DB & verify metrics
        client.post("/api/resilience", json={"db_down": False})
        m = client.get("/metrics")
        assert m.status_code == 200
        assert m.json()["requests_total"] >= 4

        # Verify crew constraints: off-shift crew blocked (409), CREW-N2 freed on reassignment, capacity enforced
        st_now = client.get("/api/state").json()
        n1 = next(cr for cr in st_now["crews"] if cr["id"] == "CREW-N1")
        n2 = next(cr for cr in st_now["crews"] if cr["id"] == "CREW-N2")
        assert n1["jobs"] == 1 and n1["status"] == "available"
        assert n2["jobs"] == 0 and n2["status"] == "available"

        off = client.post("/api/cases/DMA-MDP-007/assign", json={"crew": "CREW-D1 (Day Acoustic Crew 1)", "actor": "Coordinator"})
        assert off.status_code == 409

        # Fill CREW-N1 second slot cleanly, then confirm 3rd assignment is blocked by capacity (409)
        r2 = client.post("/api/cases/DMA-MDP-007/assign", json={"crew": "CREW-N1 (Night Acoustic Crew 1)", "actor": "Coordinator"})
        assert r2.status_code == 200
        assert next(cr for cr in r2.json()["crews"] if cr["id"] == "CREW-N1")["status"] == "busy"
        cap = client.post("/api/cases/DMA-BRD-005/assign", json={"crew": "CREW-N1 (Night Acoustic Crew 1)", "actor": "Coordinator"})
        assert cap.status_code == 409

        # Block excavation crew on verify-first Scenario B case (409)
        client.post("/api/scenarios/B/replay")
        exc_blk = client.post("/api/cases/DMA-DHN-003/assign", json={"crew": "CREW-N2 (Night Repair Crew 1)", "actor": "Coordinator"})
        assert exc_blk.status_code == 409
        client.post("/api/scenarios/base/replay")
