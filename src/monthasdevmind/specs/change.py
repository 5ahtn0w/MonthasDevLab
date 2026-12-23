"""F051 — analisi delle modifiche alle specifiche.

Confronta due versioni dei requisiti (F045) e dice, per ogni requisito, che cosa gli è
successo, quanto è grave e che cosa tocca lungo la matrice di tracciabilità (F049).
Non scrive nulla: collegamenti da invalidare e verifiche da ripetere sono proposte.

Abbinamento, in tre passi e sempre nello stesso ordine:

1. stesso ``requirement_id`` (per costruzione: stesso documento, stessa sezione, stesso
   testo normalizzato) oppure stesso identificativo dichiarato, unico nelle due versioni;
2. stesso testo normalizzato in un'altra sezione o in un altro documento: ``moved``;
3. somiglianza fra le parole almeno pari alla soglia, col miglior candidato unico e
   reciproco. Se due candidati distano meno del margine, il requisito è
   ``ambiguous_match``: decide una persona.

Gravità di una modifica, dalla regola più forte:

- numeri o soglie diversi, modalità diversa (deve, non deve, dovrebbe, può): ``breaking``;
- cambiano solo parole di condizione o di attore: ``behavioral``;
- cambiano solo maiuscole, punteggiatura e parole vuote: ``editorial``;
- il testo di prima è intatto e l'aggiunta è introdotta da una formula di esempio o di
  chiarimento: ``clarification``;
- ogni altro caso è incerto: vale la gravità più alta, con ``low_confidence``.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher
from enum import StrEnum
from typing import Any

from monthasdevmind.observability import log_event
from monthasdevmind.specs._text import safe_text
from monthasdevmind.specs.models import SpecificationError
from monthasdevmind.specs.requirements import (
    Requirement,
    RequirementKind,
    RequirementSet,
    normalize_statement,
)
from monthasdevmind.traceability.service import TraceabilityMatrix

__all__ = [
    "CHANGE_TYPES",
    "ChangeAnalysisError",
    "ChangeImpactReport",
    "ChangeOptions",
    "ChangeSeverity",
    "ImpactedItem",
    "RequirementChange",
    "SpecDiff",
    "SpecificationChangeAnalyzer",
]

SCHEMA_VERSION = 1

#: in ordine di uscita: prima ciò che chiede una decisione
CHANGE_TYPES = (
    "ambiguous_match",
    "removed",
    "modified",
    "added",
    "moved",
    "unchanged",
)

_WORD = re.compile(r"[^\W_]+(?:[.,]\d+)*", re.UNICODE)
_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")

#: modalità riconosciute, dalla formula più lunga: (formula, classe)
_MODALITY: tuple[tuple[str, str], ...] = (
    ("non deve", "prohibition"),
    ("non devono", "prohibition"),
    ("non dovrà", "prohibition"),
    ("non dovranno", "prohibition"),
    ("non può", "prohibition"),
    ("non possono", "prohibition"),
    ("è vietato", "prohibition"),
    ("è vietata", "prohibition"),
    ("must not", "prohibition"),
    ("shall not", "prohibition"),
    ("may not", "prohibition"),
    ("cannot", "prohibition"),
    ("non dovrebbe", "discouraged"),
    ("non dovrebbero", "discouraged"),
    ("should not", "discouraged"),
    ("dovrebbe", "recommendation"),
    ("dovrebbero", "recommendation"),
    ("should", "recommendation"),
    ("deve", "obligation"),
    ("devono", "obligation"),
    ("dovrà", "obligation"),
    ("dovranno", "obligation"),
    ("must", "obligation"),
    ("shall", "obligation"),
    ("può", "permission"),
    ("possono", "permission"),
    ("may", "permission"),
    ("can", "permission"),
)

#: parole che non portano significato da sole
_FUNCTION_WORDS = frozenset(
    [
        "il",
        "lo",
        "la",
        "i",
        "gli",
        "le",
        "un",
        "uno",
        "una",
        "di",
        "a",
        "da",
        "in",
        "con",
        "su",
        "per",
        "tra",
        "fra",
        "e",
        "ed",
        "o",
        "od",
        "che",
        "del",
        "dello",
        "della",
        "dei",
        "degli",
        "delle",
        "al",
        "allo",
        "alla",
        "ai",
        "agli",
        "alle",
        "dal",
        "dallo",
        "dalla",
        "dai",
        "dagli",
        "dalle",
        "nel",
        "nello",
        "nella",
        "nei",
        "negli",
        "nelle",
        "sul",
        "sullo",
        "sulla",
        "sui",
        "sugli",
        "sulle",
        "è",
        "sono",
        "sia",
        "siano",
        "viene",
        "vengono",
        "essere",
        "come",
        "anche",
        "si",
        "ne",
        "ci",
        "the",
        "an",
        "of",
        "to",
        "on",
        "at",
        "by",
        "for",
        "with",
        "and",
        "or",
        "that",
        "is",
        "are",
        "be",
        "been",
        "as",
        "it",
        "its",
        "this",
        "these",
        "those",
        "from",
    ]
)
#: parole di condizione e di attore: cambiano il comportamento, non il vincolo
_CONDITION_WORDS = frozenset(
    [
        "se",
        "quando",
        "qualora",
        "finché",
        "salvo",
        "eccetto",
        "solo",
        "soltanto",
        "prima",
        "dopo",
        "durante",
        "mentre",
        "sempre",
        "mai",
        "ogni",
        "if",
        "when",
        "unless",
        "until",
        "except",
        "only",
        "before",
        "after",
        "during",
        "while",
        "always",
        "never",
        "each",
        "every",
    ]
)
_ACTOR_WORDS = frozenset(
    [
        "utente",
        "utenti",
        "amministratore",
        "amministratori",
        "operatore",
        "operatori",
        "cliente",
        "clienti",
        "sistema",
        "servizio",
        "ospite",
        "visitatore",
        "user",
        "users",
        "admin",
        "administrator",
        "operator",
        "customer",
        "client",
        "system",
        "service",
        "guest",
        "visitor",
    ]
)
#: formule che introducono un esempio o un chiarimento
#: parole che rovesciano o restringono ciò che il requisito chiede
_NEGATION = frozenset(
    [
        "non",
        "mai",
        "senza",
        "né",
        "nessun",
        "nessuno",
        "nessuna",
        "not",
        "never",
        "no",
        "without",
        "nor",
        "none",
    ]
)
#: in una coda di «chiarimento» annunciano un vincolo nuovo, non un esempio
_RESTRICTION = frozenset(
    [
        "tranne",
        "eccetto",
        "salvo",
        "purché",
        "ma",
        "però",
        "inoltre",
        "anche",
        "except",
        "unless",
        "but",
        "also",
        "only",
        "solo",
        "soltanto",
        "esclusi",
        "escluse",
        "escluso",
        "esclusa",
        "sospesa",
        "sospeso",
        "sospesi",
        "sospese",
        "limitatamente",
        "excluding",
        "suspended",
        "limited",
    ]
)
#: segni che portano significato: confronti, percentuali, valute, il meno davanti a un numero
_SYMBOL = re.compile(r"[<>=≤≥≠±+*/%‰°€$£#@&|^~]|(?<![\w])-(?=\d)")

_EXAMPLE = re.compile(
    r"\(?\s*(?:\bad esempio\b|\bper esempio\b|\bes\.|\be\.g\.|\bfor example\b)",
    re.IGNORECASE,
)
_CLARIFICATION = re.compile(
    r"(?:\bad esempio\b|\bper esempio\b|\bes\.|\bcioè\b|\bovvero\b|\bossia\b|\bnota\b|"
    r"\be\.g\.|\bi\.e\.|\bfor example\b|\bnamely\b|\bnote\b|\()",
    re.IGNORECASE,
)


class ChangeAnalysisError(SpecificationError):
    """Ingresso non confrontabile (versione dello schema, opzioni)."""


class ChangeSeverity(StrEnum):
    EDITORIAL = "editorial"
    CLARIFICATION = "clarification"
    BEHAVIORAL = "behavioral"
    BREAKING = "breaking"


_SEVERITY_ORDER = {
    ChangeSeverity.BREAKING: 0,
    ChangeSeverity.BEHAVIORAL: 1,
    ChangeSeverity.CLARIFICATION: 2,
    ChangeSeverity.EDITORIAL: 3,
    None: 4,
}


@dataclass(frozen=True, slots=True)
class ChangeOptions:
    similarity_threshold: float = 0.8
    ambiguity_margin: float = 0.05

    def __post_init__(self) -> None:
        if not 0 < self.similarity_threshold <= 1 or not 0 <= self.ambiguity_margin < 1:
            raise ChangeAnalysisError("invalid_change_options")


@dataclass(frozen=True, slots=True)
class RequirementChange:
    change_type: str
    before_id: str | None
    after_id: str | None
    severity: ChangeSeverity | None
    low_confidence: bool
    #: per ``ambiguous_match``: gli identificativi fra cui una persona deve scegliere
    candidates: tuple[str, ...] = ()
    #: regole che hanno deciso tipo e gravità
    reasons: tuple[str, ...] = ()
    explicit_id: str | None = None
    #: citazione breve, senza segreti, della versione più recente disponibile
    excerpt: str = ""

    def to_json(self) -> dict[str, Any]:
        return {
            "change_type": self.change_type,
            "before_id": self.before_id,
            "after_id": self.after_id,
            "severity": None if self.severity is None else self.severity.value,
            "low_confidence": self.low_confidence,
            "candidates": list(self.candidates),
            "reasons": list(self.reasons),
            "explicit_id": self.explicit_id,
            "excerpt": self.excerpt,
        }


@dataclass(frozen=True, slots=True)
class SpecDiff:
    """Solo il confronto fra le due versioni, senza l'impatto."""

    changes: tuple[RequirementChange, ...]
    complete: bool

    @property
    def counts(self) -> dict[str, int]:
        return {
            kind: sum(item.change_type == kind for item in self.changes)
            for kind in CHANGE_TYPES
        }


@dataclass(frozen=True, slots=True)
class ImpactedItem:
    target_kind: str  # "feature" | "component" | "symbol" | "test"
    target_ref: str
    confidence: str  # "confirmed" | "possible"
    via_requirement_ids: tuple[str, ...]

    def to_json(self) -> dict[str, Any]:
        return {
            "target_kind": self.target_kind,
            "target_ref": self.target_ref,
            "confidence": self.confidence,
            "via_requirement_ids": list(self.via_requirement_ids),
        }


@dataclass(frozen=True, slots=True)
class ChangeImpactReport:
    changes: tuple[RequirementChange, ...]
    impacted: tuple[ImpactedItem, ...]
    proposed_stale_link_ids: tuple[str, ...]
    #: test e criteri di accettazione da rieseguire
    acceptance_to_rerun: tuple[str, ...]
    unplanned_additions: tuple[str, ...]
    complete: bool
    #: "computed" | "unknown": senza matrice l'impatto non è «nessuno», è ignoto
    impact_status: str = "computed"
    #: "computed" | "not_requested" | "unknown" (analisi del codice non disponibile)
    code_impact_status: str = "not_requested"
    #: perché ogni voce di ``acceptance_to_rerun`` va ripetuta
    rerun_reasons: tuple[tuple[str, str], ...] = ()
    counts: tuple[tuple[str, int], ...] = ()
    warnings: tuple[str, ...] = ()
    schema_version: int = SCHEMA_VERSION

    @property
    def needs_decision(self) -> tuple[RequirementChange, ...]:
        return tuple(
            item
            for item in self.changes
            if item.change_type == "ambiguous_match" or item.low_confidence
        )

    def to_json(self) -> dict[str, Any]:
        return {
            "changes": [item.to_json() for item in self.changes],
            "impacted": [item.to_json() for item in self.impacted],
            "proposed_stale_link_ids": list(self.proposed_stale_link_ids),
            "acceptance_to_rerun": list(self.acceptance_to_rerun),
            "rerun_reasons": {ref: reason for ref, reason in self.rerun_reasons},
            "unplanned_additions": list(self.unplanned_additions),
            "complete": self.complete,
            "impact_status": self.impact_status,
            "code_impact_status": self.code_impact_status,
            "counts": dict(self.counts),
            "warnings": list(self.warnings),
            "schema_version": self.schema_version,
        }


def _tokens(text: str) -> tuple[str, ...]:
    return tuple(_WORD.findall(normalize_statement(text).casefold()))


_MIN_EXTENDED_TOKENS = 5


def _extends(left: Sequence[str], right: Sequence[str]) -> bool:
    """Uno dei due testi è l'altro più una coda lunga al massimo quanto lui."""
    short, long = sorted((left, right), key=len)
    return _MIN_EXTENDED_TOKENS <= len(short) < len(long) <= 2 * len(short) and list(
        long[: len(short)]
    ) == list(short)


def _symbols(text: str) -> list[str]:
    return _SYMBOL.findall(normalize_statement(text))


def _cased(text: str) -> list[str]:
    """Le parole con le loro maiuscole, tranne l'iniziale del testo."""
    words = _WORD.findall(normalize_statement(text))
    return [word.casefold() if index == 0 else word for index, word in enumerate(words)]


def _negations(tokens: Sequence[str]) -> list[str]:
    return sorted(word for word in tokens if word in _NEGATION)


def _similarity(left: tuple[str, ...], right: tuple[str, ...]) -> float:
    if not left or not right:
        return 0.0
    return SequenceMatcher(None, left, right, autojunk=False).ratio()


def _modality(text: str) -> str:
    lowered = " " + " ".join(_tokens(text)) + " "
    for formula, name in _MODALITY:
        if f" {formula} " in lowered:
            return name
    return "none"


def _section(requirement: Requirement) -> tuple[str, tuple[str, ...]]:
    ref = requirement.refs[0]
    return ref.document_id, ref.section_path


def classify(
    before: Requirement, after: Requirement
) -> tuple[ChangeSeverity, bool, tuple[str, ...]]:
    """Gravità di una modifica, se è incerta, e le regole che l'hanno decisa."""
    old, new = _tokens(before.text), _tokens(after.text)
    reasons: list[str] = []
    if sorted(_NUMBER.findall(" ".join(old))) != sorted(_NUMBER.findall(" ".join(new))):
        reasons.append("numbers_changed")
    if _modality(before.text) != _modality(after.text):
        reasons.append("modality_changed")
    if _negations(old) != _negations(new):
        reasons.append("negation_changed")
    if reasons:
        return ChangeSeverity.BREAKING, False, tuple(reasons)
    if _symbols(before.text) != _symbols(after.text):
        # un confronto rovesciato, un segno, un'unità: può cambiare tutto
        return ChangeSeverity.BREAKING, True, ("symbols_changed",)

    removed = {word for word in old if word not in _FUNCTION_WORDS} - set(new)
    added = {word for word in new if word not in _FUNCTION_WORDS} - set(old)
    if not removed and not added:
        if before.kind != after.kind:
            return ChangeSeverity.BEHAVIORAL, False, ("kind_changed",)
        if before.priority != after.priority:
            return ChangeSeverity.BEHAVIORAL, False, ("priority_changed",)
        # «editoriale» è solo ciò che lascia le parole uguali e nello stesso ordine: una
        # preposizione, una congiunzione o l'ordine possono cambiare chi fa cosa e quando
        if old != new:
            content = [
                [word for word in words if word not in _FUNCTION_WORDS]
                for words in (old, new)
            ]
            reason = (
                "function_words_changed"
                if content[0] == content[1]
                else "word_order_changed"
            )
            return ChangeSeverity.BEHAVIORAL, True, (reason,)
        if _cased(before.text) != _cased(after.text):
            return ChangeSeverity.BEHAVIORAL, True, ("case_changed",)
        return ChangeSeverity.EDITORIAL, False, ("wording_only",)
    changed = removed | added
    if changed <= _CONDITION_WORDS | _ACTOR_WORDS:
        return ChangeSeverity.BEHAVIORAL, False, ("condition_or_actor_changed",)
    if not removed:
        base = normalize_statement(before.text).casefold().rstrip(" .;:")
        full = normalize_statement(after.text).casefold()
        tail = full[len(base) :].lstrip(" ,;:.")
        if full.startswith(base) and _CLARIFICATION.match(tail):
            words = set(_tokens(tail))
            binding = (
                words & (_CONDITION_WORDS | _RESTRICTION | _NEGATION)
                or _modality(tail) != "none"
            )
            if not binding:
                # un esempio annunciato come tale è un chiarimento; una parentesi o una
                # nota possono contenere qualunque cosa, quindi restano da guardare
                sure = bool(_EXAMPLE.match(tail))
                return (
                    ChangeSeverity.CLARIFICATION,
                    not sure,
                    ("example_or_note_added",),
                )
            # dietro «cioè», «nota» o una parentesi c'è una condizione o un'eccezione
            return ChangeSeverity.BEHAVIORAL, True, ("constraint_in_clarification",)
        # testo aggiunto senza una formula di chiarimento: può essere una condizione nuova
        return ChangeSeverity.BEHAVIORAL, True, ("content_added",)
    if not added:
        return ChangeSeverity.BREAKING, True, ("content_removed",)
    return ChangeSeverity.BREAKING, True, ("content_replaced",)


class SpecificationChangeAnalyzer:
    """``impact`` è un adattatore facoltativo verso l'analisi d'impatto sul codice: riceve
    i riferimenti dei simboli toccati e restituisce quelli che ne dipendono."""

    def __init__(
        self,
        options: ChangeOptions | None = None,
        *,
        impact: Callable[[tuple[str, ...]], Iterable[str]] | None = None,
        logger: logging.Logger | None = None,
    ) -> None:
        self._options = options or ChangeOptions()
        self._impact = impact
        self._logger = logger or logging.getLogger(__name__)

    # ── confronto ───────────────────────────────────────────────────────────────────

    def diff(self, before: RequirementSet, after: RequirementSet) -> SpecDiff:
        for item in (before, after):
            if item.schema_version != SCHEMA_VERSION:
                raise ChangeAnalysisError("schema_mismatch")
        old = {item.requirement_id: item for item in before.requirements}
        new = {item.requirement_id: item for item in after.requirements}
        changes: list[RequirementChange] = []
        left, right = set(old), set(new)

        def pair(kind: str, b: str, a: str, reasons: tuple[str, ...]) -> None:
            severity: ChangeSeverity | None = None
            low = False
            if kind == "modified":
                found = reasons
                severity, low, reasons = classify(old[b], new[a])
                del found
            elif kind == "moved":
                severity = ChangeSeverity.EDITORIAL
                if old[b].kind != new[a].kind:
                    # stesso testo, ma ora è (ad esempio) un'assunzione e non un requisito
                    severity, low = ChangeSeverity.BEHAVIORAL, True
                    reasons = (*reasons, "kind_changed")
            renamed = old[b].explicit_id != new[a].explicit_id and None not in (
                old[b].explicit_id,
                new[a].explicit_id,
            )
            if renamed and kind in ("modified", "moved"):
                # chi nomina quell'identificativo (un criterio, un'annotazione) ora parla
                # di un altro requisito
                reasons = (*reasons, "explicit_id_changed")
                if (
                    _SEVERITY_ORDER[severity]
                    > _SEVERITY_ORDER[ChangeSeverity.BEHAVIORAL]
                ):
                    severity, low = ChangeSeverity.BEHAVIORAL, False
            changes.append(
                RequirementChange(
                    kind,
                    b,
                    a,
                    severity,
                    low,
                    reasons=reasons,
                    explicit_id=new[a].explicit_id or old[b].explicit_id,
                    excerpt=safe_text(new[a].text, 120),
                )
            )
            left.discard(b)
            right.discard(a)

        # 1a. stesso identificativo calcolato
        for rid in sorted(left & right):
            same = (old[rid].kind, old[rid].priority, old[rid].explicit_id) == (
                new[rid].kind,
                new[rid].priority,
                new[rid].explicit_id,
            )
            if same:
                pair("unchanged", rid, rid, ("same_id",))
            else:
                pair("modified", rid, rid, ())
        # 1b. stesso identificativo dichiarato, unico da entrambe le parti
        for explicit, b, a in _by_explicit(old, new, left, right):
            del explicit
            same_text = normalize_statement(old[b].text) == normalize_statement(
                new[a].text
            )
            pair("moved" if same_text else "modified", b, a, ("same_explicit_id",))
        # 2. stesso testo altrove
        by_text: dict[str, list[str]] = {}
        for rid in sorted(right):
            by_text.setdefault(normalize_statement(new[rid].text), []).append(rid)
        for b in sorted(left):
            found = by_text.get(normalize_statement(old[b].text), [])
            free = [a for a in found if a in right]
            if len(free) == 1:
                pair("moved", b, free[0], ("same_text_elsewhere",))
        # 3. somiglianza
        changes.extend(self._by_similarity(old, new, left, right))
        for b in sorted(left):
            changes.append(
                RequirementChange(
                    "removed",
                    b,
                    None,
                    ChangeSeverity.BREAKING,
                    False,
                    reasons=("requirement_removed",),
                    explicit_id=old[b].explicit_id,
                    excerpt=safe_text(old[b].text, 120),
                )
            )
        for a in sorted(right):
            changes.append(
                RequirementChange(
                    "added",
                    None,
                    a,
                    None,
                    False,
                    reasons=("requirement_added",),
                    explicit_id=new[a].explicit_id,
                    excerpt=safe_text(new[a].text, 120),
                )
            )
        changes.sort(
            key=lambda item: (
                CHANGE_TYPES.index(item.change_type),
                _SEVERITY_ORDER[item.severity],
                item.before_id or "",
                item.after_id or "",
            )
        )
        return SpecDiff(tuple(changes), before.complete and after.complete)

    def _by_similarity(
        self,
        old: Mapping[str, Requirement],
        new: Mapping[str, Requirement],
        left: set[str],
        right: set[str],
    ) -> list[RequirementChange]:
        threshold = self._options.similarity_threshold
        margin = self._options.ambiguity_margin
        old_tokens = {rid: _tokens(old[rid].text) for rid in left}
        new_tokens = {rid: _tokens(new[rid].text) for rid in right}
        forward: dict[str, list[tuple[float, str]]] = {}
        backward: dict[str, list[tuple[float, str]]] = {}
        for b in sorted(left):
            for a in sorted(right):
                short, long = sorted((len(old_tokens[b]), len(new_tokens[a])))
                if not short:
                    continue
                if _extends(old_tokens[b], new_tokens[a]):
                    # un testo che continua l'altro è lo stesso requisito anche quando
                    # l'aggiunta, su una frase corta, lo porta sotto la soglia
                    score = max(threshold, 2 * short / (short + long))
                elif 2 * short / (short + long) < threshold:
                    # due testi di lunghezza troppo diversa non possono superarla
                    continue
                else:
                    score = _similarity(old_tokens[b], new_tokens[a])
                if score >= threshold:
                    forward.setdefault(b, []).append((score, a))
                    backward.setdefault(a, []).append((score, b))

        def near_best(found: list[tuple[float, str]]) -> tuple[str, ...]:
            best = max(score for score, _ in found)
            return tuple(sorted(rid for score, rid in found if best - score < margin))

        result: list[RequirementChange] = []
        for b in sorted(forward):
            mine = near_best(forward[b])
            if len(mine) == 1 and near_best(backward[mine[0]]) == (b,):
                a = mine[0]
                severity, low, reasons = classify(old[b], new[a])
                result.append(
                    RequirementChange(
                        "modified",
                        b,
                        a,
                        severity,
                        low,
                        reasons=("similar_text", *reasons),
                        explicit_id=new[a].explicit_id or old[b].explicit_id,
                        excerpt=safe_text(new[a].text, 120),
                    )
                )
                left.discard(b)
                right.discard(a)
        for b in sorted(forward):
            if b in left:
                result.append(
                    RequirementChange(
                        "ambiguous_match",
                        b,
                        None,
                        None,
                        True,
                        candidates=tuple(sorted(a for _, a in forward[b])),
                        reasons=("several_candidates",),
                        explicit_id=old[b].explicit_id,
                        excerpt=safe_text(old[b].text, 120),
                    )
                )
                left.discard(b)
        for a in sorted(backward):
            if a in right:
                result.append(
                    RequirementChange(
                        "ambiguous_match",
                        None,
                        a,
                        None,
                        True,
                        candidates=tuple(sorted(b for _, b in backward[a])),
                        reasons=("several_candidates",),
                        explicit_id=new[a].explicit_id,
                        excerpt=safe_text(new[a].text, 120),
                    )
                )
                right.discard(a)
        return result

    # ── impatto ─────────────────────────────────────────────────────────────────────

    def analyze(
        self,
        before: RequirementSet,
        after: RequirementSet,
        matrix: TraceabilityMatrix | None,
        *,
        planned_after: Iterable[str] | None = None,
        sources_complete: bool = True,
    ) -> ChangeImpactReport:
        """``matrix`` è quella corrente, costruita sulla versione di prima: i collegamenti
        portano gli identificativi di prima. ``planned_after`` sono i requisiti della
        versione nuova che un piano ha già assegnato a una funzionalità."""
        diff = self.diff(before, after)
        warnings: list[str] = []
        if not before.complete or not after.complete:
            warnings.append("requirements_incomplete")
        planned = set(planned_after or ())
        rows = (
            {} if matrix is None else {row.requirement_id: row for row in matrix.rows}
        )
        planned |= {rid for rid, row in rows.items() if row.feature_key}
        if planned_after is None:
            warnings.append("after_plan_missing")
        unplanned = tuple(
            sorted(
                item.after_id
                for item in diff.changes
                if item.change_type == "added" and item.after_id not in planned
            )
        )
        counts = tuple(diff.counts.items())
        if matrix is None:
            warnings.append("matrix_missing")
            self._log(diff, 0, False)
            return ChangeImpactReport(
                diff.changes,
                (),
                (),
                (),
                unplanned,
                False,
                impact_status="unknown",
                code_impact_status="unknown",
                counts=counts,
                warnings=tuple(warnings),
            )
        if not matrix.complete:
            warnings.append("matrix_incomplete")
        if not sources_complete:
            # una parte dei sorgenti non è stata letta: i simboli toccati possono mancare
            warnings.append("sources_incomplete")

        touched = sorted(
            {
                item.before_id
                for item in diff.changes
                if item.before_id is not None
                and (
                    item.change_type in ("modified", "removed", "ambiguous_match")
                    # spostato con un identificativo nuovo: le annotazioni nel codice
                    # portano ancora quello di prima
                    or (item.change_type == "moved" and item.before_id != item.after_id)
                    or (item.change_type == "moved" and "kind_changed" in item.reasons)
                )
            }
        )
        items: dict[tuple[str, str], tuple[str, set[str]]] = {}

        def add(kind: str, ref: str, confidence: str, via: str) -> None:
            known = items.get((kind, ref))
            if known is None:
                items[(kind, ref)] = (confidence, {via})
                return
            best = "confirmed" if "confirmed" in (known[0], confidence) else "possible"
            known[1].add(via)
            items[(kind, ref)] = (best, known[1])

        stale: set[str] = set()
        rerun: dict[str, str] = {}
        symbols: dict[str, str] = {}
        criterion_ids = {
            item.requirement_id
            for item in before.requirements
            if item.kind is RequirementKind.ACCEPTANCE_CRITERION
        }
        for rid in touched:
            row = rows.get(rid)
            if row is None:
                continue
            if row.feature_key:
                add("feature", row.feature_key, "confirmed", rid)
            for component in row.component_ids:
                add("component", component, "confirmed", rid)
            for link in row.links:
                stale.add(link.link_id)
                if link.target_kind not in ("symbol", "test", "evidence"):
                    continue
                kind = "symbol" if link.target_kind == "symbol" else "test"
                confidence = (
                    "possible" if link.provenance == "inferred" else "confirmed"
                )
                add(kind, link.target_ref, confidence, rid)
                if kind == "symbol":
                    symbols[link.target_ref] = rid
                else:
                    rerun.setdefault(
                        link.target_ref, f"test_of_changed_requirement:{rid}"
                    )
            for criterion, _provenance in row.criteria:
                rerun.setdefault(criterion, f"criterion_of_changed_requirement:{rid}")
            if rid in criterion_ids:
                rerun.setdefault(rid, "criterion_changed")

        code_status = "not_requested"
        if self._impact is not None:
            try:
                reached = sorted(set(self._impact(tuple(sorted(symbols)))))
            except Exception:  # noqa: BLE001 - un adattatore rotto non deve dire «nessun impatto»
                code_status = "unknown"
                warnings.append("code_impact_unavailable")
            else:
                code_status = "computed"
                via = ",".join(sorted(set(symbols.values()))) or "-"
                for ref in reached:
                    if ("symbol", ref) not in items:
                        items[("symbol", ref)] = ("possible", {via})
        impacted = tuple(
            ImpactedItem(kind, ref, confidence, tuple(sorted(via)))
            for (kind, ref), (confidence, via) in sorted(items.items())
        )
        complete = (
            diff.complete
            and matrix.complete
            and sources_complete
            and code_status != "unknown"
        )
        self._log(diff, len(impacted), complete)
        return ChangeImpactReport(
            diff.changes,
            impacted,
            tuple(sorted(stale)),
            tuple(sorted(rerun)),
            unplanned,
            complete,
            code_impact_status=code_status,
            rerun_reasons=tuple(sorted(rerun.items())),
            counts=counts,
            warnings=tuple(warnings),
        )

    def _log(self, diff: SpecDiff, impacted: int, complete: bool) -> None:
        log_event(
            self._logger,
            "spec_change_analysis",
            status="ok" if complete else "partial",
            impacted=impacted,
            **diff.counts,
        )

    def to_markdown(self, report: ChangeImpactReport) -> str:
        """Sintesi derivata dal modello: stesso rapporto, stesso testo."""
        counts = dict(report.counts)
        lines = [
            "# Modifiche alle specifiche",
            "",
            "- Completo: " + ("sì" if report.complete else "no"),
            f"- Impatto: `{report.impact_status}`; sul codice: `{report.code_impact_status}`",
            "- Requisiti: "
            + ", ".join(f"{kind} {counts.get(kind, 0)}" for kind in CHANGE_TYPES),
            "",
            "| Tipo | Gravità | Prima | Dopo | Incerto | Testo |",
            "|---|---|---|---|---|---|",
        ]
        for item in report.changes:
            if item.change_type == "unchanged":
                continue
            lines.append(
                f"| {item.change_type} | {item.severity or '-'} | {item.before_id or '-'} | "
                f"{item.after_id or '-'} | {'sì' if item.low_confidence else 'no'} | "
                f"{item.excerpt.replace('|', '/')} |"
            )
        lines += ["", "## Elementi toccati", ""]
        lines += [
            f"- {item.target_kind} `{item.target_ref}` ({item.confidence})"
            for item in report.impacted
        ] or [
            "- nessuno calcolato" if report.impact_status == "unknown" else "- nessuno"
        ]
        lines += ["", "## Verifiche da ripetere", ""]
        lines += [f"- `{ref}`: {reason}" for ref, reason in report.rerun_reasons] or [
            "- nessuna"
        ]
        return "\n".join(lines) + "\n"


def _by_explicit(
    old: Mapping[str, Requirement],
    new: Mapping[str, Requirement],
    left: set[str],
    right: set[str],
) -> list[tuple[str, str, str]]:
    """Coppie con lo stesso identificativo dichiarato, se unico in entrambe le versioni."""

    def unique(items: Mapping[str, Requirement], free: set[str]) -> dict[str, str]:
        seen: dict[str, list[str]] = {}
        for rid, item in items.items():
            if item.explicit_id:
                seen.setdefault(item.explicit_id, []).append(rid)
        return {
            explicit: ids[0]
            for explicit, ids in seen.items()
            if len(ids) == 1 and ids[0] in free
        }

    before, after = unique(old, left), unique(new, right)
    return [
        (key, before[key], after[key]) for key in sorted(before.keys() & after.keys())
    ]
