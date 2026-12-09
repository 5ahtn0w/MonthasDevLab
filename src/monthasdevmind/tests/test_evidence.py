import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

from monthasdevmind.knowledge import evidence as evidence_module
from monthasdevmind.knowledge.changes import (
    FileFingerprint,
    IncompleteSnapshotError,
    PolicyFingerprintMismatchError,
)
from monthasdevmind.knowledge.comparison import compare_snapshots
from monthasdevmind.knowledge.evidence import ChangeEvidence, collect_change_evidence
from monthasdevmind.knowledge.policy import (
    ExclusionRule,
    FileAccessPolicy,
    PolicyConfig,
)
from monthasdevmind.knowledge.policy_fingerprint import policy_fingerprint
from monthasdevmind.knowledge.snapshot import RepositorySnapshot, collect_snapshot

NOW = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)
HASH_A = "a" * 64


def make_policy(root: Path, **options) -> FileAccessPolicy:
    return FileAccessPolicy(PolicyConfig(root=root, **options))


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    return root


def write(root: Path, name: str, text: str = "x = 1\n") -> Path:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def collect(policy: FileAccessPolicy) -> RepositorySnapshot:
    return collect_snapshot(policy, clock=lambda: NOW)


def crafted(policy: FileAccessPolicy, *paths: str) -> RepositorySnapshot:
    files = [FileFingerprint(p, HASH_A, 1, 1) for p in paths]
    return RepositorySnapshot.build(
        files=files,
        policy_fingerprint=policy_fingerprint(policy),
        collected_at=NOW,
    )


def symlink_or_skip(link: Path, target: Path, *, directory: bool = False) -> None:
    try:
        link.symlink_to(target, target_is_directory=directory)
    except (OSError, NotImplementedError):
        pytest.skip("creazione di symlink non consentita su questa piattaforma")


def test_file_genuinely_deleted_and_end_to_end_compare(repo):
    write(repo, "keep.py")
    write(repo, "gone.py")
    policy = make_policy(repo)
    previous = collect(policy)
    (repo / "gone.py").unlink()
    current = collect(policy)

    evidence = collect_change_evidence(previous, current, policy)
    assert evidence.verified_absent == frozenset({"gone.py"})
    assert dict(evidence.exclusions) == {}

    result = compare_snapshots(
        previous,
        current,
        exclusions=evidence.exclusions,
        verified_absent=evidence.verified_absent,
    )
    assert result.deleted == ("gone.py",)
    assert result.unchanged == ("keep.py",)


def test_newly_excluded_preserves_f004_reason(repo):
    write(repo, "keep.py")
    write(repo, "grow.py", "x")
    policy = make_policy(repo, max_file_size_bytes=100)
    previous = collect(policy)
    write(repo, "grow.py", "x" * 500)
    current = collect(policy)

    evidence = collect_change_evidence(previous, current, policy)
    assert dict(evidence.exclusions) == {"grow.py": "too_large"}
    assert evidence.verified_absent == frozenset()

    result = compare_snapshots(
        previous,
        current,
        exclusions=evidence.exclusions,
        verified_absent=evidence.verified_absent,
    )
    assert [(e.relative_path, e.reason) for e in result.newly_excluded] == [
        ("grow.py", "too_large")
    ]
    assert result.deleted == ()


def test_user_rule_reason_for_unknown_code(repo):
    write(repo, "a.py")
    base = make_policy(repo)
    previous = crafted(base, "a.py")
    policy = make_policy(
        repo,
        extra_rules=(ExclusionRule("a.py", reason_code="custom_company_rule"),),
    )
    previous = crafted(policy, "a.py")
    evidence = collect_change_evidence(previous, crafted(policy), policy)
    assert dict(evidence.exclusions) == {"a.py": "user_rule"}


@pytest.mark.parametrize("code", ["io_error", "permission_denied", "not_found"])
def test_user_defined_failure_codes_fail_closed(repo, code):
    write(repo, "a.py")
    policy = make_policy(repo, extra_rules=(ExclusionRule("a.py", reason_code=code),))
    previous = crafted(policy, "a.py")
    with pytest.raises(IncompleteSnapshotError):
        collect_change_evidence(previous, crafted(policy), policy)


def test_file_still_present_and_eligible_but_missing_from_current_fails_closed(repo):
    write(repo, "a.py")
    policy = make_policy(repo)
    previous = collect(policy)
    with pytest.raises(IncompleteSnapshotError):
        collect_change_evidence(previous, crafted(policy), policy)


def test_empty_snapshots_and_bootstrap(repo):
    policy = make_policy(repo)
    empty = crafted(policy)
    evidence = collect_change_evidence(empty, empty, policy)
    assert evidence.verified_absent == frozenset() and dict(evidence.exclusions) == {}
    evidence = collect_change_evidence(None, crafted(policy, "a.py"), policy)
    assert evidence.verified_absent == frozenset() and dict(evidence.exclusions) == {}


def test_empty_current_marks_all_missing_files_absent(repo):
    policy = make_policy(repo)
    previous = crafted(policy, "a.py", "b/c.py")
    evidence = collect_change_evidence(previous, crafted(policy), policy)
    assert evidence.verified_absent == frozenset({"a.py", "b/c.py"})


def test_invalid_paths_are_rejected_without_normalization(repo):
    policy = make_policy(repo)
    with pytest.raises(ValueError):
        FileFingerprint("../outside.py", HASH_A, 1, 1)
    non_nfc = crafted(policy, "e\u0301.py")
    with pytest.raises(IncompleteSnapshotError):
        collect_change_evidence(non_nfc, crafted(policy), policy)


def test_permission_error_is_never_deletion(repo, monkeypatch):
    write(repo, "a.py")
    policy = make_policy(repo)
    previous = collect(policy)
    real = os.lstat

    def fake(path, *args, **kwargs):
        if Path(path).name == "a.py":
            raise PermissionError("secret-location")
        return real(path, *args, **kwargs)

    monkeypatch.setattr(evidence_module.os, "lstat", fake)
    with pytest.raises(IncompleteSnapshotError) as info:
        collect_change_evidence(previous, crafted(policy), policy)
    assert "secret-location" not in str(info.value)
    assert "a.py" not in str(info.value)
    assert str(repo) not in str(info.value)


def test_generic_os_error_is_never_deletion(repo, monkeypatch):
    write(repo, "a.py")
    policy = make_policy(repo)
    previous = collect(policy)
    real = os.lstat

    def fake(path, *args, **kwargs):
        if Path(path).name == "a.py":
            raise OSError(5, "boom")
        return real(path, *args, **kwargs)

    monkeypatch.setattr(evidence_module.os, "lstat", fake)
    with pytest.raises(IncompleteSnapshotError):
        collect_change_evidence(previous, crafted(policy), policy)


def test_inaccessible_parent_directory_fails_closed(repo, monkeypatch):
    write(repo, "sub/a.py")
    policy = make_policy(repo)
    previous = collect(policy)
    real = os.lstat

    def fake(path, *args, **kwargs):
        if Path(path).name == "sub":
            raise PermissionError("denied")
        return real(path, *args, **kwargs)

    monkeypatch.setattr(evidence_module.os, "lstat", fake)
    with pytest.raises(IncompleteSnapshotError):
        collect_change_evidence(previous, crafted(policy), policy)


def test_excluded_parent_directory_is_not_a_deletion(repo):
    policy = make_policy(repo)
    previous = crafted(policy, "node_modules/x.js")
    with pytest.raises(IncompleteSnapshotError):
        collect_change_evidence(previous, crafted(policy), policy)


def test_removed_root_does_not_produce_false_deletions(repo):
    write(repo, "a.py")
    policy = make_policy(repo)
    previous = collect(policy)
    (repo / "a.py").unlink()
    repo.rmdir()
    with pytest.raises(IncompleteSnapshotError):
        collect_change_evidence(previous, crafted(policy), policy)


def test_directory_removed_or_replaced_by_file_is_absent(repo):
    write(repo, "d/x.py")
    write(repo, "e/y.py")
    policy = make_policy(repo)
    previous = collect(policy)
    (repo / "d" / "x.py").unlink()
    (repo / "d").rmdir()
    (repo / "e" / "y.py").unlink()
    (repo / "e").rmdir()
    (repo / "e").write_text("now a file", encoding="utf-8")
    evidence = collect_change_evidence(previous, collect(policy), policy)
    assert evidence.verified_absent == frozenset({"d/x.py", "e/y.py"})


def test_path_replaced_by_directory_is_exclusion_not_deletion(repo):
    write(repo, "a.py")
    policy = make_policy(repo)
    previous = collect(policy)
    (repo / "a.py").unlink()
    (repo / "a.py").mkdir()
    evidence = collect_change_evidence(previous, crafted(policy), policy)
    assert dict(evidence.exclusions) == {"a.py": "not_regular_file"}
    assert evidence.verified_absent == frozenset()


def test_broken_symlink_is_exclusion_not_deletion(repo, tmp_path):
    write(repo, "a.py")
    policy = make_policy(repo)
    previous = collect(policy)
    (repo / "a.py").unlink()
    symlink_or_skip(repo / "a.py", tmp_path / "does-not-exist.py")
    evidence = collect_change_evidence(previous, crafted(policy), policy)
    assert dict(evidence.exclusions) == {"a.py": "broken_symlink"}
    assert evidence.verified_absent == frozenset()


def test_external_symlink_is_exclusion_not_deletion(repo, tmp_path):
    write(repo, "a.py")
    outside = write(tmp_path, "outside.py")
    policy = make_policy(repo)
    previous = collect(policy)
    (repo / "a.py").unlink()
    symlink_or_skip(repo / "a.py", outside)
    evidence = collect_change_evidence(previous, crafted(policy), policy)
    assert evidence.verified_absent == frozenset()
    assert dict(evidence.exclusions)["a.py"] in {"symlink_denied", "symlink_external"}


def test_symlinked_parent_directory_is_not_followed(repo, tmp_path):
    write(repo, "d/x.py")
    outside = tmp_path / "outside"
    write(outside, "x.py")
    policy = make_policy(repo)
    previous = collect(policy)
    (repo / "d" / "x.py").unlink()
    (repo / "d").rmdir()
    symlink_or_skip(repo / "d", outside, directory=True)
    evidence = collect_change_evidence(previous, crafted(policy), policy)
    assert evidence.verified_absent == frozenset()
    assert dict(evidence.exclusions)["d/x.py"] in {"symlink_denied", "symlink_external"}


@pytest.mark.skipif(
    sys.platform != "win32", reason="le junction di directory sono solo Windows"
)
def test_windows_junction_parent_is_not_followed(repo, tmp_path):
    write(repo, "d/x.py")
    outside = tmp_path / "outside"
    write(outside, "x.py")
    policy = make_policy(repo)
    previous = collect(policy)
    (repo / "d" / "x.py").unlink()
    (repo / "d").rmdir()
    completed = subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(repo / "d"), str(outside)],
        check=False,
        capture_output=True,
    )
    if completed.returncode != 0:
        pytest.skip("creazione della junction non riuscita")
    evidence = collect_change_evidence(previous, crafted(policy), policy)
    assert evidence.verified_absent == frozenset()
    assert "d/x.py" in evidence.exclusions


def test_concurrent_reappearance_after_lstat_fails_closed(repo, monkeypatch):
    write(repo, "a.py")
    policy = make_policy(repo)
    previous = collect(policy)
    (repo / "a.py").unlink()
    original = policy.evaluate_path

    def racing(path):
        write(repo, "a.py")
        return original(path)

    monkeypatch.setattr(policy, "evaluate_path", racing)
    with pytest.raises(IncompleteSnapshotError):
        collect_change_evidence(previous, crafted(policy), policy)


def test_policy_mismatch_is_rejected(repo):
    policy = make_policy(repo)
    other = make_policy(repo, max_file_size_bytes=123)
    previous = crafted(policy, "a.py")
    with pytest.raises(PolicyFingerprintMismatchError):
        collect_change_evidence(previous, crafted(policy), other)


def test_invalid_argument_types(repo):
    policy = make_policy(repo)
    snap = crafted(policy)
    with pytest.raises(TypeError):
        collect_change_evidence(object(), snap, policy)
    with pytest.raises(TypeError):
        collect_change_evidence(snap, object(), policy)
    with pytest.raises(TypeError):
        collect_change_evidence(snap, snap, object())


def test_evidence_model_rejects_overlap_and_is_immutable():
    with pytest.raises(ValueError):
        ChangeEvidence(frozenset({"a.py"}), {"a.py": "too_large"})
    evidence = ChangeEvidence(frozenset({"a.py"}), {"z.py": "x", "b.py": "y"})
    assert list(evidence.exclusions) == ["b.py", "z.py"]
    with pytest.raises(TypeError):
        evidence.exclusions["c.py"] = "z"
    with pytest.raises(AttributeError):
        evidence.verified_absent = frozenset()


def test_no_evidence_outside_previous_or_for_current_files(repo):
    write(repo, "keep.py")
    write(repo, "gone.py")
    policy = make_policy(repo)
    previous = collect(policy)
    (repo / "gone.py").unlink()
    current = collect(policy)
    evidence = collect_change_evidence(previous, current, policy)
    previous_paths = {f.relative_path for f in previous.files}
    current_paths = {f.relative_path for f in current.files}
    covered = set(evidence.verified_absent) | set(evidence.exclusions)
    assert covered <= previous_paths
    assert not covered & current_paths


def test_deterministic_ordering(repo):
    policy = make_policy(repo)
    names = ["z.py", "a.py", "m/b.py", "m/a.py"]
    previous = crafted(policy, *names)
    first = collect_change_evidence(previous, crafted(policy), policy)
    second = collect_change_evidence(previous, crafted(policy), policy)
    assert first == second
    assert sorted(first.verified_absent) == sorted(names)


def test_no_content_read_and_no_repository_modification(repo, monkeypatch):
    write(repo, "keep.py")
    write(repo, "gone.py")
    write(repo, "grow.py", "x")
    policy = make_policy(repo, max_file_size_bytes=100)
    previous = collect(policy)
    (repo / "gone.py").unlink()
    write(repo, "grow.py", "x" * 500)
    current = collect(policy)

    def listing():
        return {
            str(p.relative_to(repo)): (p.stat().st_size, p.stat().st_mtime_ns)
            for p in repo.rglob("*")
        }

    before = listing()

    def forbidden(*args, **kwargs):
        raise AssertionError("lettura o apertura di file vietata")

    monkeypatch.setattr("builtins.open", forbidden)
    monkeypatch.setattr(os, "open", forbidden)
    monkeypatch.setattr(Path, "open", forbidden)
    monkeypatch.setattr(Path, "read_bytes", forbidden)
    monkeypatch.setattr(Path, "read_text", forbidden)
    monkeypatch.setattr(Path, "write_text", forbidden)
    monkeypatch.setattr(Path, "unlink", forbidden)
    evidence = collect_change_evidence(previous, current, policy)
    monkeypatch.undo()

    assert evidence.verified_absent == frozenset({"gone.py"})
    assert listing() == before


def _exception_chain(error: BaseException) -> list[BaseException]:
    seen: list[BaseException] = []
    pending: list[BaseException | None] = [error]
    while pending:
        item = pending.pop()
        if item is None or item in seen:
            continue
        seen.append(item)
        pending.extend([item.__cause__, item.__context__])
    return seen


def _assert_no_sensitive_leak(error: BaseException, repo: Path) -> None:
    import traceback

    forbidden = (str(repo), "secret-dir", "secret.py", "AppData")
    rendered = "".join(traceback.format_exception(error))
    for item in _exception_chain(error):
        text = f"{item!s} {item!r} {getattr(item, 'filename', None)!r}"
        text += f" {getattr(item, 'filename2', None)!r}"
        for token in forbidden:
            assert token not in text
    for token in forbidden:
        assert token not in rendered


@pytest.mark.parametrize(
    "factory",
    [
        lambda path: PermissionError(13, "denied", str(path)),
        lambda path: OSError(5, "boom", str(path)),
    ],
)
def test_lstat_failures_do_not_leak_paths_through_exception_chain(
    repo, monkeypatch, factory
):
    write(repo, "secret-dir/secret.py")
    policy = make_policy(repo)
    previous = collect(policy)
    real = os.lstat

    def fake(path, *args, **kwargs):
        if Path(path).name == "secret.py":
            raise factory(path)
        return real(path, *args, **kwargs)

    monkeypatch.setattr(evidence_module.os, "lstat", fake)
    with pytest.raises(IncompleteSnapshotError) as info:
        collect_change_evidence(previous, crafted(policy), policy)

    assert "lstat:" in str(info.value) or "lstat=" in str(info.value)
    _assert_no_sensitive_leak(info.value, repo)


def test_root_os_error_does_not_leak_paths_through_exception_chain(repo, monkeypatch):
    write(repo, "secret-dir/secret.py")
    policy = make_policy(repo)
    previous = collect(policy)
    real_stat = os.stat

    def fake(path, *args, **kwargs):
        if Path(path) == repo:
            raise PermissionError(13, "denied", str(path))
        return real_stat(path, *args, **kwargs)

    monkeypatch.setattr(evidence_module.os, "stat", fake)
    with pytest.raises(IncompleteSnapshotError) as info:
        collect_change_evidence(previous, crafted(policy), policy)

    assert "PermissionError" in str(info.value)
    _assert_no_sensitive_leak(info.value, repo)


def test_no_partial_evidence_when_one_candidate_is_unverifiable(repo, monkeypatch):
    write(repo, "gone.py")
    write(repo, "secret-dir/secret.py")
    policy = make_policy(repo)
    previous = collect(policy)
    (repo / "gone.py").unlink()
    real = os.lstat

    def fake(path, *args, **kwargs):
        if Path(path).name == "secret.py":
            raise PermissionError(13, "denied", str(path))
        return real(path, *args, **kwargs)

    monkeypatch.setattr(evidence_module.os, "lstat", fake)
    with pytest.raises(IncompleteSnapshotError) as info:
        collect_change_evidence(previous, crafted(policy), policy)

    assert "lstat=1" in str(info.value)
    _assert_no_sensitive_leak(info.value, repo)
