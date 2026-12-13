"""Focused Alpha dry-run pipeline tests over disposable native fixtures.

Results are structural dry-run classifications. They establish no trusted
publication, receipt, readiness, mutation, enrollment or broker authority.
"""

import socket
import sqlite3
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

from monthasdevmind.knowledge import change_orchestrator, snapshot, state_store
from monthasdevmind.knowledge._strict_windows import _Windows
from monthasdevmind.knowledge.indexing import (
    IndexingError,
    IndexingLimits,
    PublicationReceipt,
    ReadinessPublication,
)
from monthasdevmind.knowledge.indexing import _alpha_pipeline as alpha
from monthasdevmind.knowledge.indexing import _enrollment_comparison as enrollment
from monthasdevmind.knowledge.indexing import _evidence as evidence
from monthasdevmind.knowledge.indexing._job import _MAXIMA
from monthasdevmind.knowledge.policy import FileAccessPolicy, PolicyConfig
from monthasdevmind.knowledge.policy_fingerprint import policy_fingerprint
from monthasdevmind.knowledge.snapshot import RepositorySnapshot
from monthasdevmind.knowledge.store import SQLiteKnowledgeStore

_NATIVE = pytest.mark.skipif(sys.platform != "win32", reason="Native Windows NTFS")
_UNRELATED_POLICY = "p1:" + "9" * 64
_NATIVE_MARKER = "native-secret-marker"
_EXPECTED_EXPORTS = [
    "IndexingError",
    "IndexingItemResult",
    "IndexingJob",
    "IndexingLimits",
    "IndexingPlan",
    "IndexingReport",
    "PublicationReceipt",
    "ReadinessPublication",
]


def _limits(**overrides):
    return IndexingLimits(**(_MAXIMA | {"max_elapsed_seconds": 60} | overrides))


def _policy(root):
    return FileAccessPolicy(PolicyConfig(root.resolve(strict=True)))


def _write_repo(root, files):
    root.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return root


def _tree(root):
    return sorted(str(path.relative_to(root)) for path in root.rglob("*"))


def _forbidden(*args, **kwargs):
    pytest.fail("Unexpected operation")


def _guard_authority(monkeypatch):
    for owner, names in (
        (SQLiteKnowledgeStore, ("open", "create", "apply_batch", "admit_source")),
        (
            state_store.RepositoryStateStore,
            ("load_baseline", "commit_baseline", "replace_baseline"),
        ),
        (change_orchestrator.RepositoryChangeOrchestrator, ("detect_changes",)),
        (snapshot, ("collect_snapshot",)),
        (sqlite3, ("connect",)),
        (socket, ("socket", "create_connection")),
        (enrollment, ("_enrollment_claims_match",)),
    ):
        for name in names:
            monkeypatch.setattr(owner, name, _forbidden)


def _snapshot_of(root):
    return evidence._collect_evidence(
        _policy(root),
        max_visited=8192,
        max_eligible=1024,
        max_source_bytes=64 * 1024**2,
    ).snapshot


@_NATIVE
def test_initial_dry_run_classifies_every_file_as_added(tmp_path):
    repo = _write_repo(tmp_path / "repo", {"b.py": b"b\n", "a.py": b"a\n"})
    result = alpha._run_alpha_dry_run(_policy(repo), _limits())
    assert result.label == alpha.ALPHA_LABEL
    assert result.mode == "initial"
    assert result.targets == (("a.py", "added"), ("b.py", "added"))
    assert result.previous_binding == "not_applicable"


@_NATIVE
def test_incremental_dry_run_classifies_modified_deleted_and_added(tmp_path):
    repo = _write_repo(
        tmp_path / "repo", {"a.py": b"a = 1\n", "b.py": b"b = 1\n", "c.py": b"c\n"}
    )
    previous = _snapshot_of(repo)
    (repo / "b.py").write_bytes(b"b = 2222\n")
    (repo / "c.py").unlink()
    (repo / "d.py").write_bytes(b"d\n")

    result = alpha._run_alpha_dry_run(_policy(repo), _limits(), previous=previous)

    assert result.mode == "incremental"
    assert result.targets == (
        ("b.py", "modified"),
        ("c.py", "deleted"),
        ("d.py", "added"),
    )
    assert result.previous_binding == "caller_supplied_unverified"


@_NATIVE
def test_repeated_runs_are_deterministic(tmp_path):
    repo = _write_repo(tmp_path / "repo", {"a.py": b"a\n", "b.py": b"b\n"})
    previous = _snapshot_of(repo)
    (repo / "a.py").write_bytes(b"changed\n")
    policy = _policy(repo)
    first = alpha._run_alpha_dry_run(policy, _limits(), previous=previous).to_dict()
    second = alpha._run_alpha_dry_run(policy, _limits(), previous=previous).to_dict()
    assert first == second
    assert first["targets"] == [{"path": "a.py", "operation": "modified"}]


@_NATIVE
@pytest.mark.parametrize(
    "override",
    [
        {"policy": "not-a-policy"},
        {"limits": object()},
        {"cancelled": 1},
        {"expected_repository_id": 5},
    ],
)
def test_invalid_inputs_are_rejected(tmp_path, override):
    repo = _write_repo(tmp_path / "repo", {"a.py": b"a\n"})
    arguments = {"policy": _policy(repo), "limits": _limits()} | override
    with pytest.raises(IndexingError) as caught:
        alpha._run_alpha_dry_run(**arguments)
    assert caught.value.category == "configuration"


@_NATIVE
@pytest.mark.parametrize("previous", [b"bytes", {"files": []}, object()])
def test_foreign_previous_object_is_rejected(tmp_path, previous):
    repo = _write_repo(tmp_path / "repo", {"a.py": b"a\n"})
    with pytest.raises(IndexingError) as caught:
        alpha._run_alpha_dry_run(_policy(repo), _limits(), previous=previous)
    assert caught.value.category == "configuration"


@_NATIVE
def test_strict_source_denial_is_terminal(tmp_path, monkeypatch):
    repo = _write_repo(tmp_path / "repo", {"secret.py": b"s\n", "open.py": b"o\n"})
    original = _Windows.child

    def child(self, parent, name, **options):
        if name == "secret.py":
            raise PermissionError(_NATIVE_MARKER)
        return original(self, parent, name, **options)

    monkeypatch.setattr(_Windows, "child", child)
    with pytest.raises(IndexingError) as caught:
        alpha._run_alpha_dry_run(_policy(repo), _limits())
    assert caught.value.category == "source_denied"


@_NATIVE
def test_repository_identity_mismatch_is_rejected(tmp_path):
    repo = _write_repo(tmp_path / "repo", {"a.py": b"a\n"})
    policy = _policy(repo)
    expected = state_store.compute_repository_identity(repo)
    assert alpha._run_alpha_dry_run(
        policy, _limits(), expected_repository_id=expected
    ).targets == (("a.py", "added"),)
    with pytest.raises(IndexingError) as caught:
        alpha._run_alpha_dry_run(policy, _limits(), expected_repository_id="0" * 64)
    assert caught.value.category == "configuration"


@_NATIVE
def test_policy_mismatch_in_previous_snapshot_is_rejected(tmp_path):
    repo = _write_repo(tmp_path / "repo", {"a.py": b"a\n"})
    other = RepositorySnapshot.build(
        files=_snapshot_of(repo).files,
        policy_fingerprint=_UNRELATED_POLICY,
        collected_at=datetime.now(UTC),
    )
    with pytest.raises(IndexingError) as caught:
        alpha._run_alpha_dry_run(_policy(repo), _limits(), previous=other)
    assert caught.value.category == "policy_changed"


@_NATIVE
def test_budget_exhaustion_is_handled_as_limit(tmp_path):
    repo = _write_repo(
        tmp_path / "repo", {"a.py": b"a\n", "b.py": b"b\n", "c.py": b"c\n"}
    )
    policy = _policy(repo)
    with pytest.raises(IndexingError) as initial:
        alpha._run_alpha_dry_run(policy, _limits(max_changed_files=2))
    assert initial.value.category == "limit"

    empty = RepositorySnapshot.build(
        files=(),
        policy_fingerprint=policy_fingerprint(policy),
        collected_at=datetime.now(UTC),
    )
    with pytest.raises(IndexingError) as incremental:
        alpha._run_alpha_dry_run(policy, _limits(max_changed_files=2), previous=empty)
    assert incremental.value.category == "limit"


@_NATIVE
def test_pipeline_performs_no_io_mutation_or_store_access(tmp_path, monkeypatch):
    repo = _write_repo(tmp_path / "repo", {"a.py": b"a\n"})
    policy = _policy(repo)
    previous = _snapshot_of(repo)
    (repo / "a.py").write_bytes(b"changed\n")
    before = _tree(repo)
    _guard_authority(monkeypatch)

    alpha._run_alpha_dry_run(policy, _limits())
    alpha._run_alpha_dry_run(policy, _limits(), previous=previous)

    assert _tree(repo) == before


@_NATIVE
def test_result_carries_no_publication_readiness_or_enrollment_authority(tmp_path):
    repo = _write_repo(tmp_path / "repo", {"a.py": b"a\n"})
    result = alpha._run_alpha_dry_run(_policy(repo), _limits())
    assert set(result.to_dict()) == {
        "schema_version",
        "label",
        "mode",
        "dry_run",
        "snapshot_id",
        "previous_binding",
        "targets",
    }
    assert not isinstance(result, (PublicationReceipt, ReadinessPublication))
    assert result.to_dict()["dry_run"] is True


def test_public_exports_are_unchanged():
    from monthasdevmind.knowledge import indexing

    assert sorted(indexing.__all__) == _EXPECTED_EXPORTS


@_NATIVE
def test_failures_are_privacy_safe(tmp_path, monkeypatch):
    repo = _write_repo(tmp_path / "repo", {"secret.py": b"s\n", "open.py": b"o\n"})
    original = _Windows.child

    def child(self, parent, name, **options):
        if name == "secret.py":
            raise PermissionError(_NATIVE_MARKER)
        return original(self, parent, name, **options)

    monkeypatch.setattr(_Windows, "child", child)
    with pytest.raises(IndexingError) as caught:
        alpha._run_alpha_dry_run(_policy(repo), _limits())
    text = f"{caught.value} {caught.value.args!r}"
    assert _NATIVE_MARKER not in text
    assert str(Path(repo)) not in text
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None
