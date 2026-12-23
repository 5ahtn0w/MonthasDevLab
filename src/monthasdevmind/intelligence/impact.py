"""F016 — analisi d'impatto di una modifica: chi dipende da un file, modulo o simbolo.

Regole:
- **confermati** solo dai predecessori nel grafo su archi ``imports``/``calls`` confermati,
  ciascuno con il cammino di evidenza fino al bersaglio (ricostruibile nel grafo);
- **potenziali** gli archi probabili (``self.metodo()``) e tutto ciò che viene dalla ricerca
  (test e documenti che nominano il bersaglio): un'inferenza non diventa mai una conferma;
- se la ricerca non è disponibile, le sue sezioni sono ``unavailable``, non «nessun impatto»;
- bersaglio assente o ambiguo: errore strutturato con i candidati;
- limiti di profondità e di nodi, con ``truncated``; report deterministico a snapshot invariato.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Any

from monthasdevmind.intelligence.graph import CodeGraph, GraphNode, NodeKind
from monthasdevmind.intelligence.javascript import js_language

__all__ = [
    "AmbiguousTargetError",
    "ImpactAnalyzer",
    "ImpactError",
    "ImpactItem",
    "ImpactReport",
    "TargetNotFoundError",
]

_EDGE_KINDS = ("imports", "calls")
_DOC_SUFFIXES = (".md", ".rst", ".txt")


class ImpactError(Exception):
    def __init__(self, code: str, candidates: Sequence[str] = ()) -> None:
        super().__init__(code)
        self.code = code
        self.candidates = tuple(candidates)


class TargetNotFoundError(ImpactError):
    def __init__(self, candidates: Sequence[str] = ()) -> None:
        super().__init__("target_not_found", candidates)


class AmbiguousTargetError(ImpactError):
    def __init__(self, candidates: Sequence[str]) -> None:
        super().__init__("target_ambiguous", candidates)


@dataclass(frozen=True, slots=True, order=True)
class ImpactItem:
    node_id: str
    label: str
    file: str | None
    line: int | None
    confidence: str  # confirmed | potential | unknown
    relation: str
    depth: int
    path: tuple[str, ...] = ()

    def to_json(self) -> dict[str, Any]:
        return {
            "node_id": self.node_id,
            "label": self.label,
            "file": self.file,
            "line": self.line,
            "confidence": self.confidence,
            "relation": self.relation,
            "depth": self.depth,
            "path": list(self.path),
        }


@dataclass(slots=True)
class ImpactReport:
    snapshot_id: str
    targets: tuple[str, ...]
    confirmed_impacts: tuple[ImpactItem, ...] = ()
    potential_impacts: tuple[ImpactItem, ...] = ()
    related_tests: tuple[ImpactItem, ...] = ()
    documentation: tuple[ImpactItem, ...] = ()
    risks: tuple[str, ...] = ()
    recommendations: tuple[str, ...] = ()
    evidence: dict[str, list[str]] = field(default_factory=dict)
    truncated: bool = False
    unavailable: tuple[str, ...] = ()

    def to_json(self) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "snapshot_id": self.snapshot_id,
            "targets": list(self.targets),
            "confirmed_impacts": [i.to_json() for i in self.confirmed_impacts],
            "potential_impacts": [i.to_json() for i in self.potential_impacts],
            "related_tests": [i.to_json() for i in self.related_tests],
            "documentation": [i.to_json() for i in self.documentation],
            "risks": list(self.risks),
            "recommendations": list(self.recommendations),
            "evidence": self.evidence,
            "truncated": self.truncated,
            "unavailable": list(self.unavailable),
        }


def _is_test(file: str | None) -> bool:
    if not file:
        return False
    path = PurePosixPath(file)
    return (
        path.name.startswith("test_")
        or path.name.endswith("_test.py")
        or ".test." in path.name
        or ".spec." in path.name
        or "tests" in path.parts
        or "__tests__" in path.parts
    )


def _short(node: GraphNode) -> str:
    """Nome corto: ultimo componente puntato; per un modulo JS/TS il nome del file senza suffisso."""
    if node.kind is NodeKind.MODULE and node.file and js_language(node.file):
        return PurePosixPath(node.label).stem
    return node.label.rsplit(".", 1)[-1]


type SearchFn = Callable[[str], Iterable[Any]]


class ImpactAnalyzer:
    """Impatto sul grafo di uno snapshot; ``search`` (facoltativa) dà test e documenti potenziali."""

    def __init__(self, graph: CodeGraph, *, search: SearchFn | None = None) -> None:
        self.graph = graph
        self.search = search

    # ── bersagli ──
    def resolve_target(self, spec: str) -> list[GraphNode]:
        graph = self.graph
        if graph.node(spec) is not None:
            return [graph.node(spec)]
        for prefix in ("symbol:", "module:", "name:"):
            if graph.node(prefix + spec) is not None:
                return [graph.node(prefix + spec)]
        file_node = graph.node(f"file:{spec}")
        if file_node is not None:
            return [
                n
                for n in graph.neighbors(file_node.id, kinds=["contains"])
                if n.kind is NodeKind.MODULE
            ]
        named = [
            n
            for n in graph.nodes()
            if n.kind in (NodeKind.SYMBOL, NodeKind.NAME, NodeKind.MODULE)
            and _short(n) == spec
            and "<locals>" not in n.label
        ]
        if len(named) == 1:
            return named
        if len(named) > 1:
            raise AmbiguousTargetError(sorted(n.id for n in named))
        near = sorted(
            n.id
            for n in graph.nodes()
            if n.kind in (NodeKind.SYMBOL, NodeKind.MODULE)
            and spec.lower() in n.label.lower()
        )
        raise TargetNotFoundError(near[:10])

    def _roots(self, node: GraphNode) -> list[str]:
        """Un modulo cambia insieme ai suoi simboli: chi usa uno qualunque di essi ne dipende."""
        if node.kind is not NodeKind.MODULE:
            return [node.id]
        prefix = node.label + "."
        return (
            [node.id]
            + sorted(
                n.id
                for n in self.graph.nodes(NodeKind.SYMBOL)
                if n.label.startswith(prefix) and n.file == node.file
            )
            + sorted(
                n.id
                for n in self.graph.nodes(NodeKind.NAME)
                if n.label.startswith(prefix)
                and n.label.count(".") == node.label.count(".") + 1
            )
        )

    # ── analisi ──
    def analyze(
        self, specs: Sequence[str], *, max_depth: int = 3, max_nodes: int = 500
    ) -> ImpactReport:
        targets: list[GraphNode] = []
        for spec in specs:
            targets.extend(self.resolve_target(spec))
        roots = sorted({root for node in targets for root in self._roots(node)})
        confirmed: dict[str, ImpactItem] = {}
        potential: dict[str, ImpactItem] = {}
        truncated = False
        for confidence, bucket in (("confirmed", confirmed), ("probable", potential)):
            for root in roots:
                walk = self.graph.predecessors(
                    root,
                    max_depth=max_depth,
                    max_nodes=max_nodes,
                    kinds=_EDGE_KINDS,
                    confidences=["confirmed", confidence],
                )
                truncated |= walk.truncated
                parent: dict[str, str] = {}
                via: dict[str, str] = {}
                for edge in walk.edges:
                    if (
                        walk.depth.get(edge.source)
                        == walk.depth.get(edge.target, -9) + 1
                        and edge.source not in parent
                    ):
                        parent[edge.source] = edge.target
                        via[edge.source] = edge.confidence
                for node in walk.nodes:
                    if node.id in roots or node.id not in parent:
                        continue
                    path = [node.id]
                    while path[-1] in parent:
                        path.append(parent[path[-1]])
                    hops = [via.get(step, "confirmed") for step in path[:-1]]
                    if confidence == "probable" and all(h == "confirmed" for h in hops):
                        continue  # già fra i confermati
                    item = ImpactItem(
                        node.id,
                        node.label,
                        node.file,
                        node.start_line,
                        "confirmed" if confidence == "confirmed" else "potential",
                        "dipende" if confidence == "confirmed" else "dipende_forse",
                        walk.depth[node.id],
                        tuple(path),
                    )
                    old = bucket.get(node.id)
                    if old is None or (item.depth, item.path) < (old.depth, old.path):
                        bucket[node.id] = item
        for key in list(potential):
            if key in confirmed:
                del potential[key]
        tests = {
            i.file: ImpactItem(
                f"file:{i.file}",
                i.file,
                i.file,
                None,
                i.confidence,
                "test_dipendente",
                i.depth,
                i.path,
            )
            for i in sorted(confirmed.values(), key=lambda x: (x.depth, x.node_id))
            if _is_test(i.file)
        }
        for i in sorted(potential.values(), key=lambda x: (x.depth, x.node_id)):
            if (
                _is_test(i.file) and i.file not in tests
            ):  # JS/TS e self.metodo: solo potenziali
                tests[i.file] = ImpactItem(
                    f"file:{i.file}",
                    i.file,
                    i.file,
                    None,
                    "potential",
                    "test_dipendente_forse",
                    i.depth,
                    i.path,
                )
        documentation: dict[str, ImpactItem] = {}
        unavailable: list[str] = []
        names = sorted({_short(n) for n in targets})
        if any(n.file and js_language(n.file) for n in targets):
            # Le chiamate JS/TS non sono estratte: «nessun chiamante» non è una conclusione.
            unavailable.append("javascript_calls")
        if self.search is None:
            unavailable += ["documentation", "related_tests_search"]
        else:
            try:
                for name in names:
                    for hit in self.search(name):
                        path = hit.path
                        item = ImpactItem(
                            f"file:{path}",
                            path,
                            path,
                            hit.start_line,
                            "potential",
                            "nomina_il_bersaglio",
                            0,
                            (),
                        )
                        if path.endswith(_DOC_SUFFIXES):
                            documentation.setdefault(path, item)
                        elif _is_test(path):
                            tests.setdefault(path, item)
            except Exception:  # noqa: BLE001 - backend di ricerca indisponibile: sezione unavailable
                unavailable += ["documentation", "related_tests_search"]
                documentation.clear()
        cycles = [
            c
            for c in self.graph.module_cycles()
            if any(
                t.id in c or f"module:{t.label.rsplit('.', 1)[0]}" in c for t in targets
            )
        ]
        risks = [f"ciclo fra moduli: {' -> '.join(c)}" for c in cycles]
        if len(confirmed) > 20:
            risks.append(f"superficie ampia: {len(confirmed)} dipendenti confermati")
        if truncated:
            risks.append(
                "analisi troncata ai limiti: alzare --depth o --max-nodes per il quadro intero"
            )
        recommendations = []
        test_files = sorted(tests)
        if test_files:
            recommendations.append(
                "eseguire i test correlati: " + " ".join(test_files[:20])
            )
        if not confirmed and not potential:
            recommendations.append(
                "nessun dipendente nel grafo: verificare usi dinamici o esterni"
            )
        return ImpactReport(
            snapshot_id=self.graph.snapshot_id,
            targets=tuple(n.id for n in targets),
            confirmed_impacts=tuple(
                sorted(confirmed.values(), key=lambda i: (i.depth, i.node_id))
            ),
            potential_impacts=tuple(
                sorted(potential.values(), key=lambda i: (i.depth, i.node_id))
            ),
            related_tests=tuple(tests[f] for f in test_files),
            documentation=tuple(documentation[f] for f in sorted(documentation)),
            risks=tuple(risks),
            recommendations=tuple(recommendations),
            evidence={"roots": roots},
            truncated=truncated,
            unavailable=tuple(sorted(set(unavailable))),
        )
