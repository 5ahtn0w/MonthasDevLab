import builtins
import io
import json
import logging
import os
import socket
import sqlite3
import struct
import traceback
from contextlib import closing, contextmanager
from dataclasses import replace
from hashlib import sha256
from math import fsum
from pathlib import Path

import pytest

from monthasdevmind.knowledge.chunking.code import (
    ChunkStrategy,
    CodeAwareChunker,
    SymbolKind,
)
from monthasdevmind.knowledge.embeddings import (
    DeterministicHashProvider,
    EmbeddingProviderError,
    EmbeddingValidationError,
)
from monthasdevmind.knowledge.policy_fingerprint import policy_fingerprint
from monthasdevmind.knowledge.protected_io import open_protected_binary
from monthasdevmind.knowledge.snapshot import collect_snapshot
from monthasdevmind.knowledge.state_store import (
    RepositoryStateStore,
    compute_repository_identity,
)
from monthasdevmind.knowledge.store import (
    EmbeddingSet,
    FrozenJSONObject,
    InvalidPublicationError,
    MutationAction,
    MutationAuthorization,
    MutationDeniedError,
    OpenMode,
    Publication,
    RevisionConflictError,
    SourceChangedError,
    SourceDeniedError,
    SQLiteKnowledgeStore,
    StoreCorruptionError,
)
from monthasdevmind.knowledge.store import _sqlite as backend
from monthasdevmind.tests import test_knowledge_store_sqlite

store_setup = test_knowledge_store_sqlite.setup
windows_user_owner = test_knowledge_store_sqlite.windows_user_owner

_PATH = Path("example.py")
_SOURCE_MARKER = "synthetic-source-e02"
_METADATA_MARKER = "synthetic-metadata-e02"
_GRANT_MARKER = "synthetic-credential-e02"
_GRANT = MutationAuthorization(_GRANT_MARKER.encode())
_TEXT = "\r\n".join(
    (
        f"\ufeff# {_SOURCE_MARKER} \u00e9 \U0001f680",
        "",
        "def outer():",
        '    """Documentation \u00e9."""',
        "    def inner():",
        '        return "\U0001f680"',
        "    return inner()",
        "",
        "class Example:",
        '    """Class documentation."""',
        "    def method(self):",
        "        return outer()",
        "",
        "def tail():",
        "    return 17",
        "",
    )
)
_RAW = _TEXT.encode("utf-8")
_CHANGED = _RAW.replace(b"17", b"2026")
_SPACE = ("local", "sha256-expand", "v1", 256, "l2-unit-v1")


class _Authorizer:
    def __init__(self, root, db, policy):
        self.repository = compute_repository_identity(root)
        self.fingerprint = policy_fingerprint(policy)
        self.db = db
        self.calls = []
        self.enabled = True

    def authorize(
        self, authorization, /, *, action, repository_id, target, policy_fingerprint
    ):
        self.calls.append((action, target))
        return (
            self.enabled
            and authorization == _GRANT
            and repository_id == self.repository
            and policy_fingerprint == self.fingerprint
            and (action, target)
            in {(MutationAction.CREATE, self.db), (MutationAction.UPSERT, _PATH)}
        )


@pytest.fixture
def pipeline(store_setup, monkeypatch, caplog):
    root, db, policy, _ = store_setup
    source_path = root / _PATH
    source_path.write_bytes(_RAW)
    baseline_db = db.with_name("baseline.sqlite3")
    baseline = collect_snapshot(policy)
    with RepositoryStateStore(baseline_db, root) as state:
        state.commit_baseline(baseline, expected_baseline_id=None)
        snapshots = state.list_snapshots()
    baseline_bytes = baseline_db.read_bytes()
    authorizer = _Authorizer(root, db, policy)
    attempts = []

    def reject_network(*args, **kwargs):
        attempts.append(True)
        pytest.fail("the local pipeline attempted socket I/O")

    caplog.set_level(logging.DEBUG)
    with monkeypatch.context() as guards:
        for name in ("socket", "getaddrinfo", "gethostbyname", "create_connection"):
            guards.setattr(socket, name, reject_network)
        with closing(
            SQLiteKnowledgeStore.create(
                db, policy, authorizer=authorizer, authorization=_GRANT
            )
        ) as store:
            assert authorizer.calls == [(MutationAction.CREATE, db)]
            yield store, root, db, policy, authorizer
        assert not attempts
    with RepositoryStateStore(baseline_db, root) as state:
        assert state.load_baseline() == baseline
        assert state.list_snapshots() == snapshots
    assert baseline_db.read_bytes() == baseline_bytes
    assert set(root.parent.rglob("*")) == {
        root,
        source_path,
        db.parent,
        db,
        baseline_db,
    }
    with open_protected_binary(source_path, policy) as handle:
        assert b"".join(handle.iter_chunks()) == _RAW
    for phase in ("setup", "call", "teardown"):
        for record in caplog.get_records(phase):
            _assert_redacted(logging.Formatter().format(record), root)


def _candidate(store, *, provider=None, chunk_size=96):
    source = store.admit_source(_PATH)
    result = CodeAwareChunker(chunk_size, 0).chunk_text(source.text, _PATH.as_posix())
    if provider is None:
        provider = DeterministicHashProvider(batch_size=2)
    vectors = provider.embed_texts(tuple(item.chunk.content for item in result.chunks))
    manifest = json.dumps(
        {
            "schema_version": 1,
            "chunker": "python-ast",
            "chunker_revision": "97d956f",
            "chunk_size": chunk_size,
            "overlap": 0,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return Publication(
        source,
        sha256(manifest.encode()).hexdigest(),
        result,
        FrozenJSONObject({"tag": _METADATA_MARKER}),
        EmbeddingSet(provider.space, tuple(vectors)),
    )


def _publish(store, candidate, expected):
    return store.upsert_document(candidate, expected=expected, authorization=_GRANT)


def _assert_redacted(diagnostic, root):
    for marker in (_SOURCE_MARKER, _METADATA_MARKER, _GRANT_MARKER, str(root)):
        assert marker not in diagnostic


def _assert_safe_error(error, root):
    _assert_redacted("".join(traceback.format_exception(error)) + repr(error), root)
    assert error.__cause__ is None
    assert error.__context__ is None
    assert not getattr(error, "__notes__", ())


def _assert_generation(store, publication, document):
    assert store.get_document(_PATH) == document
    result = publication.result
    assert document.content_hash == publication.source.content_hash
    assert document.size_bytes == publication.source.size_bytes
    assert document.chunk_count == len(result.chunks)
    assert document.symbol_count == len(result.symbols)
    assert document.metadata == publication.metadata
    assert document.embedding_space.identity == _SPACE
    assert (
        document.code.language,
        document.code.strategy,
        document.code.fallback_reason,
    ) == (
        "python",
        ChunkStrategy.PYTHON_AST,
        None,
    )
    chunks = store.iterate_chunks(path=_PATH, include_embedding=True)
    symbols = store.iterate_symbols(_PATH)
    assert chunks.next_cursor is None and symbols.next_cursor is None
    for symbol_index, (record, symbol) in enumerate(
        zip(symbols.items, result.symbols, strict=True)
    ):
        assert record.generation == document.generation
        assert record.symbol_index == symbol_index
        assert record.symbol == symbol
    for record, item, vector in zip(
        chunks.items, result.chunks, publication.embeddings.vectors, strict=True
    ):
        assert record.generation == document.generation
        assert record.chunk == item.chunk
        assert record.code.symbol_index == item.symbol_index
        assert (record.code.start_line, record.code.end_line) == (
            item.start_line,
            item.end_line,
        )
        assert record.embedding.space == vector.space
        assert record.embedding.content_hash == item.chunk.content_hash
        assert struct.pack("<256d", *record.embedding.values) == struct.pack(
            "<256d", *vector.values
        )
        assert store.get_chunk(item.chunk.chunk_id, include_embedding=True) == record


def test_pipeline_admits_once_and_round_trips_exact_structural_vectors(
    pipeline, monkeypatch
):
    store, root, db, policy, authorizer = pipeline
    assert root not in db.parents
    source_path = root / _PATH
    original_stat = source_path.stat()
    assert policy.evaluate_path(source_path).allowed
    expected = store.observe(_PATH)
    reads = []
    opens = []
    real_protected_open = backend.open_protected_binary
    inside_protection = False

    @contextmanager
    def traced_protected_open(path, access_policy):
        nonlocal inside_protection
        assert access_policy is policy
        inside_protection = True
        try:
            with real_protected_open(path, access_policy) as handle:
                reads.append(path)
                yield handle
        finally:
            inside_protection = False

    def guard_open(original, *, low_level=False):
        def guarded(file, mode="r", *args, **kwargs):
            if (
                not isinstance(file, int)
                and Path(os.fsdecode(file)).absolute() == source_path
            ):
                assert low_level and inside_protection
                assert not mode & (
                    os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
                )
                opens.append(source_path)
            return original(file, mode, *args, **kwargs)

        return guarded

    with monkeypatch.context() as guards:
        guards.setattr(backend, "open_protected_binary", traced_protected_open)
        guards.setattr(builtins, "open", guard_open(builtins.open))
        guards.setattr(io, "open", guard_open(io.open))
        guards.setattr(os, "open", guard_open(os.open, low_level=True))
        publication = _candidate(store)
        assert reads == opens == [source_path]
        document = _publish(store, publication, expected)
        assert reads == opens == [source_path] * 2  # Admission and revalidation.

    assert authorizer.calls[-1:] == [(MutationAction.UPSERT, _PATH)]
    assert publication.source.text == _TEXT
    assert document.content_hash == sha256(_RAW).hexdigest()
    assert document.size_bytes == len(_RAW)
    result = publication.result
    assert result.strategy is ChunkStrategy.PYTHON_AST
    assert [
        (symbol.symbol_name, symbol.symbol_kind, symbol.parent_index)
        for symbol in result.symbols
    ] == [
        ("outer", SymbolKind.FUNCTION, None),
        ("inner", SymbolKind.FUNCTION, 0),
        ("Example", SymbolKind.CLASS, None),
        ("method", SymbolKind.METHOD, 2),
        ("tail", SymbolKind.FUNCTION, None),
    ]
    assert result.symbols[1].span.start_offset == _TEXT.index("    def inner")
    assert result.symbols[2].span.start_offset == _TEXT.index("class Example")
    docstring = result.symbols[0].docstring_span
    assert _TEXT[docstring.start_offset : docstring.end_offset] == (
        '"""Documentation \u00e9."""'
    )
    chunks = [item.chunk for item in result.chunks]
    vectors = publication.embeddings.vectors
    assert len(chunks) > 2
    assert "".join(chunk.content for chunk in chunks) == _TEXT
    end = 0
    for ordinal, (item, vector) in enumerate(zip(result.chunks, vectors, strict=True)):
        chunk = item.chunk
        assert chunk.ordinal == ordinal
        assert chunk.start_offset == end
        end = chunk.end_offset
        assert chunk.content == _TEXT[chunk.start_offset : end]
        if item.symbol_index is not None:
            span = result.symbols[item.symbol_index].span
            assert span.start_offset <= chunk.start_offset < end <= span.end_offset
        assert (
            vector.content_hash
            == chunk.content_hash
            == sha256(chunk.content.encode("utf-8")).hexdigest()
        )
        assert vector.space.identity == _SPACE
        assert len(vector.values) == 256
        assert abs(fsum(value * value for value in vector.values) - 1) <= 1e-12
    assert end == len(_TEXT)
    assert source_path.stat().st_mtime_ns == original_stat.st_mtime_ns
    assert store.observe(_PATH).generation == document.generation == 1
    store.close()
    with closing(
        SQLiteKnowledgeStore.open(
            db, policy, mode=OpenMode.READ_ONLY, authorizer=authorizer
        )
    ) as reader:
        _assert_generation(reader, publication, document)
    with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as conn:
        stored = dict(conn.execute("SELECT chunk_id, payload FROM vectors"))
        assert stored == {
            chunk.chunk_id: struct.pack("<256d", *vector.values)
            for chunk, vector in zip(chunks, vectors, strict=True)
        }


@pytest.fixture
def published(pipeline):
    store, _, _, _, _ = pipeline
    absent = store.observe(_PATH)
    publication = _candidate(store)
    document = _publish(store, publication, absent)
    token = store.observe_store()
    revision = store.observe(_PATH)
    return publication, document, token, revision, absent


@pytest.mark.parametrize(
    ("fault", "error"),
    [
        ("dimension", EmbeddingValidationError),
        ("hash", InvalidPublicationError),
        ("space", InvalidPublicationError),
        ("missing", InvalidPublicationError),
        ("extra", InvalidPublicationError),
    ],
)
def test_invalid_embedding_candidate_never_reaches_mutation(
    pipeline, published, monkeypatch, fault, error
):
    store, root, db, _, authorizer = pipeline
    publication, document, token, revision, _ = published
    before = db.read_bytes()
    calls = list(authorizer.calls)
    space = publication.embeddings.space
    first, *rest = publication.embeddings.vectors

    def no_write(*args, **kwargs):
        pytest.fail("invalid embeddings reached SQLite insertion")

    monkeypatch.setattr(backend, "_insert", no_write)
    with pytest.raises(error) as failure:
        match fault:
            case "dimension":
                vectors = (replace(first, values=first.values[:-1]), *rest)
            case "hash":
                vectors = (
                    replace(first, content_hash=sha256(b"wrong chunk").hexdigest()),
                    *rest,
                )
            case "space":
                vectors = (replace(first, space=replace(space, version="v2")), *rest)
            case "missing":
                vectors = tuple(rest)
            case "extra":
                vectors = (first, first, *rest)
        invalid = replace(publication, embeddings=EmbeddingSet(space, vectors))
        _publish(store, invalid, revision)

    _assert_safe_error(failure.value, root)
    assert authorizer.calls == calls
    assert db.read_bytes() == before
    assert store.observe_store() == token
    _assert_generation(store, publication, document)


@pytest.mark.parametrize(
    ("fault", "error"),
    [
        ("stale", RevisionConflictError),
        ("policy", SourceDeniedError),
        ("changed", SourceChangedError),
        ("authorization", MutationDeniedError),
    ],
)
def test_publication_rejection_preserves_previous_generation(
    pipeline, published, monkeypatch, fault, error
):
    store, root, db, _, authorizer = pipeline
    publication, document, token, revision, absent = published
    candidate = _candidate(store, chunk_size=64)
    before = db.read_bytes()
    calls = len(authorizer.calls)
    reads = []
    read_source = store._read_source

    def traced_read(path):
        reads.append(path)
        return read_source(path)

    monkeypatch.setattr(store, "_read_source", traced_read)
    source_path = root / _PATH
    try:
        if fault == "policy":
            source_path.write_bytes(_RAW + b"\x00")
        elif fault == "changed":
            source_path.write_bytes(_CHANGED)
        elif fault == "authorization":
            authorizer.enabled = False
        with pytest.raises(error) as failure:
            _publish(store, candidate, absent if fault == "stale" else revision)
        _assert_safe_error(failure.value, root)
        assert reads == ([] if fault == "authorization" else [_PATH])
        assert authorizer.calls[calls:] == [(MutationAction.UPSERT, _PATH)]
        assert store.observe(_PATH) == revision
        assert store.observe_store() == token
        assert db.read_bytes() == before
    finally:
        if fault in {"policy", "changed"}:
            source_path.write_bytes(_RAW)
    _assert_generation(store, publication, document)


def test_source_admission_denies_external_symlink(pipeline, published, monkeypatch):
    store, root, db, policy, authorizer = pipeline
    publication, document, token, _, _ = published
    external = root.parent / "outside.py"
    link = root / "linked.py"
    external.write_bytes(_RAW)
    before = db.read_bytes()
    calls = list(authorizer.calls)
    try:
        try:
            link.symlink_to(external)
        except OSError as error:
            if getattr(error, "winerror", None) == 1314:
                pytest.skip("Windows runner lacks symbolic link creation privilege")
            raise

        def no_open(*args, **kwargs):
            pytest.fail("denied link reached protected binary open")

        assert not policy.evaluate_path(link).allowed
        with monkeypatch.context() as guards:
            guards.setattr(backend, "open_protected_binary", no_open)
            with pytest.raises(SourceDeniedError) as failure:
                store.admit_source(Path(link.name))
        _assert_safe_error(failure.value, root)
        assert authorizer.calls == calls
        assert db.read_bytes() == before
        assert store.observe_store() == token
        _assert_generation(store, publication, document)
    finally:
        link.unlink(missing_ok=True)
        external.unlink()


def test_sqlite_failure_after_insertion_rolls_back_complete_generation(
    pipeline, published, monkeypatch
):
    store, root, db, policy, authorizer = pipeline
    publication, document, token, revision, _ = published
    candidate = _candidate(store, chunk_size=64)
    before = db.read_bytes()
    calls = []
    insert = backend._insert

    with closing(
        SQLiteKnowledgeStore.open(
            db, policy, mode=OpenMode.READ_ONLY, authorizer=authorizer
        )
    ) as reader:

        def insert_then_fail(conn, *args):
            calls.append(True)
            insert(conn, *args)
            assert conn.in_transaction
            assert conn.execute("SELECT COUNT(*) FROM vectors").fetchone() == (
                len(candidate.embeddings.vectors),
            )
            _assert_generation(reader, publication, document)
            conn.execute("INSERT INTO documents (path) VALUES (?)", (_SOURCE_MARKER,))

        monkeypatch.setattr(backend, "_insert", insert_then_fail)
        with pytest.raises(StoreCorruptionError) as failure:
            _publish(store, candidate, revision)
        _assert_safe_error(failure.value, root)
        assert calls == [True]
        assert db.read_bytes() == before
        assert reader.observe_store() == token
        _assert_generation(reader, publication, document)


def test_late_provider_failure_does_not_publish_or_fall_back(pipeline, published):
    store, root, db, _, authorizer = pipeline
    publication, document, token, revision, _ = published
    before = db.read_bytes()
    calls = list(authorizer.calls)
    batches = []

    class FailSecondBatch(DeterministicHashProvider):
        def _embed_batch(self, texts, /, *, content_hashes, timeout_seconds):
            batches.append(content_hashes)
            if len(batches) == 2:
                raise RuntimeError(f"{root} {_SOURCE_MARKER} {_GRANT_MARKER}")
            return super()._embed_batch(
                texts, content_hashes=content_hashes, timeout_seconds=timeout_seconds
            )

    with pytest.raises(EmbeddingProviderError) as failure:
        candidate = _candidate(store, provider=FailSecondBatch(batch_size=1))
        _publish(store, candidate, revision)
    _assert_safe_error(failure.value, root)
    assert batches == [
        (vector.content_hash,) for vector in publication.embeddings.vectors[:2]
    ]
    assert authorizer.calls == calls
    assert store.observe_store() == token
    assert db.read_bytes() == before
    _assert_generation(store, publication, document)


def test_stale_publication_does_not_retain_callers_sensitive_exception(
    pipeline, published
):
    store, root, db, _, _ = pipeline
    publication, document, token, _, absent = published
    before = db.read_bytes()
    try:
        raise RuntimeError(
            f"{root} {_SOURCE_MARKER} {_METADATA_MARKER} {_GRANT_MARKER}"
        )
    except RuntimeError:
        with pytest.raises(RevisionConflictError) as failure:
            _publish(store, publication, absent)
    assert db.read_bytes() == before
    assert store.observe_store() == token
    _assert_generation(store, publication, document)
    if failure.value.__context__ is not None:
        pytest.fail("F008 revision conflict retained a caller exception", pytrace=False)
    _assert_safe_error(failure.value, root)


def test_replay_is_noop_and_edit_replaces_old_chunks_and_vectors(pipeline, published):
    store, root, db, _, _ = pipeline
    first, document, token, revision, _ = published
    replay = _candidate(store, provider=DeterministicHashProvider(batch_size=3))
    assert replay.result == first.result
    assert replay.embeddings == first.embeddings
    assert _publish(store, replay, revision) == document
    assert store.observe(_PATH) == revision
    assert store.observe_store() == token

    source_path = root / _PATH
    source_path.write_bytes(_CHANGED)
    try:
        with pytest.raises(SourceChangedError) as failure:
            store.get_document(_PATH)
        _assert_safe_error(failure.value, root)
        updated = _candidate(store)
        assert updated.source.content_hash == sha256(_CHANGED).hexdigest()
        assert updated.source.content_hash != first.source.content_hash
        new_document = _publish(store, updated, revision)
        assert new_document.generation == document.generation + 1
        assert store.observe_store().store_revision == token.store_revision + 1
        before = db.read_bytes()
        with pytest.raises(RevisionConflictError) as failure:
            _publish(store, updated, revision)
        _assert_safe_error(failure.value, root)
        assert db.read_bytes() == before
        _assert_generation(store, updated, new_document)
        new_ids = {item.chunk.chunk_id for item in updated.result.chunks}
        old_ids = {item.chunk.chunk_id for item in first.result.chunks}
        assert old_ids - new_ids and old_ids & new_ids
        for removed in old_ids - new_ids:
            assert store.get_chunk(removed, include_embedding=True) is None
        with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as conn:
            assert set(conn.execute("SELECT chunk_id, generation FROM vectors")) == {
                (chunk_id, new_document.generation) for chunk_id in new_ids
            }
    finally:
        source_path.write_bytes(_RAW)
