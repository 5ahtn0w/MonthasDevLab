"""F052 — validazione di accettazione.

Dice, requisito per requisito, se le prove raccolte bastano. Non esegue test e non
decide l'accettazione: produce un rapporto e prepara la richiesta per una persona.

Come una prova arriva a un requisito:

- un criterio di accettazione è legato a un requisito dalla matrice (F049); conta solo
  il legame ``declared`` (il criterio nomina il requisito). Un legame dedotto è un
  candidato da confermare;
- un test è legato a un criterio da un collegamento dichiarato o verificato, non
  obsoleto; un collegamento dedotto è un candidato da confermare;
- una prova di tipo ``test`` è riferita a un test (``file::nome`` come lo scrive il
  programma di test, oppure col nome qualificato dal modulo).

Stato di un criterio: ``failed`` se una prova corrente è fallita; altrimenti ``passed``
se almeno una prova corrente è passata; altrimenti ``stale`` se c'erano solo prove
superate (hash diverso dal sorgente corrente, o troppo vecchie); altrimenti
``unverified``. Saltato, errore e ignoto non valgono mai come passato.

Stato di un requisito: ``not_satisfied`` se un suo criterio o un suo test diretto è
fallito; ``unverified`` se non ha criteri dichiarati; ``satisfied`` se tutti i criteri
sono passati; ``partially_satisfied`` se solo alcuni; ``stale_evidence`` se nessuno è
passato e almeno uno aveva prove superate; altrimenti ``unverified``.

Le prove di tipo ``lint`` e ``validation`` non soddisfano criteri: se una corrente non
è passata, il rilascio non è pronto.
"""

from __future__ import annotations

import hashlib
import json
import logging
import unicodedata
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Any

from monthasdevmind.observability import log_event
from monthasdevmind.specs.models import SpecificationError
from monthasdevmind.specs.requirements import RequirementKind, RequirementSet
from monthasdevmind.traceability.service import (
    MatrixRow,
    TraceabilityMatrix,
    same_test,
)

SCHEMA_VERSION = 1

EVIDENCE_KINDS = ("test", "lint", "validation")
EVIDENCE_STATUSES = ("passed", "failed", "skipped", "error", "unknown")
_MAX_LABEL = 300
#: una prova datata oltre questo margine nel futuro non è corrente
_CLOCK_SKEW = timedelta(minutes=5)
READINESS = ("not_ready", "ready_for_review")


class AcceptanceError(SpecificationError):
    """``current_source_unknown``, ``schema_mismatch``, ``invalid_evidence``,
    ``duplicate_evidence``, ``invalid_acceptance_options``."""


class VerdictStatus(StrEnum):
    SATISFIED = "satisfied"
    NOT_SATISFIED = "not_satisfied"
    PARTIALLY_SATISFIED = "partially_satisfied"
    UNVERIFIED = "unverified"
    STALE_EVIDENCE = "stale_evidence"


#: ordine di uscita: prima ciò che blocca
_STATUS_ORDER = (
    VerdictStatus.NOT_SATISFIED,
    VerdictStatus.STALE_EVIDENCE,
    VerdictStatus.PARTIALLY_SATISFIED,
    VerdictStatus.UNVERIFIED,
    VerdictStatus.SATISFIED,
)


def evidence_id_for(
    kind: str, reference: str, status: str, source_sha256: str, executed_at: datetime
) -> str:
    seed = f"{kind}|{reference}|{status}|{source_sha256}|{executed_at.isoformat()}"
    return "EV-" + hashlib.sha256(seed.encode("utf-8")).hexdigest()[:12]


@dataclass(frozen=True, slots=True)
class Evidence:
    evidence_id: str
    kind: str
    status: str
    #: hash dello stato dei sorgenti su cui la prova è stata raccolta
    source_sha256: str
    executed_at: datetime
    command_exit_code: int | None
    #: il test (``file::nome``) o il comando a cui la prova si riferisce
    reference: str
    environment: str

    def __post_init__(self) -> None:
        if self.kind not in EVIDENCE_KINDS or self.status not in EVIDENCE_STATUSES:
            raise AcceptanceError("invalid_evidence")
        if not self.evidence_id or not self.reference or not self.environment:
            raise AcceptanceError("invalid_evidence")
        # questi testi finiscono nel rapporto: una riga sola, senza caratteri di controllo
        for text in (self.evidence_id, self.reference, self.environment):
            if len(text) > _MAX_LABEL or any(
                unicodedata.category(char).startswith("C") for char in text
            ):
                raise AcceptanceError("invalid_evidence")
        if self.executed_at.tzinfo is None:
            raise AcceptanceError("invalid_evidence")
        # un esito «passato» con codice di uscita diverso da zero si contraddice
        if self.status == "passed" and self.command_exit_code not in (None, 0):
            raise AcceptanceError("invalid_evidence")

    def to_json(self) -> dict[str, Any]:
        return {
            "evidence_id": self.evidence_id,
            "kind": self.kind,
            "status": self.status,
            "source_sha256": self.source_sha256,
            "executed_at": self.executed_at.astimezone(UTC).isoformat(),
            "command_exit_code": self.command_exit_code,
            "reference": self.reference,
            "environment": self.environment,
        }


@dataclass(frozen=True, slots=True)
class EvidenceBundle:
    evidence: tuple[Evidence, ...]
    #: False se chi l'ha raccolto sa che manca qualcosa (esecuzione interrotta, filtro)
    complete: bool = True
    schema_version: int = SCHEMA_VERSION


@dataclass(frozen=True, slots=True)
class AcceptanceOptions:
    #: se False, un requisito senza criteri è giudicato dai suoi test diretti
    require_acceptance_criteria: bool = True
    max_evidence_age: timedelta | None = None

    def __post_init__(self) -> None:
        if self.max_evidence_age is not None and self.max_evidence_age <= timedelta(0):
            raise AcceptanceError("invalid_acceptance_options")


@dataclass(frozen=True, slots=True)
class RequirementVerdict:
    requirement_id: str
    status: VerdictStatus
    evidence_ids: tuple[str, ...]
    reasons: tuple[str, ...]
    #: criteri e test legati solo per deduzione: da confermare, non contano
    candidates_to_confirm: tuple[str, ...] = ()
    explicit_id: str | None = None

    def to_json(self) -> dict[str, Any]:
        return {
            "requirement_id": self.requirement_id,
            "explicit_id": self.explicit_id,
            "status": self.status.value,
            "evidence_ids": list(self.evidence_ids),
            "reasons": list(self.reasons),
            "candidates_to_confirm": list(self.candidates_to_confirm),
        }


@dataclass(frozen=True, slots=True)
class AcceptanceReport:
    verdicts: tuple[RequirementVerdict, ...]
    counts: Mapping[str, int]
    release_readiness: str  # "not_ready" | "ready_for_review": «accepted» non esiste
    readiness_reasons: tuple[str, ...]
    source_sha256: str
    complete: bool
    #: ambienti in cui le prove sono state raccolte: un esito non vale per gli altri
    environments: tuple[str, ...] = ()
    evaluated_at: datetime | None = None
    #: prove riferite a un test che nessun criterio o requisito dichiara
    unmatched_evidence_ids: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    schema_version: int = SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.release_readiness not in READINESS:
            raise AcceptanceError("invalid_readiness")

    def to_json(self) -> dict[str, Any]:
        return {
            "verdicts": [item.to_json() for item in self.verdicts],
            "counts": dict(self.counts),
            "release_readiness": self.release_readiness,
            "readiness_reasons": list(self.readiness_reasons),
            "source_sha256": self.source_sha256,
            "complete": self.complete,
            "environments": list(self.environments),
            "evaluated_at": None
            if self.evaluated_at is None
            else self.evaluated_at.astimezone(UTC).isoformat(),
            "unmatched_evidence_ids": list(self.unmatched_evidence_ids),
            "warnings": list(self.warnings),
            "schema_version": self.schema_version,
        }

    @property
    def report_hash(self) -> str:
        """Hash del contenuto del rapporto: lo stesso giudizio dà lo stesso hash, quindi
        il momento della valutazione non ne fa parte."""
        content = {k: v for k, v in self.to_json().items() if k != "evaluated_at"}
        text = json.dumps(content, sort_keys=True, ensure_ascii=True)
        return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class AcceptanceApprovalRequest:
    """Ciò che una persona deve vedere per decidere. Non contiene una decisione e non
    ne registra: chi la riceve la porta nel flusso di approvazione."""

    action: str
    report_hash: str
    source_sha256: str
    release_readiness: str
    not_satisfied: tuple[str, ...]
    risks: tuple[str, ...]
    environments: tuple[str, ...]
    counts: Mapping[str, int] = field(default_factory=dict)
    decision: None = None

    def to_json(self) -> dict[str, Any]:
        return {
            "action": self.action,
            "report_hash": self.report_hash,
            "source_sha256": self.source_sha256,
            "release_readiness": self.release_readiness,
            "not_satisfied": list(self.not_satisfied),
            "risks": list(self.risks),
            "environments": list(self.environments),
            "counts": dict(self.counts),
            "decision": None,
        }


def _utc_now() -> datetime:
    return datetime.now(UTC)


class AcceptanceValidator:
    def __init__(
        self,
        options: AcceptanceOptions | None = None,
        *,
        clock: Callable[[], datetime] | None = None,
        logger: logging.Logger | None = None,
    ) -> None:
        self._options = options or AcceptanceOptions()
        self._clock = clock or _utc_now
        self._logger = logger or logging.getLogger(__name__)

    def validate(
        self,
        requirements: RequirementSet,
        matrix: TraceabilityMatrix,
        evidence: EvidenceBundle | None,
        *,
        current_source_sha256: str,
        sources_complete: bool = True,
    ) -> AcceptanceReport:
        """``sources_complete`` è falso quando chi ha calcolato lo stato dei sorgenti
        non è riuscito a leggerne una parte: il rapporto non può dirsi completo."""
        if not current_source_sha256 or not current_source_sha256.strip():
            raise AcceptanceError("current_source_unknown")
        if requirements.schema_version != SCHEMA_VERSION or (
            evidence is not None and evidence.schema_version != SCHEMA_VERSION
        ):
            raise AcceptanceError("schema_mismatch")
        now = self._clock()
        warnings: list[str] = []
        items = () if evidence is None else evidence.evidence
        if len({item.evidence_id for item in items}) != len(items):
            raise AcceptanceError("duplicate_evidence")
        if evidence is None:
            warnings.append("evidence_missing")
        elif not evidence.complete:
            warnings.append("evidence_incomplete")
        if not requirements.complete:
            warnings.append("requirements_incomplete")
        if not matrix.complete:
            warnings.append("matrix_incomplete")
        if not sources_complete:
            warnings.append("sources_incomplete")

        def current(item: Evidence) -> bool:
            if item.source_sha256 != current_source_sha256:
                return False
            if item.executed_at - now > _CLOCK_SKEW:
                return False
            age = self._options.max_evidence_age
            return age is None or now - item.executed_at <= age

        tests = [item for item in items if item.kind == "test"]
        used: set[str] = set()
        rows = {row.requirement_id: row for row in matrix.rows}

        def judge(row: MatrixRow | None) -> tuple[str, list[str], list[str], list[str]]:
            """Stato delle prove dei test dichiarati di una riga: stato, prove usate,
            motivi, candidati dedotti."""
            if row is None:
                return "unverified", [], [], []
            declared = [
                link
                for link in row.links
                if link.target_kind == "test" and link.link_id not in row.stale_link_ids
            ]
            candidates = sorted(
                {link.target_ref for link in declared if link.provenance == "inferred"}
            )
            refs = sorted(
                {link.target_ref for link in declared if link.provenance != "inferred"}
            )
            found = [
                item
                for item in tests
                if any(same_test(ref, item.reference) for ref in refs)
            ]
            used.update(item.evidence_id for item in found)
            ids = sorted(item.evidence_id for item in found)
            fresh = [item for item in found if current(item)]
            failed = sorted(i.evidence_id for i in fresh if i.status == "failed")
            if failed:
                return "failed", ids, [f"failed:{i}" for i in failed], candidates
            # per ogni test dichiarato conta il suo esito corrente più recente: un errore
            # o un salto dopo un successo lo toglie, e un test senza esito non è passato
            latest: dict[str, str] = {}
            for ref in refs:
                mine = sorted(
                    (item for item in fresh if same_test(ref, item.reference)),
                    key=lambda item: (item.executed_at, item.evidence_id),
                )
                if mine:
                    latest[ref] = mine[-1].status
            if len(latest) == len(refs) and set(latest.values()) == {"passed"}:
                return "passed", ids, [], candidates
            if "passed" in latest.values():
                return "partial", ids, ["not_all_tests_passed"], candidates
            if len(found) > len(fresh):
                return "stale", ids, ["evidence_not_current"], candidates
            if found:
                other = sorted({item.status for item in found})
                return "unverified", ids, [f"only:{','.join(other)}"], candidates
            reason = "no_evidence" if refs else "no_declared_test"
            if row.stale_link_ids and not refs:
                reason = "test_link_stale"
            return "unverified", ids, [reason], candidates

        verdicts: list[RequirementVerdict] = []
        for requirement in requirements.requirements:
            if requirement.kind is RequirementKind.ACCEPTANCE_CRITERION:
                continue
            rid = requirement.requirement_id
            row = rows.get(rid)
            criteria = () if row is None else row.criteria
            declared = sorted(
                cid for cid, provenance in criteria if provenance == "declared"
            )
            candidates = {
                cid for cid, provenance in criteria if provenance != "declared"
            }
            evidence_ids: set[str] = set()
            reasons: list[str] = []
            own_state, own_ids, own_reasons, own_candidates = judge(row)
            candidates.update(own_candidates)
            states: dict[str, str] = {}
            for cid in declared:
                state, ids, why, more = judge(rows.get(cid))
                states[cid] = state
                evidence_ids.update(ids)
                candidates.update(more)
                reasons.extend(f"{cid}:{text}" for text in why)
            if not declared and not self._options.require_acceptance_criteria:
                # senza criteri e con l'opzione spenta, giudicano i test diretti
                states[rid] = own_state
                reasons.extend(own_reasons)
            if own_state == "failed" or states.get(rid) is not None:
                evidence_ids.update(own_ids)
            if own_state == "failed" and rid not in states:
                reasons.extend(f"direct_test_{text}" for text in own_reasons)

            values = list(states.values())
            if "failed" in values or own_state == "failed":
                status = VerdictStatus.NOT_SATISFIED
            elif not values:
                status = VerdictStatus.UNVERIFIED
                reasons.append("no_acceptance_criteria")
            elif all(value == "passed" for value in values):
                status = VerdictStatus.SATISFIED
            elif "passed" in values or "partial" in values:
                status = VerdictStatus.PARTIALLY_SATISFIED
            elif "stale" in values:
                status = VerdictStatus.STALE_EVIDENCE
            else:
                status = VerdictStatus.UNVERIFIED
            verdicts.append(
                RequirementVerdict(
                    rid,
                    status,
                    tuple(sorted(evidence_ids)),
                    tuple(reasons),
                    tuple(sorted(candidates)),
                    requirement.explicit_id,
                )
            )
        verdicts.sort(
            key=lambda item: (_STATUS_ORDER.index(item.status), item.requirement_id)
        )
        counts = {
            status.value: sum(item.status is status for item in verdicts)
            for status in VerdictStatus
        }
        complete = (
            evidence is not None
            and evidence.complete
            and requirements.complete
            and matrix.complete
            and sources_complete
        )
        reasons_out: list[str] = []
        if not complete:
            reasons_out.append("report_incomplete")
        for status in _STATUS_ORDER[:-1]:
            if counts[status.value]:
                reasons_out.append(f"{status.value}:{counts[status.value]}")
        if not verdicts:
            reasons_out.append("no_requirements")
        for item in sorted(items, key=lambda e: e.evidence_id):
            if item.kind != "test" and current(item) and item.status != "passed":
                reasons_out.append(f"{item.kind}_{item.status}:{item.evidence_id}")
            # un test rotto sui sorgenti correnti blocca anche se nessun requisito lo nomina
            if (
                item.kind == "test"
                and item.evidence_id not in used
                and current(item)
                and item.status in ("failed", "error")
            ):
                reasons_out.append(f"unlinked_test_{item.status}:{item.evidence_id}")
        report = AcceptanceReport(
            verdicts=tuple(verdicts),
            counts=counts,
            release_readiness="not_ready" if reasons_out else "ready_for_review",
            readiness_reasons=tuple(reasons_out),
            source_sha256=current_source_sha256,
            complete=complete,
            environments=tuple(sorted({item.environment for item in items})),
            evaluated_at=now,
            unmatched_evidence_ids=tuple(
                sorted(
                    item.evidence_id for item in tests if item.evidence_id not in used
                )
            ),
            warnings=tuple(warnings),
        )
        log_event(
            self._logger,
            "acceptance_validation",
            status="ok" if complete else "partial",
            readiness=report.release_readiness,
            evidence=len(items),
            **counts,
        )
        return report

    def prepare_approval_request(
        self, report: AcceptanceReport
    ) -> AcceptanceApprovalRequest:
        """Prepara la richiesta per una persona. Non la invia e non registra decisioni."""
        blocking = (VerdictStatus.NOT_SATISFIED, VerdictStatus.PARTIALLY_SATISFIED)
        return AcceptanceApprovalRequest(
            action="acceptance.review",
            report_hash=report.report_hash,
            source_sha256=report.source_sha256,
            release_readiness=report.release_readiness,
            not_satisfied=tuple(
                item.requirement_id
                for item in report.verdicts
                if item.status in blocking
            ),
            risks=(*report.readiness_reasons, *report.warnings),
            environments=report.environments,
            counts=dict(report.counts),
        )

    def to_markdown(self, report: AcceptanceReport) -> str:
        lines = [
            "# Rapporto di accettazione",
            "",
            f"- Prontezza: `{report.release_readiness}` (la decisione resta a una persona)",
            "- Completo: " + ("sì" if report.complete else "no"),
            f"- Sorgenti: `{report.source_sha256}`",
            "- Ambienti delle prove: " + (", ".join(report.environments) or "nessuno"),
            "- Motivi: " + (", ".join(report.readiness_reasons) or "nessuno"),
            "",
            "| Requisito | Stato | Prove | Motivi |",
            "|---|---|---:|---|",
        ]
        for item in report.verdicts:
            lines.append(
                f"| {item.explicit_id or item.requirement_id} | {item.status.value} | "
                f"{len(item.evidence_ids)} | {'; '.join(item.reasons) or '-'} |"
            )
        return "\n".join(lines) + "\n"
