"""Local-only SQLite persistence for ASTER project and evidence records."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class LocalProjectStore:
    """Embedded local store. No network connection or cloud sync is performed."""

    def __init__(self, database_path: str | Path) -> None:
        self.path = Path(database_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialise()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialise(self) -> None:
        with self._connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS projects (
                    project_id TEXT PRIMARY KEY,
                    updated_at TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS local_datasets (
                    dataset_id TEXT PRIMARY KEY,
                    dataset_kind TEXT NOT NULL,
                    dataset_version TEXT NOT NULL,
                    source TEXT NOT NULL,
                    imported_at TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                )
            """)

    def save_project(self, project_id: str, payload: dict[str, Any]) -> None:
        if not project_id.strip():
            raise ValueError("project_id must not be empty")
        timestamp = datetime.now(timezone.utc).isoformat()
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        with self._connect() as db:
            db.execute("""
                INSERT INTO projects(project_id, updated_at, payload_json)
                VALUES (?, ?, ?)
                ON CONFLICT(project_id) DO UPDATE SET
                    updated_at=excluded.updated_at,
                    payload_json=excluded.payload_json
            """, (project_id, timestamp, encoded))

    def load_project(self, project_id: str) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT payload_json FROM projects WHERE project_id=?",
                (project_id,),
            ).fetchone()
        return json.loads(row["payload_json"]) if row else None

    def import_dataset(
        self,
        *,
        dataset_id: str,
        dataset_kind: str,
        dataset_version: str,
        source: str,
        payload: dict[str, Any],
    ) -> None:
        if not all(x.strip() for x in (dataset_id, dataset_kind, dataset_version, source)):
            raise ValueError("Dataset identity, kind, version and source are required")
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        timestamp = datetime.now(timezone.utc).isoformat()
        with self._connect() as db:
            db.execute("""
                INSERT INTO local_datasets(
                    dataset_id, dataset_kind, dataset_version, source, imported_at, payload_json
                ) VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(dataset_id) DO UPDATE SET
                    dataset_kind=excluded.dataset_kind,
                    dataset_version=excluded.dataset_version,
                    source=excluded.source,
                    imported_at=excluded.imported_at,
                    payload_json=excluded.payload_json
            """, (dataset_id, dataset_kind, dataset_version, source, timestamp, encoded))

    def list_datasets(self) -> tuple[dict[str, str], ...]:
        with self._connect() as db:
            rows = db.execute("""
                SELECT dataset_id, dataset_kind, dataset_version, source, imported_at
                FROM local_datasets ORDER BY dataset_kind, dataset_id
            """).fetchall()
        return tuple(dict(row) for row in rows)
