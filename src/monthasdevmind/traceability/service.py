"""Tracciabilità dei requisiti (F049): chi realizza e chi prova ogni requisito.

Tre provenienze, mai confuse nei numeri:

- ``declared``: un'annotazione scritta nel codice (un commento che comincia con
  ``req:`` seguito dagli identificativi, una riga ``Requisito: …`` in una docstring,
  un test il cui nome contiene ``_req_`` e le dieci cifre dell'identificativo);
- ``inferred``: dedotto dal grafo (il test dichiarato per un requisito usa quel
  simbolo). Non è una prova: da solo non porta oltre ``inferred_only``;
- ``verified``: un test dichiarato per il requisito è stato eseguito con esito positivo
  sullo stesso contenuto del file (stesso ``source_sha256``).

Lo stato di un requisito viene dal collegamento più forte fra quelli **non obsoleti**
verso codice o test. Un collegamento è obsoleto quando il file da cui è nato ha oggi un
hash diverso (o non c'è più): resta nel deposito e nella matrice, segnato. I legami con
funzionalità e componenti vengono dal piano e non contano per lo stato: dicono dove un
requisito è stato pianificato, non che è stato realizzato.

I criteri di accettazione sono legati al singolo requisito con la stessa distinzione:
``declared`` se il criterio nomina l'identificativo del requisito (o viceversa),
``inferred`` se nello stesso documento i due testi condividono almeno due parole di
contenuto e almeno metà di quelle del più corto, escluse le parole che compaiono in
più di metà dei requisiti di quel documento. Il secondo è un candidato da
confermare, non una prova: sulle specifiche reali circa sei su dieci sono giusti.

Le annotazioni sono riconosciute nel testo, quindi anche dentro una stringa o un
esempio in una docstring: un esempio con un identificativo inventato compare fra i
rinvii a requisiti inesistenti.

Le annotazioni sono lette come testo: nessun file è importato o eseguito.
"""

from __future__ import annotations

import csv
import hashlib
import io
import logging
import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Protocol

from monthasdevmind.observability import get_logger, log_event
from monthasdevmind.planning.features import FeaturePlan
from monthasdevmind.specs._text import safe_text
from monthasdevmind.specs.requirements import (
    ID_TOKEN,
    Requirement,
    RequirementKind,
    RequirementSet,
    word_tokens,
)
from monthasdevmind.traceability.store import TraceabilityError, TraceLink, TraceStore

__all__ = [
    "AnnotationProblem",
    "AnnotationScan",
    "CoverageStatus",
    "MatrixRow",
    "SymbolLike",
    "TraceabilityMatrix",
    "TraceabilityReport",
    "TraceabilityService",
    "link_id_for",
    "neutralize_cell",
    "same_test",
]

SCHEMA_VERSION = 1
_CANONICAL = re.compile(r"REQ-[0-9a-f]{10}(?:-\d{1,4})?")
_COMMENT = re.compile(r"(?:#|//)\s*req(?:uirement)?s?\s*:(.*)$", re.IGNORECASE)
_DOCLINE = re.compile(r"^\s*(?:req|requirements?|requisit[oi])\s*:(.*)$", re.IGNORECASE)
_TEST_NAME = re.compile(r"\bdef\s+(test\w*?_req_([0-9a-f]{10})(?:_\w*)?)\s*\(")
_SEPARATORS = re.compile(r"[,;\s]+")
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")
_STRENGTH = {"verified": 3, "declared": 2, "inferred": 1}


class CoverageStatus(StrEnum):
    UNTRACED = "untraced"
    DECLARED = "declared"
    INFERRED_ONLY = "inferred_only"
    TESTED = "tested"
    VERIFIED = "verified"
    STALE = "stale"
    #: mancano i dati per dirlo (simboli o hash dei sorgenti non forniti)
    UNKNOWN = "unknown"


class SymbolLike(Protocol):
    """Quanto serve di un simbolo estratto (F013)."""

    @property
    def file(self) -> str: ...

    @property
    def qualified_name(self) -> str: ...

    @property
    def start_line(self) -> int: ...

    @property
    def end_line(self) -> int: ...


def link_id_for(
    requirement_id: str,
    target_kind: str,
    target_ref: str,
    provenance: str,
    source_sha256: str,
) -> str:
    payload = (
        f"{requirement_id}|{target_kind}|{target_ref}|{provenance}|{source_sha256}"
    )
    return "LNK-" + hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]


def neutralize_cell(value: str) -> str:
    """Una cella che un foglio di calcolo leggerebbe come formula diventa testo."""
    return "'" + value if value.startswith(_FORMULA_START) else value


def same_test(target_ref: str, given: str) -> bool:
    """Lo stesso test, scritto col nome qualificato dal modulo oppure come lo scrive il
    programma di test (``file::nome`` o ``file::Classe::nome``)."""
    if target_ref == given:
        return True
    path, separator, name = given.partition("::")
    ref_path, _, ref_name = target_ref.partition("::")
    if not separator or not name or path != ref_path:
        return False
    # il nome intero: «file::test_crea» non è il metodo «file::Classe.test_crea».
    # Davanti può stare solo il modulo, cioè la coda del percorso del file.
    dotted = name.replace("::", ".")
    if ref_name == dotted:
        return True
    if not ref_name.endswith("." + dotted):
        return False
    prefix = ref_name[: -len(dotted) - 1]
    module = path.rsplit(".", 1)[0].replace("\\", "/").replace("/", ".")
    return module == prefix or module.endswith("." + prefix)


def symbol_ref(symbol: SymbolLike) -> str:
    return f"{symbol.file}::{symbol.qualified_name}"


def _is_test(path: str, name: str) -> bool:
    base = path.rsplit("/", 1)[-1]
    return (
        base.startswith("test_")
        or base.endswith(("_test.py", ".test.js", ".test.ts", ".spec.js", ".spec.ts"))
        or "/tests/" in f"/{path}"
        or name.rsplit(".", 1)[-1].startswith("test")
    )


@dataclass(frozen=True, slots=True, order=True)
class AnnotationProblem:
    """``kind``: ``malformed_annotation`` (un'annotazione senza un identificativo
    leggibile)."""

    path: str
    line: int
    kind: str = "malformed_annotation"

    def to_json(self) -> dict[str, Any]:
        return {"path": self.path, "line": self.line, "kind": self.kind}


@dataclass(frozen=True, slots=True)
class AnnotationScan:
    links: tuple[TraceLink, ...]
    problems: tuple[AnnotationProblem, ...]


@dataclass(frozen=True, slots=True)
class MatrixRow:
    requirement_id: str
    explicit_id: str | None
    kind: str
    status: CoverageStatus
    #: perché lo stato è questo, in una frase
    explanation: str
    links: tuple[TraceLink, ...]
    stale_link_ids: tuple[str, ...]
    feature_key: str | None
    component_ids: tuple[str, ...]
    #: criteri di accettazione legati: ``(requirement_id del criterio, provenienza)``
    criteria: tuple[tuple[str, str], ...]

    def count(self, provenance: str) -> int:
        return sum(
            link.provenance == provenance and link.link_id not in self.stale_link_ids
            for link in self.links
        )

    def to_json(self) -> dict[str, Any]:
        return {
            "requirement_id": self.requirement_id,
            "explicit_id": self.explicit_id,
            "kind": self.kind,
            "status": str(self.status),
            "explanation": self.explanation,
            "links": [link.to_json() for link in self.links],
            "stale_link_ids": list(self.stale_link_ids),
            "feature_key": self.feature_key,
            "component_ids": list(self.component_ids),
            "criteria": [
                {"requirement_id": rid, "provenance": provenance}
                for rid, provenance in self.criteria
            ],
        }


@dataclass(frozen=True, slots=True)
class TraceabilityMatrix:
    rows: tuple[MatrixRow, ...]
    #: collegamenti verso identificativi che la specifica non ha
    dangling_references: tuple[TraceLink, ...]
    #: collegamenti verso un identificativo dichiarato da più requisiti
    ambiguous_references: tuple[TraceLink, ...]
    unlinked_symbols: tuple[str, ...]
    unlinked_tests: tuple[str, ...]
    complete: bool
    warnings: tuple[str, ...] = ()
    schema_version: int = SCHEMA_VERSION

    def for_requirement(self, requirement_id: str) -> tuple[TraceLink, ...]:
        for row in self.rows:
            if requirement_id in (row.requirement_id, row.explicit_id):
                return row.links
        return ()

    def for_symbol(self, target_ref: str) -> tuple[str, ...]:
        """Requisiti collegati a un simbolo o a un test, in ordine."""
        return tuple(
            row.requirement_id
            for row in self.rows
            if any(link.target_ref == target_ref for link in row.links)
        )

    def gaps(self) -> tuple[str, ...]:
        """Requisiti senza alcun collegamento valido verso il codice, in ordine."""
        open_states = (
            CoverageStatus.UNTRACED,
            CoverageStatus.STALE,
            CoverageStatus.UNKNOWN,
        )
        return tuple(
            row.requirement_id for row in self.rows if row.status in open_states
        )

    def to_json(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "complete": self.complete,
            "warnings": list(self.warnings),
            "rows": [row.to_json() for row in self.rows],
            "dangling_references": [i.to_json() for i in self.dangling_references],
            "ambiguous_references": [i.to_json() for i in self.ambiguous_references],
            "unlinked_symbols": list(self.unlinked_symbols),
            "unlinked_tests": list(self.unlinked_tests),
        }


@dataclass(frozen=True, slots=True)
class TraceabilityReport:
    complete: bool
    by_status: tuple[tuple[str, int], ...]
    #: requisiti con almeno un collegamento valido, per provenienza: mai sommati
    declared: int
    inferred: int
    verified: int
    untraced: tuple[str, ...]
    without_tests: tuple[str, ...]
    without_criteria: tuple[str, ...]
    criteria_inferred_only: tuple[str, ...]
    stale_link_ids: tuple[str, ...]
    dangling_references: tuple[str, ...]
    ambiguous_references: tuple[str, ...]
    unlinked_symbols: int
    unlinked_tests: int
    warnings: tuple[str, ...] = ()
    schema_version: int = SCHEMA_VERSION

    def to_json(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "complete": self.complete,
            "warnings": list(self.warnings),
            "by_status": dict(self.by_status),
            "coverage": {
                "declared": self.declared,
                "inferred": self.inferred,
                "verified": self.verified,
            },
            "untraced": list(self.untraced),
            "without_tests": list(self.without_tests),
            "without_criteria": list(self.without_criteria),
            "criteria_inferred_only": list(self.criteria_inferred_only),
            "stale_link_ids": list(self.stale_link_ids),
            "dangling_references": list(self.dangling_references),
            "ambiguous_references": list(self.ambiguous_references),
            "unlinked_symbols": self.unlinked_symbols,
            "unlinked_tests": self.unlinked_tests,
        }


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _order(link: TraceLink) -> tuple[Any, ...]:
    return (
        link.requirement_id,
        link.target_kind,
        link.target_ref,
        -_STRENGTH[link.provenance],
        link.link_id,
    )


class TraceabilityService:
    def __init__(
        self,
        store: TraceStore,
        *,
        clock: Callable[[], datetime] | None = None,
        criterion_similarity: float = 0.5,
        logger: logging.Logger | None = None,
    ) -> None:
        if not 0.0 < criterion_similarity <= 1.0:
            raise TraceabilityError("invalid_options")
        self._store = store
        self._clock = clock or _utc_now
        self._similarity = criterion_similarity
        self._logger = logger or get_logger("specs.traceability")

    # ── deposito ────────────────────────────────────────────────────────────────────

    def _all(self) -> Sequence[TraceLink]:
        try:
            return self._store.links()
        except TraceabilityError:
            raise
        except Exception as error:
            raise TraceabilityError("store_unavailable") from error

    def _append(self, link: TraceLink) -> None:
        try:
            self._store.append(link)
        except TraceabilityError:
            raise
        except Exception as error:
            raise TraceabilityError("store_unavailable") from error

    def effective(self) -> tuple[TraceLink, ...]:
        """Collegamenti in vigore: per ogni ``link_id`` vale l'ultimo record, e uno
        revocato non è in vigore. La storia resta nel deposito."""
        last: dict[str, TraceLink] = {}
        for link in self._all():
            last[link.link_id] = link
        return tuple(
            sorted((link for link in last.values() if not link.revoked), key=_order)
        )

    def _new(
        self,
        requirement_id: str,
        target_kind: str,
        target_ref: str,
        provenance: str,
        source_sha256: str,
        source_path: str,
    ) -> TraceLink:
        return TraceLink(
            link_id=link_id_for(
                requirement_id, target_kind, target_ref, provenance, source_sha256
            ),
            requirement_id=requirement_id,
            target_kind=target_kind,
            target_ref=target_ref,
            provenance=provenance,
            source_sha256=source_sha256,
            recorded_at=self._clock(),
            source_path=source_path,
        )

    def record(self, link: TraceLink) -> None:
        """Aggiunge un collegamento. Uno già in vigore non viene ripetuto. ``verified``
        non si registra a mano: nasce solo da ``promote_with_evidence``."""
        if link.provenance == "verified":
            raise TraceabilityError("verified_requires_evidence")
        self._record(link)

    def _record(self, link: TraceLink) -> bool:
        if link.revoked:
            raise TraceabilityError("invalid_link")
        if any(item.link_id == link.link_id for item in self.effective()):
            return False
        self._append(link)
        return True

    def revoke(self, link_id: str) -> TraceLink:
        """Revoca: un record nuovo, il vecchio resta."""
        for link in self.effective():
            if link.link_id == link_id:
                revoked = TraceLink(
                    link_id=link.link_id,
                    requirement_id=link.requirement_id,
                    target_kind=link.target_kind,
                    target_ref=link.target_ref,
                    provenance=link.provenance,
                    source_sha256=link.source_sha256,
                    recorded_at=self._clock(),
                    revoked=True,
                    source_path=link.source_path,
                )
                self._append(revoked)
                return revoked
        raise TraceabilityError("unknown_link")

    # ── annotazioni ─────────────────────────────────────────────────────────────────

    def scan(
        self, texts: Mapping[str, str], *, symbols: Sequence[SymbolLike] | None = None
    ) -> AnnotationScan:
        """Legge le annotazioni senza registrare nulla. ``texts``: percorso relativo →
        testo già letto in modo protetto."""
        by_file: dict[str, list[SymbolLike]] = {}
        for symbol in symbols or ():
            by_file.setdefault(symbol.file, []).append(symbol)
        links: dict[str, TraceLink] = {}
        problems: set[AnnotationProblem] = set()
        for path in sorted(texts):
            text = texts[path]
            digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
            for number, line in enumerate(text.splitlines(), start=1):
                found = self._line_ids(line)
                if found is None:
                    continue
                ids, malformed = found
                if malformed:
                    problems.add(AnnotationProblem(path, number))
                if not ids:
                    continue
                name = _enclosing(by_file.get(path, ()), number)
                ref = f"{path}::{name}" if name else path
                kind = "test" if _is_test(path, name or "") else "symbol"
                for requirement_id in ids:
                    link = self._new(
                        requirement_id, kind, ref, "declared", digest, path
                    )
                    links.setdefault(link.link_id, link)
        ordered = tuple(sorted(links.values(), key=_order))
        return AnnotationScan(ordered, tuple(sorted(problems)))

    @staticmethod
    def _line_ids(line: str) -> tuple[list[str], bool] | None:
        """Identificativi annotati in una riga, e se l'annotazione è malformata.
        ``None`` = la riga non è un'annotazione."""
        named = _TEST_NAME.search(line)
        if named:
            return [f"REQ-{named.group(2)}"], False
        comment = _COMMENT.search(line)
        docline = None if comment else _DOCLINE.match(line)
        match = comment or docline
        if match is None:
            return None
        tokens = [token for token in _SEPARATORS.split(match.group(1).strip()) if token]
        valid = [
            token
            for token in tokens
            if _CANONICAL.fullmatch(token) or ID_TOKEN.fullmatch(token)
        ]
        if docline is not None and not valid:
            return None  # prosa che comincia con «Requisiti:», non un'annotazione
        return list(dict.fromkeys(valid)), len(valid) != len(tokens) or not tokens

    def scan_annotations(
        self, texts: Mapping[str, str], *, symbols: Sequence[SymbolLike] | None = None
    ) -> tuple[TraceLink, ...]:
        """Legge e registra. Ripetere la stessa scansione non aggiunge nulla."""
        scan = self.scan(texts, symbols=symbols)
        in_force = {link.link_id for link in self.effective()}
        added = 0
        for link in scan.links:
            if link.link_id not in in_force:
                self._append(link)
                added += 1
        log_event(
            self._logger,
            "trace_scan",
            files=len(texts),
            links=len(scan.links),
            added=added,
            problems=len(scan.problems),
        )
        return scan.links

    def infer_from_graph(
        self, edges: Iterable[tuple[str, str]], hashes: Mapping[str, str]
    ) -> tuple[TraceLink, ...]:
        """``edges``: ``(riferimento del test, riferimento del simbolo usato)``. Per ogni
        test dichiarato per un requisito nasce un collegamento ``inferred`` fra il
        requisito e il simbolo che il test usa."""
        uses: dict[str, set[str]] = {}
        for test_ref, used in edges:
            uses.setdefault(test_ref, set()).add(used)
        created: list[TraceLink] = []
        for link in self.effective():
            if link.target_kind != "test" or link.provenance != "declared":
                continue
            for used in sorted(uses.get(link.target_ref, ())):
                path = used.split("::", 1)[0]
                inferred = self._new(
                    link.requirement_id,
                    "symbol",
                    used,
                    "inferred",
                    hashes.get(path, ""),
                    path,
                )
                if self._record(inferred):
                    created.append(inferred)
        return tuple(created)

    def promote_with_evidence(
        self,
        requirement_id: str,
        test_ref: str,
        *,
        passed: bool,
        source_sha256: str,
    ) -> TraceLink | None:
        """``verified`` solo se: il test è passato, esiste un collegamento dichiarato fra
        quel requisito e quel test, e l'hash è quello del collegamento. Altrimenti
        ``None`` e nulla cambia."""
        if not passed:
            return None
        for link in self.effective():
            if (
                link.requirement_id == requirement_id
                and link.target_kind == "test"
                and link.target_ref == test_ref
                and link.provenance == "declared"
                and link.source_sha256 == source_sha256
            ):
                verified = self._new(
                    requirement_id,
                    "evidence",
                    test_ref,
                    "verified",
                    source_sha256,
                    link.source_path,
                )
                self._record(verified)
                return verified
        return None

    # ── matrice ─────────────────────────────────────────────────────────────────────

    def matrix(
        self,
        requirements: RequirementSet,
        plan: FeaturePlan | None = None,
        *,
        sources: Mapping[str, str] | None = None,
        symbols: Sequence[SymbolLike] | None = None,
    ) -> TraceabilityMatrix:
        """``sources``: percorso → hash di oggi, per riconoscere i collegamenti obsoleti.
        ``symbols``: i simboli del codice, per trovare codice e test senza requisito.
        Senza l'uno o l'altro la matrice è dichiarata incompleta e un requisito senza
        collegamenti è ``unknown``, non ``untraced``."""
        items = requirements.requirements
        by_id = {item.requirement_id: item for item in items}
        explicit: dict[str, list[str]] = {}
        for item in items:
            if item.explicit_id:
                explicit.setdefault(item.explicit_id, []).append(item.requirement_id)

        grouped: dict[str, list[TraceLink]] = {rid: [] for rid in by_id}
        dangling: list[TraceLink] = []
        ambiguous: list[TraceLink] = []
        linked_refs: set[str] = set()
        for link in self.effective():
            linked_refs.add(link.target_ref)
            if link.requirement_id in by_id:
                grouped[link.requirement_id].append(link)
                continue
            owners = explicit.get(link.requirement_id, [])
            if len(owners) == 1:
                grouped[owners[0]].append(link)
            elif owners:
                ambiguous.append(link)
            else:
                dangling.append(link)

        warnings: set[str] = set()
        if sources is None:
            warnings.add("sources_missing")
        if symbols is None:
            warnings.add("symbols_missing")
        if not requirements.complete:
            warnings.add("requirements_incomplete")
        blind = sources is None or symbols is None

        feature_of: dict[str, str] = {}
        components_of: dict[str, tuple[str, ...]] = {}
        if plan is not None:
            for feature in plan.features:
                for rid in feature.requirement_ids:
                    feature_of[rid] = feature.feature_key
                    components_of[rid] = feature.component_ids
        criteria = self._criteria(items)

        rows: list[MatrixRow] = []
        for rid in sorted(by_id):
            item = by_id[rid]
            links = tuple(sorted(grouped[rid], key=_order))
            stale = tuple(
                link.link_id
                for link in links
                if sources is not None
                and sources.get(link.source_path) != link.source_sha256
            )
            status, why = _status(links, set(stale), blind)
            rows.append(
                MatrixRow(
                    requirement_id=rid,
                    explicit_id=item.explicit_id,
                    kind=str(item.kind),
                    status=status,
                    explanation=why,
                    links=links,
                    stale_link_ids=stale,
                    feature_key=feature_of.get(rid),
                    component_ids=components_of.get(rid, ()),
                    criteria=criteria.get(rid, ()),
                )
            )
        unlinked_symbols: list[str] = []
        unlinked_tests: list[str] = []
        for symbol in symbols or ():
            ref = symbol_ref(symbol)
            # un modulo intero non è «codice senza requisito»: lo sono le sue parti
            if ref in linked_refs or _is_module(symbol):
                continue
            target = (
                unlinked_tests
                if _is_test(symbol.file, symbol.qualified_name)
                else unlinked_symbols
            )
            target.append(ref)
        return TraceabilityMatrix(
            rows=tuple(rows),
            dangling_references=tuple(sorted(dangling, key=_order)),
            ambiguous_references=tuple(sorted(ambiguous, key=_order)),
            unlinked_symbols=tuple(sorted(set(unlinked_symbols))),
            unlinked_tests=tuple(sorted(set(unlinked_tests))),
            complete=not warnings,
            warnings=tuple(sorted(warnings)),
        )

    def _criteria(
        self, items: Sequence[Requirement]
    ) -> dict[str, tuple[tuple[str, str], ...]]:
        """Criteri di accettazione legati a ogni requisito dello stesso documento."""
        by_document: dict[str, list[Requirement]] = {}
        for item in items:
            if item.kind is RequirementKind.ACCEPTANCE_CRITERION:
                for document in {ref.document_id for ref in item.refs}:
                    by_document.setdefault(document, []).append(item)
        tokens = {item.requirement_id: _content_words(item.text) for item in items}
        # parole presenti in più di metà dei requisiti di un documento: non distinguono
        common: dict[str, frozenset[str]] = {}
        members: dict[str, list[str]] = {}
        for item in items:
            for document in {ref.document_id for ref in item.refs}:
                members.setdefault(document, []).append(item.requirement_id)
        for document, ids in members.items():
            counts: dict[str, int] = {}
            for rid in ids:
                for word in tokens[rid]:
                    counts[word] = counts.get(word, 0) + 1
            common[document] = frozenset(
                word
                for word, count in counts.items()
                if len(ids) >= 4 and count * 2 > len(ids)
            )
        mentions = {
            item.requirement_id: set(ID_TOKEN.findall(item.text)) for item in items
        }
        result: dict[str, tuple[tuple[str, str], ...]] = {}
        for item in items:
            if item.kind is RequirementKind.ACCEPTANCE_CRITERION:
                continue
            found: dict[str, str] = {}
            for document in sorted({ref.document_id for ref in item.refs}):
                for criterion in by_document.get(document, ()):
                    cid = criterion.requirement_id
                    named = (
                        item.explicit_id is not None
                        and item.explicit_id in mentions[cid]
                    ) or (
                        criterion.explicit_id is not None
                        and criterion.explicit_id in mentions[item.requirement_id]
                    )
                    if named:
                        found[cid] = "declared"
                        continue
                    left = tokens[item.requirement_id] - common[document]
                    right = tokens[cid] - common[document]
                    shared = len(left & right)
                    shortest = min(len(left), len(right))
                    if shared >= 2 and shared / shortest >= self._similarity:
                        found.setdefault(cid, "inferred")
            if found:
                result[item.requirement_id] = tuple(sorted(found.items()))
        return result

    # ── rapporto ed esportazioni ────────────────────────────────────────────────────

    def report(self, matrix: TraceabilityMatrix) -> TraceabilityReport:
        counts: dict[str, int] = {}
        for row in matrix.rows:
            counts[str(row.status)] = counts.get(str(row.status), 0) + 1
        needs_criteria = [
            row
            for row in matrix.rows
            if row.kind
            in (str(RequirementKind.FUNCTIONAL), str(RequirementKind.BUSINESS_RULE))
        ]
        report = TraceabilityReport(
            complete=matrix.complete,
            by_status=tuple(sorted(counts.items())),
            declared=sum(row.count("declared") > 0 for row in matrix.rows),
            inferred=sum(row.count("inferred") > 0 for row in matrix.rows),
            verified=sum(row.count("verified") > 0 for row in matrix.rows),
            untraced=tuple(
                row.requirement_id
                for row in matrix.rows
                if row.status is CoverageStatus.UNTRACED
            ),
            without_tests=tuple(
                row.requirement_id
                for row in matrix.rows
                if row.status in (CoverageStatus.DECLARED, CoverageStatus.INFERRED_ONLY)
            ),
            without_criteria=tuple(
                row.requirement_id for row in needs_criteria if not row.criteria
            ),
            criteria_inferred_only=tuple(
                row.requirement_id
                for row in needs_criteria
                if row.criteria
                and all(provenance == "inferred" for _, provenance in row.criteria)
            ),
            stale_link_ids=tuple(
                sorted({lid for row in matrix.rows for lid in row.stale_link_ids})
            ),
            dangling_references=tuple(
                safe_text(link.requirement_id, 40)
                for link in matrix.dangling_references
            ),
            ambiguous_references=tuple(
                link.requirement_id for link in matrix.ambiguous_references
            ),
            unlinked_symbols=len(matrix.unlinked_symbols),
            unlinked_tests=len(matrix.unlinked_tests),
            warnings=matrix.warnings,
        )
        log_event(
            self._logger,
            "trace_report",
            requirements=len(matrix.rows),
            complete=report.complete,
            untraced=len(report.untraced),
            stale=len(report.stale_link_ids),
            dangling=len(report.dangling_references),
        )
        return report

    def export_csv(self, matrix: TraceabilityMatrix) -> str:
        buffer = io.StringIO()
        writer = csv.writer(buffer, lineterminator="\n")
        writer.writerow(
            [
                "requirement_id",
                "explicit_id",
                "kind",
                "status",
                "feature",
                "components",
                "declared",
                "inferred",
                "verified",
                "stale",
                "criteria",
                "targets",
            ]
        )
        for row in matrix.rows:
            cells = [
                row.requirement_id,
                row.explicit_id or "",
                row.kind,
                str(row.status),
                row.feature_key or "",
                " ".join(row.component_ids),
                str(row.count("declared")),
                str(row.count("inferred")),
                str(row.count("verified")),
                str(len(row.stale_link_ids)),
                " ".join(f"{rid}:{provenance}" for rid, provenance in row.criteria),
                " ".join(sorted({link.target_ref for link in row.links})),
            ]
            writer.writerow([neutralize_cell(cell) for cell in cells])
        return buffer.getvalue()

    def export_markdown(self, matrix: TraceabilityMatrix) -> str:
        lines = [
            "# Matrice di tracciabilità",
            "",
            "- Completa: " + ("sì" if matrix.complete else "no"),
        ]
        if matrix.warnings:
            lines.append("- Avvisi: " + ", ".join(matrix.warnings))
        lines += [
            "",
            (
                "| Requisito | Stato | Funzionalità | Dichiarati | Dedotti | Verificati "
                "| Obsoleti | Criteri |"
            ),
            "|---|---|---|---|---|---|---|---|",
        ]
        for row in matrix.rows:
            label = row.explicit_id or row.requirement_id
            lines.append(
                f"| {_cell(label)} ({row.requirement_id}) | {row.status} | "
                f"{row.feature_key or '-'} | {row.count('declared')} | "
                f"{row.count('inferred')} | {row.count('verified')} | "
                f"{len(row.stale_link_ids)} | {len(row.criteria)} |"
            )
        lines.append("")
        return "\n".join(lines)


def _content_words(text: str) -> frozenset[str]:
    """Parole di contenuto: almeno cinque lettere, ridotte alle prime sei (così
    «requisiti» e «requisito» coincidono); articoli e preposizioni restano fuori."""
    return frozenset(
        word[:6] for word in word_tokens(text) if len(word) >= 5 and not word.isdigit()
    )


def _cell(text: str) -> str:
    return text.replace("|", "/").replace("\n", " ")


def _is_module(symbol: SymbolLike) -> bool:
    return str(getattr(symbol, "kind", "")) == "module"


def _enclosing(symbols: Sequence[SymbolLike], line: int) -> str | None:
    """Simbolo a cui un'annotazione si riferisce: il più interno che contiene la riga;
    altrimenti quello che comincia entro due righe (commento scritto sopra la
    definizione); altrimenti il modulo."""
    parts = [item for item in symbols if not _is_module(item)]
    inside = [item for item in parts if item.start_line <= line <= item.end_line]
    if inside:
        best = min(
            inside,
            key=lambda item: (item.end_line - item.start_line, item.qualified_name),
        )
        return best.qualified_name
    below = [item for item in parts if 0 < item.start_line - line <= 2]
    if below:
        return min(
            below, key=lambda item: (item.start_line, item.qualified_name)
        ).qualified_name
    modules = sorted(item.qualified_name for item in symbols if _is_module(item))
    return modules[0] if modules else None


def _status(
    links: Sequence[TraceLink], stale: set[str], blind: bool
) -> tuple[CoverageStatus, str]:
    code = [
        link for link in links if link.target_kind in ("symbol", "test", "evidence")
    ]
    if not code:
        if blind:
            return CoverageStatus.UNKNOWN, "nessun collegamento, ma mancano dati"
        return CoverageStatus.UNTRACED, "nessun collegamento verso codice o test"
    live = [link for link in code if link.link_id not in stale]
    if not live:
        return (
            CoverageStatus.STALE,
            f"{len(code)} collegamenti, tutti nati da file poi cambiati",
        )
    if any(link.provenance == "verified" for link in live):
        return CoverageStatus.VERIFIED, "un test dichiarato è passato su questo file"
    declared = [link for link in live if link.provenance == "declared"]
    if any(link.target_kind == "test" for link in declared):
        return CoverageStatus.TESTED, "un test lo dichiara; nessun esito registrato"
    if declared:
        return CoverageStatus.DECLARED, "il codice lo dichiara; nessun test lo dichiara"
    return (
        CoverageStatus.INFERRED_ONLY,
        "solo collegamenti dedotti: non sono una prova",
    )
