"""Test end-to-end F005 (fase 5C): repository e database SQLite reali in tmp_path."""

import hashlib
import itertools
import os
import sqlite3
import sys
import threading
import traceback
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from monthasdevmind.knowledge import change_orchestrator as orchestrator_module
from monthasdevmind.knowledge import evidence as evidence_module
from monthasdevmind.knowledge import hashing as hashing_module
from monthasdevmind.knowledge.change_orchestrator import RepositoryChangeOrchestrator
from monthasdevmind.knowledge.changes import (
    BaselineConflictError,
    ChangeDetectionError,
    ChangeSet,
    CorruptedStateStoreError,
    IncompleteSnapshotError,
    PolicyFingerprintMismatchError,
    RepositoryIdentityMismatchError,
    StateStoreError,
)
from monthasdevmind.knowledge.evidence import ChangeEvidence
from monthasdevmind.knowledge.policy import (
    ConfigurationError,
    FileAccessPolicy,
    PolicyConfig,
    SymlinkPolicy,
)
from monthasdevmind.knowledge.protected_io import ProtectedBinaryFile
from monthasdevmind.knowledge.scanner import RepositoryScanner
from monthasdevmind.knowledge.snapshot import collect_snapshot
from monthasdevmind.knowledge.state_store import (
    RETAINED_HISTORICAL_SNAPSHOTS,
    RepositoryStateStore,
)

START = datetime(2026, 1, 1, tzinfo=UTC)
SECRET = "E2E-TOP-SECRET-VALUE"
TABLES = ("meta", "snapshots", "snapshot_files", "baseline")


def fake_clock():
    ticks = itertools.count()
    return lambda: START + timedelta(seconds=next(ticks))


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
def policy(repo):
    return make_policy(repo)


@pytest.fixture
def store(repo, db_path):
    instance = RepositoryStateStore(db_path, repo)
    yield instance
    instance.close()


@pytest.fixture
def orch(policy, store):
    return RepositoryChangeOrchestrator(policy, store, clock=fake_clock())


def write(root: Path, name: str, content: str | bytes = "x = 1\n") -> Path:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(content, encoding="utf-8")
    return path


def query(db_path: Path, sql: str) -> list[tuple]:
    connection = sqlite3.connect(str(db_path))
    try:
        return connection.execute(sql).fetchall()
    finally:
        connection.close()


def dump(db_path: Path) -> dict[str, list[tuple]]:
    return {t: query(db_path, f"SELECT * FROM {t} ORDER BY 1, 2") for t in TABLES}


def baseline_id(db_path: Path) -> str | None:
    rows = query(db_path, "SELECT snapshot_id FROM baseline")
    return rows[0][0] if rows else None


def snapshot_count(db_path: Path) -> int:
    return len(query(db_path, "SELECT 1 FROM snapshots"))


def tree_state(root: Path) -> dict[str, tuple[bytes, int]]:
    return {
        str(p.relative_to(root)): (p.read_bytes(), p.stat().st_mtime_ns)
        for p in sorted(root.rglob("*"))
        if p.is_file() and not p.is_symlink()
    }


def symlink_or_skip(link: Path, target: Path, directory: bool = False) -> None:
    try:
        link.symlink_to(target, target_is_directory=directory)
    except (OSError, NotImplementedError):
        pytest.skip("symlink non creabili su questa piattaforma/con questi permessi")


def assert_no_leak(error: BaseException, *tokens: object) -> None:
    seen: list[BaseException] = []
    current: BaseException | None = error
    while current is not None and current not in seen:
        seen.append(current)
        current = current.__cause__ or current.__context__
    rendered = "".join(traceback.format_exception(error))
    for item in seen:
        text = f"{item!s} {item!r}"
        for token in tokens:
            assert str(token) not in text
    for token in tokens:
        assert str(token) not in rendered


# --- Bootstrap --------------------------------------------------------------


def test_bootstrap_empty_repository(orch, db_path):
    changes = orch.detect_changes()
    assert changes.is_bootstrap and changes.previous_snapshot_id is None
    assert not changes.has_changes
    assert changes.added == changes.modified == changes.deleted == ()
    assert baseline_id(db_path) == changes.snapshot_id
    assert snapshot_count(db_path) == 1


def test_bootstrap_multiple_files_persists_baseline(repo, orch, store, db_path):
    for name in ("a.py", "pkg/b.py", "pkg/sub/c.py"):
        write(repo, name, name)
    changes = orch.detect_changes()
    assert changes.previous_snapshot_id is None
    assert changes.added == changes.modified == changes.deleted == ()
    assert changes.unchanged == ()
    baseline = store.load_baseline()
    assert baseline.snapshot_id == changes.snapshot_id == baseline_id(db_path)
    assert [f.relative_path for f in baseline.files] == [
        "a.py",
        "pkg/b.py",
        "pkg/sub/c.py",
    ]
    expected = hashlib.sha256(b"a.py").hexdigest()
    assert baseline.files[0].content_hash == expected


def test_repeated_runs_have_no_false_changes(repo, orch, db_path):
    write(repo, "a.py")
    write(repo, "b.py", "b")
    first = orch.detect_changes()
    for _ in range(3):
        again = orch.detect_changes()
        assert not again.has_changes
        assert again.unchanged == ("a.py", "b.py")
        assert again.snapshot_id == first.snapshot_id
        assert again.previous_snapshot_id == first.snapshot_id
    assert snapshot_count(db_path) == 1


# --- Change detection -------------------------------------------------------


def test_each_kind_of_change_and_unchanged(repo, orch):
    keep = write(repo, "keep.py")
    mod = write(repo, "mod.py", "one")
    gone = write(repo, "gone.py")
    orch.detect_changes()
    mod.write_text("two", encoding="utf-8")
    gone.unlink()
    write(repo, "new.py")
    changes = orch.detect_changes()
    assert changes.added == ("new.py",)
    assert changes.modified == ("mod.py",)
    assert changes.deleted == ("gone.py",)
    assert changes.unchanged == ("keep.py",)
    assert keep.exists()


def test_same_size_content_change_is_modified(repo, orch):
    path = write(repo, "a.py", "aaaa")
    orch.detect_changes()
    original = path.stat()
    path.write_text("bbbb", encoding="utf-8")
    os.utime(path, ns=(original.st_atime_ns, original.st_mtime_ns))
    assert path.stat().st_size == original.st_size
    assert orch.detect_changes().modified == ("a.py",)


def test_mtime_only_change_is_not_modified(repo, orch):
    path = write(repo, "a.py")
    orch.detect_changes()
    info = path.stat()
    os.utime(path, ns=(info.st_atime_ns, info.st_mtime_ns + 7_000_000_000))
    changes = orch.detect_changes()
    assert changes.modified == () and not changes.has_changes
    assert changes.unchanged == ("a.py",)


def test_unicode_filenames(repo, orch):
    try:
        write(repo, "dati/città_è.py", "x")
        write(repo, "日本語.py", "y")
    except (OSError, UnicodeEncodeError):
        pytest.skip("filesystem senza supporto ai nomi Unicode")
    orch.detect_changes()
    write(repo, "日本語.py", "z")
    changes = orch.detect_changes()
    assert changes.modified == ("日本語.py",)
    assert changes.unchanged == ("dati/città_è.py",)


NFC_NAME = "caf\u00e9.py"
NFD_NAME = "cafe\u0301.py"


def _write_or_skip(repo: Path, name: str) -> Path:
    try:
        return write(repo, name)
    except (OSError, UnicodeEncodeError):
        pytest.skip("filesystem senza supporto ai nomi Unicode")


def _stored_paths(db_path: Path) -> list[str]:
    return sorted(
        row[0] for row in query(db_path, "SELECT relative_path FROM snapshot_files")
    )


def test_nfd_file_removed_fails_closed_with_incomplete_snapshot(
    tmp_path, repo, orch, db_path
):
    target = _write_or_skip(repo, NFD_NAME)
    write(repo, "keep.py")
    orch.detect_changes()
    stored = _stored_paths(db_path)
    if NFD_NAME not in stored:
        pytest.skip(
            "il filesystem normalizza i nomi: nessun percorso NFD nello snapshot"
        )
    before = dump(db_path)

    target.unlink()
    with pytest.raises(IncompleteSnapshotError) as info:
        orch.detect_changes()

    assert not isinstance(info.value, ValueError)
    assert_no_leak(info.value, repo, tmp_path, NFD_NAME)
    assert dump(db_path) == before


def test_nfd_file_unchanged_is_not_reported_deleted(repo, orch, db_path):
    _write_or_skip(repo, NFD_NAME)
    orch.detect_changes()
    if NFD_NAME not in _stored_paths(db_path):
        pytest.skip(
            "il filesystem normalizza i nomi: nessun percorso NFD nello snapshot"
        )
    changes = orch.detect_changes()
    assert changes.deleted == () and changes.unchanged == (NFD_NAME,)


def test_nfc_file_removed_is_still_deleted(repo, orch):
    _write_or_skip(repo, NFC_NAME).parent.joinpath("keep.py").write_text("x")
    orch.detect_changes()
    (repo / NFC_NAME).unlink()
    assert orch.detect_changes().deleted == (NFC_NAME,)


def test_normalization_collisions_remain_rejected(repo):
    _write_or_skip(repo, NFC_NAME)
    try:
        write(repo, NFD_NAME)
    except OSError:
        pytest.skip(
            "filesystem con normalizzazione Unicode: impossibile creare entrambi"
        )
    if len(list(repo.glob("caf*.py"))) != 2:
        pytest.skip(
            "filesystem con normalizzazione Unicode: impossibile creare entrambi"
        )
    insensitive = make_policy(repo, case_sensitive=False)
    with pytest.raises(IncompleteSnapshotError):
        collect_snapshot(insensitive, clock=fake_clock())


def test_empty_files(repo, orch):
    path = write(repo, "empty.py", "")
    orch.detect_changes()
    assert orch.detect_changes().unchanged == ("empty.py",)
    path.write_text("now", encoding="utf-8")
    assert orch.detect_changes().modified == ("empty.py",)


def test_ordering_is_deterministic(repo, orch):
    names = ["z.py", "a.py", "m/b.py", "B.py", "m/a.py"]
    for name in names:
        write(repo, name, name)
    orch.detect_changes()
    for name in names:
        write(repo, name, name + "!")
    write(repo, "n2.py")
    write(repo, "n1.py")
    changes = orch.detect_changes()
    assert list(changes.modified) == sorted(changes.modified)
    assert list(changes.added) == ["n1.py", "n2.py"]
    assert set(changes.modified) == set(names)


def test_newly_excluded_by_size(repo, store):
    policy = make_policy(repo, max_file_size_bytes=100)
    orch = RepositoryChangeOrchestrator(policy, store, clock=fake_clock())
    write(repo, "keep.py")
    grow = write(repo, "grow.py", "x")
    orch.detect_changes()
    grow.write_text("x" * 500, encoding="utf-8")
    changes = orch.detect_changes()
    assert changes.deleted == ()
    assert [(e.relative_path, e.reason) for e in changes.newly_excluded] == [
        ("grow.py", "too_large")
    ]
    assert changes.unchanged == ("keep.py",)


# --- Security ---------------------------------------------------------------


def test_sensitive_files_excluded_and_never_persisted(repo, orch, store, db_path):
    write(repo, "a.py")
    write(repo, ".env", f"KEY={SECRET}\n")
    write(repo, "cfg/.env.local", SECRET)
    orch.detect_changes()
    assert [f.relative_path for f in store.load_baseline().files] == ["a.py"]
    blob = db_path.read_bytes()
    for wal in db_path.parent.glob("state.db-*"):
        blob += wal.read_bytes()
    assert SECRET.encode() not in blob
    assert str(repo).encode() not in blob


def test_external_symlinks_are_not_followed(tmp_path, repo, orch, store):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.py").write_text(SECRET, encoding="utf-8")
    write(repo, "a.py")
    symlink_or_skip(repo / "link.py", outside / "secret.py")
    symlink_or_skip(repo / "linkdir", outside, directory=True)
    orch.detect_changes()
    paths = [f.relative_path for f in store.load_baseline().files]
    assert paths == ["a.py"]


def test_broken_symlink_does_not_break_or_leak(tmp_path, repo, orch, store):
    write(repo, "a.py")
    symlink_or_skip(repo / "broken.py", tmp_path / "missing-target.py")
    try:
        changes = orch.detect_changes()
    except IncompleteSnapshotError as error:
        assert_no_leak(error, repo, tmp_path)
        return
    assert [f.relative_path for f in store.load_baseline().files] == ["a.py"]
    assert changes.is_bootstrap


def test_deny_all_symlink_policy_skips_internal_links(repo, store):
    write(repo, "a.py")
    symlink_or_skip(repo / "alias.py", repo / "a.py")
    policy = make_policy(repo, symlink_policy=SymlinkPolicy.DENY_ALL)
    orch = RepositoryChangeOrchestrator(policy, store, clock=fake_clock())
    orch.detect_changes()
    assert [f.relative_path for f in store.load_baseline().files] == ["a.py"]


@pytest.mark.skipif(
    sys.platform != "win32", reason="le junction esistono solo su Windows"
)
def test_external_junction_is_not_followed(tmp_path, repo, orch, store):
    import subprocess

    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.py").write_text(SECRET, encoding="utf-8")
    write(repo, "a.py")
    result = subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(repo / "junc"), str(outside)],
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        pytest.skip("creazione junction non riuscita")
    orch.detect_changes()
    assert [f.relative_path for f in store.load_baseline().files] == ["a.py"]


def test_oversized_file_is_excluded(repo, store):
    write(repo, "ok.py", "x")
    write(repo, "big.py", "x" * 500)
    policy = make_policy(repo, max_file_size_bytes=100)
    RepositoryChangeOrchestrator(policy, store, clock=fake_clock()).detect_changes()
    assert [f.relative_path for f in store.load_baseline().files] == ["ok.py"]


@pytest.mark.parametrize(
    ("target", "error_type"),
    [
        ("fingerprint", PermissionError),
        ("fingerprint", OSError),
        ("fingerprint", FileNotFoundError),
        ("scan", PermissionError),
        ("scan", OSError),
        ("scan", FileNotFoundError),
    ],
)
def test_filesystem_errors_do_not_leak_paths_and_keep_baseline(
    repo, orch, store, db_path, monkeypatch, target, error_type
):
    write(repo, "a.py")
    first = orch.detect_changes()
    before = dump(db_path)
    write(repo, "b.py", "new")

    def failing(*args, **kwargs):
        raise error_type(13, f"errore su {repo / 'b.py'}", str(repo / "b.py"))

    if target == "fingerprint":
        monkeypatch.setattr(hashing_module, "open_protected_binary", failing)
    else:
        monkeypatch.setattr(RepositoryScanner, "scan_with_metadata", failing)
    with pytest.raises(IncompleteSnapshotError) as info:
        orch.detect_changes()
    monkeypatch.undo()
    assert info.value.__cause__ is None
    assert info.value.__context__ is None
    assert error_type(13, "x").__class__.__name__ in str(info.value)
    assert_no_leak(info.value, repo, repo.parent, "b.py")
    assert dump(db_path) == before
    assert baseline_id(db_path) == first.snapshot_id
    assert store.load_baseline().snapshot_id == first.snapshot_id
    assert orch.detect_changes().added == ("b.py",)


def test_unexpected_errors_are_not_suppressed(repo, orch, monkeypatch):
    write(repo, "a.py")

    def boom(*args, **kwargs):
        raise RuntimeError("difetto inatteso")

    monkeypatch.setattr(hashing_module, "open_protected_binary", boom)
    with pytest.raises(RuntimeError):
        orch.detect_changes()


def test_file_changing_during_hashing_fails_closed(repo, orch, db_path, monkeypatch):
    write(repo, "a.py", "x" * 50)
    orch.detect_changes()
    before = dump(db_path)
    monkeypatch.setattr(ProtectedBinaryFile, "is_unchanged", lambda self: False)
    with pytest.raises(IncompleteSnapshotError) as info:
        orch.detect_changes()
    monkeypatch.undo()
    assert_no_leak(info.value, repo)
    assert dump(db_path) == before


def test_sources_are_never_modified(repo, orch):
    write(repo, "a.py", "alpha")
    write(repo, "pkg/b.py", "beta")
    before = tree_state(repo)
    orch.detect_changes()
    orch.detect_changes()
    assert tree_state(repo) == before
    assert sorted(p.name for p in repo.rglob("*") if p.is_file()) == ["a.py", "b.py"]


def test_database_must_live_outside_repository(repo):
    with pytest.raises(ConfigurationError):
        RepositoryStateStore(repo / "state.db", repo)


def test_errors_do_not_expose_absolute_paths(tmp_path, repo, policy, db_path):
    write(repo, "a.py")
    other = tmp_path / "other-root"
    other.mkdir()
    with (
        RepositoryStateStore(db_path, other) as wrong,
        pytest.raises(RepositoryIdentityMismatchError) as info,
    ):
        RepositoryChangeOrchestrator(policy, wrong).detect_changes()
    assert_no_leak(info.value, repo, other, tmp_path)


# --- Evidence ---------------------------------------------------------------


def test_missing_evidence_raises_incomplete(repo, orch, db_path, monkeypatch):
    write(repo, "keep.py")
    gone = write(repo, "a.py")
    orch.detect_changes()
    before = dump(db_path)
    gone.unlink()
    monkeypatch.setattr(
        orchestrator_module,
        "collect_change_evidence",
        lambda *a, **k: ChangeEvidence(frozenset(), {}),
    )
    with pytest.raises(IncompleteSnapshotError):
        orch.detect_changes()
    monkeypatch.undo()
    assert dump(db_path) == before


def test_contradictory_evidence_raises_incomplete(repo, orch, db_path, monkeypatch):
    write(repo, "keep.py")
    orch.detect_changes()
    before = dump(db_path)
    monkeypatch.setattr(
        orchestrator_module,
        "collect_change_evidence",
        lambda *a, **k: ChangeEvidence(frozenset({"keep.py"}), {}),
    )
    with pytest.raises(IncompleteSnapshotError):
        orch.detect_changes()
    monkeypatch.undo()
    assert dump(db_path) == before


def test_filesystem_error_never_becomes_deleted(repo, orch, db_path, monkeypatch):
    write(repo, "keep.py")
    gone = write(repo, "a.py")
    orch.detect_changes()
    before = dump(db_path)
    gone.unlink()
    real = os.lstat

    def flaky(path, *args, **kwargs):
        if Path(path).name == "a.py":
            raise PermissionError(f"vietato {path}")
        return real(path, *args, **kwargs)

    monkeypatch.setattr(evidence_module.os, "lstat", flaky)
    with pytest.raises(IncompleteSnapshotError) as info:
        orch.detect_changes()
    monkeypatch.undo()
    assert_no_leak(info.value, repo)
    assert dump(db_path) == before


def test_orchestrator_always_uses_collect_change_evidence(repo, orch, monkeypatch):
    write(repo, "a.py")
    orch.detect_changes()
    calls: list[int] = []
    real = orchestrator_module.collect_change_evidence

    def spy(*args, **kwargs):
        calls.append(1)
        return real(*args, **kwargs)

    monkeypatch.setattr(orchestrator_module, "collect_change_evidence", spy)
    orch.detect_changes()
    assert calls == [1]


def test_policy_change_never_yields_false_deletions(repo, store, db_path):
    write(repo, "a.py", "x")
    first = RepositoryChangeOrchestrator(make_policy(repo), store, clock=fake_clock())
    first.detect_changes()
    before = dump(db_path)
    stricter = make_policy(repo, max_file_size_bytes=1)
    with pytest.raises(PolicyFingerprintMismatchError):
        RepositoryChangeOrchestrator(stricter, store).detect_changes()
    assert dump(db_path) == before


# --- SQLite and transactions ------------------------------------------------


@pytest.mark.parametrize(
    "hook", ["_insert_snapshot", "_insert_files", "_set_baseline", "_apply_retention"]
)
def test_sqlite_failure_rolls_back_and_returns_nothing(
    repo, orch, db_path, monkeypatch, hook
):
    write(repo, "a.py")
    first = orch.detect_changes()
    before = dump(db_path)
    write(repo, "b.py")

    def boom(*args, **kwargs):
        raise sqlite3.OperationalError(f"disk I/O error {db_path}")

    monkeypatch.setattr(RepositoryStateStore, hook, staticmethod(boom))
    with pytest.raises(StateStoreError) as info:
        orch.detect_changes()
    monkeypatch.undo()
    assert_no_leak(info.value, db_path.parent)
    assert dump(db_path) == before
    assert baseline_id(db_path) == first.snapshot_id
    assert orch.detect_changes().added == ("b.py",)


def test_repository_identity_mismatch_preserves_baseline(
    tmp_path, repo, policy, db_path, store
):
    write(repo, "a.py")
    RepositoryChangeOrchestrator(policy, store, clock=fake_clock()).detect_changes()
    before = dump(db_path)
    other = tmp_path / "other"
    other.mkdir()
    store.close()
    with (
        RepositoryStateStore(db_path, other) as wrong,
        pytest.raises(ChangeDetectionError),
    ):
        RepositoryChangeOrchestrator(make_policy(other), wrong).detect_changes()
    assert dump(db_path) == before


def test_corrupted_database_fails_closed(repo, policy, store, db_path):
    write(repo, "a.py")
    RepositoryChangeOrchestrator(policy, store, clock=fake_clock()).detect_changes()
    store.close()
    connection = sqlite3.connect(str(db_path))
    connection.execute("DELETE FROM snapshot_files")
    connection.commit()
    connection.close()
    before = db_path.read_bytes()
    with (
        RepositoryStateStore(db_path, repo) as damaged,
        pytest.raises(CorruptedStateStoreError),
    ):
        RepositoryChangeOrchestrator(policy, damaged).detect_changes()
    assert db_path.read_bytes() == before


def test_retention_keeps_active_plus_five_historical(repo, policy, store, db_path):
    orch = RepositoryChangeOrchestrator(policy, store, clock=fake_clock())
    path = write(repo, "a.py", "v0")
    ids = [orch.detect_changes().snapshot_id]
    for index in range(1, 9):
        path.write_text(f"v{index}", encoding="utf-8")
        ids.append(orch.detect_changes().snapshot_id)
    kept = {row[0] for row in query(db_path, "SELECT snapshot_id FROM snapshots")}
    assert len(kept) == RETAINED_HISTORICAL_SNAPSHOTS + 1
    assert kept == set(ids[-(RETAINED_HISTORICAL_SNAPSHOTS + 1) :])
    assert baseline_id(db_path) == ids[-1]
    assert query(db_path, "PRAGMA foreign_key_check") == []


def test_no_automatic_baseline_replacement(repo, orch, policy, store, monkeypatch):
    write(repo, "a.py")
    orch.detect_changes()
    calls: list[int] = []
    real = RepositoryStateStore.replace_baseline

    def spy(self, *args, **kwargs):
        calls.append(1)
        return real(self, *args, **kwargs)

    monkeypatch.setattr(RepositoryStateStore, "replace_baseline", spy)
    write(repo, "b.py")
    orch.detect_changes()
    with pytest.raises(PolicyFingerprintMismatchError):
        RepositoryChangeOrchestrator(
            make_policy(repo, max_file_size_bytes=7), store
        ).detect_changes()
    assert calls == []


def test_invalid_snapshot_is_rejected_by_store(repo, policy, store, db_path):
    write(repo, "a.py")
    with pytest.raises((TypeError, ChangeDetectionError, ValueError)):
        store.commit_baseline("not-a-snapshot", expected_baseline_id=None)
    assert store.load_baseline() is None
    assert snapshot_count(db_path) == 0


# --- Concurrency ------------------------------------------------------------


def _run_threads(workers: list) -> None:
    threads = [threading.Thread(target=w) for w in workers]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
        assert not thread.is_alive()


def test_concurrent_baseline_reads(repo, policy, db_path):
    write(repo, "a.py")
    with RepositoryStateStore(db_path, repo) as seed:
        first = RepositoryChangeOrchestrator(
            policy, seed, clock=fake_clock()
        ).detect_changes()
    results: list[str] = []
    lock = threading.Lock()

    def reader() -> None:
        with RepositoryStateStore(db_path, repo) as own:
            for _ in range(5):
                baseline = own.load_baseline()
                with lock:
                    results.append(baseline.snapshot_id)

    _run_threads([reader, reader, reader])
    assert results == [first.snapshot_id] * 15


def test_two_orchestrators_exactly_one_cas_winner(repo, policy, db_path, monkeypatch):
    write(repo, "a.py")
    with RepositoryStateStore(db_path, repo) as seed:
        RepositoryChangeOrchestrator(policy, seed, clock=fake_clock()).detect_changes()
    write(repo, "b.py")
    barrier = threading.Barrier(2, timeout=30)
    real_collect = collect_snapshot
    attempts: list[int] = []
    outcomes: list[object] = []
    lock = threading.Lock()

    def synchronized(policy_arg, **kwargs):
        result = real_collect(policy_arg, **kwargs)
        with lock:
            attempts.append(1)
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

    _run_threads([worker, worker])
    monkeypatch.undo()
    winners = [o for o in outcomes if isinstance(o, ChangeSet)]
    losers = [o for o in outcomes if isinstance(o, BaselineConflictError)]
    assert len(winners) == 1 and len(losers) == 1
    assert len(attempts) == 2
    assert baseline_id(db_path) == winners[0].snapshot_id
    assert snapshot_count(db_path) == 2
    assert query(db_path, "PRAGMA foreign_key_check") == []
    connection = sqlite3.connect(str(db_path), isolation_level=None, timeout=1)
    try:
        connection.execute("BEGIN EXCLUSIVE")
        connection.execute("ROLLBACK")
    finally:
        connection.close()
