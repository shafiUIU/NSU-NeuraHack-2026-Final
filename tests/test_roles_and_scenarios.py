"""Automated tests for intelligence roles, fusion policies, Scenarios A-E, and resilience."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.engine.roles.impact_ranker import RANKER_FEATURES
from backend.engine.roles.temporal import TEMPORAL_FEATURES
from backend.engine.service import WaterLossEngine


def _make_engine() -> WaterLossEngine:
    # Force CPU fallback inside unit test suite so clean CPU environments are verified directly
    return WaterLossEngine(REPO_ROOT, prefer_gpu=False)


def test_no_ground_truth_leakage_in_feature_lists() -> None:
    assert "ground_truth_tag" not in TEMPORAL_FEATURES
    assert "ground_truth_tag" not in RANKER_FEATURES
    assert not any(c.startswith("target_") for c in RANKER_FEATURES)


def test_scenario_a_billing_artifact_suppressed_with_review() -> None:
    eng = _make_engine()
    out = eng.replay_scenario("A")
    jtr = next(c for c in out["cases"] if c["id"] == "DMA-JTR-002")
    assert "artifact" in jtr["pattern"].lower()
    assert jtr["review"] is True
    assert jtr["conf"] <= 0.60


def test_scenario_b_report_flood_verify_first_and_conflict() -> None:
    eng = _make_engine()
    out = eng.replay_scenario("B")
    dhn = next(c for c in out["cases"] if c["id"] == "DMA-DHN-003")
    assert "verify-first" in dhn["pattern"].lower()
    assert dhn["review"] is True
    assert dhn["conf"] <= 0.45
    assert any(s[0] == "Temporal anomaly" and s[3] == "conflicts" for s in dhn["sig"])


def test_scenario_c_degraded_freeze_and_confidence_caps() -> None:
    eng = _make_engine()
    base = eng.replay_scenario("base")
    base_order = [c["id"] for c in base["cases"]]

    out = eng.replay_scenario("C")
    assert out["degraded_mode"] is True
    assert [c["id"] for c in out["cases"]] == base_order

    gul = next(c for c in out["cases"] if c["id"] == "DMA-GUL-014")
    mdp = next(c for c in out["cases"] if c["id"] == "DMA-MDP-007")
    assert gul["feed"] == "stale" and gul["conf"] <= 0.45 and gul["frozen"] is True and gul["review"] is True
    assert "2025-12-01 00:00 UTC" in gul["fi"] and "18:00 UTC" in gul["fi"]
    assert mdp["feed"] == "offline" and mdp["conf"] <= 0.30 and mdp["frozen"] is True and mdp["review"] is True
    assert "2025-12-01 00:00 UTC" in mdp["fi"]


def test_scenario_d_combined_heat_and_leak_narrative() -> None:
    eng = _make_engine()
    out = eng.replay_scenario("D")
    mdp = next(c for c in out["cases"] if c["id"] == "DMA-MDP-007")
    assert "heat" in mdp["pattern"].lower() and "leak" in mdp["pattern"].lower()
    assert mdp["narr"] is not None and "Mirpur-10" in mdp["narr"]


def test_scenario_e_case_closure_preserves_owner_and_frees_crew() -> None:
    eng = _make_engine()
    out = eng.replay_scenario("E")
    gul = next(c for c in out["cases"] if c["id"] == "DMA-GUL-014")
    assert gul["status"] == "Closed"
    assert gul["owner"] == "crew_lead_night"
    n2 = next(c for c in out["crews"] if c["id"] == "CREW-N2")
    assert n2["status"] == "available"


def test_resilience_model_down_and_role_down() -> None:
    eng = _make_engine()
    m_down = eng.replay_scenario("base", model_down=True)
    assert "fallback" in m_down["model_version"].lower()
    assert all(c["review"] is True and c["conf"] <= 0.40 for c in m_down["cases"])

    r_down = eng.replay_scenario("base", role_down=True)
    assert all(c["gap"] is not None and c["f"]["reports"] == 0 for c in r_down["cases"])


def test_holdout_injection_elevation() -> None:
    eng = _make_engine()
    eng.load_baseline(use_extended=True, test_invalid=False)
    holdout_df = pd.read_csv(REPO_ROOT / "data" / "cleaned" / "holdout_injection_completed.csv")
    eng.metrics_df = pd.concat([eng.metrics_df, holdout_df], ignore_index=True)
    out = eng.get_ranked_state()
    brd = next(c for c in out["cases"] if c["id"] == "DMA-BRD-005")
    utt = next(c for c in out["cases"] if c["id"] == "DMA-UTT-011")
    assert brd["score"] > utt["score"]


def test_weather_and_rainfall_context_exposed() -> None:
    eng = _make_engine()
    sb = eng.replay_scenario("B")
    dhn = next(c for c in sb["cases"] if c["id"] == "DMA-DHN-003")
    w = dhn["weather"]
    assert w["date"] == "2025-12-01"
    assert w["precip_mm"] == 0.0
    assert w["rain_7d_mm"] == 0.0
    assert w["is_rain_day"] is False
    assert "0.0 mm" in w["context"]
    assert "Open-Meteo" in w["source"]
