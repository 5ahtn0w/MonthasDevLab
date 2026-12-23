"""Archivio locale di E07: proposte e giri (test + validazione), solo in aggiunta.

Sta nella directory di stato, mai nella repository. Un documento non si modifica: un nuovo
giro della stessa proposta è una riga nuova, e ``latest`` restituisce l'ultima.
"""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

__all__ = ["AutonomyStore", "StoreError"]

_DDL = (
    (
        "CREATE TABLE IF NOT EXISTS documents (seq INTEGER PRIMARY KEY AUTOINCREMENT,"
        " project TEXT NOT NULL, kind TEXT NOT NULL, id TEXT NOT NULL,"
        " created_at TEXT NOT NULL, payload TEXT NOT NULL)"
    ),
    "CREATE INDEX IF NOT EXISTS documents_id ON documents (project, kind, id)",
    (
        "CREATE TRIGGER IF NOT EXISTS documents_no_update BEFORE UPDATE ON documents"
        " BEGIN SELECT RAISE(ABORT, 'append_only'); END"
    ),
    (
        "CREATE TRIGGER IF NOT EXISTS documents_no_delete BEFORE DELETE ON documents"
        " BEGIN SELECT RAISE(ABORT, 'append_only'); END"
    ),
)


class StoreError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class AutonomyStore:
    def __init__(self, path: Path, *, project_id: str) -> None:
        self.path = Path(path)
        self.project_id = project_id
        try:
            if not self.path.exists():
                self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
                os.close(
                    os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                )
            with closing(self._connect()) as conn, conn:
                for ddl in _DDL:
                    conn.execute(ddl)
        except (OSError, sqlite3.Error) as error:
            raise StoreError("autonomy_store_unavailable") from error

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path, timeout=10, isolation_level=None)

    def put(self, kind: str, doc_id: str, payload: dict[str, Any]) -> None:
        with closing(self._connect()) as conn:
            conn.execute(
                "INSERT INTO documents (project, kind, id, created_at, payload)"
                " VALUES (?, ?, ?, ?, ?)",
                (
                    self.project_id,
                    kind,
                    doc_id,
                    datetime.now(UTC).isoformat(),
                    json.dumps(payload, ensure_ascii=False, sort_keys=True),
                ),
            )

    def latest(self, kind: str, doc_id: str) -> dict[str, Any] | None:
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT payload FROM documents WHERE project = ? AND kind = ? AND id = ?"
                " ORDER BY seq DESC LIMIT 1",
                (self.project_id, kind, doc_id),
            ).fetchone()
        return json.loads(row[0]) if row else None

    def ids(self, kind: str) -> list[str]:
        """Identificativi distinti, dal più recente."""
        with closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT id, MAX(seq) FROM documents WHERE project = ? AND kind = ?"
                " GROUP BY id ORDER BY MAX(seq) DESC",
                (self.project_id, kind),
            ).fetchall()
        return [r[0] for r in rows]
