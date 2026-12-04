"""FastAPI server exposing the Sosta WASA by ResooL UI, intelligence API, ingest & observability."""

from __future__ import annotations

import json
import logging
import os
import re
import time
from collections import deque
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

from ..engine.service import WaterLossEngine
from .db import CaseStore, DatabaseUnavailableError

REPO_ROOT = Path(__file__).resolve().parents[2]
UI_PATH = REPO_ROOT / "Sosta WASA by ResooL.html"
DB_PATH = Path(os.getenv("WATERLOSS_DB_PATH", str(REPO_ROOT / "data" / "app_state.sqlite")))
PREFER_GPU = os.getenv("WATERLOSS_PREFER_GPU", "0") == "1"

_PHONE_RE = re.compile(r"(?:\+?880?|0)1[3-9]\d{8}")
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def _redact(text: str) -> str:
    return _EMAIL_RE.sub("[REDACTED_EMAIL]", _PHONE_RE.sub("[REDACTED_PHONE]", text))


class RuntimeMetrics:
    """Lightweight in-memory telemetry & PII-redacted structured log ring buffer."""

    def __init__(self) -> None:
        self.started_at = time.time()
        self.requests_total = 0
        self.errors_total = 0
        self.ingest_accepted_total = 0
        self.ingest_rejected_total = 0
        self.case_transitions_total = 0
        self.latencies_ms: deque[float] = deque(maxlen=500)
        self.logs: deque[dict[str, Any]] = deque(maxlen=80)

    def record_request(self, method: str, path: str, status: int, latency_ms: float) -> None:
        self.requests_total += 1
        if status >= 500:
            self.errors_total += 1
        self.latencies_ms.append(round(latency_ms, 2))
        self.add_log("http_request", {"method": method, "path": path, "status": status, "latency_ms": round(latency_ms, 2)})

    def add_log(self, event: str, fields: dict[str, Any]) -> None:
        safe_fields = {
            k: _redact(v) if isinstance(v, str) else v
            for k, v in fields.items()
        }
        entry = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "event": event, **safe_fields}
        self.logs.append(entry)
        logger.info(json.dumps(entry, ensure_ascii=False))

    def snapshot(self) -> dict[str, Any]:
        arr = np.array(self.latencies_ms, dtype=float) if self.latencies_ms else np.array([0.0])
        return {
            "uptime_s": round(time.time() - self.started_at, 1),
            "requests_total": self.requests_total,
            "errors_total": self.errors_total,
            "ingest_accepted_total": self.ingest_accepted_total,
            "ingest_rejected_total": self.ingest_rejected_total,
            "case_transitions_total": self.case_transitions_total,
            "latency_ms_avg": round(float(arr.mean()), 2),
            "latency_ms_p50": round(float(np.percentile(arr, 50)), 2),
            "latency_ms_p95": round(float(np.percentile(arr, 95)), 2),
            "recent_logs": list(self.logs)[-20:],
        }


logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger("water_loss_command")


class AppRuntime:
    def __init__(self) -> None:
        self.engine = WaterLossEngine(REPO_ROOT, prefer_gpu=PREFER_GPU)
        self.store = CaseStore(DB_PATH)
        self.metrics = RuntimeMetrics()
        self.model_down = False
        self.role_down = False
        self.cached_state: dict[str, Any] | None = None
        self.recompute_cache()

    def recompute_cache(self) -> dict[str, Any]:
        """Re-run Roles 1-4 + Fusion only when scenario/ingest/resilience state changes."""
        if self.engine.dma_master_df.empty:
            self.engine.load_baseline(use_extended=True, test_invalid=True)
            self.metrics.ingest_rejected_total += len(self.engine.rejected_ingest)
        self.cached_state = self.engine.get_ranked_state(model_down=self.model_down, role_down=self.role_down)
        return self.cached_state

    def merged_state(self) -> dict[str, Any]:
        """Merge fast cached engine outputs with persisted SQLite case workflow state."""
        if self.cached_state is None:
            self.recompute_cache()
        base = json.loads(json.dumps(self.cached_state))
        scen = base["scenario"]
        db_degraded = False

        try:
            overrides, audits = self.store.get_scenario_state(scen)
        except DatabaseUnavailableError:
            db_degraded = True
            overrides, audits = {}, {}
            self.metrics.add_log("db_fallback_served", {"scenario": scen, "mode": "cached_read_only"})

        crews = base["crews"]
        crew_jobs: dict[str, list[str]] = {cr["id"]: [] for cr in crews}
        for c in base["cases"]:
            did = c["id"]
            if did in overrides:
                ov = overrides[did]
                c["owner"] = ov["owner"]
                c["status"] = ov["status"]
                if ov["status"] in {"Closed", "False positive"}:
                    c["review"] = False
            if did in audits:
                c["log"] = c["log"] + audits[did]

            if c["status"] in {"Closed", "False positive"}:
                continue
            assigned_crew_id = c["owner"].split(" (")[0].strip() if " (" in c["owner"] else None
            if assigned_crew_id and assigned_crew_id in crew_jobs:
                crew_jobs[assigned_crew_id].append(did)
            elif did not in overrides:
                # Retain un-overridden baseline crew linkage (e.g. CREW-N2 on open WO-8831)
                for cr in crews:
                    if cr.get("on") == did:
                        crew_jobs[cr["id"]].append(did)

        for cr in crews:
            if cr["status"] == "off_shift":
                cr["jobs"] = 0
                cr["on"] = None
                continue
            active_dids = list(dict.fromkeys(crew_jobs.get(cr["id"], [])))
            cr["jobs"] = len(active_dids)
            cr["on"] = ", ".join(active_dids) if active_dids else None
            cr["status"] = "busy" if cr["jobs"] >= cr["max"] else "available"

        if not base.get("degraded_mode"):
            base["cases"].sort(key=lambda x: (x["status"] in {"Closed", "False positive"}, -x["score"], x["id"]))

        base["db_down"] = self.store.simulated_down
        base["db_degraded"] = db_degraded
        base["read_only"] = db_degraded
        return base


runtime: AppRuntime | None = None


@asynccontextmanager
async def lifespan(_app: FastAPI):
    global runtime
    runtime = AppRuntime()
    runtime.metrics.add_log(
        "app_started",
        {
            "model_version": runtime.cached_state["model_version"],
            "policy_version": runtime.cached_state["policy_version"],
            "prefer_gpu": PREFER_GPU,
        },
    )
    yield


app = FastAPI(title="Sosta WASA by ResooL — Water Loss & Leak Prioritization API", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def _observe_http(request: Request, call_next):
    t0 = time.perf_counter()
    response = await call_next(request)
    if runtime is not None and request.url.path != "/metrics":
        runtime.metrics.record_request(request.method, request.url.path, response.status_code, (time.perf_counter() - t0) * 1000.0)
    return response


class AssignReq(BaseModel):
    crew: str = Field(..., min_length=1, max_length=120)
    actor: str = Field(default="Coordinator", max_length=64)


class ActorReq(BaseModel):
    actor: str = Field(default="Coordinator", max_length=64)


class CloseReq(BaseModel):
    resolution_code: str = Field(..., min_length=1, max_length=64)
    notes: str = Field(default="", max_length=240)
    actor: str = Field(default="Crew lead", max_length=64)


class FalsePositiveReq(BaseModel):
    reason: str = Field(..., min_length=1, max_length=120)
    actor: str = Field(default="NRW analyst", max_length=64)


class ResilienceReq(BaseModel):
    model_down: bool | None = None
    role_down: bool | None = None
    db_down: bool | None = None


class RawCsvIngestReq(BaseModel):
    entity_name: str = Field(..., pattern="^(dma_metrics|citizen_reports|work_orders|pressure_events)$")
    csv_text: str = Field(..., min_length=1)
    source_name: str = Field(default="api_upload.csv", max_length=120)


class JsonIngestReq(BaseModel):
    payload_type: str = Field(..., pattern="^(pressure_feed_status|work_order_update)$")
    payload: dict[str, Any]
    source_name: str = Field(default="api_upload.json", max_length=120)


@app.get("/", response_class=HTMLResponse)
def serve_ui() -> HTMLResponse:
    if not UI_PATH.exists():
        raise HTTPException(status_code=404, detail="Operator UI file missing")
    return HTMLResponse(UI_PATH.read_text(encoding="utf-8"))


@app.get("/health")
def health() -> dict[str, Any]:
    assert runtime is not None
    state = runtime.cached_state or {}
    return {
        "status": "degraded" if (runtime.store.simulated_down or state.get("degraded_mode")) else "ok",
        "engine_loaded": not runtime.engine.dma_master_df.empty,
        "db_status": "degraded_cached" if runtime.store.simulated_down else "ok",
        "model_version": state.get("model_version"),
        "policy_version": state.get("policy_version"),
        "scenario": state.get("scenario"),
    }


@app.get("/metrics")
def metrics() -> dict[str, Any]:
    assert runtime is not None
    state = runtime.cached_state or {}
    return {
        **runtime.metrics.snapshot(),
        "model_down": runtime.model_down,
        "role_down": runtime.role_down,
        "db_down": runtime.store.simulated_down,
        "degraded_mode": bool(state.get("degraded_mode")),
    }


@app.get("/api/state")
def get_state() -> dict[str, Any]:
    assert runtime is not None
    return runtime.merged_state()


@app.post("/api/scenarios/{scenario_id}/replay")
def replay_scenario(scenario_id: str) -> dict[str, Any]:
    assert runtime is not None
    valid = {"base", "A", "B", "C", "D", "E"}
    norm = "base" if scenario_id.lower() == "base" else scenario_id.upper()
    if norm not in valid:
        raise HTTPException(status_code=400, detail=f"Unknown scenario '{scenario_id}'")
    runtime.engine.replay_scenario(norm, model_down=runtime.model_down, role_down=runtime.role_down)
    try:
        runtime.store.clear_scenario(norm)
    except DatabaseUnavailableError:
        pass
    runtime.recompute_cache()
    runtime.metrics.add_log("scenario_replayed", {"scenario": norm})
    return runtime.merged_state()


@app.post("/api/ingest/csv")
async def ingest_csv_upload(
    file: UploadFile = File(...),
    entity_name: str = Form("dma_metrics"),
) -> dict[str, Any]:
    assert runtime is not None
    raw_bytes = await file.read()
    try:
        text = raw_bytes.decode("utf-8-sig")
        result = runtime.engine.ingest_csv_text(text, entity_name=entity_name, source_name=file.filename or "upload.csv")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    runtime.metrics.ingest_accepted_total += int(result["accepted"])
    runtime.metrics.ingest_rejected_total += int(result["rejected"])
    runtime.recompute_cache()
    runtime.metrics.add_log("csv_ingested", {"source": result["source"], "accepted": result["accepted"], "rejected": result["rejected"]})
    return {"ingest": result, "state": runtime.merged_state()}


@app.post("/api/ingest/csv_text")
def ingest_csv_body(req: RawCsvIngestReq) -> dict[str, Any]:
    assert runtime is not None
    result = runtime.engine.ingest_csv_text(req.csv_text, entity_name=req.entity_name, source_name=req.source_name)
    runtime.metrics.ingest_accepted_total += int(result["accepted"])
    runtime.metrics.ingest_rejected_total += int(result["rejected"])
    runtime.recompute_cache()
    runtime.metrics.add_log("csv_ingested", {"source": result["source"], "accepted": result["accepted"], "rejected": result["rejected"]})
    return {"ingest": result, "state": runtime.merged_state()}


@app.post("/api/ingest/json")
def ingest_json_body(req: JsonIngestReq) -> dict[str, Any]:
    assert runtime is not None
    try:
        result = runtime.engine.ingest_json_payload(req.payload, payload_type=req.payload_type, source_name=req.source_name)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    runtime.metrics.ingest_accepted_total += int(result["accepted"])
    runtime.recompute_cache()
    runtime.metrics.add_log("json_ingested", {"source": req.source_name, "type": req.payload_type})
    return {"ingest": result, "state": runtime.merged_state()}


@app.post("/api/resilience")
def set_resilience(req: ResilienceReq) -> dict[str, Any]:
    assert runtime is not None
    if req.model_down is not None:
        runtime.model_down = req.model_down
    if req.role_down is not None:
        runtime.role_down = req.role_down
    if req.db_down is not None:
        runtime.store.simulated_down = req.db_down
    runtime.recompute_cache()
    runtime.metrics.add_log(
        "resilience_updated",
        {"model_down": runtime.model_down, "role_down": runtime.role_down, "db_down": runtime.store.simulated_down},
    )
    return runtime.merged_state()


def _find_case(state: dict[str, Any], dma_id: str) -> dict[str, Any]:
    case = next((c for c in state["cases"] if c["id"] == dma_id), None)
    if case is None:
        raise HTTPException(status_code=404, detail=f"Unknown DMA '{dma_id}'")
    return case


def _validate_crew_assignment(case: dict[str, Any], crews: list[dict[str, Any]], crew_label: str) -> str | None:
    """Enforce crew shift, slot-capacity, status, and verify-first guardrails."""
    if case["status"] in {"Closed", "False positive"}:
        return f"Status constraint: case {case['id']} is already '{case['status']}' and cannot be reassigned."
    crew_id = crew_label.split(" (")[0].strip()
    cr = next((x for x in crews if x["id"] == crew_id), None)
    if cr is None:
        return f"Unknown crew '{crew_label}'."
    if cr["status"] == "off_shift":
        return f"Shift constraint: {cr['id']} ({cr['name']}) is off shift ({cr['shift']} shift). Select an active night crew."
    if case["owner"].startswith(f"{cr['id']} (") and case["status"] != "New":
        return f"Duplicate assignment: {case['id']} is already assigned to {cr['id']}."
    if cr["jobs"] >= cr["max"]:
        return f"Capacity constraint: {cr['id']} is at full capacity ({cr['jobs']}/{cr['max']} active on {cr['on'] or 'shift'})."
    if "billing artifact" in case["pattern"].lower():
        return f"Policy constraint: field dispatch blocked on billing artifact ({case['id']}); audit billing or mark false positive."
    if cr["type"] == "excavation_repair" and case["review"]:
        return f"Verify-first constraint: excavation crew {cr['id']} is blocked while Review Required holds; assign acoustic verification (CREW-N1) first."
    return None


def _db_outage_response() -> JSONResponse:
    return JSONResponse(status_code=503, content={"detail": "SQLite database outage simulated", "read_only": True})


@app.post("/api/cases/{dma_id}/assign")
def assign_case(dma_id: str, req: AssignReq) -> JSONResponse:
    assert runtime is not None
    if runtime.store.simulated_down:
        return _db_outage_response()
    state = runtime.merged_state()
    case = _find_case(state, dma_id)
    err = _validate_crew_assignment(case, state["crews"], req.crew)
    if err is not None:
        status_code = 400 if err.startswith("Unknown crew") else 409
        return JSONResponse(status_code=status_code, content={"detail": err})
    try:
        runtime.store.apply_transition(
            state["scenario"], dma_id, req.crew, "Assigned", req.actor, f"Assigned to {req.crew}"
        )
    except DatabaseUnavailableError:
        return _db_outage_response()
    runtime.metrics.case_transitions_total += 1
    runtime.metrics.add_log("case_assigned", {"dma_id": dma_id, "actor": req.actor, "crew": req.crew})
    return JSONResponse(content=runtime.merged_state())


@app.post("/api/cases/{dma_id}/ack")
def ack_case(dma_id: str, req: ActorReq) -> JSONResponse:
    assert runtime is not None
    if runtime.store.simulated_down:
        return _db_outage_response()
    state = runtime.merged_state()
    case = _find_case(state, dma_id)
    if case["status"] in {"Closed", "False positive"}:
        return JSONResponse(status_code=409, content={"detail": f"Case {dma_id} is already '{case['status']}'."})
    if case["owner"] == "Unassigned":
        return JSONResponse(status_code=409, content={"detail": f"Assignment constraint: assign a crew to {dma_id} before acknowledging."})
    try:
        runtime.store.apply_transition(state["scenario"], dma_id, case["owner"], "Acknowledged", req.actor, "Acknowledged")
    except DatabaseUnavailableError:
        return _db_outage_response()
    runtime.metrics.case_transitions_total += 1
    runtime.metrics.add_log("case_acknowledged", {"dma_id": dma_id, "actor": req.actor})
    return JSONResponse(content=runtime.merged_state())


@app.post("/api/cases/{dma_id}/escalate")
def escalate_case(dma_id: str, req: ActorReq) -> JSONResponse:
    assert runtime is not None
    if runtime.store.simulated_down:
        return _db_outage_response()
    state = runtime.merged_state()
    case = _find_case(state, dma_id)
    if case["status"] in {"Closed", "False positive"}:
        return JSONResponse(status_code=409, content={"detail": f"Case {dma_id} is already '{case['status']}'."})
    if case["owner"] == "Unassigned":
        return JSONResponse(status_code=409, content={"detail": f"Assignment constraint: assign a crew to {dma_id} before escalating."})
    try:
        runtime.store.apply_transition(
            state["scenario"], dma_id, case["owner"], "Escalated", req.actor, "Escalated to NRW manager"
        )
    except DatabaseUnavailableError:
        return _db_outage_response()
    runtime.metrics.case_transitions_total += 1
    runtime.metrics.add_log("case_escalated", {"dma_id": dma_id, "actor": req.actor})
    return JSONResponse(content=runtime.merged_state())


@app.post("/api/cases/{dma_id}/close")
def close_case(dma_id: str, req: CloseReq) -> JSONResponse:
    assert runtime is not None
    if runtime.store.simulated_down:
        return _db_outage_response()
    state = runtime.merged_state()
    case = _find_case(state, dma_id)
    if case["status"] in {"Closed", "False positive"}:
        return JSONResponse(status_code=409, content={"detail": f"Case {dma_id} is already '{case['status']}'."})
    if case["owner"] == "Unassigned":
        return JSONResponse(status_code=409, content={"detail": f"Assignment constraint: assign a crew to {dma_id} before closing."})
    clean_notes = _redact(req.notes.strip())
    msg = f"Closed · {req.resolution_code}" + (f" · {clean_notes}" if clean_notes else "")
    try:
        runtime.store.apply_transition(
            state["scenario"], dma_id, case["owner"], "Closed", req.actor, msg,
            resolution_code=req.resolution_code, notes=clean_notes
        )
    except DatabaseUnavailableError:
        return _db_outage_response()
    runtime.metrics.case_transitions_total += 1
    runtime.metrics.add_log("case_closed", {"dma_id": dma_id, "resolution_code": req.resolution_code})
    return JSONResponse(content=runtime.merged_state())


@app.post("/api/cases/{dma_id}/fp")
def mark_false_positive(dma_id: str, req: FalsePositiveReq) -> JSONResponse:
    assert runtime is not None
    if runtime.store.simulated_down:
        return _db_outage_response()
    state = runtime.merged_state()
    case = _find_case(state, dma_id)
    if case["status"] in {"Closed", "False positive"}:
        return JSONResponse(status_code=409, content={"detail": f"Case {dma_id} is already '{case['status']}'."})
    try:
        runtime.store.apply_transition(
            state["scenario"], dma_id, case["owner"], "False positive", req.actor, f"Marked false positive · {req.reason}",
            resolution_code="false_positive", notes=req.reason
        )
    except DatabaseUnavailableError:
        return _db_outage_response()
    runtime.metrics.case_transitions_total += 1
    runtime.metrics.add_log("case_false_positive", {"dma_id": dma_id, "reason": req.reason})
    return JSONResponse(content=runtime.merged_state())


@app.get("/api/cases/{dma_id}/audit")
def export_case_audit(dma_id: str) -> dict[str, Any]:
    assert runtime is not None
    state = runtime.merged_state()
    c = _find_case(state, dma_id)
    return {
        "dma_id": c["id"],
        "area": c["area"],
        "scenario": state["scenario"],
        "model_version": state["model_version"],
        "policy_version": state["policy_version"],
        "status": c["status"],
        "owner": c["owner"],
        "confidence": c["conf"],
        "review_required": c["review"],
        "audit_log": [{"ts": ts, "actor": actor, "action": action} for ts, actor, action in c["log"]],
    }
