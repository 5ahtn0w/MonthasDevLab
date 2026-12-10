import ast
import errno
import json
import os
import sys
import traceback
import warnings
from dataclasses import FrozenInstanceError, replace
from hashlib import sha256
from pathlib import Path
from random import Random
from unicodedata import normalize

import pytest

from monthasdevmind.knowledge.chunking import code
from monthasdevmind.knowledge.chunking import text as text_chunking
from monthasdevmind.knowledge.chunking.code import (
    MAX_AST_DEPTH,
    MAX_AST_INPUT_CHARS,
    MAX_AST_NODES,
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
    MAX_CHUNKS,
    MAX_INPUT_CHARS,
    MAX_OUTPUT_CHARS,
    Chunk,
    ChunkingError,
    ChunkingLimitError,
    ChunkSourceError,
    TextChunker,
    _build_chunk,
)
from monthasdevmind.knowledge.policy import (
    AccessDeniedError,
    ConfigurationError,
    ExclusionRule,
    FileAccessPolicy,
    PolicyConfig,
    PolicyDecision,
    ReasonCode,
    SymlinkPolicy,
)
from monthasdevmind.knowledge.reader import ContentReader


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
        pytest.fail("L'adapter non deve essere invocato per questo input")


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
    assert (
        chunker.chunk_text(text, "mod.py", language="javascript").fallback_reason
        is FallbackReason.UNSUPPORTED_LANGUAGE
    )
    assert (
        chunker.chunk_text(text, "mod.pyi").fallback_reason
        is FallbackReason.UNSUPPORTED_LANGUAGE
    )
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


def test_chunk_file_requires_an_explicit_policy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def forbidden(*args: object, **kwargs: object) -> None:
        pytest.fail("ContentReader non deve essere costruito senza policy")

    monkeypatch.setattr(code, "ContentReader", forbidden)
    with pytest.raises(ConfigurationError, match="FileAccessPolicy"):
        CodeAwareChunker().chunk_file(Path("mod.py"))


@pytest.mark.parametrize("absolute", [True, False])
@pytest.mark.parametrize("form", ["NFC", "NFD"])
def test_chunk_file_matches_memory_and_reads_authorized_source_once(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    absolute: bool,
    form: str,
) -> None:
    relative = Path("pkg") / normalize(form, "cafe\u0301.PY")
    target = tmp_path / relative
    target.parent.mkdir()
    text = (
        "\ufeffimport nonexistent_f007_fixture\r\n"
        "@unavailable_decorator\r\n"
        "class Café:\r\n"
        "    'doc 😀'\r"
        "    def method(self):\r\n"
        "        def nested(): return 'PRIVATE_FILE_BODY e\u0301'\n"
        "        return nested\r\n"
        "def other(): return 42\r\n"
    )
    contents = text.encode("utf-8")
    target.write_bytes(contents)
    policy = FileAccessPolicy(PolicyConfig(root=tmp_path))
    chunker = CodeAwareChunker(chunk_size=32, overlap=12, policy=policy)
    expected = chunker.chunk_text(text, relative.as_posix())
    read = ContentReader.read
    calls = []

    def observe(self: ContentReader, path: Path) -> str:
        assert self._policy is policy
        calls.append(path)
        return read(self, path)

    monkeypatch.setattr(ContentReader, "read", observe)
    result = chunker.chunk_file(target if absolute else relative)
    assert calls == [target]
    assert result == expected
    _assert_exact_structure(text, result, 32)
    assert [symbol.symbol_name for symbol in result.symbols] == [
        "Café",
        "method",
        "nested",
        "other",
    ]
    assert result.symbols[0].docstring_span is not None
    assert result.source_file == relative.as_posix()
    payload = json.dumps(result.to_dict(), ensure_ascii=False)
    assert tmp_path.as_posix() not in payload
    assert "PRIVATE_FILE_BODY" not in payload
    assert "PRIVATE_FILE_BODY" not in caplog.text
    assert target.read_bytes() == contents
    entries = list(tmp_path.rglob("*"))
    assert len(entries) == 2
    assert any(entry.samefile(target) for entry in entries)
    assert any(entry.samefile(target.parent) for entry in entries)


@pytest.mark.parametrize(
    ("name", "text", "hint", "reason"),
    [
        ("empty.py", "", None, None),
        ("module.pyi", "def f(): pass\r\n", " PyTHON ", None),
        ("module.pyi", "def f(): pass\r\n", None, FallbackReason.UNSUPPORTED_LANGUAGE),
        ("module.py", "def f(): pass\r\n", "text", FallbackReason.UNSUPPORTED_LANGUAGE),
        ("invalid.py", "def f( !): pass\r\n", None, FallbackReason.INVALID_SYNTAX),
    ],
)
def test_chunk_file_preserves_language_selection_with_one_read(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    name: str,
    text: str,
    hint: str | None,
    reason: FallbackReason | None,
) -> None:
    target = tmp_path / name
    target.write_bytes(text.encode("utf-8"))
    chunker = CodeAwareChunker(
        chunk_size=8, overlap=2, policy=FileAccessPolicy(PolicyConfig(root=tmp_path))
    )
    read = ContentReader.read
    calls = []

    def observe(self: ContentReader, path: Path) -> str:
        calls.append(path)
        return read(self, path)

    monkeypatch.setattr(ContentReader, "read", observe)
    result = chunker.chunk_file(Path(name), language=hint)
    assert calls == [target]
    assert result == chunker.chunk_text(text, name, language=hint)
    assert result.fallback_reason is reason
    if not text:
        assert result.chunks == ()


def test_chunk_file_rejects_bad_paths_and_hint_before_reader(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = tmp_path / "repo"
    root.mkdir()
    outside = tmp_path / "PRIVATE_OUTSIDE.py"
    outside.write_bytes(b"PRIVATE_OUTSIDE")
    chunker = CodeAwareChunker(policy=FileAccessPolicy(PolicyConfig(root=root)))

    def forbidden(*args: object, **kwargs: object) -> None:
        pytest.fail("Input non valido: non costruire ContentReader")

    monkeypatch.setattr(code, "ContentReader", forbidden)
    for path in (outside, Path("..") / outside.name, root / ".." / outside.name):
        with pytest.raises(ValueError, match="radice") as raised:
            chunker.chunk_file(path)
        assert outside.name not in str(raised.value)
    with pytest.raises(TypeError, match="pathlib.Path"):
        chunker.chunk_file("file.py")
    with pytest.raises(ValueError, match="language"):
        chunker.chunk_file(Path("file.py"), language=" ")


@pytest.mark.parametrize(
    ("name", "content", "reason"),
    [
        (".env", b"PRIVATE_FILE_BODY", ReasonCode.SENSITIVE_FILE),
        ("binary.png", b"text", ReasonCode.BINARY_EXTENSION),
        ("binary.py", b"\x00PRIVATE_FILE_BODY", ReasonCode.BINARY_CONTENT),
        ("late_nul.py", b"PRIVATE_FILE_BODY\x00", ReasonCode.BINARY_CONTENT),
        ("oversized.py", ("é" * 17).encode("utf-8"), ReasonCode.TOO_LARGE),
        ("directory.py", None, ReasonCode.NOT_REGULAR_FILE),
        ("missing.py", None, ReasonCode.NOT_FOUND),
    ],
)
def test_chunk_file_preserves_standard_policy_denials_without_fallback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    name: str,
    content: bytes | None,
    reason: ReasonCode,
) -> None:
    target = tmp_path / name
    if content is not None:
        target.write_bytes(content)
    elif reason is ReasonCode.NOT_REGULAR_FILE:
        target.mkdir()
    policy = FileAccessPolicy(
        PolicyConfig(root=tmp_path, max_file_size_bytes=32, binary_probe_bytes=4)
    )
    chunker = CodeAwareChunker(policy=policy)

    def forbidden(*args: object, **kwargs: object) -> None:
        pytest.fail("Nessuna composizione dopo un diniego")

    monkeypatch.setattr(CodeAwareChunker, "chunk_text", forbidden)
    with pytest.raises(AccessDeniedError) as raised:
        chunker.chunk_file(target, language="text")
    assert raised.value.decision == PolicyDecision(False, reason)
    assert raised.value.__cause__ is raised.value.__context__ is None
    assert str(tmp_path) not in str(raised.value)
    assert "PRIVATE_FILE_BODY" not in str(raised.value)


@pytest.mark.parametrize(
    "reason",
    [
        r"C:\PRIVATE_REASON\private.py",
        "/var/PRIVATE_REASON/private.py",
        "PRIVATE_REASON café 😀",
        "PRIVATE_REASON\n\t\x1b",
        "PRIVATE_REASON=fake-token-123",
    ],
    ids=["windows-path", "posix-path", "unicode", "controls", "synthetic-token"],
)
def test_chunk_file_redacts_custom_f004_denial_from_message_and_decision(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    reason: str,
) -> None:
    target = tmp_path / "blocked.py"
    target.write_bytes(b"PRIVATE_FILE_BODY")
    policy = FileAccessPolicy(
        PolicyConfig(
            root=tmp_path,
            extra_rules=(ExclusionRule("blocked.py", reason_code=reason),),
        )
    )
    assert policy.evaluate_path(target) == PolicyDecision(False, reason, "blocked.py")
    real_open = os.open

    def forbid_read(path: Path, *args: object, **kwargs: object) -> int:
        if not isinstance(path, int) and Path(path) == target:
            pytest.fail("Un diniego personalizzato deve precedere l'apertura del file")
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr(os, "open", forbid_read)
    with pytest.raises(AccessDeniedError) as raised:
        CodeAwareChunker(policy=policy).chunk_file(target, language="text")
    error = raised.value
    assert type(error) is AccessDeniedError
    assert error.decision == PolicyDecision(False, ReasonCode.USER_RULE)
    assert error.__cause__ is error.__context__ is None
    for diagnostic in (
        str(error),
        repr(error),
        "".join(traceback.format_exception(error)),
        caplog.text,
    ):
        assert str(tmp_path) not in diagnostic
        assert "PRIVATE_REASON" not in diagnostic
        assert "PRIVATE_FILE_BODY" not in diagnostic
    assert str(error) == "Accesso negato: user_rule"


def _file_symlink_or_skip(link: Path, target: Path) -> None:
    try:
        link.symlink_to(target)
    except NotImplementedError:
        pytest.skip("Symlink non supportati su questa piattaforma")
    except OSError as error:
        if error.errno in (errno.EACCES, errno.EPERM, errno.ENOSYS, errno.ENOTSUP) or (
            getattr(error, "winerror", None) == 1314
        ):
            pytest.skip(
                f"Symlink non disponibili per il processo: {type(error).__name__}"
            )
        raise


@pytest.mark.parametrize(
    "reason",
    [
        ReasonCode.SYMLINK_EXTERNAL,
        ReasonCode.BROKEN_SYMLINK,
        ReasonCode.SYMLINK_DENIED,
        ReasonCode.SENSITIVE_FILE,
    ],
)
def test_chunk_file_keeps_link_identity_for_policy(
    tmp_path: Path, reason: ReasonCode
) -> None:
    root = tmp_path / "repo"
    root.mkdir()
    link = root / "logical.py"
    target = {
        ReasonCode.SYMLINK_EXTERNAL: tmp_path / "outside.py",
        ReasonCode.BROKEN_SYMLINK: root / "missing.py",
        ReasonCode.SYMLINK_DENIED: root / "internal.py",
        ReasonCode.SENSITIVE_FILE: root / ".env",
    }[reason]
    if reason is not ReasonCode.BROKEN_SYMLINK:
        target.write_bytes(b"def f(): pass\r\n")
    _file_symlink_or_skip(link, target)
    mode = (
        SymlinkPolicy.DENY_ALL
        if reason is ReasonCode.SYMLINK_DENIED
        else SymlinkPolicy.DENY_EXTERNAL
    )
    policy = FileAccessPolicy(PolicyConfig(root=root, symlink_policy=mode))
    with pytest.raises(AccessDeniedError) as raised:
        CodeAwareChunker(policy=policy).chunk_file(link)
    assert raised.value.decision.reason_code is reason


def test_chunk_file_keeps_logical_path_for_authorized_internal_symlink(
    tmp_path: Path,
) -> None:
    target = tmp_path / "source.py"
    link = tmp_path / "logical.py"
    text = "def f(): pass\r\n"
    target.write_bytes(text.encode("utf-8"))
    _file_symlink_or_skip(link, target)
    chunker = CodeAwareChunker(policy=FileAccessPolicy(PolicyConfig(root=tmp_path)))
    result = chunker.chunk_file(link)
    assert result == chunker.chunk_text(text, link.name)
    assert (
        result.chunks[0].chunk.chunk_id
        != chunker.chunk_file(target).chunks[0].chunk.chunk_id
    )


def test_chunk_file_invalid_utf8_has_no_decoder_trace_or_fallback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target = tmp_path / "private.py"
    target.write_bytes(b"PRIVATE_FILE_BODY\xff")
    chunker = CodeAwareChunker(policy=FileAccessPolicy(PolicyConfig(root=tmp_path)))

    def forbidden(*args: object, **kwargs: object) -> None:
        pytest.fail("Il buffer non decodificabile non deve raggiungere la composizione")

    monkeypatch.setattr(CodeAwareChunker, "chunk_text", forbidden)
    with pytest.raises(ChunkSourceError, match="decode_error") as raised:
        chunker.chunk_file(target)
    diagnostic = "".join(traceback.format_exception(raised.value))
    assert raised.value.__cause__ is raised.value.__context__ is None
    assert "UnicodeDecodeError" not in diagnostic
    assert "PRIVATE_FILE_BODY" not in diagnostic
    assert str(tmp_path) not in diagnostic


@pytest.mark.parametrize(
    ("error_code", "category"),
    [
        (errno.EACCES, "permission_denied"),
        (errno.EIO, "io_error"),
        (errno.ENOENT, "file_not_found"),
    ],
)
def test_chunk_file_io_failure_preserves_f006_category_and_no_chain(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    error_code: int,
    category: str,
) -> None:
    target = tmp_path / "private.py"
    target.write_bytes(b"def f(): pass")

    calls = []

    def deny(self: ContentReader, path: Path) -> str:
        calls.append(path)
        raise OSError(error_code, "PRIVATE_FILE_BODY", str(path))

    def forbidden(*args: object, **kwargs: object) -> None:
        pytest.fail("Nessuna composizione dopo un errore I/O")

    monkeypatch.setattr(ContentReader, "read", deny)
    monkeypatch.setattr(CodeAwareChunker, "chunk_text", forbidden)
    with pytest.raises(ChunkSourceError, match=category) as raised:
        CodeAwareChunker(
            policy=FileAccessPolicy(PolicyConfig(root=tmp_path))
        ).chunk_file(target)
    assert calls == [target]
    assert raised.value.__cause__ is raised.value.__context__ is None
    diagnostic = "".join(traceback.format_exception(raised.value))
    assert str(tmp_path) not in diagnostic
    assert "PRIVATE_FILE_BODY" not in diagnostic


def test_chunk_file_keeps_requested_case_or_denies_missing_alias(
    tmp_path: Path,
) -> None:
    name = "lower.py"
    alias = "LOWER.PY"
    source = "def f(): pass\r\n"
    (tmp_path / name).write_bytes(source.encode("utf-8"))
    chunker = CodeAwareChunker(policy=FileAccessPolicy(PolicyConfig(root=tmp_path)))
    if (tmp_path / alias).exists():
        result = chunker.chunk_file(Path(alias))
        assert result == chunker.chunk_text(source, alias)
        assert (
            result.chunks[0].chunk.chunk_id
            != chunker.chunk_file(Path(name)).chunks[0].chunk.chunk_id
        )
    else:
        with pytest.raises(AccessDeniedError) as raised:
            chunker.chunk_file(Path(alias))
        assert raised.value.decision.reason_code is ReasonCode.NOT_FOUND


def test_chunk_file_does_not_convert_unexpected_reader_error_to_fallback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken_reader(self: ContentReader, path: Path) -> str:
        raise RuntimeError("errore inatteso del reader")

    def forbidden(*args: object, **kwargs: object) -> None:
        pytest.fail("Un errore inatteso non deve raggiungere la composizione")

    monkeypatch.setattr(ContentReader, "read", broken_reader)
    monkeypatch.setattr(CodeAwareChunker, "chunk_text", forbidden)
    with pytest.raises(RuntimeError, match="errore inatteso del reader"):
        CodeAwareChunker(
            policy=FileAccessPolicy(PolicyConfig(root=tmp_path))
        ).chunk_file(Path("source.py"))


def test_chunk_file_resource_limit_never_falls_back(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target = tmp_path / "large.py"
    target.write_bytes(b"#" + b"x" * MAX_AST_INPUT_CHARS)
    chunker = CodeAwareChunker(policy=FileAccessPolicy(PolicyConfig(root=tmp_path)))

    def forbidden(*args: object, **kwargs: object) -> None:
        pytest.fail("Un limite AST non deve comportare parsing o fallback")

    monkeypatch.setattr(PythonAstChunker, "parse", forbidden)
    monkeypatch.setattr(TextChunker, "chunk_text", forbidden)
    with pytest.raises(CodeChunkingError, match="ast_input_too_large") as raised:
        chunker.chunk_file(target)
    assert raised.value.__cause__ is raised.value.__context__ is None


def test_python_ast_selects_symbols_in_source_order_with_lexical_parents() -> None:
    source = (
        "def same(): pass\n"
        "async def top(): pass\n"
        "class Outer:\n"
        "    if True:\n"
        "        def method(self):\n"
        "            def same(): pass\n"
        "    async def later(self): pass\n"
        "    class Inner:\n"
        "        async def method(self): pass\n"
        "if True:\n"
        "    def same(): pass\n"
        "ignore = lambda: 1\n"
    )
    adapter = PythonAstChunker()
    symbols = adapter.parse(source)
    assert adapter.parse(source) == symbols
    names: list[str] = []
    for symbol in symbols:
        parent = symbol.parent_index
        names.append(
            symbol.symbol_name
            if parent is None
            else f"{names[parent]}.{symbol.symbol_name}"
        )
    assert names == [
        "same",
        "top",
        "Outer",
        "Outer.method",
        "Outer.method.same",
        "Outer.later",
        "Outer.Inner",
        "Outer.Inner.method",
        "same",
    ]
    assert [symbol.parent_index for symbol in symbols] == [
        None,
        None,
        None,
        2,
        3,
        2,
        2,
        6,
        None,
    ]
    assert [symbol.symbol_kind for symbol in symbols] == [
        SymbolKind.FUNCTION,
        SymbolKind.ASYNC_FUNCTION,
        SymbolKind.CLASS,
        SymbolKind.METHOD,
        SymbolKind.FUNCTION,
        SymbolKind.ASYNC_METHOD,
        SymbolKind.CLASS,
        SymbolKind.ASYNC_METHOD,
        SymbolKind.FUNCTION,
    ]
    assert [symbol.span.start_line for symbol in symbols] == [
        1,
        2,
        3,
        5,
        6,
        7,
        8,
        9,
        11,
    ]
    method, nested = symbols[3:5]
    assert method.span.end_offset == nested.span.end_offset
    assert (
        source[nested.span.start_offset : nested.span.end_offset]
        == "            def same(): pass"
    )


@pytest.mark.parametrize("source", ["", "\ufeff", "# just a comment\r\n", "return 1"])
def test_python_ast_accepts_empty_or_symbol_free_syntax(source: str) -> None:
    assert PythonAstChunker().parse(source) == ()


def test_python_ast_maps_unicode_and_mixed_lines_without_changing_original() -> None:
    first = '\ufeffdef café(texte="é😀e\u0301"): return "é😀e\u0301\u2028"'
    second = 'def ascii_only():\r    return "ASCII"'
    third = 'def e\u0301(): return "e\u0301"'
    source = first + "\r\n" + second + "\n" + third
    symbols = PythonAstChunker().parse(source)
    assert [symbol.symbol_name for symbol in symbols] == ["café", "ascii_only", "é"]
    start = 0
    for symbol, original, lines, separator in zip(
        symbols,
        (first, second, third),
        ((1, 1), (2, 3), (4, 4)),
        ("\r\n", "\n", ""),
        strict=True,
    ):
        end = start + len(original)
        assert symbol.span == SourceSpan(start, end, *lines)
        assert source[start:end] == original
        assert symbol.header_end_offset == start + original.index("):") + 2
        start = end + len(separator)


def test_python_ast_captures_decorators_headers_and_docstrings_without_execution() -> (
    None
):
    outer_header = (
        "@unavailable\r\n"
        "@(\n"
        "    missing_factory('é')\n"
        "    @ not_a_decorator\n"
        ")\r\n"
        "class Decorated(\n"
        "    base[1:2],\n"
        "):"
    )
    doc = '("doc é"\r\n     "suite 😀")'
    async_header = (
        "    @not_an_import()\r\n"
        "    async def action(self, x: dict[str, int] = {'x': 1}) -> lambda: 1:"
    )
    async_body = " return x"
    source = (
        "import nonexistent_module_f007\n"
        + outer_header
        + "\n    "
        + doc
        + "\n"
        + async_header
        + async_body
        + "  # outside the symbol\n"
    )
    outer, method = PythonAstChunker().parse(source)
    assert outer.span.start_line == 2
    assert source[outer.span.start_offset : outer.header_end_offset] == outer_header
    assert outer.docstring_span is not None
    assert (outer.docstring_span.start_line, outer.docstring_span.end_line) == (10, 11)
    assert (
        source[outer.docstring_span.start_offset : outer.docstring_span.end_offset]
        == doc
    )
    assert method.span.start_line == 12
    assert method.span.end_line == 13
    assert method.span.end_offset == outer.span.end_offset
    assert source[method.span.start_offset : method.header_end_offset] == async_header
    assert source[method.header_end_offset : method.span.end_offset] == async_body
    assert method.docstring_span is None


def test_python_ast_applies_input_limit_before_parsing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    delegate = ast.parse
    calls = []

    def observe(text: str, **kwargs: object) -> ast.Module:
        calls.append((len(text), kwargs))
        return delegate(text, **kwargs)

    monkeypatch.setattr(ast, "parse", observe)
    adapter = PythonAstChunker()
    source = "\ufeff#\r\n#" + "é" * (MAX_AST_INPUT_CHARS - 5)
    assert adapter.parse(source) == ()
    assert calls == [
        (
            MAX_AST_INPUT_CHARS - 2,
            {
                "filename": "<source>",
                "mode": "exec",
                "type_comments": False,
            },
        )
    ]
    with pytest.raises(CodeChunkingError, match="ast_input_too_large"):
        adapter.parse(source + "é")
    assert len(calls) == 1


def test_python_ast_does_not_emit_source_warnings() -> None:
    source = r'def f(x="\PRIVATE_INVALID_ESCAPE"): return x'
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        (symbol,) = PythonAstChunker().parse(source)
    assert not caught
    assert source[: symbol.header_end_offset] == r'def f(x="\PRIVATE_INVALID_ESCAPE"):'


def test_python_ast_counts_visits_including_the_root_and_shared_nodes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = "def first(): pass\n"
    tree = ast.parse(source)
    # Module + FunctionDef + arguments + Pass, even when later nodes are shared.
    padding = ast.Pass()
    tree.body.extend([padding] * (MAX_AST_NODES - 4))
    monkeypatch.setattr(ast, "parse", lambda *args, **kwargs: tree)
    assert [item.symbol_name for item in PythonAstChunker().parse(source)] == ["first"]
    tree.body.append(padding)
    with pytest.raises(CodeChunkingError, match="ast_node_limit"):
        PythonAstChunker().parse(source)


def test_python_ast_checks_depth_iteratively_and_before_count(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tree = ast.Module(body=[], type_ignores=[])
    cursor = tree
    for _ in range(MAX_AST_DEPTH):
        child = ast.Module(body=[], type_ignores=[])
        cursor.body.append(child)
        cursor = child
    monkeypatch.setattr(ast, "parse", lambda *args, **kwargs: tree)
    assert PythonAstChunker().parse("") == ()
    last = ast.Module(body=[], type_ignores=[])
    cursor.body.append(last)
    for _ in range(1500):
        child = ast.Module(body=[], type_ignores=[])
        last.body.append(child)
        last = child
    monkeypatch.setattr(code, "MAX_AST_NODES", MAX_AST_DEPTH + 1)
    with pytest.raises(CodeChunkingError, match="ast_depth_limit"):
        PythonAstChunker().parse("")


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("end_col_offset", 18),
        ("end_col_offset", 999),
        ("end_lineno", 0),
        ("end_lineno", None),
        ("col_offset", 1),
        ("lineno", 2),
    ],
)
def test_python_ast_rejects_bad_coordinates(
    monkeypatch: pytest.MonkeyPatch,
    field: str,
    value: int | None,
) -> None:
    source = 'def f(): return "é"\r\n'
    tree = ast.parse(source)
    setattr(tree.body[0], field, value)
    monkeypatch.setattr(ast, "parse", lambda *args, **kwargs: tree)
    with pytest.raises(CodeChunkingError, match="invalid_coordinates"):
        PythonAstChunker().parse(source)


@pytest.mark.parametrize(
    "source",
    [
        "(" * 210 + "0" + ")" * 210,
        'f"{' * 210 + "0" + '}"' * 210,
        'f"{1:{2:{3:{4:5}}}}"',
        "if True:\n"
        + "".join(" " * i + "if True:\n" for i in range(1, 110))
        + " " * 110
        + "pass",
    ],
)
def test_python_ast_distinguishes_cpython_resource_syntax_errors(source: str) -> None:
    with pytest.raises(CodeChunkingError, match="ast_resource_exhausted"):
        PythonAstChunker().parse(source)


def test_python_ast_distinguishes_cpython_decimal_limit() -> None:
    limit = sys.get_int_max_str_digits()
    if limit == 0 or limit >= MAX_AST_INPUT_CHARS:
        pytest.skip(
            "Il limite CPython delle cifre decimali non interviene prima del limite F007"
        )
    with pytest.raises(CodeChunkingError, match="ast_resource_exhausted"):
        PythonAstChunker().parse("1" * (limit + 1))


@pytest.mark.parametrize(
    ("injected", "category"),
    [
        (None, "invalid_syntax"),
        (
            SyntaxError(
                "PRIVATE_AST_DETAIL", ("C:/private.py", 1, 1, "PRIVATE_AST_DETAIL")
            ),
            "invalid_syntax",
        ),
        (RuntimeError("PRIVATE_AST_DETAIL"), "parser_error"),
        (MemoryError("PRIVATE_AST_DETAIL"), "ast_resource_exhausted"),
        (RecursionError("PRIVATE_AST_DETAIL"), "ast_resource_exhausted"),
    ],
)
def test_python_ast_errors_do_not_expose_source_or_original_traceback(
    monkeypatch: pytest.MonkeyPatch,
    injected: Exception | None,
    category: str,
) -> None:
    source = "def f(PRIVATE_AST_DETAIL !): pass"
    if injected is not None:

        def fail(*args: object, **kwargs: object) -> ast.Module:
            raise injected

    with monkeypatch.context() as patch:
        if injected is not None:
            patch.setattr(ast, "parse", fail)
        with pytest.raises(CodeChunkingError, match=category) as raised:
            PythonAstChunker().parse(source)
    error = raised.value
    assert error.__cause__ is error.__context__ is None
    diagnostic = "".join(traceback.format_exception(error))
    assert "PRIVATE_AST_DETAIL" not in diagnostic
    assert "C:/private.py" not in diagnostic
    assert "_parse_python" not in diagnostic


def _assert_exact_structure(
    source: str, result: CodeChunkingResult, budget: int
) -> None:
    assert result.strategy is ChunkStrategy.PYTHON_AST
    assert result.fallback_reason is None
    position = 0
    for ordinal, item in enumerate(result.chunks):
        chunk = item.chunk
        assert chunk.start_offset == position
        assert chunk.ordinal == ordinal
        assert 0 < len(chunk.content) <= budget
        assert chunk.content == source[position : chunk.end_offset]
        assert chunk.content_hash == sha256(chunk.content.encode("utf-8")).hexdigest()
        assert chunk == _build_chunk(
            source, result.source_file, ordinal, position, chunk.end_offset
        )
        assert source[chunk.end_offset - 1 : chunk.end_offset + 1] != "\r\n"
        position = chunk.end_offset
    assert position == len(source)


@pytest.mark.parametrize("source", ["", "\ufeff", "# modulo\r\nvalue = 'é'"])
def test_composition_preserves_module_without_symbols(source: str) -> None:
    result = CodeAwareChunker().chunk_text(source, "mod.py")
    _assert_exact_structure(source, result, 1000)
    assert result.symbols == ()
    assert [item.symbol_index for item in result.chunks] == ([None] if source else [])


def test_composition_assigns_innermost_owners_without_duplicating_source() -> None:
    pieces = (
        ("\ufeffimport nonexistent_f007_module\r\n# modulo\r\n", None),
        ("@not_executed()\r\nclass Café:\n    'doc 😀'\r", 0),
        ("    async def method(self):\n        def inner(): return 'e\u0301'", 1),
        ("\r\n        # appartiene al metodo\n        return inner", 1),
        ("\r\n    # appartiene alla classe\n", 0),
        ("    class Inner:\r\n", 3),
        ("        def method(self): pass", 4),
        ("\r\n# tra simboli\r\n", None),
        ("async def outro(): return 'marker😀'", 5),
        ("\r\n", None),
    )
    # Il def annidato inizia su una riga propria, mentre l'header resta al metodo.
    prefix, inner = pieces[2][0].split("        def", 1)
    expected = (*pieces[:2], (prefix, 1), ("        def" + inner, 2), *pieces[3:])
    source = "".join(content for content, _ in expected)
    result = CodeAwareChunker().chunk_text(source, "pkg/mod.py")
    _assert_exact_structure(source, result, 1000)
    assert [(item.chunk.content, item.symbol_index) for item in result.chunks] == list(
        expected
    )
    assert [symbol.parent_index for symbol in result.symbols] == [
        None,
        0,
        1,
        0,
        3,
        None,
    ]
    assert result.chunks[1].start_line == 3
    assert result.chunks[1].end_line == 5
    assert "marker" not in json.dumps(result.to_dict())
    assert result == CodeAwareChunker().chunk_text(source, "pkg/mod.py")


def test_composition_protects_prefixes_and_splits_large_symbols_without_overlap() -> (
    None
):
    prefix = "@not_called\r\nasync def f():\n    'dóc 😀'"
    source = (
        prefix
        + "\r\n    return 'abcdefghij'\n\n"
        + prefix.replace("f(", "g(")
        + "\r\n    return 'abcdefghij'\n"
    )
    budget = len(prefix)
    result = CodeAwareChunker(chunk_size=budget, overlap=budget - 1).chunk_text(
        source, "mod.py"
    )
    _assert_exact_structure(source, result, budget)
    for owner, name in enumerate(("f", "g")):
        chunks = [item.chunk for item in result.chunks if item.symbol_index == owner]
        assert len(chunks) > 1
        assert chunks[0].content == prefix.replace("f(", f"{name}(")
    unpreservable = CodeAwareChunker(chunk_size=5, overlap=4).chunk_text(
        source, "mod.py"
    )
    _assert_exact_structure(source, unpreservable, 5)
    assert (
        unpreservable.chunks[0].chunk.end_offset
        < unpreservable.symbols[0].header_end_offset
    )


def test_composition_avoids_cuts_inside_comments_when_progress_is_possible() -> None:
    source = "x = 0 # abcd\r\nz = 1\n" + "#" + "x" * 25 + "\r\n"
    result = CodeAwareChunker(chunk_size=10, overlap=0).chunk_text(source, "mod.py")
    _assert_exact_structure(source, result, 10)
    assert result.chunks[0].chunk.content == "x = 0 "
    assert result.chunks[1].chunk.content.startswith("# abcd\r\n")
    long_comment = source.index("#x")
    assert any(
        long_comment < item.chunk.end_offset < len(source) - 2 for item in result.chunks
    )


def test_composition_reuses_f006_cut_order_without_extra_constraints() -> None:
    source = "alpha = 1\r\nbeta = 'é'\r\ngamma = 3\n"
    expected = TextChunker(chunk_size=13, overlap=0).chunk_text(source, "mod.py")
    result = CodeAwareChunker(chunk_size=13, overlap=12).chunk_text(source, "mod.py")
    assert len(result.chunks) > 1
    assert [item.chunk for item in result.chunks] == expected


@pytest.mark.parametrize("seed", [378, 729, 1357, 4665])
def test_composition_reconstructs_seeded_sources_with_variable_budgets(
    seed: int,
) -> None:
    random = Random(seed)
    sample = ("plain", "café", "cafe\u0301", "😀", "a\u0301👩\u200d💻")
    lines = [
        "\ufeff# modulo prima dei simboli",
        f"data = {random.choice(sample)!r}",
        "if True:",
        "    @(",
        f"        decorate({random.choice(sample)!r})",
        "    )",
        "    class Outer:",
        "        'doc é'",
        "        # commento tra i simboli",
        "        class Inner:",
        "            async def method(self):",
        "                # commento nel metodo",
        f"                def nested(): return {'|'.join(random.sample(sample, len(sample)))!r}",
        "                return nested",
        "        def plain(self): pass",
        "# commento a livello di modulo",
        "@not_executed",
        "async def tail(): return data",
    ]
    physical_lines = [line + random.choice(("\r", "\n", "\r\n")) for line in lines]
    source = "".join(physical_lines)
    line_numbers = [
        number for number, line in enumerate(physical_lines, 1) for _ in line
    ]
    unsplit = CodeAwareChunker().chunk_text(source, "mod.py")
    assert [symbol.symbol_name for symbol in unsplit.symbols] == [
        "Outer",
        "Inner",
        "method",
        "nested",
        "plain",
        "tail",
    ]
    assert [symbol.parent_index for symbol in unsplit.symbols] == [
        None,
        0,
        1,
        2,
        0,
        None,
    ]
    assert [symbol.span.start_line for symbol in unsplit.symbols] == [
        4,
        10,
        11,
        13,
        15,
        17,
    ]
    assert [symbol.span.end_line for symbol in unsplit.symbols] == [
        15,
        14,
        14,
        13,
        15,
        18,
    ]

    # Calcola i proprietari per carattere, indipendentemente dal piano dei chunk.
    owners: list[int | None] = [None] * len(source)
    for index, symbol in enumerate(unsplit.symbols):
        start, stop = symbol.span.start_offset, symbol.span.end_offset
        assert line_numbers[start] == symbol.span.start_line
        assert line_numbers[stop - 1] == symbol.span.end_line
        assert start == 0 or line_numbers[start - 1] < line_numbers[start]
        assert all(owner == symbol.parent_index for owner in owners[start:stop])
        owners[start:stop] = [index] * (stop - start)

    for budget in (2, 5, 11, 23, 58):
        chunker = CodeAwareChunker(chunk_size=budget, overlap=budget - 1)
        result = chunker.chunk_text(source, "mod.py")
        _assert_exact_structure(source, result, budget)
        assert result.symbols == unsplit.symbols
        for item in result.chunks:
            start, stop = item.chunk.start_offset, item.chunk.end_offset
            assert (item.start_line, item.end_line) == (
                line_numbers[start],
                line_numbers[stop - 1],
            )
            assert all(owner == item.symbol_index for owner in owners[start:stop])
        assert {item.symbol_index for item in result.chunks} - {None} == set(
            range(len(result.symbols))
        )
        assert result == chunker.chunk_text(source, "mod.py")


def test_chunk_file_is_structural_even_for_ast_only_syntax(tmp_path: Path) -> None:
    marker = tmp_path / "not-created"
    source = f"open({str(marker)!r}, 'w').close()\r\nreturn 1\r\n"
    target = tmp_path / "ast_only.py"
    target.write_bytes(source.encode("utf-8"))
    assert isinstance(ast.parse(source), ast.Module)
    with pytest.raises(SyntaxError, match="outside function"):
        compile(source, "<fixture>", "exec")
    chunker = CodeAwareChunker(policy=FileAccessPolicy(PolicyConfig(root=tmp_path)))
    result = chunker.chunk_file(target)
    assert result.symbols == ()
    assert result == chunker.chunk_text(source, target.name)
    _assert_exact_structure(source, result, 1000)
    assert not marker.exists()
    assert list(tmp_path.iterdir()) == [target]
    assert target.read_bytes() == source.encode("utf-8")


@pytest.mark.parametrize(
    ("source", "path", "reason", "recognized"),
    [
        (
            "def f(é !): pass\r\n# 😀\r\n",
            "a.py",
            FallbackReason.INVALID_SYNTAX,
            "python",
        ),
        ("abcd\r\néfghijkl\r\nmno", "a.pyi", FallbackReason.UNSUPPORTED_LANGUAGE, None),
        (
            "abcd\r\néfghijkl\r\nmno",
            "a.py",
            FallbackReason.PARSER_UNAVAILABLE,
            "python",
        ),
        ("", "a.txt", FallbackReason.UNSUPPORTED_LANGUAGE, None),
    ],
)
def test_composition_fallback_matches_f006(
    monkeypatch: pytest.MonkeyPatch,
    source: str,
    path: str,
    reason: FallbackReason,
    recognized: str | None,
) -> None:
    f006 = TextChunker.chunk_text
    expected = f006(TextChunker(chunk_size=8, overlap=2), source, path)
    calls = []

    def observe(self: TextChunker, text: str, source_file: str) -> list[Chunk]:
        assert text is source
        calls.append(source_file)
        return f006(self, text, source_file)

    monkeypatch.setattr(TextChunker, "chunk_text", observe)
    if reason is FallbackReason.PARSER_UNAVAILABLE:

        def unavailable(
            self: PythonAstChunker, text: str, /
        ) -> tuple[ParsedSymbol, ...]:
            assert text is source
            raise CodeChunkingError("parser_unavailable")

        monkeypatch.setattr(PythonAstChunker, "parse", unavailable)
    result = CodeAwareChunker(chunk_size=8, overlap=2).chunk_text(source, path)
    assert calls == [path]
    assert result.strategy is ChunkStrategy.TEXT_FALLBACK
    assert result.source_file == path
    assert result.language == recognized
    assert result.fallback_reason is reason
    assert result.symbols == ()
    assert all(item.symbol_index is None for item in result.chunks)
    assert [item.chunk for item in result.chunks] == expected
    assert all("content" not in item["chunk"] for item in result.to_dict()["chunks"])


def test_composition_does_not_retry_unsplittable_fallback() -> None:
    source = "\r\n\r\n"
    chunker = CodeAwareChunker(chunk_size=2, overlap=1)
    _assert_exact_structure(source, chunker.chunk_text(source, "mod.py"), 2)
    with pytest.raises(ChunkingError, match="unsplittable_boundary") as raised:
        chunker.chunk_text(source, "mod.txt")
    assert raised.value.__context__ is None


@pytest.mark.parametrize(
    ("error", "category"),
    [
        (CodeChunkingError("ast_node_limit"), "ast_node_limit"),
        (CodeChunkingError("invalid_coordinates"), "invalid_coordinates"),
        (ChunkSourceError("io_error"), "io_error"),
        (RuntimeError("PRIVATE_SOURCE"), "parser_error"),
        (OSError("C:/PRIVATE_SOURCE.py"), "parser_error"),
        (MemoryError("PRIVATE_SOURCE"), "ast_resource_exhausted"),
        (SyntaxError("PRIVATE_SOURCE"), "parser_error"),
    ],
)
def test_composition_never_falls_back_on_noneligible_adapter_errors(
    monkeypatch: pytest.MonkeyPatch,
    error: Exception,
    category: str,
) -> None:
    def broken(self: PythonAstChunker, text: str, /) -> tuple[ParsedSymbol, ...]:
        raise error

    def unexpected_fallback(*args: object) -> None:
        pytest.fail("Il fallback non deve essere invocato")

    monkeypatch.setattr(PythonAstChunker, "parse", broken)
    monkeypatch.setattr(TextChunker, "chunk_text", unexpected_fallback)
    source = "# PRIVATE_SOURCE"
    expected_type = (
        ChunkSourceError if isinstance(error, ChunkSourceError) else CodeChunkingError
    )
    with pytest.raises(expected_type, match=category) as raised:
        CodeAwareChunker().chunk_text(source, "mod.py")
    assert raised.value.__cause__ is raised.value.__context__ is None
    assert "PRIVATE_SOURCE" not in "".join(traceback.format_exception(raised.value))


@pytest.mark.parametrize(
    "bad_response", ["wrong_type", "wrong_offset", "crossing", "wrong_order"]
)
def test_composition_rejects_bad_adapter_metadata_before_building(
    monkeypatch: pytest.MonkeyPatch,
    bad_response: str,
) -> None:
    source = "def a(): pass\r\ndef b(): pass\n"
    first, second = PythonAstChunker().parse(source)
    responses = {
        "wrong_type": [first, second],
        "wrong_offset": (
            first,
            replace(second, span=replace(second.span, start_line=1)),
        ),
        "crossing": (
            replace(first, span=SourceSpan(0, second.span.end_offset - 1, 1, 2)),
            second,
        ),
        "wrong_order": (second, first),
    }

    def unexpected(*args: object) -> None:
        pytest.fail("Nessuna materializzazione o fallback dopo metadati non validi")

    monkeypatch.setattr(
        PythonAstChunker, "parse", lambda *args: responses[bad_response]
    )
    monkeypatch.setattr(code, "_build_chunk", unexpected)
    monkeypatch.setattr(TextChunker, "chunk_text", unexpected)
    category = "parser_error" if bad_response == "wrong_type" else "invalid_coordinates"
    with pytest.raises(CodeChunkingError, match=category):
        CodeAwareChunker().chunk_text(source, "mod.py")


@pytest.mark.parametrize(
    ("path", "limit", "maximum", "category"),
    [
        ("mod.py", "MAX_CHUNKS", 1, "too_many_chunks"),
        ("mod.py", "MAX_OUTPUT_CHARS", 8, "output_too_large"),
        ("mod.txt", "MAX_OUTPUT_CHARS", 16, "output_too_large"),
    ],
)
def test_composition_validates_global_limits_before_materialization(
    monkeypatch: pytest.MonkeyPatch,
    path: str,
    limit: str,
    maximum: int,
    category: str,
) -> None:
    module = code if path.endswith(".py") else text_chunking
    monkeypatch.setattr(module, limit, maximum)

    def unexpected(*args: object) -> None:
        pytest.fail("I chunk non devono essere costruiti oltre i limiti")

    monkeypatch.setattr(module, "_build_chunk", unexpected)
    with pytest.raises(ChunkingLimitError, match=category):
        CodeAwareChunker(chunk_size=8, overlap=7).chunk_text("#" + "x" * 14, path)


def test_composition_accepts_exact_f006_input_limit_and_rejects_one_more(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = "é" * MAX_INPUT_CHARS
    chunker = CodeAwareChunker(chunk_size=65_536, overlap=0)
    result = chunker.chunk_text(source, "module.txt")
    assert result.fallback_reason is FallbackReason.UNSUPPORTED_LANGUAGE
    assert "".join(item.chunk.content for item in result.chunks) == source

    def forbidden(*args: object) -> None:
        pytest.fail("L'input oltre soglia non deve raggiungere F006")

    monkeypatch.setattr(TextChunker, "chunk_text", forbidden)
    with pytest.raises(ChunkingLimitError, match="input_too_large"):
        chunker.chunk_text(source + "é", "module.txt")


def test_composition_accepts_exact_chunk_limit_and_rejects_one_more_before_building(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = "".join(f"def f{index}(): pass\r\n" for index in range(MAX_CHUNKS // 2))
    chunker = CodeAwareChunker()
    result = chunker.chunk_text(source, "module.py")
    assert result.strategy is ChunkStrategy.PYTHON_AST
    assert len(result.chunks) == MAX_CHUNKS
    assert len(result.symbols) == MAX_CHUNKS // 2
    assert {item.symbol_index for item in result.chunks} - {None} == set(
        range(len(result.symbols))
    )
    assert result.chunks[-1].chunk.end_offset == len(source)

    def forbidden(*args: object) -> None:
        pytest.fail(
            "Il piano oltre soglia non deve produrre chunk o attivare il fallback"
        )

    monkeypatch.setattr(code, "_build_chunk", forbidden)
    monkeypatch.setattr(TextChunker, "chunk_text", forbidden)
    with pytest.raises(ChunkingLimitError, match="too_many_chunks"):
        chunker.chunk_text("# prefisso\r\n" + source, "module.py")


def test_fallback_enforces_exact_f006_output_limit_with_high_overlap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    width = 4_096
    source = "x" * (2 * width - 1)
    chunker = CodeAwareChunker(chunk_size=width, overlap=width - 1)
    result = chunker.chunk_text(source, "module.txt")
    assert result.fallback_reason is FallbackReason.UNSUPPORTED_LANGUAGE
    assert sum(len(item.chunk.content) for item in result.chunks) == MAX_OUTPUT_CHARS
    assert result.chunks[1].chunk.start_offset == 1
    assert result.chunks[-1].chunk.end_offset == len(source)

    def forbidden(*args: object) -> None:
        pytest.fail(
            "Il superamento del limite va riconosciuto prima di costruire chunk"
        )

    monkeypatch.setattr(text_chunking, "_build_chunk", forbidden)
    with pytest.raises(ChunkingLimitError, match="output_too_large"):
        chunker.chunk_text(source + "x", "module.txt")
    monkeypatch.setattr(text_chunking, "MAX_OUTPUT_CHARS", MAX_OUTPUT_CHARS - 1)
    with pytest.raises(ChunkingLimitError, match="output_too_large"):
        chunker.chunk_text(source, "module.txt")


def test_composition_checks_depth_for_real_expressions_without_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Module (0), Assign (1), 126 nodi UnaryOp e Constant alla profondita' 128.
    prefix = "number = " + "+" * (MAX_AST_DEPTH - 2)
    chunker = CodeAwareChunker()
    _assert_exact_structure(
        prefix + "1", chunker.chunk_text(prefix + "1", "module.py"), 1000
    )

    def forbidden(*args: object) -> None:
        pytest.fail("La profondita' AST non consente il fallback")

    monkeypatch.setattr(TextChunker, "chunk_text", forbidden)
    with pytest.raises(CodeChunkingError, match="ast_depth_limit"):
        chunker.chunk_text(prefix + "+1", "module.py")


def test_composition_preserves_deep_function_ancestry_and_crlf() -> None:
    depth = 48
    source = "".join("    " * i + f"def f{i}():\r\n" for i in range(depth))
    source += "    " * depth + "return 'cafe\u0301 😀'\r\n"
    result = CodeAwareChunker(chunk_size=53, overlap=52).chunk_text(source, "module.py")
    _assert_exact_structure(source, result, 53)
    assert [symbol.parent_index for symbol in result.symbols] == [None] + list(
        range(depth - 1)
    )
    assert {symbol.span.end_offset for symbol in result.symbols} == {len(source) - 2}
