import os
import sqlite3
import sys
import threading
import traceback
from pathlib import Path

import pytest

from monthasdevmind.knowledge import state_store as state_store_module
from monthasdevmind.knowledge.changes import (
    ChangeDetectionError,
    CorruptedStateStoreError,
    RepositoryIdentityMismatchError,
    StateStoreBusyError,
    StateStoreError,
    UnsupportedSchemaError,
)
from monthasdevmind.knowledge.policy import ConfigurationError
from monthasdevmind.knowledge.state_store import (
    APPLICATION_ID,
    REQUIRED_TABLES,
    RepositoryStateStore,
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
