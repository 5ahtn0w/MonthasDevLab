import os
import sys
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest

from monthasdevmind.knowledge import reader as reader_module
from monthasdevmind.knowledge import snapshot as snapshot_module
from monthasdevmind.knowledge.changes import FileFingerprint, IncompleteSnapshotError
from monthasdevmind.knowledge.hashing import fingerprint_file
from monthasdevmind.knowledge.models import FileMetadata
from monthasdevmind.knowledge.policy import (
    AccessDeniedError,
    ConfigurationError,
    ExclusionRule,
    FileAccessPolicy,
    PolicyConfig,
    PolicyDecision,
    ReasonCode,
)
from monthasdevmind.knowledge.policy_fingerprint import policy_fingerprint
from monthasdevmind.knowledge.snapshot import (
    MAX_HASH_ATTEMPTS,
    RepositorySnapshot,
    VerificationMode,
    collect_snapshot,
)

NOW = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)
HASH_A = "a" * 64


def make_policy(root: Path, **options) -> FileAccessPolicy:
    return FileAccessPolicy(PolicyConfig(root=root, **options))


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    return root


def collect(policy: FileAccessPolicy, **kwargs) -> RepositorySnapshot:
    kwargs.setdefault("clock", lambda: NOW)
    return collect_snapshot(policy, **kwargs)


def fp(path: str, content_hash: str = HASH_A, mtime_ns: int = 1) -> FileFingerprint:
    return FileFingerprint(path, content_hash, 1, mtime_ns)


class FakeScanner:
    """Sostituisce RepositoryScanner con metadati e denial controllati."""

    def __init__(self, names=(), denials=()):
        self.names = names
        self._denials = denials
        self.calls = 0

    def __call__(self, repository_path, policy=None):
        self.root = Path(repository_path)
        return self

    @property
    def denials(self):
        return self._denials

    def scan_with_metadata(self):
        self.calls += 1
        return [
            FileMetadata(self.root / name, Path(name), ".py", 1, NOW)
            for name in self.names
        ]


def install_fake(monkeypatch, names=(), denials=()):
    fake = FakeScanner(names, denials)
    monkeypatch.setattr(snapshot_module, "RepositoryScanner", fake)
    return fake


def fake_fingerprinter(path, policy):
    relative = path.relative_to(policy.config.root).as_posix()
    return fp(relative)


# --- Repository reali -----------------------------------------------------


def test_empty_repository(repo):
    snap = collect(make_policy(repo))
    assert snap.files == ()
    assert snap.verification is VerificationMode.VERIFY_ALL
    assert snap.collected_at == NOW


def test_one_file_repository(repo):
    (repo / "a.py").write_bytes(b"print(1)\n")
    snap = collect(make_policy(repo))
    assert [item.relative_path for item in snap.files] == ["a.py"]
    assert snap.files[0].size_bytes == 9
    assert (
        snap.files[0].content_hash
        == fingerprint_file(repo / "a.py", make_policy(repo)).content_hash
    )


def test_multiple_files_sorted_and_posix(repo):
    (repo / "pkg").mkdir()
    (repo / "z.py").write_text("z")
    (repo / "pkg" / "b.py").write_text("b")
    (repo / "a.md").write_text("a")
    snap = collect(make_policy(repo))
    paths = [item.relative_path for item in snap.files]
    assert paths == sorted(paths)
    assert "pkg/b.py" in paths
    assert not any("\\" in path or os.path.isabs(path) for path in paths)


def test_snapshot_id_stable_and_deterministic(repo):
    (repo / "a.py").write_text("a")
    (repo / "b.py").write_text("b")
    policy = make_policy(repo)
    first, second = collect(policy), collect(policy)
    assert first.snapshot_id == second.snapshot_id
    assert first.snapshot_id.startswith("s1:") and len(first.snapshot_id) == 67
    assert first.to_dict() == second.to_dict()


def test_timestamp_excluded_from_snapshot_id(repo):
    (repo / "a.py").write_text("a")
    policy = make_policy(repo)
    first = collect(policy, clock=lambda: NOW)
    later = collect(policy, clock=lambda: NOW + timedelta(days=5))
    assert first.collected_at != later.collected_at
    assert first.snapshot_id == later.snapshot_id


def test_mtime_ns_included_in_snapshot_id(repo):
    target = repo / "a.py"
    target.write_text("a")
    policy = make_policy(repo)
    first = collect(policy)
    stat = target.stat()
    os.utime(target, ns=(stat.st_atime_ns, stat.st_mtime_ns + 10_000_000_000))
    second = collect(policy)
    assert first.files[0].content_hash == second.files[0].content_hash
    assert first.snapshot_id != second.snapshot_id


def test_same_tree_under_different_roots_same_id(tmp_path):
    ids = []
    for name in ("one", "two"):
        root = tmp_path / name
        root.mkdir()
        (root / "a.py").write_text("a")
        os.utime(root / "a.py", ns=(1_000_000_000, 1_000_000_000))
        ids.append(collect(make_policy(root)).snapshot_id)
    assert ids[0] == ids[1]


def test_different_policy_fingerprint_changes_id(repo):
    (repo / "a.py").write_text("a")
    first = collect(make_policy(repo))
    second = collect(make_policy(repo, max_file_size_bytes=2048))
    assert first.policy_fingerprint != second.policy_fingerprint
    assert first.snapshot_id != second.snapshot_id
    assert first.policy_fingerprint == policy_fingerprint(make_policy(repo))


def test_excluded_files_are_omitted_and_not_hashed(repo, monkeypatch):
    (repo / "a.py").write_text("a")
    (repo / ".env").write_text("SECRET=1")
    (repo / "node_modules").mkdir()
    (repo / "node_modules" / "x.js").write_text("x")
    hashed = []

    def spy(path, policy):
        hashed.append(path.name)
        return fingerprint_file(path, policy)

    snap = collect(make_policy(repo), fingerprinter=spy)
    assert [item.relative_path for item in snap.files] == ["a.py"]
    assert hashed == ["a.py"]


def test_newly_excluded_file_leaves_snapshot_without_error(repo):
    (repo / "a.py").write_text("a")
    (repo / "b.py").write_text("b")
    before = collect(make_policy(repo))
    rule = ExclusionRule("b.py")
    after = collect(make_policy(repo, extra_rules=(rule,)))
    assert [i.relative_path for i in before.files] == ["a.py", "b.py"]
    assert [i.relative_path for i in after.files] == ["a.py"]
    assert before.policy_fingerprint != after.policy_fingerprint


def test_oversized_file_excluded_and_never_hashed(repo):
    (repo / "big.py").write_bytes(b"x" * 100)
    (repo / "ok.py").write_bytes(b"x")
    calls = []

    def spy(path, policy):
        calls.append(path.name)
        return fingerprint_file(path, policy)

    snap = collect(make_policy(repo, max_file_size_bytes=10), fingerprinter=spy)
    assert [i.relative_path for i in snap.files] == ["ok.py"]
    assert calls == ["ok.py"]


def test_no_legacy_content_reader(repo, monkeypatch):
    (repo / "a.py").write_text("a")

    def forbidden(*args, **kwargs):
        raise AssertionError("ContentReader legacy non deve essere usato")

    monkeypatch.setattr(reader_module.ContentReader, "read", forbidden)
    assert len(collect(make_policy(repo)).files) == 1


def test_contents_never_in_serialization(repo):
    (repo / "a.py").write_text("TOP_SECRET_CONTENT")
    text = str(collect(make_policy(repo)).to_dict())
    assert "TOP_SECRET_CONTENT" not in text
    assert str(repo) not in text


def test_internal_failures_do_not_leak_paths(repo):
    (repo / "a.py").write_text("a")

    def boom(path, policy):
        raise PermissionError(str(path))

    with pytest.raises(IncompleteSnapshotError) as info:
        collect(make_policy(repo), fingerprinter=boom)
    assert str(repo) not in str(info.value)


# --- Errori e retry (A2, Q2) ----------------------------------------------


@pytest.mark.parametrize(
    "error",
    [
        PermissionError("denied"),
        FileNotFoundError("gone"),
        OSError("io"),
        AccessDeniedError(PolicyDecision(False, ReasonCode.SENSITIVE_FILE)),
        ValueError("outside"),
    ],
)
def test_non_retryable_failures_single_attempt_without_leaky_chaining(repo, error):
    (repo / "a.py").write_text("a")
    calls = []

    def failing(path, policy):
        calls.append(path)
        raise error

    with pytest.raises(IncompleteSnapshotError) as info:
        collect(make_policy(repo), fingerprinter=failing)
    assert len(calls) == 1
    # 5C-1: la causa originale puo' contenere percorsi assoluti, quindi non si concatena.
    assert info.value.__cause__ is None
    assert info.value.__context__ is None
    assert "durante la raccolta" in str(info.value)


def test_missing_file_during_hashing(repo):
    (repo / "a.py").write_text("a")

    def vanish(path, policy):
        path.unlink()
        return fingerprint_file(path, policy)

    with pytest.raises(IncompleteSnapshotError) as info:
        collect(make_policy(repo), fingerprinter=vanish)
    assert info.value.__cause__ is None
    assert info.value.__context__ is None


def test_unstable_twice_then_stable(repo):
    (repo / "a.py").write_text("a")
    calls = []

    def flaky(path, policy):
        calls.append(path)
        if len(calls) < 3:
            raise IncompleteSnapshotError("instabile")
        return fingerprint_file(path, policy)

    snap = collect(make_policy(repo), fingerprinter=flaky)
    assert len(calls) == 3
    assert len(snap.files) == 1


def test_retry_exhaustion_no_sleep_and_exact_attempts(repo, monkeypatch):
    (repo / "a.py").write_text("a")
    calls = []
    monkeypatch.setattr(
        "time.sleep", lambda *_: (_ for _ in ()).throw(AssertionError("sleep"))
    )

    def unstable(path, policy):
        calls.append(path)
        raise IncompleteSnapshotError("instabile")

    with pytest.raises(IncompleteSnapshotError):
        collect(make_policy(repo), fingerprinter=unstable)
    assert len(calls) == MAX_HASH_ATTEMPTS == 3


def test_file_changing_during_hashing_real_fingerprinter(repo, monkeypatch):
    from monthasdevmind.knowledge.protected_io import ProtectedBinaryFile

    (repo / "a.py").write_bytes(b"x" * 100)
    monkeypatch.setattr(ProtectedBinaryFile, "is_unchanged", lambda self: False)
    with pytest.raises(IncompleteSnapshotError):
        collect(make_policy(repo))


def test_no_retry_of_entire_snapshot(repo, monkeypatch):
    (repo / "a.py").write_text("a")
    fake = install_fake(monkeypatch, names=("a.py",))

    def unstable(path, policy):
        raise IncompleteSnapshotError("instabile")

    with pytest.raises(IncompleteSnapshotError):
        collect(make_policy(repo), fingerprinter=unstable)
    assert fake.calls == 1


@pytest.mark.parametrize("bad", [0, 4, -1])
def test_max_attempts_out_of_range(repo, bad):
    with pytest.raises(ValueError):
        collect(make_policy(repo), max_attempts=bad)


@pytest.mark.parametrize("bad", [True, 1.5, "3"])
def test_max_attempts_wrong_type(repo, bad):
    with pytest.raises(TypeError):
        collect(make_policy(repo), max_attempts=bad)


def test_max_attempts_one_means_single_try(repo):
    (repo / "a.py").write_text("a")
    calls = []

    def unstable(path, policy):
        calls.append(path)
        raise IncompleteSnapshotError("instabile")

    with pytest.raises(IncompleteSnapshotError):
        collect(make_policy(repo), fingerprinter=unstable, max_attempts=1)
    assert len(calls) == 1


# --- Denial dello scanner (Q3, Q9) -----------------------------------------


@pytest.mark.parametrize(
    "code",
    [
        ReasonCode.PERMISSION_DENIED,
        ReasonCode.IO_ERROR,
        ReasonCode.NOT_FOUND,
        ReasonCode.NOT_A_DIRECTORY,
        ReasonCode.INVALID_PATH,
        ReasonCode.INVALID_METADATA,
        "io_error",
        "permission_denied",
    ],
)
def test_failure_denials_make_snapshot_incomplete(repo, monkeypatch, code):
    denial = (repo / "x.py", PolicyDecision(False, code, "detail-con-percorso"))
    install_fake(monkeypatch, names=("a.py",), denials=(denial,))
    with pytest.raises(IncompleteSnapshotError) as info:
        collect(make_policy(repo), fingerprinter=fake_fingerprinter)
    assert str(repo) not in str(info.value)
    assert "detail-con-percorso" not in str(info.value)


@pytest.mark.parametrize(
    "code",
    [
        ReasonCode.SENSITIVE_FILE,
        ReasonCode.USER_RULE,
        ReasonCode.TOO_LARGE,
        ReasonCode.BINARY_EXTENSION,
        ReasonCode.EXCLUDED_DIRECTORY,
        ReasonCode.SYMLINK_EXTERNAL,
        "custom_reason",
    ],
)
def test_policy_exclusions_are_not_failures(repo, monkeypatch, code):
    denial = (repo / "x.py", PolicyDecision(False, code))
    install_fake(monkeypatch, names=("a.py",), denials=(denial,))
    snap = collect(make_policy(repo), fingerprinter=fake_fingerprinter)
    assert [i.relative_path for i in snap.files] == ["a.py"]


def test_real_unreadable_user_rule_reason_io_error_fails_closed(repo):
    (repo / "a.py").write_text("a")
    rule = ExclusionRule("a.py", reason_code="io_error")
    with pytest.raises(IncompleteSnapshotError):
        collect(make_policy(repo, extra_rules=(rule,)))


# --- Verification mode (Q7) -------------------------------------------------


def test_optimized_raises_before_any_filesystem_access(repo, monkeypatch):
    fake = install_fake(monkeypatch, names=("a.py",))
    called = []
    with pytest.raises(NotImplementedError):
        collect(
            make_policy(repo),
            verification=VerificationMode.OPTIMIZED,
            fingerprinter=lambda *a: called.append(a),
        )
    assert fake.calls == 0 and called == []


@pytest.mark.parametrize("bad", ["verify_all", None, 1])
def test_collect_rejects_non_enum_verification(repo, bad):
    with pytest.raises(TypeError):
        collect(make_policy(repo), verification=bad)


def test_collect_rejects_non_policy():
    with pytest.raises(TypeError):
        collect_snapshot(object())


def test_verification_mode_values():
    assert {m.name for m in VerificationMode} == {"VERIFY_ALL", "OPTIMIZED"}


def test_constructor_rejects_optimized_and_invalid_values():
    good = RepositorySnapshot.build(
        files=[], policy_fingerprint="p1:" + "0" * 64, collected_at=NOW
    )
    base = {**good.to_dict()}
    with pytest.raises(ValueError):
        RepositorySnapshot.from_dict({**base, "verification": "optimized"})
    with pytest.raises(ValueError):
        RepositorySnapshot.from_dict({**base, "verification": "bogus"})
    with pytest.raises(TypeError):
        RepositorySnapshot.build(
            files=[],
            policy_fingerprint="p1:" + "0" * 64,
            verification=3,
            collected_at=NOW,
        )
    with pytest.raises(ValueError):
        RepositorySnapshot.build(
            files=[],
            policy_fingerprint="p1:" + "0" * 64,
            verification=VerificationMode.OPTIMIZED,
            collected_at=NOW,
        )


# --- Root (Q11) -------------------------------------------------------------


def test_relative_root_rejected_without_filesystem_access(repo, monkeypatch):
    monkeypatch.chdir(repo)
    policy = make_policy(Path("."))
    fake = install_fake(monkeypatch)
    with pytest.raises(ConfigurationError) as info:
        collect(policy)
    assert fake.calls == 0
    assert str(repo) not in str(info.value)


def test_fingerprinter_receives_absolute_paths_under_root(repo):
    (repo / "a.py").write_text("a")
    seen = []

    def spy(path, policy):
        seen.append(path)
        return fingerprint_file(path, policy)

    collect(make_policy(repo), fingerprinter=spy)
    assert seen == [repo / "a.py"] and seen[0].is_absolute()


def test_symlinked_root_is_supported(tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    (real / "a.py").write_text("a")
    link = tmp_path / "link"
    try:
        link.symlink_to(real, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlink non supportati su questo filesystem")
    snap = collect(make_policy(link))
    assert [i.relative_path for i in snap.files] == ["a.py"]


# --- Collisioni (Q5) ---------------------------------------------------------


def test_duplicate_paths_rejected(repo, monkeypatch):
    install_fake(monkeypatch, names=("a.py", "a.py"))
    with pytest.raises(IncompleteSnapshotError):
        collect(
            make_policy(repo, case_sensitive=True), fingerprinter=fake_fingerprinter
        )


def test_case_collision_incomplete_when_case_insensitive(repo, monkeypatch):
    install_fake(monkeypatch, names=("A.py", "a.py"))
    with pytest.raises(IncompleteSnapshotError):
        collect(
            make_policy(repo, case_sensitive=False), fingerprinter=fake_fingerprinter
        )


def test_case_variants_allowed_when_case_sensitive(repo, monkeypatch):
    install_fake(monkeypatch, names=("A.py", "a.py"))
    snap = collect(
        make_policy(repo, case_sensitive=True), fingerprinter=fake_fingerprinter
    )
    assert [i.relative_path for i in snap.files] == ["A.py", "a.py"]


def test_nfc_nfd_collision_when_case_insensitive(repo, monkeypatch):
    install_fake(monkeypatch, names=("\u00e9.py", "e\u0301.py"))
    with pytest.raises(IncompleteSnapshotError):
        collect(
            make_policy(repo, case_sensitive=False), fingerprinter=fake_fingerprinter
        )


def test_nfc_nfd_distinct_when_case_sensitive(repo, monkeypatch):
    install_fake(monkeypatch, names=("\u00e9.py", "e\u0301.py"))
    snap = collect(
        make_policy(repo, case_sensitive=True), fingerprinter=fake_fingerprinter
    )
    assert len(snap.files) == 2


def test_unicode_filename_real_file(repo):
    (repo / "caff\u00e8.py").write_text("a", encoding="utf-8")
    snap = collect(make_policy(repo))
    assert snap.files[0].relative_path == "caff\u00e8.py"


@pytest.mark.skipif(sys.platform != "linux", reason="filesystem case-sensitive")
def test_real_case_variants_on_linux(repo):
    (repo / "A.py").write_text("a")
    (repo / "a.py").write_text("b")
    with pytest.raises(IncompleteSnapshotError):
        collect(make_policy(repo, case_sensitive=False))
    assert len(collect(make_policy(repo, case_sensitive=True)).files) == 2


# --- Symlink ------------------------------------------------------------------


def test_external_symlink_not_hashed(repo, tmp_path):
    outside = tmp_path / "outside.py"
    outside.write_text("secret")
    try:
        (repo / "link.py").symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("symlink non supportati su questo filesystem")
    (repo / "a.py").write_text("a")
    snap = collect(make_policy(repo))
    assert [i.relative_path for i in snap.files] == ["a.py"]


# --- Stabilita' di configurazione e modello ----------------------------------


def test_policy_fingerprint_change_during_collection_is_incomplete(repo, monkeypatch):
    (repo / "a.py").write_text("a")
    policy = make_policy(repo)

    def mutate(path, pol):
        monkeypatch.setattr(
            snapshot_module.RepositoryScanner,
            "SUPPORTED_EXTENSIONS",
            frozenset({".py", ".txt"}),
        )
        return fingerprint_file(path, pol)

    with pytest.raises(IncompleteSnapshotError):
        collect(policy, fingerprinter=mutate)


def test_snapshot_model_round_trip_and_invariants():
    snap = RepositorySnapshot.build(
        files=[fp("b.py"), fp("a.py")],
        policy_fingerprint="p1:" + "1" * 64,
        collected_at=datetime(2026, 1, 1, 12, tzinfo=timezone(timedelta(hours=2))),
    )
    assert [i.relative_path for i in snap.files] == ["a.py", "b.py"]
    assert snap.collected_at == datetime(2026, 1, 1, 10, tzinfo=UTC)
    assert RepositorySnapshot.from_dict(snap.to_dict()) == snap
    assert snap.to_dict()["collected_at"].endswith("+00:00")
    assert "root" not in snap.to_dict()


def test_snapshot_model_rejects_invalid_data():
    good = RepositorySnapshot.build(
        files=[fp("a.py")], policy_fingerprint="p1:" + "1" * 64, collected_at=NOW
    ).to_dict()
    with pytest.raises(ValueError):
        RepositorySnapshot.from_dict({**good, "snapshot_id": "s1:" + "0" * 64})
    with pytest.raises(ValueError):
        RepositorySnapshot.from_dict({**good, "policy_fingerprint": "bad"})
    with pytest.raises(ValueError):
        RepositorySnapshot.from_dict({**good, "collected_at": "2026-01-01T00:00:00"})
    with pytest.raises(ValueError):
        RepositorySnapshot.from_dict({**good, "schema_version": 99})
    with pytest.raises(ValueError):
        RepositorySnapshot.from_dict(
            {**good, "files": [fp("b.py").to_dict(), fp("a.py").to_dict()]}
        )
    with pytest.raises(ValueError):
        RepositorySnapshot.from_dict(
            {**good, "files": [fp("a.py").to_dict(), fp("a.py").to_dict()]}
        )


def test_snapshot_is_immutable():
    snap = RepositorySnapshot.build(
        files=[], policy_fingerprint="p1:" + "1" * 64, collected_at=NOW
    )
    with pytest.raises(AttributeError):
        snap.snapshot_id = "x"


def test_naive_collected_at_rejected():
    with pytest.raises(ValueError):
        RepositorySnapshot.build(
            files=[],
            policy_fingerprint="p1:" + "1" * 64,
            collected_at=datetime(2026, 1, 1),
        )
