import hashlib
import os
import sqlite3
import subprocess
import sys
import threading
import time
import traceback
from datetime import UTC, datetime
from pathlib import Path

import pytest

from monthasdevmind.knowledge import state_store as state_store_module
from monthasdevmind.knowledge.changes import (
    BaselineConflictError,
    ChangeDetectionError,
    CorruptedStateStoreError,
    FileFingerprint,
    PolicyFingerprintMismatchError,
    RepositoryIdentityMismatchError,
    StateStoreBusyError,
    StateStoreError,
    UnsupportedSchemaError,
    VerificationMode,
)
from monthasdevmind.knowledge.policy import ConfigurationError
from monthasdevmind.knowledge.snapshot import RepositorySnapshot
from monthasdevmind.knowledge.state_store import (
    APPLICATION_ID,
    REQUIRED_TABLES,
    RepositoryStateStore,
    SnapshotRecord,
    compute_repository_identity,
)

SECRET = "secret-dir"


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "work" / SECRET / "repo"
    root.mkdir(parents=True)
    (root / "a.py").write_text("x = 1\n", encoding="utf-8")
    return root


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    folder = tmp_path / "state"
    folder.mkdir()
    return folder / "state.db"


def symlink_or_skip(link: Path, target: Path) -> None:
    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError):
        pytest.skip("symlink non supportati su questa piattaforma/permessi")


def initialized(db_path: Path, repo: Path) -> None:
    with RepositoryStateStore(db_path, repo) as store:
        store.check_integrity()


def query(db_path: Path, sql: str) -> list[tuple]:
    connection = sqlite3.connect(str(db_path))
    try:
        return connection.execute(sql).fetchall()
    finally:
        connection.close()


def assert_no_leak(error: BaseException, *tokens: str) -> None:
    rendered = "".join(traceback.format_exception(error))
    pending: list[BaseException | None] = [error]
    seen: list[BaseException] = []
    while pending:
        item = pending.pop()
        if item is None or item in seen:
            continue
        seen.append(item)
        pending.extend([item.__cause__, item.__context__])
        text = f"{item!s} {item!r}"
        for token in tokens:
            assert token not in text
    for token in tokens:
        assert token not in rendered


def test_valid_initialization_creates_schema_v1(repo, db_path):
    store = RepositoryStateStore(db_path, repo)
    assert not db_path.exists()
    store.check_integrity()
    store.close()

    assert query(db_path, "PRAGMA application_id") == [(APPLICATION_ID,)]
    assert query(db_path, "PRAGMA user_version") == [(1,)]
    tables = {
        name
        for (name,) in query(
            db_path, "SELECT name FROM sqlite_master WHERE type = 'table'"
        )
    }
    assert REQUIRED_TABLES <= tables
    identity = query(
        db_path, "SELECT value FROM meta WHERE key = 'repository_identity'"
    )
    assert identity == [(compute_repository_identity(repo),)]
    assert identity[0][0].startswith("v1:")
    assert str(repo) not in identity[0][0]


def test_initialization_is_lazy_and_closed_store_creates_nothing(repo, db_path):
    store = RepositoryStateStore(db_path, repo)
    assert not db_path.exists()
    store.close()
    assert not db_path.exists()
    assert store.closed


def test_reopening_existing_database_is_idempotent(repo, db_path):
    initialized(db_path, repo)
    before = db_path.read_bytes()
    with RepositoryStateStore(db_path, repo) as store:
        store.check_integrity()
    assert db_path.read_bytes() == before


def test_empty_existing_file_is_initialized(repo, db_path):
    db_path.write_bytes(b"")
    initialized(db_path, repo)
    assert query(db_path, "PRAGMA user_version") == [(1,)]


@pytest.mark.parametrize(
    "factory",
    [
        lambda tmp: Path("state.db"),
        lambda tmp: Path(":memory:"),
        lambda tmp: Path("file:state.db?mode=memory"),
        lambda tmp: Path("..") / "state.db",
    ],
)
def test_invalid_database_paths_are_rejected(repo, tmp_path, factory):
    with pytest.raises(ConfigurationError):
        RepositoryStateStore(factory(tmp_path), repo)


def test_non_path_arguments_are_rejected(repo, db_path):
    with pytest.raises(TypeError):
        RepositoryStateStore(str(db_path), repo)
    with pytest.raises(TypeError):
        RepositoryStateStore(db_path, str(repo))


def test_repository_root_must_be_absolute_existing_directory(db_path, tmp_path):
    with pytest.raises(ConfigurationError):
        RepositoryStateStore(db_path, Path("relative-root"))
    with pytest.raises(ConfigurationError):
        RepositoryStateStore(db_path, tmp_path / "missing-root")
    with pytest.raises(ConfigurationError):
        RepositoryStateStore(db_path, db_path.parent / "file.txt")


def test_database_inside_repository_is_rejected_without_creating_files(repo):
    nested = repo / "sub"
    nested.mkdir()
    for candidate in (repo / "state.db", nested / "state.db"):
        with pytest.raises(ConfigurationError) as info:
            RepositoryStateStore(candidate, repo)
        assert_no_leak(info.value, str(repo), SECRET)
    assert sorted(item.name for item in repo.iterdir()) == ["a.py", "sub"]


def test_database_inside_repository_through_symlinked_parent_is_rejected(
    repo, tmp_path
):
    link = tmp_path / "link-to-repo"
    symlink_or_skip(link, repo)
    with pytest.raises(ConfigurationError):
        RepositoryStateStore(link / "state.db", repo)


def test_database_symlink_is_rejected(repo, db_path, tmp_path):
    target = tmp_path / "state" / "real.db"
    initialized(target, repo)
    symlink_or_skip(db_path, target)
    with pytest.raises(ConfigurationError):
        RepositoryStateStore(db_path, repo)


def test_database_replaced_by_symlink_after_construction_is_rejected(
    repo, db_path, tmp_path
):
    store = RepositoryStateStore(db_path, repo)
    target = tmp_path / "state" / "real.db"
    initialized(target, repo)
    symlink_or_skip(db_path, target)
    with pytest.raises(ConfigurationError):
        store.check_integrity()
    store.close()


def test_database_directory_is_rejected(repo, tmp_path):
    folder = tmp_path / "state" / "dir.db"
    folder.mkdir(parents=True)
    with pytest.raises(ConfigurationError):
        RepositoryStateStore(folder, repo)


def test_missing_parent_directory_is_not_created(repo, tmp_path):
    missing = tmp_path / "missing-folder"
    with pytest.raises(ConfigurationError) as info:
        RepositoryStateStore(missing / "state.db", repo)
    assert not missing.exists()
    assert_no_leak(info.value, str(tmp_path))


@pytest.mark.parametrize("value", [0, -1, 7200])
def test_invalid_busy_timeout_values(repo, db_path, value):
    with pytest.raises(ConfigurationError):
        RepositoryStateStore(db_path, repo, busy_timeout=value)


@pytest.mark.parametrize("value", [True, "5"])
def test_invalid_busy_timeout_types(repo, db_path, value):
    with pytest.raises(TypeError):
        RepositoryStateStore(db_path, repo, busy_timeout=value)


def test_connection_pragmas(repo, db_path):
    with RepositoryStateStore(db_path, repo) as store:
        conn = store._connection()
        assert conn.execute("PRAGMA foreign_keys").fetchone() == (1,)
        assert conn.execute("PRAGMA journal_mode").fetchone() == ("delete",)
        assert conn.execute("PRAGMA busy_timeout").fetchone() == (5000,)
        assert conn.execute("PRAGMA trusted_schema").fetchone() == (0,)
        assert conn.execute("PRAGMA synchronous").fetchone() == (2,)
        assert conn.execute("PRAGMA application_id").fetchone() == (APPLICATION_ID,)
        assert conn.execute("PRAGMA user_version").fetchone() == (1,)
    assert not list(db_path.parent.glob("*-wal"))
    assert not list(db_path.parent.glob("*-journal"))


def test_custom_busy_timeout_is_applied(repo, db_path):
    with RepositoryStateStore(db_path, repo, busy_timeout=2.5) as store:
        conn = store._connection()
        assert conn.execute("PRAGMA busy_timeout").fetchone() == (2500,)


def test_foreign_keys_are_enforced(repo, db_path):
    with RepositoryStateStore(db_path, repo) as store:
        conn = store._connection()
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO snapshot_files VALUES (?, ?, ?, ?, ?)",
                ("s1:unknown", "a.py", "0" * 64, 1, 1),
            )


def test_repository_identity_is_deterministic_and_hides_the_path(repo, tmp_path):
    other = tmp_path / "other-repo"
    other.mkdir()
    first = compute_repository_identity(repo)
    assert first == compute_repository_identity(repo)
    assert first != compute_repository_identity(other)
    assert len(first) == len("v1:") + 64
    assert str(repo) not in first


def test_repository_identity_follows_symlinked_root(repo, tmp_path):
    link = tmp_path / "root-link"
    symlink_or_skip(link, repo)
    assert compute_repository_identity(link) == compute_repository_identity(repo)


@pytest.mark.skipif(
    sys.platform != "win32", reason="insensibilita' alle maiuscole solo su Windows"
)
def test_windows_identity_is_case_insensitive(repo):
    assert compute_repository_identity(Path(str(repo).upper())) == (
        compute_repository_identity(Path(str(repo).lower()))
    )


@pytest.mark.skipif(
    sys.platform != "win32", reason="flussi NTFS alternativi solo su Windows"
)
def test_windows_alternate_data_stream_name_is_rejected(repo, db_path):
    with pytest.raises(ConfigurationError):
        RepositoryStateStore(db_path.parent / "state.db:stream", repo)


@pytest.mark.skipif(
    sys.platform == "win32", reason="permessi POSIX non applicabili su Windows"
)
def test_database_file_is_created_with_restrictive_permissions(repo, db_path):
    initialized(db_path, repo)
    assert (db_path.stat().st_mode & 0o777) & 0o077 == 0


def test_identity_mismatch_raises_and_leaves_database_untouched(
    repo, db_path, tmp_path
):
    initialized(db_path, repo)
    other = tmp_path / "other-repo"
    other.mkdir()
    before = db_path.read_bytes()
    store = RepositoryStateStore(db_path, other)
    with pytest.raises(RepositoryIdentityMismatchError) as info:
        store.check_integrity()
    assert_no_leak(info.value, str(tmp_path), SECRET)
    store.close()
    assert db_path.read_bytes() == before


def test_corrupted_database_fails_closed_without_overwrite(repo, db_path):
    db_path.write_bytes(b"this is not a sqlite database" * 50)
    before = db_path.read_bytes()
    store = RepositoryStateStore(db_path, repo)
    with pytest.raises(CorruptedStateStoreError) as info:
        store.check_integrity()
    assert_no_leak(info.value, str(db_path.parent), "state.db", SECRET)
    store.close()
    assert db_path.read_bytes() == before


def test_truncated_database_is_reported_as_corrupted(repo, db_path):
    initialized(db_path, repo)
    data = db_path.read_bytes()
    db_path.write_bytes(data[: len(data) // 2])
    before = db_path.read_bytes()
    with pytest.raises(StateStoreError) as info:
        RepositoryStateStore(db_path, repo).check_integrity()
    assert not isinstance(info.value, UnsupportedSchemaError)
    assert db_path.read_bytes() == before


def test_unsupported_user_version(repo, db_path):
    initialized(db_path, repo)
    connection = sqlite3.connect(str(db_path))
    connection.execute("PRAGMA user_version = 99")
    connection.close()
    before = db_path.read_bytes()
    with pytest.raises(UnsupportedSchemaError):
        RepositoryStateStore(db_path, repo).check_integrity()
    assert db_path.read_bytes() == before


def test_foreign_sqlite_database_is_not_adopted(repo, db_path):
    connection = sqlite3.connect(str(db_path))
    connection.execute("CREATE TABLE other (x INTEGER)")
    connection.commit()
    connection.close()
    before = db_path.read_bytes()
    with pytest.raises(UnsupportedSchemaError):
        RepositoryStateStore(db_path, repo).check_integrity()
    assert db_path.read_bytes() == before


def test_missing_required_table_is_corruption(repo, db_path):
    initialized(db_path, repo)
    connection = sqlite3.connect(str(db_path))
    connection.execute("DROP TABLE baseline")
    connection.close()
    with pytest.raises(CorruptedStateStoreError):
        RepositoryStateStore(db_path, repo).check_integrity()


def test_missing_identity_is_corruption(repo, db_path):
    initialized(db_path, repo)
    connection = sqlite3.connect(str(db_path))
    connection.execute("DELETE FROM meta WHERE key = 'repository_identity'")
    connection.commit()
    connection.close()
    with pytest.raises(CorruptedStateStoreError):
        RepositoryStateStore(db_path, repo).check_integrity()


def test_lock_timeout_raises_busy_error(repo, db_path):
    initialized(db_path, repo)
    blocker = sqlite3.connect(str(db_path), isolation_level=None)
    blocker.execute("BEGIN EXCLUSIVE")
    try:
        store = RepositoryStateStore(db_path, repo, busy_timeout=0.2)
        with pytest.raises(StateStoreBusyError) as info:
            store.check_integrity()
        assert isinstance(info.value, StateStoreError)
        assert isinstance(info.value, ChangeDetectionError)
        assert_no_leak(info.value, str(db_path.parent), SECRET)
        store.close()
    finally:
        blocker.execute("ROLLBACK")
        blocker.close()


def test_quick_check_runs_on_open_and_on_request_only(repo, db_path, monkeypatch):
    calls: list[int] = []
    original = RepositoryStateStore._quick_check

    def spy(self, conn):
        calls.append(1)
        original(self, conn)

    monkeypatch.setattr(RepositoryStateStore, "_quick_check", spy)
    with RepositoryStateStore(db_path, repo) as store:
        assert calls == []
        store.check_integrity()
        assert len(calls) == 2
        store._connection()
        assert len(calls) == 2
        store.check_integrity()
        assert len(calls) == 3


def test_context_manager_and_close_behaviour(repo, db_path):
    with RepositoryStateStore(db_path, repo) as store:
        store.check_integrity()
        assert not store.closed
    assert store.closed
    store.close()
    with pytest.raises(StateStoreError):
        store.check_integrity()
    with pytest.raises(StateStoreError):
        store.__enter__()


def test_failed_open_leaves_no_connection_and_store_is_reusable_after_fix(
    repo, db_path
):
    db_path.write_bytes(b"garbage" * 100)
    store = RepositoryStateStore(db_path, repo)
    with pytest.raises(CorruptedStateStoreError):
        store.check_integrity()
    assert store._conn is None
    db_path.unlink()
    store.check_integrity()
    store.close()


def test_sqlite_errors_are_not_chained(repo, db_path, monkeypatch):
    def boom(*args, **kwargs):
        raise sqlite3.OperationalError(f"unable to open {db_path}")

    monkeypatch.setattr(state_store_module.sqlite3, "connect", boom)
    store = RepositoryStateStore(db_path, repo)
    with pytest.raises(StateStoreError) as info:
        store.check_integrity()
    assert info.value.__cause__ is None
    assert info.value.__context__ is None
    assert_no_leak(info.value, str(db_path.parent), "state.db")


def test_os_errors_are_not_chained(repo, db_path, monkeypatch):
    def boom(path, *args, **kwargs):
        raise PermissionError(13, "denied", str(path))

    monkeypatch.setattr(state_store_module.os, "open", boom)
    store = RepositoryStateStore(db_path, repo)
    with pytest.raises(StateStoreError) as info:
        store.check_integrity()
    assert "PermissionError" in str(info.value)
    assert info.value.__cause__ is None
    assert info.value.__context__ is None
    assert_no_leak(info.value, str(db_path.parent), "state.db")


def test_database_is_not_inside_the_repository_listing(repo, db_path):
    before = sorted(item.name for item in repo.iterdir())
    initialized(db_path, repo)
    assert sorted(item.name for item in repo.iterdir()) == before


def hardlink_or_skip(link: Path, target: Path) -> None:
    try:
        os.link(target, link)
    except (OSError, NotImplementedError):
        pytest.skip("hard link non supportati su questa piattaforma/permessi")


def test_hardlink_to_repository_file_is_rejected_and_target_untouched(repo, db_path):
    target = repo / "empty.txt"
    target.write_bytes(b"")
    hardlink_or_skip(db_path, target)
    with pytest.raises(ConfigurationError) as info:
        RepositoryStateStore(db_path, repo)
    assert_no_leak(info.value, str(repo.parent), SECRET)
    assert target.read_bytes() == b""
    assert target.exists()


def test_hardlink_created_after_construction_is_rejected_before_writing(repo, db_path):
    store = RepositoryStateStore(db_path, repo)
    target = repo / "data.bin"
    target.write_bytes(b"payload")
    hardlink_or_skip(db_path, target)
    with pytest.raises(ConfigurationError):
        store.check_integrity()
    assert target.read_bytes() == b"payload"
    assert store._conn is None
    store.close()


def test_normal_database_file_keeps_working_across_reopen(repo, db_path):
    initialized(db_path, repo)
    assert os.lstat(db_path).st_nlink == 1
    initialized(db_path, repo)


def test_symlinked_journal_is_rejected(repo, db_path, tmp_path):
    initialized(db_path, repo)
    victim = tmp_path / "victim.txt"
    victim.write_bytes(b"keep")
    symlink_or_skip(db_path.with_name(db_path.name + "-journal"), victim)
    with pytest.raises(ConfigurationError):
        RepositoryStateStore(db_path, repo).check_integrity()
    assert victim.read_bytes() == b"keep"


def alter_schema(db_path: Path, *statements: str) -> None:
    connection = sqlite3.connect(str(db_path), isolation_level=None)
    try:
        for statement in statements:
            connection.execute(statement)
    finally:
        connection.close()


BASELINE_DDL = (
    "CREATE TABLE baseline (id INTEGER PRIMARY KEY CHECK (id = 1), "
    "snapshot_id TEXT NOT NULL REFERENCES snapshots(snapshot_id), "
    "updated_at TEXT NOT NULL)"
)


@pytest.mark.parametrize(
    "statements",
    [
        pytest.param(
            ("ALTER TABLE baseline DROP COLUMN updated_at",), id="missing-column"
        ),
        pytest.param(
            ("ALTER TABLE snapshots ADD COLUMN extra TEXT",), id="extra-column"
        ),
        pytest.param(
            (
                "DROP TABLE baseline",
                BASELINE_DDL.replace("updated_at TEXT", "updated_at INTEGER"),
            ),
            id="wrong-type",
        ),
        pytest.param(
            ("DROP TABLE baseline", BASELINE_DDL.replace(" CHECK (id = 1)", "")),
            id="missing-check-constraint",
        ),
        pytest.param(
            (
                "DROP TABLE baseline",
                BASELINE_DDL.replace(" REFERENCES snapshots(snapshot_id)", ""),
            ),
            id="missing-foreign-key",
        ),
        pytest.param(("CREATE TABLE unexpected (x INTEGER)",), id="extra-table"),
        pytest.param(
            (
                "CREATE TRIGGER unexpected_trigger AFTER INSERT ON meta BEGIN SELECT 1; END",
            ),
            id="extra-trigger",
        ),
        pytest.param(("CREATE VIEW unexpected_view AS SELECT 1",), id="extra-view"),
        pytest.param(
            ("CREATE INDEX unexpected_index ON snapshots(collected_at)",),
            id="extra-index",
        ),
    ],
)
def test_schema_drift_is_rejected_without_repair(repo, db_path, statements):
    initialized(db_path, repo)
    alter_schema(db_path, *statements)
    before = db_path.read_bytes()
    with pytest.raises(CorruptedStateStoreError) as info:
        RepositoryStateStore(db_path, repo).check_integrity()
    assert_no_leak(info.value, str(db_path.parent), SECRET)
    assert db_path.read_bytes() == before


def test_close_keeps_reference_when_it_fails_and_can_be_retried(repo, db_path):
    store = RepositoryStateStore(db_path, repo)
    store.check_integrity()
    connection = store._conn
    errors: list[BaseException] = []

    def worker() -> None:
        try:
            store.close()
        except StateStoreError as exc:
            errors.append(exc)

    thread = threading.Thread(target=worker)
    thread.start()
    thread.join()
    assert len(errors) == 1
    assert errors[0].__cause__ is None
    assert store.closed
    assert store._conn is connection
    with pytest.raises(StateStoreError):
        store.check_integrity()
    store.close()
    assert store._conn is None
    db_path.unlink()


def test_repeated_close_is_idempotent(repo, db_path):
    store = RepositoryStateStore(db_path, repo)
    store.check_integrity()
    store.close()
    store.close()
    assert store._conn is None


def test_context_manager_releases_connection_on_exception(repo, db_path):
    with pytest.raises(RuntimeError), RepositoryStateStore(db_path, repo) as store:
        store.check_integrity()
        raise RuntimeError("boom")
    assert store.closed
    assert store._conn is None
    db_path.unlink()


def test_close_after_failed_open_is_safe(repo, db_path):
    db_path.write_bytes(b"garbage" * 100)
    store = RepositoryStateStore(db_path, repo)
    with pytest.raises(CorruptedStateStoreError):
        store.check_integrity()
    store.close()
    assert store.closed


def test_no_file_contents_are_stored(repo, db_path):
    (repo / "a.py").write_text("PASSWORD = 'super-secret-token'\n", encoding="utf-8")
    initialized(db_path, repo)
    data = db_path.read_bytes()
    assert b"super-secret-token" not in data
    assert str(repo).encode() not in data
    assert os.fspath(repo.parent).encode() not in data


POLICY_FP = "p1:" + "a" * 64
OTHER_POLICY_FP = "p1:" + "b" * 64
T0 = datetime(2026, 1, 2, 3, 4, 5, 678901, tzinfo=UTC)


def fingerprint(path: str, seed: str = "1", size: int = 3, mtime: int = 10):
    return FileFingerprint(path, hashlib.sha256(seed.encode()).hexdigest(), size, mtime)


def make_snapshot(*files: FileFingerprint, policy: str = POLICY_FP, when=T0):
    return RepositorySnapshot.build(
        files=files, policy_fingerprint=policy, collected_at=when
    )


def raw_execute(db_path: Path, *statements: str) -> None:
    connection = sqlite3.connect(str(db_path), isolation_level=None)
    try:
        for statement in statements:
            connection.execute(statement)
    finally:
        connection.close()


def table_dump(db_path: Path) -> dict[str, list[tuple]]:
    return {
        name: query(db_path, f"SELECT * FROM {name} ORDER BY 1, 2")
        for name in ("snapshots", "snapshot_files", "baseline")
    }


def test_empty_database_has_no_baseline(repo, db_path):
    with RepositoryStateStore(db_path, repo) as store:
        assert store.load_baseline() is None
        assert store.load_baseline(policy_fingerprint=POLICY_FP) is None


def test_save_and_load_empty_snapshot(repo, db_path):
    snapshot = make_snapshot()
    with RepositoryStateStore(db_path, repo) as store:
        store.commit_baseline(snapshot, expected_baseline_id=None)
        assert store.load_baseline() == snapshot


def test_exact_round_trip_with_unicode_paths_and_ordering(repo, db_path):
    snapshot = make_snapshot(
        fingerprint("z/last.py", "z"),
        fingerprint("caf\u00e9/\u6587\u4ef6.py", "u", size=0, mtime=0),
        fingerprint("a.py", "a", size=2**40, mtime=2**62),
        fingerprint("B.py", "b"),
    )
    with RepositoryStateStore(db_path, repo) as store:
        store.commit_baseline(snapshot, expected_baseline_id=None)
    with RepositoryStateStore(db_path, repo) as store:
        loaded = store.load_baseline(policy_fingerprint=POLICY_FP)
    assert loaded == snapshot
    assert [item.relative_path for item in loaded.files] == sorted(
        item.relative_path for item in snapshot.files
    )
    assert loaded.collected_at == T0
    assert loaded.verification is VerificationMode.VERIFY_ALL
    assert loaded.schema_version == snapshot.schema_version


def test_baseline_advances_after_successful_commit(repo, db_path):
    first = make_snapshot(fingerprint("a.py"))
    second = make_snapshot(fingerprint("a.py", "2"), fingerprint("b.py"))
    with RepositoryStateStore(db_path, repo) as store:
        store.commit_baseline(first, expected_baseline_id=None)
        store.commit_baseline(second, expected_baseline_id=first.snapshot_id)
        assert store.load_baseline() == second
    assert len(query(db_path, "SELECT 1 FROM snapshots")) == 2
    assert len(query(db_path, "SELECT 1 FROM baseline")) == 1


def test_recommitting_same_snapshot_is_idempotent(repo, db_path):
    snapshot = make_snapshot(fingerprint("a.py"))
    with RepositoryStateStore(db_path, repo) as store:
        store.commit_baseline(snapshot, expected_baseline_id=None)
        store.commit_baseline(snapshot, expected_baseline_id=snapshot.snapshot_id)
        assert store.load_baseline() == snapshot
    assert len(query(db_path, "SELECT 1 FROM snapshots")) == 1
    assert len(query(db_path, "SELECT 1 FROM snapshot_files")) == 1


def test_baseline_conflict_leaves_database_unchanged(repo, db_path):
    first = make_snapshot(fingerprint("a.py"))
    second = make_snapshot(fingerprint("b.py"))
    with RepositoryStateStore(db_path, repo) as store:
        store.commit_baseline(first, expected_baseline_id=None)
        before = table_dump(db_path)
        with pytest.raises(BaselineConflictError):
            store.commit_baseline(second, expected_baseline_id=None)
        with pytest.raises(BaselineConflictError):
            store.commit_baseline(second, expected_baseline_id="s1:" + "0" * 64)
        assert table_dump(db_path) == before
        assert store.load_baseline() == first


def test_commit_with_expected_id_but_no_baseline_conflicts(repo, db_path):
    snapshot = make_snapshot(fingerprint("a.py"))
    with RepositoryStateStore(db_path, repo) as store:
        with pytest.raises(BaselineConflictError):
            store.commit_baseline(snapshot, expected_baseline_id=snapshot.snapshot_id)
        assert store.load_baseline() is None
    assert table_dump(db_path)["snapshots"] == []


def test_two_stores_second_writer_with_stale_id_conflicts(repo, db_path):
    base = make_snapshot(fingerprint("a.py"))
    left = make_snapshot(fingerprint("a.py", "L"))
    right = make_snapshot(fingerprint("a.py", "R"))
    with (
        RepositoryStateStore(db_path, repo) as one,
        RepositoryStateStore(db_path, repo) as two,
    ):
        one.commit_baseline(base, expected_baseline_id=None)
        one.commit_baseline(left, expected_baseline_id=base.snapshot_id)
        with pytest.raises(BaselineConflictError):
            two.commit_baseline(right, expected_baseline_id=base.snapshot_id)
        assert two.load_baseline() == left


def test_policy_fingerprint_mismatch_on_commit_and_load(repo, db_path):
    first = make_snapshot(fingerprint("a.py"))
    other = make_snapshot(fingerprint("a.py"), policy=OTHER_POLICY_FP)
    with RepositoryStateStore(db_path, repo) as store:
        store.commit_baseline(first, expected_baseline_id=None)
        before = table_dump(db_path)
        with pytest.raises(PolicyFingerprintMismatchError) as info:
            store.commit_baseline(other, expected_baseline_id=first.snapshot_id)
        assert OTHER_POLICY_FP not in str(info.value)
        assert table_dump(db_path) == before
        with pytest.raises(PolicyFingerprintMismatchError):
            store.load_baseline(policy_fingerprint=OTHER_POLICY_FP)
        assert store.load_baseline(policy_fingerprint=POLICY_FP) == first


def test_invalid_arguments_are_rejected_before_touching_the_database(repo, db_path):
    snapshot = make_snapshot()
    store = RepositoryStateStore(db_path, repo)
    with pytest.raises(TypeError):
        store.commit_baseline("snapshot", expected_baseline_id=None)
    with pytest.raises(TypeError):
        store.commit_baseline(snapshot, expected_baseline_id=1)
    with pytest.raises(TypeError):
        store.load_baseline(policy_fingerprint=1)
    assert not db_path.exists()
    store.close()


def test_forged_snapshot_is_rejected(repo, db_path):
    snapshot = make_snapshot(fingerprint("a.py"))
    object.__setattr__(snapshot, "policy_fingerprint", OTHER_POLICY_FP)
    with RepositoryStateStore(db_path, repo) as store:
        with pytest.raises(ValueError):
            store.commit_baseline(snapshot, expected_baseline_id=None)
        assert store.load_baseline() is None


def test_stored_values_contain_no_paths_or_contents(repo, db_path):
    snapshot = make_snapshot(fingerprint("src/a.py"))
    with RepositoryStateStore(db_path, repo) as store:
        store.commit_baseline(snapshot, expected_baseline_id=None)
    data = db_path.read_bytes()
    assert os.fspath(repo).encode() not in data
    assert os.fspath(repo.parent).encode() not in data


@pytest.mark.parametrize(
    "target", ["_insert_snapshot", "_insert_files", "_set_baseline"]
)
def test_failure_at_each_step_rolls_back_everything(repo, db_path, monkeypatch, target):
    first = make_snapshot(fingerprint("a.py"))
    second = make_snapshot(fingerprint("a.py", "2"), fingerprint("b.py"))
    store = RepositoryStateStore(db_path, repo)
    store.commit_baseline(first, expected_baseline_id=None)
    before = table_dump(db_path)

    def boom(*args, **kwargs):
        raise RuntimeError("injected")

    monkeypatch.setattr(RepositoryStateStore, target, staticmethod(boom))
    with pytest.raises(RuntimeError, match="injected"):
        store.commit_baseline(second, expected_baseline_id=first.snapshot_id)
    monkeypatch.undo()
    assert table_dump(db_path) == before
    assert store.load_baseline() == first
    store.commit_baseline(second, expected_baseline_id=first.snapshot_id)
    assert store.load_baseline() == second
    store.close()


def test_failure_after_partial_file_insertion_leaves_no_rows(repo, db_path):
    store = RepositoryStateStore(db_path, repo)
    first = make_snapshot(fingerprint("a.py"))
    store.commit_baseline(first, expected_baseline_id=None)
    before = table_dump(db_path)
    # Il secondo file supera i 64 bit di SQLite: l'inserimento fallisce a meta'.
    broken = make_snapshot(fingerprint("b.py"), fingerprint("c.py", size=2**70))
    with pytest.raises(StateStoreError) as info:
        store.commit_baseline(broken, expected_baseline_id=first.snapshot_id)
    assert "OverflowError" in str(info.value)
    assert info.value.__cause__ is None
    assert table_dump(db_path) == before
    assert store.load_baseline() == first
    store.close()


def test_sqlite_failure_during_write_is_translated_and_rolled_back(
    repo, db_path, monkeypatch
):
    store = RepositoryStateStore(db_path, repo)
    first = make_snapshot(fingerprint("a.py"))
    store.commit_baseline(first, expected_baseline_id=None)
    before = table_dump(db_path)

    def boom(*args, **kwargs):
        raise sqlite3.OperationalError(f"disk I/O error {db_path}")

    monkeypatch.setattr(RepositoryStateStore, "_insert_files", staticmethod(boom))
    with pytest.raises(StateStoreError) as info:
        store.commit_baseline(
            make_snapshot(fingerprint("b.py")), expected_baseline_id=first.snapshot_id
        )
    monkeypatch.undo()
    assert info.value.__cause__ is None
    assert_no_leak(info.value, str(db_path.parent), "state.db")
    assert table_dump(db_path) == before
    assert not store._connection().in_transaction
    store.close()


def test_write_lock_timeout_raises_busy_and_changes_nothing(repo, db_path):
    initialized(db_path, repo)
    blocker = sqlite3.connect(str(db_path), isolation_level=None)
    blocker.execute("BEGIN EXCLUSIVE")
    try:
        store = RepositoryStateStore(db_path, repo, busy_timeout=0.2)
        with pytest.raises(StateStoreBusyError):
            store.commit_baseline(make_snapshot(), expected_baseline_id=None)
        store.close()
    finally:
        blocker.execute("ROLLBACK")
        blocker.close()
    assert table_dump(db_path)["snapshots"] == []


def committed(repo, db_path) -> RepositorySnapshot:
    snapshot = make_snapshot(fingerprint("a.py"), fingerprint("b.py", "2"))
    with RepositoryStateStore(db_path, repo) as store:
        store.commit_baseline(snapshot, expected_baseline_id=None)
    return snapshot


@pytest.mark.parametrize(
    "statement",
    [
        pytest.param("UPDATE snapshots SET file_count = 5", id="wrong-file-count"),
        pytest.param(
            "DELETE FROM snapshot_files WHERE relative_path = 'b.py'",
            id="missing-fingerprint-row",
        ),
        pytest.param(
            "UPDATE snapshot_files SET content_hash = 'XYZ' WHERE relative_path = 'a.py'",
            id="invalid-content-hash",
        ),
        pytest.param(
            "UPDATE snapshot_files SET mtime_ns = mtime_ns + 1 WHERE relative_path = 'a.py'",
            id="altered-fingerprint-value",
        ),
        pytest.param(
            "UPDATE snapshot_files SET size_bytes = 'abc' WHERE relative_path = 'a.py'",
            id="non-integer-size",
        ),
        pytest.param("UPDATE snapshots SET collected_at = 'not a date'", id="bad-date"),
        pytest.param(
            "UPDATE snapshots SET collected_at = '2026-01-01T00:00:00'", id="naive-date"
        ),
        pytest.param("UPDATE snapshots SET verification = 'bogus'", id="bad-mode"),
        pytest.param("UPDATE snapshots SET schema_version = 99", id="bad-version"),
        pytest.param(
            "UPDATE snapshots SET policy_fingerprint = 'p1:' || hex(randomblob(32))",
            id="tampered-policy",
        ),
        pytest.param("UPDATE snapshots SET file_count = 'two'", id="text-file-count"),
        pytest.param("DELETE FROM snapshots", id="missing-snapshot-row"),
    ],
)
def test_corrupted_persisted_snapshot_is_rejected_not_repaired(
    repo, db_path, statement
):
    committed(repo, db_path)
    raw_execute(db_path, statement)
    before = db_path.read_bytes()
    with RepositoryStateStore(db_path, repo) as store:
        with pytest.raises(CorruptedStateStoreError) as info:
            store.load_baseline()
        assert_no_leak(info.value, str(db_path.parent), SECRET)
    assert db_path.read_bytes() == before


def test_invalid_snapshot_id_is_rejected(repo, db_path):
    snapshot = committed(repo, db_path)
    forged = "s1:" + "0" * 64
    raw_execute(
        db_path,
        f"UPDATE snapshots SET snapshot_id = '{forged}'",
        f"UPDATE snapshot_files SET snapshot_id = '{forged}'",
        f"UPDATE baseline SET snapshot_id = '{forged}'",
    )
    assert forged != snapshot.snapshot_id
    with (
        RepositoryStateStore(db_path, repo) as store,
        pytest.raises(CorruptedStateStoreError),
    ):
        store.load_baseline()


def test_existing_snapshot_with_different_content_is_never_overwritten(repo, db_path):
    snapshot = committed(repo, db_path)
    raw_execute(
        db_path, "UPDATE snapshot_files SET mtime_ns = 999 WHERE relative_path = 'a.py'"
    )
    before = table_dump(db_path)
    with (
        RepositoryStateStore(db_path, repo) as store,
        pytest.raises(CorruptedStateStoreError),
    ):
        store.commit_baseline(snapshot, expected_baseline_id=snapshot.snapshot_id)
    assert table_dump(db_path) == before


def test_load_with_repository_identity_mismatch_is_rejected(repo, db_path, tmp_path):
    committed(repo, db_path)
    other = tmp_path / "other-repo"
    other.mkdir()
    before = db_path.read_bytes()
    with RepositoryStateStore(db_path, other) as store:
        with pytest.raises(RepositoryIdentityMismatchError):
            store.load_baseline()
        with pytest.raises(RepositoryIdentityMismatchError):
            store.commit_baseline(make_snapshot(), expected_baseline_id=None)
    assert db_path.read_bytes() == before


def test_identity_tampered_after_open_is_detected_inside_transaction(repo, db_path):
    snapshot = committed(repo, db_path)
    with RepositoryStateStore(db_path, repo) as store:
        store.check_integrity()
        raw_execute(
            db_path,
            "UPDATE meta SET value = 'v1:other' WHERE key = 'repository_identity'",
        )
        with pytest.raises(RepositoryIdentityMismatchError):
            store.load_baseline()
        with pytest.raises(RepositoryIdentityMismatchError):
            store.commit_baseline(snapshot, expected_baseline_id=snapshot.snapshot_id)


def test_schema_drift_after_open_blocks_operations(repo, db_path):
    snapshot = committed(repo, db_path)
    with RepositoryStateStore(db_path, repo) as store:
        store.check_integrity()
        raw_execute(db_path, "CREATE TABLE unexpected (x INTEGER)")
        with pytest.raises(CorruptedStateStoreError):
            store.load_baseline()
        with pytest.raises(CorruptedStateStoreError):
            store.commit_baseline(snapshot, expected_baseline_id=snapshot.snapshot_id)


def test_unsupported_schema_is_rejected_by_operations(repo, db_path):
    initialized(db_path, repo)
    raw_execute(db_path, "PRAGMA user_version = 2")
    with RepositoryStateStore(db_path, repo) as store:
        with pytest.raises(UnsupportedSchemaError):
            store.load_baseline()
        with pytest.raises(UnsupportedSchemaError):
            store.commit_baseline(make_snapshot(), expected_baseline_id=None)


def test_operations_after_close_fail(repo, db_path):
    store = RepositoryStateStore(db_path, repo)
    store.close()
    with pytest.raises(StateStoreError):
        store.load_baseline()
    with pytest.raises(StateStoreError):
        store.commit_baseline(make_snapshot(), expected_baseline_id=None)
    with pytest.raises(StateStoreError):
        store.replace_baseline(make_snapshot(), expected_baseline_id=None)
    with pytest.raises(StateStoreError):
        store.list_snapshots()


# ---------------------------------------------------------------- fase 4D


def chain(store: RepositoryStateStore, count: int) -> list[RepositorySnapshot]:
    """Commit di ``count`` snapshot consecutivi, ciascuno atteso sul precedente."""
    snapshots: list[RepositorySnapshot] = []
    previous = None
    for index in range(count):
        snapshot = make_snapshot(fingerprint("a.py", f"seed-{index}"))
        store.commit_baseline(snapshot, expected_baseline_id=previous)
        snapshots.append(snapshot)
        previous = snapshot.snapshot_id
    return snapshots


def stored_ids(db_path: Path) -> list[str]:
    return [
        row[0]
        for row in query(db_path, "SELECT snapshot_id FROM snapshots ORDER BY sequence")
    ]


@pytest.mark.parametrize(
    ("count", "retained"), [(1, 1), (4, 4), (5, 5), (6, 6), (7, 6), (12, 6)]
)
def test_retention_keeps_active_plus_five_latest_history(
    repo, db_path, count, retained
):
    with RepositoryStateStore(db_path, repo) as store:
        snapshots = chain(store, count)
    ids = [item.snapshot_id for item in snapshots]
    assert stored_ids(db_path) == ids[-retained:]
    file_owners = {
        row[0] for row in query(db_path, "SELECT snapshot_id FROM snapshot_files")
    }
    assert file_owners == set(ids[-retained:])
    assert query(db_path, "SELECT snapshot_id FROM baseline") == [(ids[-1],)]
    assert query(db_path, "PRAGMA foreign_key_check") == []


def test_retention_never_deletes_the_active_baseline_even_if_oldest(repo, db_path):
    base = make_snapshot(fingerprint("a.py", "base"))
    with RepositoryStateStore(db_path, repo) as store:
        store.commit_baseline(base, expected_baseline_id=None)
    now = T0.isoformat()
    forged = [f"s1:{index:064x}" for index in range(1, 8)]
    statements = []
    for forged_id in forged:
        statements.append(
            "INSERT INTO snapshots (snapshot_id, policy_fingerprint, verification, "
            f"collected_at, schema_version, file_count) VALUES ('{forged_id}', "
            f"'{POLICY_FP}', 'verify_all', '{now}', 1, 1)"
        )
        statements.append(
            "INSERT INTO snapshot_files (snapshot_id, relative_path, content_hash, "
            f"size_bytes, mtime_ns) VALUES ('{forged_id}', 'x.py', '{'0' * 64}', 1, 1)"
        )
    raw_execute(db_path, *statements)
    with RepositoryStateStore(db_path, repo) as store:
        store.commit_baseline(base, expected_baseline_id=base.snapshot_id)
        assert store.load_baseline() == base
    # I due storici piu' vecchi (per sequence) sono rimossi, i 5 piu' recenti restano.
    assert stored_ids(db_path) == [base.snapshot_id, *forged[2:]]
    owners = {
        row[0] for row in query(db_path, "SELECT snapshot_id FROM snapshot_files")
    }
    assert owners == {base.snapshot_id, *forged[2:]}
    assert query(db_path, "PRAGMA foreign_key_check") == []


def test_retention_failure_rolls_back_the_whole_transaction(repo, db_path, monkeypatch):
    store = RepositoryStateStore(db_path, repo)
    snapshots = chain(store, 7)
    before = table_dump(db_path)

    def boom(*args, **kwargs):
        raise RuntimeError("retention injected")

    monkeypatch.setattr(RepositoryStateStore, "_apply_retention", staticmethod(boom))
    nxt = make_snapshot(fingerprint("a.py", "next"))
    with pytest.raises(RuntimeError, match="retention injected"):
        store.commit_baseline(nxt, expected_baseline_id=snapshots[-1].snapshot_id)
    monkeypatch.undo()
    assert table_dump(db_path) == before
    assert store.load_baseline() == snapshots[-1]
    store.close()


def test_partial_retention_failure_is_rolled_back(repo, db_path, monkeypatch):
    store = RepositoryStateStore(db_path, repo)
    snapshots = chain(store, 7)
    before = table_dump(db_path)
    original = RepositoryStateStore._apply_retention

    def partial(conn, active_id):
        original(conn, active_id)
        raise sqlite3.OperationalError("disk I/O error")

    monkeypatch.setattr(RepositoryStateStore, "_apply_retention", staticmethod(partial))
    with pytest.raises(StateStoreError):
        store.commit_baseline(
            make_snapshot(fingerprint("a.py", "next")),
            expected_baseline_id=snapshots[-1].snapshot_id,
        )
    monkeypatch.undo()
    assert table_dump(db_path) == before
    store.close()


def test_read_only_operations_never_apply_retention(repo, db_path, monkeypatch):
    with RepositoryStateStore(db_path, repo) as store:
        chain(store, 3)
        before = table_dump(db_path)

        def boom(*args, **kwargs):
            raise AssertionError("retention must not run on reads")

        monkeypatch.setattr(
            RepositoryStateStore, "_apply_retention", staticmethod(boom)
        )
        store.load_baseline()
        store.list_snapshots()
        store.check_integrity()
        assert table_dump(db_path) == before


def test_replace_baseline_first_baseline_and_same_policy(repo, db_path):
    first = make_snapshot(fingerprint("a.py"))
    second = make_snapshot(fingerprint("a.py", "2"))
    with RepositoryStateStore(db_path, repo) as store:
        store.replace_baseline(first, expected_baseline_id=None)
        assert store.load_baseline() == first
        store.replace_baseline(second, expected_baseline_id=first.snapshot_id)
        assert store.load_baseline() == second


def test_replace_baseline_allows_policy_change_commit_does_not(repo, db_path):
    first = make_snapshot(fingerprint("a.py"))
    other = make_snapshot(fingerprint("a.py"), policy=OTHER_POLICY_FP)
    with RepositoryStateStore(db_path, repo) as store:
        store.commit_baseline(first, expected_baseline_id=None)
        with pytest.raises(PolicyFingerprintMismatchError):
            store.commit_baseline(other, expected_baseline_id=first.snapshot_id)
        assert store.load_baseline() == first
        store.replace_baseline(other, expected_baseline_id=first.snapshot_id)
        assert store.load_baseline(policy_fingerprint=OTHER_POLICY_FP) == other
        with pytest.raises(PolicyFingerprintMismatchError):
            store.load_baseline(policy_fingerprint=POLICY_FP)


def test_replace_baseline_still_requires_compare_and_swap(repo, db_path):
    first = make_snapshot(fingerprint("a.py"))
    other = make_snapshot(fingerprint("b.py"), policy=OTHER_POLICY_FP)
    with RepositoryStateStore(db_path, repo) as store:
        store.commit_baseline(first, expected_baseline_id=None)
        before = table_dump(db_path)
        for stale in (None, "s1:" + "0" * 64):
            with pytest.raises(BaselineConflictError):
                store.replace_baseline(other, expected_baseline_id=stale)
        assert table_dump(db_path) == before


def test_replace_baseline_never_bypasses_repository_identity(repo, db_path, tmp_path):
    committed(repo, db_path)
    other_repo = tmp_path / "other-repo"
    other_repo.mkdir()
    before = db_path.read_bytes()
    with (
        RepositoryStateStore(db_path, other_repo) as store,
        pytest.raises(RepositoryIdentityMismatchError),
    ):
        store.replace_baseline(make_snapshot(), expected_baseline_id=None)
    assert db_path.read_bytes() == before


def test_replace_baseline_rejects_invalid_arguments_and_forged_snapshots(repo, db_path):
    snapshot = make_snapshot(fingerprint("a.py"))
    object.__setattr__(snapshot, "policy_fingerprint", OTHER_POLICY_FP)
    store = RepositoryStateStore(db_path, repo)
    with pytest.raises(TypeError):
        store.replace_baseline("snapshot", expected_baseline_id=None)
    with pytest.raises(TypeError):
        store.replace_baseline(make_snapshot(), expected_baseline_id=3)
    with pytest.raises(ValueError):
        store.replace_baseline(snapshot, expected_baseline_id=None)
    assert not db_path.exists()
    store.close()


@pytest.mark.parametrize(
    "target", ["_insert_snapshot", "_insert_files", "_set_baseline", "_apply_retention"]
)
def test_replace_baseline_failure_rolls_back(repo, db_path, monkeypatch, target):
    first = make_snapshot(fingerprint("a.py"))
    other = make_snapshot(fingerprint("b.py"), policy=OTHER_POLICY_FP)
    store = RepositoryStateStore(db_path, repo)
    store.commit_baseline(first, expected_baseline_id=None)
    before = table_dump(db_path)

    def boom(*args, **kwargs):
        raise RuntimeError("injected")

    monkeypatch.setattr(RepositoryStateStore, target, staticmethod(boom))
    with pytest.raises(RuntimeError, match="injected"):
        store.replace_baseline(other, expected_baseline_id=first.snapshot_id)
    monkeypatch.undo()
    assert table_dump(db_path) == before
    assert store.load_baseline() == first
    store.replace_baseline(other, expected_baseline_id=first.snapshot_id)
    assert store.load_baseline() == other
    store.close()


def test_replace_baseline_does_not_repair_corrupted_data(repo, db_path):
    snapshot = committed(repo, db_path)
    raw_execute(
        db_path, "UPDATE snapshot_files SET mtime_ns = 999 WHERE relative_path = 'a.py'"
    )
    before = table_dump(db_path)
    with (
        RepositoryStateStore(db_path, repo) as store,
        pytest.raises(CorruptedStateStoreError),
    ):
        store.replace_baseline(snapshot, expected_baseline_id=snapshot.snapshot_id)
    assert table_dump(db_path) == before


def test_list_snapshots_empty_database(repo, db_path):
    with RepositoryStateStore(db_path, repo) as store:
        assert store.list_snapshots() == ()


def test_list_snapshots_single_and_multiple_with_active_flag(repo, db_path):
    with RepositoryStateStore(db_path, repo) as store:
        first = make_snapshot(fingerprint("a.py"), fingerprint("b.py", "2"))
        store.commit_baseline(first, expected_baseline_id=None)
        records = store.list_snapshots()
        assert records == (
            SnapshotRecord(
                sequence=records[0].sequence,
                snapshot_id=first.snapshot_id,
                policy_fingerprint=POLICY_FP,
                collected_at=T0,
                file_count=2,
                is_baseline=True,
            ),
        )
        second = make_snapshot(fingerprint("a.py", "3"), when=T0.replace(year=2020))
        store.commit_baseline(second, expected_baseline_id=first.snapshot_id)
        records = store.list_snapshots()
        assert [r.snapshot_id for r in records] == [
            first.snapshot_id,
            second.snapshot_id,
        ]
        assert [r.is_baseline for r in records] == [False, True]
        # L'ordine segue la sequence, non collected_at (il secondo e' piu' vecchio).
        assert records[0].sequence < records[1].sequence
        assert records[1].collected_at < records[0].collected_at


def test_list_snapshots_exposes_only_approved_fields_and_no_paths(repo, db_path):
    with RepositoryStateStore(db_path, repo) as store:
        chain(store, 2)
        records = store.list_snapshots()
    assert {slot for slot in SnapshotRecord.__slots__} == {
        "sequence",
        "snapshot_id",
        "policy_fingerprint",
        "collected_at",
        "file_count",
        "is_baseline",
    }
    rendered = repr(records)
    assert "a.py" not in rendered
    assert os.fspath(repo) not in rendered
    assert SECRET not in rendered


def test_list_snapshots_rejects_corrupted_rows(repo, db_path):
    committed(repo, db_path)
    raw_execute(db_path, "UPDATE snapshots SET collected_at = 'garbage'")
    with (
        RepositoryStateStore(db_path, repo) as store,
        pytest.raises(CorruptedStateStoreError),
    ):
        store.list_snapshots()


CHILD_SCRIPT = """
import sys, time
from datetime import datetime, UTC
from pathlib import Path
import hashlib
from monthasdevmind.knowledge.changes import BaselineConflictError, FileFingerprint
from monthasdevmind.knowledge.snapshot import RepositorySnapshot
from monthasdevmind.knowledge.state_store import RepositoryStateStore

db, repo, expected, seed, ready, go = sys.argv[1:7]
digest = hashlib.sha256(seed.encode()).hexdigest()
snapshot = RepositorySnapshot.build(
    files=[FileFingerprint("a.py", digest, 1, 1)],
    policy_fingerprint="p1:" + "a" * 64,
    collected_at=datetime(2026, 1, 1, tzinfo=UTC),
)
with RepositoryStateStore(Path(db), Path(repo), busy_timeout=30) as store:
    store.check_integrity()
    Path(ready).write_text("ready")
    deadline = time.monotonic() + 60
    while not Path(go).exists():
        if time.monotonic() > deadline:
            print("TIMEOUT")
            sys.exit(3)
        time.sleep(0.01)
    try:
        store.commit_baseline(snapshot, expected_baseline_id=expected or None)
        print("WON")
    except BaselineConflictError:
        print("CONFLICT")
"""


def test_two_threads_with_separate_stores_have_exactly_one_winner(repo, db_path):
    base = make_snapshot(fingerprint("a.py", "base"))
    with RepositoryStateStore(db_path, repo) as store:
        store.commit_baseline(base, expected_baseline_id=None)
    barrier = threading.Barrier(2, timeout=30)
    outcomes: list[str] = []
    lock = threading.Lock()

    def writer(seed: str) -> None:
        candidate = make_snapshot(fingerprint("a.py", seed))
        with RepositoryStateStore(db_path, repo, busy_timeout=30) as local:
            local.check_integrity()
            barrier.wait()
            try:
                local.commit_baseline(candidate, expected_baseline_id=base.snapshot_id)
                result = "won"
            except BaselineConflictError:
                result = "conflict"
        with lock:
            outcomes.append(result)

    threads = [threading.Thread(target=writer, args=(name,)) for name in ("L", "R")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
        assert not thread.is_alive()
    assert sorted(outcomes) == ["conflict", "won"]
    with RepositoryStateStore(db_path, repo) as store:
        records = store.list_snapshots()
        assert sum(record.is_baseline for record in records) == 1
        # Base + vincitore: lo snapshot perdente non viene persistito.
        assert len(records) == 2
    assert query(db_path, "PRAGMA foreign_key_check") == []


def test_two_processes_have_exactly_one_baseline_winner(repo, db_path, tmp_path):
    base = make_snapshot(fingerprint("a.py", "base"))
    with RepositoryStateStore(db_path, repo) as store:
        store.commit_baseline(base, expected_baseline_id=None)
    go = tmp_path / "go.flag"
    source_root = Path(state_store_module.__file__).resolve().parents[2]
    env = {**os.environ, "PYTHONPATH": str(source_root)}
    children = []
    try:
        for index, seed in enumerate(("P1", "P2")):
            ready = tmp_path / f"ready{index}.flag"
            children.append(
                (
                    ready,
                    subprocess.Popen(
                        [
                            sys.executable,
                            "-c",
                            CHILD_SCRIPT,
                            str(db_path),
                            str(repo),
                            base.snapshot_id,
                            seed,
                            str(ready),
                            str(go),
                        ],
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        text=True,
                        env=env,
                    ),
                )
            )
        deadline = time.monotonic() + 60
        while not all(ready.exists() for ready, _ in children):
            assert time.monotonic() < deadline, "i processi figli non sono pronti"
            assert all(proc.poll() is None for _, proc in children)
            time.sleep(0.02)
        go.write_text("go")
        results = []
        for _, proc in children:
            out, err = proc.communicate(timeout=90)
            assert proc.returncode == 0, err
            results.append(out.strip())
    finally:
        for _, proc in children:
            if proc.poll() is None:
                proc.kill()
                proc.communicate()
    assert sorted(results) == ["CONFLICT", "WON"]
    with RepositoryStateStore(db_path, repo) as store:
        records = store.list_snapshots()
        assert sum(record.is_baseline for record in records) == 1
        assert len(records) == 2
    # Nessun lock residuo: un altro scrittore ottiene subito il lock esclusivo.
    probe = sqlite3.connect(str(db_path), timeout=2, isolation_level=None)
    try:
        probe.execute("BEGIN EXCLUSIVE")
        probe.execute("ROLLBACK")
    finally:
        probe.close()


def test_busy_writer_times_out_without_partial_updates_and_releases_locks(
    repo, db_path
):
    base = make_snapshot(fingerprint("a.py", "base"))
    with RepositoryStateStore(db_path, repo) as store:
        store.commit_baseline(base, expected_baseline_id=None)
    before = table_dump(db_path)
    blocker = sqlite3.connect(str(db_path), isolation_level=None)
    blocker.execute("BEGIN IMMEDIATE")
    try:
        with RepositoryStateStore(db_path, repo, busy_timeout=0.2) as store:
            with pytest.raises(StateStoreBusyError) as info:
                store.replace_baseline(
                    make_snapshot(fingerprint("b.py")),
                    expected_baseline_id=base.snapshot_id,
                )
            assert_no_leak(info.value, str(db_path.parent), SECRET)
    finally:
        blocker.execute("ROLLBACK")
        blocker.close()
    assert table_dump(db_path) == before
    with RepositoryStateStore(db_path, repo, busy_timeout=2) as store:
        store.replace_baseline(
            make_snapshot(fingerprint("b.py")), expected_baseline_id=base.snapshot_id
        )
