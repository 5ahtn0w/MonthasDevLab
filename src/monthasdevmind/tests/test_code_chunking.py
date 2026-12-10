import json
from dataclasses import FrozenInstanceError, replace
from pathlib import Path

import pytest

from monthasdevmind.knowledge.chunking.code import (
    MAX_AST_INPUT_CHARS,
    ChunkStrategy,
    CodeAwareChunker,
    CodeChunk,
    CodeChunkingError,
    CodeChunkingResult,
    FallbackReason,
    LanguageChunker,
    ParsedSymbol,
    PythonAstChunker,
    SourceSpan,
    SymbolKind,
)
from monthasdevmind.knowledge.chunking.text import (
    MAX_INPUT_CHARS,
    ChunkingError,
    ChunkingLimitError,
    TextChunker,
    _build_chunk,
)
from monthasdevmind.knowledge.policy import (
    ConfigurationError,
    FileAccessPolicy,
    PolicyConfig,
)


@pytest.fixture
def structural_result() -> CodeChunkingResult:
    parts = (
        "\ufeff# modulo\r\n",
        "class A:\r\n",
        "    def f(self):\r\n        'è riservato'",
    )
    source = "".join(parts)
    starts = (0, len(parts[0]), len(parts[0]) + len(parts[1]), len(source))
    child_start = starts[2]
    doc_start = source.index("'")
    symbols = (
        ParsedSymbol(
            "A",
            SymbolKind.CLASS,
            None,
            SourceSpan(starts[1], len(source), 2, 4),
            source.index(":") + 1,
            None,
        ),
        ParsedSymbol(
            "f",
            SymbolKind.METHOD,
            0,
            SourceSpan(child_start, len(source), 3, 4),
            source.index(":", child_start) + 1,
            SourceSpan(doc_start, len(source), 4, 4),
        ),
    )
    chunks = tuple(
        CodeChunk(
            _build_chunk(source, "pkg/mod.py", ordinal, start, end), owner, first, last
        )
        for ordinal, (start, end, owner, first, last) in enumerate(
            zip(
                starts[:-1], starts[1:], (None, 0, 1), (1, 2, 3), (1, 2, 4), strict=True
            )
        )
    )
    return CodeChunkingResult(
        "pkg/mod.py", "python", ChunkStrategy.PYTHON_AST, None, symbols, chunks
    )


def test_structural_metadata_is_immutable_and_serializes_without_source(
    structural_result: CodeChunkingResult,
) -> None:
    result = structural_result
    with pytest.raises(FrozenInstanceError):
        result.symbols[1].parent_index = None

    payload = result.to_dict()
    assert set(payload) == {
        "schema_version",
        "source_file",
        "language",
        "strategy",
        "fallback_reason",
        "symbols",
        "chunks",
    }
    assert (
        payload["schema_version"],
        payload["strategy"],
        payload["fallback_reason"],
    ) == (
        1,
        "python_ast",
        None,
    )
    child = result.symbols[1]
    assert payload["symbols"][1] == {
        "symbol_name": "f",
        "symbol_kind": "method",
        "parent_index": 0,
        "span": {
            "start_offset": child.span.start_offset,
            "end_offset": child.span.end_offset,
            "start_line": 3,
            "end_line": 4,
        },
        "header_end_offset": child.header_end_offset,
        "docstring_span": {
            "start_offset": child.docstring_span.start_offset,
            "end_offset": child.span.end_offset,
            "start_line": 4,
            "end_line": 4,
        },
    }
    f006 = result.chunks[2].chunk
    expected_chunk = f006.to_dict()
    assert expected_chunk.pop("content").endswith("'è riservato'")
    assert payload["chunks"][2] == {
        "symbol_index": 1,
        "start_line": 3,
        "end_line": 4,
        "chunk": expected_chunk,
    }
    assert json.loads(json.dumps(payload)) == payload
    assert "riservato" not in repr(result)
    assert "riservato" not in json.dumps(payload)


def test_result_rejects_bad_order_parent_and_owner(
    structural_result: CodeChunkingResult,
) -> None:
    result = structural_result
    parent, child = result.symbols
    first, second, third = result.chunks
    with pytest.raises(ValueError, match="ordine|genitore"):
        replace(result, symbols=(child, parent))
    with pytest.raises(ValueError, match="genitore"):
        replace(result, symbols=(parent, replace(child, parent_index=None)))
    with pytest.raises(ValueError, match="proprietario"):
        replace(result, chunks=(first, second, replace(third, symbol_index=0)))
    with pytest.raises(ValueError, match="ordinale"):
        replace(result, chunks=(second, first, third))
    with pytest.raises(ValueError, match="fallback"):
        replace(result, strategy=ChunkStrategy.TEXT_FALLBACK)


@pytest.mark.parametrize(
    ("coords", "error"),
    [
        ((False, 3, 1, 1), TypeError),
        ((-1, 3, 1, 1), ValueError),
        ((3, 3, 1, 1), ValueError),
        ((0, 3, 2, 2), ValueError),
        ((0, 3, 1, 4), ValueError),
    ],
)
def test_span_rejects_malformed_coordinates(
    coords: tuple, error: type[Exception]
) -> None:
    with pytest.raises(error):
        SourceSpan(*coords)


def test_symbol_rejects_invalid_name_header_and_docstring(
    structural_result: CodeChunkingResult,
) -> None:
    symbol = structural_result.symbols[1]
    with pytest.raises(ValueError, match="symbol_name"):
        replace(symbol, symbol_name="not a name")
    with pytest.raises(ValueError, match="header_end_offset"):
        replace(symbol, header_end_offset=symbol.span.end_offset)
    with pytest.raises(ValueError, match="docstring_span"):
        replace(symbol, docstring_span=symbol.span)
    doc = symbol.docstring_span
    assert doc is not None
    with pytest.raises(ValueError, match="righe della docstring"):
        replace(
            structural_result,
            symbols=(
                structural_result.symbols[0],
                replace(symbol, docstring_span=replace(doc, start_line=3)),
            ),
        )


def test_chunk_coordinates_use_code_points_and_physical_lines() -> None:
    source = "é\U0001f600\u2028\r\nz\rq\n"
    (chunk,) = TextChunker().chunk_text(source, "mod.py")
    assert chunk.end_offset == 9
    assert CodeChunk(chunk, None, 1, 3).chunk is chunk
    with pytest.raises(ValueError, match="righe"):
        CodeChunk(chunk, None, 1, 4)

    first = CodeChunk(_build_chunk(source, "mod.py", 0, 0, 4), None, 1, 1)
    second = CodeChunk(_build_chunk(source, "mod.py", 1, 4, len(source)), None, 1, 3)
    with pytest.raises(ValueError, match="CRLF"):
        CodeChunkingResult(
            "mod.py", "python", ChunkStrategy.PYTHON_AST, None, (), (first, second)
        )


def test_fallback_result_preserves_f006_overlapping_chunks() -> None:
    source = "abcd\r\néfghijkl\r\nmno"
    chunks = TextChunker(chunk_size=8, overlap=2).chunk_text(source, "notes.txt")
    wrapped = tuple(
        CodeChunk(chunk, None, first, last)
        for chunk, (first, last) in zip(
            chunks,
            ((1, 1), (1, 2), (2, 2), (2, 3)),
            strict=True,
        )
    )
    result = CodeChunkingResult(
        "notes.txt",
        None,
        ChunkStrategy.TEXT_FALLBACK,
        FallbackReason.UNSUPPORTED_LANGUAGE,
        (),
        wrapped,
    )
    assert all(
        item.chunk is chunk for item, chunk in zip(result.chunks, chunks, strict=True)
    )
    assert result.to_dict()["fallback_reason"] == "unsupported_language"
    assert replace(result, chunks=()).to_dict()["chunks"] == []
    with pytest.raises(ValueError, match="fallback"):
        replace(result, language="python")


@pytest.mark.parametrize(
    "category",
    [
        "invalid_syntax",
        "parser_unavailable",
        "ast_input_too_large",
        "ast_node_limit",
        "ast_depth_limit",
        "ast_resource_exhausted",
        "invalid_source",
        "invalid_coordinates",
        "parser_error",
    ],
)
def test_error_categories_are_stable(category: str) -> None:
    error = CodeChunkingError(category)
    assert isinstance(error, ChunkingError)
    assert error.category == category
    assert str(error) == f"Chunking failed: {category}"


def test_errors_do_not_echo_source_paths_or_unknown_categories() -> None:
    secret = "PRIVATE_PAYLOAD"
    with pytest.raises(ValueError) as category:
        CodeChunkingError(secret)
    with pytest.raises(ValueError) as path:
        CodeAwareChunker().chunk_text("", f"C:/{secret}/mod.py")
    with pytest.raises(CodeChunkingError, match="invalid_source") as text:
        CodeAwareChunker().chunk_text(secret + "\0", "notes.txt")
    with pytest.raises(CodeChunkingError, match="invalid_source") as surrogate:
        PythonAstChunker().parse(secret + "\ud800")
    for raised in (category, path, text, surrogate):
        assert secret not in str(raised.value)
        assert raised.value.__context__ is None


class _PythonAdapter:
    language: str = "python"

    def parse(self, text: str, /) -> tuple[ParsedSymbol, ...]:
        pytest.fail("L'adapter non deve analizzare il sorgente in fase 2A")


def test_adapter_contract_config_and_budget() -> None:
    adapter: LanguageChunker = _PythonAdapter()
    standard: LanguageChunker = PythonAstChunker()
    assert standard.language == adapter.language == "python"
    chunker = CodeAwareChunker(adapter=adapter)
    with pytest.raises(TypeError):
        CodeAwareChunker(chunk_size=True)
    with pytest.raises(ValueError):
        CodeAwareChunker(chunk_size=3, overlap=3)
    text = "x" * (MAX_AST_INPUT_CHARS + 1)
    with pytest.raises(CodeChunkingError, match="ast_input_too_large"):
        standard.parse(text)
    with pytest.raises(CodeChunkingError, match="ast_input_too_large"):
        chunker.chunk_text(text, "MOD.PY")
    with pytest.raises(CodeChunkingError, match="ast_input_too_large"):
        chunker.chunk_text(text, "mod.pyi", language="  PyTHon ")
    with pytest.raises(NotImplementedError, match="linguaggio non supportato"):
        chunker.chunk_text(text, "mod.py", language="javascript")
    with pytest.raises(NotImplementedError, match="linguaggio non supportato"):
        chunker.chunk_text(text, "mod.pyi")
    with pytest.raises(ChunkingLimitError, match="input_too_large"):
        chunker.chunk_text("x" * (MAX_INPUT_CHARS + 1), "mod.pyi")
    with pytest.raises(ValueError, match="language"):
        chunker.chunk_text("", "mod.py", language=" ")


def test_adapter_rejects_non_python_and_sanitizes_adapter_errors() -> None:
    adapter = _PythonAdapter()
    adapter.language = "javascript"
    with pytest.raises(ConfigurationError):
        CodeAwareChunker(adapter=adapter)

    class BrokenAdapter:
        @property
        def language(self) -> str:
            raise RuntimeError("PRIVATE_ADAPTER_DETAIL")

        parse = _PythonAdapter.parse

    with pytest.raises(CodeChunkingError, match="parser_error") as raised:
        CodeAwareChunker(adapter=BrokenAdapter())
    assert "PRIVATE_ADAPTER_DETAIL" not in str(raised.value)
    assert raised.value.__context__ is None


def test_chunk_file_requires_an_explicit_policy() -> None:
    with pytest.raises(ConfigurationError, match="FileAccessPolicy"):
        CodeAwareChunker().chunk_file(Path("mod.py"))


def test_chunk_file_stops_before_reading(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    policy = FileAccessPolicy(PolicyConfig(root=tmp_path))

    def unexpected_access(*args: object, **kwargs: object) -> None:
        pytest.fail("chunk_file non deve accedere al filesystem in fase 2A")

    with monkeypatch.context() as patch:
        patch.setattr(Path, "open", unexpected_access)
        patch.setattr(Path, "stat", unexpected_access)
        with pytest.raises(NotImplementedError, match="lettura"):
            CodeAwareChunker(policy=policy).chunk_file(Path("missing.py"))
        with pytest.raises(ValueError, match="radice"):
            CodeAwareChunker(policy=policy).chunk_file(Path("..") / "private.py")
