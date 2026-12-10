"""Contratti di dominio e adapter per il chunking strutturale F007."""

import ast
import os
import re
import tokenize
import warnings
from bisect import bisect_left, bisect_right
from collections.abc import Callable, Iterable, Iterator
from dataclasses import asdict, dataclass
from enum import StrEnum
from io import StringIO
from pathlib import Path, PurePosixPath
from typing import Any, ClassVar, Literal, Protocol

from monthasdevmind.knowledge.chunking.text import (
    MAX_CHUNKS,
    MAX_INPUT_CHARS,
    MAX_OUTPUT_CHARS,
    Chunk,
    ChunkingError,
    ChunkingLimitError,
    ChunkSourceError,
    TextChunker,
    _build_chunk,
    _is_valid_boundary,
    _read_protected,
    _relative_source,
    _select_end,
    _validate_source_file,
)
from monthasdevmind.knowledge.policy import (
    AccessDeniedError,
    ConfigurationError,
    FileAccessPolicy,
    PolicyDecision,
    ReasonCode,
)
from monthasdevmind.knowledge.reader import ContentReader

MAX_AST_INPUT_CHARS = 262_144
MAX_AST_NODES = 32_768
MAX_AST_DEPTH = 128

_INVALID_SOURCE = re.compile(r"[\x00\ud800-\udfff]")
_NEWLINE = re.compile(r"\r\n|[\r\n]")


class CodeChunkingError(ChunkingError):
    """Errore F007 con una categoria stabile, senza dati della sorgente."""

    _allowed_categories: ClassVar[frozenset[str]] = frozenset(
        {
            "invalid_syntax",
            "parser_unavailable",
            "ast_input_too_large",
            "ast_node_limit",
            "ast_depth_limit",
            "ast_resource_exhausted",
            "invalid_source",
            "invalid_coordinates",
            "parser_error",
        }
    )


class SymbolKind(StrEnum):
    FUNCTION = "function"
    ASYNC_FUNCTION = "async_function"
    CLASS = "class"
    METHOD = "method"
    ASYNC_METHOD = "async_method"


class ChunkStrategy(StrEnum):
    PYTHON_AST = "python_ast"
    TEXT_FALLBACK = "text_fallback"


class FallbackReason(StrEnum):
    INVALID_SYNTAX = "invalid_syntax"
    UNSUPPORTED_LANGUAGE = "unsupported_language"
    PARSER_UNAVAILABLE = "parser_unavailable"


def _require_int(value: object, minimum: int, field: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{field} deve essere int")
    if value < minimum:
        raise ValueError(f"{field} fuori intervallo")


def _validate_lines(start: int, end: int) -> None:
    _require_int(start, 1, "start_line")
    _require_int(end, start, "end_line")


@dataclass(frozen=True, slots=True)
class SourceSpan:
    """Offset assoluti semiaperti in code point e righe inclusive da 1."""

    start_offset: int
    end_offset: int
    start_line: int
    end_line: int

    def __post_init__(self) -> None:
        _require_int(self.start_offset, 0, "start_offset")
        _require_int(self.end_offset, self.start_offset + 1, "end_offset")
        _validate_lines(self.start_line, self.end_line)
        if (
            self.start_line > self.start_offset + 1
            or self.end_line - self.start_line >= self.end_offset - self.start_offset
        ):
            raise ValueError("righe incompatibili con gli offset")


@dataclass(frozen=True, slots=True)
class ParsedSymbol:
    """Metadati del simbolo, con riferimento al genitore per indice."""

    symbol_name: str
    symbol_kind: SymbolKind
    parent_index: int | None
    span: SourceSpan
    header_end_offset: int
    docstring_span: SourceSpan | None

    def __post_init__(self) -> None:
        if not isinstance(self.symbol_name, str):
            raise TypeError("symbol_name deve essere str")
        if not self.symbol_name.isidentifier():
            raise ValueError("symbol_name non valido")
        if not isinstance(self.symbol_kind, SymbolKind):
            raise TypeError("symbol_kind deve essere SymbolKind")
        if self.parent_index is not None:
            _require_int(self.parent_index, 0, "parent_index")
        if not isinstance(self.span, SourceSpan):
            raise TypeError("span deve essere SourceSpan")
        _require_int(
            self.header_end_offset, self.span.start_offset + 1, "header_end_offset"
        )
        if self.header_end_offset >= self.span.end_offset:
            raise ValueError("header_end_offset fuori dal simbolo")
        if self.docstring_span is not None:
            if not isinstance(self.docstring_span, SourceSpan):
                raise TypeError("docstring_span deve essere SourceSpan o None")
            doc = self.docstring_span
            if not (
                self.header_end_offset <= doc.start_offset
                and doc.end_offset <= self.span.end_offset
                and self.span.start_line
                <= doc.start_line
                <= doc.end_line
                <= self.span.end_line
            ):
                raise ValueError("docstring_span fuori dal corpo del simbolo")


@dataclass(frozen=True, slots=True)
class CodeChunk:
    """Chunk F006 con coordinate di riga e proprietario strutturale opzionale."""

    chunk: Chunk
    symbol_index: int | None
    start_line: int
    end_line: int

    def __post_init__(self) -> None:
        if not isinstance(self.chunk, Chunk):
            raise TypeError("chunk deve essere Chunk")
        if _INVALID_SOURCE.search(self.chunk.content):
            raise CodeChunkingError("invalid_source")
        if self.symbol_index is not None:
            _require_int(self.symbol_index, 0, "symbol_index")
        _validate_lines(self.start_line, self.end_line)
        if self.end_line != _line_at(
            self.chunk.content, len(self.chunk.content) - 1, self.start_line
        ):
            raise ValueError("righe incompatibili con il contenuto del chunk")


def _line_at(text: str, offset: int, first_line: int) -> int:
    line = first_line
    for match in _NEWLINE.finditer(text):
        if match.end() > offset:
            break
        line += 1
    return line


@dataclass(frozen=True, slots=True)
class CodeChunkingResult:
    """Risultato completo F007; la serializzazione esclude il sorgente."""

    source_file: str
    language: Literal["python"] | None
    strategy: ChunkStrategy
    fallback_reason: FallbackReason | None
    symbols: tuple[ParsedSymbol, ...]
    chunks: tuple[CodeChunk, ...]

    def __post_init__(self) -> None:
        _validate_source_file(self.source_file)
        if self.language is not None:
            if not isinstance(self.language, str):
                raise TypeError("language deve essere str o None")
            if self.language != "python":
                raise ValueError("language non supportato nel risultato")
        if not isinstance(self.strategy, ChunkStrategy):
            raise TypeError("strategy deve essere ChunkStrategy")
        if self.fallback_reason is not None and not isinstance(
            self.fallback_reason, FallbackReason
        ):
            raise TypeError("fallback_reason deve essere FallbackReason o None")
        if not isinstance(self.symbols, tuple) or not all(
            isinstance(symbol, ParsedSymbol) for symbol in self.symbols
        ):
            raise TypeError("symbols deve essere una tupla di ParsedSymbol")
        if not isinstance(self.chunks, tuple) or not all(
            isinstance(item, CodeChunk) for item in self.chunks
        ):
            raise TypeError("chunks deve essere una tupla di CodeChunk")

        structural = self.strategy is ChunkStrategy.PYTHON_AST
        if structural:
            if self.language != "python" or self.fallback_reason is not None:
                raise ValueError("strategia strutturale incoerente")
        elif (
            self.symbols
            or self.fallback_reason is None
            or (self.language is None)
            != (self.fallback_reason is FallbackReason.UNSUPPORTED_LANGUAGE)
        ):
            raise ValueError("fallback incoerente")

        _validate_chunks(self.chunks, self.source_file, structural=structural)
        if structural:
            _validate_ownership(self.symbols, self.chunks)
        elif any(item.symbol_index is not None for item in self.chunks):
            raise ValueError("il fallback non ha proprietari strutturali")

    def to_dict(self) -> dict[str, Any]:
        chunks = []
        for item in self.chunks:
            chunk = item.chunk.to_dict()
            del chunk["content"]
            chunks.append(
                {
                    "symbol_index": item.symbol_index,
                    "start_line": item.start_line,
                    "end_line": item.end_line,
                    "chunk": chunk,
                }
            )
        return {
            "schema_version": 1,
            "source_file": self.source_file,
            "language": self.language,
            "strategy": self.strategy.value,
            "fallback_reason": (
                self.fallback_reason.value if self.fallback_reason is not None else None
            ),
            "symbols": [
                {**asdict(symbol), "symbol_kind": symbol.symbol_kind.value}
                for symbol in self.symbols
            ],
            "chunks": chunks,
        }


def _validate_chunks(
    chunks: tuple[CodeChunk, ...], source_file: str, *, structural: bool
) -> None:
    if len(chunks) > MAX_CHUNKS:
        raise ChunkingLimitError("too_many_chunks")
    if sum(len(item.chunk.content) for item in chunks) > MAX_OUTPUT_CHARS:
        raise ChunkingLimitError("output_too_large")
    if chunks and chunks[-1].chunk.end_offset > MAX_INPUT_CHARS:
        raise ChunkingLimitError("input_too_large")
    if structural and chunks and chunks[-1].chunk.end_offset > MAX_AST_INPUT_CHARS:
        raise CodeChunkingError("ast_input_too_large")

    overlap = None
    for ordinal, item in enumerate(chunks):
        chunk = item.chunk
        if chunk.ordinal != ordinal or chunk.source_file != source_file:
            raise ValueError("ordinale o sorgente del chunk incoerente")
        if ordinal == 0:
            if chunk.start_offset != 0 or item.start_line != 1:
                raise ValueError(
                    "il primo chunk deve iniziare alla radice del sorgente"
                )
            continue
        previous = chunks[ordinal - 1]
        before = previous.chunk
        if not (
            before.start_offset
            < chunk.start_offset
            <= before.end_offset
            < chunk.end_offset
        ):
            raise ValueError("ordine o copertura dei chunk non validi")
        shared = before.end_offset - chunk.start_offset
        if (structural and shared) or (overlap is not None and shared != overlap):
            raise ValueError("overlap dei chunk incoerente")
        overlap = shared
        if shared and before.content[-shared:] != chunk.content[:shared]:
            raise ValueError("contenuto sovrapposto incoerente")
        start = chunk.start_offset - before.start_offset
        if (before.content[start - 1] == "\r" and chunk.content[0] == "\n") or (
            before.content.endswith("\r") and chunk.content[shared] == "\n"
        ):
            raise ValueError("un confine divide CRLF")
        if item.start_line != _line_at(before.content, start, previous.start_line):
            raise ValueError("linea iniziale del chunk incoerente")


def _validate_ownership(
    symbols: tuple[ParsedSymbol, ...], chunks: tuple[CodeChunk, ...]
) -> None:
    active: list[int] = []
    referenced: set[int] = set()
    index = 0
    for item in chunks:
        start, end = item.chunk.start_offset, item.chunk.end_offset
        while index < len(symbols) and symbols[index].span.start_offset == start:
            symbol = symbols[index]
            parent = active[-1] if active else None
            if (
                symbol.parent_index != parent
                or symbol.span.start_line != item.start_line
            ):
                raise ValueError("genitore o linea iniziale del simbolo incoerente")
            inside_class = False
            if parent is not None:
                enclosing = symbols[parent]
                doc = enclosing.docstring_span
                if (
                    symbol.span.end_offset > enclosing.span.end_offset
                    or symbol.span.end_line > enclosing.span.end_line
                    or symbol.span.start_offset < enclosing.header_end_offset
                    or (doc is not None and symbol.span.start_offset < doc.end_offset)
                ):
                    raise ValueError("simbolo annidato fuori dal corpo del genitore")
                inside_class = enclosing.symbol_kind is SymbolKind.CLASS
            if symbol.symbol_kind is not SymbolKind.CLASS and inside_class != (
                symbol.symbol_kind in (SymbolKind.METHOD, SymbolKind.ASYNC_METHOD)
            ):
                raise ValueError("tipo del simbolo incoerente con il genitore")
            active.append(index)
            index += 1
        owner = active[-1] if active else None
        if item.symbol_index != owner or (
            index < len(symbols) and symbols[index].span.start_offset < end
        ):
            raise ValueError("proprietario o ordine dei simboli incoerente")
        if owner is not None:
            symbol = symbols[owner]
            if symbol.span.end_offset < end:
                raise ValueError("il chunk oltrepassa il simbolo")
            _validate_symbol_coordinates(symbol, item)
            referenced.add(owner)
        while active and symbols[active[-1]].span.end_offset == end:
            if symbols[active.pop()].span.end_line != item.end_line:
                raise ValueError("linea finale del simbolo incoerente")
    if active or index != len(symbols) or len(referenced) != len(symbols):
        raise ValueError("copertura dei simboli incompleta")


def _validate_symbol_coordinates(symbol: ParsedSymbol, item: CodeChunk) -> None:
    start = item.chunk.start_offset
    content = item.chunk.content
    if not _is_valid_boundary(content, symbol.header_end_offset - start):
        raise ValueError("header_end_offset divide CRLF")
    if (doc := symbol.docstring_span) is None:
        return
    first, end = doc.start_offset - start, doc.end_offset - start
    if not (_is_valid_boundary(content, first) and _is_valid_boundary(content, end)):
        raise ValueError("docstring_span divide CRLF")
    if (
        0 <= first < len(content)
        and _line_at(content, first, item.start_line) != doc.start_line
    ) or (
        0 < end <= len(content)
        and _line_at(content, end - 1, item.start_line) != doc.end_line
    ):
        raise ValueError("righe della docstring incoerenti")


class LanguageChunker(Protocol):
    """Adapter fidato, senza accessi al filesystem né esecuzione del sorgente."""

    @property
    def language(self) -> str: ...

    def parse(self, text: str, /) -> tuple[ParsedSymbol, ...]: ...


def _validate_text(text: str) -> None:
    if not isinstance(text, str):
        raise TypeError("text deve essere str")
    if len(text) > MAX_INPUT_CHARS:
        raise ChunkingLimitError("input_too_large")
    if _INVALID_SOURCE.search(text):
        raise CodeChunkingError("invalid_source")


def _select_language(
    source_file: str, language: str | None
) -> Literal["python"] | None:
    if language is None:
        return (
            "python" if PurePosixPath(source_file).suffix.casefold() == ".py" else None
        )
    if not isinstance(language, str):
        raise TypeError("language deve essere str o None")
    hint = language.strip().casefold()
    if not hint:
        raise ValueError("language non puo' essere vuoto")
    return "python" if hint == "python" else None


def _require_ast_budget(text: str) -> None:
    if len(text) > MAX_AST_INPUT_CHARS:
        raise CodeChunkingError("ast_input_too_large")


class _SourceIndex:
    """Converte le coordinate della vista di parsing nel sorgente intatto."""

    def __init__(self, text: str) -> None:
        self._text = text
        self._bom = int(text.startswith("\ufeff"))
        self._starts = [0]
        self._ends: list[int] = []
        for newline in _NEWLINE.finditer(text):
            self._ends.append(newline.start())
            self._starts.append(newline.end())
        self._ends.append(len(text))
        self._byte_boundaries: dict[int, list[int] | None] = {}

    def parser_view(self) -> str:
        return _NEWLINE.sub("\n", self._text[self._bom :])

    def line_start(self, line: int) -> int:
        return self._starts[line - 1]

    def line_at(self, offset: int) -> int:
        return bisect_right(self._starts, offset)

    def offset(
        self, line: int | None, column: int | None, *, utf8: bool = False
    ) -> int:
        if (
            type(line) is not int
            or type(column) is not int
            or not 1 <= line <= len(self._starts)
            or column < 0
        ):
            raise CodeChunkingError("invalid_coordinates")
        start = self.line_start(line) + (self._bom if line == 1 else 0)
        end = self._ends[line - 1]
        if utf8:
            if line not in self._byte_boundaries:
                body = self._text[start:end]
                boundaries = None
                if not body.isascii():
                    # I byte iniziali UTF-8 individuano tutti i confini di code point.
                    encoded = body.encode("utf-8")
                    boundaries = [
                        i for i, byte in enumerate(encoded) if byte & 0xC0 != 0x80
                    ]
                    boundaries.append(len(encoded))
                self._byte_boundaries[line] = boundaries
            if (boundaries := self._byte_boundaries[line]) is not None:
                index = bisect_left(boundaries, column)
                if index == len(boundaries) or boundaries[index] != column:
                    raise CodeChunkingError("invalid_coordinates")
                column = index
        if column > end - start:
            raise CodeChunkingError("invalid_coordinates")
        return start + column

    def ast_span(self, node: ast.stmt | ast.expr) -> SourceSpan:
        line = getattr(node, "lineno", None)
        end_line = getattr(node, "end_lineno", None)
        end_column = getattr(node, "end_col_offset", None)
        start = self.offset(line, getattr(node, "col_offset", None), utf8=True)
        end = self.offset(end_line, end_column, utf8=True)
        if end <= start or end_column == 0:
            raise CodeChunkingError("invalid_coordinates")
        return SourceSpan(start, end, line, end_line)


_Definition = ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef


@dataclass(slots=True)
class _DefinitionLocation:
    node: _Definition
    span: SourceSpan
    body_offset: int
    parent_offset: int | None
    decorators: tuple[SourceSpan, ...]
    docstring: SourceSpan | None
    start_line: int = 0
    header_end: int = 0


def _walk_ast(root: ast.AST) -> Iterator[tuple[ast.AST, int]]:
    stack = [iter((root,))]
    while stack:
        node = next(stack[-1], None)
        if node is None:
            stack.pop()
        else:
            yield node, len(stack) - 1
            stack.append(ast.iter_child_nodes(node))


def _definition_locations(
    tree: ast.Module, source: _SourceIndex
) -> dict[int, _DefinitionLocation]:
    definitions: dict[int, _DefinitionLocation] = {}
    parents: list[tuple[int, int]] = []
    for node, depth in _walk_ast(tree):
        while parents and depth <= parents[-1][0]:
            parents.pop()
        if not isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        span = source.ast_span(node)
        first = node.body[0]
        body = source.ast_span(first)
        if (
            span.start_offset in definitions
            or span.start_offset >= body.start_offset
            or body.end_offset > span.end_offset
            or source.ast_span(node.body[-1]).end_offset != span.end_offset
        ):
            raise CodeChunkingError("invalid_coordinates")
        docstring = (
            body
            if isinstance(first, ast.Expr)
            and isinstance(first.value, ast.Constant)
            and isinstance(first.value.value, str)
            else None
        )
        definitions[span.start_offset] = _DefinitionLocation(
            node,
            span,
            body.start_offset,
            parents[-1][1] if parents else None,
            tuple(source.ast_span(decorator) for decorator in node.decorator_list),
            docstring,
        )
        parents.append((depth, span.start_offset))
    return definitions


def _read_definition_headers(
    view: str, source: _SourceIndex, definitions: dict[int, _DefinitionLocation]
) -> None:
    decorator = None
    decorators: list[tuple[int, int, int]] = []
    definition = None
    first_token = True
    brackets = 0
    for token in tokenize.generate_tokens(StringIO(view).readline):
        if token.type == tokenize.NEWLINE:
            if decorator is not None:
                line, start = decorator
                decorators.append((line, start, source.offset(*token.start)))
                decorator = None
            first_token, definition = True, None
            continue
        if token.type in (
            tokenize.NL,
            tokenize.COMMENT,
            tokenize.INDENT,
            tokenize.DEDENT,
            tokenize.ENDMARKER,
        ):
            continue
        if first_token:
            first_token = False
            if token.type == tokenize.OP and token.string == "@":
                decorator = token.start[0], source.offset(*token.start)
                continue
            if token.type == tokenize.NAME and token.string in (
                "def",
                "async",
                "class",
            ):
                definition = definitions.get(source.offset(*token.start))
            if definition is not None:
                if len(decorators) != len(definition.decorators) or any(
                    not start < span.start_offset < span.end_offset <= end
                    for (_, start, end), span in zip(
                        decorators, definition.decorators, strict=True
                    )
                ):
                    raise CodeChunkingError("invalid_coordinates")
                definition.start_line = (
                    decorators[0][0] if decorators else token.start[0]
                )
                brackets = 0
            decorators.clear()
        if definition is None:
            continue
        if source.offset(*token.start) >= definition.body_offset:
            definition = None
        elif token.type == tokenize.OP:
            if token.string in ("(", "[", "{"):
                brackets += 1
            elif token.string in (")", "]", "}"):
                brackets -= 1
            elif token.string == ":" and brackets == 0:
                definition.header_end = source.offset(*token.end)


def _extract_symbols(
    definitions: dict[int, _DefinitionLocation], source: _SourceIndex
) -> tuple[ParsedSymbol, ...]:
    if any(
        not entry.start_line or not entry.header_end for entry in definitions.values()
    ):
        raise CodeChunkingError("invalid_coordinates")
    ordered = sorted(
        definitions.values(),
        key=lambda entry: (entry.start_line, -entry.span.end_offset),
    )
    symbols: list[ParsedSymbol] = []
    active: list[tuple[int, _DefinitionLocation]] = []
    for entry in ordered:
        start = source.line_start(entry.start_line)
        while active and symbols[active[-1][0]].span.end_offset <= start:
            active.pop()
        parent_index, parent = active[-1] if active else (None, None)
        if entry.parent_offset != (
            parent.span.start_offset if parent is not None else None
        ):
            raise CodeChunkingError("invalid_coordinates")
        if parent is not None and (
            start < parent.header_end
            or entry.span.end_offset > parent.span.end_offset
            or (parent.docstring is not None and start < parent.docstring.end_offset)
        ):
            raise CodeChunkingError("invalid_coordinates")
        method = parent is not None and isinstance(parent.node, ast.ClassDef)
        if isinstance(entry.node, ast.ClassDef):
            kind = SymbolKind.CLASS
        elif isinstance(entry.node, ast.AsyncFunctionDef):
            kind = SymbolKind.ASYNC_METHOD if method else SymbolKind.ASYNC_FUNCTION
        else:
            kind = SymbolKind.METHOD if method else SymbolKind.FUNCTION
        span = SourceSpan(
            start, entry.span.end_offset, entry.start_line, entry.span.end_line
        )
        active.append((len(symbols), entry))
        symbols.append(
            ParsedSymbol(
                entry.node.name,
                kind,
                parent_index,
                span,
                entry.header_end,
                entry.docstring,
            )
        )
    return tuple(symbols)


def _parse_python(text: str) -> tuple[ParsedSymbol, ...]:
    source = _SourceIndex(text)
    view = source.parser_view()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        warnings.simplefilter("ignore", DeprecationWarning)
        tree = ast.parse(view, filename="<source>", mode="exec", type_comments=False)
    if not isinstance(tree, ast.Module):
        raise CodeChunkingError("parser_error")
    for count, (_, depth) in enumerate(_walk_ast(tree), 1):
        if depth > MAX_AST_DEPTH:
            raise CodeChunkingError("ast_depth_limit")
        if count > MAX_AST_NODES:
            raise CodeChunkingError("ast_node_limit")
    definitions = _definition_locations(tree, source)
    _read_definition_headers(view, source, definitions)
    return _extract_symbols(definitions, source)


def _syntax_category(detail: object) -> str:
    if not isinstance(detail, str):
        return "parser_error"
    if detail in (
        "too many nested parentheses",
        "too many levels of indentation",
        "too many nested f-strings",
        "f-string: expressions nested too deeply",
    ) or (
        detail.startswith("Exceeds the limit (")
        and " for integer string conversion:" in detail
    ):
        return "ast_resource_exhausted"
    return "invalid_syntax"


class PythonAstChunker:
    """Estrae solo metadati Python, senza eseguire o importare il sorgente."""

    def __init__(self) -> None:
        pass

    @property
    def language(self) -> str:
        return "python"

    def parse(self, text: str, /) -> tuple[ParsedSymbol, ...]:
        _validate_text(text)
        _require_ast_budget(text)
        try:
            return _parse_python(text)
        except CodeChunkingError as error:
            category = error.category
        except SyntaxError as error:
            category = _syntax_category(error.msg)
        except tokenize.TokenError as error:
            category = _syntax_category(error.args[0] if error.args else None)
        except (MemoryError, RecursionError):
            category = "ast_resource_exhausted"
        except Exception:  # noqa: BLE001 - non esporre diagnostica o frame interni
            category = "parser_error"
        del text
        raise CodeChunkingError(category)


def _validate_span(text: str, source: _SourceIndex, span: SourceSpan) -> None:
    if (
        span.end_offset > len(text)
        or not _is_valid_boundary(text, span.start_offset)
        or not _is_valid_boundary(text, span.end_offset)
        or span.start_line != source.line_at(span.start_offset)
        or span.end_line != source.line_at(span.end_offset - 1)
    ):
        raise CodeChunkingError("invalid_coordinates")


def _ownership_intervals(
    text: str, source: _SourceIndex, symbols: tuple[ParsedSymbol, ...]
) -> Iterator[tuple[int, int, int | None]]:
    active: list[int] = []
    cursor = 0
    for index, symbol in enumerate(symbols):
        span = symbol.span
        start, end = span.start_offset, span.end_offset
        _validate_span(text, source, span)
        if (
            start != source.line_start(span.start_line)
            or text[symbol.header_end_offset - 1] != ":"
            or start < cursor
        ):
            raise CodeChunkingError("invalid_coordinates")
        doc = symbol.docstring_span
        if doc is not None:
            _validate_span(text, source, doc)

        while active and symbols[active[-1]].span.end_offset <= start:
            owner = active.pop()
            stop = symbols[owner].span.end_offset
            if cursor < stop:
                yield cursor, stop, owner
            cursor = stop
        owner = active[-1] if active else None
        if symbol.parent_index != owner:
            raise CodeChunkingError("invalid_coordinates")
        parent = symbols[owner] if owner is not None else None
        if parent is not None and (
            end > parent.span.end_offset
            or start < parent.header_end_offset
            or (
                parent.docstring_span is not None
                and start < parent.docstring_span.end_offset
            )
        ):
            raise CodeChunkingError("invalid_coordinates")
        if symbol.symbol_kind is not SymbolKind.CLASS and (
            (parent is not None and parent.symbol_kind is SymbolKind.CLASS)
            != (symbol.symbol_kind in (SymbolKind.METHOD, SymbolKind.ASYNC_METHOD))
        ):
            raise CodeChunkingError("invalid_coordinates")
        if len(active) >= MAX_AST_DEPTH:
            raise CodeChunkingError("ast_depth_limit")
        if cursor < start:
            yield cursor, start, owner
        cursor = start
        active.append(index)

    while active:
        owner = active.pop()
        stop = symbols[owner].span.end_offset
        if cursor < stop:
            yield cursor, stop, owner
        cursor = stop
    if cursor < len(text):
        yield cursor, len(text), None


def _prefer_outside_comments(source: _SourceIndex) -> Callable[[int], bool]:
    starts: list[int] = []
    ends: list[int] = []
    try:
        for token in tokenize.generate_tokens(StringIO(source.parser_view()).readline):
            if token.type == tokenize.COMMENT:
                starts.append(source.offset(*token.start))
                ends.append(source.offset(*token.end))
    except (SyntaxError, tokenize.TokenError) as error:
        detail = error.msg if isinstance(error, SyntaxError) else error.args[0]
        category = _syntax_category(detail)
    else:

        def outside(offset: int) -> bool:
            index = bisect_left(starts, offset) - 1
            return index < 0 or offset >= ends[index]

        return outside
    # Il parsing ha gia' avuto successo: un disaccordo qui non consente fallback.
    raise CodeChunkingError(
        "ast_resource_exhausted"
        if category == "ast_resource_exhausted"
        else "parser_error"
    )


def _minimum_prefix_end(
    text: str, start: int, stop: int, budget: int, symbol: ParsedSymbol
) -> int:
    doc = symbol.docstring_span
    for candidate in (
        doc.end_offset if doc is not None else 0,
        symbol.header_end_offset,
    ):
        if not _is_valid_boundary(text, candidate):
            candidate += 1
        if start < candidate <= min(stop, start + budget):
            return candidate
    return 0


def _structural_plan(
    text: str, source: _SourceIndex, symbols: tuple[ParsedSymbol, ...], chunk_size: int
) -> list[tuple[int, int, int | None]]:
    # Senza overlap il volume finale coincide esattamente con l'ingresso.
    if len(text) > MAX_OUTPUT_CHARS:
        raise ChunkingLimitError("output_too_large")
    plan: list[tuple[int, int, int | None]] = []
    prefer_boundary = None
    for start, stop, owner in _ownership_intervals(text, source, symbols):
        minimum_end = 0
        if owner is not None and start == symbols[owner].span.start_offset:
            minimum_end = _minimum_prefix_end(
                text, start, stop, chunk_size, symbols[owner]
            )
        while start < stop:
            end = stop
            if stop - start > chunk_size:
                if prefer_boundary is None:
                    prefer_boundary = _prefer_outside_comments(source)
                end = _select_end(
                    text,
                    start,
                    chunk_size,
                    0,
                    minimum_end=minimum_end,
                    prefer_boundary=prefer_boundary,
                )
            if len(plan) >= MAX_CHUNKS:
                raise ChunkingLimitError("too_many_chunks")
            plan.append((start, end, owner))
            start, minimum_end = end, 0
    return plan


def _compose_structural(
    text: str, source_file: str, symbols: tuple[ParsedSymbol, ...], chunk_size: int
) -> CodeChunkingResult:
    if type(symbols) is not tuple:
        raise CodeChunkingError("parser_error")
    if len(symbols) > MAX_AST_NODES:
        raise CodeChunkingError("ast_node_limit")
    if not all(isinstance(symbol, ParsedSymbol) for symbol in symbols):
        raise CodeChunkingError("parser_error")
    source = _SourceIndex(text)
    plan = _structural_plan(text, source, symbols, chunk_size)
    chunks = tuple(
        CodeChunk(
            _build_chunk(text, source_file, ordinal, start, end),
            owner,
            source.line_at(start),
            source.line_at(end - 1),
        )
        for ordinal, (start, end, owner) in enumerate(plan)
    )
    return CodeChunkingResult(
        source_file, "python", ChunkStrategy.PYTHON_AST, None, symbols, chunks
    )


def _physical_lines(text: str, offsets: Iterable[int]) -> Iterator[int]:
    newlines = _NEWLINE.finditer(text)
    boundary = next(newlines, None)
    line = 1
    for offset in offsets:
        while boundary is not None and boundary.end() <= offset:
            line += 1
            boundary = next(newlines, None)
        yield line


class CodeAwareChunker:
    """Compone chunk F007 da testo in memoria o da file autorizzati."""

    def __init__(
        self,
        chunk_size: int = 1000,
        overlap: int = 150,
        *,
        policy: FileAccessPolicy | None = None,
        adapter: LanguageChunker | None = None,
    ) -> None:
        _require_int(chunk_size, 2, "chunk_size")
        _require_int(overlap, 0, "overlap")
        if overlap >= chunk_size:
            raise ValueError("overlap deve essere minore di chunk_size")
        if policy is not None and not isinstance(policy, FileAccessPolicy):
            raise TypeError("policy deve essere FileAccessPolicy o None")
        if adapter is None:
            adapter = PythonAstChunker()
        try:
            adapter_language = adapter.language
            has_parse = callable(adapter.parse)
        except AttributeError:
            category = None
            has_parse = False
            adapter_language = None
        except (MemoryError, RecursionError):
            category = "ast_resource_exhausted"
        except Exception:  # noqa: BLE001 - errore di un adapter fidato, non esporre la causa
            category = "parser_error"
        else:
            category = None
        if category is not None:
            raise CodeChunkingError(category)
        if not has_parse or not isinstance(adapter_language, str):
            raise TypeError("adapter deve rispettare LanguageChunker")
        if adapter_language != "python":
            raise ConfigurationError("adapter non Python")

        self._chunk_size = chunk_size
        self._overlap = overlap
        self._policy = policy
        self._adapter = adapter

    def chunk_text(
        self, text: str, source_file: str, *, language: str | None = None
    ) -> CodeChunkingResult:
        _validate_source_file(source_file)
        _validate_text(text)
        selected = _select_language(source_file, language)
        if selected == "python":
            _require_ast_budget(text)
        try:
            return self._compose(text, source_file, selected)
        except ChunkingError as error:
            kind = type(error)
            if kind in (
                CodeChunkingError,
                ChunkingError,
                ChunkingLimitError,
                ChunkSourceError,
            ):
                error_type, category = kind, error.category
            else:
                error_type, category = CodeChunkingError, "parser_error"
        except (MemoryError, RecursionError):
            error_type, category = CodeChunkingError, "ast_resource_exhausted"
        except Exception:  # noqa: BLE001 - non esporre diagnostica o frame interni
            error_type, category = CodeChunkingError, "parser_error"
        del text, source_file
        raise error_type(category)

    def _compose(
        self, text: str, source_file: str, language: Literal["python"] | None
    ) -> CodeChunkingResult:
        if language is None:
            reason = FallbackReason.UNSUPPORTED_LANGUAGE
        else:
            try:
                symbols = self._adapter.parse(text)
            except CodeChunkingError as error:
                if type(error) is not CodeChunkingError or error.category not in (
                    FallbackReason.INVALID_SYNTAX,
                    FallbackReason.PARSER_UNAVAILABLE,
                ):
                    raise
                reason = FallbackReason(error.category)
            else:
                return _compose_structural(text, source_file, symbols, self._chunk_size)

        chunks = TextChunker(self._chunk_size, self._overlap).chunk_text(
            text, source_file
        )
        starts = _physical_lines(text, (chunk.start_offset for chunk in chunks))
        ends = _physical_lines(text, (chunk.end_offset - 1 for chunk in chunks))
        return CodeChunkingResult(
            source_file,
            language,
            ChunkStrategy.TEXT_FALLBACK,
            reason,
            (),
            tuple(
                CodeChunk(chunk, None, start, end)
                for chunk, start, end in zip(chunks, starts, ends, strict=True)
            ),
        )

    def chunk_file(
        self, path: Path, *, language: str | None = None
    ) -> CodeChunkingResult:
        """Legge una volta con F003/F004 e usa il buffer per tutti i percorsi F007."""
        policy = self._policy
        if policy is None:
            raise ConfigurationError(
                "chunk_file richiede una FileAccessPolicy esplicita"
            )
        if not isinstance(path, Path):
            raise TypeError("path deve essere un pathlib.Path")
        root = Path(os.path.abspath(policy.config.root))
        source_file = _relative_source(root, path)
        if source_file is None:
            raise ValueError(
                "path non relativo alla radice autorizzata o non normalizzato"
            )
        _validate_source_file(source_file)
        _select_language(source_file, language)

        try:
            return self.chunk_text(
                _read_protected(ContentReader(policy=policy), root / source_file),
                source_file,
                language=language,
            )
        except AccessDeniedError as error:
            # F004 accetta motivi personalizzati contenenti testo arbitrario.
            reason = error.decision.reason_code
            if not isinstance(reason, ReasonCode) or reason is ReasonCode.ALLOWED:
                reason = ReasonCode.USER_RULE
            failure = AccessDeniedError(PolicyDecision(False, reason))
        except ChunkingError as error:
            failure = type(error)(error.category)
        del path, root, policy
        raise failure
