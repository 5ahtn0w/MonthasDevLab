"""F015 — grafo del codice: nodi e archi tipizzati, persistenza SQLite, traversal limitati.

Nodi con ID stabili dal NOME, non dalla posizione: ``module:pkg.mod``, ``symbol:pkg.mod.f``,
``name:pkg.mod.COSTANTE``, ``file:src/pkg/mod.py``, ``external:requests``,
``unresolved:pkg.manca`` (segnaposto esplicito per un bersaglio che non esiste). Spostare
una funzione dentro il file non cambia gli archi che la riguardano.

Archi: ``contains`` (file→modulo), ``defines`` (modulo→simbolo, classe→metodo), ``imports``
(modulo→bersaglio) e ``calls`` (simbolo→simbolo), con confidenza ed evidenza file:riga.

Incrementale: ``GraphStore`` salva per file i fatti grezzi (simboli F013 e fatti F014) con
l'hash del contenuto; nodi e archi si ricostruiscono da TUTTI i fatti in una transazione,
così il risultato incrementale coincide con una ricostruzione da zero. Lo ``snapshot_id`` è
l'impronta dei file e delle versioni degli estrattori: un ``CodeGraph`` appartiene a uno
snapshot solo e non si mescola con altri.
"""

from __future__ import annotations

import json
import os
import sqlite3
from collections import deque
from collections.abc import Iterable, Mapping
from contextlib import closing
from dataclasses import dataclass
from enum import StrEnum
from hashlib import sha256
from pathlib import Path
from typing import Any

from monthasdevmind.intelligence.dependencies import (
    FACTS_VERSION,
    DependencyCategory,
    DependencyEdge,
    DependencyKind,
    FileFacts,
    resolve_dependencies,
)
from monthasdevmind.intelligence.symbols import (
    PythonSymbolExtractor,
    SymbolKind,
    SymbolRecord,
)
from monthasdevmind.private_fs import open_private

__all__ = [
    "CodeGraph",
    "GraphEdge",
    "GraphNode",
    "GraphStore",
    "NodeKind",
    "Traversal",
    "build_graph",
]

SCHEMA_VERSION = 1
from monthasdevmind.intelligence.javascript import JS_VERSION

GRAPH_VERSION = f"graph-2/{PythonSymbolExtractor.version}/{JS_VERSION}/{FACTS_VERSION}"
MAX_DEPTH = 32
MAX_NODES = 10_000


class NodeKind(StrEnum):
    FILE = "file"
    MODULE = "module"
    SYMBOL = "symbol"
    NAME = "name"
    EXTERNAL = "external"
    UNRESOLVED = "unresolved"


@dataclass(frozen=True, slots=True, order=True)
class GraphNode:
    id: str
    kind: NodeKind
    label: str
    file: str | None = None
    start_line: int | None = None
    end_line: int | None = None
    symbol_kind: str | None = None

    def to_json(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": str(self.kind),
            "label": self.label,
            "file": self.file,
            "start_line": self.start_line,
            "end_line": self.end_line,
            "symbol_kind": self.symbol_kind,
        }


@dataclass(frozen=True, slots=True, order=True)
class GraphEdge:
    source: str
    target: str
    kind: str
    confidence: str
    evidence_file: str = (
        ""  # "" = nessuna evidenza (archi strutturali); niente None nell'ordine
    )
    evidence_line: int = 0

    def to_json(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "target": self.target,
            "kind": self.kind,
            "confidence": self.confidence,
            "evidence": (
                {"file": self.evidence_file, "line": self.evidence_line}
                if self.evidence_file
                else None
            ),
        }


@dataclass(frozen=True, slots=True)
class Traversal:
    nodes: tuple[GraphNode, ...]
    edges: tuple[GraphEdge, ...]
    depth: dict[str, int]
    truncated: bool


class CodeGraph:
    """Grafo in memoria con liste di adiacenza; appartiene a un solo snapshot."""

    def __init__(self, snapshot_id: str) -> None:
        self.snapshot_id = snapshot_id
        self._nodes: dict[str, GraphNode] = {}
        self._out: dict[str, set[GraphEdge]] = {}
        self._in: dict[str, set[GraphEdge]] = {}

    # ── costruzione ──
    def upsert_nodes(self, nodes: Iterable[GraphNode]) -> None:
        for node in nodes:
            self._nodes[node.id] = node

    def replace_edges(self, source: str, edges: Iterable[GraphEdge]) -> None:
        """Sostituisce gli archi uscenti da ``source``; un arco con un nodo ignoto è rifiutato."""
        edges = list(edges)
        for edge in edges:
            if (
                edge.source != source
                or edge.source not in self._nodes
                or edge.target not in self._nodes
            ):
                raise ValueError("arco con nodo mancante o sorgente diversa")
        for old in self._out.pop(source, set()):
            self._in.get(old.target, set()).discard(old)
        for edge in edges:
            self._out.setdefault(source, set()).add(edge)
            self._in.setdefault(edge.target, set()).add(edge)

    # ── lettura ──
    def node(self, node_id: str) -> GraphNode | None:
        return self._nodes.get(node_id)

    def nodes(self, kind: NodeKind | None = None) -> list[GraphNode]:
        return sorted(n for n in self._nodes.values() if kind is None or n.kind is kind)

    def edges(self) -> list[GraphEdge]:
        return sorted(edge for edges in self._out.values() for edge in edges)

    def successors(self, node_id: str, **limits) -> Traversal:
        return self._walk(node_id, self._out, lambda e: e.target, **limits)

    def predecessors(self, node_id: str, **limits) -> Traversal:
        return self._walk(node_id, self._in, lambda e: e.source, **limits)

    def neighbors(
        self, node_id: str, *, kinds: Iterable[str] | None = None
    ) -> list[GraphNode]:
        wanted = set(kinds) if kinds else None
        ids = {
            e.target
            for e in self._out.get(node_id, ())
            if not wanted or e.kind in wanted
        }
        ids |= {
            e.source
            for e in self._in.get(node_id, ())
            if not wanted or e.kind in wanted
        }
        return sorted(self._nodes[i] for i in ids)

    def _walk(
        self,
        start,
        index,
        other,
        *,
        max_depth=3,
        max_nodes=500,
        kinds=None,
        confidences=None,
    ) -> Traversal:
        if start not in self._nodes:
            raise KeyError(start)
        max_depth = min(max_depth, MAX_DEPTH)
        max_nodes = min(max_nodes, MAX_NODES)
        wanted = set(kinds) if kinds else None
        trusted = set(confidences) if confidences else None
        depth = {start: 0}
        used: list[GraphEdge] = []
        queue = deque([start])
        truncated = False
        while queue:
            current = queue.popleft()
            if depth[current] >= max_depth:
                if any(True for _ in index.get(current, ())):
                    truncated = True
                continue
            for edge in sorted(index.get(current, ())):
                if (wanted and edge.kind not in wanted) or (
                    trusted and edge.confidence not in trusted
                ):
                    continue
                nxt = other(edge)
                used.append(edge)
                if nxt in depth:
                    continue
                if len(depth) >= max_nodes:
                    truncated = True
                    continue
                depth[nxt] = depth[current] + 1
                queue.append(nxt)
        kept = tuple(e for e in used if e.source in depth and e.target in depth)
        return Traversal(
            tuple(sorted(self._nodes[i] for i in depth)), kept, depth, truncated
        )

    def shortest_paths(
        self, source: str, target: str, *, max_depth=8, max_paths=10
    ) -> tuple[list[list[str]], bool]:
        """Tutti i cammini minimi (sugli archi uscenti), fino a ``max_paths``; flag se troncato."""
        if source not in self._nodes or target not in self._nodes:
            raise KeyError(source if source not in self._nodes else target)
        parents: dict[str, list[str]] = {source: []}
        frontier = [source]
        for _ in range(min(max_depth, MAX_DEPTH)):
            if target in parents or not frontier:
                break
            layer: dict[str, list[str]] = {}
            for node_id in frontier:
                for edge in sorted(self._out.get(node_id, ())):
                    if edge.target not in parents:
                        layer.setdefault(edge.target, []).append(node_id)
            parents.update(layer)
            frontier = sorted(layer)
        if target not in parents:
            return [], False
        paths: list[list[str]] = []
        truncated = False

        def back(node_id: str, tail: list[str]) -> None:
            nonlocal truncated
            if len(paths) >= max_paths:
                truncated = True
                return
            if node_id == source:
                paths.append([source, *tail])
                return
            for parent in sorted(parents[node_id]):
                back(parent, [node_id, *tail])

        back(target, [])
        return paths, truncated

    def subgraph(self, ids: Iterable[str]) -> dict[str, Any]:
        keep = {i for i in ids if i in self._nodes}
        return {
            "snapshot_id": self.snapshot_id,
            "nodes": [self._nodes[i].to_json() for i in sorted(keep)],
            "edges": [
                e.to_json()
                for e in self.edges()
                if e.source in keep and e.target in keep
            ],
        }

    def module_cycles(self) -> list[list[str]]:
        """Cicli fra moduli interni sugli import confermati (Tarjan), ordinati."""
        graph = {
            n.id: sorted(
                {
                    e.target
                    for e in self._out.get(n.id, ())
                    if e.kind == "imports"
                    and e.confidence == "confirmed"
                    and e.target.startswith("module:")
                }
            )
            for n in self.nodes(NodeKind.MODULE)
        }
        index_of: dict[str, int] = {}
        low: dict[str, int] = {}
        stack: list[str] = []
        on_stack: set[str] = set()
        result: list[list[str]] = []
        counter = 0

        def strong(v: str) -> None:
            nonlocal counter
            work = [(v, iter(graph.get(v, ())))]
            index_of[v] = low[v] = counter
            counter += 1
            stack.append(v)
            on_stack.add(v)
            while work:
                node, children = work[-1]
                advanced = False
                for w in children:
                    if w not in index_of:
                        index_of[w] = low[w] = counter
                        counter += 1
                        stack.append(w)
                        on_stack.add(w)
                        work.append((w, iter(graph.get(w, ()))))
                        advanced = True
                        break
                    if w in on_stack:
                        low[node] = min(low[node], index_of[w])
                if advanced:
                    continue
                work.pop()
                if work:
                    low[work[-1][0]] = min(low[work[-1][0]], low[node])
                if low[node] == index_of[node]:
                    component = []
                    while True:
                        w = stack.pop()
                        on_stack.discard(w)
                        component.append(w)
                        if w == node:
                            break
                    if len(component) > 1 or node in graph.get(node, ()):
                        result.append(sorted(component))

        for v in sorted(graph):
            if v not in index_of:
                strong(v)
        return sorted(result)

    def to_json(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "snapshot_id": self.snapshot_id,
            "nodes": [n.to_json() for n in self.nodes()],
            "edges": [e.to_json() for e in self.edges()],
        }


# ── costruzione dal fatti ────────────────────────────────────────────────────────────


def _target_node(
    edge: DependencyEdge,
    modules: set[str],
    symbols: Mapping[str, SymbolRecord],
    names: set[str],
) -> GraphNode:
    target = edge.target
    if target in modules:
        return GraphNode(f"module:{target}", NodeKind.MODULE, target)
    if target in symbols:
        record = symbols[target]
        return GraphNode(
            f"symbol:{target}",
            NodeKind.SYMBOL,
            target,
            record.file,
            record.start_line,
            record.end_line,
            str(record.kind),
        )
    if target in names:
        return GraphNode(f"name:{target}", NodeKind.NAME, target)
    if edge.category is not DependencyCategory.INTERNAL:
        # npm:socket.io, node:fs, alias:@/x restano interi; per Python il pacchetto radice.
        head = target if ":" in target else target.split(".")[0]
        return GraphNode(f"external:{head}", NodeKind.EXTERNAL, head)
    return GraphNode(f"unresolved:{target}", NodeKind.UNRESOLVED, target)


def build_graph(
    facts: Iterable[FileFacts],
    symbols: Mapping[str, Iterable[SymbolRecord]],
    snapshot_id: str,
) -> CodeGraph:
    facts = sorted(facts, key=lambda item: item.file)
    graph = CodeGraph(snapshot_id)
    by_name: dict[str, SymbolRecord] = {}
    by_id: dict[str, SymbolRecord] = {}
    for records in symbols.values():
        for record in records:
            by_name.setdefault(record.qualified_name, record)
            by_id[record.id] = record
    modules = {item.module for item in facts}
    scripts = {item.file for item in facts if item.language != "python"}
    names = {f"{item.module}.{name}" for item in facts for name in item.defines}
    out: dict[str, list[GraphEdge]] = {}
    nodes: dict[
        str, GraphNode
    ] = {}  # il primo vince: file e simboli prima dei bersagli

    def node(n: GraphNode) -> GraphNode:
        return nodes.setdefault(n.id, n)

    for item in facts:
        node(GraphNode(f"file:{item.file}", NodeKind.FILE, item.file, item.file))
        node(
            GraphNode(f"module:{item.module}", NodeKind.MODULE, item.module, item.file)
        )
        out.setdefault(f"file:{item.file}", []).append(
            GraphEdge(
                f"file:{item.file}", f"module:{item.module}", "contains", "confirmed"
            )
        )
    for record in by_id.values():
        if record.kind is SymbolKind.MODULE:
            continue
        node_id = f"symbol:{record.qualified_name}"
        node(
            GraphNode(
                node_id,
                NodeKind.SYMBOL,
                record.qualified_name,
                record.file,
                record.start_line,
                record.end_line,
                str(record.kind),
            )
        )
        parent = by_id.get(record.parent_id) if record.parent_id else None
        if parent is not None:
            source = (
                f"module:{parent.qualified_name}"
                if parent.kind is SymbolKind.MODULE
                else f"symbol:{parent.qualified_name}"
            )
            out.setdefault(source, []).append(
                GraphEdge(
                    source,
                    node_id,
                    "defines",
                    "probable" if record.file in scripts else "confirmed",
                    record.file,
                    record.start_line,
                )
            )
    for name in sorted(names):
        node(GraphNode(f"name:{name}", NodeKind.NAME, name))
    edges, _ = resolve_dependencies(facts, symbols)
    for edge in edges:
        target = node(_target_node(edge, modules, by_name, names))
        if edge.kind is DependencyKind.CALL:
            if edge.source not in by_name:
                continue  # chiamante senza simbolo (non accade: le chiamate si raccolgono nelle funzioni)
            source = f"symbol:{edge.source}"
            kind = "calls"
        else:
            source = f"module:{edge.source}"
            kind = "imports"
        out.setdefault(source, []).append(
            GraphEdge(
                source,
                target.id,
                kind,
                str(edge.confidence),
                edge.evidence_location.file,
                edge.evidence_location.line,
            )
        )
    graph.upsert_nodes(nodes[key] for key in sorted(nodes))
    for source in sorted(out):
        graph.replace_edges(source, sorted(set(out[source])))
    return graph


# ── persistenza ──────────────────────────────────────────────────────────────────────


class GraphStore:
    """Fatti per file in SQLite (0600) accanto all'indice; il grafo si ricostruisce dai fatti."""

    def __init__(self, path: Path, *, read_only: bool = False) -> None:
        self.path = Path(path)
        self._read_only = read_only
        if read_only:
            return
        new = not self.path.exists()
        if new:
            os.close(open_private(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL))
        with closing(self._connect()) as conn, conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS files (path TEXT PRIMARY KEY, content_hash TEXT NOT NULL,"
                " version TEXT NOT NULL, symbols TEXT NOT NULL, facts TEXT NOT NULL)"
            )
            conn.execute(
                "CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
            )
            conn.execute(
                "INSERT OR IGNORE INTO meta VALUES ('schema_version', ?)",
                (str(SCHEMA_VERSION),),
            )

    def _connect(self) -> sqlite3.Connection:
        if self._read_only:
            return sqlite3.connect(
                self.path.resolve().as_uri() + "?mode=ro", uri=True, timeout=10
            )
        return sqlite3.connect(self.path, timeout=10, isolation_level="DEFERRED")

    def fresh(self, path: str, content_hash: str) -> bool:
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT content_hash, version FROM files WHERE path = ?", (path,)
            ).fetchone()
        return row == (content_hash, GRAPH_VERSION)

    def apply(
        self,
        updates: Mapping[str, tuple[str, tuple[SymbolRecord, ...], FileFacts]],
        keep: Iterable[str],
    ) -> None:
        """Una transazione: aggiorna i file cambiati e toglie quelli fuori da ``keep``."""
        keep = set(keep)
        with closing(self._connect()) as conn, conn:
            for path, (content_hash, records, facts) in sorted(updates.items()):
                conn.execute(
                    "INSERT OR REPLACE INTO files VALUES (?, ?, ?, ?, ?)",
                    (
                        path,
                        content_hash,
                        GRAPH_VERSION,
                        json.dumps([r.to_json() for r in records], sort_keys=True),
                        json.dumps(facts.to_json(), sort_keys=True),
                    ),
                )
            stored = [row[0] for row in conn.execute("SELECT path FROM files")]
            for path in stored:
                if path not in keep:
                    conn.execute("DELETE FROM files WHERE path = ?", (path,))

    def load(self) -> CodeGraph:
        with closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT path, content_hash, version, symbols, facts FROM files ORDER BY path"
            ).fetchall()
        facts = [FileFacts.from_json(json.loads(row[4])) for row in rows]
        symbols = {
            row[0]: tuple(SymbolRecord.from_json(r) for r in json.loads(row[3]))
            for row in rows
        }
        snapshot = sha256(
            json.dumps(
                [GRAPH_VERSION, [(row[0], row[1], row[2]) for row in rows]]
            ).encode()
        ).hexdigest()[:24]
        return build_graph(facts, symbols, snapshot)

    def broken(self) -> list[str]:
        """File i cui fatti non si sono potuti estrarre (errore di sintassi)."""
        with closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT path, facts FROM files ORDER BY path"
            ).fetchall()
        return [path for path, facts in rows if json.loads(facts).get("status") != "ok"]

    def symbolless(self) -> list[str]:
        """File senza alcun simbolo salvato (nemmeno il modulo): estrazione non riuscita."""
        with closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT path, symbols FROM files ORDER BY path"
            ).fetchall()
        return [path for path, symbols in rows if not json.loads(symbols)]

    def outdated(self) -> bool:
        """Righe scritte da una versione diversa degli estrattori: il grafo va ricostruito."""
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT COUNT(*) FROM files WHERE version != ?", (GRAPH_VERSION,)
            ).fetchone()
        return bool(row[0])

    def file_hashes(self) -> dict[str, str]:
        with closing(self._connect()) as conn:
            return dict(conn.execute("SELECT path, content_hash FROM files").fetchall())
