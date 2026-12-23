"""F031 — feedback sulle raccomandazioni: record immutabili, aggregati tracciabili, nessun auto-apprendimento.

Contratto:
- un feedback riguarda un flusso dello storico F030 che esiste nel progetto (altrimenti
  ``recommendation_not_found``) e porta: utile sì/no, ``reason`` dall'enum versionato
  (accurate, inaccurate, duplicate, not_actionable, already_known, other), voto 1–5 facoltativo,
  commento facoltativo;
- **revisioni**: una nuova valutazione dello stesso attore sullo stesso flusso è la revisione
  successiva, in una riga nuova; nulla si sovrascrive (trigger che annullano UPDATE e DELETE).
  Gli aggregati contano solo l'ultima revisione di ogni attore per flusso;
- **identità minimizzata** (``IdentityMode``): ``pseudonymous`` (predefinita) salva un'impronta
  HMAC dell'etichetta con un sale locale del file, mai l'etichetta; ``anonymous`` non salva
  nulla e ogni voto conta da sé; ``plain`` salva l'etichetta così com'è. L'attore predefinito
  della CLI è un'etichetta neutra, mai l'utente di sistema né un indirizzo email;
- **commento** al massimo 500 caratteri, caratteri di controllo tolti, segreti e home redatti
  prima del salvataggio; nessun commento finisce nei log;
- **aggregati** per categoria o per regola con denominatore, periodo ``[since, until)`` e gli ID
  dei record che li compongono: ogni numero si ricostruisce dai record;
- **esportazione** locale JSON o CSV in un file nuovo 0600 (mai sovrascritto), senza commenti né
  attore se non chiesti; nel CSV le celle che inizierebbero una formula sono neutralizzate;
- **proposte di policy**: ``propose_policy_changes`` restituisce suggerimenti con il campione
  che li motiva; non applica nulla e nessun peso di F029 cambia da solo;
- nessun invio in rete.
"""

from __future__ import annotations

import csv
import hashlib
import hmac
import io
import json
import os
import secrets
import sqlite3
import uuid
from collections import Counter
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

from monthasdevmind.observability import redact
from monthasdevmind.private_fs import open_private
from monthasdevmind.recommendations.history import (
    HistoryError,
    RecommendationRepository,
)

__all__ = [
    "MAX_COMMENT",
    "REASONS_VERSION",
    "FeedbackError",
    "FeedbackService",
    "FeedbackSummary",
    "IdentityMode",
    "PolicyProposal",
    "ReasonCode",
    "RecommendationFeedback",
    "propose_policy_changes",
    "sanitize_comment",
]

REASONS_VERSION = 1
MAX_COMMENT = 500
_FORMULA = ("=", "+", "-", "@", "\t", "\r")


class ReasonCode(StrEnum):
    ACCURATE = "accurate"
    INACCURATE = "inaccurate"
    DUPLICATE = "duplicate"
    NOT_ACTIONABLE = "not_actionable"
    ALREADY_KNOWN = "already_known"
    OTHER = "other"


class IdentityMode(StrEnum):
    PSEUDONYMOUS = "pseudonymous"
    ANONYMOUS = "anonymous"
    PLAIN = "plain"


class FeedbackError(HistoryError):
    pass


@dataclass(frozen=True, slots=True)
class RecommendationFeedback:
    feedback_id: str
    stream_id: str
    actor_key: str
    revision: int
    useful: bool
    rating: int | None
    reason: ReasonCode
    comment: str | None
    created_at: datetime
    category: str
    rule_id: str

    def to_json(self, *, comment: bool = True, actor: bool = True) -> dict[str, Any]:
        out: dict[str, Any] = {
            "feedback_id": self.feedback_id,
            "stream_id": self.stream_id,
            "revision": self.revision,
            "useful": self.useful,
            "rating": self.rating,
            "reason": str(self.reason),
            "category": self.category,
            "rule_id": self.rule_id,
            "created_at": self.created_at.isoformat(),
        }
        if actor:
            out["actor_key"] = self.actor_key
        if comment:
            out["comment"] = self.comment
        return out


@dataclass(frozen=True, slots=True)
class FeedbackGroup:
    key: str
    denominator: int
    useful: int
    reasons: dict[str, int]
    rating_mean: float | None
    rated: int
    record_ids: tuple[str, ...]

    @property
    def useful_rate(self) -> float | None:
        return round(self.useful / self.denominator, 4) if self.denominator else None

    def to_json(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "denominator": self.denominator,
            "useful": self.useful,
            "useful_rate": self.useful_rate,
            "reasons": self.reasons,
            "rating_mean": self.rating_mean,
            "rated": self.rated,
            "record_ids": list(self.record_ids),
        }


@dataclass(frozen=True, slots=True)
class FeedbackSummary:
    by: str
    since: datetime | None
    until: datetime | None
    groups: tuple[FeedbackGroup, ...]
    records_in_period: int
    superseded_revisions: int

    def to_json(self) -> dict[str, Any]:
        return {
            "reasons_version": REASONS_VERSION,
            "by": self.by,
            "period": {
                "since": self.since.isoformat() if self.since else None,
                "until": self.until.isoformat() if self.until else None,
            },
            "records_in_period": self.records_in_period,
            "superseded_revisions": self.superseded_revisions,
            "denominator": sum(g.denominator for g in self.groups),
            "groups": [g.to_json() for g in self.groups],
        }


@dataclass(frozen=True, slots=True)
class PolicyProposal:
    key: str
    observed_useful_rate: float
    denominator: int
    suggestion: str
    record_ids: tuple[str, ...]
    applied: bool = False

    def to_json(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "observed_useful_rate": self.observed_useful_rate,
            "denominator": self.denominator,
            "suggestion": self.suggestion,
            "record_ids": list(self.record_ids),
            "applied": self.applied,
        }


_DDL = (
    (
        "CREATE TABLE IF NOT EXISTS feedback (seq INTEGER PRIMARY KEY AUTOINCREMENT,"
        " feedback_id TEXT NOT NULL UNIQUE, project TEXT NOT NULL, stream TEXT NOT NULL,"
        " actor_key TEXT NOT NULL, revision INTEGER NOT NULL, useful INTEGER NOT NULL,"
        " rating INTEGER, reason TEXT NOT NULL, comment TEXT, created_at TEXT NOT NULL,"
        " category TEXT NOT NULL, rule_id TEXT NOT NULL,"
        " UNIQUE (project, stream, actor_key, revision))"
    ),
    (
        "CREATE TRIGGER IF NOT EXISTS feedback_no_update BEFORE UPDATE ON feedback"
        " BEGIN SELECT RAISE(ABORT, 'append_only'); END"
    ),
    (
        "CREATE TRIGGER IF NOT EXISTS feedback_no_delete BEFORE DELETE ON feedback"
        " BEGIN SELECT RAISE(ABORT, 'append_only'); END"
    ),
)


def _utc_now() -> datetime:
    return datetime.now(UTC)


def sanitize_comment(comment: str | None) -> str | None:
    """Commento pulito: niente caratteri di controllo, spazi compattati, segreti redatti."""
    if comment is None:
        return None
    if not isinstance(comment, str):
        raise FeedbackError("invalid_comment")
    text = "".join(ch if ch.isprintable() else " " for ch in comment)
    text = redact(" ".join(text.split()))
    if len(text) > MAX_COMMENT:
        raise FeedbackError("comment_too_long")
    return text or None


def _neutral_cell(value: Any) -> Any:
    if isinstance(value, str) and value.startswith(_FORMULA):
        return "'" + value
    return value


class FeedbackService:
    """Feedback nel file dello storico F030, legato allo stesso progetto del repository."""

    def __init__(
        self,
        history: RecommendationRepository,
        *,
        identity: IdentityMode | str = IdentityMode.PSEUDONYMOUS,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        try:
            self.identity = IdentityMode(identity)
        except ValueError:
            raise FeedbackError("invalid_identity_mode") from None
        self.history = history
        self._clock = clock
        with closing(self._connect()) as conn:
            for ddl in _DDL:
                conn.execute(ddl)
            conn.execute(
                "INSERT OR IGNORE INTO meta VALUES ('feedback_salt', ?)",
                (secrets.token_hex(16),),
            )
            self._salt = conn.execute(
                "SELECT value FROM meta WHERE key = 'feedback_salt'"
            ).fetchone()[0]

    def _connect(self) -> sqlite3.Connection:
        return self.history._connect()

    def _actor_key(self, actor: str) -> str:
        actor = str(actor).strip()
        if not actor or len(actor) > 64 or redact(actor, home="") != actor:
            raise FeedbackError("invalid_actor")
        if self.identity is IdentityMode.ANONYMOUS:
            return "anon-" + uuid.uuid4().hex[:12]
        if self.identity is IdentityMode.PLAIN:
            # le chiavi «u-…» e «anon-…» le genera il repository: un nome in chiaro con
            # quella forma scriverebbe sopra il voto di un'altra persona
            if actor.startswith(("u-", "anon-")):
                raise FeedbackError("reserved_actor")
            return actor
        digest = hmac.new(self._salt.encode(), actor.encode(), hashlib.sha256)
        return "u-" + digest.hexdigest()[:16]

    def submit(
        self,
        stream_id: str,
        *,
        useful: bool,
        reason: ReasonCode | str,
        actor: str,
        rating: int | None = None,
        comment: str | None = None,
    ) -> RecommendationFeedback:
        if not isinstance(useful, bool):
            raise FeedbackError("invalid_useful")
        try:
            reason = ReasonCode(reason)
        except ValueError:
            raise FeedbackError("invalid_reason") from None
        if rating is not None and (
            isinstance(rating, bool)
            or not isinstance(rating, int)
            or not 1 <= rating <= 5
        ):
            raise FeedbackError("invalid_rating")
        comment = sanitize_comment(comment)
        view = self.history.get(
            stream_id
        )  # RecommendationNotFoundError se assente o altrui
        key = self._actor_key(actor)
        now = self._clock().astimezone(UTC)
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                row = conn.execute(
                    "SELECT MAX(revision) FROM feedback WHERE project = ? AND stream = ?"
                    " AND actor_key = ?",
                    (self.history.project_id, stream_id, key),
                ).fetchone()
                record = RecommendationFeedback(
                    "fb-" + uuid.uuid4().hex[:16],
                    stream_id,
                    key,
                    (row[0] or 0) + 1,
                    useful,
                    rating,
                    reason,
                    comment,
                    now,
                    str(view.recommendation.category),
                    view.recommendation.rule_id,
                )
                conn.execute(
                    "INSERT INTO feedback (feedback_id, project, stream, actor_key, revision,"
                    " useful, rating, reason, comment, created_at, category, rule_id)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        record.feedback_id,
                        self.history.project_id,
                        stream_id,
                        key,
                        record.revision,
                        int(useful),
                        rating,
                        str(reason),
                        comment,
                        now.isoformat(),
                        record.category,
                        record.rule_id,
                    ),
                )
                conn.execute("COMMIT")
            except BaseException:
                conn.execute("ROLLBACK")
                raise
        return record

    def records(
        self, stream_id: str | None = None
    ) -> tuple[RecommendationFeedback, ...]:
        sql = (
            "SELECT feedback_id, stream, actor_key, revision, useful, rating, reason, comment,"
            " created_at, category, rule_id FROM feedback WHERE project = ?"
        )
        params: tuple = (self.history.project_id,)
        if stream_id is not None:
            sql += " AND stream = ?"
            params += (stream_id,)
        with closing(self._connect()) as conn:
            rows = conn.execute(sql + " ORDER BY seq", params).fetchall()
        return tuple(
            RecommendationFeedback(
                r[0],
                r[1],
                r[2],
                r[3],
                bool(r[4]),
                r[5],
                ReasonCode(r[6]),
                r[7],
                datetime.fromisoformat(r[8]),
                r[9],
                r[10],
            )
            for r in rows
        )

    def summary(
        self,
        *,
        by: str = "category",
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> FeedbackSummary:
        if by not in ("category", "rule"):
            raise FeedbackError("invalid_group")
        if since and until and since >= until:
            raise FeedbackError("invalid_period")
        in_period = [
            r
            for r in self.records()
            if (since is None or r.created_at >= since)
            and (until is None or r.created_at < until)
        ]
        latest: dict[tuple[str, str], RecommendationFeedback] = {}
        for r in in_period:
            k = (r.stream_id, r.actor_key)
            if k not in latest or r.revision > latest[k].revision:
                latest[k] = r
        groups: dict[str, list[RecommendationFeedback]] = {}
        for r in latest.values():
            groups.setdefault(r.category if by == "category" else r.rule_id, []).append(
                r
            )
        out = []
        for key, items in sorted(groups.items()):
            rated = [r.rating for r in items if r.rating is not None]
            out.append(
                FeedbackGroup(
                    key,
                    len(items),
                    sum(r.useful for r in items),
                    dict(sorted(Counter(str(r.reason) for r in items).items())),
                    round(sum(rated) / len(rated), 4) if rated else None,
                    len(rated),
                    tuple(sorted(r.feedback_id for r in items)),
                )
            )
        return FeedbackSummary(
            by, since, until, tuple(out), len(in_period), len(in_period) - len(latest)
        )

    def export(
        self,
        path: Path,
        *,
        fmt: str = "json",
        include_comments: bool = False,
        include_actor: bool = False,
    ) -> int:
        """Scrive un file NUOVO 0600; restituisce il numero di record esportati."""
        if fmt not in ("json", "csv"):
            raise FeedbackError("invalid_format")
        rows = [
            r.to_json(comment=include_comments, actor=include_actor)
            for r in self.records()
        ]
        if fmt == "json":
            data = json.dumps(
                {"reasons_version": REASONS_VERSION, "records": rows},
                ensure_ascii=False,
                indent=2,
            )
        else:
            buffer = io.StringIO()
            fields = [
                "feedback_id",
                "stream_id",
                "revision",
                "useful",
                "rating",
                "reason",
                "category",
                "rule_id",
                "created_at",
            ]
            fields += ["actor_key"] * include_actor + ["comment"] * include_comments
            writer = csv.DictWriter(buffer, fieldnames=fields, lineterminator="\n")
            writer.writeheader()
            for row in rows:
                writer.writerow({k: _neutral_cell(v) for k, v in row.items()})
            data = buffer.getvalue()
        try:
            fd = open_private(Path(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL)
        except FileExistsError:
            raise FeedbackError("export_exists") from None
        except OSError as error:
            raise FeedbackError("export_unavailable") from error
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(data)
        return len(rows)


def propose_policy_changes(
    summary: FeedbackSummary,
    *,
    min_samples: int = 5,
    low: float = 0.4,
    high: float = 0.9,
) -> tuple[PolicyProposal, ...]:
    """Suggerimenti motivati dal campione; ``applied`` resta False: decide una persona."""
    if isinstance(min_samples, bool) or min_samples < 1:
        raise FeedbackError("invalid_min_samples")
    out = []
    for g in summary.groups:
        rate = g.useful_rate
        if rate is None or g.denominator < min_samples:
            continue
        if rate < low:
            suggestion = (
                f"utilità {rate:.0%} su {g.denominator}: valutare severità più bassa o "
                f"revisione della regola per {summary.by} {g.key}"
            )
        elif rate >= high:
            suggestion = (
                f"utilità {rate:.0%} su {g.denominator}: valutare priorità più alta per "
                f"{summary.by} {g.key}"
            )
        else:
            continue
        out.append(PolicyProposal(g.key, rate, g.denominator, suggestion, g.record_ids))
    return tuple(out)
