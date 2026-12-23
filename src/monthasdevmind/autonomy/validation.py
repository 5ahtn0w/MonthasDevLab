"""F035 — validazione: confronta la proposta con ciò che è successo nel workspace.

Non muta nulla e non approva nulla: produce un rapporto immutabile legato a base e albero,
con controlli ``pass | fail | warn | unknown``. ``unknown`` non è mai ``pass``: uno
strumento mancante o un confronto impossibile restano visibili e, per i controlli che la
policy indica, bloccano. La decisione è di una persona (F036).

Confronto con la base: gli esiti arrivano come codici d'uscita, non come elenco dei singoli
test. Se un comando fallisce anche sulla base, non si può dire che la modifica non aggiunga
fallimenti: il controllo diventa ``unknown``, non ``warn``.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import PurePosixPath
from typing import Any

from monthasdevmind.autonomy.proposals import ChangeKind, ChangeProposal
from monthasdevmind.autonomy.testing import CommandStatus, TestRunReport

__all__ = [
    "ChangeValidator",
    "CheckStatus",
    "ValidationCheck",
    "ValidationError",
    "ValidationPolicy",
    "ValidationReport",
]

_SUPPLY_CHAIN = (
    "pyproject.toml",
    "uv.lock",
    "requirements.txt",
    "setup.py",
    "setup.cfg",
)


class CheckStatus(StrEnum):
    PASS = "pass"
    FAIL = "fail"
    WARN = "warn"
    UNKNOWN = "unknown"


class ValidationError(Exception):
    """Ingresso malformato: errore infrastrutturale, non un esito della validazione."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True, slots=True)
class ValidationCheck:
    id: str
    status: CheckStatus
    summary: str
    evidence: tuple[str, ...]
    blocker: bool = False

    def to_json(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "status": str(self.status),
            "summary": self.summary,
            "evidence": list(self.evidence),
            "blocker": self.blocker,
        }


@dataclass(frozen=True, slots=True)
class ValidationPolicy:
    """Quali controlli bloccano. ``fail_blocks``: bloccano se falliti; ``unknown_blocks``:
    bloccano anche se ignoti. Il validatore non riduce mai i divieti della policy F004."""

    fail_blocks: frozenset[str] = frozenset(
        {"binding", "scope", "forbidden_files", "tests", "ruff", "workspace_drift"}
    )
    unknown_blocks: frozenset[str] = frozenset({"tests"})
    high_impact_dependents: int = 10


@dataclass(frozen=True, slots=True)
class ValidationReport:
    proposal_id: str
    base_sha: str
    head_tree: str
    checks: tuple[ValidationCheck, ...]
    residual_risks: tuple[str, ...]
    created_at: datetime
    schema_version: int = 1

    @property
    def blockers(self) -> tuple[str, ...]:
        return tuple(c.id for c in self.checks if c.blocker)

    @property
    def unknown(self) -> tuple[str, ...]:
        return tuple(c.id for c in self.checks if c.status is CheckStatus.UNKNOWN)

    @property
    def recommendation(self) -> str:
        """``blocked`` o ``ready_for_review``: mai «approvata»."""
        return "blocked" if self.blockers else "ready_for_review"

    def to_json(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "proposal_id": self.proposal_id,
            "base_sha": self.base_sha,
            "head_tree": self.head_tree,
            "recommendation": self.recommendation,
            "blockers": list(self.blockers),
            "unknown": list(self.unknown),
            "checks": [c.to_json() for c in self.checks],
            "residual_risks": list(self.residual_risks),
            "created_at": self.created_at.astimezone(UTC).isoformat(),
        }


def _is_test(path: str) -> bool:
    pure = PurePosixPath(path)
    return (
        "tests" in pure.parts[:-1]
        or pure.name.startswith("test_")
        or pure.name.endswith("_test.py")
        or pure.name == "conftest.py"
    )


def _utc_now() -> datetime:
    return datetime.now(UTC)


class ChangeValidator:
    def __init__(
        self,
        *,
        policy: ValidationPolicy = ValidationPolicy(),
        is_forbidden: Callable[[str], bool] = lambda path: False,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._policy = policy
        self._is_forbidden = is_forbidden
        self._clock = clock

    def validate(
        self,
        proposal: ChangeProposal,
        *,
        base_sha: str,
        head_tree: str,
        changed_files: Sequence[tuple[str, str]],
        test_report: TestRunReport,
        tree_after_tests: str | None = None,
        baseline_report: TestRunReport | None = None,
        dependents: Mapping[str, int] | None = None,
    ) -> ValidationReport:
        """``head_tree``: albero dopo l'applicazione; ``tree_after_tests``: dopo i test;
        ``dependents``: file → moduli che ne dipendono (F016), None se non disponibile."""
        if not isinstance(test_report, TestRunReport) or (
            baseline_report is not None
            and not isinstance(baseline_report, TestRunReport)
        ):
            raise ValidationError("malformed_report")
        try:
            changed = tuple(sorted((str(p), ChangeKind(k)) for p, k in changed_files))
        except (TypeError, ValueError) as error:
            raise ValidationError("malformed_changed_files") from error
        checks = [
            self._binding(proposal, base_sha, head_tree, test_report),
            self._scope(proposal, changed),
            self._forbidden(changed),
            self._tool("tests", "pytest", test_report, baseline_report),
            self._tool("ruff", "ruff", test_report, baseline_report),
            self._new_tests(changed),
            self._security(changed),
            self._impact(changed, dependents),
            self._drift(head_tree, tree_after_tests),
        ]
        final = tuple(
            ValidationCheck(c.id, c.status, c.summary, c.evidence, self._blocks(c))
            for c in checks
        )
        risks = [*proposal.risks]
        risks += [f"{c.id}: {c.summary}" for c in final if c.status is CheckStatus.WARN]
        risks += [
            f"{c.id}: non verificato ({c.summary})"
            for c in final
            if c.status is CheckStatus.UNKNOWN
        ]
        return ValidationReport(
            proposal.id, base_sha, head_tree, final, tuple(risks), self._clock()
        )

    def _blocks(self, check: ValidationCheck) -> bool:
        if check.status is CheckStatus.FAIL:
            return check.id in self._policy.fail_blocks
        if check.status is CheckStatus.UNKNOWN:
            return check.id in self._policy.unknown_blocks
        return False

    @staticmethod
    def _binding(proposal, base_sha, head_tree, report) -> ValidationCheck:
        refs = (f"base:{base_sha}", f"tree:{head_tree}")
        if proposal.base_sha != base_sha:
            return ValidationCheck(
                "binding", CheckStatus.FAIL, "la base non è quella della proposta", refs
            )
        if report.workspace_tree != head_tree:
            return ValidationCheck(
                "binding",
                CheckStatus.FAIL,
                "il rapporto dei test riguarda un altro albero",
                (*refs, f"report_tree:{report.workspace_tree}"),
            )
        return ValidationCheck(
            "binding", CheckStatus.PASS, "proposta, albero e test coincidono", refs
        )

    @staticmethod
    def _scope(proposal, changed) -> ValidationCheck:
        planned = {(c.path, c.kind) for c in proposal.changes}
        actual = set(changed)
        if planned == actual:
            return ValidationCheck(
                "scope",
                CheckStatus.PASS,
                f"{len(actual)} file, tutti previsti dalla proposta",
                tuple(f"{k}:{p}" for p, k in sorted(actual)),
            )
        extra = sorted(f"imprevisto {k}:{p}" for p, k in actual - planned)
        missing = sorted(f"mancante {k}:{p}" for p, k in planned - actual)
        return ValidationCheck(
            "scope",
            CheckStatus.FAIL,
            "le modifiche nel workspace non coincidono con la proposta",
            tuple(extra + missing),
        )

    def _forbidden(self, changed) -> ValidationCheck:
        hits = tuple(sorted(p for p, _ in changed if self._is_forbidden(p)))
        if hits:
            return ValidationCheck(
                "forbidden_files", CheckStatus.FAIL, "file vietati dalla policy", hits
            )
        return ValidationCheck(
            "forbidden_files",
            CheckStatus.PASS,
            "nessun file vietato fra quelli modificati",
            tuple(p for p, _ in changed) or ("nessun file",),
        )

    @staticmethod
    def _tool(check_id, tool, report, baseline) -> ValidationCheck:
        mine = [r for r in report.results if _tool_of(r.argv)[0] == tool]
        proving = [r for r in mine if tool != "ruff" or _tool_of(r.argv)[1] == "check"]
        if not proving:
            what = "ruff check" if tool == "ruff" else tool
            return ValidationCheck(
                check_id, CheckStatus.UNKNOWN, f"{what} non è nel piano di test", ()
            )
        refs = tuple(
            f"{' '.join(r.argv)} -> {r.status}"
            + (f" (exit {r.exit_code})" if r.exit_code is not None else "")
            for r in mine
        )
        # un fallimento certo vince su tutto: un comando saltato dopo non lo attenua
        if not any(r.status is CommandStatus.FAILED for r in mine):
            if all(r.status is CommandStatus.PASSED for r in mine):
                return ValidationCheck(
                    check_id, CheckStatus.PASS, f"{tool} verde", refs
                )
            return ValidationCheck(
                check_id,
                CheckStatus.UNKNOWN,
                f"{tool} non ha dato un esito (timeout, strumento assente o non eseguito)",
                refs,
            )
        failed = {r.argv for r in mine if r.status is CommandStatus.FAILED}
        if baseline is None:
            return ValidationCheck(
                check_id, CheckStatus.FAIL, f"{tool} fallisce; base non eseguita", refs
            )
        base = {r.argv: r.status for r in baseline.results}
        if all(base.get(argv) is CommandStatus.PASSED for argv in failed):
            return ValidationCheck(
                check_id,
                CheckStatus.FAIL,
                f"{tool} fallisce e sulla base passava: regressione della modifica",
                (*refs, *(f"base: {' '.join(a)} -> passed" for a in sorted(failed))),
            )
        return ValidationCheck(
            check_id,
            CheckStatus.UNKNOWN,
            f"{tool} fallisce anche sulla base: non si può attribuire alla modifica",
            (*refs, *(f"base: {' '.join(a)} -> {base.get(a)}" for a in sorted(failed))),
        )

    @staticmethod
    def _new_tests(changed) -> ValidationCheck:
        source = [
            p
            for p, k in changed
            if k is not ChangeKind.DELETE and p.endswith(".py") and not _is_test(p)
        ]
        tests = tuple(
            p for p, k in changed if k is not ChangeKind.DELETE and _is_test(p)
        )
        if not source:
            return ValidationCheck(
                "new_tests",
                CheckStatus.PASS,
                "nessun sorgente Python modificato",
                tests,
            )
        if tests:
            return ValidationCheck(
                "new_tests", CheckStatus.PASS, "la modifica porta test", tests
            )
        return ValidationCheck(
            "new_tests",
            CheckStatus.WARN,
            "sorgenti modificati senza test nuovi o aggiornati",
            tuple(source),
        )

    @staticmethod
    def _security(changed) -> ValidationCheck:
        notes = [f"eliminazione:{p}" for p, k in changed if k is ChangeKind.DELETE]
        notes += [
            f"dipendenze o automazioni:{p}"
            for p, _ in changed
            if p in _SUPPLY_CHAIN or p.startswith((".github/", ".gitlab/"))
        ]
        if notes:
            return ValidationCheck(
                "security_policy",
                CheckStatus.WARN,
                "modifiche sensibili: chiedono una lettura esplicita",
                tuple(sorted(notes)),
            )
        return ValidationCheck(
            "security_policy",
            CheckStatus.PASS,
            "nessuna eliminazione, dipendenza o automazione toccata",
            tuple(p for p, _ in changed) or ("nessun file",),
        )

    def _impact(self, changed, dependents) -> ValidationCheck:
        if dependents is None:
            return ValidationCheck(
                "impact_review",
                CheckStatus.UNKNOWN,
                "grafo del codice non disponibile o superato",
                (),
            )
        counts = {p: dependents.get(p, 0) for p, _ in changed}
        refs = tuple(f"{p}: {n} dipendenti" for p, n in sorted(counts.items()))
        high = [
            p for p, n in counts.items() if n >= self._policy.high_impact_dependents
        ]
        if high:
            return ValidationCheck(
                "impact_review",
                CheckStatus.WARN,
                f"{len(high)} file con molti dipendenti: rileggere i chiamanti",
                refs,
            )
        return ValidationCheck(
            "impact_review",
            CheckStatus.PASS,
            "impatto contenuto",
            refs or ("nessun file",),
        )

    @staticmethod
    def _drift(head_tree, after) -> ValidationCheck:
        if after is None:
            return ValidationCheck(
                "workspace_drift",
                CheckStatus.UNKNOWN,
                "albero dopo i test non rilevato",
                (),
            )
        refs = (f"tree:{head_tree}", f"after_tests:{after}")
        if after != head_tree:
            return ValidationCheck(
                "workspace_drift",
                CheckStatus.FAIL,
                "i test hanno cambiato il workspace: ciò che è stato provato non è il diff",
                refs,
            )
        return ValidationCheck(
            "workspace_drift", CheckStatus.PASS, "workspace invariato dopo i test", refs
        )


def _ok(result: Any) -> bool:
    return result.status is CommandStatus.PASSED


def _tool_of(argv: Sequence[str]) -> tuple[str, str]:
    """(strumento, sottocomando) dalla posizione nel comando, mai da un argomento qualunque:
    ``uv run pytest -q`` → pytest; ``python -m pytest`` → pytest; ``ruff check x`` → ruff, check.
    """
    rest = list(argv)
    if rest[:2] == ["uv", "run"]:
        rest = rest[2:]
    # su Windows l'interprete arriva come C:\\...\\python.exe: prima si uniformano le barre
    if rest and PurePosixPath(rest[0].replace("\\", "/")).name.startswith("python"):
        at = 1
        while at < len(rest) and rest[at].startswith("-") and rest[at] != "-m":
            at += 1
        if at < len(rest) and rest[at] == "-m":
            rest = rest[at + 1 :]
    if not rest:
        return "", ""
    name = PurePosixPath(rest[0].replace("\\", "/")).name
    return name, rest[1] if len(rest) > 1 else ""
