"""Contratti di dominio e adapter per il chunking strutturale F007."""

import os
import re
from dataclasses import asdict, dataclass
from enum import StrEnum
from pathlib import Path, PurePosixPath
from typing import Any, ClassVar, Literal, Protocol

from monthasdevmind.knowledge.chunking.text import (
    MAX_CHUNKS,
    MAX_INPUT_CHARS,
    MAX_OUTPUT_CHARS,
    Chunk,
    ChunkingError,
    ChunkingLimitError,
    _is_valid_boundary,
    _relative_source,
    _validate_source_file,
)
from monthasdevmind.knowledge.policy import ConfigurationError, FileAccessPolicy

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


class PythonAstChunker:
    """Contratto Python V1; il parsing non fa parte della fase 2A."""

    def __init__(self) -> None:
        pass

    @property
    def language(self) -> str:
        return "python"

    def parse(self, text: str, /) -> tuple[ParsedSymbol, ...]:
        _validate_text(text)
        _require_ast_budget(text)
        raise NotImplementedError("parsing AST non disponibile in fase 2A")


class CodeAwareChunker:
    """Confine pubblico F007; composizione, fallback e lettura sono rinviati."""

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
        if _select_language(source_file, language) is None:
            raise NotImplementedError("fallback per linguaggio non supportato rinviato")
        _require_ast_budget(text)
        raise NotImplementedError("composizione strutturale non disponibile in fase 2A")

    def chunk_file(
        self, path: Path, *, language: str | None = None
    ) -> CodeChunkingResult:
        if self._policy is None:
            raise ConfigurationError(
                "chunk_file richiede una FileAccessPolicy esplicita"
            )
        if not isinstance(path, Path):
            raise TypeError("path deve essere un pathlib.Path")
        root = Path(os.path.abspath(self._policy.config.root))
        source_file = _relative_source(root, path)
        if source_file is None:
            raise ValueError(
                "path non relativo alla radice autorizzata o non normalizzato"
            )
        _validate_source_file(source_file)
        _select_language(source_file, language)
        raise NotImplementedError("lettura dei file non disponibile in fase 2A")
