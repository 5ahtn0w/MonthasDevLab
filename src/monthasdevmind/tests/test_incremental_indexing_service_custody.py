"""L3-E native qualification on disposable synthetic fixtures. Test-only."""

import ctypes as ct
import os
import sqlite3
import sys
import tempfile
import traceback
from contextlib import closing
from pathlib import Path

import pytest

from monthasdevmind.knowledge.indexing import IndexingError
from monthasdevmind.knowledge.store._storage import StoragePath
from monthasdevmind.knowledge.store.errors import StoreIOError
from monthasdevmind.tests.support_broker_gate import (
    _enroll,
    _GateNative,
    _open_gate,
)
from monthasdevmind.tests.support_manifest_persistence import (
    _safe,
    _storage_fixture,  # noqa: F401 - pytest fixture
)
from monthasdevmind.tests.support_service_custody import (
    _READ_WRITE,
    DATABASE,
    JOURNAL,
    SHM,
    WAL,
    observe,
    open_observer,
    set_process_default_owner,
)
from monthasdevmind.tests.test_incremental_indexing_manifest_persistence import (
    _PROCESS_TIMEOUT,
    _directory_worker,
    _finished,
    _receive,
)

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Native NTFS fixture")


def _admitted(path: Path, root: Path, *, reject_journal: bool = False) -> bool:
    try:
        StoragePath(path, root).check(reject_journal=reject_journal)
    except StoreIOError:
        return False
    return True


def _refused(operation) -> bool:
    try:
        operation()
    except StoreIOError:
        return True
    return False


def _repository(fixture) -> Path:
    root = fixture.path.parent / "repo"
    root.mkdir(exist_ok=True)
    return root


def test_write_principal_refusal_tracks_token_owner(fixture, record_property):
    native = fixture._native
    owner_matches = native.acl._process_sid(4) == native.acl._user
    assert not _refused(lambda: native.acl.check_principal(writing=False))
    refused = _refused(lambda: native.acl.check_principal(writing=True))
    assert refused == (not owner_matches)
    record_property("token_owner_equals_user", owner_matches)
    record_property("write_principal_refused", refused)
    record_property("administrator_role", bool(ct.windll.shell32.IsUserAnAdmin()))


def test_same_principal_holder_does_not_exclude_direct_manifest_writer(
    fixture, record_property
):
    manifest = fixture.path / "manifest.json"
    manifest.write_bytes(b"0" * 26)
    enrolled = _enroll(fixture)
    payload = (enrolled, b"1" * 26)
    with _open_gate(fixture._fd, enrolled) as gate:
        gate.acquire()
        with _directory_worker(fixture, _same_principal_child, payload) as (
            conn,
            child,
        ):
            assert _finished(conn, child) == ("not_ready", "written")
        gate.release()
    assert manifest.read_bytes() == b"1" * 26
    record_property("same_principal_write_while_gate_held", True)


def _same_principal_child(connection):
    handle, (enrolled, raw) = _receive(connection)
    native = _GateNative()
    parent = handle.detach()
    try:
        with _open_gate(parent, enrolled) as gate:
            try:
                gate.acquire()
                contention = "acquired"
            except IndexingError as error:
                contention = error.category
        fd = open_observer(native, parent, "manifest.json", _READ_WRITE)
        try:
            native._write(fd, raw)
        finally:
            native.source.close(fd)
        connection.send((contention, "written"))
    finally:
        native.source.close(parent)


def test_rollback_journal_custody_is_observed_during_transaction(
    fixture, record_property
):
    native, parent = fixture._native, fixture._fd
    path = fixture.path / DATABASE
    with closing(sqlite3.connect(path, isolation_level=None)) as conn:
        conn.execute("CREATE TABLE t (v TEXT)")
        conn.execute("INSERT INTO t VALUES ('original')")
        main = observe(native, parent, DATABASE)
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("UPDATE t SET v = 'changed'")
        journal = observe(native, parent, JOURNAL)
        admitted = _admitted(path, _repository(fixture))
        conn.execute("COMMIT")
    assert not (fixture.path / JOURNAL).exists()
    assert journal.identity[0] == main.identity[0]
    assert journal.identity != main.identity
    record_property("journal_owner_is_user", journal.owner == "user")
    record_property("journal_dacl_protected", journal.protected)
    record_property("main_owner_is_user", main.owner == "user")
    record_property("main_dacl_protected", main.protected)
    # F008 admits files on owner plus user/SYSTEM ACEs only: protection is not checked.
    expected = journal.owner == "user" and all(
        label in ("user", "system") for label, _, _ in journal.grants
    )
    assert admitted == (expected and main.owner == "user")


def test_wal_and_shm_custody_is_observed_in_separate_fixture(fixture, record_property):
    native, parent = fixture._native, fixture._fd
    path = fixture.path / DATABASE
    with closing(sqlite3.connect(path, isolation_level=None)) as conn:
        assert conn.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)
        conn.execute("CREATE TABLE w (v TEXT)")
        conn.execute("INSERT INTO w VALUES ('x')")
        wal = observe(native, parent, WAL)
        shm = observe(native, parent, SHM)
        rejected = not _admitted(path, _repository(fixture))
    record_property("wal_owner_is_user", wal.owner == "user")
    record_property("shm_owner_is_user", shm.owner == "user")
    record_property("wal_dacl_protected", wal.protected)
    record_property("shm_dacl_protected", shm.protected)
    assert wal.identity != shm.identity
    assert rejected
    record_property("wal_present_at_connection_close", (fixture.path / WAL).exists())


def test_statement_journal_location_is_observed(fixture, record_property):
    native, parent = fixture._native, fixture._fd
    path = fixture.path / DATABASE
    temporary = Path(tempfile.gettempdir())
    known = {DATABASE, JOURNAL, WAL, SHM}
    seen_fixture, seen_temp, profiles = set(), set(), []
    samples = 0

    with closing(sqlite3.connect(path, isolation_level=None)) as conn:
        conn.execute("CREATE TABLE s (n INTEGER CHECK (n < 100000))")
        conn.executemany("INSERT INTO s VALUES (?)", [(i,) for i in range(5000)])
        baseline_fixture = {entry.name for entry in os.scandir(fixture.path)}
        baseline_temp = {entry.name for entry in os.scandir(temporary)}

        def sample():
            nonlocal samples
            samples += 1
            if samples > 400:
                return 1
            for entry in os.scandir(fixture.path):
                name = entry.name
                if name in baseline_fixture or name in known or name in seen_fixture:
                    continue
                seen_fixture.add(name)
                profiles.append(observe(native, parent, name))
            seen_temp.update(
                entry.name
                for entry in os.scandir(temporary)
                if entry.name not in baseline_temp
            )
            return 0

        conn.execute("BEGIN")
        conn.set_progress_handler(sample, 1000)
        try:
            conn.execute("UPDATE s SET n = n + 1")
        finally:
            conn.set_progress_handler(None, 0)
        conn.execute("COMMIT")
    record_property("statement_journal_fixture_entries", len(seen_fixture))
    record_property("statement_journal_temp_entries", len(seen_temp))
    record_property("statement_journal_samples", samples)
    for item in profiles:
        record_property("statement_journal_owner_is_user", item.owner == "user")
        record_property("statement_journal_dacl_protected", item.protected)


def test_planted_journal_admission_tracks_owner_without_journal_policy(
    fixture, record_property
):
    native = fixture._native
    path = fixture.path / DATABASE
    root = _repository(fixture)
    with closing(sqlite3.connect(path, isolation_level=None)) as conn:
        conn.execute("CREATE TABLE t (v TEXT)")
        conn.execute("INSERT INTO t VALUES ('original')")
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("UPDATE t SET v = 'changed'")
        captured = (fixture.path / JOURNAL).read_bytes()
        conn.execute("COMMIT")
    journal = fixture.path / JOURNAL
    journal.write_bytes(captured)
    owner_matches = native.acl._process_sid(4) == native.acl._user
    admitted = _admitted(path, root)
    # C3 global remains incomplete: the default check admits a present -journal when
    # the owner matches; reject_journal is the create-only opt-in (E7-D1).
    assert admitted == owner_matches
    assert not _admitted(path, root, reject_journal=True)
    assert journal.read_bytes() == captured
    record_property("token_owner_equals_user", owner_matches)
    record_property("planted_journal_admitted", admitted)
    journal.unlink()


def _owner_set_child(connection):
    handle, (sid_text, database) = _receive(connection)
    native = _GateNative()
    parent = handle.detach()
    try:
        set_process_default_owner(sid_text)
        native.acl.check_principal(writing=True)
        path = Path(database)
        with closing(sqlite3.connect(path, isolation_level=None)) as conn:
            conn.execute("CREATE TABLE t (v TEXT)")
            conn.execute("INSERT INTO t VALUES ('original')")
            main = observe(native, parent, DATABASE)
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("UPDATE t SET v = 'changed'")
            journal = observe(native, parent, JOURNAL)
            conn.execute("COMMIT")
        connection.send(
            {
                "main_user": main.owner == "user",
                "main_protected": main.protected,
                "journal_user": journal.owner == "user",
                "journal_protected": journal.protected,
                "journal_grants": journal.grants,
            }
        )
    finally:
        native.source.close(parent)


def test_owner_set_process_observes_sidecar_custody(fixture, record_property):
    native = fixture._native
    path = fixture.path / DATABASE
    payload = (native.acl._user, str(path))
    with _directory_worker(fixture, _owner_set_child, payload) as (conn, child):
        result = _finished(conn, child)
    for key, value in result.items():
        if isinstance(value, bool):
            record_property(f"owner_set_{key}", value)
    assert result["main_user"] and result["journal_user"]
    assert not result["journal_protected"]


def _crash_sqlite_child(connection):
    handle, (sid_text, database) = _receive(connection)
    native = _GateNative()
    parent = handle.detach()
    set_process_default_owner(sid_text)
    native.acl.check_principal(writing=True)
    conn = sqlite3.connect(database, isolation_level=None)
    conn.execute("CREATE TABLE t (v TEXT)")
    conn.execute("INSERT INTO t VALUES ('original')")
    conn.execute("BEGIN IMMEDIATE")
    conn.execute("UPDATE t SET v = 'changed'")
    native.source.close(parent)
    os._exit(79)


def test_crash_with_open_journal_is_admitted_then_rolled_back(fixture, record_property):
    native = fixture._native
    path = fixture.path / DATABASE
    payload = (native.acl._user, str(path))
    _repository(fixture)
    with _directory_worker(fixture, _crash_sqlite_child, payload) as (conn, child):
        child.join(timeout=_PROCESS_TIMEOUT)
        assert child.exitcode == 79
    journal = observe(native, fixture._fd, JOURNAL)
    admitted = _admitted(path, _repository(fixture))
    with closing(sqlite3.connect(path, isolation_level=None)) as conn:
        value = conn.execute("SELECT v FROM t").fetchone()[0]
    record_property("crash_journal_owner_is_user", journal.owner == "user")
    record_property("crash_journal_dacl_protected", journal.protected)
    record_property("crash_journal_admitted_before_recovery", admitted)
    record_property("crash_value_after_recovery", value)
    record_property(
        "crash_journal_present_after_read_probe", (fixture.path / JOURNAL).exists()
    )
    assert admitted
    assert value == "original"


def test_gate_held_during_sqlite_transaction(fixture, record_property):
    native = fixture._native
    path = fixture.path / DATABASE
    enrolled = _enroll(fixture)
    conn = sqlite3.connect(path, isolation_level=None)
    try:
        conn.execute("CREATE TABLE g (v TEXT)")
        conn.execute("INSERT INTO g VALUES ('before')")
        with _open_gate(fixture._fd, enrolled) as gate:
            gate.acquire()
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("UPDATE g SET v = 'during'")
            assert (fixture.path / JOURNAL).exists()
            with _directory_worker(
                fixture, _gate_sqlite_child, (enrolled, str(path))
            ) as (worker_conn, child):
                outcome = _finished(worker_conn, child)
            assert outcome == ("not_ready", "locked", "raw-write-open")
            conn.execute("COMMIT")
            gate.release()
    finally:
        conn.close()
    assert not (fixture.path / JOURNAL).exists()
    assert native._check(fixture._fd, directory=True)[0] == fixture._identity
    record_property("gate_contention_while_sqlite_held", outcome[0])
    record_property("sqlite_lock_while_gate_held", outcome[1])
    record_property("raw_write_open_while_gate_held", outcome[2])


def _gate_sqlite_child(connection):
    handle, (enrolled, database) = _receive(connection)
    native = _GateNative()
    parent = handle.detach()
    try:
        with _open_gate(parent, enrolled) as gate:
            try:
                gate.acquire()
                contention = "acquired"
            except IndexingError as error:
                contention = error.category
        writer = sqlite3.connect(database, timeout=0, isolation_level=None)
        try:
            writer.execute("BEGIN IMMEDIATE")
            locked = "acquired"
        except sqlite3.OperationalError:
            locked = "locked"
        finally:
            writer.close()
        fd = open_observer(native, parent, DATABASE, _READ_WRITE)
        native.source.close(fd)
        connection.send((contention, locked, "raw-write-open"))
    finally:
        native.source.close(parent)


def test_refusal_is_sanitized_inside_active_exception(fixture):
    native, parent = fixture._native, fixture._fd
    secret = "SYNTHETIC_L3E_CALLER_SECRET"
    try:
        raise RuntimeError(secret)
    except RuntimeError:
        with pytest.raises(IndexingError, match="store_unavailable") as caught:

            @_safe
            def refused():
                return observe(native, parent, "absent-sidecar")

            refused()
    error = caught.value
    assert error.__cause__ is error.__context__ is None
    text = "".join(traceback.format_exception(error))
    assert secret not in text and str(fixture.path) not in text
