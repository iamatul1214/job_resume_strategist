from __future__ import annotations

import json
import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _storage_root(config: dict[str, Any]) -> Path:
    return Path(config.get("storage", {}).get("resolved_root_dir", "~/.jobfit_strategist")).expanduser()


class HistoryStore:
    def __init__(self, config: dict[str, Any]):
        self.config = config
        self.enabled = bool(config.get("storage", {}).get("enabled", True))
        self.root = _storage_root(config)
        self.db_path = self.root / config.get("storage", {}).get("db_name", "history.db")
        self.consent_path = self.root / config.get("storage", {}).get("consent_file", "consent.json")

    def ensure_ready(self) -> None:
        if not self.enabled:
            return
        self.root.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS assessments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    resume_filename TEXT,
                    job_title TEXT,
                    company TEXT,
                    overall_match REAL,
                    payload_json TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def save_assessment(self, metadata: dict[str, Any], payload: dict[str, Any]) -> None:
        if not self.enabled:
            return
        self.ensure_ready()

        created_at = datetime.now(timezone.utc).isoformat()
        record = {
            "metadata": metadata,
            "payload": payload,
        }
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO assessments
                (created_at, resume_filename, job_title, company, overall_match, payload_json)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    created_at,
                    metadata.get("resume_filename"),
                    metadata.get("job_title"),
                    metadata.get("company"),
                    float(payload.get("overall_match_percentage", 0.0)),
                    json.dumps(record, ensure_ascii=False),
                ),
            )
            conn.commit()

    def list_recent(self, limit: int = 20) -> list[dict[str, Any]]:
        if not self.enabled or not self.db_path.exists():
            return []
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                """
                SELECT id, created_at, resume_filename, job_title, company, overall_match
                FROM assessments
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def load_assessment(self, assessment_id: int) -> dict[str, Any] | None:
        if not self.enabled or not self.db_path.exists():
            return None
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute(
                "SELECT payload_json FROM assessments WHERE id = ?",
                (assessment_id,),
            ).fetchone()
        if not row:
            return None
        return json.loads(row[0])

    def clear_all_data(self) -> None:
        if not self.enabled:
            return
        if self.root.exists():
            shutil.rmtree(self.root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.ensure_ready()

    def read_hosted_mode_consent(self) -> bool:
        if not self.enabled:
            return False
        if not self.consent_path.exists():
            return False
        try:
            data = json.loads(self.consent_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return False
        return bool(data.get("hosted_mode_consent", False))

    def write_hosted_mode_consent(self, granted: bool) -> None:
        if not self.enabled:
            return
        self.root.mkdir(parents=True, exist_ok=True)
        payload = {
            "hosted_mode_consent": bool(granted),
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        self.consent_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
