import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from dataclasses import replace
from pathlib import Path

import pytest

from monthasdevmind.knowledge.chunking.code import CodeAwareChunker
from monthasdevmind.knowledge.chunking.text import TextChunker
from monthasdevmind.knowledge.embedding_contract import EmbeddingSpace, EmbeddingVector
from monthasdevmind.knowledge.policy import FileAccessPolicy, PolicyConfig
from monthasdevmind.knowledge.store import (
    EmbeddingSet,
    FrozenJSONObject,
    InvalidPublicationError,
    MutationAction,
    MutationAuthorization,
    MutationDeniedError,
    OpenMode,
    PathAliasConflictError,
    PolicyMismatchError,
    Publication,
    RevisionConflictError,
    SourceChangedError,
    SourceDeniedError,
    SQLiteKnowledgeStore,
    StoreBusyError,
    StoreCorruptionError,
    StoreIOError,
    UnsupportedStoreSchemaError,
)
from monthasdevmind.knowledge.store import _sqlite as backend

_GRANT = MutationAuthorization(b"test grant")
_PATH = Path("module.py")


class _Authorizer:
    def __init__(self):
        self.calls = []
        self.allow = True

    def authorize(self, authorization, /, **scope):
        self.calls.append(scope)
        return self.allow and authorization == _GRANT


@pytest.fixture(scope="module")
def windows_user_owner():
    if os.name != "nt":
        yield None
        return
    import ctypes as ct
    from ctypes import wintypes as wt

    from monthasdevmind.knowledge.store._windows_storage import WindowsStorage

    verifier = WindowsStorage()
    if verifier._process_sid(4) == verifier._user:
        yield verifier._user
        return
    # Elevated test runners can default to Administrators as owner of new files.
    security = ct.WinDLL("advapi32", use_last_error=True)
    change_owner = security.SetTokenInformation
    change_owner.argtypes = (wt.HANDLE, ct.c_int, ct.c_void_p, wt.DWORD)
    change_owner.restype = wt.BOOL
    token = wt.HANDLE()
    assert verifier._open_token(verifier._process(), 0x88, ct.byref(token))

    def token_info(kind):
        size = wt.DWORD()
        verifier._token_info(token, kind, None, 0, ct.byref(size))
        data = ct.create_string_buffer(size.value)
        assert verifier._token_info(token, kind, data, size, ct.byref(size))
        return data

    try:
        user = token_info(1)
        old_owner = token_info(4)
        owner = ct.cast(user, ct.POINTER(ct.c_void_p)).contents
        assert change_owner(token, 4, ct.byref(owner), ct.sizeof(owner))
        try:
            yield verifier._user
        finally:
            assert change_owner(token, 4, old_owner, ct.sizeof(ct.c_void_p))
    finally:
        verifier._close(token)


@pytest.fixture
def setup(tmp_path, windows_user_owner):
    tmp_path = tmp_path.resolve(strict=True)
    root = tmp_path / "repo"
    root.mkdir()
    private = tmp_path / "private"
    private.mkdir(mode=0o700)
    if windows_user_owner is not None:
        subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                (
                    "$ErrorActionPreference='Stop'; "
                    "$acl = Get-Acl -LiteralPath $env:F008_TEST_PRIVATE; "
                    "$sid = $env:F008_TEST_SID; "
                    '$acl.SetSecurityDescriptorSddlForm("O:${sid}D:P(A;OICI;FA;;;${sid})(A;OICI;FA;;;SY)"); '
                    "Set-Acl -LiteralPath $env:F008_TEST_PRIVATE -AclObject $acl"
                ),
            ],
            check=True,
            capture_output=True,
            text=True,
            env={
                **os.environ,
                "F008_TEST_PRIVATE": str(private),
                "F008_TEST_SID": windows_user_owner,
            },
        )
    return (
        root,
        private / "knowledge.sqlite3",
        FileAccessPolicy(PolicyConfig(root=root)),
        _Authorizer(),
    )


def _create(setup):
    _, db, policy, authorizer = setup
    return SQLiteKnowledgeStore.create(
        db, policy, authorizer=authorizer, authorization=_GRANT
    )


def _open(setup, mode=OpenMode.READ_ONLY):
    _, db, policy, authorizer = setup
    return SQLiteKnowledgeStore.open(db, policy, mode=mode, authorizer=authorizer)


def _publication(store, path=_PATH, *, code=False, size=12):
    source = store.admit_source(path)
    result = (
        CodeAwareChunker().chunk_text(source.text, path.as_posix())
        if code
        else tuple(TextChunker(size, 0).chunk_text(source.text, path.as_posix()))
    )
    return Publication(
        source, "1" * 64, result, FrozenJSONObject({"tag": "test"}), None
    )


def _publish(store, publication):
    return store.upsert_document(
        publication,
        expected=store.observe(publication.source.relative_path),
        authorization=_GRANT,
    )


def test_create_is_explicit_and_read_only_reopen_preserves_identity(setup):
    _, db, _, authorizer = setup
    with pytest.raises(StoreIOError):
        _open(setup, OpenMode.READ_WRITE_EXISTING)
    assert not db.exists()
    store = _create(setup)
    initial = store.observe_store()
    assert authorizer.calls[0]["action"] is MutationAction.CREATE
    assert initial.store_revision == 0
    store.close()
    store.close()
    with pytest.raises(StoreIOError):
        store.observe_store()
    reopened = _open(setup)
    assert reopened.observe_store() == initial
    assert reopened.get_document(_PATH) is None
    assert reopened.get_chunk("c1:" + "0" * 64) is None
    with pytest.raises(MutationDeniedError):
        reopened.delete_document(
            _PATH, expected=reopened.observe(_PATH), authorization=_GRANT
        )


def test_create_denial_or_existing_path_does_not_change_database(setup):
    _, db, _, authorizer = setup
    authorizer.allow = False
    with pytest.raises(MutationDeniedError):
        _create(setup)
    assert not db.exists()
    authorizer.allow = True
    _create(setup).close()
    previous = db.read_bytes()
    with pytest.raises(StoreIOError):
        _create(setup)
    assert db.read_bytes() == previous


def test_v1_schema_and_foreign_keys_are_enforced_on_store_connections(setup):
    store = _create(setup)
    _, db, _, _ = setup
    with store._operation(write=True) as (conn, _):
        assert conn.execute("PRAGMA application_id").fetchone() == (0x4D444D4B,)
        assert conn.execute("PRAGMA user_version").fetchone() == (1,)
        assert conn.execute("PRAGMA foreign_keys").fetchone() == (1,)
        assert conn.execute("PRAGMA secure_delete").fetchone() == (1,)
        assert conn.execute("PRAGMA journal_mode").fetchone() == ("delete",)
        strict = {row[1] for row in conn.execute("PRAGMA table_list") if row[5]}
        assert strict == {
            "store_meta",
            "documents",
            "chunks",
            "symbols",
            "vectors",
            "embedding_spaces",
        }
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO chunks (chunk_id,path,generation,ordinal,start_offset,end_offset,content,content_hash)"
                " VALUES ('id','missing',5,0,0,1,'x','hash')"
            )
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("UPDATE store_meta SET revision = 'not an integer'")
    with _open(setup)._operation() as (conn, _):
        assert conn.execute("PRAGMA foreign_keys").fetchone() == (1,)
    assert db.exists()


@pytest.mark.parametrize(
    "drift", ["PRAGMA user_version = 9", "CREATE TABLE unexpected (id INT)"]
)
def test_open_rejects_unknown_or_drifted_schema_without_changes(setup, drift):
    _create(setup).close()
    _, db, _, _ = setup
    with closing(sqlite3.connect(db, autocommit=True)) as conn:
        conn.execute(drift)
    before = db.read_bytes()
    with pytest.raises(UnsupportedStoreSchemaError):
        _open(setup, OpenMode.READ_WRITE_EXISTING)
    assert db.read_bytes() == before


def test_open_checks_repository_identity_and_active_policy(setup, tmp_path):
    _create(setup).close()
    root, db, _, authorizer = setup
    other = tmp_path / "other"
    other.mkdir()
    with pytest.raises(RevisionConflictError):
        _open((other, db, FileAccessPolicy(PolicyConfig(root=other)), authorizer))
    policy = FileAccessPolicy(PolicyConfig(root=root, max_file_size_bytes=64))
    with pytest.raises(PolicyMismatchError):
        _open((root, db, policy, authorizer))


def test_atomic_crud_replays_without_advancing_and_rejects_stale_revision(setup):
    root, _, _, _ = setup
    (root / _PATH).write_bytes(b"\xef\xbb\xbfone line\r\nfollowed by two\r\n")
    store = _create(setup)
    absent = store.observe(_PATH)
    publication = _publication(store)
    document = _publish(store, publication)
    current = store.observe(_PATH)
    assert current.generation == document.generation == 1
    reader = _open(setup)
    assert reader.get_document(_PATH) == document
    assert [
        reader.get_chunk(chunk.chunk_id).chunk for chunk in publication.result
    ] == list(publication.result)
    assert (
        store.upsert_document(publication, expected=current, authorization=_GRANT)
        == document
    )
    assert store.observe_store().store_revision == 1
    with pytest.raises(RevisionConflictError):
        store.upsert_document(publication, expected=absent, authorization=_GRANT)
    replacement = _publication(store, size=25)
    updated = store.replace_chunks(replacement, expected=current, authorization=_GRANT)
    assert updated.generation == 2 and updated.created_at == document.created_at
    assert reader.get_document(_PATH) == updated
    assert reader.get_chunk(publication.result[0].chunk_id) is None
    assert reader.get_chunk(replacement.result[0].chunk_id).generation == 2
    assert store.delete_document(
        _PATH, expected=store.observe(_PATH), authorization=_GRANT
    )
    assert reader.get_document(_PATH) is None
    assert reader.get_chunk(replacement.result[0].chunk_id) is None
    assert not store.delete_document(
        _PATH, expected=store.observe(_PATH), authorization=_GRANT
    )
    assert store.observe_store().store_revision == 3


def test_read_and_replace_refuse_changed_or_denied_source(setup):
    root, _, _, _ = setup
    file = root / _PATH
    file.write_bytes(b"one")
    store = _create(setup)
    first = _publication(store)
    _publish(store, first)
    file.write_bytes(b"different")
    current = store.observe(_PATH)
    with pytest.raises(SourceChangedError):
        store.get_chunk(first.result[0].chunk_id)
    with pytest.raises(SourceChangedError):
        store.upsert_document(first, expected=current, authorization=_GRANT)
    with pytest.raises(InvalidPublicationError):
        store.replace_chunks(
            _publication(store), expected=current, authorization=_GRANT
        )
    file.unlink()
    with pytest.raises(SourceDeniedError):
        store.get_document(_PATH)
    assert store.delete_document(_PATH, expected=current, authorization=_GRANT)


def test_schema_commits_all_f007_structure_and_passive_vectors(setup):
    root, db, _, _ = setup
    (root / _PATH).write_bytes(
        b"class Private:\r\n    def member(self):\r\n        return 1\r\n"
    )
    store = _create(setup)
    publication = _publication(store, code=True)
    space = EmbeddingSpace(provider="local", model="test", version="v1", dimension=1)
    vectors = tuple(
        EmbeddingVector(
            space=space, content_hash=item.chunk.content_hash, values=(1.0,)
        )
        for item in publication.result.chunks
    )
    publication = replace(publication, embeddings=EmbeddingSet(space, vectors))
    document = _publish(store, publication)
    reader = _open(setup)
    assert document.symbol_count == 2
    assert reader.get_document(_PATH).embedding_space == space
    for item, vector in zip(publication.result.chunks, vectors, strict=True):
        chunk = reader.get_chunk(item.chunk.chunk_id, include_embedding=True)
        assert chunk.code.symbol_index == item.symbol_index
        assert chunk.embedding == vector
        assert reader.get_chunk(item.chunk.chunk_id).embedding is None
    assert store.delete_document(
        _PATH, expected=store.observe(_PATH), authorization=_GRANT
    )
    with closing(sqlite3.connect(db)) as conn:
        for table in ("documents", "symbols", "chunks", "vectors", "embedding_spaces"):
            assert conn.execute(f"SELECT count(*) FROM {table}").fetchone() == (0,)


def test_failed_publication_keeps_old_generation_and_reader_never_sees_partial(
    setup, monkeypatch
):
    root, db, _, _ = setup
    (root / _PATH).write_bytes(b"private payload across several chunks\r\n")
    store = _create(setup)
    first = _publication(store)
    old = _publish(store, first)
    reader = _open(setup)
    real = backend._insert

    def insert_then_fail(*args):
        real(*args)
        assert db.with_name(db.name + "-journal").is_file()
        assert reader.get_document(_PATH) == old
        assert reader.get_chunk(first.result[0].chunk_id).generation == old.generation
        conn = args[0]
        conn.execute("INSERT INTO documents (path) VALUES (?)", ("private payload",))

    monkeypatch.setattr(backend, "_insert", insert_then_fail)
    with pytest.raises(StoreCorruptionError) as failure:
        _publish(store, _publication(store, size=24))
    assert "private" not in str(failure.value)
    assert str(root) not in repr(failure.value)
    assert failure.value.__context__ is None
    assert reader.get_document(_PATH) == old
    assert store.observe_store().store_revision == old.generation


def test_alias_conflict_is_checked_on_exact_names_without_leaking_paths(setup):
    root, _, _, _ = setup
    first, other = Path("caf\u00e9.md"), Path("cafe\u0301.md")
    (root / first).write_bytes(b"one")
    if (root / other).exists():
        pytest.skip("filesystem does not permit distinct normalization aliases")
    (root / other).write_bytes(b"two")
    store = _create(setup)
    _publish(store, _publication(store, first))
    with pytest.raises(PathAliasConflictError) as failure:
        _publish(store, _publication(store, other))
    assert other.name not in repr(failure.value)
    assert store.get_document(other) is None


def test_duplicate_document_and_chunk_keys_cannot_change_committed_records(setup):
    root, _, _, _ = setup
    (root / _PATH).write_bytes(b"one complete chunk")
    store = _create(setup)
    publication = _publication(store, size=64)
    original = _publish(store, publication)
    with store._operation(write=True) as (conn, _):
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO documents (path, alias_key, content_hash, size_bytes, "
                "pipeline_fingerprint, generation, created_at, updated_at, chunk_count, "
                "symbol_count, metadata) SELECT path, alias_key, content_hash, size_bytes, "
                "pipeline_fingerprint, generation, created_at, updated_at, chunk_count, "
                "symbol_count, metadata FROM documents WHERE path = ?",
                (_PATH.as_posix(),),
            )
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO chunks (chunk_id, path, generation, ordinal, start_offset, "
                "end_offset, content, content_hash) SELECT chunk_id, path, generation, "
                "ordinal + 1, start_offset, end_offset, content, content_hash "
                "FROM chunks WHERE chunk_id = ?",
                (publication.result[0].chunk_id,),
            )
    assert store.get_document(_PATH) == original
    assert (
        store.get_chunk(publication.result[0].chunk_id).generation
        == original.generation
    )


def test_storage_rejects_checkout_paths_and_passthrough_errors(setup):
    root, _, policy, authorizer = setup
    inside = root / "private.sqlite3"
    with pytest.raises(StoreIOError) as failure:
        SQLiteKnowledgeStore.create(
            inside, policy, authorizer=authorizer, authorization=_GRANT
        )
    assert not inside.exists()
    assert str(inside) not in repr(failure.value)
    assert failure.value.__context__ is None


def test_insecure_storage_is_rejected_before_creating_database(setup, tmp_path):
    _, _, policy, authorizer = setup
    directory = tmp_path.resolve(strict=True) / "not-private"
    directory.mkdir()
    if os.name != "nt":
        directory.chmod(0o755)
    db = directory / "unsafe.sqlite3"
    with pytest.raises(StoreIOError):
        SQLiteKnowledgeStore.create(
            db, policy, authorizer=authorizer, authorization=_GRANT
        )
    assert not db.exists()
    assert not authorizer.calls


def test_crud_authorizer_receives_scope_and_failure_never_advances_revision(setup):
    root, _, _, authorizer = setup
    (root / _PATH).write_bytes(b"contents")
    store = _create(setup)
    token = store.observe(_PATH)
    publication = _publication(store)
    authorizer.allow = False
    with pytest.raises(MutationDeniedError):
        store.upsert_document(publication, expected=token, authorization=_GRANT)
    assert authorizer.calls[-1] == {
        "action": MutationAction.UPSERT,
        "repository_id": token.repository_id,
        "target": _PATH,
        "policy_fingerprint": token.policy_fingerprint,
    }
    assert store.observe(_PATH) == token
    assert store.get_document(_PATH) is None


def test_busy_commit_rolls_back_without_retry_or_revision_change(setup):
    root, db, policy, authorizer = setup
    (root / _PATH).write_bytes(b"abcdefghijk")
    store = _create(setup)
    first = _publication(store, size=5)
    old = _publish(store, first)
    writer = SQLiteKnowledgeStore.open(
        db,
        policy,
        mode=OpenMode.READ_WRITE_EXISTING,
        authorizer=authorizer,
        busy_timeout_seconds=0.01,
    )
    replacement = _publication(writer, size=9)
    token = writer.observe(_PATH)
    with _open(setup)._operation() as (reader, _):
        assert reader.execute("SELECT generation FROM documents").fetchone() == (1,)
        with pytest.raises(StoreBusyError):
            writer.replace_chunks(replacement, expected=token, authorization=_GRANT)
    assert writer.observe(_PATH) == token
    assert writer.get_document(_PATH) == old
    assert writer.get_chunk(first.result[0].chunk_id) is not None
    assert writer.get_chunk(replacement.result[0].chunk_id) is None


def test_failed_bootstrap_rolls_back_an_empty_store(setup, monkeypatch):
    _, db, _, _ = setup
    real = backend._bootstrap

    def fail_before_commit(*args):
        real(*args)
        raise sqlite3.OperationalError("private bootstrap failure")

    monkeypatch.setattr(backend, "_bootstrap", fail_before_commit)
    with pytest.raises(StoreIOError) as failure:
        _create(setup)
    assert failure.value.__context__ is None
    assert not db.exists()
    assert not db.with_name(db.name + "-journal").exists()


def test_importing_sqlite_backend_opens_no_database_or_native_storage(tmp_path):
    script = """
import sys

def guard(event, args):
    if event in {"sqlite3.connect", "ctypes.dlopen", "os.mkdir"}:
        raise AssertionError(event)
    if event == "open":
        name, _, flags = args
        if not isinstance(name, str) or not name.endswith((".py", ".pyc", ".pyd", ".so")):
            raise AssertionError(event)
        if flags & 3:
            raise AssertionError("write")

sys.addaudithook(guard)
from monthasdevmind.knowledge.store import SQLiteKnowledgeStore
assert "monthasdevmind.knowledge.store._windows_storage" not in sys.modules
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
