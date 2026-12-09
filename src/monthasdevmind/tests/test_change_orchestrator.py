import itertools
import os
import sqlite3
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from monthasdevmind.knowledge import change_orchestrator as orchestrator_module
from monthasdevmind.knowledge import evidence as evidence_module
from monthasdevmind.knowledge.change_orchestrator import RepositoryChangeOrchestrator
from monthasdevmind.knowledge.changes import (
    BaselineConflictError,
    ChangeDetectionError,
    ChangeSet,
    CorruptedStateStoreError,
    IncompleteSnapshotError,
    PolicyFingerprintMismatchError,
    RepositoryIdentityMismatchError,
    StateStoreBusyError,
    StateStoreError,
    UnsupportedSchemaError,
)
from monthasdevmind.knowledge.evidence import ChangeEvidence
from monthasdevmind.knowledge.policy import FileAccessPolicy, PolicyConfig
from monthasdevmind.knowledge.policy_fingerprint import policy_fingerprint
from monthasdevmind.knowledge.snapshot import collect_snapshot
from monthasdevmind.knowledge.state_store import RepositoryStateStore

START = datetime(2026, 1, 1, tzinfo=UTC)
SECRET = "TOKEN-super-secret-value"


class FakeClock:
    """Orologio deterministico: ogni chiamata avanza di un secondo."""

    def __init__(self) -> None:
        self._ticks = itertools.count()
        self.calls = 0

    def __call__(self) -> datetime:
        self.calls += 1
        return START + timedelta(seconds=next(self._ticks))


def make_policy(root: Path, **options) -> FileAccessPolicy:
    return FileAccessPolicy(PolicyConfig(root=root, **options))


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "work" / "repo"
    root.mkdir(parents=True)
    return root


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    folder = tmp_path / "state"
    folder.mkdir()
    return folder / "state.db"


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


def write(root: Path, name: str, text: str = "x = 1\n") -> Path:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def query(db_path: Path, sql: str) -> list[tuple]:
    connection = sqlite3.connect(str(db_path))
    try:
        return connection.execute(sql).fetchall()
    finally:
        connection.close()


def raw_execute(db_path: Path, *statements: str) -> None:
    connection = sqlite3.connect(str(db_path))
    try:
        for statement in statements:
            connection.execute(statement)
        connection.commit()
    finally:
        connection.close()


def dump(db_path: Path) -> dict[str, list[tuple]]:
    return {
        table: query(db_path, f"SELECT * FROM {table} ORDER BY 1, 2")
        for table in ("meta", "snapshots", "snapshot_files", "baseline")
    }


def snapshot_count(db_path: Path) -> int:
    return len(query(db_path, "SELECT 1 FROM snapshots"))


def baseline_id(db_path: Path) -> str | None:
    rows = query(db_path, "SELECT snapshot_id FROM baseline")
    return rows[0][0] if rows else None


@pytest.fixture
def store(repo: Path, db_path: Path):
    instance = RepositoryStateStore(db_path, repo)
    yield instance
    instance.close()


@pytest.fixture
def policy(repo: Path) -> FileAccessPolicy:
    return make_policy(repo)


def make_orchestrator(policy, store, clock) -> RepositoryChangeOrchestrator:
    return RepositoryChangeOrchestrator(policy, store, clock=clock)


# --- A. Bootstrap -----------------------------------------------------------


def test_bootstrap_empty_repository(policy, store, clock, db_path):
    changes = make_orchestrator(policy, store, clock).detect_changes()
    assert isinstance(changes, ChangeSet)
    assert changes.is_bootstrap
    assert not changes.has_changes
    assert changes.added == changes.modified == changes.deleted == ()
    assert changes.unchanged == () and changes.newly_excluded == ()
    assert baseline_id(db_path) == changes.snapshot_id
    assert snapshot_count(db_path) == 1


def test_bootstrap_with_files_persists_first_baseline(repo, policy, store, clock):
    write(repo, "a.py")
    write(repo, "pkg/b.py", "y = 2\n")
    changes = make_orchestrator(policy, store, clock).detect_changes()
    assert changes.is_bootstrap
    assert changes.added == changes.modified == changes.deleted == ()
    assert changes.unchanged == ()
    baseline = store.load_baseline()
    assert baseline is not None
    assert baseline.snapshot_id == changes.snapshot_id
    assert [item.relative_path for item in baseline.files] == ["a.py", "pkg/b.py"]


# --- B. Normal operation ----------------------------------------------------


def test_no_changes_keeps_unchanged_files_and_reuses_snapshot(
    repo, policy, store, clock, db_path
):
    write(repo, "a.py")
    orchestrator = make_orchestrator(policy, store, clock)
    first = orchestrator.detect_changes()
    original = store.load_baseline()
    second = orchestrator.detect_changes()

    assert not second.has_changes
    assert not second.is_bootstrap
    assert second.unchanged == ("a.py",)
    assert second.previous_snapshot_id == first.snapshot_id
    assert second.snapshot_id == first.snapshot_id
    assert snapshot_count(db_path) == 1
    assert len(query(db_path, "SELECT 1 FROM snapshot_files")) == 1
    reloaded = store.load_baseline()
    assert reloaded.collected_at == original.collected_at
    assert clock.calls == 2


def test_added_file(repo, policy, store, clock):
    write(repo, "a.py")
    orchestrator = make_orchestrator(policy, store, clock)
    orchestrator.detect_changes()
    write(repo, "new.py")
    changes = orchestrator.detect_changes()
    assert changes.added == ("new.py",)
    assert changes.unchanged == ("a.py",)
    assert changes.has_changes
    assert store.load_baseline().snapshot_id == changes.snapshot_id


def test_modified_file_is_classified_by_content_hash(repo, policy, store, clock):
    path = write(repo, "a.py", "x = 1\n")
    orchestrator = make_orchestrator(policy, store, clock)
    orchestrator.detect_changes()
    path.write_text("x = 2\n", encoding="utf-8")
    changes = orchestrator.detect_changes()
    assert changes.modified == ("a.py",)
    assert changes.added == changes.deleted == ()


def test_deleted_file_has_verified_absence(repo, policy, store, clock):
    write(repo, "a.py")
    gone = write(repo, "gone.py")
    orchestrator = make_orchestrator(policy, store, clock)
    orchestrator.detect_changes()
    gone.unlink()
    changes = orchestrator.detect_changes()
    assert changes.deleted == ("gone.py",)
    assert changes.unchanged == ("a.py",)
    assert [item.relative_path for item in store.load_baseline().files] == ["a.py"]


def test_newly_excluded_file_is_not_a_deletion(repo, store, clock):
    write(repo, "keep.py")
    grow = write(repo, "grow.py", "x")
    policy = make_policy(repo, max_file_size_bytes=100)
    orchestrator = make_orchestrator(policy, store, clock)
    orchestrator.detect_changes()
    grow.write_text("x" * 500, encoding="utf-8")
    changes = orchestrator.detect_changes()
    assert changes.deleted == ()
    assert [(e.relative_path, e.reason) for e in changes.newly_excluded] == [
        ("grow.py", "too_large")
    ]
    assert changes.unchanged == ("keep.py",)


def test_touch_without_content_change_is_not_modified(
    repo, policy, store, clock, db_path
):
    path = write(repo, "a.py")
    orchestrator = make_orchestrator(policy, store, clock)
    first = orchestrator.detect_changes()
    info = path.stat()
    os.utime(path, ns=(info.st_atime_ns, info.st_mtime_ns + 5_000_000_000))
    changes = orchestrator.detect_changes()
    assert changes.modified == ()
    assert not changes.has_changes
    assert changes.unchanged == ("a.py",)
    assert changes.previous_snapshot_id == first.snapshot_id
    assert changes.snapshot_id != first.snapshot_id
    assert baseline_id(db_path) == changes.snapshot_id
    assert snapshot_count(db_path) == 2


def test_repeated_execution_is_stable(repo, policy, store, clock, db_path):
    write(repo, "a.py")
    orchestrator = make_orchestrator(policy, store, clock)
    results = [orchestrator.detect_changes() for _ in range(4)]
    assert results[0].is_bootstrap
    assert all(not item.has_changes for item in results)
    assert {item.snapshot_id for item in results} == {results[0].snapshot_id}
    assert snapshot_count(db_path) == 1


def test_secret_files_are_never_read_or_persisted(repo, policy, store, clock, db_path):
    write(repo, "a.py")
    write(repo, ".env", f"API_KEY={SECRET}\n")
    changes = make_orchestrator(policy, store, clock).detect_changes()
    paths = [item.relative_path for item in store.load_baseline().files]
    assert paths == ["a.py"]
    content = db_path.read_bytes()
    assert SECRET.encode() not in content
    assert str(repo).encode() not in content
    assert ".env" not in changes.unchanged


# --- C. Policy and identity -------------------------------------------------


def test_policy_mismatch_preserves_baseline_and_never_replaces(
    repo, policy, store, clock, db_path, monkeypatch
):
    write(repo, "a.py")
    make_orchestrator(policy, store, clock).detect_changes()
    before = dump(db_path)

    changed = make_policy(repo, max_file_size_bytes=2048)
    assert policy_fingerprint(changed) != policy_fingerprint(policy)

    def boom(*args, **kwargs):
        raise AssertionError("non deve essere invocata")

    monkeypatch.setattr(orchestrator_module, "collect_snapshot", boom)
    monkeypatch.setattr(RepositoryStateStore, "replace_baseline", boom)
    monkeypatch.setattr(RepositoryStateStore, "commit_baseline", boom)
    with pytest.raises(PolicyFingerprintMismatchError):
        make_orchestrator(changed, store, clock).detect_changes()
    monkeypatch.undo()
    assert dump(db_path) == before


def test_policy_mismatch_does_not_report_deletions(repo, store, clock, db_path):
    write(repo, "a.py", "x")
    first = make_policy(repo)
    make_orchestrator(first, store, clock).detect_changes()
    stricter = make_policy(repo, max_file_size_bytes=0 + 1)
    with pytest.raises(PolicyFingerprintMismatchError):
        make_orchestrator(stricter, store, clock).detect_changes()
    assert len(query(db_path, "SELECT 1 FROM snapshot_files")) == 1


def test_repository_identity_mismatch_is_rejected_before_any_work(
    tmp_path, repo, policy, clock, db_path, monkeypatch
):
    other = tmp_path / "other"
    other.mkdir()
    write(repo, "a.py")

    def boom(*args, **kwargs):
        raise AssertionError("non deve essere invocata")

    monkeypatch.setattr(orchestrator_module, "collect_snapshot", boom)
    with (
        RepositoryStateStore(db_path, other) as other_store,
        pytest.raises(RepositoryIdentityMismatchError) as info,
    ):
        make_orchestrator(policy, other_store, clock).detect_changes()
    assert str(repo) not in str(info.value)
    assert str(other) not in str(info.value)
    assert not db_path.exists()


def test_identity_uses_canonical_root_not_string_equality(
    tmp_path, repo, store, clock, db_path
):
    write(repo, "a.py")
    link = tmp_path / "link"
    try:
        link.symlink_to(repo, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlink non supportati su questa piattaforma/permessi")
    changes = make_orchestrator(make_policy(link), store, clock).detect_changes()
    assert changes.is_bootstrap
    assert baseline_id(db_path) == changes.snapshot_id


@pytest.mark.parametrize(
    ("policy_arg", "store_arg", "clock_arg"),
    [
        ("policy", "store", None),
        (None, "store", None),
        ("policy", None, None),
        ("policy", "store", "not-callable"),
    ],
)
def test_constructor_rejects_invalid_arguments(
    policy, store, policy_arg, store_arg, clock_arg
):
    arguments = {
        "policy": policy if policy_arg == "policy" else policy_arg,
        "store": store if store_arg == "store" else store_arg,
    }
    if policy_arg == "policy" and store_arg == "store" and clock_arg is None:
        RepositoryChangeOrchestrator(**arguments)
        return
    with pytest.raises(TypeError):
        RepositoryChangeOrchestrator(**arguments, clock=clock_arg)


def test_constructor_has_no_side_effects(policy, store, db_path, monkeypatch):
    def boom(*args, **kwargs):
        raise AssertionError("nessun effetto alla costruzione")

    monkeypatch.setattr(orchestrator_module, "collect_snapshot", boom)
    RepositoryChangeOrchestrator(policy, store)
    assert not db_path.exists()


def test_store_is_not_closed_by_the_orchestrator(repo, policy, store, clock):
    write(repo, "a.py")
    make_orchestrator(policy, store, clock).detect_changes()
    assert not store.closed
    assert store.load_baseline() is not None


def test_default_clock_is_used_when_none_is_given(repo, policy, store):
    write(repo, "a.py")
    changes = RepositoryChangeOrchestrator(policy, store).detect_changes()
    assert store.load_baseline().snapshot_id == changes.snapshot_id


# --- D. Failures ------------------------------------------------------------


def test_incomplete_scan_never_advances_baseline(
    repo, policy, store, clock, db_path, monkeypatch
):
    write(repo, "a.py")
    orchestrator = make_orchestrator(policy, store, clock)
    orchestrator.detect_changes()
    before = dump(db_path)
    write(repo, "b.py")

    def unstable(*args, **kwargs):
        raise IncompleteSnapshotError("file instabile dopo 3 tentativi")

    monkeypatch.setattr(orchestrator_module, "collect_snapshot", unstable)
    with pytest.raises(IncompleteSnapshotError):
        orchestrator.detect_changes()
    monkeypatch.undo()
    assert dump(db_path) == before


def test_incomplete_first_scan_creates_no_baseline(
    policy, store, clock, db_path, monkeypatch
):
    def unstable(*args, **kwargs):
        raise IncompleteSnapshotError("scansione non riuscita")

    monkeypatch.setattr(orchestrator_module, "collect_snapshot", unstable)
    with pytest.raises(IncompleteSnapshotError):
        make_orchestrator(policy, store, clock).detect_changes()
    assert baseline_id(db_path) is None
    assert snapshot_count(db_path) == 0


def test_unverifiable_deletion_fails_closed(
    repo, policy, store, clock, db_path, monkeypatch
):
    write(repo, "keep.py")
    gone = write(repo, "a.py")
    orchestrator = make_orchestrator(policy, store, clock)
    orchestrator.detect_changes()
    before = dump(db_path)
    gone.unlink()
    real = os.lstat

    def fake(path, *args, **kwargs):
        if Path(path).name == "a.py":
            raise PermissionError(f"secret-location {SECRET}")
        return real(path, *args, **kwargs)

    monkeypatch.setattr(evidence_module.os, "lstat", fake)
    with pytest.raises(IncompleteSnapshotError) as info:
        orchestrator.detect_changes()
    monkeypatch.undo()
    assert SECRET not in str(info.value)
    assert str(repo) not in str(info.value)
    assert dump(db_path) == before


def test_invalid_exclusion_evidence_fails_closed(
    repo, policy, store, clock, db_path, monkeypatch
):
    write(repo, "keep.py")
    orchestrator = make_orchestrator(policy, store, clock)
    orchestrator.detect_changes()
    before = dump(db_path)

    def contradictory(previous, current, policy_arg):
        return ChangeEvidence(frozenset(), {"keep.py": "too_large"})

    monkeypatch.setattr(orchestrator_module, "collect_change_evidence", contradictory)
    with pytest.raises(IncompleteSnapshotError):
        orchestrator.detect_changes()
    monkeypatch.undo()
    assert dump(db_path) == before


@pytest.mark.parametrize(
    "target", ["_insert_snapshot", "_insert_files", "_set_baseline"]
)
def test_sqlite_write_failure_returns_nothing_and_rolls_back(
    repo, policy, store, clock, db_path, monkeypatch, target
):
    write(repo, "a.py")
    orchestrator = make_orchestrator(policy, store, clock)
    first = orchestrator.detect_changes()
    before = dump(db_path)
    write(repo, "b.py")

    def boom(*args, **kwargs):
        raise sqlite3.OperationalError(f"disk I/O error {db_path}")

    monkeypatch.setattr(RepositoryStateStore, target, staticmethod(boom))
    with pytest.raises(StateStoreError) as info:
        orchestrator.detect_changes()
    monkeypatch.undo()
    assert str(db_path.parent) not in str(info.value)
    assert info.value.__cause__ is None
    assert dump(db_path) == before
    assert baseline_id(db_path) == first.snapshot_id
    assert orchestrator.detect_changes().added == ("b.py",)


def test_cas_conflict_is_not_retried_and_keeps_newer_baseline(
    repo, policy, store, clock, db_path, monkeypatch
):
    write(repo, "a.py")
    orchestrator = make_orchestrator(policy, store, clock)
    first = orchestrator.detect_changes()
    calls: list[int] = []
    winners: list[str] = []
    real_collect = collect_snapshot

    def racing(policy_arg, **kwargs):
        calls.append(1)
        result = real_collect(policy_arg, **kwargs)
        write(repo, "late.py")
        late = real_collect(policy_arg, clock=clock)
        with RepositoryStateStore(db_path, repo) as rival:
            rival.commit_baseline(late, expected_baseline_id=first.snapshot_id)
        winners.append(late.snapshot_id)
        return result

    monkeypatch.setattr(orchestrator_module, "collect_snapshot", racing)
    with pytest.raises(BaselineConflictError):
        orchestrator.detect_changes()
    monkeypatch.undo()
    assert len(calls) == 1
    assert baseline_id(db_path) == winners[0]


def test_database_busy_raises_state_store_busy_error(repo, db_path, clock):
    write(repo, "a.py")
    policy = make_policy(repo)
    with RepositoryStateStore(db_path, repo) as warm:
        make_orchestrator(policy, warm, clock).detect_changes()
    before = dump(db_path)
    blocker = sqlite3.connect(str(db_path), isolation_level=None)
    blocker.execute("BEGIN EXCLUSIVE")
    try:
        with RepositoryStateStore(db_path, repo, busy_timeout=0.2) as busy:
            with pytest.raises(StateStoreBusyError) as info:
                make_orchestrator(policy, busy, clock).detect_changes()
            assert str(db_path.parent) not in str(info.value)
    finally:
        blocker.execute("ROLLBACK")
        blocker.close()
    assert dump(db_path) == before


def test_corrupted_database_is_not_repaired(repo, policy, store, clock, db_path):
    write(repo, "a.py")
    make_orchestrator(policy, store, clock).detect_changes()
    store.close()
    raw_execute(db_path, "DELETE FROM snapshots")
    before = db_path.read_bytes()
    with (
        RepositoryStateStore(db_path, repo) as damaged,
        pytest.raises(CorruptedStateStoreError),
    ):
        make_orchestrator(policy, damaged, clock).detect_changes()
    assert db_path.read_bytes() == before


def test_unsupported_schema_is_not_modified(repo, policy, store, clock, db_path):
    write(repo, "a.py")
    make_orchestrator(policy, store, clock).detect_changes()
    store.close()
    raw_execute(db_path, "PRAGMA user_version = 99")
    before = db_path.read_bytes()
    with (
        RepositoryStateStore(db_path, repo) as future,
        pytest.raises(UnsupportedSchemaError),
    ):
        make_orchestrator(policy, future, clock).detect_changes()
    assert db_path.read_bytes() == before


def test_closed_store_is_rejected(repo, policy, store, clock, db_path):
    write(repo, "a.py")
    store.close()
    with pytest.raises(StateStoreError):
        make_orchestrator(policy, store, clock).detect_changes()
    assert not db_path.exists()


# --- E. Concurrency ---------------------------------------------------------


def test_two_orchestrators_with_independent_stores_have_one_winner(
    repo, policy, db_path, clock, monkeypatch
):
    write(repo, "a.py")
    with RepositoryStateStore(db_path, repo) as warm:
        first = make_orchestrator(policy, warm, clock).detect_changes()
    write(repo, "b.py")

    barrier = threading.Barrier(2, timeout=30)
    real_collect = collect_snapshot
    lock = threading.Lock()
    outcomes: list[object] = []

    def synchronized(policy_arg, **kwargs):
        result = real_collect(policy_arg, **kwargs)
        barrier.wait()
        return result

    monkeypatch.setattr(orchestrator_module, "collect_snapshot", synchronized)

    def worker() -> None:
        try:
            with RepositoryStateStore(db_path, repo) as own:
                outcome: object = RepositoryChangeOrchestrator(
                    policy, own
                ).detect_changes()
        except ChangeDetectionError as exc:
            outcome = exc
        with lock:
            outcomes.append(outcome)

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
        assert not thread.is_alive()
    monkeypatch.undo()

    winners = [item for item in outcomes if isinstance(item, ChangeSet)]
    losers = [item for item in outcomes if isinstance(item, BaselineConflictError)]
    assert len(winners) == 1 and len(losers) == 1
    assert winners[0].added == ("b.py",)
    assert baseline_id(db_path) == winners[0].snapshot_id
    assert snapshot_count(db_path) == 2
    assert query(db_path, "PRAGMA foreign_key_check") == []
    assert first.snapshot_id != winners[0].snapshot_id
    check = sqlite3.connect(str(db_path), isolation_level=None)
    try:
        check.execute("BEGIN EXCLUSIVE")
        check.execute("ROLLBACK")
    finally:
        check.close()
