"""SQLite persistence for case ownership transitions and audit logs with outage simulation."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class DatabaseUnavailableError(RuntimeError):
    """Raised when SQLite storage is unreachable or outage simulation is active."""


class CaseStore:
    """Persists operator case actions and full audit history across scenario replays."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.simulated_down = False
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        if self.simulated_down:
            raise DatabaseUnavailableError("SQLite database outage simulated")
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS case_state (
                    scenario TEXT NOT NULL,
                    dma_id TEXT NOT NULL,
                    owner TEXT NOT NULL,
                    status TEXT NOT NULL,
                    resolution_code TEXT,
                    notes TEXT,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (scenario, dma_id)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS case_audit (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    scenario TEXT NOT NULL,
                    dma_id TEXT NOT NULL,
                    ts TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    action TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def clear_scenario(self, scenario: str) -> None:
        """Reset transient operator overrides for a freshly replayed scenario."""
        with self._connect() as conn:
            conn.execute("DELETE FROM case_state WHERE scenario = ?", (scenario,))
            conn.execute("DELETE FROM case_audit WHERE scenario = ?", (scenario,))
            conn.commit()

    def get_scenario_state(self, scenario: str) -> tuple[dict[str, dict[str, Any]], dict[str, list[list[str]]]]:
        """Load persisted overrides and audit logs for all DMAs in a scenario."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT dma_id, owner, status, resolution_code, notes FROM case_state WHERE scenario = ?",
                (scenario,),
            ).fetchall()
            audits = conn.execute(
                "SELECT dma_id, ts, actor, action FROM case_audit WHERE scenario = ? ORDER BY id ASC",
                (scenario,),
            ).fetchall()

        state_map = {r["dma_id"]: dict(r) for r in rows}
        audit_map: dict[str, list[list[str]]] = {}
        for a in audits:
            audit_map.setdefault(a["dma_id"], []).append([a["ts"], a["actor"], a["action"]])
        return state_map, audit_map

    def apply_transition(
        self,
        scenario: str,
        dma_id: str,
        owner: str,
        status: str,
        actor: str,
        action_text: str,
        resolution_code: str | None = None,
        notes: str | None = None,
    ) -> None:
        """Persist a human-owned workflow transition and append an immutable audit row."""
        now_dt = datetime.now(timezone.utc)
        now_iso = now_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
        hhmm = now_dt.strftime("%H:%M")
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO case_state (scenario, dma_id, owner, status, resolution_code, notes, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(scenario, dma_id) DO UPDATE SET
                    owner = excluded.owner,
                    status = excluded.status,
                    resolution_code = COALESCE(excluded.resolution_code, case_state.resolution_code),
                    notes = COALESCE(excluded.notes, case_state.notes),
                    updated_at = excluded.updated_at
                """,
                (scenario, dma_id, owner, status, resolution_code, notes, now_iso),
            )
            conn.execute(
                "INSERT INTO case_audit (scenario, dma_id, ts, actor, action) VALUES (?, ?, ?, ?, ?)",
                (scenario, dma_id, hhmm, actor, action_text),
            )
            conn.commit()
