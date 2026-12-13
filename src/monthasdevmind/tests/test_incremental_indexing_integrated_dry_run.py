"""Integrated non-production F012 dry-run qualification.

Real repositories are observed through the existing F012 evidence path, then fed
to the existing initial and incremental planners and to the structural manifest
models. Failure injections are explicit. All results are structural and
non-authoritative: no publication, receipt, readiness or F008 mutation is produced.
Native behavior is exercised only on Windows and is not a native qualification.
"""

import builtins
import hashlib
import os
import socket
import sqlite3
import sys
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

import pytest

from monthasdevmind.knowledge import _strict_source as strict
from monthasdevmind.knowledge import change_orchestrator, snapshot, state_store
from monthasdevmind.knowledge._strict_windows import _Windows
from monthasdevmind.knowledge.changes import FileFingerprint
from monthasdevmind.knowledge.embedding_contract import EmbeddingSpace
from monthasdevmind.knowledge.embeddings import ProviderRegistry
from monthasdevmind.knowledge.evidence import ChangeEvidence
from monthasdevmind.knowledge.indexing import (
    IndexingError,
    IndexingLimits,
    PublicationReceipt,
    ReadinessPublication,
)
from monthasdevmind.knowledge.indexing import _evidence as evidence
from monthasdevmind.knowledge.indexing import _initial_planning as initial
from monthasdevmind.knowledge.indexing._enrollment_comparison import (
    _enrollment_claims_match,
)
from monthasdevmind.knowledge.indexing._incremental_planning import _plan_incremental
from monthasdevmind.knowledge.indexing._job import _MAXIMA
from monthasdevmind.knowledge.indexing._manifest_codec import (
    _decode_manifest,
    _encode_manifest,
)
from monthasdevmind.knowledge.indexing._manifest_models import (
    _CAS,
    _ConfirmedInventory,
    _inventory_sha256,
    _InventoryEntry,
    _Manifest,
    _ManifestBinding,
    _PendingIntent,
    _PhysicalIdentity,
    _Target,
    _targets_sha256,
)
from monthasdevmind.knowledge.policy import (
    ExclusionRule,
    FileAccessPolicy,
    PolicyConfig,
    RuleScope,
)
from monthasdevmind.knowledge.policy_fingerprint import policy_fingerprint
from monthasdevmind.knowledge.snapshot import RepositorySnapshot
from monthasdevmind.knowledge.store import SQLiteKnowledgeStore
from monthasdevmind.knowledge.store.models import StoreToken

_NATIVE = pytest.mark.skipif(sys.platform != "win32", reason="Native Windows NTFS")
_MIB = 1024**2
_JOB = "01234567-abcd-4567-89ab-0123456789ab"
_TIME = "2026-12-12T08:00:00.000000Z"
_NOW = datetime.fromisoformat(_TIME).replace(tzinfo=UTC)
_UNRELATED_POLICY = "p1:" + "9" * 64


def _limits(**overrides):
    return IndexingLimits(**(_MAXIMA | {"max_elapsed_seconds": 60} | overrides))


def _policy(root, **options):
    return FileAccessPolicy(PolicyConfig(root.resolve(strict=True), **options))


def _forbidden(*args, **kwargs):
    pytest.fail("Unexpected operation")


def _guard_authority(monkeypatch):
    for owner, names in (
        (
            SQLiteKnowledgeStore,
            ("open", "create", "apply_batch", "invalidate", "admit_source"),
        ),
        (ProviderRegistry, ("resolve",)),
        (
            state_store.RepositoryStateStore,
            ("load_baseline", "commit_baseline", "replace_baseline"),
        ),
        (change_orchestrator.RepositoryChangeOrchestrator, ("detect_changes",)),
        (snapshot, ("collect_snapshot",)),
        (sqlite3, ("connect",)),
        (socket, ("socket", "create_connection")),
    ):
        for name in names:
            monkeypatch.setattr(owner, name, _forbidden)


def _observe(policy):
    return evidence._collect_evidence(
        policy, max_visited=8192, max_eligible=1024, max_source_bytes=64 * _MIB
    )


def _tree(root):
    return sorted(str(path.relative_to(root)) for path in root.rglob("*"))


def _ops(plan):
    return tuple((target.path, target.operation) for target in plan._targets)


def _physical(suffix):
    return _PhysicalIdentity("ntfs_file_id_v1", "1" * 16, suffix * 32)


def _binding(root, repository_id, policy_fp, *, enrollment=1):
    return _ManifestBinding(
        UUID(int=enrollment),
        str(root.resolve(strict=True)),
        _physical("2"),
        repository_id,
        policy_fp,
        "full_repository",
        EmbeddingSpace(provider="test", model="fixture", version="v1", dimension=2),
        "4" * 64,
        _physical("5"),
        _physical("6"),
        UUID(int=2),
    )


def _entries(snap):
    return tuple(
        _InventoryEntry(
            item,
            1,
            1 if item.size_bytes else 0,
            0,
            hashlib.sha256(item.relative_path.encode("utf-8")).hexdigest(),
        )
        for item in sorted(snap.files, key=lambda item: item.relative_path)
    )


def _write_repo(root, files):
    root.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return root


@_NATIVE
def test_i1_empty_repository_binds_f005_identity_and_snapshot(tmp_path, monkeypatch):
    repo = _write_repo(tmp_path / "repo", {})
    policy = _policy(repo)
    _guard_authority(monkeypatch)
    plan = initial._plan_initial_dry_run(policy, _limits())
    binding, observed = plan._initial_source
    assert plan._targets == ()
    assert observed.files == ()
    assert binding.repository_id == state_store.compute_repository_identity(repo)
    expected = RepositorySnapshot.build(
        files=(), policy_fingerprint=policy_fingerprint(policy), collected_at=_NOW
    )
    assert plan.snapshot_id == observed.snapshot_id == expected.snapshot_id


@_NATIVE
def test_i2_i3_i9_valid_files_are_bound_ordered_and_not_mutated(tmp_path, monkeypatch):
    contents = {
        "z.py": b"z = 1\n",
        "pkg/x.py": b"x = 2\n",
        "a.py": b"a = 3\n",
    }
    repo = _write_repo(tmp_path / "repo", contents)
    policy = _policy(repo)
    before = _tree(repo)
    _guard_authority(monkeypatch)

    first = initial._plan_initial_dry_run(policy, _limits())
    second = initial._plan_initial_dry_run(policy, _limits())

    assert tuple(target.path for target in first._targets) == tuple(sorted(contents))
    assert all(target.operation == "added" for target in first._targets)
    assert first._targets == second._targets
    assert first.snapshot_id == second.snapshot_id
    binding, observed = first._initial_source
    assert binding.repository_id == state_store.compute_repository_identity(repo)
    hashes = {item.relative_path: item.content_hash for item in observed.files}
    assert hashes == {
        name: hashlib.sha256(data).hexdigest() for name, data in contents.items()
    }
    assert _tree(repo) == before


@_NATIVE
def test_i4_policy_exclusions_are_enforced_before_targets(tmp_path, monkeypatch):
    repo = _write_repo(
        tmp_path / "repo",
        {"keep.py": b"k = 1\n", "debug.log": b"log\n", ".env": b"SECRET=1\n"},
    )
    policy = _policy(repo, extra_rules=(ExclusionRule("*.log", RuleScope.FILE),))
    _guard_authority(monkeypatch)
    plan = initial._plan_initial_dry_run(policy, _limits())
    observed = plan._initial_source[1]
    assert tuple(target.path for target in plan._targets) == ("keep.py",)
    assert tuple(item.relative_path for item in observed.files) == ("keep.py",)


@_NATIVE
def test_i5_budget_exhaustion_fails_closed_as_limit(tmp_path, monkeypatch):
    repo = _write_repo(
        tmp_path / "repo", {"a.py": b"a\n", "b.py": b"b\n", "c.py": b"c\n"}
    )
    _guard_authority(monkeypatch)
    with pytest.raises(IndexingError) as caught:
        initial._plan_initial_dry_run(_policy(repo), _limits(max_changed_files=2))
    assert caught.value.category == "limit"


@_NATIVE
def test_i6_source_changed_during_observation_fails_closed(tmp_path, monkeypatch):
    repo = _write_repo(tmp_path / "repo", {"a.py": b"a = 1\n", "b.py": b"b = 1\n"})
    policy = _policy(repo)
    original = strict._StrictInventory._observe
    changed = []

    def observe_then_change_later_file(self, relative, remaining):
        if relative == "a.py" and not changed:
            changed.append(relative)
            (repo / "b.py").write_bytes(b"b = 'changed after the walk'\n")
        return original(self, relative, remaining)

    monkeypatch.setattr(
        strict._StrictInventory, "_observe", observe_then_change_later_file
    )
    with pytest.raises(IndexingError) as caught:
        initial._plan_initial_dry_run(policy, _limits())
    assert changed == ["a.py"]
    assert caught.value.category == "source_changed"


@_NATIVE
def test_i7_access_denied_during_walk_is_source_denied(tmp_path, monkeypatch):
    repo = _write_repo(tmp_path / "repo", {"secret.py": b"s\n", "open.py": b"o\n"})
    original = _Windows.child

    def child(self, parent, name, **options):
        if name == "secret.py":
            raise PermissionError("native-secret-marker")
        return original(self, parent, name, **options)

    monkeypatch.setattr(_Windows, "child", child)
    with pytest.raises(IndexingError) as caught:
        initial._plan_initial_dry_run(_policy(repo), _limits())
    assert caught.value.category == "source_denied"
    assert "native-secret-marker" not in str(caught.value)


@_NATIVE
def test_i8_unclassified_observation_failure_is_incomplete(tmp_path, monkeypatch):
    repo = _write_repo(tmp_path / "repo", {"odd.py": b"o\n", "fine.py": b"f\n"})
    original = _Windows.child

    def child(self, parent, name, **options):
        if name == "odd.py":
            raise OSError("unclassified native failure")
        return original(self, parent, name, **options)

    monkeypatch.setattr(_Windows, "child", child)
    with pytest.raises(IndexingError) as caught:
        initial._plan_initial_dry_run(_policy(repo), _limits())
    assert caught.value.category == "incomplete"


@_NATIVE
def test_p1_to_p6_incremental_classification_over_real_observations(
    tmp_path, monkeypatch
):
    repo = _write_repo(
        tmp_path / "repo",
        {"a.py": b"a = 1\n", "b.py": b"b = 1\n", "c.py": b"c = 1\n"},
    )
    policy = _policy(repo)
    before = _observe(policy)
    (repo / "b.py").write_bytes(b"b = 2222\n")
    (repo / "c.py").unlink()
    (repo / "d.py").write_bytes(b"d = 1\n")
    after = _observe(policy)
    absent = after.check_unobserved("c.py")
    assert absent.kind is evidence._EvidenceKind.ABSENT
    proof = ChangeEvidence(verified_absent=frozenset({"c.py"}), exclusions={})
    _guard_authority(monkeypatch)

    plan = _plan_incremental(
        before.snapshot,
        after.snapshot,
        proof,
        policy_fingerprint=policy_fingerprint(policy),
        limits=_limits(),
    )
    assert _ops(plan) == (
        ("b.py", "modified"),
        ("c.py", "deleted"),
        ("d.py", "added"),
    )
    assert "a.py" not in {target.path for target in plan._targets}
    again = _plan_incremental(
        before.snapshot,
        after.snapshot,
        proof,
        policy_fingerprint=policy_fingerprint(policy),
        limits=_limits(),
    )
    assert _ops(again) == _ops(plan)


@_NATIVE
def test_p7_to_p11_incremental_rejections_are_fail_closed(tmp_path):
    repo = _write_repo(
        tmp_path / "repo", {"a.py": b"a = 1\n", "b.py": b"b = 1\n", "c.py": b"c = 1\n"}
    )
    policy = _policy(repo)
    fingerprint = policy_fingerprint(policy)
    before = _observe(policy)
    (repo / "a.py").write_bytes(b"a = 22\n")
    (repo / "b.py").write_bytes(b"b = 2222\n")
    (repo / "c.py").unlink()
    after = _observe(policy)
    proof = ChangeEvidence(verified_absent=frozenset({"c.py"}), exclusions={})

    def plan(prev, cur, evidence_, **overrides):
        options = {
            "policy_fingerprint": fingerprint,
            "limits": _limits(),
        } | overrides
        return _plan_incremental(prev, cur, evidence_, **options)

    with pytest.raises(IndexingError) as caught:
        plan(
            before.snapshot, after.snapshot, proof, policy_fingerprint=_UNRELATED_POLICY
        )
    assert caught.value.category == "policy_changed"

    with pytest.raises(IndexingError) as caught:
        plan(
            before.snapshot,
            after.snapshot,
            ChangeEvidence(verified_absent=frozenset(), exclusions={}),
        )
    assert caught.value.category == "incomplete"

    with pytest.raises(IndexingError) as caught:
        plan(
            before.snapshot, after.snapshot, proof, limits=_limits(max_changed_files=1)
        )
    assert caught.value.category == "limit"

    alias_previous = RepositorySnapshot.build(
        files=(FileFingerprint("Docs/A.md", "a" * 64, 1, 1),),
        policy_fingerprint=fingerprint,
        collected_at=_NOW,
    )
    alias_current = RepositorySnapshot.build(
        files=(FileFingerprint("docs/a.md", "b" * 64, 1, 2),),
        policy_fingerprint=fingerprint,
        collected_at=_NOW,
    )
    with pytest.raises(IndexingError) as caught:
        plan(
            alias_previous,
            alias_current,
            ChangeEvidence(verified_absent=frozenset(), exclusions={}),
        )
    assert caught.value.category == "conflict"


def test_p11_planner_does_not_bind_repository_identity_documented_gap():
    fingerprint = "p1:" + "0" * 64
    foreign_previous = RepositorySnapshot.build(
        files=(FileFingerprint("a.py", "a" * 64, 1, 1),),
        policy_fingerprint=fingerprint,
        collected_at=_NOW,
    )
    foreign_current = RepositorySnapshot.build(
        files=(FileFingerprint("a.py", "a" * 64, 1, 1),),
        policy_fingerprint=fingerprint,
        collected_at=_NOW,
    )
    plan = _plan_incremental(
        foreign_previous,
        foreign_current,
        ChangeEvidence(verified_absent=frozenset(), exclusions={}),
        policy_fingerprint=fingerprint,
        limits=_limits(),
    )
    assert plan.dry_run is True
    assert _ops(plan) == ()


@_NATIVE
def test_p12_incremental_planning_is_pure_and_issues_no_authority(
    tmp_path, monkeypatch
):
    repo = _write_repo(tmp_path / "repo", {"a.py": b"a = 1\n", "b.py": b"b = 1\n"})
    policy = _policy(repo)
    before = _observe(policy)
    (repo / "b.py").write_bytes(b"b = 2222\n")
    after = _observe(policy)
    fingerprint = policy_fingerprint(policy)
    for name in ("open",):
        monkeypatch.setattr(builtins, name, _forbidden)
    monkeypatch.setattr(os, "stat", _forbidden)
    monkeypatch.setattr(os, "scandir", _forbidden)
    monkeypatch.setattr(Path, "resolve", _forbidden)
    monkeypatch.setattr(Path, "stat", _forbidden)
    _guard_authority(monkeypatch)
    plan = _plan_incremental(
        before.snapshot,
        after.snapshot,
        ChangeEvidence(verified_absent=frozenset(), exclusions={}),
        policy_fingerprint=fingerprint,
        limits=_limits(),
    )
    monkeypatch.undo()
    assert _ops(plan) == (("b.py", "modified"),)
    assert plan.dry_run is True and plan.mode == "incremental"
    assert not hasattr(plan, "authorize")
    with pytest.raises(IndexingError):
        PublicationReceipt()
    with pytest.raises(IndexingError):
        ReadinessPublication()


@_NATIVE
def test_m1_to_m4_structural_manifest_over_real_observation(tmp_path, monkeypatch):
    repo = _write_repo(tmp_path / "repo", {"a.py": b"a = 1\n", "pkg/x.py": b"x = 2\n"})
    policy = _policy(repo)
    _guard_authority(monkeypatch)
    batch = _observe(policy)
    binding = _binding(
        repo, batch.binding.repository_id, batch.binding.policy_fingerprint
    )
    assert binding.repository_id == state_store.compute_repository_identity(repo)

    pre_token = StoreToken(
        binding.store_epoch, binding.repository_id, binding.policy_fingerprint, 0
    )
    post_token = StoreToken(
        binding.store_epoch, binding.repository_id, binding.policy_fingerprint, 1
    )
    pre = _ConfirmedInventory(pre_token, None, None, ())
    entries = _entries(batch.snapshot)
    post = _ConfirmedInventory(post_token, batch.snapshot.snapshot_id, _TIME, entries)
    targets = tuple(
        _Target(
            entry.fingerprint.relative_path,
            "upsert",
            _CAS(None, 0),
            entry.document_sha256,
        )
        for entry in entries
    )
    pending = _PendingIntent(
        _JOB,
        _TIME,
        pre_token,
        _inventory_sha256(pre),
        post,
        targets,
        _targets_sha256(pre_token, post_token, targets),
        0,
    )

    known_empty = _Manifest(binding, 1, "known_empty", pre, None, None)
    confirmed = _Manifest(binding, 2, "confirmed", post, None, None)
    intent = _Manifest(binding, 3, "recovery_required", pre, pending, None)
    for manifest in (known_empty, confirmed, intent):
        encoded = _encode_manifest(manifest)
        assert _encode_manifest(_decode_manifest(encoded)) == encoded
        assert _decode_manifest(encoded) == manifest
        assert _encode_manifest(manifest) == encoded
    assert intent.state == "recovery_required" and intent.pending is not None
    assert confirmed.pending is None
    assert confirmed.confirmed.snapshot_id == batch.snapshot.snapshot_id


@_NATIVE
def test_m5_corrupted_manifest_is_rejected(tmp_path, monkeypatch):
    repo = _write_repo(tmp_path / "repo", {"a.py": b"a = 1\n"})
    _guard_authority(monkeypatch)
    batch = _observe(_policy(repo))
    binding = _binding(
        repo, batch.binding.repository_id, batch.binding.policy_fingerprint
    )
    token = StoreToken(
        binding.store_epoch, binding.repository_id, binding.policy_fingerprint, 1
    )
    confirmed = _Manifest(
        binding,
        1,
        "confirmed",
        _ConfirmedInventory(
            token, batch.snapshot.snapshot_id, _TIME, _entries(batch.snapshot)
        ),
        None,
        None,
    )
    encoded = bytearray(_encode_manifest(confirmed))
    marker = b'"body_sha256":"'
    index = encoded.index(marker) + len(marker)
    encoded[index] = ord("0") if encoded[index] != ord("0") else ord("1")
    with pytest.raises(IndexingError) as caught:
        _decode_manifest(bytes(encoded))
    assert caught.value.category == "corrupt"


@_NATIVE
def test_m6_m7_enrollment_claims_match_only_the_same_repository(tmp_path, monkeypatch):
    repo = _write_repo(tmp_path / "repo", {"a.py": b"a = 1\n"})
    foreign = _write_repo(tmp_path / "foreign", {"b.py": b"b = 1\n"})
    _guard_authority(monkeypatch)
    batch = _observe(_policy(repo))
    local = _binding(
        repo, batch.binding.repository_id, batch.binding.policy_fingerprint
    )
    same = _binding(repo, batch.binding.repository_id, batch.binding.policy_fingerprint)
    other_identity = state_store.compute_repository_identity(foreign)
    other = _binding(
        foreign,
        other_identity,
        policy_fingerprint(_policy(foreign)),
        enrollment=3,
    )
    assert _enrollment_claims_match(local, same) is True
    assert _enrollment_claims_match(local, other) is False


@_NATIVE
def test_m8_to_m10_structural_manifest_grants_no_authority(tmp_path, monkeypatch):
    repo = _write_repo(tmp_path / "repo", {"a.py": b"a = 1\n"})
    _guard_authority(monkeypatch)
    batch = _observe(_policy(repo))
    binding = _binding(
        repo, batch.binding.repository_id, batch.binding.policy_fingerprint
    )
    token = StoreToken(
        binding.store_epoch, binding.repository_id, binding.policy_fingerprint, 1
    )
    confirmed = _Manifest(
        binding,
        1,
        "confirmed",
        _ConfirmedInventory(
            token, batch.snapshot.snapshot_id, _TIME, _entries(batch.snapshot)
        ),
        None,
        None,
    )
    assert confirmed.state == "confirmed"
    assert not hasattr(confirmed, "trusted")
    assert not hasattr(_Manifest, "recover")
    assert not hasattr(_Manifest, "authorize")
    assert list(tmp_path.rglob("*.db")) == []
    with pytest.raises(IndexingError):
        PublicationReceipt()
    with pytest.raises(IndexingError):
        ReadinessPublication()
