import socket
import sqlite3
import traceback
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

import pytest

from monthasdevmind.knowledge.chunking.text import TextChunker
from monthasdevmind.knowledge.embeddings import (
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
from monthasdevmind.knowledge.store import (
    ChunkRecord,
    Cursor,
    EmbeddingSet,
    FrozenJSONObject,
    Page,
    PolicyMismatchError,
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
    "kind", ["missing", "generation", "space", "path", "digest", "repository"]
)
def test_changed_winner_projections_are_rejected_without_retry(kind):
    record = _record()
    index = _Index([record])
    matches = {
        "missing": None,
        "generation": replace(record, generation=8),
        "space": replace(record, embedding=replace(record.embedding, space=_OTHER)),
        "path": _record("other.py"),
        "digest": _record(content="+zz"),
        "repository": replace(record, repository_id="v1:" + "c" * 64),
    }
    index.by_id[record.chunk.chunk_id] = matches[kind]
    with pytest.raises(StaleSearchError):
        _searcher(index, 1).search(_QUERY, space=_SPACE)
    assert index.lookups == [record.chunk.chunk_id]
    assert index.observations == 1


@pytest.mark.parametrize("terminal_page", [320, 321])
def test_page_limit_includes_empty_terminal_call_and_never_asks_for_page_321(
    monkeypatch, terminal_page
):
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


def test_record_limit_counts_even_nonmatching_suffix_records():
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
    rows = [_record(f"{i:02}.txt", content=text) for i in range(65)]
    options = {"file_suffix": ".py"}
    index = _Index(rows[:-1])
    assert _searcher(index, 0, **options).search(_QUERY, space=_SPACE, **options) == []
    index = _Index(rows)
    with pytest.raises(SearchLimitError):
        _searcher(index, 0, **options).search(_QUERY, space=_SPACE, **options)
    assert len(index.pages) == 3 and not index.lookups


def test_exact_coordinate_limit_at_maximum_embedding_dimension():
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
