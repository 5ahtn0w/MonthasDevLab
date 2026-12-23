import logging
import socket
import sqlite3
import traceback
from contextlib import closing
from dataclasses import replace
from fractions import Fraction
from math import fsum, sqrt
from pathlib import Path

import pytest

from monthasdevmind.knowledge.embeddings import (
    DeterministicHashProvider,
    EmbeddingUnavailableError,
)
from monthasdevmind.knowledge.policy import FileAccessPolicy, PolicyConfig
from monthasdevmind.knowledge.search import _hybrid_io, semantic
from monthasdevmind.knowledge.search.hybrid import (
    HybridAccessDeniedError,
    HybridDependencyError,
    HybridIndexCorruptionError,
    HybridLimitError,
    HybridNotReadyError,
    HybridPolicyChangedError,
    HybridReadinessDescriptor,
    HybridSearch,
    HybridSourceChangedError,
    HybridUnavailableError,
    IncompatibleHybridSpaceError,
    IncompleteHybridCoverageError,
    InvalidHybridArgumentError,
    InvalidHybridQueryError,
    LexicalReadinessDescriptor,
    LexicalSearch,
    StaleHybridReadinessError,
    StaleHybridSearchError,
)
from monthasdevmind.knowledge.snapshot import collect_snapshot
from monthasdevmind.knowledge.state_store import RepositoryStateStore
from monthasdevmind.knowledge.store import (
    CodeChunkMetadata,
    Cursor,
    FrozenJSONObject,
    Page,
    StaleCursorError,
    StoreIOError,
)
from monthasdevmind.tests import test_knowledge_store_sqlite as store_tests
from monthasdevmind.tests import test_semantic_search_integration as semantic_tests

store_setup = store_tests.setup
windows_user_owner = store_tests.windows_user_owner
_SPACE = semantic_tests._SPACE
_TOKEN = semantic_tests._TOKEN
_SECRET = "PRIVATE_HYBRID_SENTINEL"


def _ready(token, count, *, space=_SPACE, **scope):
    return HybridReadinessDescriptor(
        lexical=LexicalReadinessDescriptor(
            store_token=token, expected_chunks=count, **scope
        ),
        semantic=semantic.ReadinessDescriptor(
            store_token=token, space=space, expected_chunks=count, **scope
        ),
    )


def _engine(store, ready, provider=None):
    provider = semantic_tests._Provider() if provider is None else provider
    return HybridSearch(
        store=store, readiness=ready, providers=semantic_tests._registry(provider)
    )


class _Store:
    """Public read-interface spy, with either real SQLite or a scripted record stream."""

    def __init__(self, records=(), *, backend=None):
        self.backend = backend
        self.records = tuple(records)
        self.by_id = {record.chunk.chunk_id: record for record in records}
        self.token = _TOKEN
        self.observations = 0
        self.pages = []
        self.lookups = []
        self.before_observe = lambda: None
        self.before_page = lambda: None
        self.after_lookup = lambda record: record

    def observe_store(self):
        self.observations += 1
        self.before_observe()
        return self.token if self.backend is None else self.backend.observe_store()

    def iterate_chunks(
        self, *, path=None, space=None, include_embedding=False, limit=50, cursor=None
    ):
        self.pages.append((path, space, include_embedding, limit, cursor))
        self.before_page()
        if self.backend is not None:
            return self.backend.iterate_chunks(
                path=path,
                space=space,
                include_embedding=include_embedding,
                limit=limit,
                cursor=cursor,
            )
        selected = [
            item
            for item in self.records
            if (path is None or path.as_posix() == item.relative_path.as_posix())
            and (
                space is None
                or (item.embedding is not None and item.embedding.space == space)
            )
        ]
        start = 0 if cursor is None else int(cursor.value)
        end = start + limit
        return Page(
            tuple(
                item if include_embedding else replace(item, embedding=None)
                for item in selected[start:end]
            ),
            Cursor(str(end)) if end < len(selected) else None,
        )

    def get_chunk(self, chunk_id, /, *, include_embedding=False):
        self.lookups.append((chunk_id, include_embedding))
        if self.backend is not None:
            record = self.backend.get_chunk(
                chunk_id, include_embedding=include_embedding
            )
        else:
            record = self.by_id.get(chunk_id)
            if record is not None and not include_embedding:
                record = replace(record, embedding=None)
        return self.after_lookup(record)


def test_real_read_only_store_unicode_tie_and_filters(store_setup, monkeypatch):
    provider = semantic_tests._Provider()
    query = "  CAFÉ account\r\n\U0001f680  "

    def deny_network(*args, **kwargs):
        pytest.fail("search attempted network I/O")

    monkeypatch.setattr(socket, "socket", deny_network)
    with closing(store_tests._create(store_setup)) as writer:
        _, (left,) = semantic_tests._publish(
            store_setup,
            writer,
            provider,
            Path("A.py"),
            "- account cafe\u0301",
            code=True,
        )
        _, (right,) = semantic_tests._publish(
            store_setup, writer, provider, Path("B.py"), "+ Account"
        )
        semantic_tests._publish(
            store_setup, writer, provider, Path("C.PY"), "+ ACCOUNT CAFÉ"
        )
        token = writer.observe_store()
    provider.calls.clear()
    with closing(store_tests._open(store_setup)) as reader:
        spy = _Store(backend=reader)
        engine = _engine(spy, _ready(token, 2, file_suffix=".py"), provider)
        hits = engine.search(query, space=_SPACE, file_suffix=".py")
        assert [hit.chunk_id for hit in hits] == sorted((left.chunk_id, right.chunk_id))
        assert all(hit.reason == "both" for hit in hits)
        assert {
            Fraction(hit.combined_numerator, hit.combined_denominator) for hit in hits
        } == {Fraction(123, 3782)}
        assert [hit.rank for hit in hits] == [1, 2]
        assert {hit.source_file for hit in hits} == {Path("A.py"), Path("B.py")}
        assert provider.calls == [(query,)]
        assert spy.pages == [
            (None, None, False, 32, None),
            (None, _SPACE, True, 32, None),
        ]
        assert len(spy.lookups) == 4 and all(embedded for _, embedded in spy.lookups)
        assert all(
            "content_hash" not in hit.to_dict() and "embedding" not in hit.to_dict()
            for hit in hits
        )
        lexical = LexicalSearch(
            store=spy,
            readiness=_ready(
                token, 1, source_file=Path("A.py"), file_suffix=".py"
            ).lexical,
        )
        (hit,) = lexical.search(query, source_file=Path("A.py"), file_suffix=".py")
        assert hit.chunk_id == left.chunk_id and hit.lexical_score == 2
        assert hit.metadata.start_line == 1
        assert hit.excerpt == left.content[:-1]
        assert spy.lookups[-1] == (left.chunk_id, False)
        scoped = _engine(
            spy,
            _ready(token, 1, source_file=Path("A.py"), file_suffix=".py"),
            provider,
        )
        (only,) = scoped.search(
            query, space=_SPACE, source_file=Path("A.py"), file_suffix=".py"
        )
        assert only.chunk_id == left.chunk_id and only.reason == "both"
        with pytest.raises(IncompleteHybridCoverageError):
            scoped.search(
                query, space=_SPACE, source_file=Path("a.py"), file_suffix=".py"
            )
        assert reader.observe_store() == token


def test_union_200_at_channel_depth_and_exact_id_order():
    rows = [
        semantic_tests._record(f"{i:03}.py", "- needle" if i < 100 else "+ other")
        for i in range(200)
    ]
    # F010 sees the stored vector, not the chunk text.
    rows[:100] = [
        replace(row, embedding=replace(row.embedding, values=(-1.0, 0.0)))
        for row in rows[:100]
    ]
    store = _Store(rows)
    engine = _engine(store, _ready(_TOKEN, 200))
    expected = []
    for pair in zip(
        sorted(row.chunk.chunk_id for row in rows[:100]),
        sorted(row.chunk.chunk_id for row in rows[100:]),
        strict=True,
    ):
        expected.extend(sorted(pair))
    hits = engine.search("needle", space=_SPACE, top_k=100)
    assert [hit.chunk_id for hit in hits] == expected[:100]
    assert {hit.reason for hit in hits} == {"lexical", "semantic"}
    assert all(
        (hit.lexical_rank is None) != (hit.semantic_rank is None) for hit in hits
    )
    assert CounterLookups(store.lookups[-100:]) == (50, 50)
    assert engine.search("needle", space=_SPACE, top_k=1) == hits[:1]


def CounterLookups(lookups):
    return (
        sum(not embedded for _, embedded in lookups),
        sum(embedded for _, embedded in lookups),
    )


def test_ready_empty_and_populated_corpus_with_zero_lexical_matches(store_setup):
    provider = semantic_tests._Provider()
    with (
        closing(store_tests._create(store_setup)) as writer,
        closing(store_tests._open(store_setup)) as reader,
    ):
        store = _Store(backend=reader)
        engine = _engine(store, _ready(reader.observe_store(), 0), provider)
        assert engine.search("other", space=_SPACE) == []
        assert store.observations >= 3 and not store.lookups
        semantic_tests._publish(
            store_setup, writer, provider, Path("a.py"), "+ unrelated"
        )
        engine = _engine(store, _ready(reader.observe_store(), 1), provider)
        (hit,) = engine.search("other", space=_SPACE)
        assert hit.reason == "semantic"


def test_missing_vectors_fail_instead_of_one_channel_success():
    row = replace(semantic_tests._record(content="needle"), embedding=None)
    with pytest.raises(IncompleteHybridCoverageError):
        _engine(_Store([row]), _ready(_TOKEN, 1)).search("needle", space=_SPACE)


@pytest.mark.parametrize(
    ("mode", "error"),
    [
        ("not-ready", HybridNotReadyError),
        ("missing-lexical", HybridNotReadyError),
        ("missing-semantic", HybridNotReadyError),
        ("stale", StaleHybridReadinessError),
        ("wrong-repository", StaleHybridReadinessError),
        ("wrong-policy", StaleHybridReadinessError),
        ("scope", IncompleteHybridCoverageError),
        ("space", IncompatibleHybridSpaceError),
        ("deficit", IncompleteHybridCoverageError),
        ("excess", HybridIndexCorruptionError),
    ],
)
def test_readiness_fails_before_embedding(mode, error):
    store = _Store([semantic_tests._record()])
    provider = semantic_tests._Provider()
    ready = _ready(_TOKEN, {"deficit": 2, "excess": 0}.get(mode, 1))
    if mode == "not-ready":
        ready = None
    elif mode in {"missing-lexical", "missing-semantic"}:
        object.__setattr__(ready, mode.split("-")[1], None)
    if mode == "stale":
        store.token = replace(_TOKEN, store_revision=_TOKEN.store_revision + 1)
    if mode == "wrong-repository":
        store.token = replace(_TOKEN, repository_id="v1:" + "d" * 64)
    if mode == "wrong-policy":
        store.token = replace(_TOKEN, policy_fingerprint="p1:" + "d" * 64)
    scope = {"source_file": Path("Item.py")} if mode == "scope" else {}
    space = replace(_SPACE, version="v2") if mode == "space" else _SPACE
    with pytest.raises(error):
        _engine(store, ready, provider).search("query", space=space, **scope)
    assert not provider.calls and not store.lookups
    assert len(store.pages) == int(mode in {"deficit", "excess"})


@pytest.mark.parametrize(
    ("query", "kwargs", "error"),
    [
        (True, {}, InvalidHybridQueryError),
        ("  \r\n", {}, InvalidHybridQueryError),
        ("\ud800", {}, InvalidHybridQueryError),
        ("\U0001f680" * 2048 + "!", {}, HybridLimitError),
        ("x " * 33, {}, HybridLimitError),
        ("ß" * 65, {}, HybridLimitError),
        ("query", {"top_k": True}, InvalidHybridArgumentError),
        ("query", {"top_k": 101}, InvalidHybridArgumentError),
        ("query", {"file_suffix": ".tar.gz"}, InvalidHybridArgumentError),
        ("query", {"source_file": Path("..", "x.py")}, InvalidHybridArgumentError),
        ("query", {"space": None}, InvalidHybridArgumentError),
    ],
)
def test_invalid_requests_fail_before_any_store_access(query, kwargs, error):
    store = _Store()
    with pytest.raises(error):
        _engine(store, _ready(_TOKEN, 0)).search(query, **({"space": _SPACE} | kwargs))
    assert store.observations == 0 and not store.pages


def test_query_byte_boundary_is_forwarded_without_changes():
    query = "\U0001f680" * 2047 + "É\r\n"
    provider = semantic_tests._Provider()
    assert (
        _engine(_Store(), _ready(_TOKEN, 0), provider).search(query, space=_SPACE) == []
    )
    assert provider.calls == [(query,)]


@pytest.mark.parametrize("kind", ["provider", "store"])
def test_unavailability_has_one_redacted_public_category(kind):
    class Unavailable(semantic_tests._Provider):
        def _embed_batch(self, texts, /, **kwargs):
            raise EmbeddingUnavailableError(_SECRET) from RuntimeError(_SECRET)

    store = _Store()
    if kind == "store":

        def unavailable():
            if store.pages[-1][2]:
                raise StoreIOError() from RuntimeError(_SECRET)

        store.before_page = unavailable
    provider = Unavailable() if kind == "provider" else semantic_tests._Provider()
    try:
        raise RuntimeError(_SECRET)
    except RuntimeError:
        with pytest.raises(HybridUnavailableError) as caught:
            _engine(store, _ready(_TOKEN, 0), provider).search(_SECRET, space=_SPACE)
    assert caught.value.category == "hybrid_unavailable"
    assert caught.value.__cause__ is caught.value.__context__ is None
    assert _SECRET not in "".join(traceback.format_exception(caught.value))
    assert not store.lookups


@pytest.mark.parametrize(
    ("phase", "error"),
    [
        ("lexical-page", StaleHybridSearchError),
        ("between-channels", StaleHybridSearchError),
        ("semantic-page", StaleHybridSearchError),
        ("final-winner", StaleHybridSearchError),
        ("changed-source", HybridSourceChangedError),
        ("replaced-source", HybridSourceChangedError),
        ("denied-off-suffix", HybridAccessDeniedError),
        ("revoked", HybridPolicyChangedError),
    ],
)
def test_real_concurrency_and_source_protection(store_setup, phase, error):
    provider = semantic_tests._Provider()
    path, other = Path("a.py"), Path("z.txt")
    root = store_setup[0]
    with (
        closing(store_tests._create(store_setup)) as writer,
        closing(store_tests._open(store_setup)) as reader,
    ):
        semantic_tests._publish(
            store_setup, writer, provider, path, "+abc" * 35, size=4
        )
        publication, _ = semantic_tests._publish(
            store_setup, writer, provider, other, "+unrelated"
        )
        token = writer.observe_store()
        store = _Store(backend=reader)
        fired = False

        def mutate():
            nonlocal fired
            if not fired:
                fired = True
                writer.upsert_document(
                    replace(publication, metadata=FrozenJSONObject({"revision": 2})),
                    expected=writer.observe(other),
                    authorization=store_tests._GRANT,
                )

        def before_page():
            if (
                phase == "lexical-page"
                and len(store.pages) == 2
                or phase == "semantic-page"
                and store.pages[-1][2]
                and store.pages[-1][4] is not None
            ):
                mutate()
            elif phase == "revoked":
                writer.invalidate(
                    FileAccessPolicy(PolicyConfig(root=root, max_file_size_bytes=8192)),
                    expected=token,
                    authorization=store_tests._GRANT,
                )

        def before_observe():
            if phase == "between-channels" and store.observations == 2:
                mutate()

        def after_lookup(record):
            if phase == "final-winner" and len(store.lookups) == 36:
                mutate()
            return record

        store.before_page = before_page
        store.before_observe = before_observe
        store.after_lookup = after_lookup
        if phase == "changed-source":
            (root / path).write_bytes(b"changed")
        elif phase == "replaced-source":
            replacement = root / "replacement.py"
            replacement.write_bytes(b"changed")
            replacement.replace(root / path)
        elif phase == "denied-off-suffix":
            (root / other).unlink()
        provider.calls.clear()
        with pytest.raises(error) as caught:
            _engine(store, _ready(token, 35, file_suffix=".py"), provider).search(
                "abc", space=_SPACE, file_suffix=".py", top_k=1
            )
        assert caught.value.__cause__ is caught.value.__context__ is None
        assert str(root) not in "".join(traceback.format_exception(caught.value))
        assert len(provider.calls) == int(phase in {"semantic-page", "final-winner"})


@pytest.mark.parametrize("destination", ["external", "excluded"])
def test_retargeted_symlink_never_supplies_a_hit(store_setup, tmp_path, destination):
    path = Path("a.py")
    root = store_setup[0]
    target_source = (
        tmp_path / "outside.py" if destination == "external" else root / ".env"
    )
    target_source.write_text(_SECRET, encoding="utf-8")
    provider = semantic_tests._Provider()
    with closing(store_tests._create(store_setup)) as writer:
        semantic_tests._publish(store_setup, writer, provider, path, "authorized")
        token = writer.observe_store()
    target = root / path
    target.unlink()
    try:
        target.symlink_to(target_source)
    except (OSError, NotImplementedError):
        pytest.skip("symlink creation unavailable")
    with (
        closing(store_tests._open(store_setup)) as reader,
        pytest.raises(HybridAccessDeniedError),
    ):
        _engine(reader, _ready(token, 1), provider).search(_SECRET, space=_SPACE)


@pytest.mark.parametrize("kind", ["missing", "corrupt"])
def test_real_store_rejects_damaged_vectors(store_setup, kind):
    provider = semantic_tests._Provider()
    with closing(store_tests._create(store_setup)) as writer:
        semantic_tests._publish(store_setup, writer, provider, Path("a.py"), "needle")
        token = writer.observe_store()
    with closing(sqlite3.connect(store_setup[1])) as database, database:
        if kind == "missing":
            database.execute("DELETE FROM vectors")
        else:
            database.execute("UPDATE vectors SET payload = zeroblob(length(payload))")
    with (
        closing(store_tests._open(store_setup)) as reader,
        pytest.raises(HybridIndexCorruptionError),
    ):
        _engine(reader, _ready(token, 1)).search("needle", space=_SPACE)


@pytest.mark.parametrize(
    ("kind", "error"),
    [
        ("identity", StaleHybridSearchError),
        ("repository", StaleHybridSearchError),
        ("path", HybridIndexCorruptionError),
        ("generation", StaleHybridSearchError),
        ("metadata", StaleHybridSearchError),
        ("hash", HybridIndexCorruptionError),
        ("space", StaleHybridSearchError),
        ("missing", StaleHybridSearchError),
    ],
)
def test_final_projection_disagreement_fails(kind, error):
    row = semantic_tests._record(content="needle")
    store = _Store([row])

    def change(record):
        if len(store.lookups) != 2:
            return record
        if kind == "identity":
            return semantic_tests._record("other.py", content="needle")
        if kind == "repository":
            return replace(record, repository_id="v1:" + "d" * 64)
        if kind == "path":
            bad = replace(record)
            object.__setattr__(bad, "relative_path", Path("other.py"))
            return bad
        if kind == "generation":
            return replace(record, generation=record.generation + 1)
        if kind == "metadata":
            return replace(record, code=CodeChunkMetadata(1, 1, None))
        if kind == "hash":
            chunk = replace(record.chunk)
            object.__setattr__(chunk, "content_hash", "a" * 64)
            corrupted = replace(record)
            object.__setattr__(corrupted, "chunk", chunk)
            return corrupted
        if kind == "space":
            return replace(
                record,
                embedding=replace(
                    record.embedding, space=replace(_SPACE, version="v2")
                ),
            )
        return None

    store.after_lookup = change
    with pytest.raises(error):
        _engine(store, _ready(_TOKEN, 1)).search("needle", space=_SPACE)
    assert store.lookups == [(row.chunk.chunk_id, True)] * 2


def test_final_token_is_checked_with_zero_hits():
    store = _Store()

    def mutate():
        if store.observations == 5:
            store.token = replace(_TOKEN, store_revision=11)

    store.before_observe = mutate
    with pytest.raises(StaleHybridSearchError):
        _engine(store, _ready(_TOKEN, 0)).search("query", space=_SPACE)
    assert not store.lookups


@pytest.mark.parametrize("failure", ["stale", "duplicate-id", "repeat-cursor"])
def test_lexical_pagination_rejects_bad_streams_without_retry(failure):
    store = _Store()
    row = replace(semantic_tests._record(content="needle"), embedding=None)

    def page(**kwargs):
        store.pages.append(kwargs)
        if len(store.pages) == 2 and failure == "stale":
            raise StaleCursorError()
        return Page(
            (row,),
            Cursor("first" if failure == "repeat-cursor" else str(len(store.pages))),
        )

    store.iterate_chunks = page
    expected = (
        StaleHybridSearchError if failure == "stale" else HybridIndexCorruptionError
    )
    with pytest.raises(expected):
        LexicalSearch(store=store, readiness=_ready(_TOKEN, 1).lexical).search("needle")
    assert len(store.pages) == 2
    assert not store.lookups


@pytest.mark.parametrize("channel", ["lexical", "semantic"])
@pytest.mark.parametrize(("resource", "exact"), [("records", 2), ("bytes", 8)])
def test_scan_budgets_are_inclusive_before_suffix_filter(
    channel, resource, exact, monkeypatch
):
    rows = [semantic_tests._record(f"{i}.txt", content="éé") for i in range(2)]
    ready = _ready(_TOKEN, 0, file_suffix=".py")
    module = _hybrid_io if channel == "lexical" else semantic
    name = {
        ("lexical", "records"): "_MAX_CHUNKS",
        ("semantic", "records"): "_MAX_RECORDS",
    }.get((channel, resource), "_MAX_TEXT_BYTES")
    monkeypatch.setattr(module, name, exact)
    assert (
        _engine(_Store(rows), ready).search("needle", space=_SPACE, file_suffix=".py")
        == []
    )
    monkeypatch.setattr(module, name, exact - 1)
    store = _Store(rows)
    with pytest.raises(HybridLimitError):
        _engine(store, ready).search("needle", space=_SPACE, file_suffix=".py")
    assert [page[2] for page in store.pages] == (
        [False] if channel == "lexical" else [False, True]
    )
    assert not store.lookups


def test_semantic_coordinate_limit_is_not_bypassed(monkeypatch):
    rows = [semantic_tests._record(f"{i}.py", content="needle") for i in range(2)]
    monkeypatch.setattr(semantic, "_MAX_COORDINATES", 4)
    assert (
        len(_engine(_Store(rows), _ready(_TOKEN, 2)).search("needle", space=_SPACE))
        == 2
    )
    store = _Store(rows)
    monkeypatch.setattr(semantic, "_MAX_COORDINATES", 3)
    with pytest.raises(HybridLimitError):
        _engine(store, _ready(_TOKEN, 2)).search("needle", space=_SPACE)
    assert [page[2] for page in store.pages] == [False, True] and not store.lookups


@pytest.mark.parametrize("limited_channel", ["lexical", "semantic"])
@pytest.mark.parametrize("pages_needed", [320, 321])
def test_page_limit_includes_empty_terminal_call(
    limited_channel, pages_needed, monkeypatch
):
    # Tetti di prima (22/12 alzati a 100_000 in produzione, sorvegliati da
    # test_search_limits.py): qui si prova il comportamento esatto al confine.
    monkeypatch.setattr(_hybrid_io, "_MAX_PAGES", 320)
    monkeypatch.setattr(semantic, "_MAX_PAGES", 320)

    class EmptyPages(_Store):
        def iterate_chunks(self, *, path, space, include_embedding, limit, cursor):
            assert limit == 32
            assert include_embedding == (space is not None)
            channel = "semantic" if include_embedding else "lexical"
            self.pages.append(channel)
            call = 1 if cursor is None else int(cursor.value) + 1
            count = pages_needed if channel == limited_channel else 1
            return Page((), Cursor(str(call)) if call < count else None)

    store = EmptyPages()
    engine = _engine(store, _ready(_TOKEN, 0))
    if pages_needed == 320:
        assert engine.search("needle", space=_SPACE) == []
    else:
        with pytest.raises(HybridLimitError):
            engine.search("needle", space=_SPACE)
    assert store.pages.count(limited_channel) == 320 and not store.lookups


@pytest.mark.parametrize("length", [1, 240, 241, 242])
def test_public_excerpt_is_bounded_in_code_points_not_utf8_bytes(length):
    source = "\U0001f680" * length
    store = _Store([semantic_tests._record(content=source)])
    (hit,) = _engine(store, _ready(_TOKEN, 1)).search("needle", space=_SPACE)
    wire = hit.to_dict()
    assert wire["excerpt"] == source[: min(240, length - 1)]
    assert wire["metadata"]["end_offset"] == length


@pytest.mark.parametrize("fault_at", ["lexical", "semantic", "winner"])
def test_raw_dependency_diagnostic_is_redacted_after_prior_success(fault_at, caplog):
    store = _Store([semantic_tests._record(content="needle")])
    caplog.set_level(logging.DEBUG)
    secret = "marker-" + _SECRET

    def fail():
        raise sqlite3.OperationalError(secret) from ValueError(secret)

    def before_page():
        if fault_at == ("semantic" if store.pages[-1][2] else "lexical"):
            fail()

    def after_lookup(record):
        if fault_at == "winner" and len(store.lookups) == 2:
            fail()
        return record

    store.before_page = before_page
    store.after_lookup = after_lookup
    try:
        raise LookupError(secret)
    except LookupError:
        with pytest.raises(HybridDependencyError) as caught:
            _engine(store, _ready(_TOKEN, 1)).search(secret, space=_SPACE)
    assert caught.value.__cause__ is caught.value.__context__ is None
    formatted = "".join(traceback.format_exception(caught.value))
    assert secret not in formatted and secret not in caplog.text
    assert "OperationalError" not in formatted
    assert len(store.lookups) == (2 if fault_at == "winner" else 0)


def test_real_hash_provider_search_never_mutates_sqlite_or_f005_baseline(
    store_setup, caplog
):
    root, db, policy, authorizer = store_setup
    path = Path("caf\u00e9.py")
    source = "def marker():\r\n    return 'e\u0301\U0001f680'\r\n"
    query = "\ufeff \u00e9\r\n"
    other_path = Path("other.txt")
    baseline_db = db.with_name("baseline.sqlite3")
    provider = DeterministicHashProvider(dimension=9)
    caplog.set_level(logging.DEBUG)

    with closing(store_tests._create(store_setup)) as writer:
        code, chunks = semantic_tests._publish(
            store_setup, writer, provider, path, source, code=True
        )
        other, (unmatched,) = semantic_tests._publish(
            store_setup, writer, provider, other_path, "unrelated text"
        )
        token = writer.observe_store()
    (selected,) = [chunk for chunk in chunks if "e\u0301" in chunk.content]
    structural = next(item for item in code.result.chunks if item.chunk == selected)
    snapshot = collect_snapshot(policy)
    with RepositoryStateStore(baseline_db, root) as baseline:
        baseline.commit_baseline(snapshot, expected_baseline_id=None)
        baselines = baseline.list_snapshots()
    before = {
        item: item.read_bytes() for item in root.parent.rglob("*") if item.is_file()
    }
    mutation_calls = list(authorizer.calls)
    (query_vector,) = provider.embed_texts([query])
    vectors = {
        chunk.chunk_id: vector
        for chunk, vector in zip(
            (*chunks, unmatched),
            (*code.embeddings.vectors, *other.embeddings.vectors),
            strict=True,
        )
    }

    def cosine(chunk_id):
        query_values = query_vector.values
        value = vectors[chunk_id].values
        return fsum(a * b for a, b in zip(query_values, value, strict=True)) / (
            sqrt(fsum(a * a for a in query_values)) * sqrt(fsum(b * b for b in value))
        )

    semantic_ids = sorted(vectors, key=lambda chunk_id: (-cosine(chunk_id), chunk_id))
    scores = {
        chunk_id: Fraction(1, 60 + rank)
        + (Fraction(1, 61) if chunk_id == selected.chunk_id else 0)
        for rank, chunk_id in enumerate(semantic_ids, 1)
    }
    with closing(store_tests._open(store_setup)) as reader:
        spy = _Store(backend=reader)
        engine = _engine(
            spy, _ready(token, len(vectors), space=provider.space), provider
        )
        hits = engine.search(query, space=provider.space)
        assert reader.observe_store() == token
    assert authorizer.calls == mutation_calls
    assert before == {
        item: item.read_bytes() for item in root.parent.rglob("*") if item.is_file()
    }
    with RepositoryStateStore(baseline_db, root) as baseline:
        assert baseline.load_baseline() == snapshot
        assert baseline.list_snapshots() == baselines
    assert [hit.chunk_id for hit in hits] == sorted(
        scores, key=lambda chunk_id: (-scores[chunk_id], chunk_id)
    )
    hit = next(hit for hit in hits if hit.chunk_id == selected.chunk_id)
    assert hit.source_file == path and hit.lexical_score == 1 and hit.lexical_rank == 1
    assert (hit.metadata.start_line, hit.metadata.end_line) == (
        structural.start_line,
        structural.end_line,
    )
    assert (hit.metadata.start_offset, hit.metadata.end_offset) == (
        selected.start_offset,
        selected.end_offset,
    )
    assert hit.excerpt == selected.content[:-1]
    assert len(spy.lookups) == 2 * len(vectors) and all(
        embedded for _, embedded in spy.lookups
    )
    diagnostic = caplog.text + "".join(map(repr, hits))
    for rank, item in enumerate(hits, 1):
        assert (
            item.rank == rank
            and item.semantic_rank == semantic_ids.index(item.chunk_id) + 1
        )
        assert (
            Fraction(item.combined_numerator, item.combined_denominator)
            == scores[item.chunk_id]
        )
        assert item.semantic_score == cosine(item.chunk_id)
        assert set(item.to_dict()) == {
            "schema_version",
            "chunk_id",
            "source_file",
            "excerpt",
            "metadata",
            "rank",
            "lexical_score",
            "semantic_score",
            "lexical_rank",
            "semantic_rank",
            "combined_numerator",
            "combined_denominator",
            "combined_score",
            "reason",
        }
        if item.excerpt:
            assert item.excerpt not in diagnostic
    for private in (
        str(root),
        query,
        query_vector.content_hash,
        str(query_vector.values),
        selected.content_hash,
    ):
        assert private not in diagnostic
