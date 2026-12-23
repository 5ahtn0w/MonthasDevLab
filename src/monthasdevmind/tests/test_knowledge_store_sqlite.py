import ctypes as ct
import json
import os
import sqlite3
import subprocess
import sys
import traceback
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from ctypes import wintypes as wt
from dataclasses import replace
from pathlib import Path
from threading import Barrier

import pytest

from monthasdevmind.knowledge.chunking.code import CodeAwareChunker
from monthasdevmind.knowledge.chunking.text import TextChunker
from monthasdevmind.knowledge.embedding_contract import EmbeddingSpace, EmbeddingVector
from monthasdevmind.knowledge.policy import FileAccessPolicy, PolicyConfig
from monthasdevmind.knowledge.store import (
    Cursor,
    Delete,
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
    Replace,
    RevisionConflictError,
    SourceChangedError,
    SourceDeniedError,
    SQLiteKnowledgeStore,
    StaleCursorError,
    StoreBusyError,
    StoreCorruptionError,
    StoreIOError,
    StoreLimitError,
    UnsupportedStoreSchemaError,
    Upsert,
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


def _win_api(dll, name, result, *parameters):
    function = getattr(dll, name)
    function.restype = result
    function.argtypes = parameters
    return function


def _fail_windows_api(api, operation, token):
    code = ct.get_last_error()
    pytest.fail(
        f"Windows ACL fixture: {operation}; api={api}; winerror={code}; {token}",
        pytrace=False,
    )


@pytest.fixture(scope="module")
def windows_user_owner():
    if os.name != "nt":
        yield None
        return
    kernel = ct.WinDLL("kernel32", use_last_error=True)
    security = ct.WinDLL("advapi32", use_last_error=True)
    process = _win_api(kernel, "GetCurrentProcess", wt.HANDLE)
    close = _win_api(kernel, "CloseHandle", wt.BOOL, wt.HANDLE)
    free = _win_api(kernel, "LocalFree", wt.HLOCAL, wt.HLOCAL)
    open_token = _win_api(
        security,
        "OpenProcessToken",
        wt.BOOL,
        wt.HANDLE,
        wt.DWORD,
        ct.POINTER(wt.HANDLE),
    )
    info = _win_api(
        security,
        "GetTokenInformation",
        wt.BOOL,
        wt.HANDLE,
        ct.c_int,
        ct.c_void_p,
        wt.DWORD,
        ct.POINTER(wt.DWORD),
    )
    change_owner = _win_api(
        security,
        "SetTokenInformation",
        wt.BOOL,
        wt.HANDLE,
        ct.c_int,
        ct.c_void_p,
        wt.DWORD,
    )
    sid_text = _win_api(
        security,
        "ConvertSidToStringSidW",
        wt.BOOL,
        ct.c_void_p,
        ct.POINTER(wt.LPWSTR),
    )
    details = "elevated=unknown; default_owner_matches_user=unknown"
    token = wt.HANDLE()
    if not open_token(process(), 0x08, ct.byref(token)):  # TOKEN_QUERY
        _fail_windows_api("OpenProcessToken", "query primary token", details)

    def token_info(kind, category):
        size = wt.DWORD()
        info(token, kind, None, 0, ct.byref(size))
        if ct.get_last_error() != 122 or not size.value:  # ERROR_INSUFFICIENT_BUFFER
            _fail_windows_api("GetTokenInformation", category, details)
        data = ct.create_string_buffer(size.value)
        if not info(token, kind, data, size, ct.byref(size)):
            _fail_windows_api("GetTokenInformation", category, details)
        return data

    def as_sid(data):
        output = wt.LPWSTR()
        if not sid_text(ct.c_void_p.from_buffer(data), ct.byref(output)):
            _fail_windows_api("ConvertSidToStringSidW", "read token SID", details)
        try:
            return output.value
        finally:
            free(ct.cast(output, ct.c_void_p))

    try:
        elevation, returned = wt.DWORD(), wt.DWORD()
        if not info(
            token, 20, ct.byref(elevation), ct.sizeof(elevation), ct.byref(returned)
        ):
            _fail_windows_api("GetTokenInformation", "query token elevation", details)
        elevated = bool(elevation.value)
        details = f"elevated={elevated}; default_owner_matches_user=unknown"
        user = token_info(1, "query token user")
        old_owner = token_info(4, "query default token owner")
        sid = as_sid(user)
        matches = sid == as_sid(old_owner)
        details = f"elevated={elevated}; default_owner_matches_user={matches}"
        if matches:
            yield sid, details
            return

        # SQLite creates its files with the process token's default owner.
        adjustable = wt.HANDLE()
        if not open_token(
            process(), 0x80, ct.byref(adjustable)
        ):  # TOKEN_ADJUST_DEFAULT
            _fail_windows_api("OpenProcessToken", "adjust default token owner", details)
        owner = ct.c_void_p.from_buffer(user)
        try:
            if not change_owner(adjustable, 4, ct.byref(owner), ct.sizeof(owner)):
                _fail_windows_api(
                    "SetTokenInformation", "set default token owner", details
                )
            try:
                yield sid, f"{details}; default_owner_adjusted=True"
            finally:
                if not change_owner(adjustable, 4, old_owner, ct.sizeof(owner)):
                    _fail_windows_api(
                        "SetTokenInformation", "restore default token owner", details
                    )
        finally:
            close(adjustable)
    finally:
        close(token)


def _create_windows_state_dir(path, sid, token, *, extra_ace=""):
    class SecurityAttributes(ct.Structure):
        _fields_ = [
            ("length", wt.DWORD),
            ("descriptor", ct.c_void_p),
            ("inherit_handle", wt.BOOL),
        ]

    kernel = ct.WinDLL("kernel32", use_last_error=True)
    security = ct.WinDLL("advapi32", use_last_error=True)
    convert = _win_api(
        security,
        "ConvertStringSecurityDescriptorToSecurityDescriptorW",
        wt.BOOL,
        wt.LPCWSTR,
        wt.DWORD,
        ct.POINTER(ct.c_void_p),
        ct.POINTER(wt.DWORD),
    )
    mkdir = _win_api(
        kernel, "CreateDirectoryW", wt.BOOL, wt.LPCWSTR, ct.POINTER(SecurityAttributes)
    )
    free = _win_api(kernel, "LocalFree", wt.HLOCAL, wt.HLOCAL)
    descriptor = ct.c_void_p()
    sddl = f"O:{sid}D:P(A;OICI;FA;;;{sid})"
    if sid != "S-1-5-18":
        sddl += "(A;OICI;FA;;;SY)"
    if not convert(sddl + extra_ace, 1, ct.byref(descriptor), None):
        _fail_windows_api(convert.__name__, "build private directory descriptor", token)
    try:
        attributes = SecurityAttributes(
            ct.sizeof(SecurityAttributes), descriptor, False
        )
        if not mkdir(str(path), ct.byref(attributes)):
            _fail_windows_api(
                mkdir.__name__, "create private temporary directory", token
            )
    finally:
        free(descriptor)


def _assert_windows_state_acl(path, principal, *, directory):
    from monthasdevmind.knowledge.store._windows_storage import (
        _ACE,
        _ACL,
        WindowsStorage,
    )

    sid, token = principal
    reader = WindowsStorage()
    size = wt.DWORD()
    reader._security(str(path), 5, None, 0, ct.byref(size))  # Owner and DACL.
    if ct.get_last_error() != 122 or not size.value:
        _fail_windows_api("GetFileSecurityW", "size stored ACL", token)
    descriptor = ct.create_string_buffer(size.value)
    if not reader._security(str(path), 5, descriptor, size, ct.byref(size)):
        _fail_windows_api("GetFileSecurityW", "read stored ACL", token)
    owner, dacl = ct.c_void_p(), ct.c_void_p()
    present, defaulted = wt.BOOL(), wt.BOOL()
    control, revision = wt.WORD(), wt.DWORD()
    if not reader._owner(descriptor, ct.byref(owner), ct.byref(defaulted)):
        _fail_windows_api("GetSecurityDescriptorOwner", "verify stored owner", token)
    if not reader._control(descriptor, ct.byref(control), ct.byref(revision)):
        _fail_windows_api(
            "GetSecurityDescriptorControl", "verify stored protection", token
        )
    if not reader._dacl(
        descriptor, ct.byref(present), ct.byref(dacl), ct.byref(defaulted)
    ):
        _fail_windows_api("GetSecurityDescriptorDacl", "verify stored ACL", token)
    if not (owner.value and present.value and dacl.value):
        pytest.fail("Windows state descriptor lacks an owner or DACL", pytrace=False)
    if reader._sid(owner.value) != sid:
        pytest.fail("Windows state owner differs from the token user", pytrace=False)
    if directory and not control.value & 0x1000:  # SE_DACL_PROTECTED
        pytest.fail("Windows state directory DACL is not protected", pytrace=False)
    trustees = set()
    count = ct.cast(dacl, ct.POINTER(_ACL)).contents.count
    for index in range(count):
        entry = ct.c_void_p()
        if not reader._ace(dacl, index, ct.byref(entry)):
            _fail_windows_api("GetAce", "verify stored access entry", token)
        ace = ct.cast(entry, ct.POINTER(_ACE)).contents
        # A file can receive the parent's effective ACEs without the inherited marker.
        flags = (0x03,) if directory else (0, 0x10)
        if (ace.kind, ace.mask) != (0, 0x001F01FF) or ace.flags not in flags:
            pytest.fail(
                "Windows state ACL has unexpected rights or flags", pytrace=False
            )
        trustees.add(reader._sid(entry.value + ct.sizeof(_ACE)))
    if trustees != {sid, "S-1-5-18"} or count != len(trustees):
        pytest.fail("Windows state ACL has unexpected trustees", pytrace=False)


@pytest.fixture
def setup(tmp_path, windows_user_owner):
    tmp_path = tmp_path.resolve(strict=True)
    root = tmp_path / "repo"
    root.mkdir()
    private = tmp_path / "private"
    if windows_user_owner is None:
        private.mkdir(mode=0o700)
    else:
        _create_windows_state_dir(private, *windows_user_owner)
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
    setup, monkeypatch, windows_user_owner
):
    root, db, _, _ = setup
    (root / _PATH).write_bytes(b"private payload across several chunks\r\n")
    store = _create(setup)
    first = _publication(store)
    old = _publish(store, first)
    reader = _open(setup)
    real = backend._insert
    journal = db.with_name(db.name + "-journal")
    if windows_user_owner is not None:
        _assert_windows_state_acl(db.parent, windows_user_owner, directory=True)
        _assert_windows_state_acl(db, windows_user_owner, directory=False)

    def insert_then_fail(*args):
        real(*args)
        assert journal.is_file()
        if windows_user_owner is not None:
            _assert_windows_state_acl(journal, windows_user_owner, directory=False)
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
    assert not journal.exists()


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


@pytest.mark.parametrize(
    ("boundary", "expected_error", "message"),
    [
        ("source", SourceDeniedError, "source_denied"),
        ("sqlite", StoreIOError, "store_io"),
    ],
)
def test_store_errors_drop_sensitive_io_and_caller_context(
    setup, monkeypatch, boundary, expected_error, message
):
    root, db, _, _ = setup
    (root / _PATH).write_bytes(b"synthetic authorized source\n")
    with closing(_create(setup)) as store:
        before = db.read_bytes()
        token = store.observe_store()
        caller_marker = f"{root} synthetic-f008-caller-secret"
        io_marker = "synthetic-f008-io-secret"
        calls = []

        def io_failure(*args, **kwargs):
            calls.append(boundary)
            if boundary == "source":
                raise OSError(io_marker)
            raise sqlite3.OperationalError(io_marker)

        with monkeypatch.context() as faults:
            if boundary == "source":
                faults.setattr(backend, "open_protected_binary", io_failure)
            else:
                faults.setattr(backend, "_connect", io_failure)
            try:
                raise RuntimeError(caller_marker)
            except RuntimeError:
                with pytest.raises(expected_error) as failure:
                    store.admit_source(_PATH)
        error = failure.value
        assert str(error) == message
        assert repr(error) == f"{expected_error.__name__}({message!r})"
        assert error.__cause__ is None
        assert error.__context__ is None
        formatted = "".join(traceback.format_exception(error))
        assert io_marker not in formatted
        assert caller_marker not in formatted
        assert str(root) not in formatted
        assert calls == [boundary]
        assert db.read_bytes() == before
        assert store.observe_store() == token


def test_insecure_storage_is_rejected_before_creating_database(
    setup, tmp_path, windows_user_owner
):
    _, _, policy, authorizer = setup
    directory = tmp_path.resolve(strict=True) / "not-private"
    directory.mkdir()
    insecure = [directory]
    if windows_user_owner is None:
        directory.chmod(0o755)
    else:
        with pytest.raises(
            pytest.fail.Exception, match=r"api=CreateDirectoryW; winerror=183;"
        ) as failure:
            _create_windows_state_dir(directory, *windows_user_owner)
        assert str(directory) not in str(failure.value)
        assert windows_user_owner[0] not in str(failure.value)
        extra_trustee = directory.with_name("unexpected-trustee")
        _create_windows_state_dir(
            extra_trustee, *windows_user_owner, extra_ace="(A;OICI;FR;;;BA)"
        )
        insecure.append(extra_trustee)

    for candidate in insecure:
        db = candidate / "unsafe.sqlite3"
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


def test_create_succeeds_without_sidecars_and_leaves_no_journal(setup):
    _, db, _, _ = setup
    _create(setup).close()
    assert not db.with_name(db.name + "-journal").exists()
    assert _open(setup).observe_store().store_revision == 0


@pytest.mark.parametrize("suffix", ["-journal", "-wal", "-shm"])
def test_create_rejects_preexisting_sidecar_before_sqlite_connect(
    setup, monkeypatch, suffix
):
    _, db, _, _ = setup
    sidecar = db.with_name(db.name + suffix)
    payload = b"synthetic sidecar bytes"
    sidecar.write_bytes(payload)
    connects = []
    real_connect = backend.sqlite3.connect

    def recording_connect(*args, **kwargs):
        connects.append(args)
        return real_connect(*args, **kwargs)

    monkeypatch.setattr(backend.sqlite3, "connect", recording_connect)
    with pytest.raises(StoreIOError) as failure:
        _create(setup)
    assert connects == []
    assert str(failure.value) == "store_io"
    assert failure.value.__context__ is None
    assert failure.value.__cause__ is None
    assert not db.exists()
    assert sidecar.read_bytes() == payload


def test_planted_journal_is_admitted_by_default_check_so_create_rejection_is_presence_based(
    setup,
):
    root, db, _, _ = setup
    _create(setup).close()
    journal = db.with_name(db.name + "-journal")
    payload = b"synthetic journal bytes"
    journal.write_bytes(payload)
    # Su POSIX check() accetta i file dell'archivio solo 0600 del proprietario: un journal 0644
    # (umask 022) verrebbe rifiutato per i permessi prima che per la presenza, e il test non
    # misurerebbe più ciò che dichiara.
    journal.chmod(0o600)
    assert backend.StoragePath(db, root).check() is True
    with pytest.raises(StoreIOError):
        backend.StoragePath(db, root).check(reject_journal=True)
    assert journal.read_bytes() == payload


def test_create_never_removes_a_preexisting_journal(setup, monkeypatch):
    _, db, _, _ = setup
    journal = db.with_name(db.name + "-journal")
    payload = b"synthetic journal bytes"
    journal.write_bytes(payload)
    removed = []
    real_unlink = backend.Path.unlink

    def recording_unlink(self, *args, **kwargs):
        removed.append(self)
        return real_unlink(self, *args, **kwargs)

    monkeypatch.setattr(backend.Path, "unlink", recording_unlink)
    with pytest.raises(StoreIOError):
        _create(setup)
    assert journal.read_bytes() == payload
    assert journal not in removed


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


def test_empty_and_noop_batches_preserve_revision_and_input_order(setup):
    root, _, _, _ = setup
    (root / _PATH).write_bytes(b"current")
    store = _create(setup)
    initial = store.observe_store()
    assert store.apply_batch([], authorization=_GRANT) == ()
    assert store.observe_store() == initial
    publication = _publication(store)
    (document,) = store.apply_batch(
        [Upsert(publication, store.observe(_PATH))], authorization=_GRANT
    )
    missing = Path("missing.py")
    assert store.apply_batch(
        [
            Delete(missing, store.observe(missing)),
            Replace(publication, store.observe(_PATH)),
        ],
        authorization=_GRANT,
    ) == (False, document)
    assert store.observe_store().store_revision == 1


def test_mixed_batch_publishes_one_generation_in_input_order(setup):
    root, _, _, _ = setup
    first, second = Path("a.py"), Path("b.py")
    for path in (_PATH, first, second):
        (root / path).write_bytes(b"complete generation")
    store = _create(setup)
    old = _publication(store)
    _publish(store, old)
    inserted, deleted, next_insert = store.apply_batch(
        [
            Upsert(_publication(store, second), store.observe(second)),
            Delete(_PATH, store.observe(_PATH)),
            Upsert(_publication(store, first), store.observe(first)),
        ],
        authorization=_GRANT,
    )
    assert deleted is True
    assert (inserted.relative_path, next_insert.relative_path) == (second, first)
    assert (
        inserted.generation
        == next_insert.generation
        == store.observe_store().store_revision
        == 2
    )
    assert store.get_chunk(old.result[0].chunk_id) is None


def test_batch_duplicate_targets_and_limit_are_checked_before_authorization(setup):
    _, _, _, authorizer = setup
    store = _create(setup)
    paths = [Path(f"private-{index}.py") for index in range(33)]
    changes = [Delete(path, store.observe(path)) for path in paths]
    initial_calls = len(authorizer.calls)
    with pytest.raises(InvalidPublicationError) as failure:
        store.apply_batch([changes[0], changes[0]], authorization=_GRANT)
    assert "private" not in repr(failure.value)
    with pytest.raises(StoreLimitError):
        store.apply_batch(changes, authorization=_GRANT)
    assert len(authorizer.calls) == initial_calls
    assert store.apply_batch(changes[:32], authorization=_GRANT) == (False,) * 32
    assert store.observe_store().store_revision == 0


def test_batch_canonical_json_budget_is_inclusive(setup, monkeypatch):
    store = _create(setup)
    path = Path("é.md")
    token = store.observe(path)
    exact = len(
        json.dumps(
            [
                {
                    "action": "delete",
                    "target": path.as_posix(),
                    "expected": [
                        str(token.store_id),
                        token.repository_id,
                        token.policy_fingerprint,
                        path.as_posix(),
                        None,
                        token.store_revision,
                    ],
                }
            ],
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode()
    )
    assert backend.MAX_BATCH_BYTES == 128 * 1024**2
    monkeypatch.setattr(backend, "MAX_BATCH_BYTES", exact)
    assert store.apply_batch([Delete(path, token)], authorization=_GRANT) == (False,)
    monkeypatch.setattr(backend, "MAX_BATCH_BYTES", exact - 1)
    with pytest.raises(StoreLimitError):
        store.apply_batch([Delete(path, token)], authorization=_GRANT)


def test_batch_case_only_rename_checks_aliases_on_final_state(setup):
    root, _, _, _ = setup
    old_path, new_path = Path("Mixed.md"), Path("mixed.md")
    (root / old_path).write_bytes(b"rename target")
    store = _create(setup)
    original = _publish(store, _publication(store, old_path))
    intermediate = root / "rename-temp.md"
    (root / old_path).rename(intermediate)
    intermediate.rename(root / new_path)
    publication = _publication(store, new_path)
    with pytest.raises(PathAliasConflictError):
        _publish(store, publication)
    inserted, deleted = store.apply_batch(
        [
            Upsert(publication, store.observe(new_path)),
            Delete(old_path, store.observe(old_path)),
        ],
        authorization=_GRANT,
    )
    assert deleted is True and inserted.generation == original.generation + 1
    assert store.get_document(old_path) is None


def test_batch_rejects_absent_and_present_aba_tokens(setup):
    root, _, _, _ = setup
    (root / _PATH).write_bytes(b"unchanged")
    store = _create(setup)
    first_absent = store.observe(_PATH)
    publication = _publication(store)
    _publish(store, publication)
    first_present = store.observe(_PATH)
    store.delete_document(_PATH, expected=first_present, authorization=_GRANT)
    with pytest.raises(RevisionConflictError):
        store.apply_batch([Upsert(publication, first_absent)], authorization=_GRANT)
    replacement = _publish(store, publication)
    with pytest.raises(RevisionConflictError):
        store.apply_batch([Delete(_PATH, first_present)], authorization=_GRANT)
    assert store.get_document(_PATH) == replacement


def test_batch_failure_rolls_back_every_target_and_concurrent_reader_sees_old_state(
    setup, monkeypatch
):
    root, _, _, _ = setup
    other = Path("other.md")
    for path in (_PATH, other):
        (root / path).write_bytes(b"original multiple words")
    store = _create(setup)
    old = _publish(store, _publication(store))
    reader = _open(setup)
    revision = store.observe_store()
    real = backend._insert

    def fail_late(*args):
        real(*args)
        if args[1] == other.as_posix():
            assert reader.get_document(_PATH) == old
            assert reader.get_document(other) is None
            assert reader.observe_store() == revision
            raise sqlite3.OperationalError("private payload")

    monkeypatch.setattr(backend, "_insert", fail_late)
    with pytest.raises(StoreIOError) as failure:
        store.apply_batch(
            [
                Replace(_publication(store, size=8), store.observe(_PATH)),
                Upsert(_publication(store, other), store.observe(other)),
            ],
            authorization=_GRANT,
        )
    assert "private payload" not in repr(failure.value)
    assert failure.value.__context__ is None
    assert reader.get_document(_PATH) == old
    assert reader.get_document(other) is None
    assert reader.observe_store() == revision


def test_concurrent_writers_get_one_commit_and_one_cas_conflict(setup):
    root, _, _, _ = setup
    (root / _PATH).write_bytes(b"complete")
    first = _create(setup)
    second = _open(setup, OpenMode.READ_WRITE_EXISTING)
    token = first.observe(_PATH)
    publication = _publication(first)
    barrier = Barrier(2, timeout=10)

    def try_commit(store):
        barrier.wait()
        try:
            store.apply_batch([Upsert(publication, token)], authorization=_GRANT)
        except RevisionConflictError:
            return "conflict"
        return "commit"

    with ThreadPoolExecutor(2) as executor:
        results = tuple(executor.map(try_commit, (first, second)))
    assert sorted(results) == ["commit", "conflict"]
    assert first.observe_store().store_revision == 1


def test_chunk_pages_are_deterministic_and_can_resume_on_another_handle(setup):
    root, _, _, _ = setup
    store = _create(setup)
    paths = (Path("z.md"), Path("A.md"))
    for path in paths:
        (root / path).write_bytes(b"abcdefghij" * 12)
        _publish(store, _publication(store, path, size=2))
    first = store.iterate_chunks()
    assert len(first.items) == 50 and first.next_cursor is not None
    second = _open(setup).iterate_chunks(cursor=first.next_cursor, limit=100)
    assert len(second.items) == 70 and second.next_cursor is None
    keys = [
        (record.relative_path.as_posix(), record.chunk.ordinal, record.chunk.chunk_id)
        for record in (*first.items, *second.items)
    ]
    assert keys == sorted(set(keys))
    assert len(store.iterate_chunks(path=paths[1], limit=100).items) == 60
    for invalid_limit in (0, True, 101):
        with pytest.raises(InvalidPublicationError):
            store.iterate_chunks(limit=invalid_limit)


def test_page_budget_stops_before_next_row_and_rejects_oversized_single_row(
    setup, monkeypatch
):
    root, _, _, _ = setup
    (root / _PATH).write_bytes(b"abcdefgh")
    store = _create(setup)
    _publish(store, _publication(store, size=4))
    records = store.iterate_chunks().items
    payloads = [record.to_dict(include_payload=True) for record in records]
    size = lambda value: len(
        json.dumps(value, separators=(",", ":"), ensure_ascii=False).encode()
    )
    boundary = size(payloads)
    assert backend.MAX_PAGE_BYTES == 8 * 1024**2
    monkeypatch.setattr(backend, "MAX_PAGE_BYTES", boundary)
    assert len(store.iterate_chunks().items) == 2
    monkeypatch.setattr(backend, "MAX_PAGE_BYTES", boundary - 1)
    page = store.iterate_chunks()
    assert len(page.items) == 1 and page.next_cursor is not None
    assert store.iterate_chunks(cursor=page.next_cursor).items == records[1:]
    monkeypatch.setattr(backend, "MAX_PAGE_BYTES", size(payloads[:1]) - 1)
    with pytest.raises(StoreLimitError):
        store.iterate_chunks()


def test_cursors_reject_tampering_scope_mismatch_and_material_writes(setup):
    root, _, _, _ = setup
    (root / _PATH).write_bytes(b"abcdefgh" * 3)
    store = _create(setup)
    publication = _publication(store, size=4)
    _publish(store, publication)
    page = store.iterate_chunks(limit=1)
    cursor = page.next_cursor
    assert _PATH.name not in repr(cursor)
    for options in (
        {"cursor": Cursor("private-invalid")},
        {"cursor": Cursor(cursor.value + "a")},
        {"path": _PATH, "cursor": cursor},
        {"include_embedding": True, "cursor": cursor},
    ):
        with pytest.raises(StaleCursorError) as failure:
            store.iterate_chunks(**options)
        assert "private" not in repr(failure.value)
        assert failure.value.__context__ is None
    _publish(store, publication)
    assert store.iterate_chunks(limit=1, cursor=cursor).items[0].chunk.ordinal == 1
    _publish(store, replace(publication, metadata=FrozenJSONObject({"changed": True})))
    with pytest.raises(StaleCursorError):
        store.iterate_chunks(cursor=cursor)


def test_pages_revalidate_once_per_returned_document_and_never_filter_failures(
    setup, monkeypatch
):
    root, _, _, _ = setup
    other = Path("z.md")
    for path in (_PATH, other):
        (root / path).write_bytes(b"long enough")
    store = _create(setup)
    for path in (_PATH, other):
        _publish(store, _publication(store, path, size=4))
    actual = store._read_source
    reads = []

    def count(path):
        reads.append(path)
        return actual(path)

    monkeypatch.setattr(store, "_read_source", count)
    assert len(store.iterate_chunks().items) > 2
    assert reads == [_PATH, other]
    (root / other).write_bytes(b"outdated")
    with pytest.raises(SourceChangedError):
        store.iterate_chunks()


def test_symbol_pages_and_embedding_projection_preserve_passive_contract(setup):
    root, _, _, _ = setup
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
    _publish(store, replace(publication, embeddings=EmbeddingSet(space, vectors)))
    first = store.iterate_symbols(_PATH, limit=1)
    second = store.iterate_symbols(_PATH, cursor=first.next_cursor)
    assert [item.symbol for item in (*first.items, *second.items)] == list(
        publication.result.symbols
    )
    assert second.next_cursor is None
    with pytest.raises(StaleCursorError):
        store.iterate_chunks(cursor=first.next_cursor)
    assert [
        item.embedding
        for item in store.iterate_chunks(space=space, include_embedding=True).items
    ] == list(vectors)
    assert all(
        item.embedding is None for item in store.iterate_chunks(space=space).items
    )
    assert store.iterate_chunks(space=replace(space, version="v2")).items == ()


def test_invalidation_requires_authorization_and_store_cas_and_revokes_old_epochs(
    setup,
):
    root, db, original_policy, authorizer = setup
    (root / _PATH).write_bytes(b"more than one chunk")
    store = _create(setup)
    stale = store.observe_store()
    _publish(store, _publication(store, size=4))
    active = store.observe_store()
    reader = _open(setup)
    cursor = reader.iterate_chunks(limit=1).next_cursor
    new_policy = FileAccessPolicy(PolicyConfig(root=root, max_file_size_bytes=8))
    with pytest.raises(RevisionConflictError):
        store.invalidate(new_policy, expected=stale, authorization=_GRANT)
    authorizer.allow = False
    with pytest.raises(MutationDeniedError):
        store.invalidate(new_policy, expected=active, authorization=_GRANT)
    authorizer.allow = True
    assert reader.observe_store() == active
    updated = store.invalidate(new_policy, expected=active, authorization=_GRANT)
    assert updated.store_revision == active.store_revision + 1
    assert authorizer.calls[-1]["policy_fingerprint"] == updated.policy_fingerprint
    with pytest.raises(StaleCursorError):
        reader.iterate_chunks(cursor=cursor)
    with pytest.raises(PolicyMismatchError):
        _open(setup)
    reopened = SQLiteKnowledgeStore.open(
        db,
        new_policy,
        mode=OpenMode.READ_WRITE_EXISTING,
        authorizer=authorizer,
    )
    assert reopened.observe_store() == updated
    assert reopened.get_document(_PATH) is None
    assert reopened.iterate_chunks().items == ()
    rerotated = reopened.invalidate(
        original_policy, expected=updated, authorization=_GRANT
    )
    assert rerotated.store_id != active.store_id
    with pytest.raises(RevisionConflictError):
        reader.observe_store()
    assert _open(setup).observe_store() == rerotated


def test_invalidation_rollback_preserves_data_and_cursors(setup, monkeypatch):
    root, _, _, _ = setup
    (root / _PATH).write_bytes(b"more than one chunk")
    store = _create(setup)
    document = _publish(store, _publication(store, size=4))
    revision = store.observe_store()
    reader = _open(setup)
    cursor = reader.iterate_chunks(limit=1).next_cursor
    replacement = FileAccessPolicy(PolicyConfig(root=root, max_file_size_bytes=64))

    def fail(_):
        raise sqlite3.OperationalError("private")

    monkeypatch.setattr(backend, "_prune_spaces", fail)
    with pytest.raises(StoreIOError):
        store.invalidate(replacement, expected=revision, authorization=_GRANT)
    assert reader.observe_store() == revision
    assert reader.get_document(_PATH) == document
    assert reader.iterate_chunks(cursor=cursor).items


def test_revocation_during_source_check_prevents_cursor_page_return(setup, monkeypatch):
    root, _, _, _ = setup
    (root / _PATH).write_bytes(b"more than three chunks")
    writer = _create(setup)
    _publish(writer, _publication(writer, size=4))
    expected = writer.observe_store()
    reader = _open(setup)
    cursor = reader.iterate_chunks(limit=1).next_cursor
    replacement = FileAccessPolicy(PolicyConfig(root=root, max_file_size_bytes=64))
    verify = reader._verify_source

    def verify_then_revoke(*args):
        source = verify(*args)
        writer.invalidate(replacement, expected=expected, authorization=_GRANT)
        return source

    monkeypatch.setattr(reader, "_verify_source", verify_then_revoke)
    with pytest.raises(StaleCursorError):
        reader.iterate_chunks(cursor=cursor)


def test_batch_denial_for_one_target_prevents_all_source_checks_and_writes(
    setup, monkeypatch
):
    root, _, _, authorizer = setup
    other = Path("private.py")
    for path in (_PATH, other):
        (root / path).write_bytes(b"source")
    store = _create(setup)
    changes = [
        Upsert(_publication(store, path), store.observe(path))
        for path in (_PATH, other)
    ]
    observed_targets = []

    def authorize(_, /, **scope):
        observed_targets.append(scope["target"])
        return scope["target"] != other

    def unexpected_read(_):
        pytest.fail("a denied batch must not read any of the sources")

    monkeypatch.setattr(authorizer, "authorize", authorize)
    monkeypatch.setattr(store, "_read_source", unexpected_read)
    with pytest.raises(MutationDeniedError) as failure:
        store.apply_batch(changes, authorization=_GRANT)
    assert "private" not in repr(failure.value)
    assert observed_targets == [_PATH, other]
    assert store.observe_store().store_revision == 0
    assert store.get_document(_PATH) is None
