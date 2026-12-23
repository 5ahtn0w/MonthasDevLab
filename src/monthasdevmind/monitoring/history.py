"""F027 — storico delle analisi: registro append-only su SQLite.

Contratto:
- **un record = un'analisi conclusa**. Lo storico non registra l'avvio: un'analisi in corso
  non compare (risposta 16A dell'autore). Gli stati ammessi sono quelli finali di
  ``FINAL_STATUSES``; ``skipped`` è un giro pianificato e non partito, registrato perché
  «ogni esecuzione ha un record» (F025);
- **append-only nel database**: un trigger annulla ogni UPDATE; il DELETE passa solo dentro
  ``purge``, che apre e chiude il suo permesso nella stessa transazione. Una correzione è
  un record nuovo con ``corrects`` che indica quello corretto;
- **identità**: ``run_id`` scelto da chi scrive. Stesso ``run_id`` con lo stesso contenuto
  = nessuna scrittura (``append`` restituisce ``False``); stesso ``run_id`` con contenuto
  diverso = ``DuplicateRunError``;
- **scope**: lo storico è legato a un ``project_id``; un altro progetto nello stesso file non
  vede, non confronta e non cancella i record altrui;
- **tempo**: ``started_at`` e ``finished_at`` in UTC ISO-8601; ``duration_ms`` è misurata da
  chi esegue con un orologio monotono, non ricavata dalla differenza delle due date;
- **artefatti**: si conserva il riferimento (percorso relativo alla directory di stato), non
  il contenuto. Un riferimento il cui file non c'è più resta nel record e viene restituito
  con ``broken: true``;
- **ordine**: dal più recente, a parità per ``run_id``; pagine con cursore opaco;
- **conteggi aggregati** (``series``): calcolati dai record persistiti, mai da contatori in
  memoria;
- file 0600, query sempre parametrizzate, testi redatti (F043) e limitati.
"""

from __future__ import annotations

import json
import os
import sqlite3
from collections.abc import Mapping, Sequence
from contextlib import closing
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from monthasdevmind.observability import redact
from monthasdevmind.private_fs import open_private

__all__ = [
    "FINAL_STATUSES",
    "SCHEMA_VERSION",
    "AnalysisHistory",
    "AnalysisHistoryError",
    "AnalysisRunRecord",
    "DuplicateRunError",
    "HistoryQuery",
]

SCHEMA_VERSION = 1
FINAL_STATUSES = (
    "ok",
    "partial",
    "failed",
    "cancelled",
    "timed_out",
    "skipped",
    "unavailable",
)
MAX_LIMIT = 200
_MAX_TEXT = 500


class AnalysisHistoryError(Exception):
    """Errore dello storico con un ``code`` stabile e senza dettagli sensibili."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class DuplicateRunError(AnalysisHistoryError):
    """Stesso ``run_id`` con contenuto diverso."""

    def __init__(self) -> None:
        super().__init__("run_id_conflict")


def _iso(moment: datetime) -> str:
    if moment.tzinfo is None:
        raise AnalysisHistoryError("naive_datetime")
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _parse(text: str) -> datetime:
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=UTC)


@dataclass(frozen=True, slots=True)
class AnalysisRunRecord:
    """Un'analisi conclusa. ``counts`` sono interi con nome; ``artifact_refs`` percorsi
    relativi alla directory di stato."""

    run_id: str
    kind: str
    trigger: str
    status: str
    started_at: datetime
    finished_at: datetime
    duration_ms: int
    snapshot: str = ""
    counts: Mapping[str, int] = field(default_factory=dict)
    artifact_refs: tuple[str, ...] = ()
    reason: str = ""
    correlation_id: str = ""
    corrects: str = ""

    def __post_init__(self) -> None:
        if not self.run_id or not self.kind or not self.trigger:
            raise AnalysisHistoryError("record_incomplete")
        if self.status not in FINAL_STATUSES:
            raise AnalysisHistoryError("status_not_final")
        if self.duration_ms < 0 or self.finished_at < self.started_at:
            raise AnalysisHistoryError("invalid_duration")
        for name, value in self.counts.items():
            if not isinstance(value, int) or isinstance(value, bool):
                raise AnalysisHistoryError(f"count_not_integer:{name}")
        for ref in self.artifact_refs:
            path = Path(ref)
            if path.is_absolute() or ".." in path.parts:
                raise AnalysisHistoryError("artifact_ref_outside_state")

    def _payload(self) -> str:
        return json.dumps(
            {
                "kind": self.kind,
                "trigger": self.trigger,
                "status": self.status,
                "started_at": _iso(self.started_at),
                "finished_at": _iso(self.finished_at),
                "duration_ms": self.duration_ms,
                "snapshot": self.snapshot,
                "counts": dict(sorted(self.counts.items())),
                "artifact_refs": list(self.artifact_refs),
                "reason": redact(self.reason)[:_MAX_TEXT],
                "correlation_id": self.correlation_id,
                "corrects": self.corrects,
            },
            sort_keys=True,
            ensure_ascii=False,
        )

    def to_json(self, *, broken: Sequence[str] = ()) -> dict[str, Any]:
        document = json.loads(self._payload())
        document["run_id"] = self.run_id
        document["artifact_refs"] = [
            {"ref": ref, "broken": ref in broken} for ref in self.artifact_refs
        ]
        return document


@dataclass(frozen=True, slots=True)
class HistoryQuery:
    """Filtri di ``query``; ``since`` incluso, ``until`` escluso, sulla data di fine."""

    kind: str | None = None
    status: str | None = None
    trigger: str | None = None
    snapshot: str | None = None
    #: stesso identificativo degli eventi dello storico F030 nati da quell'analisi
    correlation_id: str | None = None
    since: datetime | None = None
    until: datetime | None = None
    limit: int = 50
    cursor: str | None = None


_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)",
    (
        "CREATE TABLE IF NOT EXISTS runs ("
        " project_id TEXT NOT NULL, run_id TEXT NOT NULL, kind TEXT NOT NULL,"
        " trigger_name TEXT NOT NULL, status TEXT NOT NULL, snapshot TEXT NOT NULL,"
        " finished_at TEXT NOT NULL, payload TEXT NOT NULL,"
        " PRIMARY KEY (project_id, run_id))"
    ),
    "CREATE INDEX IF NOT EXISTS runs_by_time ON runs (project_id, finished_at, run_id)",
    (
        "CREATE TRIGGER IF NOT EXISTS runs_no_update BEFORE UPDATE ON runs"
        " BEGIN SELECT RAISE(ABORT, 'append_only'); END"
    ),
    (
        "CREATE TRIGGER IF NOT EXISTS runs_no_delete BEFORE DELETE ON runs"
        " WHEN NOT EXISTS (SELECT 1 FROM meta WHERE key = 'purge_open')"
        " BEGIN SELECT RAISE(ABORT, 'append_only'); END"
    ),
)


class AnalysisHistory:
    """Storico delle analisi di un progetto. ``state_dir`` serve solo a dire se un
    artefatto esiste ancora."""

    def __init__(
        self, path: Path, *, project_id: str, state_dir: Path | None = None
    ) -> None:
        if not project_id:
            raise AnalysisHistoryError("project_required")
        self.path = path
        self.project_id = project_id
        self._state_dir = state_dir if state_dir is not None else path.parent
        self._prepare()

    # ── file e schema ──

    def _prepare(self) -> None:
        if self.path.is_symlink():
            raise AnalysisHistoryError("history_path_invalid")
        try:
            if not self.path.exists():
                self.path.parent.mkdir(parents=True, exist_ok=True)
                os.close(open_private(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL))
            with closing(self._connect()) as conn, conn:
                for statement in _SCHEMA:
                    conn.execute(statement)
                row = conn.execute(
                    "SELECT value FROM meta WHERE key = 'schema_version'"
                ).fetchone()
                if row is None:
                    conn.execute(
                        "INSERT INTO meta VALUES ('schema_version', ?)",
                        (str(SCHEMA_VERSION),),
                    )
                elif int(row[0]) != SCHEMA_VERSION:
                    raise AnalysisHistoryError("schema_version_unsupported")
                # un purge interrotto non deve lasciare il DELETE aperto
                conn.execute("DELETE FROM meta WHERE key = 'purge_open'")
        except (OSError, sqlite3.Error) as error:
            raise AnalysisHistoryError("history_unreadable") from error

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        conn.execute("PRAGMA secure_delete = ON")
        return conn

    # ── scrittura ──

    def append(self, record: AnalysisRunRecord) -> bool:
        """Aggiunge il record. ``False`` se era già presente identico."""
        payload = record._payload()
        try:
            with closing(self._connect()) as conn:
                conn.execute("BEGIN IMMEDIATE")
                try:
                    row = conn.execute(
                        "SELECT payload FROM runs WHERE project_id = ? AND run_id = ?",
                        (self.project_id, record.run_id),
                    ).fetchone()
                    if row is not None:
                        conn.execute("ROLLBACK")
                        if row[0] == payload:
                            return False
                        raise DuplicateRunError
                    conn.execute(
                        "INSERT INTO runs VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        (
                            self.project_id,
                            record.run_id,
                            record.kind,
                            record.trigger,
                            record.status,
                            record.snapshot,
                            _iso(record.finished_at),
                            payload,
                        ),
                    )
                    conn.execute("COMMIT")
                except sqlite3.Error:
                    conn.execute("ROLLBACK")
                    raise
        except sqlite3.Error as error:
            raise AnalysisHistoryError("history_write_failed") from error
        return True

    # ── lettura ──

    @staticmethod
    def _record(run_id: str, payload: str) -> AnalysisRunRecord:
        raw = json.loads(payload)
        return AnalysisRunRecord(
            run_id=run_id,
            kind=raw["kind"],
            trigger=raw["trigger"],
            status=raw["status"],
            started_at=_parse(raw["started_at"]),
            finished_at=_parse(raw["finished_at"]),
            duration_ms=raw["duration_ms"],
            snapshot=raw["snapshot"],
            counts=raw["counts"],
            artifact_refs=tuple(raw["artifact_refs"]),
            reason=raw["reason"],
            correlation_id=raw["correlation_id"],
            corrects=raw["corrects"],
        )

    def broken_refs(self, record: AnalysisRunRecord) -> tuple[str, ...]:
        """Riferimenti il cui file non esiste più sotto la directory di stato."""
        return tuple(
            ref for ref in record.artifact_refs if not (self._state_dir / ref).is_file()
        )

    def get(self, run_id: str) -> AnalysisRunRecord | None:
        try:
            with closing(self._connect()) as conn:
                row = conn.execute(
                    "SELECT payload FROM runs WHERE project_id = ? AND run_id = ?",
                    (self.project_id, run_id),
                ).fetchone()
        except sqlite3.Error as error:
            raise AnalysisHistoryError("history_unreadable") from error
        return None if row is None else self._record(run_id, row[0])

    def query(
        self, query: HistoryQuery | None = None
    ) -> tuple[list[AnalysisRunRecord], str | None]:
        """Pagina di record dal più recente e cursore della successiva (o ``None``)."""
        q = query or HistoryQuery()
        if not 1 <= q.limit <= MAX_LIMIT:
            raise AnalysisHistoryError("invalid_limit")
        clauses, values = ["project_id = ?"], [self.project_id]
        for column, value in (
            ("kind", q.kind),
            ("status", q.status),
            ("trigger_name", q.trigger),
            ("snapshot", q.snapshot),
        ):
            if value is not None:
                clauses.append(f"{column} = ?")
                values.append(value)
        if q.correlation_id is not None:
            clauses.append("json_extract(payload, '$.correlation_id') = ?")
            values.append(q.correlation_id)
        if q.since is not None:
            clauses.append("finished_at >= ?")
            values.append(_iso(q.since))
        if q.until is not None:
            clauses.append("finished_at < ?")
            values.append(_iso(q.until))
        if q.cursor is not None:
            at, _, run_id = q.cursor.partition("|")
            if not at or not run_id:
                raise AnalysisHistoryError("invalid_cursor")
            clauses.append("(finished_at < ? OR (finished_at = ? AND run_id > ?))")
            values.extend([at, at, run_id])
        sql = (
            "SELECT run_id, payload, finished_at FROM runs WHERE "
            + " AND ".join(clauses)
            + " ORDER BY finished_at DESC, run_id ASC LIMIT ?"
        )
        try:
            with closing(self._connect()) as conn:
                rows = conn.execute(sql, (*values, q.limit + 1)).fetchall()
        except sqlite3.Error as error:
            raise AnalysisHistoryError("history_unreadable") from error
        page = rows[: q.limit]
        cursor = f"{page[-1][2]}|{page[-1][0]}" if len(rows) > q.limit else None
        return [self._record(run_id, payload) for run_id, payload, _ in page], cursor

    def compare(self, first: str, second: str) -> dict[str, Any]:
        """Differenza dei conteggi fra due run dello stesso progetto (``second - first``).

        Un conteggio presente da una sola parte è riportato con ``None`` dall'altra: una
        misura assente non è uno zero.
        """
        a, b = self.get(first), self.get(second)
        if a is None or b is None:
            raise AnalysisHistoryError("run_not_found")
        counts = {}
        for name in sorted(set(a.counts) | set(b.counts)):
            before, after = a.counts.get(name), b.counts.get(name)
            delta = None if before is None or after is None else after - before
            counts[name] = {"first": before, "second": after, "delta": delta}
        return {
            "first": first,
            "second": second,
            "comparable": a.kind == b.kind,
            "kind": [a.kind, b.kind],
            "status": [a.status, b.status],
            "snapshot": [a.snapshot, b.snapshot],
            "duration_ms": [a.duration_ms, b.duration_ms],
            "counts": counts,
        }

    def series(
        self, *, kind: str | None = None, since: datetime | None = None
    ) -> list[dict[str, Any]]:
        """Serie giornaliera (UTC) per tipo: quante analisi, per stato, durata totale."""
        clauses, values = ["project_id = ?"], [self.project_id]
        if kind is not None:
            clauses.append("kind = ?")
            values.append(kind)
        if since is not None:
            clauses.append("finished_at >= ?")
            values.append(_iso(since))
        sql = (
            "SELECT substr(finished_at, 1, 10), kind, status, COUNT(*),"
            " SUM(json_extract(payload, '$.duration_ms')) FROM runs WHERE "
            + " AND ".join(clauses)
            + " GROUP BY 1, 2, 3 ORDER BY 1, 2, 3"
        )
        try:
            with closing(self._connect()) as conn:
                rows = conn.execute(sql, values).fetchall()
        except sqlite3.Error as error:
            raise AnalysisHistoryError("history_unreadable") from error
        buckets: dict[tuple[str, str], dict[str, Any]] = {}
        for day, row_kind, status, count, duration in rows:
            bucket = buckets.setdefault(
                (day, row_kind),
                {
                    "day": day,
                    "kind": row_kind,
                    "runs": 0,
                    "by_status": {},
                    "duration_ms": 0,
                },
            )
            bucket["runs"] += count
            bucket["by_status"][status] = count
            bucket["duration_ms"] += int(duration or 0)
        return [buckets[key] for key in sorted(buckets)]

    # ── ritenzione ──

    def purge(self, *, before: datetime, keep_last: int = 0) -> int:
        """Cancella i record del progetto finiti prima di ``before``, tenendo comunque i
        ``keep_last`` più recenti. Una sola transazione: o tutti o nessuno."""
        if keep_last < 0:
            raise AnalysisHistoryError("invalid_retention")
        try:
            with closing(self._connect()) as conn:
                conn.execute("BEGIN IMMEDIATE")
                try:
                    conn.execute("INSERT INTO meta VALUES ('purge_open', '1')")
                    removed = conn.execute(
                        "DELETE FROM runs WHERE project_id = ? AND finished_at < ?"
                        " AND run_id NOT IN (SELECT run_id FROM runs WHERE project_id = ?"
                        " ORDER BY finished_at DESC, run_id ASC LIMIT ?)",
                        (self.project_id, _iso(before), self.project_id, keep_last),
                    ).rowcount
                    conn.execute("DELETE FROM meta WHERE key = 'purge_open'")
                    conn.execute("COMMIT")
                except sqlite3.Error:
                    conn.execute("ROLLBACK")
                    raise
        except sqlite3.Error as error:
            raise AnalysisHistoryError("history_write_failed") from error
        return int(removed)
