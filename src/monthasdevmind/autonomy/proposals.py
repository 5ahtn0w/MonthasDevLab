"""F032 — proposte di modifica: strutturate, immutabili, mai applicate qui.

Una proposta nasce da una raccomandazione accettata (F030) e da un diff unificato scritto da
chi propone (un agente via MCP, una persona, oppure un adapter opzionale). Questo modulo non
scrive nulla su disco e non esegue nulla: valida in locale e restituisce un oggetto
revisionabile. Applicare il diff è compito di F033, deciderlo di F036.

Identità: ``cp-`` + SHA-256 di base, impronta della raccomandazione, intento e diff. Stessi
ingressi = stessa proposta; un diff diverso è un'altra proposta, mai una revisione.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import PurePosixPath
from typing import Any, Protocol

__all__ = [
    "ChangeDraftAdapter",
    "ChangeKind",
    "ChangeProposal",
    "ChangeProposalGenerator",
    "FileChange",
    "ProposalError",
    "ProposalResult",
    "ProposalStatus",
    "parse_unified_diff",
    "validate_relative_path",
]

SCHEMA_VERSION = 1
MAX_DIFF_BYTES = 1_000_000
DEFAULT_TEST_PLAN: tuple[tuple[str, ...], ...] = (
    ("uv", "run", "pytest", "-q"),
    ("uv", "run", "ruff", "check", "."),
)
_SHA = re.compile(r"[0-9a-f]{40}")
_INDEX = re.compile(r"index [0-9a-f]{7,40}\.\.[0-9a-f]{7,40}(?: 100(?:644|755))?")
_HUNK = re.compile(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
#: Forme di credenziali riconoscibili con precisione: un diff che le contiene è rifiutato.
_TOKEN_SHAPES = (
    re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{16,}"),
    re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{5,}"),
    re.compile(r"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----"),
)


class ChangeKind(StrEnum):
    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"


class ProposalStatus(StrEnum):
    READY = "ready"  # ha un diff valido: eseguibile in un workspace isolato
    PLAN_ONLY = "plan_only"  # revisionabile, ma senza diff non è eseguibile
    BLOCKED = "blocked"  # base mancante o superata, raccomandazione non accettata
    NEEDS_INPUT = "needs_input"  # bersaglio ambiguo: serve una scelta di chi propone


class ProposalError(ValueError):
    """Ingresso rifiutato dal validatore locale; ``code`` è stabile."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


def validate_relative_path(path: str) -> str:
    """Percorso POSIX relativo alla radice, normalizzato. Rifiuta ogni uscita dalla radice."""
    if not path or "\\" in path or "\x00" in path or path != path.strip():
        raise ProposalError("invalid_path", path[:80])
    pure = PurePosixPath(path)
    if pure.is_absolute() or re.match(r"^[A-Za-z]:", path):
        raise ProposalError("path_outside_root", path[:80])
    parts = pure.parts
    if not parts or any(p in ("..", ".") for p in parts) or str(pure) != path:
        raise ProposalError("path_outside_root", path[:80])
    if parts[0].lower() == ".git":
        raise ProposalError("path_forbidden", path[:80])
    return path


@dataclass(frozen=True, slots=True)
class FileChange:
    """Una modifica prevista a un file, con il motivo e come si verifica."""

    path: str
    kind: ChangeKind
    rationale: str
    evidence: tuple[str, ...]
    verification: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "kind", ChangeKind(self.kind))
        object.__setattr__(self, "path", validate_relative_path(self.path))
        object.__setattr__(self, "evidence", tuple(self.evidence))
        if not self.evidence or not all(self.evidence):
            raise ProposalError("evidence_required", self.path)
        if not self.rationale.strip() or not self.verification.strip():
            raise ProposalError("rationale_required", self.path)

    def to_json(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "kind": str(self.kind),
            "rationale": self.rationale,
            "evidence": list(self.evidence),
            "verification": self.verification,
        }


def parse_unified_diff(diff: str) -> tuple[tuple[str, ChangeKind], ...]:
    """Controlla un diff unificato (formato ``git diff``) e ne elenca i file toccati.

    Rifiuta: rinomine, contenuto binario, cambi di modo, hunk i cui conteggi non tornano,
    file ripetuti, percorsi fuori dalla radice. Non applica nulla.
    """
    if not diff.strip():
        raise ProposalError("invalid_diff", "vuoto")
    if len(diff.encode("utf-8", "replace")) > MAX_DIFF_BYTES:
        raise ProposalError("diff_too_large")
    lines = diff.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    files: list[tuple[str, ChangeKind]] = []
    i = 0
    if not lines[0].startswith("diff --git "):
        raise ProposalError("invalid_diff", "manca l'intestazione diff --git")
    while i < len(lines):
        if not lines[i].startswith("diff --git "):
            raise ProposalError("invalid_diff", f"riga {i + 1} fuori da un file")
        declared = lines[i]
        i += 1
        kind = ChangeKind.UPDATE
        while i < len(lines) and not lines[i].startswith(("--- ", "diff --git ")):
            head = lines[i]
            if head.startswith(("rename ", "copy ", "similarity ", "GIT binary patch")):
                raise ProposalError("invalid_diff", "rinomine e binari non ammessi")
            if head.startswith("Binary files "):
                raise ProposalError("invalid_diff", "rinomine e binari non ammessi")
            if head.startswith(("old mode ", "new mode ")):
                raise ProposalError("invalid_diff", "cambio di modo non ammesso")
            if head in ("new file mode 100644", "new file mode 100755"):
                kind = ChangeKind.CREATE
            elif head in ("deleted file mode 100644", "deleted file mode 100755"):
                kind = ChangeKind.DELETE
            elif not _INDEX.fullmatch(head):
                # solo righe note: qualunque altra cosa qui (un hunk, un modo di link o di
                # sottomodulo) sarebbe letta da git e non da questo controllo
                raise ProposalError(
                    "invalid_diff", f"riga {i + 1}: intestazione ignota"
                )
            i += 1
        if i + 1 >= len(lines) or not lines[i].startswith("--- "):
            raise ProposalError("invalid_diff", "file senza contenuto")
        if not lines[i + 1].startswith("+++ "):
            raise ProposalError("invalid_diff", "manca la riga +++")
        old, new = lines[i][4:], lines[i + 1][4:]
        i += 2
        expected_old = "/dev/null" if kind is ChangeKind.CREATE else None
        expected_new = "/dev/null" if kind is ChangeKind.DELETE else None
        if (old == "/dev/null") != (expected_old is not None) or (
            new == "/dev/null"
        ) != (expected_new is not None):
            raise ProposalError("invalid_diff", "intestazioni incoerenti col tipo")
        names = set()
        for side, prefix in ((old, "a/"), (new, "b/")):
            if side == "/dev/null":
                continue
            if not side.startswith(prefix):
                raise ProposalError("invalid_diff", "percorso senza prefisso a/ b/")
            names.add(validate_relative_path(side[2:]))
        if len(names) != 1:
            raise ProposalError("invalid_diff", "rinomine e binari non ammessi")
        path = names.pop()
        if declared != f"diff --git a/{path} b/{path}":
            raise ProposalError("invalid_diff", f"{path}: intestazione incoerente")
        hunks = 0
        while i < len(lines) and not lines[i].startswith("diff --git "):
            match = _HUNK.match(lines[i])
            if match is None:
                raise ProposalError("invalid_diff", f"riga {i + 1}: atteso un hunk")
            want_old = int(match.group(2) or 1)
            want_new = int(match.group(4) or 1)
            i += 1
            got_old = got_new = 0
            while i < len(lines) and (got_old < want_old or got_new < want_new):
                mark = lines[i][:1]
                if mark == " " or lines[i] == "":
                    got_old += 1
                    got_new += 1
                elif mark == "-":
                    got_old += 1
                elif mark == "+":
                    got_new += 1
                elif mark != "\\":
                    raise ProposalError("invalid_diff", f"riga {i + 1}: hunk corrotto")
                i += 1
            if got_old != want_old or got_new != want_new:
                raise ProposalError("invalid_diff", f"{path}: conteggi dell'hunk")
            while i < len(lines) and lines[i].startswith("\\"):
                i += 1
            hunks += 1
        if hunks == 0:
            raise ProposalError("invalid_diff", f"{path}: nessun hunk")
        if any(path == seen for seen, _ in files):
            raise ProposalError("invalid_diff", f"{path}: file ripetuto")
        files.append((path, kind))
    return tuple(sorted(files))


@dataclass(frozen=True, slots=True)
class ChangeProposal:
    """Proposta immutabile. ``requires_approval`` è sempre vero: nessuna proposta si applica
    da sola (direzione 5B dell'autore)."""

    id: str
    recommendation_id: str
    recommendation_fingerprint: str
    intent: str
    rationale: str
    base_sha: str
    changes: tuple[FileChange, ...]
    diff: str | None
    risks: tuple[str, ...]
    risk_level: str  # low | medium | high
    test_plan: tuple[tuple[str, ...], ...]
    success_criteria: tuple[str, ...]
    rollback: str
    evidence: tuple[str, ...]
    confidence: str
    origin: str  # supplied | adapter:<nome> | plan
    created_at: datetime
    requires_approval: bool = True
    schema_version: int = SCHEMA_VERSION

    @property
    def executable(self) -> bool:
        return self.diff is not None

    def to_json(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "id": self.id,
            "recommendation_id": self.recommendation_id,
            "recommendation_fingerprint": self.recommendation_fingerprint,
            "intent": self.intent,
            "rationale": self.rationale,
            "base_sha": self.base_sha,
            "changes": [c.to_json() for c in self.changes],
            "diff": self.diff,
            "risks": list(self.risks),
            "risk_level": self.risk_level,
            "test_plan": [list(c) for c in self.test_plan],
            "success_criteria": list(self.success_criteria),
            "rollback": self.rollback,
            "evidence": list(self.evidence),
            "confidence": self.confidence,
            "origin": self.origin,
            "created_at": self.created_at.astimezone(UTC).isoformat(),
            "requires_approval": True,
        }

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> ChangeProposal:
        if data.get("schema_version") != SCHEMA_VERSION:
            raise ProposalError("unsupported_schema_version")
        try:
            return cls(
                id=data["id"],
                recommendation_id=data["recommendation_id"],
                recommendation_fingerprint=data["recommendation_fingerprint"],
                intent=data["intent"],
                rationale=data["rationale"],
                base_sha=data["base_sha"],
                changes=tuple(FileChange(**c) for c in data["changes"]),
                diff=data["diff"],
                risks=tuple(data["risks"]),
                risk_level=data["risk_level"],
                test_plan=tuple(tuple(c) for c in data["test_plan"]),
                success_criteria=tuple(data["success_criteria"]),
                rollback=data["rollback"],
                evidence=tuple(data["evidence"]),
                confidence=data["confidence"],
                origin=data["origin"],
                created_at=datetime.fromisoformat(data["created_at"]),
            )
        except (KeyError, TypeError) as error:
            raise ProposalError("malformed_proposal") from error


@dataclass(frozen=True, slots=True)
class ProposalResult:
    status: ProposalStatus
    reason: str
    proposal: ChangeProposal | None = None
    diagnostics: tuple[str, ...] = field(default_factory=tuple)

    def to_json(self) -> dict[str, Any]:
        return {
            "status": str(self.status),
            "reason": self.reason,
            "diagnostics": list(self.diagnostics),
            "proposal": self.proposal.to_json() if self.proposal else None,
        }


class ChangeDraftAdapter(Protocol):
    """Adapter opzionale (per esempio un modello locale) che scrive un diff. Il suo output
    passa dallo stesso validatore di un diff fornito a mano: nessuna fiducia in più."""

    name: str

    def draft(self, recommendation: Any, base_sha: str) -> str: ...


def _utc_now() -> datetime:
    return datetime.now(UTC)


class ChangeProposalGenerator:
    """Costruisce proposte. ``is_denied`` è la policy F004 sui percorsi (iniettata)."""

    def __init__(
        self,
        *,
        is_denied: Callable[[str], bool] = lambda path: False,
        adapter: ChangeDraftAdapter | None = None,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._is_denied = is_denied
        self._adapter = adapter
        self._clock = clock

    def generate(
        self,
        recommendation: Any,
        *,
        recommendation_status: str,
        base_sha: str | None,
        head_sha: str | None,
        diff: str | None = None,
        intent: str = "",
        test_plan: Sequence[Sequence[str]] = DEFAULT_TEST_PLAN,
    ) -> ProposalResult:
        """``base_sha`` è lo stato su cui il diff è stato scritto, ``head_sha`` quello della
        repository adesso: se differiscono la proposta è ``blocked`` (base superata)."""
        if recommendation_status != "accepted":
            return ProposalResult(ProposalStatus.BLOCKED, "recommendation_not_accepted")
        if not base_sha or not head_sha or not _SHA.fullmatch(base_sha):
            return ProposalResult(ProposalStatus.BLOCKED, "base_missing")
        if base_sha != head_sha:
            return ProposalResult(ProposalStatus.BLOCKED, "base_stale")
        plan = tuple(tuple(str(a) for a in command) for command in test_plan)
        if not plan or not all(plan):
            raise ProposalError("test_plan_required")
        diagnostics: list[str] = []
        origin = "supplied"
        if diff is None and self._adapter is not None:
            try:
                diff = self._adapter.draft(recommendation, base_sha)
                origin = f"adapter:{self._adapter.name}"
            except Exception as error:  # noqa: BLE001 - confine dell'adapter opzionale
                diagnostics.append(f"adapter_failed:{type(error).__name__}")
                diff = None
        if diff is not None:
            for shape in _TOKEN_SHAPES:
                if shape.search(diff):
                    raise ProposalError("secret_in_proposal")
            touched = parse_unified_diff(diff)
        else:
            if not recommendation.affected_files:
                return ProposalResult(
                    ProposalStatus.NEEDS_INPUT,
                    "target_ambiguous",
                    None,
                    tuple(diagnostics),
                )
            touched = tuple(
                (validate_relative_path(p), ChangeKind.UPDATE)
                for p in sorted(set(recommendation.affected_files))
            )
            origin = "plan"
        denied = sorted(path for path, _ in touched if self._is_denied(path))
        if denied:
            raise ProposalError("path_forbidden", ", ".join(denied)[:200])

        rec_ref = f"recommendation:{recommendation.id}"
        by_file: dict[str, list[str]] = {}
        for ref in recommendation.evidence:
            by_file.setdefault(ref.file, []).append(ref.key)
        affected = set(recommendation.affected_files)
        verification = "; ".join(" ".join(command) for command in plan)
        risks: list[str] = []
        changes = []
        for path, kind in touched:
            if path not in affected:
                risks.append(f"{path}: fuori dai file indicati dalla raccomandazione")
            if kind is ChangeKind.DELETE:
                risks.append(f"{path}: eliminazione, richiede approvazione esplicita")
            changes.append(
                FileChange(
                    path=path,
                    kind=kind,
                    rationale=(
                        recommendation.proposed_solution
                        if path in affected
                        else f"a supporto di: {recommendation.title}"
                    ),
                    evidence=tuple(sorted(by_file.get(path, []))) or (rec_ref,),
                    verification=verification,
                )
            )
        if recommendation.hypothesis:
            risks.append("la raccomandazione è un'ipotesi, non un'evidenza accertata")
        if origin.startswith("adapter:"):
            risks.append("diff scritto da un adapter: va letto riga per riga")
        if any(kind is ChangeKind.DELETE for _, kind in touched):
            risk_level = "high"
        else:
            risk_level = recommendation.change_risk or "medium"
        intent = intent.strip() or recommendation.title
        digest = hashlib.sha256(
            "\x1f".join(
                (
                    base_sha,
                    recommendation.fingerprint,
                    intent,
                    hashlib.sha256((diff or "").encode()).hexdigest(),
                    repr(plan),
                )
            ).encode()
        ).hexdigest()
        proposal = ChangeProposal(
            id=f"cp-{digest[:16]}",
            recommendation_id=recommendation.id,
            recommendation_fingerprint=recommendation.fingerprint,
            intent=intent,
            rationale=recommendation.description,
            base_sha=base_sha,
            changes=tuple(changes),
            diff=diff,
            risks=tuple(risks),
            risk_level=risk_level,
            test_plan=plan,
            success_criteria=(
                "ogni comando del piano di test esce con 0 nel workspace isolato",
                *recommendation.verification_steps,
            ),
            rollback=(
                "nessuna modifica raggiunge la copia di lavoro prima dell'approvazione; "
                "per annullare basta eliminare il workspace isolato della proposta"
            ),
            evidence=tuple(
                sorted({rec_ref, *(r.key for r in recommendation.evidence)})
            ),
            confidence="low"
            if origin.startswith("adapter:")
            else str(recommendation.confidence),
            origin=origin,
            created_at=self._clock(),
        )
        status = ProposalStatus.READY if diff is not None else ProposalStatus.PLAN_ONLY
        reason = "ok" if diff is not None else "diff_missing"
        return ProposalResult(status, reason, proposal, tuple(diagnostics))
