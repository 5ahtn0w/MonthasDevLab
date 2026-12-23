"""F014 — dipendenze statiche Python: import, import relativi e chiamate risolvibili localmente.

Due tempi:
1. ``collect_python_facts`` legge UN file e ne estrae i fatti grezzi (import, chiamate,
   import dinamici), senza sapere nulla del resto del repository: sono stabili finché il
   file non cambia e si possono salvare per l'indicizzazione incrementale.
2. ``resolve_dependencies`` risolve i fatti di TUTTI i file contro l'indice dei moduli e
   dei simboli e produce gli archi. Rifarla da capo a ogni giro garantisce che un file
   modificato non lasci archi vecchi negli altri.

Confidenza (mai promuovere un'euristica a conferma):
- ``confirmed``: modulo interno trovato, modulo della libreria standard, chiamata a un nome
  legato staticamente nello scope di modulo (def/class/import) e non oscurato nella funzione;
- ``probable``: pacchetto di terze parti, ``self.metodo()`` con il metodo nella classe;
- ``unresolved``: modulo interno o relativo che non esiste, nome importato che non c'è.
Gli import dinamici (``importlib.import_module``, ``__import__``) e ``import *`` danno una
diagnostica, mai un'esecuzione. Gli import sotto ``TYPE_CHECKING`` restano archi con
``type_checking=True``; con ``ignore_type_checking`` si escludono.
"""

from __future__ import annotations

import ast
import sys
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from monthasdevmind.intelligence.symbols import (
    SymbolKind,
    SymbolRecord,
    python_module_name,
)

__all__ = [
    "Confidence",
    "DependencyAnalyzer",
    "DependencyCategory",
    "DependencyDiagnostic",
    "DependencyEdge",
    "DependencyKind",
    "EvidenceLocation",
    "FileFacts",
    "PythonDependencyAnalyzer",
    "collect_facts",
    "collect_python_facts",
    "resolve_dependencies",
]

FACTS_VERSION = "deps-2"


class DependencyKind(StrEnum):
    IMPORT = "import"
    FROM_IMPORT = "from_import"
    RELATIVE_IMPORT = "relative_import"
    CALL = "call"


class Confidence(StrEnum):
    CONFIRMED = "confirmed"
    PROBABLE = "probable"
    UNRESOLVED = "unresolved"


class DependencyCategory(StrEnum):
    INTERNAL = "internal"
    STDLIB = "stdlib"
    THIRD_PARTY = "third_party"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True, order=True)
class EvidenceLocation:
    file: str
    line: int
    column: int


@dataclass(frozen=True, slots=True)
class DependencyEdge:
    source: str
    target: str
    kind: DependencyKind
    confidence: Confidence
    evidence_location: EvidenceLocation
    is_external: bool
    category: DependencyCategory
    type_checking: bool = False

    @property
    def key(self) -> tuple:
        return (self.source, self.target, str(self.kind), self.evidence_location)

    def to_json(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "target": self.target,
            "kind": str(self.kind),
            "confidence": str(self.confidence),
            "evidence": {
                "file": self.evidence_location.file,
                "line": self.evidence_location.line,
                "column": self.evidence_location.column,
            },
            "is_external": self.is_external,
            "category": str(self.category),
            "type_checking": self.type_checking,
        }


@dataclass(frozen=True, slots=True, order=True)
class DependencyDiagnostic:
    file: str
    line: int | None
    column: int | None
    code: str
    detail: str = ""


@dataclass(slots=True)
class FileFacts:
    """Fatti grezzi di un file, serializzabili (JSON) e indipendenti dal resto del repo."""

    file: str
    module: str
    is_package: bool
    status: str  # ok | syntax_error
    imports: list[dict[str, Any]] = field(default_factory=list)
    calls: list[dict[str, Any]] = field(default_factory=list)
    dynamic: list[list[int]] = field(default_factory=list)
    defines: list[str] = field(
        default_factory=list
    )  # nomi assegnati a livello di modulo
    language: str = "python"
    default_export: str = ""  # JS/TS: nome esportato come default

    def to_json(self) -> dict[str, Any]:
        return {
            "version": FACTS_VERSION,
            "file": self.file,
            "module": self.module,
            "is_package": self.is_package,
            "status": self.status,
            "imports": self.imports,
            "calls": self.calls,
            "dynamic": self.dynamic,
            "defines": self.defines,
            "language": self.language,
            "default_export": self.default_export,
        }

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> FileFacts:
        return cls(
            data["file"],
            data["module"],
            data["is_package"],
            data["status"],
            list(data["imports"]),
            list(data["calls"]),
            [list(item) for item in data["dynamic"]],
            list(data.get("defines", [])),
            data.get("language", "python"),
            data.get("default_export", ""),
        )


# ── 1. raccolta per file ─────────────────────────────────────────────────────────────


def _is_type_checking(test: ast.expr) -> bool:
    return (isinstance(test, ast.Name) and test.id == "TYPE_CHECKING") or (
        isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING"
    )


def _bound_locally(function: ast.FunctionDef | ast.AsyncFunctionDef) -> set[str]:
    """Nomi legati dentro la funzione (parametri, assegnamenti, import, def): oscurano il modulo."""
    names = {arg.arg for arg in ast.walk(function.args) if isinstance(arg, ast.arg)}
    for node in ast.walk(function):
        if node is function:
            continue
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store | ast.Del):
            names.add(node.id)
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            names.add(node.name)
        elif isinstance(node, ast.alias):
            names.add((node.asname or node.name).split(".")[0])
        elif isinstance(node, ast.Global | ast.Nonlocal):
            names.difference_update(node.names)
    return names


class _Collector(ast.NodeVisitor):
    def __init__(self, facts: FileFacts) -> None:
        self.facts = facts
        self.scope: list[str] = [facts.module]
        self.kinds: list[str] = ["module"]
        self.shadowed: list[set[str]] = [set()]
        self.type_checking = 0

    def visit_If(self, node: ast.If) -> None:
        if _is_type_checking(node.test):
            self.type_checking += 1
            for child in node.body:
                self.visit(child)
            self.type_checking -= 1
            for child in node.orelse:
                self.visit(child)
        else:
            self.generic_visit(node)

    def _defines(self, targets) -> None:
        if self.kinds[-1] != "module":
            return
        for target in targets:
            for node in ast.walk(target):
                if isinstance(node, ast.Name) and node.id not in self.facts.defines:
                    self.facts.defines.append(node.id)

    def visit_Assign(self, node: ast.Assign) -> None:
        self._defines(node.targets)
        self.generic_visit(node)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        self._defines([node.target])
        self.generic_visit(node)

    def visit_TypeAlias(self, node: ast.TypeAlias) -> None:
        self._defines([node.name])
        self.generic_visit(node)

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            self.facts.imports.append(
                {
                    "kind": "import",
                    "module": alias.name,
                    "name": None,
                    "asname": alias.asname,
                    "level": 0,
                    "line": node.lineno,
                    "column": node.col_offset,
                    "type_checking": bool(self.type_checking),
                    "scope": self.kinds[-1],
                }
            )

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        for alias in node.names:
            self.facts.imports.append(
                {
                    "kind": "from_import",
                    "module": node.module or "",
                    "name": alias.name,
                    "asname": alias.asname,
                    "level": node.level,
                    "line": node.lineno,
                    "column": node.col_offset,
                    "type_checking": bool(self.type_checking),
                    "scope": self.kinds[-1],
                }
            )

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        for item in [*node.decorator_list, *node.bases, *node.keywords]:
            self.visit(item)
        self.scope.append(self._child(node.name))
        self.kinds.append("class")
        self.shadowed.append(self.shadowed[-1])
        for child in node.body:
            self.visit(child)
        self.scope.pop()
        self.kinds.pop()
        self.shadowed.pop()

    def _function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        for item in node.decorator_list:
            self.visit(item)
        in_class = self.kinds[-1] == "class"
        self.scope.append(self._child(node.name))
        self.kinds.append("method" if in_class else "function")
        self.shadowed.append(self.shadowed[-1] | _bound_locally(node))
        for child in node.body:
            self.visit(child)
        self.scope.pop()
        self.kinds.pop()
        self.shadowed.pop()

    def _child(self, name: str) -> str:
        # Stesso nome qualificato di F013: dentro una funzione lo scope passa da <locals>.
        if self.kinds[-1] in ("function", "method"):
            return f"{self.scope[-1]}.<locals>.{name}"
        return f"{self.scope[-1]}.{name}"

    visit_FunctionDef = _function
    visit_AsyncFunctionDef = _function

    def visit_Call(self, node: ast.Call) -> None:
        func = node.func
        where = {"line": node.lineno, "column": node.col_offset}
        if (
            isinstance(func, ast.Name)
            and func.id == "__import__"
            or (
                isinstance(func, ast.Attribute)
                and func.attr == "import_module"
                and isinstance(func.value, ast.Name)
                and func.value.id == "importlib"
            )
        ):
            self.facts.dynamic.append([node.lineno, node.col_offset])
        elif self.kinds[-1] in ("function", "method"):
            caller = self.scope[-1]
            if isinstance(func, ast.Name) and func.id not in self.shadowed[-1]:
                self.facts.calls.append(
                    {"caller": caller, "form": "name", "name": func.id, **where}
                )
            elif (
                isinstance(func, ast.Attribute)
                and isinstance(func.value, ast.Name)
                and func.value.id not in self.shadowed[-1] - {"self"}
            ):
                form = (
                    "self"
                    if func.value.id == "self" and self.kinds[-1] == "method"
                    else "attr"
                )
                self.facts.calls.append(
                    {
                        "caller": caller,
                        "form": form,
                        "base": func.value.id,
                        "name": func.attr,
                        **where,
                    }
                )
        self.generic_visit(node)


def collect_python_facts(text: str, file: str) -> FileFacts:
    """Fatti grezzi di un file Python già ammesso (F004). Il codice non viene eseguito."""
    module = python_module_name(file)
    facts = FileFacts(file, module, file.endswith("__init__.py"), "ok")
    try:
        tree = ast.parse(text, filename="<analizzato>")
    except (SyntaxError, ValueError, RecursionError):
        facts.status = "syntax_error"
        return facts
    try:
        _Collector(facts).visit(tree)
    except RecursionError:
        facts.status = "syntax_error"
        facts.imports.clear()
        facts.calls.clear()
    return facts


def collect_facts(text: str, file: str) -> FileFacts:
    """Fatti grezzi per suffisso: Python via ``ast``, JS/TS via l'adapter euristico."""
    from monthasdevmind.intelligence.javascript import collect_js_facts, js_language

    if js_language(file) is not None:
        return collect_js_facts(text, file)
    return collect_python_facts(text, file)


# ── 2. risoluzione su tutto il repository ────────────────────────────────────────────


_STDLIB = frozenset(sys.stdlib_module_names)


@dataclass(frozen=True, slots=True)
class _Index:
    modules: frozenset[str]
    packages: frozenset[str]
    top_level: Mapping[
        str, frozenset[str]
    ]  # modulo -> nomi definiti a livello di modulo
    qualified: frozenset[
        str
    ]  # nomi qualificati dei simboli e dei nomi assegnati di modulo
    methods: Mapping[str, frozenset[str]]  # classe qualificata -> metodi


def _build_index(
    facts: Iterable[FileFacts], symbols: Mapping[str, Iterable[SymbolRecord]]
) -> _Index:
    facts = list(facts)
    top: dict[str, set[str]] = {}
    qualified: set[str] = set()
    methods: dict[str, set[str]] = {}
    by_id: dict[str, SymbolRecord] = {}
    for records in symbols.values():
        for record in records:
            by_id[record.id] = record
            qualified.add(record.qualified_name)
    for record in by_id.values():
        parent = by_id.get(record.parent_id) if record.parent_id else None
        if parent is not None and parent.kind is SymbolKind.MODULE:
            top.setdefault(parent.qualified_name, set()).add(
                record.qualified_name.rsplit(".", 1)[1]
            )
        if parent is not None and parent.kind is SymbolKind.CLASS:
            methods.setdefault(parent.qualified_name, set()).add(
                record.qualified_name.rsplit(".", 1)[1]
            )
    for item in facts:
        for name in item.defines:
            qualified.add(f"{item.module}.{name}")
            top.setdefault(item.module, set()).add(name)
    return _Index(
        frozenset(item.module for item in facts),
        frozenset(item.module for item in facts if item.is_package),
        {module: frozenset(names) for module, names in top.items()},
        frozenset(qualified),
        {cls: frozenset(names) for cls, names in methods.items()},
    )


def _classify(module: str, index: _Index) -> tuple[DependencyCategory, Confidence]:
    if module in index.modules:
        return DependencyCategory.INTERNAL, Confidence.CONFIRMED
    head = module.split(".")[0]
    if any(m == head or m.startswith(head + ".") for m in index.modules):
        return DependencyCategory.INTERNAL, Confidence.UNRESOLVED
    if head in _STDLIB:
        return DependencyCategory.STDLIB, Confidence.CONFIRMED
    return DependencyCategory.THIRD_PARTY, Confidence.PROBABLE


def _relative_base(facts: FileFacts, level: int) -> str | None:
    parts = facts.module.split(".")
    package = parts if facts.is_package else parts[:-1]
    if level - 1 >= len(package):  # oltre il pacchetto di primo livello, come Python
        return None
    return ".".join(package[: len(package) - (level - 1)])


def _absolute_import(item: FileFacts, fact: dict[str, Any]) -> str | None:
    """Modulo assoluto di un ``from … import``; None se relativo oltre la radice."""
    if not fact["level"]:
        return fact["module"]
    base = _relative_base(item, fact["level"])
    if base is None:
        return None
    return ".".join(part for part in (base, fact["module"]) if part)


def _bindings(item: FileFacts, ignore_type_checking: bool) -> dict[str, str]:
    """Nomi legati dagli import a livello di modulo → bersaglio assoluto (non ancora verificato)."""
    bound: dict[str, str] = {}
    for fact in item.imports:
        if fact["scope"] != "module" or (
            fact["type_checking"] and ignore_type_checking
        ):
            continue
        if fact["kind"] == "import":
            target = fact["module"]
            local = fact["asname"] or target.split(".")[0]
            bound[local] = target if fact["asname"] else local
        elif fact["name"] != "*":
            module = _absolute_import(item, fact)
            if module is not None:
                bound[fact["asname"] or fact["name"]] = (
                    f"{module}.{fact['name']}" if module else fact["name"]
                )
    return bound


def _canonical(
    target: str,
    index: _Index,
    bindings: Mapping[str, Mapping[str, str]],
    depth: int = 8,
) -> str | None:
    """Nome interno reale di un bersaglio, seguendo le riesportazioni statiche (``from .x import Y``)."""
    for _ in range(depth):
        if target in index.modules or target in index.qualified:
            return target
        if "." not in target:
            return None
        module, attr = target.rsplit(".", 1)
        nxt = bindings.get(module, {}).get(attr)
        if nxt is None or nxt == target:
            return None
        target = nxt
    return None


def resolve_dependencies(
    facts: Iterable[FileFacts],
    symbols: Mapping[str, Iterable[SymbolRecord]],
    *,
    ignore_type_checking: bool = False,
) -> tuple[list[DependencyEdge], list[DependencyDiagnostic]]:
    """Archi e diagnostiche di tutto il repository, in ordine deterministico e senza doppioni.

    Python e JS/TS si risolvono separatamente, ciascuno col suo indice: un ``os.js`` non
    rende interno ``import os`` e un ``import fs`` di JS non diventa stdlib Python.
    """
    facts = sorted(facts, key=lambda item: item.file)
    scripts = [item for item in facts if item.language != "python"]
    facts = [item for item in facts if item.language == "python"]
    python_files = {item.file for item in facts}
    js_edges, js_diagnostics = _resolve_js(scripts, symbols)
    symbols = {
        file: records for file, records in symbols.items() if file in python_files
    }
    index = _build_index(facts, symbols)
    bindings = {
        item.module: _bindings(item, ignore_type_checking)
        for item in facts
        if item.status == "ok"
    }
    edges: dict[tuple, DependencyEdge] = {}
    diagnostics: set[DependencyDiagnostic] = set()

    def add(
        source, target, kind, confidence, where, category, type_checking=False
    ) -> None:
        edge = DependencyEdge(
            source,
            target,
            kind,
            confidence,
            where,
            category not in (DependencyCategory.INTERNAL,),
            category,
            type_checking,
        )
        edges.setdefault(edge.key, edge)

    for item in facts:
        if item.status != "ok":
            diagnostics.add(DependencyDiagnostic(item.file, None, None, "syntax_error"))
            continue
        for line, column in item.dynamic:
            diagnostics.add(
                DependencyDiagnostic(
                    item.file, line, column, "dynamic_import_unsupported"
                )
            )
        for fact in item.imports:
            if ignore_type_checking and fact["type_checking"]:
                continue
            where = EvidenceLocation(item.file, fact["line"], fact["column"])
            typed = fact["type_checking"]
            if fact["kind"] == "import":
                category, confidence = _classify(fact["module"], index)
                add(
                    item.module,
                    fact["module"],
                    DependencyKind.IMPORT,
                    confidence,
                    where,
                    category,
                    typed,
                )
                continue
            kind = (
                DependencyKind.RELATIVE_IMPORT
                if fact["level"]
                else DependencyKind.FROM_IMPORT
            )
            module = _absolute_import(item, fact)
            if module is None:
                diagnostics.add(
                    DependencyDiagnostic(
                        item.file,
                        fact["line"],
                        fact["column"],
                        "relative_import_beyond_root",
                    )
                )
                continue
            if fact["name"] == "*":
                diagnostics.add(
                    DependencyDiagnostic(
                        item.file, fact["line"], fact["column"], "star_import", module
                    )
                )
                category, confidence = _classify(module, index)
                add(item.module, module, kind, confidence, where, category, typed)
                continue
            wanted = f"{module}.{fact['name']}" if module else fact["name"]
            real = _canonical(wanted, index, bindings)
            if real is not None:
                add(
                    item.module,
                    real,
                    kind,
                    Confidence.CONFIRMED,
                    where,
                    DependencyCategory.INTERNAL,
                    typed,
                )
                continue
            category, confidence = _classify(module, index)
            if category is DependencyCategory.INTERNAL:
                confidence = Confidence.UNRESOLVED  # modulo interno senza quel nome
            add(item.module, wanted, kind, confidence, where, category, typed)
        bound = bindings[item.module]
        own = index.top_level.get(item.module, frozenset())
        for call in item.calls:
            where = EvidenceLocation(item.file, call["line"], call["column"])
            target, confidence = None, Confidence.CONFIRMED
            if call["form"] == "name":
                if call["name"] in own:
                    target = f"{item.module}.{call['name']}"
                elif call["name"] in bound:
                    target = _canonical(bound[call["name"]], index, bindings)
            elif call["form"] == "attr" and call["base"] in bound:
                base = _canonical(bound[call["base"]], index, bindings)
                if base in index.modules:
                    target = _canonical(f"{base}.{call['name']}", index, bindings)
            elif call["form"] == "self":
                cls = call["caller"].rsplit(".", 1)[0]
                if call["name"] in index.methods.get(cls, frozenset()):
                    target, confidence = f"{cls}.{call['name']}", Confidence.PROBABLE
            if target is not None and target not in index.modules:
                add(
                    call["caller"],
                    target,
                    DependencyKind.CALL,
                    confidence,
                    where,
                    DependencyCategory.INTERNAL,
                )
    for edge in js_edges:
        edges.setdefault(edge.key, edge)
    diagnostics.update(js_diagnostics)
    ordered = sorted(
        edges.values(),
        key=lambda edge: (
            edge.evidence_location,
            edge.source,
            edge.target,
            str(edge.kind),
        ),
    )
    return ordered, sorted(
        diagnostics,
        key=lambda d: (d.file, d.line or 0, d.column or 0, d.code, d.detail),
    )


def _resolve_js(
    facts: list[FileFacts], symbols: Mapping[str, Iterable[SymbolRecord]]
) -> tuple[list[DependencyEdge], set[DependencyDiagnostic]]:
    """Import JS/TS: archi al massimo ``probable`` (l'estrazione è euristica)."""
    from monthasdevmind.intelligence.javascript import resolve_js_specifier

    files = frozenset(item.file for item in facts)
    qualified = {
        record.qualified_name
        for file, records in symbols.items()
        if file in files
        for record in records
    }
    defaults = {item.file: item.default_export for item in facts if item.default_export}
    categories = {
        "internal": DependencyCategory.INTERNAL,
        "unresolved": DependencyCategory.INTERNAL,
        "stdlib": DependencyCategory.STDLIB,
        "third_party": DependencyCategory.THIRD_PARTY,
        "unknown": DependencyCategory.UNKNOWN,
    }
    edges: list[DependencyEdge] = []
    diagnostics: set[DependencyDiagnostic] = set()
    for item in facts:
        for line, column in item.dynamic:
            diagnostics.add(
                DependencyDiagnostic(
                    item.file, line, column, "dynamic_import_unsupported"
                )
            )
        for fact in item.imports:
            where = EvidenceLocation(item.file, fact["line"], fact["column"])
            status, target = resolve_js_specifier(item.file, fact["spec"], files)
            if status == "beyond_root":
                diagnostics.add(
                    DependencyDiagnostic(
                        item.file,
                        fact["line"],
                        fact["column"],
                        "relative_import_beyond_root",
                    )
                )
                continue
            category = categories[status]
            confidence = Confidence.PROBABLE
            if status == "unresolved":
                confidence = Confidence.UNRESOLVED
                diagnostics.add(
                    DependencyDiagnostic(
                        item.file,
                        fact["line"],
                        fact["column"],
                        "js_import_unresolved",
                        target,
                    )
                )
            elif status in ("unknown",):
                confidence = Confidence.UNRESOLVED
            names = [n for n in fact["names"] if n[0] != "*"]
            kind = DependencyKind.FROM_IMPORT if names else DependencyKind.IMPORT
            hits = []
            if status == "internal":
                for imported, _local in names:
                    name = defaults.get(target) if imported == "default" else imported
                    if name and f"{target}.{name}" in qualified:
                        hits.append(f"{target}.{name}")
            for real in hits or [target]:
                edges.append(
                    DependencyEdge(
                        item.file,
                        real,
                        kind,
                        confidence,
                        where,
                        category is not DependencyCategory.INTERNAL,
                        category,
                        bool(fact["type_only"]),
                    )
                )
    return edges, diagnostics


class DependencyAnalyzer:
    """Interfaccia comune: analizza un insieme di file (testo per percorso relativo)."""

    def analyze(
        self, sources: Mapping[str, str]
    ) -> tuple[list[DependencyEdge], list[DependencyDiagnostic]]:
        raise NotImplementedError


class PythonDependencyAnalyzer(DependencyAnalyzer):
    def __init__(self, *, ignore_type_checking: bool = False) -> None:
        self.ignore_type_checking = ignore_type_checking

    def analyze(
        self, sources: Mapping[str, str]
    ) -> tuple[list[DependencyEdge], list[DependencyDiagnostic]]:
        from monthasdevmind.intelligence.symbols import extract_symbols

        facts = [collect_python_facts(text, file) for file, text in sources.items()]
        symbols = {
            file: extract_symbols(text, file).symbols for file, text in sources.items()
        }
        return resolve_dependencies(
            facts, symbols, ignore_type_checking=self.ignore_type_checking
        )
