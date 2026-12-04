# Responsible Design & Human-Review Boundaries

Aligned strictly with Sections 3, 8, and 15 of the NeuraHack 2026 Final Problem Statement.

---

## 1. Hard Operational Boundaries (System Guarantees)
1. **No Accusatory or Punitive Decisions:**
   - The system never asserts or "proves" water theft or illegal use.
   - `work_orders.type == "illegal_connection_review"` is surfaced explicitly as a **human-review audit category only** (never rendered as a finding or verdict).
2. **No Autonomous Valve Shutoffs or Billing Changes:**
   - The platform has zero actuation links to SCADA valves or customer billing systems. All outputs remain decision-support recommendations (`suspected loss`, `needs verification`, `unusual pattern`).
3. **No High Certainty on Stale, Missing, or Conflicting Data:**
   - **Scenario C (`pressure_feed_status.json`):** Per-DMA `feed_status` (`stale`, `offline`) caps confidence (`<= 0.35` stale, `<= 0.25` offline), freezes rank order to the pre-degraded baseline, retains original observation timestamps alongside overlay timestamps, and forces `review_required = True`.
   - **Scenario B (`report flood` + flat SCADA):** Caps confidence at `0.38`, flags cross-signal conflict cleanly, deduplicates repetitive social rumors, and recommends **verification-first acoustic check (no excavation)**.
4. **Strict Separation of Offline Evaluation Tags:**
   - `ground_truth_tag` and `target_*` columns are excluded from `TEMPORAL_FEATURES`, `HYDRAULIC_FEATURES`, and `RANKER_FEATURES`, and are enforced via automated unit tests (`tests/test_roles_and_scenarios.py`).

## 2. Human-in-the-Loop Case Ownership
- Every actionable alert enters a human-owned workflow (`Assign → Acknowledge → Escalate / Close / Mark False Positive`).
- Case transitions record timestamps, actor role (`Coordinator`, `Crew lead`, `NRW analyst`), resolution codes, and immutable audit entries in SQLite (`backend/app/db.py`), with JSON audit export per case.
- Under simulated ML outage (`model_down=True`), the deterministic rule fallback enforces `review_required = True` and caps confidence at `0.40`. Under DB outage (`db_down=True`), the API drops cleanly into read-only cached mode (`503` on writes) rather than silently dropping audit history.

## 3. PII Redaction & Log Hygiene
- Rejections in [`backend/engine/ingest.py`](../backend/engine/ingest.py) and structured runtime logs in [`backend/app/main.py`](../backend/app/main.py) automatically mask Bangladesh mobile numbers (`[REDACTED_PHONE]`), email addresses (`[REDACTED_EMAIL]`), and free-text complaint bodies (`[REDACTED_TEXT:<len>ch]`).
- Explanations in English and বাংলা (`backend/engine/fusion.py`) are bound strictly to computed numeric metrics, cluster counts, and work-order IDs — preventing fabricated readings.
