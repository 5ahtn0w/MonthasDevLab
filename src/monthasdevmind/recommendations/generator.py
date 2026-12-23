"""F028 — generatore di raccomandazioni: finding ed evidenze diventano proposte azionabili.

Contratto:
- **baseline a regole** (tabella ``RULES``, versionata con ``TAXONOMY_VERSION``): ogni regola
  nota dà categoria, severità, sforzo, proposta e passi di verifica misurabili; una regola
  sconosciuta è saltata con diagnostica ``unknown_rule``, mai in silenzio;
- **evidenza o ipotesi**: una raccomandazione senza evidenza è ``hypothesis`` con confidenza
  ``low``; lo sono per costruzione anche le regole che la fonte stessa dichiara incerte
  (MDM006 «candidato codice morto») e le conclusioni su dati indisponibili (verdetto
  ``unknown`` di un agente o ricerca dei test indisponibile): «non so» non diventa «manca»;
- **impronta** ``fingerprint`` = hash di (tassonomia, categoria, regola canonica, bersaglio):
  il bersaglio è il simbolo qualificato che contiene il finding, altrimenti il file, oppure
  l'insieme ordinato dei moduli di un ciclo. Righe, messaggi e valori misurati restano fuori,
  così una riga aggiunta sopra la funzione non rende «nuova» la raccomandazione (F030 collega
  le ricorrenze fra snapshot con questa impronta). Finding con la stessa impronta sono UNA
  raccomandazione con più evidenze; la stessa evidenza da due fonti conta una volta;
- **ID** ``rec-`` + hash(snapshot, impronta): deterministico entro lo snapshot;
- **nessuna patch**: ``proposed_solution`` descrive, F032 scriverà le modifiche;
- adapter opzionale (``SuggestionAdapter``, es. un LLM): se fallisce la baseline continua con
  diagnostica ``adapter_failed``; un suggerimento che non cita evidenze già raccolte diventa
  ``hypothesis``; uno senza passi di verifica è scartato (``no_verification_steps``);
- **completezza**: ``complete`` è vero solo se ogni ingresso era completo (qualità senza
  strumenti mancanti, impatto non troncato né con sezioni indisponibili, orchestrazione
  completa, adapter riuscito): zero raccomandazioni da un ingresso parziale non è «pulito».

Testi redatti (``observability.redact``): nessun segreto né percorso assoluto della home.

Limite dichiarato (revisione del 23/12): il bersaglio di un simbolo è ``file::simbolo``. Un
file il cui nome contiene letteralmente ``::`` (``a.py::f``) ha lo stesso bersaglio del
simbolo ``f`` di ``a.py``: i due finding diventano una sola raccomandazione, con entrambi
i file elencati.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Protocol

from monthasdevmind.observability import redact

__all__ = [
    "RULES",
    "SCHEMA_VERSION",
    "TAXONOMY_VERSION",
    "Category",
    "Confidence",
    "Effort",
    "EvidenceRef",
    "GenerationDiagnostic",
    "GenerationInput",
    "GenerationResult",
    "Recommendation",
    "RecommendationGenerator",
    "RecommendationStatus",
    "RuleTemplate",
    "Severity",
    "Suggestion",
    "SuggestionAdapter",
    "claims_from_orchestration",
    "dependents_from_graph",
]

SCHEMA_VERSION = 1
TAXONOMY_VERSION = 1
_TEXT_CAP = 600


class Category(StrEnum):
    CORRECTNESS = "correctness"
    ERROR_HANDLING = "error_handling"
    SECURITY = "security"
    ARCHITECTURE = "architecture"
    COMPLEXITY = "complexity"
    MAINTAINABILITY = "maintainability"
    DEAD_CODE = "dead_code"
    TESTING = "testing"
    STYLE = "style"


class Severity(StrEnum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


SEVERITY_ORDER = {s: i for i, s in enumerate(Severity)}


class Confidence(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class Effort(StrEnum):
    SMALL = "small"
    MEDIUM = "medium"
    LARGE = "large"


class RecommendationStatus(StrEnum):
    OPEN = "open"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    IMPLEMENTED = "implemented"
    DISMISSED = "dismissed"
    SUPERSEDED = "superseded"


_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")


def plain(text: object) -> str:
    """Testo senza caratteri di controllo: un nome di file con ESC non riscrive il terminale."""
    return _CONTROL.sub("", str(text))


def _clip(text: str, cap: int = _TEXT_CAP) -> str:
    text = redact(plain(" ".join(str(text).split())))
    return text if len(text) <= cap else text[: cap - 1] + "…"


def _digest(*parts: object) -> str:
    raw = json.dumps(parts, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class EvidenceRef:
    """Riferimento verificabile a una prova (finding, impatto, affermazione di un agente)."""

    kind: str  # finding | impact | claim | tool
    source: str  # strumento o agente che l'ha prodotta
    ref: str  # regola o soggetto
    file: str | None = None
    line: int | None = None
    detail: str = ""

    @property
    def key(self) -> str:
        """Identità della prova senza la sorgente: due strumenti, stessa prova = stessa chiave."""
        return f"{self.kind}|{self.ref}|{self.file or ''}|{self.line or 0}"

    def sort_key(self) -> tuple[str, str, int, str, str]:
        return (self.file or "", self.ref, self.line or 0, self.kind, self.source)

    def to_json(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "source": self.source,
            "ref": self.ref,
            "file": self.file,
            "line": self.line,
            "detail": _clip(self.detail, 200),
        }


@dataclass(frozen=True, slots=True)
class RuleTemplate:
    category: Category
    severity: Severity
    effort: Effort
    title: str  # {target}
    solution: str
    verification: tuple[str, ...]  # {target} {file} {rule}
    hypothesis: bool = False


_RERUN = (
    "monthasdevmind quality --repository . --max-findings 10000 con exit 0: "
    "nessun finding {rules} su {target}"
)
_TESTS = "la suite di test esistente resta verde (stesso numero di test superati)"

RULES: Mapping[str, RuleTemplate] = {
    "MDM000": RuleTemplate(
        Category.CORRECTNESS,
        Severity.HIGH,
        Effort.SMALL,
        "Rendere analizzabile {target}",
        "Correggere l'errore di sintassi o di codifica che impedisce di leggere il file.",
        ("python -m py_compile {file} esce con 0", _RERUN),
    ),
    "MDM001": RuleTemplate(
        Category.MAINTAINABILITY,
        Severity.MEDIUM,
        Effort.MEDIUM,
        "Spezzare la funzione lunga {target}",
        "Estrarre i blocchi con responsabilità distinte in funzioni con nome e test propri.",
        (_RERUN + " (al massimo 80 righe)", _TESTS),
    ),
    "parameters": RuleTemplate(
        Category.MAINTAINABILITY,
        Severity.MEDIUM,
        Effort.MEDIUM,
        "Ridurre i parametri di {target}",
        "Raggruppare i parametri correlati in un oggetto di configurazione o dataclass.",
        (_RERUN + " (al massimo 7 parametri)", _TESTS),
    ),
    "complexity": RuleTemplate(
        Category.COMPLEXITY,
        Severity.MEDIUM,
        Effort.MEDIUM,
        "Ridurre la complessità di {target}",
        "Separare i rami in funzioni dedicate o tabelle di dispatch; togliere condizioni ripetute.",
        (_RERUN + " (complessità ciclomatica al massimo 12)", _TESTS),
    ),
    "MDM004": RuleTemplate(
        Category.COMPLEXITY,
        Severity.MEDIUM,
        Effort.SMALL,
        "Ridurre l'annidamento di {target}",
        "Usare uscite anticipate (guard clause) e funzioni di supporto al posto dei livelli annidati.",
        (_RERUN + " (annidamento al massimo 4)", _TESTS),
    ),
    "bare-except": RuleTemplate(
        Category.ERROR_HANDLING,
        Severity.MEDIUM,
        Effort.SMALL,
        "Restringere l'except nudo in {target}",
        "Catturare solo le eccezioni attese, così KeyboardInterrupt e SystemExit non vengono inghiottite.",
        (
            _RERUN,
            "un test che solleva l'eccezione attesa passa dal ramo di gestione",
            _TESTS,
        ),
    ),
    "MDM005": RuleTemplate(
        Category.ARCHITECTURE,
        Severity.MEDIUM,
        Effort.LARGE,
        "Spezzare il ciclo di import {target}",
        "Spostare il contratto condiviso in un modulo senza dipendenze o invertire la dipendenza.",
        (
            "monthasdevmind index seguito da quality: nessun MDM005 sul ciclo {target}",
            _TESTS,
        ),
    ),
    "MDM006": RuleTemplate(
        Category.DEAD_CODE,
        Severity.LOW,
        Effort.SMALL,
        "Verificare se {target} è codice morto",
        "Cercare usi dinamici (getattr, registri, entry point); se non ce ne sono, rimuovere la funzione.",
        (
            "ricerca testuale del nome in repository e configurazioni: 0 usi dinamici",
            _TESTS,
        ),
        hypothesis=True,
    ),
    "IMP001": RuleTemplate(
        Category.TESTING,
        Severity.MEDIUM,
        Effort.MEDIUM,
        "Aggiungere test per {target}, che ha dipendenti confermati",
        "Scrivere test che esercitino {target} sui casi usati dai dipendenti confermati.",
        (
            "monthasdevmind impact {target}: related_tests non vuoto",
            "i test nuovi falliscono se il comportamento di {target} cambia",
        ),
    ),
    "IMP001?": RuleTemplate(
        Category.TESTING,
        Severity.LOW,
        Effort.SMALL,
        "Verificare la copertura dei test di {target}",
        "La ricerca dei test non era disponibile: controllare se esistono test per {target}.",
        ("monthasdevmind impact {target}: sezione related_tests disponibile e letta",),
        hypothesis=True,
    ),
}

_SECURITY = {
    "dynamic_eval": "Sostituire eval in {target} con un parser esplicito (es. ast.literal_eval)",
    "dynamic_exec": "Eliminare exec in {target} o confinarlo a codice non controllato dall'utente",
    "shell_command": "Sostituire os.system in {target} con subprocess.run in lista, senza shell",
    "unsafe_deserialization": "Non deserializzare dati non fidati con pickle/marshal in {target}",
    "unsafe_yaml_load": "Usare yaml.safe_load al posto di yaml.load in {target}",
}


def _ruff_template(code: str, severity: str) -> RuleTemplate:
    if code.startswith(("E9", "F", "B")):
        category = Category.CORRECTNESS
    elif code.startswith("S"):
        category = Category.SECURITY
    elif code.startswith("PL"):
        category = Category.MAINTAINABILITY
    else:
        category = Category.STYLE
    sev = {"error": Severity.HIGH, "warning": Severity.MEDIUM}.get(
        severity, Severity.LOW
    )
    return RuleTemplate(
        category,
        sev,
        Effort.SMALL,
        f"Risolvere {code} (Ruff) in {{target}}",
        f"Applicare la correzione documentata da Ruff per {code}, senza cambiare il comportamento.",
        (f"ruff check {{file}} --select {code} riporta 0 occorrenze", _TESTS),
    )


# ── modello ──────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True, slots=True)
class Recommendation:
    id: str
    fingerprint: str
    snapshot_id: str
    rule_id: str
    source: str
    category: Category
    severity: Severity
    title: str
    description: str
    target: str
    affected_files: tuple[str, ...]
    evidence: tuple[EvidenceRef, ...]
    proposed_solution: str
    verification_steps: tuple[str, ...]
    confidence: Confidence
    hypothesis: bool
    effort: Effort | None
    impact: int | None  # dipendenti confermati; None = non misurato
    change_risk: str | None  # low | medium | high; None = non misurato
    status: RecommendationStatus = RecommendationStatus.OPEN

    def to_json(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "taxonomy_version": TAXONOMY_VERSION,
            "id": self.id,
            "fingerprint": self.fingerprint,
            "snapshot_id": self.snapshot_id,
            "rule_id": self.rule_id,
            "source": self.source,
            "category": str(self.category),
            "severity": str(self.severity),
            "title": self.title,
            "description": self.description,
            "target": self.target,
            "affected_files": list(self.affected_files),
            "evidence": [e.to_json() for e in self.evidence],
            "proposed_solution": self.proposed_solution,
            "verification_steps": list(self.verification_steps),
            "confidence": str(self.confidence),
            "hypothesis": self.hypothesis,
            "effort": str(self.effort) if self.effort else None,
            "impact": self.impact,
            "change_risk": self.change_risk,
            "status": str(self.status),
        }

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> Recommendation:
        """Ricostruisce dal formato di ``to_json`` (storico F030); ValueError se incoerente."""
        try:
            impact, change_risk = data.get("impact"), data.get("change_risk")
            if impact is not None and (
                isinstance(impact, bool) or not isinstance(impact, int) or impact < 0
            ):
                raise ValueError("invalid_recommendation")
            if change_risk is not None and change_risk not in ("low", "medium", "high"):
                raise ValueError("invalid_recommendation")
            return cls(
                id=str(data["id"]),
                fingerprint=str(data["fingerprint"]),
                snapshot_id=str(data["snapshot_id"]),
                rule_id=str(data["rule_id"]),
                source=str(data["source"]),
                category=Category(data["category"]),
                severity=Severity(data["severity"]),
                title=str(data["title"]),
                description=str(data["description"]),
                target=str(data["target"]),
                affected_files=tuple(str(f) for f in data["affected_files"]),
                evidence=tuple(
                    EvidenceRef(
                        str(e["kind"]),
                        str(e["source"]),
                        str(e["ref"]),
                        e.get("file"),
                        e.get("line"),
                        str(e.get("detail", "")),
                    )
                    for e in data["evidence"]
                ),
                proposed_solution=str(data["proposed_solution"]),
                verification_steps=tuple(str(s) for s in data["verification_steps"]),
                confidence=Confidence(data["confidence"]),
                hypothesis=bool(data["hypothesis"]),
                effort=Effort(data["effort"]) if data.get("effort") else None,
                impact=impact,
                change_risk=change_risk,
                status=RecommendationStatus(data.get("status", "open")),
            )
        except (KeyError, TypeError, AttributeError) as error:
            raise ValueError("invalid_recommendation") from error


@dataclass(frozen=True, slots=True)
class GenerationDiagnostic:
    code: str
    severity: str = "warning"  # error | warning | info
    detail: str = ""

    def to_json(self) -> dict[str, str]:
        return {
            "code": self.code,
            "severity": self.severity,
            "detail": _clip(self.detail, 200),
        }


@dataclass(frozen=True, slots=True)
class Suggestion:
    """Proposta di un adapter opzionale; ``evidence_keys`` deve citare evidenze già raccolte."""

    category: Category
    severity: Severity
    title: str
    description: str
    target: str
    affected_files: tuple[str, ...]
    proposed_solution: str
    verification_steps: tuple[str, ...]
    evidence_keys: tuple[str, ...] = ()


class SuggestionAdapter(Protocol):
    name: str

    def suggest(
        self, recommendations: Sequence[Recommendation]
    ) -> Iterable[Suggestion]: ...


type SymbolAt = Callable[[str, int], str | None]


@dataclass(slots=True)
class GenerationInput:
    snapshot_id: str
    quality: Any | None = None  # QualityReport (F017)
    impacts: Sequence[Any] = ()  # ImpactReport (F016)
    claims: Sequence[tuple[str, Any]] = ()  # (agente, Claim) da F020
    claims_complete: bool = True
    dependents: Mapping[str, int] | None = None  # file -> moduli che lo importano
    target_aliases: Mapping[str, str] = field(
        default_factory=dict
    )  # nome -> ID dei nodi


@dataclass(slots=True)
class GenerationResult:
    snapshot_id: str
    recommendations: tuple[Recommendation, ...]
    diagnostics: tuple[GenerationDiagnostic, ...]
    complete: bool
    inputs: dict[str, Any]
    deduplicated: int = 0
    skipped: int = 0

    def to_json(self) -> dict[str, Any]:
        counts: dict[str, int] = {}
        for rec in self.recommendations:
            counts[str(rec.category)] = counts.get(str(rec.category), 0) + 1
        return {
            "schema_version": SCHEMA_VERSION,
            "taxonomy_version": TAXONOMY_VERSION,
            "snapshot_id": self.snapshot_id,
            "complete": self.complete,
            "inputs": self.inputs,
            "counts": {
                "total": len(self.recommendations),
                "hypotheses": sum(r.hypothesis for r in self.recommendations),
                "by_category": dict(sorted(counts.items())),
                "deduplicated": self.deduplicated,
                "skipped": self.skipped,
            },
            "diagnostics": [d.to_json() for d in self.diagnostics],
            "recommendations": [r.to_json() for r in self.recommendations],
        }


# ── raccolta delle bozze ─────────────────────────────────────────────────────────────


@dataclass(slots=True)
class _Draft:
    rule_id: str
    source: str
    template: RuleTemplate
    target: str
    files: set[str] = field(default_factory=set)
    evidence: dict[str, EvidenceRef] = field(default_factory=dict)
    messages: list[str] = field(default_factory=list)
    hypothesis: bool = False
    impact: int | None = None
    change_risk: str | None = None
    factual: bool = False  # IMP001: almeno una fonte ha verificato l'assenza di test
    duplicates: int = 0


def _canonical(rule_id: str) -> str:
    from monthasdevmind.intelligence.quality import _canonical as quality_canonical

    return quality_canonical(rule_id)


def _cycle_target(text: str) -> str:
    modules = sorted(
        {m.strip().removeprefix("module:") for m in text.split("->") if m.strip()}
    )
    return "cycle:" + ",".join(modules)


class RecommendationGenerator:
    """Baseline deterministica a regole; ``adapter`` e ``symbol_at`` iniettati (fake nei test)."""

    def __init__(
        self,
        *,
        symbol_at: SymbolAt | None = None,
        adapter: SuggestionAdapter | None = None,
        rules: Mapping[str, RuleTemplate] = RULES,
    ) -> None:
        self.symbol_at = symbol_at
        self.adapter = adapter
        self.rules = rules

    # -- ingresso per tipo -----------------------------------------------------------

    def _template(self, rule: str, severity: str) -> RuleTemplate | None:
        if rule in self.rules:
            return self.rules[rule]
        if rule.startswith("ruff:"):
            return _ruff_template(rule.removeprefix("ruff:"), severity)
        return None

    def _quality(self, report: Any, drafts: dict, diags: list) -> int:
        skipped = 0
        for finding in report.findings:
            rule = _canonical(finding.rule_id)
            template = self._template(rule, finding.severity)
            if template is None:
                diags.append(
                    GenerationDiagnostic("unknown_rule", "info", finding.rule_id)
                )
                skipped += 1
                continue
            if rule == "MDM005":
                target = _cycle_target(finding.evidence.removeprefix("cycle="))
            else:
                symbol = (
                    self.symbol_at(finding.file, finding.line)
                    if self.symbol_at and finding.line
                    else None
                )
                target = f"{finding.file}::{symbol}" if symbol else finding.file
            ev = EvidenceRef(
                "finding",
                finding.tool,
                finding.rule_id,
                finding.file,
                finding.line,
                finding.evidence,
            )
            self._add(drafts, rule, finding.tool, template, target, ev, finding.message)
        return skipped

    def _impact(self, report: Any, drafts: dict) -> None:
        target = ",".join(report.targets)
        if not report.confirmed_impacts:
            return
        # qualunque sezione indisponibile (ricerca dei test, chiamate JS/TS non estratte) o grafo
        # troncato: «nessun test» non è accertato
        tests_unknown = bool(report.unavailable) or report.truncated
        if report.related_tests:
            return
        rule = "IMP001"
        evidence = [
            EvidenceRef(
                "impact",
                "impact",
                i.relation,
                i.file,
                i.line,
                " -> ".join(i.path[-3:]),
            )
            for i in report.confirmed_impacts[:20]
        ]
        for ev in evidence:
            self._add(
                drafts,
                rule,
                "impact",
                self.rules[rule],
                target,
                ev,
                f"{len(report.confirmed_impacts)} dipendenti confermati",
            )
        draft = drafts[(rule, target)]
        draft.impact = len(report.confirmed_impacts)
        if not tests_unknown:
            draft.factual = True
            draft.change_risk = "high"

    def _claims(
        self,
        claims: Sequence[tuple[str, Any]],
        drafts: dict,
        aliases: Mapping[str, str],
    ) -> None:
        for agent, claim in claims:
            subject, verdict = claim.subject, claim.verdict
            if subject.startswith("risk:") and verdict in _SECURITY:
                for e in claim.evidence:
                    symbol = (
                        self.symbol_at(e.ref, e.line)
                        if self.symbol_at and e.line
                        else None
                    )
                    target = f"{e.ref}::{symbol}" if symbol else e.ref
                    template = RuleTemplate(
                        Category.SECURITY,
                        Severity.HIGH,
                        Effort.SMALL,
                        _SECURITY[verdict],
                        "Rimuovere la chiamata rischiosa o limitarne l'input a dati fidati e validati.",
                        (
                            (
                                "monthasdevmind agents run --enable --agent security "
                                f"--repository .: nessun {verdict} su {{target}}"
                            ),
                            _TESTS,
                        ),
                    )
                    ev = EvidenceRef("claim", agent, verdict, e.ref, e.line, e.detail)
                    self._add(
                        drafts, f"SEC:{verdict}", agent, template, target, ev, verdict
                    )
            elif subject == "module_cycles" and verdict == "present":
                for e in claim.evidence:
                    target = _cycle_target(e.ref)
                    ev = EvidenceRef("claim", agent, "module_cycles", None, None, e.ref)
                    self._add(
                        drafts, "MDM005", agent, self.rules["MDM005"], target, ev, ""
                    )
            elif subject.startswith("tests_for:") and verdict in (
                "not_covered",
                "unknown",
            ):
                raw = subject.removeprefix("tests_for:")
                target = aliases.get(raw, raw)  # stesso bersaglio dell'impatto F016
                for e in claim.evidence:
                    file = (
                        e.ref if e.kind == "file" else None
                    )  # «tool:impact» non è un file
                    ev = EvidenceRef(
                        "claim", agent, subject, file, e.line, e.detail or e.ref
                    )
                    self._add(
                        drafts, "IMP001", agent, self.rules["IMP001"], target, ev, ""
                    )
                if verdict == "not_covered" and ("IMP001", target) in drafts:
                    drafts[("IMP001", target)].factual = True

    def _add(
        self,
        drafts: dict,
        rule: str,
        source: str,
        template: RuleTemplate,
        target: str,
        ev: EvidenceRef,
        message: str,
    ) -> bool:
        key = (rule, target)
        draft = drafts.get(key)
        if draft is None:
            draft = drafts[key] = _Draft(
                rule, source, template, target, hypothesis=template.hypothesis
            )
        if ev.file:
            draft.files.add(ev.file)
        if message and message not in draft.messages:
            draft.messages.append(message)
        if ev.key in draft.evidence:
            draft.duplicates += 1
            return False
        draft.evidence[ev.key] = ev
        return True

    # -- composizione ----------------------------------------------------------------

    def _build(
        self, snapshot_id: str, draft: _Draft, dependents: Mapping[str, int] | None
    ) -> Recommendation:
        t = draft.template
        # IMP001 noto e IMP001 non verificabile sono lo stesso problema: stessa impronta
        fingerprint = _digest(
            TAXONOMY_VERSION, str(t.category), draft.rule_id, draft.target
        )
        files = tuple(sorted(draft.files))
        evidence = tuple(sorted(draft.evidence.values(), key=EvidenceRef.sort_key))
        hypothesis = draft.hypothesis or not evidence
        if draft.rule_id == "IMP001":
            hypothesis = hypothesis or not draft.factual
            t = self.rules["IMP001?"] if hypothesis else t
        impact = draft.impact
        if impact is None and dependents is not None:
            measured = [dependents[f] for f in files if f in dependents]
            impact = max(measured) if measured else None
        original = sorted({e.ref for e in evidence if e.kind == "finding"})
        fmt = {
            "target": draft.target,
            "file": files[0] if files else draft.target,
            "rule": draft.rule_id,
            "rules": "/".join(original) or draft.rule_id,
        }
        occurrences = len(evidence)
        detail = "; ".join(draft.messages[:3])
        description = (
            f"{occurrences} evidenz{'a' if occurrences == 1 else 'e'} da {draft.source}"
            f" (regola {draft.rule_id})" + (f": {detail}" if detail else "")
        )
        if hypothesis:
            description = (
                "Ipotesi da verificare, non un fatto accertato. " + description
            )
        return Recommendation(
            id="rec-" + _digest(snapshot_id, fingerprint)[:16],
            fingerprint=fingerprint,
            snapshot_id=snapshot_id,
            rule_id=draft.rule_id,
            source=draft.source,
            category=t.category,
            severity=t.severity,
            title=_clip(t.title.format(**fmt), 200),
            description=_clip(description),
            target=draft.target,
            affected_files=files,
            evidence=evidence,
            proposed_solution=_clip(t.solution.format(**fmt)),
            verification_steps=tuple(
                _clip(s.format(**fmt), 300) for s in t.verification
            ),
            confidence=Confidence.LOW
            if hypothesis
            else (
                Confidence.HIGH
                if occurrences and draft.source != "impact"
                else Confidence.MEDIUM
            ),
            hypothesis=hypothesis,
            effort=t.effort,
            impact=impact,
            change_risk=draft.change_risk,
        )

    def _adapter(
        self, snapshot_id: str, base: list[Recommendation], diags: list
    ) -> tuple[list[Recommendation], bool]:
        if self.adapter is None:
            return [], True
        try:
            suggestions = list(self.adapter.suggest(tuple(base)))
        except Exception as error:  # noqa: BLE001 - adapter opzionale: la baseline continua
            diags.append(
                GenerationDiagnostic("adapter_failed", "warning", type(error).__name__)
            )
            return [], False
        known = {e.key: e for r in base for e in r.evidence}
        out = []
        for s in suggestions:
            if not s.verification_steps:
                diags.append(
                    GenerationDiagnostic("no_verification_steps", "info", s.title)
                )
                continue
            evidence = tuple(
                sorted(
                    (known[k] for k in set(s.evidence_keys) if k in known),
                    key=EvidenceRef.sort_key,
                )
            )
            rule = f"ADAPTER:{self.adapter.name}"
            fingerprint = _digest(TAXONOMY_VERSION, str(s.category), rule, s.target)
            out.append(
                Recommendation(
                    id="rec-" + _digest(snapshot_id, fingerprint)[:16],
                    fingerprint=fingerprint,
                    snapshot_id=snapshot_id,
                    rule_id=rule,
                    source=self.adapter.name,
                    category=s.category,
                    severity=s.severity,
                    title=_clip(s.title, 200),
                    description=_clip(
                        ("" if evidence else "Ipotesi da verificare. ") + s.description
                    ),
                    target=s.target,
                    affected_files=tuple(sorted(set(s.affected_files))),
                    evidence=evidence,
                    proposed_solution=_clip(s.proposed_solution),
                    verification_steps=tuple(
                        _clip(v, 300) for v in s.verification_steps
                    ),
                    confidence=Confidence.MEDIUM if evidence else Confidence.LOW,
                    hypothesis=not evidence,
                    effort=None,
                    impact=None,
                    change_risk=None,
                )
            )
        return out, True

    def generate(self, data: GenerationInput) -> GenerationResult:
        drafts: dict[tuple[str, str], _Draft] = {}
        diags: list[GenerationDiagnostic] = []
        complete = True
        inputs: dict[str, Any] = {"quality": None, "impacts": [], "claims": 0}
        skipped = 0
        if data.quality is not None:
            skipped += self._quality(data.quality, drafts, diags)
            complete &= skipped == 0  # finding scartati: l'analisi non copre tutto
            complete &= bool(data.quality.complete)
            inputs["quality"] = {
                "findings": len(data.quality.findings),
                "complete": bool(data.quality.complete),
            }
            if not data.quality.complete:
                diags.append(GenerationDiagnostic("quality_incomplete", "warning"))
        for report in data.impacts:
            self._impact(report, drafts)
            partial = bool(report.truncated or report.unavailable)
            complete &= not partial
            inputs["impacts"].append(
                {"targets": list(report.targets), "complete": not partial}
            )
            if partial:
                diags.append(
                    GenerationDiagnostic(
                        "impact_incomplete", "warning", ",".join(report.targets)
                    )
                )
        if data.claims:
            self._claims(data.claims, drafts, data.target_aliases)
            inputs["claims"] = len(data.claims)
        if not data.claims_complete:
            complete = False
            diags.append(GenerationDiagnostic("agents_incomplete", "warning"))
        evidence_total = sum(len(d.evidence) for d in drafts.values())
        base = [
            self._build(data.snapshot_id, d, data.dependents) for d in drafts.values()
        ]
        extra, adapter_ok = self._adapter(data.snapshot_id, base, diags)
        complete &= adapter_ok
        merged: dict[str, Recommendation] = {}
        deduplicated = sum(d.duplicates for d in drafts.values())
        for rec in [*base, *extra]:
            if rec.fingerprint in merged:
                deduplicated += 1
                continue
            merged[rec.fingerprint] = rec
        ordered = sorted(
            merged.values(),
            key=lambda r: (
                SEVERITY_ORDER[r.severity],
                str(r.category),
                r.affected_files[:1],
                r.id,
            ),
        )
        inputs["evidence"] = evidence_total
        return GenerationResult(
            data.snapshot_id,
            tuple(ordered),
            tuple(sorted(diags, key=lambda d: (d.code, d.detail))),
            complete,
            inputs,
            deduplicated,
            skipped,
        )


# ── ponti verso gli ingressi reali ───────────────────────────────────────────────────


def dependents_from_graph(graph: Any) -> dict[str, int]:
    """File del grafo -> moduli interni distinti che lo importano (0 = misurato, nessuno)."""
    importers: dict[str, set[str]] = {
        n.file: set() for n in graph.nodes() if n.kind.value == "file" and n.file
    }
    for edge in graph.edges():
        if edge.kind != "imports" or edge.confidence != "confirmed":
            continue
        target = graph.node(edge.target)
        source = graph.node(edge.source)
        if target is None or source is None or not target.file:
            continue
        if source.file and source.file != target.file:
            importers.setdefault(target.file, set()).add(source.file)
    return {f: len(s) for f, s in sorted(importers.items())}


def claims_from_orchestration(result: Any) -> tuple[list[tuple[str, Any]], bool]:
    """Affermazioni degli step riusciti di F020 e se l'orchestrazione era completa."""
    claims: list[tuple[str, Any]] = []
    for outcome in result.steps:
        if outcome.result is None:
            continue
        agent = outcome.result.agent_id or outcome.step_id
        claims.extend((agent, claim) for claim in outcome.result.claims)
    return claims, bool(result.complete)
