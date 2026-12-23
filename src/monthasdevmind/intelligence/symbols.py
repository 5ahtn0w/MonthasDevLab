"""F013 — estrazione statica dei simboli con posizioni sorgente.

Python via ``ast``: modulo, classi, funzioni, funzioni async e metodi, con nome qualificato
dallo scope lessicale (``pkg.mod.Classe.metodo``, ``pkg.mod.f.<locals>.g`` come ``__qualname__``),
firma ricostruita con ``ast.unparse`` (annotazioni e default non vengono valutati) e decoratori.
Il codice analizzato non viene mai importato né eseguito.

Convenzioni documentate:
- ``file`` è il percorso relativo POSIX dentro il repository;
- le righe sono 1-based e inclusive; ``start_line`` comprende i decoratori;
- l'ID è deterministico: SHA-256 di file, tipo, nome qualificato e riga iniziale (24 hex);
- l'ordine è per (riga iniziale, nome qualificato), il modulo per primo;
- un errore di sintassi dà ``status=syntax_error``, zero simboli e una diagnostica con
  riga e colonna, senza riportare il contenuto del file.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from enum import StrEnum
from hashlib import sha256
from pathlib import PurePosixPath
from typing import Any, Protocol

__all__ = [
    "SCHEMA_VERSION",
    "ExtractionStatus",
    "PythonSymbolExtractor",
    "SymbolDiagnostic",
    "SymbolExtraction",
    "SymbolExtractor",
    "SymbolKind",
    "SymbolRecord",
    "extract_symbols",
    "extractor_for",
    "python_module_name",
]

SCHEMA_VERSION = 1


class SymbolKind(StrEnum):
    MODULE = "module"
    CLASS = "class"
    FUNCTION = "function"
    ASYNC_FUNCTION = "async_function"
    METHOD = "method"
    ASYNC_METHOD = "async_method"


class ExtractionStatus(StrEnum):
    OK = "ok"
    SYNTAX_ERROR = "syntax_error"
    UNSUPPORTED = "unsupported"


@dataclass(frozen=True, slots=True)
class SymbolRecord:
    id: str
    qualified_name: str
    kind: SymbolKind
    file: str
    start_line: int
    end_line: int
    signature: str | None
    parent_id: str | None
    decorators: tuple[str, ...]

    def to_json(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "qualified_name": self.qualified_name,
            "kind": str(self.kind),
            "file": self.file,
            "start_line": self.start_line,
            "end_line": self.end_line,
            "signature": self.signature,
            "parent_id": self.parent_id,
            "decorators": list(self.decorators),
        }

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> SymbolRecord:
        return cls(
            id=data["id"],
            qualified_name=data["qualified_name"],
            kind=SymbolKind(data["kind"]),
            file=data["file"],
            start_line=int(data["start_line"]),
            end_line=int(data["end_line"]),
            signature=data["signature"],
            parent_id=data["parent_id"],
            decorators=tuple(data["decorators"]),
        )


@dataclass(frozen=True, slots=True)
class SymbolDiagnostic:
    """Diagnostica strutturata: posizione e codice, mai il testo sorgente."""

    code: str
    line: int | None
    column: int | None


@dataclass(frozen=True, slots=True)
class SymbolExtraction:
    file: str
    language: str | None
    extractor: str | None
    status: ExtractionStatus
    symbols: tuple[SymbolRecord, ...]
    diagnostic: SymbolDiagnostic | None = None

    @property
    def complete(self) -> bool:
        return self.status is ExtractionStatus.OK


class SymbolExtractor(Protocol):
    """Adapter per un linguaggio: ``extract`` non importa né esegue il codice."""

    language: str
    version: str

    def extract(self, text: str, file: str) -> SymbolExtraction: ...


def python_module_name(file: str) -> str:
    """Nome di modulo da percorso: layout ``src/`` tolto, ``__init__`` = package."""
    parts = list(PurePosixPath(file).with_suffix("").parts)
    if len(parts) > 1 and parts[0] == "src":
        parts = parts[1:]
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts) or "__main__"


def _symbol_id(
    file: str, kind: SymbolKind, qualified_name: str, start_line: int
) -> str:
    key = "\x00".join((file, str(kind), qualified_name, str(start_line)))
    return sha256(key.encode("utf-8")).hexdigest()[:24]


def _signature(node: ast.AST) -> str | None:
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
        text = f"({ast.unparse(node.args)})"
        return text + (f" -> {ast.unparse(node.returns)}" if node.returns else "")
    if isinstance(node, ast.ClassDef):
        parts = [ast.unparse(base) for base in node.bases]
        parts += [ast.unparse(keyword) for keyword in node.keywords]
        return f"({', '.join(parts)})" if parts else None
    return None


class PythonSymbolExtractor:
    language = "python"
    version = "python-ast-1"

    def extract(self, text: str, file: str) -> SymbolExtraction:
        try:
            tree = ast.parse(text, filename="<analizzato>", type_comments=False)
        except SyntaxError as error:
            return self._failed(file, "syntax_error", error.lineno, error.offset)
        except (ValueError, RecursionError, MemoryError):
            return self._failed(file, "unparsable_source", None, None)
        module = python_module_name(file)
        lines = max(1, text.count("\n") + (0 if text.endswith("\n") else 1))
        module_id = _symbol_id(file, SymbolKind.MODULE, module, 1)
        records = [
            SymbolRecord(
                module_id, module, SymbolKind.MODULE, file, 1, lines, None, None, ()
            )
        ]
        try:
            self._walk(tree.body, module, module_id, False, file, records)
        except RecursionError:
            return self._failed(file, "nesting_too_deep", None, None)
        records.sort(key=lambda record: (record.start_line, record.qualified_name))
        return SymbolExtraction(
            file, self.language, self.version, ExtractionStatus.OK, tuple(records)
        )

    def _failed(self, file: str, code: str, line, column) -> SymbolExtraction:
        return SymbolExtraction(
            file,
            self.language,
            self.version,
            ExtractionStatus.SYNTAX_ERROR,
            (),
            SymbolDiagnostic(code, line, column),
        )

    def _walk(
        self, body, scope: str, parent_id: str, in_class: bool, file: str, out: list
    ) -> None:
        for node in body:
            if isinstance(node, ast.ClassDef):
                kind = SymbolKind.CLASS
            elif isinstance(node, ast.AsyncFunctionDef):
                kind = (
                    SymbolKind.ASYNC_METHOD if in_class else SymbolKind.ASYNC_FUNCTION
                )
            elif isinstance(node, ast.FunctionDef):
                kind = SymbolKind.METHOD if in_class else SymbolKind.FUNCTION
            else:
                # Definizioni dentro if/try/with a livello di modulo o classe restano nello scope.
                for child in _nested_bodies(node):
                    self._walk(child, scope, parent_id, in_class, file, out)
                continue
            qualified = f"{scope}.{node.name}"
            start = min([node.lineno] + [item.lineno for item in node.decorator_list])
            symbol_id = _symbol_id(file, kind, qualified, start)
            out.append(
                SymbolRecord(
                    symbol_id,
                    qualified,
                    kind,
                    file,
                    start,
                    node.end_lineno or node.lineno,
                    _signature(node),
                    parent_id,
                    tuple(ast.unparse(item) for item in node.decorator_list),
                )
            )
            if kind is SymbolKind.CLASS:
                self._walk(node.body, qualified, symbol_id, True, file, out)
            else:
                self._walk(
                    node.body, f"{qualified}.<locals>", symbol_id, False, file, out
                )


def _nested_bodies(node: ast.AST):
    if isinstance(node, ast.If | ast.For | ast.AsyncFor | ast.While):
        yield node.body
        yield node.orelse
    elif isinstance(node, ast.With | ast.AsyncWith):
        yield node.body
    elif isinstance(node, ast.Try | ast.TryStar):
        yield node.body
        for handler in node.handlers:
            yield handler.body
        yield node.orelse
        yield node.finalbody
    elif isinstance(node, ast.Match):
        for case in node.cases:
            yield case.body


_EXTRACTORS: dict[str, SymbolExtractor] = {
    ".py": PythonSymbolExtractor(),
    ".pyi": PythonSymbolExtractor(),
}


def _register_scripts() -> None:
    from monthasdevmind.intelligence.javascript import JS_SUFFIXES, JsSymbolExtractor

    by_language = {lang: JsSymbolExtractor(lang) for lang in set(JS_SUFFIXES.values())}
    for suffix, language in JS_SUFFIXES.items():
        _EXTRACTORS.setdefault(suffix, by_language[language])


def extractor_for(file: str) -> SymbolExtractor | None:
    if ".js" not in _EXTRACTORS:
        _register_scripts()
    return _EXTRACTORS.get(PurePosixPath(file).suffix.lower())


def extract_symbols(text: str, file: str) -> SymbolExtraction:
    """Simboli di un file già ammesso dalla policy (F004); linguaggio dal suffisso."""
    extractor = extractor_for(file)
    if extractor is None:
        return SymbolExtraction(file, None, None, ExtractionStatus.UNSUPPORTED, ())
    return extractor.extract(text, file)
