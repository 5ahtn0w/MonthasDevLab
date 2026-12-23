"""Depositi dei collegamenti di tracciabilità (F049, decisione D3).

Un deposito è in sola aggiunta: non esiste un'operazione per modificare o cancellare un
collegamento, e una revoca è un record nuovo. ``SqliteTraceStore`` lo fa rispettare anche
al database, con due trigger che rifiutano ``UPDATE`` e ``DELETE``.
"""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Sequence
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

from monthasdevmind.private_fs import open_private, private_dir
from monthasdevmind.specs.models import SpecificationError

__all__ = [
    "PROVENANCES",
    "TARGET_KINDS",
    "InMemoryTraceStore",
    "SqliteTraceStore",
    "TraceLink",
    "TraceStore",
    "TraceabilityError",
]

TARGET_KINDS = ("feature", "component", "symbol", "test", "evidence")
PROVENANCES = ("declared", "inferred", "verified")

#: migrazioni in ordine: la posizione (da 1) è la versione dello schema che producono
_MIGRATIONS: tuple[tuple[str, ...], ...] = (
    (
        """CREATE TABLE trace_links (
            seq INTEGER PRIMARY KEY AUTOINCREMENT,
            link_id TEXT NOT NULL,
            requirement_id TEXT NOT NULL,
            target_kind TEXT NOT NULL,
            target_ref TEXT NOT NULL,
            provenance TEXT NOT NULL,
            source_sha256 TEXT NOT NULL,
            source_path TEXT NOT NULL,
            recorded_at TEXT NOT NULL,
            revoked INTEGER NOT NULL CHECK (revoked IN (0, 1))
        )""",
        "CREATE INDEX trace_links_by_link ON trace_links (link_id, seq)",
        """CREATE TRIGGER trace_links_no_update BEFORE UPDATE ON trace_links
           BEGIN SELECT RAISE(ABORT, 'append_only'); END""",
        """CREATE TRIGGER trace_links_no_delete BEFORE DELETE ON trace_links
           BEGIN SELECT RAISE(ABORT, 'append_only'); END""",
    ),
)
SCHEMA_VERSION = len(_MIGRATIONS)


class TraceabilityError(SpecificationError):
    """Errore di F049: ``store_unavailable``, ``unsupported_schema_version``,
    ``invalid_link``, ``unknown_link``, ``verified_requires_evidence``."""


def _rooted(text: str) -> bool:
    """Un riferimento che esce dal repository: assoluto su questo sistema o su un altro.

    ``os.path.isabs("/etc/passwd")`` è falso su Windows, dove manca la lettera di unità.
    """
    return (
        os.path.isabs(text)
        or text.startswith(("/", "\\"))
        or (len(text) > 2 and text[0].isalpha() and text[1] == ":" and text[2] in "/\\")
    )


@dataclass(frozen=True, slots=True)
class TraceLink:
    link_id: str
    requirement_id: str
    target_kind: str
    target_ref: str
    provenance: str
    source_sha256: str
    recorded_at: datetime
    revoked: bool = False
    #: file (relativo alla radice) il cui hash è ``source_sha256``
    source_path: str = ""

    def __post_init__(self) -> None:
        if self.target_kind not in TARGET_KINDS or self.provenance not in PROVENANCES:
            raise TraceabilityError("invalid_link")
        if not self.requirement_id or not self.target_ref:
            raise TraceabilityError("invalid_link")
        if self.recorded_at.tzinfo is None:
            raise TraceabilityError("invalid_link")
        if _rooted(self.source_path) or _rooted(self.target_ref):
            raise TraceabilityError("invalid_link")

    def to_json(self) -> dict[str, Any]:
        return {
            "link_id": self.link_id,
            "requirement_id": self.requirement_id,
            "target_kind": self.target_kind,
            "target_ref": self.target_ref,
            "provenance": self.provenance,
            "source_sha256": self.source_sha256,
            "source_path": self.source_path,
            "recorded_at": self.recorded_at.astimezone(UTC).isoformat(),
            "revoked": self.revoked,
        }

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> TraceLink:
        return cls(
            link_id=data["link_id"],
            requirement_id=data["requirement_id"],
            target_kind=data["target_kind"],
            target_ref=data["target_ref"],
            provenance=data["provenance"],
            source_sha256=data["source_sha256"],
            recorded_at=datetime.fromisoformat(data["recorded_at"]),
            revoked=data.get("revoked", False),
            source_path=data.get("source_path", ""),
        )


class TraceStore(Protocol):
    def append(self, link: TraceLink) -> None: ...

    def links(self) -> Sequence[TraceLink]: ...


class InMemoryTraceStore:
    def __init__(self) -> None:
        self._links: list[TraceLink] = []

    def append(self, link: TraceLink) -> None:
        self._links.append(link)

    def links(self) -> Sequence[TraceLink]:
        return tuple(self._links)


class SqliteTraceStore:
    """Deposito SQLite locale: file privato (0600), schema portato avanti per versioni."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        try:
            if not self.path.exists():
                private_dir(self.path.parent)
                os.close(open_private(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL))
            with closing(self._connect()) as conn:
                version = conn.execute("PRAGMA user_version").fetchone()[0]
                if version > SCHEMA_VERSION:
                    raise TraceabilityError("unsupported_schema_version")
                for number in range(version, SCHEMA_VERSION):
                    conn.execute("BEGIN IMMEDIATE")
                    for statement in _MIGRATIONS[number]:
                        conn.execute(statement)
                    conn.execute(f"PRAGMA user_version = {number + 1}")
                    conn.execute("COMMIT")
        except (OSError, sqlite3.Error) as error:
            raise TraceabilityError("store_unavailable") from error

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path, timeout=10, isolation_level=None)

    def append(self, link: TraceLink) -> None:
        try:
            with closing(self._connect()) as conn:
                conn.execute(
                    "INSERT INTO trace_links (link_id, requirement_id, target_kind, "
                    "target_ref, provenance, source_sha256, source_path, recorded_at, "
                    "revoked) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        link.link_id,
                        link.requirement_id,
                        link.target_kind,
                        link.target_ref,
                        link.provenance,
                        link.source_sha256,
                        link.source_path,
                        link.recorded_at.astimezone(UTC).isoformat(),
                        int(link.revoked),
                    ),
                )
        except sqlite3.Error as error:
            raise TraceabilityError("store_unavailable") from error

    def links(self) -> Sequence[TraceLink]:
        try:
            with closing(self._connect()) as conn:
                rows = conn.execute(
                    "SELECT link_id, requirement_id, target_kind, target_ref, "
                    "provenance, source_sha256, recorded_at, revoked, source_path "
                    "FROM trace_links ORDER BY seq"
                ).fetchall()
        except sqlite3.Error as error:
            raise TraceabilityError("store_unavailable") from error
        return tuple(
            TraceLink(
                link_id=row[0],
                requirement_id=row[1],
                target_kind=row[2],
                target_ref=row[3],
                provenance=row[4],
                source_sha256=row[5],
                recorded_at=datetime.fromisoformat(row[6]),
                revoked=bool(row[7]),
                source_path=row[8],
            )
            for row in rows
        )
