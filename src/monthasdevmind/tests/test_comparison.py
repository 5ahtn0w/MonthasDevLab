import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

from monthasdevmind.knowledge import changes as changes_module
from monthasdevmind.knowledge import snapshot as snapshot_module
from monthasdevmind.knowledge.changes import (
    ChangeSet,
    ExcludedFile,
    FileFingerprint,
    IncompleteSnapshotError,
    PolicyFingerprintMismatchError,
    VerificationMode,
)
from monthasdevmind.knowledge.comparison import compare_snapshots
from monthasdevmind.knowledge.policy import ReasonCode
from monthasdevmind.knowledge.snapshot import RepositorySnapshot

NOW = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)
POLICY = "p1:" + "0" * 64
OTHER_POLICY = "p1:" + "1" * 64
H1, H2, H3 = "a" * 64, "b" * 64, "c" * 64


def fp(path: str, content_hash: str = H1, size: int = 1, mtime: int = 1):
    return FileFingerprint(path, content_hash, size, mtime)


def snap(*files: FileFingerprint, policy: str = POLICY) -> RepositorySnapshot:
    return RepositorySnapshot.build(
        files=files, policy_fingerprint=policy, collected_at=NOW
    )


def test_bootstrap_returns_empty_changeset():
    current = snap(fp("a.py"), fp("b.py"))
    result = compare_snapshots(None, current)
    assert result.is_bootstrap
    assert result.previous_snapshot_id is None
    assert result.snapshot_id == current.snapshot_id
    assert not (result.added or result.modified or result.deleted or result.unchanged)
    assert result.newly_excluded == ()
    assert result.verification_mode is VerificationMode.VERIFY_ALL


def test_empty_snapshots():
    result = compare_snapshots(snap(), snap())
    assert result.to_dict()["added"] == []
    assert not result.has_changes


def test_added_modified_unchanged_classification():
    previous = snap(fp("keep.py"), fp("mod.py", H1))
    current = snap(fp("keep.py"), fp("mod.py", H2), fp("new.py"))
    result = compare_snapshots(previous, current)
    assert result.added == ("new.py",)
    assert result.modified == ("mod.py",)
    assert result.unchanged == ("keep.py",)
    assert result.deleted == ()
    assert result.previous_snapshot_id == previous.snapshot_id
    assert result.snapshot_id == current.snapshot_id


def test_same_content_different_mtime_is_unchanged():
    result = compare_snapshots(snap(fp("a.py", mtime=1)), snap(fp("a.py", mtime=999)))
    assert result.unchanged == ("a.py",)
    assert not result.modified


def test_different_content_same_size_is_modified():
    result = compare_snapshots(
        snap(fp("a.py", H1, size=5)), snap(fp("a.py", H2, size=5))
    )
    assert result.modified == ("a.py",)


def test_deleted_with_verified_absence():
    result = compare_snapshots(
        snap(fp("a.py"), fp("gone.py")),
        snap(fp("a.py")),
        verified_absent={"gone.py"},
    )
    assert result.deleted == ("gone.py",)
    assert result.newly_excluded == ()
    assert result.has_changes


def test_missing_evidence_fails_closed_without_paths():
    with pytest.raises(IncompleteSnapshotError) as info:
        compare_snapshots(snap(fp("secret/gone.py")), snap())
    assert "gone.py" not in str(info.value)


def test_newly_excluded_with_f004_reason_preserved():
    result = compare_snapshots(
        snap(fp("a.py"), fp("big.bin")),
        snap(fp("a.py")),
        exclusions={"big.bin": "too_large"},
    )
    assert result.newly_excluded == (ExcludedFile("big.bin", "too_large"),)
    assert result.deleted == ()


def test_unknown_exclusion_reason_becomes_user_rule():
    result = compare_snapshots(
        snap(fp("a.py")), snap(), exclusions={"a.py": "custom_company_rule"}
    )
    assert result.newly_excluded[0].reason == "user_rule"


@pytest.mark.parametrize(
    "reason",
    [
        "permission_denied",
        "io_error",
        "not_found",
        "not_a_directory",
        "invalid_path",
        "invalid_metadata",
        "allowed",
    ],
)
def test_failure_reasons_are_never_exclusions(reason):
    with pytest.raises(IncompleteSnapshotError):
        compare_snapshots(snap(fp("a.py")), snap(), exclusions={"a.py": reason})


def test_conflicting_evidence_fails_closed():
    with pytest.raises(IncompleteSnapshotError):
        compare_snapshots(
            snap(fp("a.py")),
            snap(),
            exclusions={"a.py": "too_large"},
            verified_absent={"a.py"},
        )


@pytest.mark.parametrize("kind", ["absent", "excluded"])
def test_evidence_for_path_present_in_current_fails_closed(kind):
    kwargs = (
        {"verified_absent": {"a.py"}}
        if kind == "absent"
        else {"exclusions": {"a.py": "too_large"}}
    )
    with pytest.raises(IncompleteSnapshotError):
        compare_snapshots(snap(fp("a.py")), snap(fp("a.py")), **kwargs)


def test_evidence_for_path_unknown_to_previous_is_rejected():
    with pytest.raises(ValueError):
        compare_snapshots(snap(fp("a.py")), snap(fp("a.py")), verified_absent={"x.py"})


def test_evidence_with_bootstrap_is_rejected():
    with pytest.raises(ValueError):
        compare_snapshots(None, snap(fp("a.py")), verified_absent={"a.py"})


@pytest.mark.parametrize(
    "bad",
    ["./a.py", "a//b.py", "../a.py", "/abs.py", "C:/a.py", "a\\b.py", "", "e\u0301.py"],
)
def test_invalid_or_non_canonical_paths_are_rejected(bad):
    previous = snap(fp("a.py"))
    with pytest.raises(ValueError):
        compare_snapshots(previous, snap(), verified_absent={bad})
    with pytest.raises(ValueError):
        compare_snapshots(previous, snap(), exclusions={bad: "too_large"})


def test_invalid_argument_types():
    previous, current = snap(fp("a.py")), snap()
    with pytest.raises(TypeError):
        compare_snapshots(previous, current, verified_absent="a.py")
    with pytest.raises(TypeError):
        compare_snapshots(previous, current, verified_absent=["a.py"])
    with pytest.raises(TypeError):
        compare_snapshots(previous, current, verified_absent={1})
    with pytest.raises(TypeError):
        compare_snapshots(previous, current, exclusions=["a.py"])
    with pytest.raises(TypeError):
        compare_snapshots(previous, current, exclusions={"a.py": 1})
    with pytest.raises(TypeError):
        compare_snapshots(previous, object())
    with pytest.raises(TypeError):
        compare_snapshots(object(), current)
    with pytest.raises(TypeError):
        compare_snapshots(previous, current, {"a.py"})


def test_policy_mismatch_is_rejected_without_fingerprints():
    with pytest.raises(PolicyFingerprintMismatchError) as info:
        compare_snapshots(snap(policy=POLICY), snap(policy=OTHER_POLICY))
    assert OTHER_POLICY not in str(info.value)


def test_schema_mismatch_is_rejected():
    previous, current = snap(fp("a.py")), snap(fp("a.py"))
    object.__setattr__(previous, "schema_version", 2)
    with pytest.raises(ValueError):
        compare_snapshots(previous, current)


def test_unsupported_verification_mode_is_rejected():
    previous, current = snap(fp("a.py")), snap(fp("a.py"))
    object.__setattr__(current, "verification", VerificationMode.OPTIMIZED)
    with pytest.raises(ValueError):
        compare_snapshots(previous, current)


def test_deterministic_ordering_independent_of_input_order():
    names = ["z.py", "a.py", "m/b.py", "m/a.py"]
    previous = snap(*(fp(n) for n in names), fp("x.py"), fp("y.py"))
    current = snap(*(fp(n, H2) for n in reversed(names)), fp("n.py"), fp("c.py"))
    one = compare_snapshots(
        previous,
        current,
        verified_absent={"x.py"},
        exclusions={"y.py": "too_large"},
    )
    two = compare_snapshots(
        previous,
        current,
        verified_absent=frozenset(["x.py"]),
        exclusions={"y.py": "too_large"},
    )
    assert one == two
    assert one.to_dict() == two.to_dict()
    assert one.modified == tuple(sorted(names))
    assert one.added == ("c.py", "n.py")


def test_comparison_does_not_touch_filesystem(monkeypatch):
    previous = snap(fp("a.py"), fp("gone.py"))
    current = snap(fp("a.py", H2))

    def forbidden(*args, **kwargs):
        raise AssertionError("accesso al filesystem durante il confronto")

    for target in ("stat", "lstat", "scandir", "listdir", "open"):
        monkeypatch.setattr(os, target, forbidden)
    monkeypatch.setattr("builtins.open", forbidden)
    monkeypatch.setattr(Path, "stat", forbidden)
    monkeypatch.setattr(Path, "resolve", forbidden)
    monkeypatch.setattr(Path, "open", forbidden)
    result = compare_snapshots(previous, current, verified_absent={"gone.py"})
    assert result.modified == ("a.py",)


def test_no_new_reason_code_not_eligible():
    assert "not_eligible" not in {code.value for code in ReasonCode}


def test_verification_mode_reexport_is_same_class():
    assert snapshot_module.VerificationMode is changes_module.VerificationMode


def test_modules_import_in_fresh_process_in_both_orders():
    for first, second in (("changes", "snapshot"), ("snapshot", "changes")):
        code = (
            f"import monthasdevmind.knowledge.{first}, "
            f"monthasdevmind.knowledge.{second}, monthasdevmind.knowledge.comparison"
        )
        completed = subprocess.run(
            [sys.executable, "-c", code], check=False, capture_output=True, text=True
        )
        assert completed.returncode == 0, completed.stderr


def test_changeset_verification_mode_contract():
    base = {
        "added": (),
        "modified": (),
        "deleted": (),
        "unchanged": (),
        "snapshot_id": "s1:x",
    }
    default = ChangeSet(**base)
    assert default.verification_mode is VerificationMode.VERIFY_ALL
    assert default.to_dict()["verification_mode"] == "verify_all"
    assert ChangeSet(**base, verification_mode="verify_all") == default
    with pytest.raises(ValueError):
        ChangeSet(**base, verification_mode="optimized")
    with pytest.raises(ValueError):
        ChangeSet(**base, verification_mode=VerificationMode.OPTIMIZED)
    with pytest.raises(ValueError):
        ChangeSet(**base, verification_mode="bogus")
    with pytest.raises(TypeError):
        ChangeSet(**base, verification_mode=1)


def test_changeset_remains_frozen_and_slotted():
    result = ChangeSet((), (), (), (), "s1:x")
    with pytest.raises(AttributeError):
        result.verification_mode = VerificationMode.VERIFY_ALL
    assert not hasattr(result, "__dict__")
