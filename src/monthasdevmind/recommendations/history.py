"""F030 — storico delle raccomandazioni: event store append-only su SQLite.

Contratto:
- **append-only nel database**: trigger che annullano ogni UPDATE e ogni DELETE sugli eventi
  (l'unica eccezione è la ritenzione esplicita, sotto); nessuna colonna di stato mutabile: la
  vista corrente si ricostruisce piegando gli eventi di ogni flusso;
- **flusso** (``stream_id``) = una raccomandazione nel tempo, legata da ``fingerprint`` (F028)
  alle sue ricorrenze fra snapshot. Le versioni partono da 1; ``append`` richiede
  ``expected_version`` (concorrenza ottimistica): versione diversa = ``VersionConflictError``;
  ``UNIQUE(project, stream, version)`` e ``BEGIN IMMEDIATE`` chiudono la corsa fra connessioni;
- **transizioni** (``TRANSITIONS``, verificate prima di scrivere):

  | evento | da | a |
  |---|---|---|
  | created | — | open |
  | updated (ricorrenza o nuova versione) | open, accepted, rejected, dismissed | invariato (*) |
  | accepted | open | accepted |
  | rejected | open | rejected |
  | implemented | accepted | implemented |
  | dismissed | open, accepted | dismissed |
  | superseded (``superseded_by`` obbligatorio) | open, accepted | superseded |

  (*) un'accettazione vale per ciò che la persona ha letto: un ``updated`` che cambia la
  sostanza di un flusso ``accepted`` (regola, bersaglio, file, titolo o soluzione: vedi
  ``decision_digest``) lo riporta a ``open`` e va deciso di nuovo. Rifiutati e archiviati
  restano chiusi;
- **la lettura rivalida**: ``_fold`` non si fida di ciò che trova. Versioni non contigue da 1,
  un evento non ammesso dallo stato in cui arriva o un payload illeggibile danno
  ``corrupt_stream`` (i trigger fermano UPDATE e DELETE, non un INSERT fatto a mano);
- ``record_snapshot`` registra un risultato F028: impronta nuova = ``created``; impronta nota in
  un flusso vivo = ``updated`` solo se lo snapshot è nuovo (stesso snapshot due volte = zero
  eventi); ricorrenza di un rifiutato o archiviato = ``updated`` che **non riapre**; ricorrenza
  dopo ``implemented`` = flusso nuovo con ``recurrence_of`` e ``regression``; una raccomandazione
  che sparisce dallo snapshot non diventa mai ``implemented`` da sola (soprattutto se l'analisi
  era parziale): lo decide una persona con l'evento esplicito;
- ``accepted`` non concede permessi: nessuna azione parte dallo storico (F023/F036);
- **scope**: il repository è legato a un ``project_id``; un altro progetto nello stesso file
  non vede né scrive i flussi altrui. Attore e origine sono obbligatori su ogni evento,
  ``correlation_id`` (F043 ``CorrelationContext``) è salvato e filtrabile, ed è lo stesso del
  record F027 dell'analisi che ha scritto l'evento (``recommendations record`` e il job
  ``recommendations`` del monitor): da un'analisi si risale ai flussi toccati e viceversa;
- **ritenzione**: nessuna cancellazione automatica. ``purge_terminal_before`` toglie solo flussi
  INTERI in stato finale con l'ultimo evento prima della data data, e lo annota in ``purges``
  (anch'essa append-only): la storia di un flusso non si accorcia mai a metà;
- file 0600 con ``secure_delete``, versione di schema in ``meta``; payload redatti e limitati.
"""

from __future__ import annotations

import json
import os
import sqlite3
from collections import Counter
from collections.abc import Callable, Mapping
from contextlib import closing
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

from monthasdevmind.observability import CorrelationContext, redact
from monthasdevmind.recommendations.generator import (
    Category,
    GenerationResult,
    Recommendation,
    RecommendationStatus,
    Severity,
    _digest,
)

__all__ = [
    "SCHEMA_VERSION",
    "TRANSITIONS",
    "EventType",
    "HistoryError",
    "HistoryUnavailableError",
    "InvalidTransitionError",
    "RecommendationEvent",
    "RecommendationNotFoundError",
    "RecommendationQuery",
    "RecommendationRepository",
    "RecommendationView",
    "RecordSummary",
    "VersionConflictError",
    "decision_digest",
]

SCHEMA_VERSION = 1
MAX_PAYLOAD = 64 * 1024
MAX_PAGE = 500
S = RecommendationStatus


class EventType(StrEnum):
    CREATED = "created"
    UPDATED = "updated"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    IMPLEMENTED = "implemented"
    DISMISSED = "dismissed"
    SUPERSEDED = "superseded"


TRANSITIONS: Mapping[EventType, tuple[frozenset, S | None]] = {
    EventType.CREATED: (frozenset({None}), S.OPEN),
    EventType.UPDATED: (frozenset({S.OPEN, S.ACCEPTED, S.REJECTED, S.DISMISSED}), None),
    EventType.ACCEPTED: (frozenset({S.OPEN}), S.ACCEPTED),
    EventType.REJECTED: (frozenset({S.OPEN}), S.REJECTED),
    EventType.IMPLEMENTED: (frozenset({S.ACCEPTED}), S.IMPLEMENTED),
    EventType.DISMISSED: (frozenset({S.OPEN, S.ACCEPTED}), S.DISMISSED),
    EventType.SUPERSEDED: (frozenset({S.OPEN, S.ACCEPTED}), S.SUPERSEDED),
}
_SKIPPABLE = frozenset({"payload_too_large", "secret_in_payload"})
TERMINAL = frozenset({S.IMPLEMENTED, S.REJECTED, S.DISMISSED, S.SUPERSEDED})


def decision_digest(rec: Recommendation) -> str:
    """Impronta di ciò che una persona accetta: cambia quando cambia la sostanza della
    raccomandazione, non quando cambiano snapshot, conteggi o evidenze della stessa cosa."""
    return _digest(
        rec.rule_id,
        str(rec.category),
        rec.target,
        "\x00".join(sorted(rec.affected_files)),
        rec.title,
        rec.proposed_solution,
    )


class HistoryError(Exception):
    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(code)
        self.code = code
        self.detail = detail


class HistoryUnavailableError(HistoryError):
    pass


class RecommendationNotFoundError(HistoryError):
    def __init__(self, stream_id: str) -> None:
        super().__init__("recommendation_not_found", stream_id)


class InvalidTransitionError(HistoryError):
    def __init__(self, event: str, status: str | None) -> None:
        super().__init__("invalid_transition", f"{event} da {status or 'nessuno'}")


class VersionConflictError(HistoryError):
    def __init__(self, expected: int, current: int) -> None:
        super().__init__("version_conflict", f"attesa {expected}, attuale {current}")
        self.expected = expected
        self.current = current


@dataclass(frozen=True, slots=True)
class RecommendationEvent:
    seq: int
    stream_id: str
    version: int
    type: EventType
    actor: str
    origin: str
    occurred_at: datetime
    fingerprint: str
    snapshot_id: str | None
    correlation_id: str | None
    payload: Mapping[str, Any]

    def to_json(self) -> dict[str, Any]:
        return {
            "seq": self.seq,
            "stream_id": self.stream_id,
            "version": self.version,
            "type": str(self.type),
            "actor": self.actor,
            "origin": self.origin,
            "occurred_at": self.occurred_at.isoformat(),
            "fingerprint": self.fingerprint,
            "snapshot_id": self.snapshot_id,
            "correlation_id": self.correlation_id,
            "payload": dict(self.payload),
        }


@dataclass(slots=True)
class RecommendationView:
    """Stato corrente ricostruito dagli eventi: mai letto da una colonna mutabile."""

    stream_id: str
    fingerprint: str
    status: S
    version: int
    recommendation: Recommendation
    first_snapshot: str | None
    last_snapshot: str | None
    snapshots: int
    created_at: datetime
    updated_at: datetime
    superseded_by: str | None = None
    recurrence_of: str | None = None
    regression: bool = False

    def to_json(self) -> dict[str, Any]:
        rec = self.recommendation
        return {
            "stream_id": self.stream_id,
            "fingerprint": self.fingerprint,
            "status": str(self.status),
            "version": self.version,
            "category": str(rec.category),
            "severity": str(rec.severity),
            "rule_id": rec.rule_id,
            "title": rec.title,
            "target": rec.target,
            "hypothesis": rec.hypothesis,
            "first_snapshot": self.first_snapshot,
            "last_snapshot": self.last_snapshot,
            "snapshots": self.snapshots,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "superseded_by": self.superseded_by,
            "recurrence_of": self.recurrence_of,
            "regression": self.regression,
            "recommendation": {**rec.to_json(), "status": str(self.status)},
        }


@dataclass(frozen=True, slots=True)
class RecommendationQuery:
    status: str | None = None
    category: str | None = None
    severity: str | None = None
    rule_id: str | None = None
    fingerprint: str | None = None
    correlation_id: str | None = None
    limit: int = 50
    offset: int = 0

    def __post_init__(self) -> None:
        if isinstance(self.limit, bool) or not 1 <= self.limit <= MAX_PAGE:
            raise HistoryError("invalid_limit")
        if isinstance(self.offset, bool) or self.offset < 0:
            raise HistoryError("invalid_offset")
        if self.status is not None and self.status not in set(S):
            raise HistoryError("invalid_status")
        if self.category is not None and self.category not in set(Category):
            raise HistoryError("invalid_category")
        if self.severity is not None and self.severity not in set(Severity):
            raise HistoryError("invalid_severity")


@dataclass(slots=True)
class Page:
    items: list[RecommendationView]
    total: int
    offset: int
    next_offset: int | None

    def to_json(self) -> dict[str, Any]:
        return {
            "total": self.total,
            "offset": self.offset,
            "next_offset": self.next_offset,
            "items": [v.to_json() for v in self.items],
        }


@dataclass(slots=True)
class RecordSummary:
    snapshot_id: str
    created: list[str] = field(default_factory=list)
    updated: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    regressions: list[str] = field(default_factory=list)
    observed_closed: list[str] = field(
        default_factory=list
    )  # rifiutati/archiviati, non riaperti
    skipped_superseded: list[str] = field(default_factory=list)
    # accettati il cui contenuto è cambiato: tornano open e vanno decisi di nuovo
    reopened: list[str] = field(default_factory=list)
    # raccomandazioni non registrabili (id, codice): le altre dello snapshot entrano comunque
    skipped: list[tuple[str, str]] = field(default_factory=list)
    complete: bool = True

    def to_json(self) -> dict[str, Any]:
        return {
            "snapshot_id": self.snapshot_id,
            "complete": self.complete,
            "counts": {
                k: len(getattr(self, k))
                for k in (
                    "created",
                    "updated",
                    "unchanged",
                    "regressions",
                    "observed_closed",
                    "skipped_superseded",
                    "reopened",
                    "skipped",
                )
            },
            "created": self.created,
            "regressions": self.regressions,
            "reopened": self.reopened,
            "skipped": [{"id": i, "reason": r} for i, r in self.skipped],
        }


_DDL = (
    "CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)",
    (
        "CREATE TABLE IF NOT EXISTS events (seq INTEGER PRIMARY KEY AUTOINCREMENT,"
        " project TEXT NOT NULL, stream TEXT NOT NULL, version INTEGER NOT NULL,"
        " type TEXT NOT NULL, actor TEXT NOT NULL, origin TEXT NOT NULL,"
        " occurred_at TEXT NOT NULL, fingerprint TEXT NOT NULL, snapshot TEXT,"
        " correlation TEXT, payload TEXT NOT NULL, UNIQUE (project, stream, version))"
    ),
    "CREATE INDEX IF NOT EXISTS events_fp ON events (project, fingerprint)",
    (
        "CREATE TABLE IF NOT EXISTS purges (seq INTEGER PRIMARY KEY AUTOINCREMENT,"
        " project TEXT NOT NULL, actor TEXT NOT NULL, cutoff TEXT NOT NULL,"
        " streams INTEGER NOT NULL, events INTEGER NOT NULL, occurred_at TEXT NOT NULL)"
    ),
    (
        "CREATE TRIGGER IF NOT EXISTS events_no_update BEFORE UPDATE ON events"
        " BEGIN SELECT RAISE(ABORT, 'append_only'); END"
    ),
    (
        "CREATE TRIGGER IF NOT EXISTS events_no_delete BEFORE DELETE ON events"
        " WHEN (SELECT value FROM meta WHERE key = 'purge_open') IS NOT '1'"
        " BEGIN SELECT RAISE(ABORT, 'append_only'); END"
    ),
    (
        "CREATE TRIGGER IF NOT EXISTS purges_no_change BEFORE UPDATE ON purges"
        " BEGIN SELECT RAISE(ABORT, 'append_only'); END"
    ),
    (
        "CREATE TRIGGER IF NOT EXISTS purges_no_delete BEFORE DELETE ON purges"
        " BEGIN SELECT RAISE(ABORT, 'append_only'); END"
    ),
)


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _label(value: str, code: str) -> str:
    value = str(value).strip()
    if not value or len(value) > 64 or redact(value, home="") != value:
        raise HistoryError(code)
    return value


class RecommendationRepository:
    def __init__(
        self,
        path: Path,
        *,
        project_id: str,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self.path = Path(path)
        self.project_id = _label(project_id, "invalid_project")
        self._clock = clock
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
                conn.execute("INSERT OR IGNORE INTO meta VALUES ('purge_open', '0')")
                row = conn.execute(
                    "SELECT value FROM meta WHERE key = 'schema_version'"
                ).fetchone()
        except (OSError, sqlite3.Error) as error:
            raise HistoryUnavailableError("history_unavailable") from error
        if row is None or row[0] != str(SCHEMA_VERSION):
            raise HistoryError("unsupported_schema_version")

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        conn.execute("PRAGMA secure_delete = ON")
        return conn

    # ── lettura ──

    def _rows(
        self, conn, where: str = "", params: tuple = ()
    ) -> list[RecommendationEvent]:
        rows = conn.execute(
            "SELECT seq, stream, version, type, actor, origin, occurred_at, fingerprint,"
            " snapshot, correlation, payload FROM events WHERE project = ?"
            + where
            + " ORDER BY stream, version",
            (self.project_id, *params),
        ).fetchall()
        return [
            RecommendationEvent(
                r[0],
                r[1],
                r[2],
                EventType(r[3]),
                r[4],
                r[5],
                datetime.fromisoformat(r[6]),
                r[7],
                r[8],
                r[9],
                json.loads(r[10]),
            )
            for r in rows
        ]

    @staticmethod
    def _fold(events: list[RecommendationEvent]) -> RecommendationView:
        """Stato corrente di un flusso. Rivalida ogni evento: non si fida del database."""
        view: RecommendationView | None = None
        snapshots: set[str] = set()
        stream = events[0].stream_id if events else ""
        for expected, ev in enumerate(events, start=1):
            if ev.version != expected:
                raise HistoryError("corrupt_stream", stream)
            status = view.status if view is not None else None
            if status not in TRANSITIONS[ev.type][0]:
                raise HistoryError("corrupt_stream", stream)
            if ev.snapshot_id:
                snapshots.add(ev.snapshot_id)
            rec = None
            if "recommendation" in ev.payload:
                try:
                    rec = Recommendation.from_json(ev.payload["recommendation"])
                except (ValueError, AttributeError) as error:
                    raise HistoryError("corrupt_stream", stream) from error
            if ev.type is EventType.CREATED:
                if rec is None:
                    raise HistoryError("corrupt_stream", stream)
                view = RecommendationView(
                    ev.stream_id,
                    ev.fingerprint,
                    S.OPEN,
                    ev.version,
                    rec,
                    ev.snapshot_id,
                    ev.snapshot_id,
                    0,
                    ev.occurred_at,
                    ev.occurred_at,
                    recurrence_of=ev.payload.get("recurrence_of"),
                    regression=bool(ev.payload.get("regression")),
                )
                continue
            target = TRANSITIONS[ev.type][1]
            if target is not None:
                view.status = target
            if ev.type is EventType.UPDATED and rec is not None:
                if view.status is S.ACCEPTED and decision_digest(
                    rec
                ) != decision_digest(view.recommendation):
                    # l'accettazione valeva per il contenuto letto: questo è un altro
                    view.status = S.OPEN
                view.recommendation = rec
            if ev.type is EventType.SUPERSEDED:
                view.superseded_by = ev.payload.get("superseded_by")
            if ev.snapshot_id:
                view.last_snapshot = ev.snapshot_id
            view.version = ev.version
            view.updated_at = ev.occurred_at
        if view is None:
            raise HistoryError("corrupt_stream")
        view.snapshots = len(snapshots)
        return view

    def events(self, stream_id: str) -> tuple[RecommendationEvent, ...]:
        with closing(self._connect()) as conn:
            events = self._rows(conn, " AND stream = ?", (stream_id,))
        if not events:
            raise RecommendationNotFoundError(stream_id)
        return tuple(events)

    def get(self, stream_id: str) -> RecommendationView:
        return self._fold(list(self.events(stream_id)))

    def _views(self, conn) -> list[RecommendationView]:
        by_stream: dict[str, list[RecommendationEvent]] = {}
        for ev in self._rows(conn):
            by_stream.setdefault(ev.stream_id, []).append(ev)
        return [self._fold(evs) for _, evs in sorted(by_stream.items())]

    def views(self) -> list[RecommendationView]:
        with closing(self._connect()) as conn:
            return self._views(conn)

    def query(self, q: RecommendationQuery = RecommendationQuery()) -> Page:
        with closing(self._connect()) as conn:
            views = self._views(conn)
            streams_by_corr = None
            if q.correlation_id is not None:
                streams_by_corr = {
                    r[0]
                    for r in conn.execute(
                        "SELECT DISTINCT stream FROM events WHERE project = ? AND correlation = ?",
                        (self.project_id, q.correlation_id),
                    )
                }
        selected = [
            v
            for v in views
            if (q.status is None or str(v.status) == q.status)
            and (q.category is None or str(v.recommendation.category) == q.category)
            and (q.severity is None or str(v.recommendation.severity) == q.severity)
            and (q.rule_id is None or v.recommendation.rule_id == q.rule_id)
            and (q.fingerprint is None or v.fingerprint == q.fingerprint)
            and (streams_by_corr is None or v.stream_id in streams_by_corr)
        ]
        page = selected[q.offset : q.offset + q.limit]
        nxt = q.offset + len(page)
        return Page(page, len(selected), q.offset, nxt if nxt < len(selected) else None)

    def trend(self) -> dict[str, Any]:
        """Conteggi della vista corrente per categoria e stato, e flussi creati per giorno UTC."""
        views = self.views()
        by_cat_status = Counter(
            (str(v.recommendation.category), str(v.status)) for v in views
        )
        per_day = Counter(v.created_at.date().isoformat() for v in views)
        return {
            "total": len(views),
            "by_status": dict(sorted(Counter(str(v.status) for v in views).items())),
            "by_category_status": [
                {"category": c, "status": s, "count": n}
                for (c, s), n in sorted(by_cat_status.items())
            ],
            "created_per_day": dict(sorted(per_day.items())),
            "regressions": sum(v.regression for v in views),
        }

    # ── scrittura ──

    def _insert(
        self,
        conn,
        stream_id: str,
        event: EventType,
        *,
        expected_version: int,
        actor: str,
        origin: str,
        fingerprint: str | None = None,
        snapshot_id: str | None = None,
        payload: Mapping[str, Any] | None = None,
        correlation_id: str | None = None,
    ) -> RecommendationEvent:
        actor = _label(actor, "invalid_actor")
        origin = _label(origin, "invalid_origin")
        current = self._rows(conn, " AND stream = ?", (stream_id,))
        version = current[-1].version if current else 0
        if expected_version != version:
            raise VersionConflictError(expected_version, version)
        status = self._fold(current).status if current else None
        allowed, _ = TRANSITIONS[EventType(event)]
        if status not in allowed:
            raise InvalidTransitionError(str(event), str(status) if status else None)
        payload = dict(payload or {})
        if event is EventType.SUPERSEDED and not payload.get("superseded_by"):
            raise HistoryError("superseded_by_required")
        if event in (EventType.CREATED,) and "recommendation" not in payload:
            raise HistoryError("recommendation_required")
        if event is EventType.SUPERSEDED and payload["superseded_by"] == stream_id:
            raise HistoryError("superseded_by_self")
        fingerprint = fingerprint or (current[0].fingerprint if current else "")
        if not fingerprint:
            raise HistoryError("fingerprint_required")
        if "recommendation" in payload:
            # ciò che si scrive deve potersi rileggere, ed essere la raccomandazione del flusso
            try:
                written = Recommendation.from_json(payload["recommendation"])
            except (ValueError, AttributeError):
                raise HistoryError("invalid_recommendation") from None
            if written.fingerprint != fingerprint:
                raise HistoryError("fingerprint_mismatch")
        text = json.dumps(payload, ensure_ascii=False, sort_keys=True)
        if len(text) > MAX_PAYLOAD:
            raise HistoryError("payload_too_large")
        if redact(text, home="") != text:
            raise HistoryError("secret_in_payload")
        correlation = correlation_id or CorrelationContext.current()
        now = self._clock().astimezone(UTC)
        try:
            cur = conn.execute(
                "INSERT INTO events (project, stream, version, type, actor, origin,"
                " occurred_at, fingerprint, snapshot, correlation, payload)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    self.project_id,
                    stream_id,
                    version + 1,
                    str(event),
                    actor,
                    origin,
                    now.isoformat(),
                    fingerprint,
                    snapshot_id,
                    correlation,
                    text,
                ),
            )
        except (
            sqlite3.IntegrityError
        ) as error:  # corsa persa contro un'altra connessione
            raise VersionConflictError(expected_version, version + 1) from error
        return RecommendationEvent(
            cur.lastrowid,
            stream_id,
            version + 1,
            EventType(event),
            actor,
            origin,
            now,
            fingerprint,
            snapshot_id,
            correlation,
            payload,
        )

    def append(
        self,
        stream_id: str,
        event: EventType | str,
        *,
        expected_version: int,
        actor: str,
        origin: str,
        payload: Mapping[str, Any] | None = None,
        correlation_id: str | None = None,
    ) -> RecommendationEvent:
        """Evento manuale su un flusso esistente (accepted, rejected, …)."""
        try:
            event = EventType(event)
        except ValueError:
            raise HistoryError("invalid_event") from None
        if event is EventType.CREATED:
            raise HistoryError("use_record_snapshot")
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                if not self._rows(conn, " AND stream = ?", (stream_id,)):
                    raise RecommendationNotFoundError(stream_id)
                if event is EventType.SUPERSEDED:
                    successor = (payload or {}).get("superseded_by")
                    if successor and not self._rows(
                        conn, " AND stream = ?", (successor,)
                    ):
                        raise RecommendationNotFoundError(successor)
                out = self._insert(
                    conn,
                    stream_id,
                    event,
                    expected_version=expected_version,
                    actor=actor,
                    origin=origin,
                    payload=payload,
                    correlation_id=correlation_id,
                )
                conn.execute("COMMIT")
                return out
            except BaseException:
                conn.execute("ROLLBACK")
                raise

    def record_snapshot(
        self,
        result: GenerationResult,
        *,
        actor: str,
        origin: str = "generate",
        correlation_id: str | None = None,
    ) -> RecordSummary:
        """Registra un risultato F028; idempotente sullo stesso snapshot (vedi docstring)."""
        summary = RecordSummary(result.snapshot_id, complete=result.complete)
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                by_fp: dict[str, list[list[RecommendationEvent]]] = {}
                streams: dict[str, list[RecommendationEvent]] = {}
                for ev in self._rows(conn):
                    streams.setdefault(ev.stream_id, []).append(ev)
                # famiglia di un'impronta in ordine di nascita (seq), non di nome
                for evs in sorted(streams.values(), key=lambda e: e[0].seq):
                    by_fp.setdefault(evs[0].fingerprint, []).append(evs)
                for rec in result.recommendations:
                    try:
                        self._record_one(
                            conn, rec, by_fp, summary, actor, origin, correlation_id
                        )
                    except HistoryError as error:
                        # rifiuti decisi PRIMA di scrivere: nessuna riga a metà. Il resto
                        # dello snapshot entra, e chi chiama vede cosa è rimasto fuori
                        if error.code not in _SKIPPABLE:
                            raise
                        summary.skipped.append((rec.id, error.code))
                conn.execute("COMMIT")
            except BaseException:
                conn.execute("ROLLBACK")
                raise
        return summary

    def _new_stream(self, conn, rec: Recommendation) -> str:
        """Nome nuovo da (impronta, snapshot), mai uno già presente: anche dopo una ritenzione."""
        # si parte dal numero di ritenzioni: un flusso purgato non rinasce con lo stesso
        # nome, quindi non eredita la storia né il feedback di quello che c'era prima
        n = conn.execute(
            "SELECT COUNT(*) FROM purges WHERE project = ?", (self.project_id,)
        ).fetchone()[0]
        while True:
            stream = "rh-" + _digest(rec.fingerprint, rec.snapshot_id, n)[:16]
            if not conn.execute(
                "SELECT 1 FROM events WHERE project = ? AND stream = ? LIMIT 1",
                (self.project_id, stream),
            ).fetchone():
                return stream
            n += 1

    def _record_one(
        self, conn, rec, by_fp, summary, actor, origin, correlation_id
    ) -> None:
        payload = {"recommendation": rec.to_json()}
        family = by_fp.get(rec.fingerprint, [])
        common = {
            "actor": actor,
            "origin": origin,
            "snapshot_id": rec.snapshot_id,
            "correlation_id": correlation_id,
        }
        if not family:
            stream = self._new_stream(conn, rec)
            born = self._insert(
                conn,
                stream,
                EventType.CREATED,
                expected_version=0,
                fingerprint=rec.fingerprint,
                payload=payload,
                **common,
            )
            # la stessa impronta due volte nello stesso risultato è lo stesso flusso
            by_fp.setdefault(rec.fingerprint, []).append([born])
            summary.created.append(stream)
            return
        latest = family[-1]
        view = self._fold(latest)
        if view.status is S.IMPLEMENTED:
            # prima del controllo «snapshot già visto»: una correzione annullata riporta
            # lo stesso contenuto (stesso snapshot) ed è comunque una regressione
            stream = self._new_stream(conn, rec)
            payload |= {"recurrence_of": view.stream_id, "regression": True}
            born = self._insert(
                conn,
                stream,
                EventType.CREATED,
                expected_version=0,
                fingerprint=rec.fingerprint,
                payload=payload,
                **common,
            )
            family.append([born])
            summary.regressions.append(stream)
            return
        # «già visto» vale solo se è l'ultimo snapshot del flusso: tornando a uno
        # snapshot precedente (s1 → s2 → s1) il contenuto va riallineato a quello di ora
        if view.last_snapshot == rec.snapshot_id:
            summary.unchanged.append(view.stream_id)
            return
        if view.status is S.SUPERSEDED:
            summary.skipped_superseded.append(view.stream_id)
            return
        latest.append(
            self._insert(
                conn,
                view.stream_id,
                EventType.UPDATED,
                expected_version=view.version,
                payload=payload,
                **common,
            )
        )
        if view.status in (S.REJECTED, S.DISMISSED):
            summary.observed_closed.append(view.stream_id)
        elif view.status is S.ACCEPTED and decision_digest(rec) != decision_digest(
            view.recommendation
        ):
            summary.reopened.append(view.stream_id)
        else:
            summary.updated.append(view.stream_id)

    # ── ritenzione ──

    def purge_terminal_before(self, cutoff: datetime, *, actor: str) -> dict[str, int]:
        """Toglie flussi INTERI in stato finale con ultimo evento < cutoff; annotato in purges."""
        actor = _label(actor, "invalid_actor")
        cutoff = cutoff.astimezone(UTC)
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                doomed = [
                    v.stream_id
                    for v in self._views(conn)
                    if v.status in TERMINAL and v.updated_at < cutoff
                ]
                conn.execute("UPDATE meta SET value = '1' WHERE key = 'purge_open'")
                removed = 0
                for stream in doomed:
                    removed += conn.execute(
                        "DELETE FROM events WHERE project = ? AND stream = ?",
                        (self.project_id, stream),
                    ).rowcount
                conn.execute("UPDATE meta SET value = '0' WHERE key = 'purge_open'")
                conn.execute(
                    "INSERT INTO purges (project, actor, cutoff, streams, events, occurred_at)"
                    " VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        self.project_id,
                        actor,
                        cutoff.isoformat(),
                        len(doomed),
                        removed,
                        self._clock().astimezone(UTC).isoformat(),
                    ),
                )
                conn.execute("COMMIT")
            except BaseException:
                conn.execute("ROLLBACK")
                raise
        return {"streams": len(doomed), "events": removed}
