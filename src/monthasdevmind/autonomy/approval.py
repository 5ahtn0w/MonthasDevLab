"""F036 — approvazione umana: decisioni append-only e grant monouso, legati allo scope.

Nessuna azione protetta passa senza una decisione esplicita di una persona con un nome.
Un'approvazione emette un grant che vale per una sola proposta, una base, un albero,
un'azione e un bersaglio, fino a una scadenza, e si consuma al primo uso. Il tempo che
passa non approva mai: una richiesta scaduta senza decisione è un rifiuto.

Registro: SQLite con trigger che vietano UPDATE e DELETE (come lo storico F030). Lo stato
è sempre ricostruito dagli eventi. ``decide`` e ``consume`` sono indipendenti da CLI e UI.

Limiti dichiarati (v1, come da scheda): l'attore è un'etichetta, non un'identità provata;
il grant non è firmato crittograficamente, vale perché sta in un registro locale 0600.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import sqlite3
from collections.abc import Callable, Mapping
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import Any

from monthasdevmind.observability import CorrelationContext, redact

__all__ = [
    "APPROVABLE_ACTIONS",
    "ApprovalDecision",
    "ApprovalError",
    "ApprovalGrant",
    "ApprovalRequest",
    "ApprovalService",
    "Decision",
    "GrantCheck",
    "RequestStatus",
]

SCHEMA_VERSION = 1
#: Le sole azioni approvabili nella v1. ``merge`` e ``push`` non lo sono mai.
APPROVABLE_ACTIONS = frozenset({"apply_working_tree"})
_SUMMARY_KEYS = ("diff_summary", "tests", "blockers", "unknown", "risks")

_DDL = (
    "CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)",
    (
        "CREATE TABLE IF NOT EXISTS approval_events (seq INTEGER PRIMARY KEY AUTOINCREMENT,"
        " project TEXT NOT NULL, request TEXT NOT NULL, proposal TEXT NOT NULL,"
        " type TEXT NOT NULL, actor TEXT NOT NULL, occurred_at TEXT NOT NULL,"
        " correlation TEXT, payload TEXT NOT NULL)"
    ),
    "CREATE INDEX IF NOT EXISTS approval_req ON approval_events (project, request)",
    (
        "CREATE TRIGGER IF NOT EXISTS approval_no_update BEFORE UPDATE ON approval_events"
        " BEGIN SELECT RAISE(ABORT, 'append_only'); END"
    ),
    (
        "CREATE TRIGGER IF NOT EXISTS approval_no_delete BEFORE DELETE ON approval_events"
        " BEGIN SELECT RAISE(ABORT, 'append_only'); END"
    ),
)


class Decision(StrEnum):
    APPROVE = "approve"
    REJECT = "reject"
    REQUEST_CHANGES = "request_changes"


class RequestStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    CHANGES_REQUESTED = "changes_requested"
    EXPIRED = "expired"


class ApprovalError(Exception):
    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


@dataclass(frozen=True, slots=True)
class ApprovalRequest:
    id: str
    proposal_id: str
    base_sha: str
    head_tree: str
    action: str
    target: str
    summary: Mapping[str, Any]
    requested_at: datetime
    expires_at: datetime

    def to_json(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "proposal_id": self.proposal_id,
            "base_sha": self.base_sha,
            "head_tree": self.head_tree,
            "action": self.action,
            "target": self.target,
            "summary": dict(self.summary),
            "requested_at": self.requested_at.isoformat(),
            "expires_at": self.expires_at.isoformat(),
        }


@dataclass(frozen=True, slots=True)
class ApprovalGrant:
    """Permesso monouso. Fuori dal suo scope esatto non vale nulla."""

    nonce: str
    request_id: str
    proposal_id: str
    base_sha: str
    head_tree: str
    action: str
    target: str
    expires_at: datetime

    def to_json(self) -> dict[str, Any]:
        return {
            "nonce": self.nonce,
            "request_id": self.request_id,
            "proposal_id": self.proposal_id,
            "base_sha": self.base_sha,
            "head_tree": self.head_tree,
            "action": self.action,
            "target": self.target,
            "expires_at": self.expires_at.isoformat(),
        }


@dataclass(frozen=True, slots=True)
class ApprovalDecision:
    request_id: str
    decision: Decision
    actor: str
    comment: str
    decided_at: datetime
    grant: ApprovalGrant | None = None

    def to_json(self) -> dict[str, Any]:
        return {
            "request_id": self.request_id,
            "decision": str(self.decision),
            "actor": self.actor,
            "comment": self.comment,
            "decided_at": self.decided_at.isoformat(),
            "grant": self.grant.to_json() if self.grant else None,
        }


@dataclass(frozen=True, slots=True)
class GrantCheck:
    allowed: bool
    reason: str

    def to_json(self) -> dict[str, Any]:
        return {"allowed": self.allowed, "reason": self.reason}


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _actor(value: str | None) -> str:
    value = (value or "").strip()
    if not value or len(value) > 64 or redact(value, home="") != value:
        raise ApprovalError("actor_required")
    return value


class ApprovalService:
    def __init__(
        self,
        path: Path,
        *,
        project_id: str,
        clock: Callable[[], datetime] = _utc_now,
        nonce_factory: Callable[[], str] = lambda: secrets.token_hex(16),
    ) -> None:
        self.path = Path(path)
        self.project_id = project_id
        self._clock = clock
        self._nonce = nonce_factory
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
                    "INSERT OR IGNORE INTO meta VALUES ('approval_schema', ?)",
                    (str(SCHEMA_VERSION),),
                )
                row = conn.execute(
                    "SELECT value FROM meta WHERE key = 'approval_schema'"
                ).fetchone()
        except (OSError, sqlite3.Error) as error:
            raise ApprovalError("approval_store_unavailable") from error
        if row is None or row[0] != str(SCHEMA_VERSION):
            raise ApprovalError("unsupported_schema_version")

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path, timeout=10, isolation_level=None)

    # ── registro ──

    def _append(
        self, conn, request: str, proposal: str, kind: str, actor: str, payload
    ):
        conn.execute(
            "INSERT INTO approval_events (project, request, proposal, type, actor,"
            " occurred_at, correlation, payload) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                self.project_id,
                request,
                proposal,
                kind,
                actor,
                self._clock().isoformat(),
                CorrelationContext.current(),
                json.dumps(payload, ensure_ascii=False, sort_keys=True),
            ),
        )

    def _events(self, conn, where: str, value: str) -> list[dict[str, Any]]:
        rows = conn.execute(
            "SELECT seq, request, proposal, type, actor, occurred_at, correlation, payload"
            f" FROM approval_events WHERE project = ? AND {where} = ? ORDER BY seq",
            (self.project_id, value),
        ).fetchall()
        return [
            {
                "seq": r[0],
                "request_id": r[1],
                "proposal_id": r[2],
                "type": r[3],
                "actor": r[4],
                "occurred_at": r[5],
                "correlation_id": r[6],
                "payload": json.loads(r[7]),
            }
            for r in rows
        ]

    def events(self, request_id: str) -> list[dict[str, Any]]:
        with closing(self._connect()) as conn:
            return self._events(conn, "request", request_id)

    def proposal_events(self, proposal_id: str) -> list[dict[str, Any]]:
        with closing(self._connect()) as conn:
            return self._events(conn, "proposal", proposal_id)

    # ── richiesta ──

    def request(
        self,
        *,
        proposal_id: str,
        base_sha: str,
        head_tree: str,
        action: str,
        target: str,
        summary: Mapping[str, Any],
        ttl: timedelta,
        actor: str = "system",
    ) -> ApprovalRequest:
        """Apre una richiesta. ``summary`` deve contenere ciò che la persona vede prima di
        decidere: riassunto del diff, esito dei test, bloccanti, ignoti, rischi."""
        if action not in APPROVABLE_ACTIONS:
            raise ApprovalError("action_not_approvable", action)
        if not target.strip() or not proposal_id or not base_sha or not head_tree:
            raise ApprovalError("invalid_request")
        if any(key not in summary for key in _SUMMARY_KEYS):
            raise ApprovalError("summary_incomplete")
        if ttl <= timedelta(0):
            raise ApprovalError("invalid_expiry")
        now = self._clock()
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                count = conn.execute(
                    "SELECT COUNT(*) FROM approval_events WHERE project = ? AND type ="
                    " 'requested'",
                    (self.project_id,),
                ).fetchone()[0]
                digest = hashlib.sha256(
                    f"{proposal_id}|{base_sha}|{head_tree}|{action}|{target}|{count}".encode()
                ).hexdigest()
                req = ApprovalRequest(
                    f"ar-{digest[:16]}",
                    proposal_id,
                    base_sha,
                    head_tree,
                    action,
                    target,
                    dict(summary),
                    now,
                    now + ttl,
                )
                self._append(
                    conn, req.id, proposal_id, "requested", actor, req.to_json()
                )
                conn.execute("COMMIT")
            except BaseException:
                conn.execute("ROLLBACK")
                raise
        return req

    def _request_of(self, events: list[dict[str, Any]]) -> ApprovalRequest:
        first = next((e for e in events if e["type"] == "requested"), None)
        if first is None:
            raise ApprovalError("request_not_found")
        p = first["payload"]
        return ApprovalRequest(
            p["id"],
            p["proposal_id"],
            p["base_sha"],
            p["head_tree"],
            p["action"],
            p["target"],
            p["summary"],
            datetime.fromisoformat(p["requested_at"]),
            datetime.fromisoformat(p["expires_at"]),
        )

    def get(self, request_id: str) -> ApprovalRequest:
        return self._request_of(self.events(request_id))

    def _status(self, events: list[dict[str, Any]]) -> RequestStatus:
        req = self._request_of(events)
        for event in events:
            if event["type"] == "approved":
                return RequestStatus.APPROVED
            if event["type"] == "rejected":
                return RequestStatus.REJECTED
            if event["type"] == "changes_requested":
                return RequestStatus.CHANGES_REQUESTED
        if self._clock() >= req.expires_at:
            return RequestStatus.EXPIRED
        return RequestStatus.PENDING

    def status(self, request_id: str) -> RequestStatus:
        return self._status(self.events(request_id))

    def latest_request(self, proposal_id: str) -> ApprovalRequest | None:
        requested = [
            e for e in self.proposal_events(proposal_id) if e["type"] == "requested"
        ]
        return self.get(requested[-1]["request_id"]) if requested else None

    def pending(self) -> list[ApprovalRequest]:
        """Richieste senza decisione e non scadute, dalla più vecchia. Sola lettura."""
        with closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT DISTINCT request FROM approval_events WHERE project = ?"
                " AND type = 'requested' ORDER BY seq",
                (self.project_id,),
            ).fetchall()
            out = []
            for (request_id,) in rows:
                events = self._events(conn, "request", request_id)
                if self._status(events) is RequestStatus.PENDING:
                    out.append(self._request_of(events))
        return out

    # ── decisione ──

    def decide(
        self,
        request_id: str,
        decision: Decision | str,
        *,
        actor: str | None,
        comment: str = "",
        grant_ttl: timedelta = timedelta(hours=1),
    ) -> ApprovalDecision:
        try:
            decision = Decision(decision)
        except ValueError:
            raise ApprovalError("invalid_decision") from None
        actor = _actor(actor)
        comment = redact(comment.strip(), home="")[:500]
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                events = self._events(conn, "request", request_id)
                req = self._request_of(events)
                status = self._status(events)
                if status is RequestStatus.EXPIRED:
                    raise ApprovalError("request_expired")
                if status is not RequestStatus.PENDING:
                    raise ApprovalError("already_decided", str(status))
                now = self._clock()
                grant = None
                payload: dict[str, Any] = {"comment": comment}
                if decision is Decision.APPROVE:
                    if req.summary.get("blockers"):
                        raise ApprovalError("validation_blocked")
                    grant = ApprovalGrant(
                        self._nonce(),
                        req.id,
                        req.proposal_id,
                        req.base_sha,
                        req.head_tree,
                        req.action,
                        req.target,
                        min(now + grant_ttl, req.expires_at),
                    )
                    payload["grant"] = grant.to_json()
                kind = {
                    Decision.APPROVE: "approved",
                    Decision.REJECT: "rejected",
                    Decision.REQUEST_CHANGES: "changes_requested",
                }[decision]
                self._append(conn, req.id, req.proposal_id, kind, actor, payload)
                conn.execute("COMMIT")
            except BaseException:
                conn.execute("ROLLBACK")
                raise
        return ApprovalDecision(req.id, decision, actor, comment, now, grant)

    # ── grant ──

    def _grant_state(self, events: list[dict[str, Any]], nonce: str):
        """(grant, motivo di invalidità | None) dagli eventi della proposta."""
        grant = None
        approved_seq = None
        for event in events:
            g = event["payload"].get("grant") if event["type"] == "approved" else None
            if g and g["nonce"] == nonce:
                grant = ApprovalGrant(
                    g["nonce"],
                    g["request_id"],
                    g["proposal_id"],
                    g["base_sha"],
                    g["head_tree"],
                    g["action"],
                    g["target"],
                    datetime.fromisoformat(g["expires_at"]),
                )
                approved_seq = event["seq"]
        if grant is None:
            return None, "grant_unknown"
        for event in events:
            if event["seq"] < approved_seq:
                continue
            nonce_of = event["payload"].get("nonce")
            if event["type"] == "grant_consumed" and nonce_of == nonce:
                return grant, "grant_already_used"
            if event["type"] == "grant_revoked" and nonce_of in (nonce, "*"):
                return grant, "grant_revoked"
            if event["type"] == "changes_requested":
                return grant, "grant_invalidated_by_changes_requested"
            # un giro nuovo o un rifiuto venuti dopo superano l'approvazione di prima:
            # vale sempre l'ultima cosa che una persona ha visto e deciso
            if event["seq"] > approved_seq and event["type"] in (
                "requested",
                "rejected",
            ):
                return grant, "grant_superseded"
        if self._clock() >= grant.expires_at:
            return grant, "grant_expired"
        return grant, None

    def active_grant(self, proposal_id: str) -> ApprovalGrant | None:
        """Grant ancora valido per la proposta, se c'è."""
        events = self.proposal_events(proposal_id)
        for event in reversed(events):
            g = event["payload"].get("grant") if event["type"] == "approved" else None
            if g:
                grant, invalid = self._grant_state(events, g["nonce"])
                if invalid is None:
                    return grant
        return None

    def consume(
        self,
        nonce: str,
        *,
        proposal_id: str,
        base_sha: str,
        head_tree: str,
        action: str,
        target: str,
        actor: str = "system",
    ) -> GrantCheck:
        """Verifica lo scope esatto e, se valido, brucia il grant nella stessa transazione."""
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                events = self._events(conn, "proposal", proposal_id)
                grant, invalid = self._grant_state(events, nonce)
                if invalid is None and (
                    grant.proposal_id,
                    grant.base_sha,
                    grant.head_tree,
                    grant.action,
                    grant.target,
                ) != (proposal_id, base_sha, head_tree, action, target):
                    invalid = "grant_scope_mismatch"
                if invalid is None:
                    self._append(
                        conn,
                        grant.request_id,
                        proposal_id,
                        "grant_consumed",
                        actor,
                        {"nonce": nonce},
                    )
                conn.execute("COMMIT")
            except BaseException:
                conn.execute("ROLLBACK")
                raise
        return GrantCheck(invalid is None, invalid or "ok")

    def revoke(self, proposal_id: str, *, actor: str | None, nonce: str = "*") -> int:
        """Revoca un grant (o tutti quelli della proposta). Restituisce quanti erano validi."""
        actor = _actor(actor)
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                events = self._events(conn, "proposal", proposal_id)
                nonces = [
                    e["payload"]["grant"]["nonce"]
                    for e in events
                    if e["type"] == "approved" and e["payload"].get("grant")
                ]
                valid = [
                    n
                    for n in nonces
                    if nonce in ("*", n) and self._grant_state(events, n)[1] is None
                ]
                for n in valid:
                    request = self._grant_state(events, n)[0].request_id
                    self._append(
                        conn, request, proposal_id, "grant_revoked", actor, {"nonce": n}
                    )
                conn.execute("COMMIT")
            except BaseException:
                conn.execute("ROLLBACK")
                raise
        return len(valid)
