import logging
import socket
import sqlite3
import struct
import traceback
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime
from math import fsum, sqrt
from pathlib import Path
from uuid import UUID

import pytest

from monthasdevmind.knowledge.chunking.text import TextChunker
from monthasdevmind.knowledge.embeddings import (
    DeterministicHashProvider,
    EmbeddingCancelledError,
    EmbeddingProvider,
    EmbeddingSpace,
    EmbeddingTimeoutError,
    EmbeddingUnavailableError,
    EmbeddingVector,
    ProviderRegistry,
)
from monthasdevmind.knowledge.policy import FileAccessPolicy, PolicyConfig
from monthasdevmind.knowledge.search import semantic
from monthasdevmind.knowledge.search.semantic import (
    IncompatibleEmbeddingSpaceError,
    IncompleteCoverageError,
    IndexCorruptionError,
    IndexNotReadyError,
    InvalidQueryError,
    InvalidQueryVectorError,
    InvalidSearchArgumentError,
    ReadinessDescriptor,
    SearchAccessDeniedError,
    SearchCancelledError,
    SearchConfigurationError,
    SearchDependencyError,
    SearchLimitError,
    SearchPolicyChangedError,
    SearchSourceChangedError,
    SearchTimeoutError,
    SearchUnavailableError,
    SemanticSearch,
    StaleReadinessError,
    StaleSearchError,
)
from monthasdevmind.knowledge.snapshot import collect_snapshot
from monthasdevmind.knowledge.state_store import RepositoryStateStore
from monthasdevmind.knowledge.store import (
    ChunkRecord,
    Cursor,
    EmbeddingSet,
    FrozenJSONObject,
    Page,
    PolicyMismatchError,
    SourceDeniedError,
    StoreBusyError,
    StoreCancelledError,
    StoreCorruptionError,
    StoreIOError,
    StoreToken,
)
from monthasdevmind.tests import test_knowledge_store_sqlite as store_tests

store_setup = store_tests.setup
windows_user_owner = store_tests.windows_user_owner

_SPACE = EmbeddingSpace(provider="local", model="axes", version="v1", dimension=2)
_OTHER = replace(_SPACE, version="v2")
_TOKEN = StoreToken(UUID(int=4), "v1:" + "a" * 64, "p1:" + "b" * 64, 10)
_NOW = datetime(2026, 12, 10, tzinfo=UTC)
_QUERY = "  caf\u00e9\r\n\U0001f680  "
_SECRET = "SENSITIVE_SEARCH_SENTINEL"


class _Provider(EmbeddingProvider):
    def __init__(self, space=_SPACE):
        super().__init__(space=space)
        self.calls = []

    def _embed_batch(self, texts, /, *, content_hashes, timeout_seconds):
        self.calls.append(texts)
        axes = {"0": (0.0, 1.0), "-": (-1.0, 0.0)}
        positive = (1.0,) + (0.0,) * (self.space.dimension - 1)
        return tuple((i, axes.get(text[:1], positive)) for i, text in enumerate(texts))


def _registry(*providers):
    registry = ProviderRegistry()
    for provider in providers:
        registry.register(provider)
    return registry


def _publish(setup, writer, provider, path, text, *, size=1000, code=False):
    (setup[0] / path).write_bytes(text.encode("utf-8"))
    publication = store_tests._publication(writer, path, code=code, size=size)
    chunks = (
        tuple(item.chunk for item in publication.result.chunks)
        if code
        else publication.result
    )
    if provider is not None:
        vectors = provider.embed_texts([chunk.content for chunk in chunks])
        publication = replace(
            publication, embeddings=EmbeddingSet(provider.space, tuple(vectors))
        )
    writer.upsert_document(
        publication, expected=writer.observe(path), authorization=store_tests._GRANT
    )
    return publication, chunks


class _Index:
    def __init__(self, records=(), *, backend=None, token=_TOKEN):
        self.records = tuple(records)
        self.by_id = {row.chunk.chunk_id: row for row in self.records}
        self.backend = backend
        self.token = token
        self.observations = 0
        self.pages = []
        self.lookups = []
        self.before_page = lambda: None
        self.before_get = lambda: None
        self.before_observe = lambda: None

    def observe_store(self):
        self.observations += 1
        self.before_observe()
        return self.token if self.backend is None else self.backend.observe_store()

    def iterate_chunks(self, *, space, path=None, limit=32, cursor=None):
        self.pages.append((space, path, limit, cursor))
        self.before_page()
        if self.backend is not None:
            return self.backend.iterate_chunks(
                space=space, path=path, limit=limit, cursor=cursor
            )
        start = 0 if cursor is None else int(cursor.value)
        stop = start + limit
        return Page(
            self.records[start:stop],
            Cursor(str(stop)) if stop < len(self.records) else None,
        )

    def get_chunk(self, chunk_id, /):
        self.lookups.append(chunk_id)
        self.before_get()
        if self.backend is not None:
            return self.backend.get_chunk(chunk_id)
        return self.by_id.get(chunk_id)


def _record(path="item.py", content="+xx", *, space=_SPACE):
    (chunk,) = TextChunker(max(2, len(content)), 0).chunk_text(content, path)
    vector = EmbeddingVector(
        space=space,
        content_hash=chunk.content_hash,
        values=(1.0,) + (0.0,) * (space.dimension - 1),
    )
    return ChunkRecord(
        1, _TOKEN.repository_id, Path(path), 7, chunk, _NOW, None, vector
    )


def _searcher(index, count, *, provider=None, token=_TOKEN, **scope):
    provider = _Provider() if provider is None else provider
    return SemanticSearch(
        index=index,
        providers=_registry(provider),
        readiness=ReadinessDescriptor(
            store_token=token, space=provider.space, expected_chunks=count, **scope
        ),
    )


def _assert_safe(error, *secrets):
    assert error.__cause__ is error.__context__ is None
    rendered = "".join(traceback.format_exception(error))
    for secret in (_SECRET, _QUERY, *secrets):
        assert secret not in rendered


def test_real_read_only_store_ranks_three_signs_and_exact_ties_across_pages(
    store_setup, monkeypatch, caplog
):
    provider = _Provider()
    path = Path("a.py")
    text = "+abc0abc-abc" * 35

    def reject_network(*_args, **_kwargs):
        pytest.fail("local search attempted network I/O")

    for name in ("socket", "getaddrinfo", "gethostbyname", "create_connection"):
        monkeypatch.setattr(socket, name, reject_network)
    with closing(store_tests._create(store_setup)) as writer:
        _, chunks = _publish(store_setup, writer, provider, path, text, size=4)
        _publish(store_setup, writer, _Provider(_OTHER), Path("b.py"), "+.other")
        _publish(store_setup, writer, None, Path("c.py"), "not embedded")
        token = writer.observe_store()
    provider.calls.clear()
    with closing(store_tests._open(store_setup)) as reader:
        index = _Index(backend=semantic._F008VectorIndex(reader))
        search = _searcher(index, 105, token=token, provider=provider)
        hits = search.search(_QUERY, space=_SPACE, top_k=100)
        again = search.search(_QUERY, space=_SPACE, top_k=100)
        first = search.search(_QUERY, space=_SPACE, top_k=1)
        assert reader.observe_store() == token

    expected = sorted(
        chunks, key=lambda row: ("+0-".index(row.content[0]), row.chunk_id)
    )[:100]
    assert [row.to_dict() for row in hits] == [row.to_dict() for row in again]
    assert first == hits[:1]
    assert [row.chunk_id for row in hits] == [row.chunk_id for row in expected]
    assert [row.score for row in hits] == [1.0] * 35 + [0.0] * 35 + [-1.0] * 30
    assert [row.rank for row in hits] == list(range(1, 101))
    for hit, chunk in zip(hits, expected, strict=True):
        assert hit.source_file == path
        assert hit.excerpt == chunk.content[:-1]
        assert hit.metadata.start_offset == chunk.start_offset
        assert hit.metadata.end_offset == chunk.end_offset
        assert hit.metadata.start_line is hit.metadata.end_line is None
        assert set(hit.to_dict()) == {
            "schema_version",
            "chunk_id",
            "score",
            "rank",
            "source_file",
            "excerpt",
            "metadata",
        }
    assert provider.calls == [(_QUERY,)] * 3
    assert len(index.pages) == 12 and len(index.lookups) == 201
    assert {limit for _, _, limit, _ in index.pages} == {32}
    assert _QUERY not in caplog.text


@pytest.mark.parametrize(
    ("source", "suffix", "expected"),
    [
        (Path("a.py"), None, ["a.py"]),
        (None, ".py", ["a.py"]),
        (Path("a.py"), ".py", ["a.py"]),
        (Path("a.py"), ".PY", []),
        (Path("A.py"), None, []),
    ],
)
def test_real_exact_filters_and_bounded_f007_excerpt(
    store_setup, source, suffix, expected
):
    provider = _Provider()
    content = "# " + "\u00e9" * 300 + "\r\n"
    with closing(store_tests._create(store_setup)) as writer:
        _publish(store_setup, writer, provider, Path("a.py"), content, code=True)
        _publish(store_setup, writer, provider, Path("z.txt"), "z")
        token = writer.observe_store()
    with closing(store_tests._open(store_setup)) as reader:
        index = _Index(backend=semantic._F008VectorIndex(reader))
        search = _searcher(
            index,
            len(expected),
            provider=provider,
            token=token,
            source_file=source,
            file_suffix=suffix,
        )
        hits = search.search(
            "query", space=_SPACE, source_file=source, file_suffix=suffix
        )
    assert [hit.source_file.as_posix() for hit in hits] == expected
    for hit in hits:
        assert hit.excerpt == content[:240]
        assert hit.metadata.start_line == hit.metadata.end_line == 1
    assert index.observations == 2
    assert len(index.pages) == 1


def test_real_ready_empty_requires_query_page_and_final_token(store_setup):
    provider = _Provider()
    with closing(store_tests._create(store_setup)) as writer:
        _publish(store_setup, writer, None, Path("unembedded.py"), "x")
        token = writer.observe_store()
    with closing(store_tests._open(store_setup)) as reader:
        index = _Index(backend=semantic._F008VectorIndex(reader))
        assert (
            _searcher(index, 0, token=token, provider=provider).search(
                _QUERY, space=_SPACE
            )
            == []
        )
        with pytest.raises(IncompleteCoverageError):
            _searcher(index, 1, token=token).search(_QUERY, space=_SPACE)
    assert provider.calls == [(_QUERY,)]
    assert index.observations == 3 and len(index.pages) == 2
    assert index.lookups == []


@pytest.mark.parametrize(
    ("query", "kwargs", "error"),
    [
        (None, {}, InvalidQueryError),
        ("", {}, InvalidQueryError),
        ("\u2003\r\n", {}, InvalidQueryError),
        ("\ud800", {}, InvalidQueryError),
        ("q" * 8193, {}, SearchLimitError),
        ("\u00e9" * 4097, {}, SearchLimitError),
        ("q", {"top_k": 0}, InvalidSearchArgumentError),
        ("q", {"top_k": 101}, InvalidSearchArgumentError),
        ("q", {"top_k": True}, InvalidSearchArgumentError),
        ("q", {"top_k": 1.0}, InvalidSearchArgumentError),
        ("q", {"space": None}, InvalidSearchArgumentError),
        ("q", {"source_file": Path("..") / _SECRET}, InvalidSearchArgumentError),
        ("q", {"source_file": "item.py"}, InvalidSearchArgumentError),
        ("q", {"file_suffix": ".tar.gz"}, InvalidSearchArgumentError),
        ("q", {"file_suffix": ".p y"}, InvalidSearchArgumentError),
    ],
)
def test_bad_input_fails_without_readiness_or_provider_calls(query, kwargs, error):
    index = _Index()
    provider = _Provider()
    options = {"space": _SPACE, **kwargs}
    with pytest.raises(error) as caught:
        _searcher(index, 0, provider=provider).search(query, **options)
    _assert_safe(caught.value)
    assert index.observations == 0 and not provider.calls


def test_query_limit_is_utf8_inclusive_and_single_character_excerpt_is_empty():
    index = _Index([_record(content="\U0001f680")])
    provider = _Provider()
    query = "\U0001f680" * 2048
    hits = _searcher(index, 1, provider=provider).search(query, space=_SPACE)
    assert hits[0].excerpt == ""
    assert provider.calls == [(query,)]


@pytest.mark.parametrize(
    "query", ["\u00e9", "e\u0301", "\ufeffname\r\n", " e\u0301\r\n\U0001f680 "]
)
def test_query_reaches_provider_without_unicode_or_newline_normalization(query):
    index = _Index([_record()])
    provider = _Provider()
    search = _searcher(index, 1, provider=provider)

    class DerivedStr(str):
        pass

    with pytest.raises(InvalidQueryError):
        search.search(DerivedStr(query), space=_SPACE)
    assert not provider.calls and index.observations == 0
    assert len(search.search(query, space=_SPACE)) == 1
    assert provider.calls == [(query,)]


def test_default_top_k_is_ten_and_all_records_are_scanned():
    rows = [_record(f"{i:02}.py") for i in range(35)]
    index = _Index(rows)
    hits = _searcher(index, 35).search(_QUERY, space=_SPACE)
    assert [hit.chunk_id for hit in hits] == sorted(r.chunk.chunk_id for r in rows)[:10]
    assert [hit.rank for hit in hits] == list(range(1, 11))
    assert len(index.pages) == 2 and len(index.lookups) == 10


@pytest.mark.parametrize(
    ("overrides", "query_options", "error"),
    [
        (
            {"store_token": replace(_TOKEN, store_id=UUID(int=8))},
            {},
            StaleReadinessError,
        ),
        (
            {"store_token": replace(_TOKEN, repository_id="v1:" + "0" * 64)},
            {},
            StaleReadinessError,
        ),
        (
            {"store_token": replace(_TOKEN, policy_fingerprint="p1:" + "e" * 64)},
            {},
            StaleReadinessError,
        ),
        ({"store_token": replace(_TOKEN, store_revision=9)}, {}, StaleReadinessError),
        ({"space": _OTHER}, {}, IncompatibleEmbeddingSpaceError),
        ({"file_suffix": ".py"}, {}, IncompleteCoverageError),
        (
            {"source_file": Path("a.py")},
            {"source_file": Path("A.py")},
            IncompleteCoverageError,
        ),
    ],
)
def test_readiness_mismatch_does_not_run_provider_or_scan(
    overrides, query_options, error
):
    index, provider = _Index(), _Provider()
    ready = ReadinessDescriptor(
        **{"store_token": _TOKEN, "space": _SPACE, "expected_chunks": 0, **overrides}
    )
    search = SemanticSearch(index=index, providers=_registry(provider), readiness=ready)
    with pytest.raises(error):
        search.search(_QUERY, space=_SPACE, **query_options)
    assert index.observations == 1 and not index.pages and not provider.calls


def test_missing_readiness_is_not_inferred_even_with_a_vector():
    index, provider = _Index([_record()]), _Provider()
    with pytest.raises(IndexNotReadyError):
        SemanticSearch(index=index, providers=_registry(provider)).search(
            _QUERY, space=_SPACE
        )
    assert index.observations == 0 and not provider.calls


@pytest.mark.parametrize(
    ("expected", "error"), [(0, IndexCorruptionError), (2, IncompleteCoverageError)]
)
def test_count_mismatch_never_rechecks_or_returns_a_winner(expected, error):
    index = _Index([_record()])
    with pytest.raises(error):
        _searcher(index, expected).search(_QUERY, space=_SPACE)
    assert index.lookups == []


@pytest.mark.parametrize(
    "kind", ["missing", "extra", "hash", "space", "shape", "zero", "nan", "inf"]
)
def test_invalid_query_vector_fails_before_the_scan(monkeypatch, kind):
    provider, index = _Provider(), _Index()
    original = provider.embed_texts([_QUERY])[0]
    if kind == "hash":
        original = replace(original, content_hash="9" * 64)
    elif kind == "space":
        original = replace(original, space=_OTHER)
    elif kind in {"shape", "zero", "nan", "inf"}:
        values = {
            "shape": (1.0,),
            "zero": (0.0, 0.0),
            "nan": (float("nan"), 0.0),
            "inf": (float("inf"), 0.0),
        }
        object.__setattr__(original, "values", values[kind])
    result = {"missing": [], "extra": [original, original]}.get(kind, [original])
    monkeypatch.setattr(provider, "embed_texts", lambda texts: result)
    with pytest.raises(InvalidQueryVectorError) as caught:
        _searcher(index, 0, provider=provider).search(_QUERY, space=_SPACE)
    assert not index.pages
    _assert_safe(caught.value)


def test_registry_resolves_exact_space_without_fallback():
    provider, index = _Provider(_OTHER), _Index()
    search = SemanticSearch(
        index=index,
        providers=_registry(provider),
        readiness=ReadinessDescriptor(
            store_token=_TOKEN, space=_SPACE, expected_chunks=0
        ),
    )
    with pytest.raises(SearchConfigurationError):
        search.search(_QUERY, space=_SPACE)
    assert not provider.calls and not index.pages


@pytest.mark.parametrize(
    ("failure", "error"),
    [
        (EmbeddingUnavailableError, SearchUnavailableError),
        (EmbeddingTimeoutError, SearchTimeoutError),
        (EmbeddingCancelledError, SearchCancelledError),
        (RuntimeError, SearchDependencyError),
    ],
)
def test_provider_failures_are_distinguished_and_sanitized(monkeypatch, failure, error):
    provider, index = _Provider(), _Index()
    calls = []

    def fail(texts):
        calls.append(texts)
        raise failure(_SECRET) from RuntimeError(_SECRET)

    monkeypatch.setattr(provider, "embed_texts", fail)
    try:
        raise RuntimeError(_SECRET)
    except RuntimeError:
        with pytest.raises(error) as caught:
            _searcher(index, 0, provider=provider).search(_QUERY, space=_SPACE)
    assert type(caught.value) is error
    assert calls == [[_QUERY]] and not index.pages
    _assert_safe(caught.value)


@pytest.mark.parametrize(
    ("failure", "error"),
    [
        (StoreIOError, SearchUnavailableError),
        (StoreBusyError, SearchTimeoutError),
        (StoreCancelledError, SearchCancelledError),
        (StoreCorruptionError, IndexCorruptionError),
        (sqlite3.OperationalError, SearchDependencyError),
        (PolicyMismatchError, SearchPolicyChangedError),
    ],
)
def test_store_errors_are_redacted_even_inside_active_except(failure, error):
    index = _Index()

    def fail():
        raise failure() from RuntimeError(_SECRET)

    index.before_page = fail
    try:
        raise RuntimeError(_SECRET)
    except RuntimeError:
        with pytest.raises(error) as caught:
            _searcher(index, 0).search(_QUERY, space=_SPACE)
    assert type(caught.value) is error
    assert len(index.pages) == 1 and not index.lookups
    _assert_safe(caught.value)


@pytest.mark.parametrize(
    ("phase", "error"),
    [
        ("denied-off-suffix", SearchAccessDeniedError),
        ("modified-off-suffix", SearchSourceChangedError),
        ("between-pages", SearchSourceChangedError),
        ("winner-recheck", SearchSourceChangedError),
        ("policy-before-page", SearchPolicyChangedError),
        ("policy-between-pages", StaleSearchError),
        ("after-last-page", StaleSearchError),
    ],
)
def test_real_source_and_policy_changes_do_not_return_partial_hits(
    store_setup, phase, error
):
    provider = _Provider()
    path = Path("a.py")
    other = Path("z.txt")
    root = store_setup[0]
    with (
        closing(store_tests._create(store_setup)) as writer,
        closing(store_tests._open(store_setup)) as reader,
    ):
        publication, _ = _publish(
            store_setup, writer, provider, path, "+abc" * 35, size=4
        )
        _publish(store_setup, writer, provider, other, "authorized")
        token = writer.observe_store()
        index = _Index(backend=semantic._F008VectorIndex(reader))
        new_policy = FileAccessPolicy(PolicyConfig(root=root, max_file_size_bytes=8192))

        def revoke():
            writer.invalidate(
                new_policy, expected=token, authorization=store_tests._GRANT
            )

        def before_page():
            if phase == "policy-before-page":
                revoke()
            elif len(index.pages) == 2:
                if phase == "between-pages":
                    (root / path).write_bytes(b"changed")
                elif phase == "policy-between-pages":
                    revoke()

        def before_get():
            if phase == "winner-recheck":
                (root / path).write_bytes(b"changed")
            elif phase == "after-last-page" and len(index.lookups) == 1:
                writer.upsert_document(
                    replace(publication, metadata=FrozenJSONObject({"revision": 2})),
                    expected=writer.observe(path),
                    authorization=store_tests._GRANT,
                )

        index.before_page = before_page
        index.before_get = before_get
        if phase == "denied-off-suffix":
            (root / other).unlink()
        elif phase == "modified-off-suffix":
            (root / other).write_bytes(b"changed")
        with pytest.raises(error) as caught:
            _searcher(
                index, 35, provider=provider, token=token, file_suffix=".py"
            ).search(_QUERY, space=_SPACE, file_suffix=".py", top_k=1)
        _assert_safe(caught.value, str(root))
        assert len(index.pages) == (1 if phase == "policy-before-page" else 2)
        assert len(index.lookups) == int(phase in {"winner-recheck", "after-last-page"})


def test_real_f009_provider_preserves_binary64_and_search_never_advances_baseline(
    store_setup, caplog
):
    root, db, policy, authorizer = store_setup
    path = Path("caf\u00e9.py")
    source = "def marker():\r\n    return '\u00e9'\r\n"
    other_path = Path("other.txt")
    baseline_db = db.with_name("baseline.sqlite3")
    provider = DeterministicHashProvider(dimension=9)
    query = "\ufeff e\u0301\r\n"
    caplog.set_level(logging.DEBUG)

    with closing(store_tests._create(store_setup)) as writer:
        code_pub, chunks = _publish(
            store_setup, writer, provider, path, source, code=True
        )
        other_pub, other_chunks = _publish(
            store_setup, writer, provider, other_path, "unrelated text"
        )
        token = writer.observe_store()
    snapshot = collect_snapshot(policy)
    with RepositoryStateStore(baseline_db, root) as baseline:
        baseline.commit_baseline(snapshot, expected_baseline_id=None)
        snapshots = baseline.list_snapshots()
    before = {p: p.read_bytes() for p in root.parent.rglob("*") if p.is_file()}
    mutation_calls = list(authorizer.calls)
    vectors = code_pub.embeddings.vectors + other_pub.embeddings.vectors
    indexed = {
        chunk.chunk_id: vector
        for chunk, vector in zip((*chunks, *other_chunks), vectors, strict=True)
    }
    (query_vector,) = provider.embed_texts([query])

    def oracle(chunk_id):
        stored = indexed[chunk_id].values
        query_values = query_vector.values
        dot = fsum(a * b for a, b in zip(stored, query_values, strict=True))
        norms = sqrt(fsum(v * v for v in stored)) * sqrt(
            fsum(v * v for v in query_values)
        )
        return -dot / norms, chunk_id

    with closing(store_tests._open(store_setup)) as reader:
        index = _Index(backend=semantic._F008VectorIndex(reader))
        search = _searcher(index, len(indexed), token=token, provider=provider)
        hits = search.search(query, space=provider.space)
        selected = _searcher(
            index, len(chunks), token=token, provider=provider, file_suffix=".py"
        ).search(query, space=provider.space, file_suffix=".py")
        for chunk_id, vector in indexed.items():
            record = reader.get_chunk(chunk_id, include_embedding=True)
            assert record.embedding.space == provider.space
            assert record.embedding.to_blob() == struct.pack("<9d", *vector.values)
        symbols = reader.iterate_symbols(path).items
        assert [row.symbol.symbol_name for row in symbols] == ["marker"]
        assert reader.observe_store() == token

    assert [hit.chunk_id for hit in hits] == sorted(indexed, key=oracle)
    expected_source = {chunk.chunk_id: chunk for chunk in chunks}
    for hit in selected:
        chunk = expected_source[hit.chunk_id]
        assert hit.source_file == path
        assert (hit.metadata.start_offset, hit.metadata.end_offset) == (
            chunk.start_offset,
            chunk.end_offset,
        )
        assert hit.metadata.start_line is not None
        assert hit.metadata.end_line is not None
        assert hit.excerpt == source[chunk.start_offset : chunk.end_offset - 1]
        exported = str(hit.to_dict())
        assert chunk.content_hash not in exported
        assert str(indexed[hit.chunk_id].values) not in exported
        assert "embedding" not in hit.to_dict()
    assert len(selected) == len(chunks)
    assert authorizer.calls == mutation_calls
    assert before == {p: p.read_bytes() for p in root.parent.rglob("*") if p.is_file()}
    with RepositoryStateStore(baseline_db, root) as baseline:
        assert baseline.load_baseline() == snapshot
        assert baseline.list_snapshots() == snapshots
    diagnostics = caplog.text + "".join(map(repr, hits))
    for value in (
        query,
        source,
        str(root),
        query_vector.content_hash,
        str(query_vector.values),
    ):
        assert value not in diagnostics
    for hit in selected:
        assert hit.excerpt not in diagnostics


@pytest.mark.parametrize("stage", ["between_pages", "during_winner_lookup"])
def test_real_unrelated_commit_invalidates_search_without_changing_the_winner(
    store_setup, monkeypatch, stage
):
    provider = _Provider()
    path = Path("winner.py")
    with (
        closing(store_tests._create(store_setup)) as writer,
        closing(store_tests._open(store_setup)) as reader,
    ):
        _, chunks = _publish(store_setup, writer, provider, path, "+abc" * 33, size=4)
        # A document without vectors is outside the search space, but advances the store.
        unrelated, _ = _publish(store_setup, writer, None, Path("other.md"), "initial")
        token = writer.observe_store()
        index = _Index(backend=semantic._F008VectorIndex(reader))
        commits = []

        def commit():
            if not commits:
                updated = replace(unrelated, metadata=FrozenJSONObject({"revision": 8}))
                commits.append(store_tests._publish(writer, updated))

        if stage == "between_pages":

            def before_page():
                if len(index.pages) == 2:
                    commit()

            index.before_page = before_page
        else:
            verify = reader._verify_source

            def during_lookup(*args):
                admitted = verify(*args)
                if index.lookups:
                    commit()
                return admitted

            monkeypatch.setattr(reader, "_verify_source", during_lookup)

        with pytest.raises(StaleSearchError) as caught:
            _searcher(index, 33, token=token, provider=provider).search(
                _QUERY, space=_SPACE, top_k=1
            )
        assert len(commits) == 1 and len(index.pages) == 2
        assert len(index.lookups) == int(stage == "during_winner_lookup")
        assert index.observations == (2 if index.lookups else 1)
        winner = min(chunk.chunk_id for chunk in chunks)
        assert (
            reader.get_chunk(winner, include_embedding=True).generation
            < commits[0].generation
        )
        _assert_safe(caught.value, str(store_setup[0]))


@pytest.mark.parametrize("target_kind", ["external", "sensitive"])
@pytest.mark.parametrize("stage", ["page", "winner"])
def test_readiness_does_not_authorize_link_retargeted_to_disallowed_source(
    store_setup, target_kind, stage
):
    root, db, policy, authorizer = store_setup
    path = Path("visible.py")
    provider = _Provider()
    original = "+synthetic-sensitive-content"
    target = root.parent / "outside.py" if target_kind == "external" else root / ".env"
    target.write_bytes(original.encode())
    with closing(store_tests._create(store_setup)) as writer:
        _publish(store_setup, writer, provider, path, original)
        token = writer.observe_store()
        if target_kind == "sensitive":
            with pytest.raises(SourceDeniedError):
                writer.admit_source(Path(".env"))
    with closing(store_tests._open(store_setup)) as reader:
        index = _Index(backend=semantic._F008VectorIndex(reader))

        def substitute():
            (root / path).unlink()
            try:
                (root / path).symlink_to(target)
            except OSError as error:
                if getattr(error, "winerror", None) == 1314:
                    pytest.skip("Windows runner lacks symbolic link creation privilege")
                raise
            assert not policy.evaluate_path(root / path).allowed

        if stage == "page":
            index.before_page = substitute
        else:
            index.before_get = substitute
        before = db.read_bytes()
        calls = list(authorizer.calls)
        try:
            raise RuntimeError(_SECRET)
        except RuntimeError:
            with pytest.raises(SearchAccessDeniedError) as caught:
                _searcher(
                    index, 1, token=token, provider=provider, source_file=path
                ).search(_QUERY, space=_SPACE, source_file=path)
        assert len(index.pages) == 1 and len(index.lookups) == int(stage == "winner")
        assert target.read_bytes() == original.encode()
        assert authorizer.calls == calls and db.read_bytes() == before
        _assert_safe(caught.value, original, str(root), str(target))


@pytest.mark.parametrize("populated", [False, True])
def test_final_token_is_checked_for_empty_and_populated_results(populated):
    rows = [_record()] if populated else []
    index = _Index(rows)

    def change():
        if index.observations == 2:
            index.token = replace(_TOKEN, store_revision=11)

    index.before_observe = change
    with pytest.raises(StaleSearchError):
        _searcher(index, len(rows)).search(_QUERY, space=_SPACE)
    assert len(index.pages) == 1 and len(index.lookups) == len(rows)


@pytest.mark.parametrize(
    "kind", ["missing", "hash", "space", "dimension", "content", "duplicate"]
)
def test_corrupt_page_aborts_without_getting_any_winner(kind):
    record = _record()
    rows = [record]
    if kind == "missing":
        rows = [replace(record, embedding=None)]
    elif kind == "hash":
        object.__setattr__(record.embedding, "content_hash", "a" * 64)
    elif kind == "space":
        rows = [replace(record, embedding=replace(record.embedding, space=_OTHER))]
    elif kind == "dimension":
        object.__setattr__(record.embedding, "values", (1.0,))
    elif kind == "content":
        object.__setattr__(record.chunk, "content", "xxx")
    else:
        suffix = [_record(f"z{i:02}.py") for i in range(31)]
        rows = [record, *suffix, record]
    index = _Index(rows)
    with pytest.raises(IndexCorruptionError):
        _searcher(index, len(rows)).search(_QUERY, space=_SPACE, top_k=1)
    assert not index.lookups
    if kind == "duplicate":
        assert len(index.pages) == 2


@pytest.mark.parametrize("damage", ["delete", "zero"])
def test_real_f008_rejects_missing_or_corrupt_vectors_in_announced_space(
    store_setup, damage
):
    with closing(store_tests._create(store_setup)) as writer:
        _publish(store_setup, writer, _Provider(), Path("broken.py"), "x")
        token = writer.observe_store()
    # Damage a closed temporary database; the search itself uses only the read adapter.
    with closing(sqlite3.connect(store_setup[1])) as db, db:
        if damage == "delete":
            db.execute("DELETE FROM vectors")
        else:
            db.execute("UPDATE vectors SET payload = zeroblob(length(payload))")
    with closing(store_tests._open(store_setup)) as reader:
        index = _Index(backend=semantic._F008VectorIndex(reader))
        with pytest.raises(IndexCorruptionError) as caught:
            _searcher(index, 1, token=token).search(_QUERY, space=_SPACE)
    _assert_safe(caught.value, str(store_setup[0]))
    assert len(index.pages) == 1 and not index.lookups


@pytest.mark.parametrize(
    "kind", ["missing", "id", "generation", "path", "digest", "repository"]
)
def test_changed_winner_projections_are_rejected_without_retry(kind):
    record = _record()
    index = _Index([record])
    different_id = replace(record.chunk)
    object.__setattr__(different_id, "chunk_id", "c1:" + "0" * 64)
    matches = {
        "missing": None,
        "id": replace(record, chunk=different_id),
        "generation": replace(record, generation=8),
        "path": _record("other.py"),
        "digest": _record(content="+zz"),
        "repository": replace(record, repository_id="v1:" + "c" * 64),
    }
    if kind in {"path", "digest"}:
        # Isolate that field from the separately tested ID mismatch.
        object.__setattr__(matches[kind].chunk, "chunk_id", record.chunk.chunk_id)
    index.by_id[record.chunk.chunk_id] = matches[kind]
    with pytest.raises(StaleSearchError):
        _searcher(index, 1).search(_QUERY, space=_SPACE)
    assert index.lookups == [record.chunk.chunk_id]
    assert index.observations == 1


@pytest.mark.parametrize(
    "field", ["provider", "model", "version", "dimension", "normalization"]
)
def test_each_winner_embedding_identity_field_is_verified_after_an_earlier_winner(
    field,
):
    rows = [_record("a.py"), _record("b.py")]
    first, last = sorted(rows, key=lambda row: row.chunk.chunk_id)
    index = _Index(rows)
    if field == "dimension":
        changed = _record(
            last.relative_path.as_posix(), space=replace(_SPACE, dimension=3)
        )
    else:
        space = replace(_SPACE)
        vector = replace(last.embedding, space=space)
        changed = replace(last, embedding=vector)
        if field == "normalization":
            # F009 rejects every other normalization; emulate a malformed projection.
            object.__setattr__(space, field, "other")
        else:
            changed = replace(
                changed,
                embedding=replace(vector, space=replace(space, **{field: "other"})),
            )
    index.by_id[last.chunk.chunk_id] = changed
    with pytest.raises(StaleSearchError):
        _searcher(index, 2).search(_QUERY, space=_SPACE)
    assert index.lookups == [first.chunk.chunk_id, last.chunk.chunk_id]
    assert index.observations == 1


def test_real_winner_switch_to_other_embedding_space_fails_during_lookup(store_setup):
    provider = _Provider()
    with (
        closing(store_tests._create(store_setup)) as writer,
        closing(store_tests._open(store_setup)) as reader,
    ):
        pubs = {}
        for path in (Path("a.py"), Path("b.py")):
            publication, (chunk,) = _publish(
                store_setup, writer, provider, path, "+visible"
            )
            pubs[chunk.chunk_id] = publication
        token = writer.observe_store()
        index = _Index(backend=semantic._F008VectorIndex(reader))
        first, last = sorted(pubs)
        old = pubs[last].embeddings.vectors[0]
        changed = EmbeddingSet(_OTHER, (replace(old, space=_OTHER),))

        def reembed():
            if len(index.lookups) == 2:
                store_tests._publish(writer, replace(pubs[last], embeddings=changed))

        index.before_get = reembed
        with pytest.raises(StaleSearchError) as caught:
            _searcher(index, 2, token=token, provider=provider).search(
                _QUERY, space=_SPACE
            )
        assert index.lookups == [first, last]
        assert len(index.pages) == 1 and index.observations == 1
        assert reader.get_chunk(last, include_embedding=True).embedding.space == _OTHER
        _assert_safe(
            caught.value, old.content_hash, str(old.values), str(store_setup[0])
        )


@pytest.mark.parametrize("terminal_page", [320, 321])
def test_page_limit_includes_empty_terminal_call_and_never_asks_for_page_321(
    monkeypatch, terminal_page
):
    # Tetti di prima (22/12 alzati a 100_000 in produzione, sorvegliati da
    # test_search_limits.py): qui si prova il comportamento esatto al confine.
    monkeypatch.setattr(semantic, "_MAX_PAGES", 320)
    index = _Index()
    calls = []

    def page(*, limit, cursor, **kwargs):
        assert limit == 32
        assert (None if not calls else str(len(calls))) == (
            None if cursor is None else cursor.value
        )
        calls.append(cursor)
        return Page(
            (), None if len(calls) == terminal_page else Cursor(str(len(calls)))
        )

    monkeypatch.setattr(index, "iterate_chunks", page)
    search = _searcher(index, 0)
    if terminal_page == 320:
        assert search.search(_QUERY, space=_SPACE) == []
    else:
        with pytest.raises(SearchLimitError):
            search.search(_QUERY, space=_SPACE)
    assert len(calls) == 320 and not index.lookups


def test_repeated_cursor_is_corruption_not_a_retry(monkeypatch):
    index = _Index()
    calls = []

    def page(*, cursor, **kwargs):
        calls.append(cursor)
        return Page((), Cursor("same"))

    monkeypatch.setattr(index, "iterate_chunks", page)
    with pytest.raises(IndexCorruptionError):
        _searcher(index, 0).search(_QUERY, space=_SPACE)
    assert calls == [None, Cursor("same")]


def test_record_limit_counts_even_nonmatching_suffix_records(monkeypatch):
    # Tetti di prima (22/12 alzati a 100_000 in produzione, sorvegliati da
    # test_search_limits.py): qui si prova il comportamento esatto al confine.
    monkeypatch.setattr(semantic, "_MAX_RECORDS", 10_000)
    monkeypatch.setattr(semantic, "_MAX_PAGES", 320)
    rows = [_record(f"{i:05}.txt") for i in range(10_001)]
    below = _Index(rows[:-1])
    assert (
        _searcher(below, 0, file_suffix=".py").search(
            _QUERY, space=_SPACE, file_suffix=".py"
        )
        == []
    )
    above = _Index(rows)
    with pytest.raises(SearchLimitError):
        _searcher(above, 0, file_suffix=".py").search(
            _QUERY, space=_SPACE, file_suffix=".py"
        )
    assert len(above.pages) == 313 and not above.lookups


def test_exact_text_limit_is_64_mib_even_when_no_suffix_matches():
    text = "\u00e9" * (512 * 1024)
    rows = [_record(f"{i:02}.txt", content=text) for i in range(64)]
    rows.append(_record("64.txt", content="x"))
    options = {"file_suffix": ".py"}
    index = _Index(rows[:-1])
    assert _searcher(index, 0, **options).search(_QUERY, space=_SPACE, **options) == []
    index = _Index(rows)
    with pytest.raises(SearchLimitError):
        _searcher(index, 0, **options).search(_QUERY, space=_SPACE, **options)
    assert len(index.pages) == 3 and not index.lookups


def test_exact_coordinate_limit_at_maximum_embedding_dimension(monkeypatch):
    # Tetti di prima (22/12 alzati a 100_000 in produzione, sorvegliati da
    # test_search_limits.py): qui si prova il comportamento esatto al confine.
    monkeypatch.setattr(semantic, "_MAX_COORDINATES", 8_388_608)
    space = replace(_SPACE, dimension=2048)
    vector = _record(space=space).embedding
    records = [replace(_record(f"{i:04}.py"), embedding=vector) for i in range(4097)]
    index = _Index(records[:-1])
    assert (
        len(
            _searcher(index, 4096, provider=_Provider(space)).search(
                _QUERY, space=space, top_k=1
            )
        )
        == 1
    )
    index = _Index(records)
    with pytest.raises(SearchLimitError):
        _searcher(index, 4097, provider=_Provider(space)).search(
            _QUERY, space=space, top_k=1
        )
    assert len(index.pages) == 129 and not index.lookups


@pytest.mark.parametrize("limit_kind", ["text", "coordinates"])
def test_page_budgets_are_cumulative_inclusive_and_never_allow_partial_results(
    monkeypatch, limit_kind
):
    rows = [_record(f"{i:02}.py", content="\u00e9") for i in range(32)]
    rows.append(_record("zz.txt", content="\u00e9"))
    if limit_kind == "text":
        monkeypatch.setattr(semantic, "_MAX_TEXT_BYTES", 66)
        cap = "_MAX_TEXT_BYTES"
    else:
        monkeypatch.setattr(semantic, "_MAX_COORDINATES", 64)
        cap = "_MAX_COORDINATES"
    options = {"file_suffix": ".py"}
    index = _Index(rows)
    assert (
        len(
            _searcher(index, 32, **options).search(
                _QUERY, space=_SPACE, top_k=1, **options
            )
        )
        == 1
    )
    calls = []
    original = semantic._CosineScorer.score

    def score(self, vector):
        calls.append(vector.content_hash)
        return original(self, vector)

    monkeypatch.setattr(semantic._CosineScorer, "score", score)
    monkeypatch.setattr(semantic, cap, 65 if limit_kind == "text" else 63)
    index = _Index(rows)
    with pytest.raises(SearchLimitError):
        _searcher(index, 32, **options).search(_QUERY, space=_SPACE, top_k=1, **options)
    assert not index.lookups
    assert len(calls) == (32 if limit_kind == "text" else 0)
