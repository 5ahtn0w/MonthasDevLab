import builtins
import hashlib
import inspect
import json
import subprocess
import sys
import traceback
from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID

import pytest

from monthasdevmind.knowledge.chunking.code import (
    ChunkStrategy,
    CodeAwareChunker,
    FallbackReason,
)
from monthasdevmind.knowledge.chunking.text import Chunk, TextChunker
from monthasdevmind.knowledge.policy import FileAccessPolicy, PolicyConfig
from monthasdevmind.knowledge.policy_fingerprint import policy_fingerprint
from monthasdevmind.knowledge.state_store import compute_repository_identity
from monthasdevmind.knowledge.store import (
    AdmittedSource,
    ChunkRecord,
    CodeChunkMetadata,
    CodeDocumentMetadata,
    Cursor,
    DocumentRecord,
    EmbeddingSet,
    FrozenJSONObject,
    InvalidPublicationError,
    KnowledgeStore,
    MutationAuthorization,
    Publication,
    RevisionToken,
    StoreLimitError,
    StoreToken,
    SymbolRecord,
)
from monthasdevmind.knowledge.store._validation import path_alias_key

_REPOSITORY = "v1:" + "a" * 64
_POLICY = "p1:" + "b" * 64
_PIPELINE = "c" * 64
_PATH = Path("private-dir", "file.md")
_SOURCE = "\ufeffabcdé\r\nnext line\r\nlast line"
_NOW = datetime(2026, 1, 2, 3, 4, 5, 6, tzinfo=timezone(timedelta(hours=2)))
_STORE = UUID("5219ddef-20d3-4589-96cb-b7618e12ab1f")
_PASSIVE = "monthasdevmind.knowledge.embedding_contract"


def _source(
    text: str = _SOURCE,
    path: Path = _PATH,
    *,
    repository: str = _REPOSITORY,
    policy: str = _POLICY,
) -> AdmittedSource:
    raw = text.encode("utf-8")
    return AdmittedSource(
        repository, path, policy, hashlib.sha256(raw).hexdigest(), len(raw), text
    )


def _document(source: AdmittedSource, chunk_count: int, /, **fields) -> DocumentRecord:
    values = {
        "schema_version": 1,
        "repository_id": source.repository_id,
        "relative_path": source.relative_path,
        "content_hash": source.content_hash,
        "size_bytes": source.size_bytes,
        "policy_fingerprint": source.policy_fingerprint,
        "pipeline_fingerprint": _PIPELINE,
        "generation": 1,
        "created_at": _NOW,
        "updated_at": _NOW,
        "chunk_count": chunk_count,
        "symbol_count": 0,
        "code": None,
        "embedding_space": None,
        "metadata": {},
    }
    return DocumentRecord(**(values | fields))


def _chunks(source: AdmittedSource) -> tuple[Chunk, ...]:
    return tuple(
        TextChunker(chunk_size=10, overlap=2).chunk_text(
            source.text, source.relative_path.as_posix()
        )
    )


def test_document_accepts_f005_identity_and_serializes_utc_with_exact_wire_path(
    tmp_path,
):
    policy = FileAccessPolicy(PolicyConfig(root=tmp_path))
    identity = compute_repository_identity(tmp_path)
    source = _source(repository=identity, policy=policy_fingerprint(policy))
    document = _document(source, len(_chunks(source)), metadata={"z": 1, "a": [True]})

    assert document.created_at.tzinfo is UTC
    payload = document.to_dict()
    assert payload["schema_version"] == 1
    assert payload["repository_id"] == identity
    assert payload["relative_path"] == "private-dir/file.md"
    assert (
        payload["created_at"] == payload["updated_at"] == "2026-01-02T01:04:05.000006Z"
    )
    assert list(payload["metadata"]) == ["a", "z"]
    assert json.loads(json.dumps(payload)) == payload
    assert str(tmp_path) not in repr(document)


@pytest.mark.parametrize(
    "fields",
    [
        {"schema_version": True},
        {"schema_version": 2},
        {"repository_id": "v2:" + "a" * 64},
        {"repository_id": "v1:" + "A" * 64},
        {"policy_fingerprint": "p1:invalid"},
        {"pipeline_fingerprint": "p1:" + "a" * 64},
        {"generation": 0},
        {"chunk_count": 0},
        {"symbol_count": 1},
        {"created_at": datetime(2026, 1, 1)},
        {"updated_at": _NOW - timedelta(microseconds=1)},
    ],
)
def test_document_rejects_invalid_schema_scope_counts_and_timestamps(fields):
    with pytest.raises(InvalidPublicationError):
        _document(_source(), 1, **fields)


def test_metadata_is_deeply_immutable_and_serializes_deterministically():
    supplied = {"z": [{"name": "private-metadata"}], "a": "\u00e9"}
    publication = Publication(_source(), _PIPELINE, _chunks(_source()), supplied, None)
    document = _document(publication.source, len(publication.result), metadata=supplied)
    supplied["z"][0]["name"] = "changed"
    wire = document.metadata.to_json()
    assert wire == '{"a":"é","z":[{"name":"private-metadata"}]}'
    assert publication.metadata == FrozenJSONObject.from_json(wire)
    assert FrozenJSONObject({"x": True}) != FrozenJSONObject({"x": 1})
    clone = document.metadata.to_dict()
    clone["z"][0]["name"] = "another change"
    assert document.metadata.to_json() == wire
    with pytest.raises(FrozenInstanceError):
        document.generation = 3
    with pytest.raises(TypeError):
        document.metadata["z"][0]["name"] = "blocked"
    assert "private-metadata" not in repr(document.metadata)


@pytest.mark.parametrize(
    "value",
    [
        {1: "invalid key"},
        {"value": float("nan")},
        {"value": float("inf")},
        {"value": b"bytes"},
        {"value": ("not a JSON array",)},
        {"value": "\ud800"},
    ],
)
def test_metadata_rejects_non_json_values(value):
    with pytest.raises(InvalidPublicationError):
        FrozenJSONObject(value)


def test_metadata_rejects_cycles_duplicate_keys_and_private_decode_errors():
    cycle = []
    cycle.append(cycle)
    with pytest.raises(InvalidPublicationError):
        FrozenJSONObject({"cycle": cycle})
    for supplied in (
        '{"node":{"private-key":1,"private-key":2}}',
        '{"private-key":',
        '{"private-key":1e10000}',
    ):
        with pytest.raises(InvalidPublicationError) as failure:
            FrozenJSONObject.from_json(supplied)
        assert "private-key" not in repr(failure.value)
        assert failure.value.__context__ is None


@pytest.mark.parametrize(
    ("validate", "value"),
    [
        (Cursor, ""),
        (MutationAuthorization, b""),
        (FrozenJSONObject, {"value": object()}),
        (FrozenJSONObject.from_json, '{"value":1,"value":2}'),
    ],
)
def test_public_validation_drops_sensitive_caller_context(validate, value):
    marker = "synthetic-f008-caller-secret"
    try:
        raise RuntimeError(marker)
    except RuntimeError:
        with pytest.raises(InvalidPublicationError) as failure:
            validate(value)
    error = failure.value
    assert str(error) == "invalid_publication"
    assert repr(error) == "InvalidPublicationError('invalid_publication')"
    assert error.__cause__ is None
    assert error.__context__ is None
    assert marker not in "".join(traceback.format_exception(error))


def test_metadata_checks_canonical_byte_node_and_depth_boundaries():
    exact = {"x": "é" * 8188}
    assert len(FrozenJSONObject(exact).to_json().encode("utf-8")) == 16 * 1024
    with pytest.raises(StoreLimitError):
        FrozenJSONObject({"x": exact["x"] + "a"})
    assert len(FrozenJSONObject({"x": [None] * 1022})["x"]) == 1022
    with pytest.raises(StoreLimitError):
        FrozenJSONObject({"x": [None] * 1023})
    nested = None
    for _ in range(14):
        nested = [nested]
    FrozenJSONObject({"x": nested})
    with pytest.raises(StoreLimitError):
        FrozenJSONObject({"x": [nested]})
    large_integer = '{"x":1' + "0" * 4500 + "}"
    assert FrozenJSONObject.from_json(large_integer).to_json() == large_integer


@pytest.mark.parametrize(
    "path",
    [
        Path.cwd() / "private-file",
        Path("../private-file"),
        Path("C:private-file"),
        Path("pkg", "PRIVAT~1.PY"),
        Path("pkg", "NUL.txt"),
        Path("pkg", "file."),
        Path("pkg", "file:stream"),
    ],
)
def test_source_rejects_noncanonical_and_ambiguous_paths_without_echo(path):
    with pytest.raises(InvalidPublicationError) as failure:
        _source(path=path)
    assert str(path) not in repr(failure.value)
    assert failure.value.__context__ is None


def test_path_size_and_collision_key_do_not_change_document_identity():
    path = Path(*(16 * ["x" * 255] + ["z"]))
    with pytest.raises(StoreLimitError):
        _source(path=path)
    with pytest.raises(StoreLimitError):
        _source(path=Path("é" * 128))
    composed, decomposed = Path("É.md"), Path("e\u0301.md")
    assert path_alias_key(composed) == path_alias_key(decomposed)
    assert _source(path=composed) != _source(path=decomposed)
    upper, lower = Path("FILE.md"), Path("file.md")
    assert path_alias_key(upper) == path_alias_key(lower)
    assert _source(path=upper) != _source(path=lower)
    upper_token = RevisionToken(_STORE, _REPOSITORY, _POLICY, upper, 1, None)
    assert upper_token != replace(upper_token, relative_path=lower)


def test_source_binds_exact_utf8_bytes_and_enforces_bounds():
    source = _source()
    assert source.size_bytes > len(source.text)
    for fields in (
        {"text": source.text.replace("\r\n", "\n")},
        {"text": "\ud800"},
        {"text": "\x00"},
        {"content_hash": "d" * 64},
        {"size_bytes": source.size_bytes - 1},
    ):
        with pytest.raises(InvalidPublicationError):
            replace(source, **fields)
    with pytest.raises(StoreLimitError):
        replace(source, text="é" * (524_288 + 1))


def test_publication_preserves_f006_chunks_and_requires_opt_in_for_text():
    source = _source()
    chunks = _chunks(source)
    assert chunks[1].start_offset == chunks[0].end_offset - 2
    publication = Publication(source, _PIPELINE, chunks, {}, None)
    chunk = chunks[0]
    record = ChunkRecord(1, _REPOSITORY, _PATH, 1, chunk, _NOW, None, None)
    assert publication.result is chunks
    assert record.chunk is chunk
    assert record.chunk.chunk_id == chunk.to_dict()["chunk_id"]
    assert record.published_at.tzinfo is UTC
    assert record.to_dict()["published_at"] == "2026-01-02T01:04:05.000006Z"
    assert "content" not in record.to_dict()["chunk"]
    assert record.to_dict(include_payload=True)["chunk"] == chunk.to_dict()
    with pytest.raises(InvalidPublicationError):
        replace(record, relative_path=Path("different.md"))


def test_publication_rejects_incomplete_reordered_mismatched_or_gap_chunks():
    source = _source()
    chunks = _chunks(source)
    other = replace(source, relative_path=Path("elsewhere.md"))
    wrong_text = _source(source.text.replace("abcd", "wxyz"))
    wrong_ordinal = replace(chunks[1], ordinal=2)
    for invalid in (
        (),
        chunks[:-1],
        chunks[1:],
        (chunks[0], chunks[-1]),
        tuple(reversed(chunks)),
        (chunks[0], wrong_ordinal, *chunks[2:]),
        _chunks(other),
        _chunks(wrong_text),
    ):
        with pytest.raises(InvalidPublicationError):
            Publication(source, _PIPELINE, invalid, {}, None)
    empty = _source("")
    assert Publication(empty, _PIPELINE, (), {}, None).result == ()
    document = _document(empty, 0)
    with pytest.raises(InvalidPublicationError):
        replace(document, content_hash="d" * 64)


def test_f006_identity_is_not_rewritten_or_deduplicated_for_equal_content():
    source = _source("abcabc", Path("file.md"))
    chunks = tuple(TextChunker(3, 0).chunk_text(source.text, "file.md"))
    publication = Publication(source, _PIPELINE, chunks, {}, None)
    assert chunks[0].content_hash == chunks[1].content_hash
    assert chunks[0].chunk_id != chunks[1].chunk_id
    assert publication.result == chunks


def test_publication_retains_typed_f007_structure_and_fallback():
    path = Path("pkg", "sensitive.py")
    source = _source(
        "class Private:\r\n    def work(self):\r\n        return 1\r\n", path
    )
    result = CodeAwareChunker().chunk_text(source.text, path.as_posix())
    publication = Publication(source, _PIPELINE, result, {}, None)
    code = CodeDocumentMetadata(
        result.language, result.strategy, result.fallback_reason
    )
    document = _document(
        source, len(result.chunks), code=code, symbol_count=len(result.symbols)
    )
    symbol = SymbolRecord(1, _REPOSITORY, path, 1, 1, result.symbols[1])
    owned = next(item for item in result.chunks if item.symbol_index == 1)
    chunk_metadata = CodeChunkMetadata(
        owned.start_line, owned.end_line, owned.symbol_index
    )
    record = ChunkRecord(
        1, _REPOSITORY, path, 1, owned.chunk, _NOW, chunk_metadata, None
    )
    assert publication.result is result
    assert result.strategy is ChunkStrategy.PYTHON_AST
    assert symbol.to_dict()["symbol"] == result.to_dict()["symbols"][1]
    assert document.to_dict()["code"]["fallback_reason"] is None
    assert record.to_dict()["code"]["symbol_index"] == 1
    with pytest.raises(InvalidPublicationError):
        replace(symbol, symbol_index=0)
    with pytest.raises(InvalidPublicationError):
        replace(record, code=CodeChunkMetadata(1, 1, 1))
    with pytest.raises(InvalidPublicationError):
        replace(code, fallback_reason=FallbackReason.INVALID_SYNTAX)

    fallback = CodeAwareChunker().chunk_text(_SOURCE, _PATH.as_posix())
    assert Publication(_source(), _PIPELINE, fallback, {}, None).result is fallback
    assert fallback.fallback_reason is FallbackReason.UNSUPPORTED_LANGUAGE
    assert all("content" not in row["chunk"] for row in fallback.to_dict()["chunks"])
    assert "Private" not in repr(symbol)


def test_tokens_distinguish_presence_and_absence_and_redact_authorization():
    present = RevisionToken(_STORE, _REPOSITORY, _POLICY, _PATH, 3, None)
    absent = RevisionToken(_STORE, _REPOSITORY, _POLICY, _PATH, None, 0)
    store = StoreToken(_STORE, _REPOSITORY, _POLICY, 3)
    authorization = MutationAuthorization(b"private-evidence")
    assert present != absent and present.generation == store.store_revision
    for fields in (
        {"generation": None},
        {"store_revision": 3},
        {"generation": 0},
        {"generation": True},
        {"store_id": UUID(int=0)},
    ):
        with pytest.raises(InvalidPublicationError):
            replace(present, **fields)
    with pytest.raises(StoreLimitError):
        replace(store, store_revision=2**63)
    with pytest.raises(InvalidPublicationError):
        MutationAuthorization(True)
    for item in (present, absent, store, authorization, _source()):
        assert all(
            secret not in repr(item)
            for secret in ("private", _REPOSITORY, _POLICY, str(_STORE), _SOURCE)
        )


def test_embedding_values_fail_closed_without_passive_module(monkeypatch):
    real_import = builtins.__import__

    def import_without_passive(name, *args, **kwargs):
        if name == _PASSIVE:
            raise ModuleNotFoundError("private-trace", name=name)
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", import_without_passive)
    with pytest.raises(InvalidPublicationError) as failure:
        EmbeddingSet(object(), ())
    assert failure.value.__context__ is None
    assert "private-trace" not in repr(failure.value)
    source = _source()
    assert Publication(source, _PIPELINE, _chunks(source), {}, None).embeddings is None


def test_knowledge_store_protocol_requires_explicit_mutation_grants():
    for name in ("upsert_document", "replace_chunks", "delete_document", "invalidate"):
        signature = inspect.signature(getattr(KnowledgeStore, name))
        for parameter in ("expected", "authorization"):
            assert (
                signature.parameters[parameter].kind is inspect.Parameter.KEYWORD_ONLY
            )
            assert signature.parameters[parameter].default is inspect.Parameter.empty
    page = inspect.signature(KnowledgeStore.iterate_chunks)
    assert page.parameters["limit"].default == 50
    assert page.parameters["include_embedding"].default is False


def test_import_has_no_data_io_and_neither_loads_sqlite_nor_embedding_contract(
    tmp_path,
):
    script = """
import sys

def require_pure_import(event, args):
    if event in {"socket.connect", "sqlite3.connect", "subprocess.Popen", "os.mkdir"}:
        raise AssertionError(event)
    if event == "open":
        name, _, flags = args
        if not isinstance(name, str) or not name.endswith((".py", ".pyc", ".pyd", ".so")):
            raise AssertionError(event)
        if flags & 3:
            raise AssertionError("write")

sys.addaudithook(require_pure_import)
import monthasdevmind.knowledge.store
assert "sqlite3" not in sys.modules
assert "monthasdevmind.knowledge.embedding_contract" not in sys.modules
assert "monthasdevmind.knowledge.embeddings" not in sys.modules
"""
    completed = subprocess.run(
        [sys.executable, "-B", "-c", script],
        cwd=tmp_path,
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr
    assert list(tmp_path.iterdir()) == []
