"""F022 — memoria operativa degli agenti, con scope, provenienza, scadenza e controlli.

- Tre scope: ``session`` (solo la sessione che l'ha scritta), ``project`` (il progetto),
  ``preference`` (preferenze **approvate**: serve ``approved_by``, mai scritte in
  automatico). Progetto e sessione sono legati all'**istanza** dello store, non passati
  dall'agente nella query: un progetto non legge la memoria di un altro.
- Si memorizza un riassunto (max 2.000 caratteri) con riferimenti di evidenza, mai
  transcript integrali; provenienza e timestamp UTC obbligatori.
- Rifiutati: testo con segreti riconosciuti dalla redazione F043, riferimenti
  ``file:<percorso>`` negati dalla policy F004 (``.env``, chiavi, binari…).
- TTL: la query esclude gli scaduti anche senza purge; ``purge_expired`` cancella in
  modo deterministico rispetto all'orologio iniettato.
- Deduplicazione per impronta (scope, agente, riassunto normalizzato, evidenze).
- SQLite 0600, ``secure_delete`` acceso (cancellazione verificabile), versione di
  schema scritta e controllata: una versione sconosciuta è un errore, non una migrazione.
- Query lessicale (tutte le parole nel riassunto, tag); la semantica via E02 resta
  facoltativa e non è attivata qui.
- Chi la usa: il comando ``memory`` scrive (persona al terminale), lo strumento
  ``memory`` degli agenti legge progetto e preferenze, mai la sessione.

Store indisponibile: :func:`open_memory` restituisce ``(None, Diagnostic)`` se la
memoria non è obbligatoria, altrimenti solleva :class:`MemoryUnavailableError`.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from collections.abc import Callable, Sequence
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import Any, Protocol

from monthasdevmind.agents.base import Diagnostic, utc_now
from monthasdevmind.observability import redact

__all__ = [
    "MEMORY_FILE",
    "AgentMemory",
    "MemoryError",
    "MemoryQuery",
    "MemoryRecord",
    "MemoryScope",
    "MemoryUnavailableError",
    "SQLiteAgentMemory",
    "open_memory",
]

SCHEMA_VERSION = 1
#: nome del file nella directory di stato
MEMORY_FILE = "agent-memory.sqlite"
MAX_SUMMARY = 2000
MAX_LABEL = 128  # agent_id, approved_by
MAX_PROVENANCE = 512
MAX_EVIDENCE_REFS = 64
MAX_TAGS = 32
MAX_TAG = 64
MAX_LIMIT = 100


class MemoryScope(StrEnum):
    SESSION = "session"
    PROJECT = "project"
    PREFERENCE = "preference"


class MemoryError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class MemoryUnavailableError(MemoryError):
    pass


@dataclass(frozen=True, slots=True)
class MemoryRecord:
    agent_id: str
    scope: MemoryScope
    summary: str
    provenance: str
    evidence_refs: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()
    ttl_seconds: int | None = None
    approved_by: str | None = None
    id: str = ""
    created_at: datetime | None = None
    expires_at: datetime | None = None

    def fingerprint(self) -> str:
        normal = " ".join(self.summary.split()).lower()
        # durata e approvazione fanno parte dell'identità: lo stesso testo con un'altra
        # scadenza o un altro approvatore è un altro record, non un doppione da assorbire
        body = json.dumps(
            [
                str(self.scope),
                self.agent_id,
                normal,
                sorted(self.evidence_refs),
                self.ttl_seconds,
                self.approved_by,
            ],
            ensure_ascii=False,
        )
        return hashlib.sha256(body.encode()).hexdigest()

    def to_json(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "id": self.id,
            "agent_id": self.agent_id,
            "scope": str(self.scope),
            "summary": self.summary,
            "provenance": self.provenance,
            "evidence_refs": list(self.evidence_refs),
            "tags": list(self.tags),
            "approved_by": self.approved_by,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "expires_at": self.expires_at.isoformat() if self.expires_at else None,
        }


@dataclass(frozen=True, slots=True)
class MemoryQuery:
    text: str = ""
    tags: tuple[str, ...] = ()
    agent_id: str | None = None
    scopes: tuple[MemoryScope, ...] = tuple(MemoryScope)
    limit: int = 20


@dataclass(frozen=True, slots=True)
class AppendResult:
    id: str
    deduplicated: bool


class AgentMemory(Protocol):
    def append(self, record: MemoryRecord) -> AppendResult: ...

    def query(self, query: MemoryQuery) -> list[MemoryRecord]: ...

    def get(self, record_id: str) -> MemoryRecord | None: ...

    def delete(self, record_id: str) -> bool: ...

    def purge_expired(self) -> int: ...


_DDL = (
    "CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)",
    (
        "CREATE TABLE IF NOT EXISTS records (id TEXT PRIMARY KEY, project TEXT NOT NULL,"
        " session TEXT NOT NULL, scope TEXT NOT NULL, agent_id TEXT NOT NULL,"
        " summary TEXT NOT NULL, provenance TEXT NOT NULL, evidence TEXT NOT NULL,"
        " tags TEXT NOT NULL, approved_by TEXT, created_at TEXT NOT NULL,"
        " expires_at TEXT, fingerprint TEXT NOT NULL)"
    ),
    (
        "CREATE UNIQUE INDEX IF NOT EXISTS records_fp ON records"
        " (project, scope, session, fingerprint)"
    ),
)


def _iso(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat()


class SQLiteAgentMemory:
    def __init__(
        self,
        path: Path,
        *,
        project_id: str,
        session_id: str,
        clock: Callable[[], datetime] = utc_now,
        path_allowed: Callable[[str], bool] | None = None,
    ) -> None:
        if not project_id or not session_id:
            raise MemoryError("missing_scope_binding")
        self.path = Path(path)
        self.project_id = project_id
        self.session_id = session_id
        self._clock = clock
        self._path_allowed = path_allowed
        try:
            if not self.path.exists():
                self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
                os.close(
                    os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                )
            with closing(self._connect()) as conn, conn:
                for ddl in _DDL:
                    conn.execute(ddl)
                conn.execute(
                    "INSERT OR IGNORE INTO meta VALUES ('schema_version', ?)",
                    (str(SCHEMA_VERSION),),
                )
                row = conn.execute(
                    "SELECT value FROM meta WHERE key = 'schema_version'"
                ).fetchone()
        except (OSError, sqlite3.Error) as error:
            raise MemoryUnavailableError("memory_store_unavailable") from error
        if row is None or row[0] != str(SCHEMA_VERSION):
            raise MemoryError("unsupported_schema_version")

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=10)
        conn.execute("PRAGMA secure_delete = ON")
        return conn

    # ── scrittura ──
    def _validate(self, record: MemoryRecord) -> MemoryRecord:
        scope = MemoryScope(record.scope)
        if not record.agent_id or not record.provenance:
            raise MemoryError("missing_provenance")
        if (
            len(record.agent_id) > MAX_LABEL
            or len(record.approved_by or "") > MAX_LABEL
        ):
            raise MemoryError("invalid_label")
        if len(record.provenance) > MAX_PROVENANCE:
            raise MemoryError("invalid_provenance")
        if len(record.evidence_refs) > MAX_EVIDENCE_REFS:
            raise MemoryError("too_many_evidence_refs")
        if len(record.tags) > MAX_TAGS or any(
            not isinstance(t, str) or not t or len(t) > MAX_TAG for t in record.tags
        ):
            raise MemoryError("invalid_tags")
        summary = record.summary.strip()
        if not summary or len(summary) > MAX_SUMMARY:
            raise MemoryError("invalid_summary")
        if scope is MemoryScope.PREFERENCE and not record.approved_by:
            raise MemoryError("preference_not_approved")
        if record.ttl_seconds is not None and record.ttl_seconds <= 0:
            raise MemoryError("invalid_ttl")
        texts = [
            summary,
            record.provenance,
            record.agent_id,
            record.approved_by or "",
            *record.evidence_refs,
            *record.tags,
        ]
        if any(redact(t, home="") != t for t in texts):
            raise MemoryError("secret_in_record")
        refs = []
        for ref in record.evidence_refs:
            ref = ref.strip() if isinstance(ref, str) else ""
            if not ref or len(ref) > 512:
                raise MemoryError("invalid_evidence_ref")
            if ref[:5].lower() == "file:":
                # forma canonica prima del controllo: «FILE:», «File:» e gli spazi non
                # sono un'altra strada. Senza una policy dei percorsi si rifiuta.
                path = ref[5:].strip()
                if self._path_allowed is None:
                    raise MemoryError("evidence_path_unchecked")
                if not path or not self._path_allowed(path):
                    raise MemoryError("evidence_path_denied")
                ref = "file:" + path
            refs.append(ref)
        now = self._clock()
        expires = (
            now + timedelta(seconds=record.ttl_seconds) if record.ttl_seconds else None
        )
        stored = MemoryRecord(
            record.agent_id,
            scope,
            summary,
            record.provenance,
            tuple(sorted(set(refs))),
            tuple(sorted(set(record.tags))),
            record.ttl_seconds,
            record.approved_by,
            "",
            now,
            expires,
        )
        return stored

    def _session_key(self, scope: MemoryScope) -> str:
        return self.session_id if scope is MemoryScope.SESSION else ""

    def append(self, record: MemoryRecord) -> AppendResult:
        stored = self._validate(record)
        session = self._session_key(stored.scope)
        fp = stored.fingerprint()
        with closing(self._connect()) as conn, conn:
            # una copia scaduta ma non ancora purgata non deve assorbire il record nuovo
            conn.execute(
                "DELETE FROM records WHERE project=? AND scope=? AND session=?"
                " AND fingerprint=? AND expires_at IS NOT NULL AND expires_at <= ?",
                (self.project_id, str(stored.scope), session, fp, _iso(self._clock())),
            )
            existing = conn.execute(
                "SELECT id FROM records WHERE project=? AND scope=? AND session=?"
                " AND fingerprint=?",
                (self.project_id, str(stored.scope), session, fp),
            ).fetchone()
            if existing is not None:
                return AppendResult(existing[0], True)
            record_id = hashlib.sha256(
                f"{self.project_id}|{session}|{fp}".encode()
            ).hexdigest()[:32]
            conn.execute(
                "INSERT INTO records VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    record_id,
                    self.project_id,
                    session,
                    str(stored.scope),
                    stored.agent_id,
                    stored.summary,
                    stored.provenance,
                    json.dumps(list(stored.evidence_refs)),
                    json.dumps(list(stored.tags)),
                    stored.approved_by,
                    _iso(stored.created_at),
                    _iso(stored.expires_at) if stored.expires_at else None,
                    fp,
                ),
            )
        return AppendResult(record_id, False)

    # ── lettura ──
    _COLUMNS = (
        "id, scope, agent_id, summary, provenance, evidence, tags, approved_by,"
        " created_at, expires_at"
    )

    def _visible(self) -> tuple[str, list[Any]]:
        now = _iso(self._clock())
        clause = (
            "project = ? AND (scope != 'session' OR session = ?)"
            " AND (expires_at IS NULL OR expires_at > ?)"
        )
        return clause, [self.project_id, self.session_id, now]

    def _row(self, row) -> MemoryRecord:
        """La lettura rivalida: una riga illeggibile o una preferenza senza approvazione
        (inserita a mano) è ``corrupt_record``, non un record e non un errore grezzo."""
        try:
            created = datetime.fromisoformat(row[8])
            expires = datetime.fromisoformat(row[9]) if row[9] else None
            scope = MemoryScope(row[1])
            evidence, tags = json.loads(row[5]), json.loads(row[6])
            if not all(isinstance(x, str) for x in (*evidence, *tags)):
                raise ValueError
        except (ValueError, TypeError):
            raise MemoryError("corrupt_record") from None
        if scope is MemoryScope.PREFERENCE and not row[7]:
            raise MemoryError("corrupt_record")
        return MemoryRecord(
            agent_id=row[2],
            scope=scope,
            summary=row[3],
            provenance=row[4],
            evidence_refs=tuple(evidence),
            tags=tuple(tags),
            ttl_seconds=int((expires - created).total_seconds()) if expires else None,
            approved_by=row[7],
            id=row[0],
            created_at=created,
            expires_at=expires,
        )

    def get(self, record_id: str) -> MemoryRecord | None:
        clause, params = self._visible()
        with closing(self._connect()) as conn:
            row = conn.execute(
                f"SELECT {self._COLUMNS} FROM records WHERE id = ? AND {clause}",
                [record_id, *params],
            ).fetchone()
        return self._row(row) if row else None

    def query(self, query: MemoryQuery) -> list[MemoryRecord]:
        if not 1 <= query.limit <= MAX_LIMIT:
            raise MemoryError("invalid_limit")
        clause, params = self._visible()
        scopes = [str(MemoryScope(s)) for s in query.scopes]
        if not scopes:
            return []
        sql = [f"SELECT {self._COLUMNS} FROM records WHERE {clause}"]
        sql.append(f"AND scope IN ({','.join('?' * len(scopes))})")
        params += scopes
        if query.agent_id:
            sql.append("AND agent_id = ?")
            params.append(query.agent_id)
        sql.append("ORDER BY created_at DESC, id ASC")
        with closing(self._connect()) as conn:
            rows = conn.execute(" ".join(sql), params).fetchall()
        records = [self._row(r) for r in rows]
        # il testo si confronta in Python: lower() di SQLite abbassa solo l'ASCII e
        # «QUALITÀ» non si troverebbe cercando «qualità»
        words = query.text.casefold().split()
        if words:
            records = [
                r for r in records if all(w in r.summary.casefold() for w in words)
            ]
        if query.tags:
            wanted = set(query.tags)
            records = [r for r in records if wanted <= set(r.tags)]
        return records[: query.limit]

    # ── cancellazione ──
    def delete(self, record_id: str) -> bool:
        with closing(self._connect()) as conn, conn:
            cursor = conn.execute(
                "DELETE FROM records WHERE id = ? AND project = ?"
                " AND (scope != 'session' OR session = ?)",
                (record_id, self.project_id, self.session_id),
            )
        return cursor.rowcount == 1

    def purge_expired(self) -> int:
        now = _iso(self._clock())
        with closing(self._connect()) as conn, conn:
            cursor = conn.execute(
                "DELETE FROM records WHERE project = ? AND expires_at IS NOT NULL"
                " AND expires_at <= ?",
                (self.project_id, now),
            )
        return cursor.rowcount


def open_memory(
    path: Path,
    *,
    project_id: str,
    session_id: str,
    required: bool,
    clock: Callable[[], datetime] = utc_now,
    path_allowed: Callable[[str], bool] | None = None,
) -> tuple[SQLiteAgentMemory | None, Sequence[Diagnostic]]:
    """Memoria o, se facoltativa e indisponibile, ``None`` con una diagnostica."""
    try:
        return (
            SQLiteAgentMemory(
                path,
                project_id=project_id,
                session_id=session_id,
                clock=clock,
                path_allowed=path_allowed,
            ),
            (),
        )
    except MemoryUnavailableError:
        if required:
            raise
        return None, (Diagnostic("memory_unavailable", "warning"),)


def policy_path_check(root: Path, policy: Any) -> Callable[[str], bool]:
    """Controllo dei riferimenti ``file:`` con la policy F004 (``FileAccessPolicy``)."""

    def allowed(relative: str) -> bool:
        if relative.startswith("/") or ".." in Path(relative).parts:
            return False
        return bool(policy.evaluate_path(root / relative).allowed)

    return allowed
