import hashlib
import os
import pathlib
import socket
import sqlite3
import subprocess
import sys
import traceback
from dataclasses import replace
from types import SimpleNamespace

import pytest

from monthasdevmind.knowledge import _strict_source as strict
from monthasdevmind.knowledge import change_orchestrator, snapshot, state_store
from monthasdevmind.knowledge.embeddings import EmbeddingProvider, ProviderRegistry
from monthasdevmind.knowledge.indexing import (
    IndexingError,
    IndexingLimits,
    PublicationReceipt,
    ReadinessPublication,
)
from monthasdevmind.knowledge.indexing import _evidence as evidence
from monthasdevmind.knowledge.indexing import _initial_planning as planning
from monthasdevmind.knowledge.indexing._job import _MAXIMA
from monthasdevmind.knowledge.policy import (
    ExclusionRule,
    FileAccessPolicy,
    PolicyConfig,
    RuleScope,
)
from monthasdevmind.knowledge.scanner import RepositoryScanner
from monthasdevmind.knowledge.store import SQLiteKnowledgeStore

_NATIVE = pytest.mark.skipif(sys.platform != "win32", reason="Native Windows NTFS")
_MIB = 1024**2


def _limits(**overrides):
    return IndexingLimits(**(_MAXIMA | {"max_elapsed_seconds": 60} | overrides))


def _policy(path, **options):
    return FileAccessPolicy(PolicyConfig(path.resolve(strict=True), **options))


def _forbidden(*args, **kwargs):
    pytest.fail("Unexpected operation")


def _paths(plan):
    assert plan.to_dict() == {"schema_version": 1, "mode": "initial", "dry_run": True}
    assert not plan._evidence.exclusions and not plan._evidence.verified_absent
    assert all(target.operation == "added" for target in plan._targets)
    return tuple(target.path for target in plan._targets)


@pytest.mark.parametrize(
    "platform", ["linux", "darwin"] + ([None] if sys.platform != "win32" else [])
)
def test_unsupported_platform_rejects_before_policy_or_lookup(monkeypatch, platform):
    if platform:
        monkeypatch.setattr(strict, "sys", SimpleNamespace(platform=platform))
    monkeypatch.setattr(strict, "_root", _forbidden)
    monkeypatch.setattr(planning, "_collect_evidence", _forbidden)
    with pytest.raises(IndexingError, match=r"^F012 indexing failed: configuration\.$"):
        planning._plan_initial_dry_run(object(), object(), cancelled=_forbidden)


@_NATIVE
def test_empty_repository_is_an_initial_dry_run_not_a_no_op(tmp_path):
    plan = planning._plan_initial_dry_run(_policy(tmp_path), _limits())
    assert _paths(plan) == ()
    assert plan._initial_source[1].files == ()
    assert not list(tmp_path.iterdir())


@_NATIVE
def test_dry_run_uses_handle_metadata_and_does_not_touch_other_systems(
    tmp_path, monkeypatch
):
    repo = tmp_path / "repo"
    repo.mkdir()
    path = repo / "cafe\u0301.py"
    contents = b'\xef\xbb\xbfprint("private source marker")\r\n'
    path.write_bytes(contents)
    ns = 1_750_000_000_123_456_700
    os.utime(path, ns=(ns, ns))
    with path.open("rb") as file:
        before = os.fstat(file.fileno())
    policy = _policy(repo)
    identity = state_store.compute_repository_identity(repo)

    for owner, names in (
        (snapshot, ("collect_snapshot",)),
        (change_orchestrator.RepositoryChangeOrchestrator, ("detect_changes",)),
        (
            state_store.RepositoryStateStore,
            ("load_baseline", "commit_baseline", "replace_baseline"),
        ),
        (RepositoryScanner, ("scan", "scan_with_metadata")),
        (SQLiteKnowledgeStore, ("open", "create", "admit_source", "apply_batch")),
        (ProviderRegistry, ("resolve",)),
        (EmbeddingProvider, ("embed_texts",)),
        (sqlite3, ("connect",)),
        (socket, ("socket", "create_connection")),
    ):
        for name in names:
            monkeypatch.setattr(owner, name, _forbidden)

    plan = planning._plan_initial_dry_run(policy, _limits())
    assert _paths(plan) == (path.name,)
    binding, observed = plan._initial_source
    (fingerprint,) = observed.files
    expected_hash = hashlib.sha256(contents).hexdigest()
    assert binding.repository_id == identity
    assert fingerprint.relative_path == path.name
    assert fingerprint.mtime_ns == before.st_mtime_ns == ns
    assert fingerprint.size_bytes == len(contents)
    assert fingerprint.content_hash == expected_hash
    assert plan.snapshot_id == observed.snapshot_id
    with path.open("rb") as file:
        assert file.read() == contents
        assert os.fstat(file.fileno()).st_mtime_ns == ns
    assert list(tmp_path.iterdir()) == [repo]
    assert list(repo.iterdir()) == [path]
    for value in (str(repo), path.name, expected_hash, "private source marker"):
        assert value not in repr(plan) and value not in str(plan.to_dict())


@_NATIVE
def test_shuffled_observations_keep_exact_posix_order(tmp_path, monkeypatch):
    for relative in ("z.py", "pkg/a.py", "A.py", "pkg/Z.py"):
        path = tmp_path / relative
        path.parent.mkdir(exist_ok=True)
        path.touch()
    policy = _policy(tmp_path)
    direct = planning._plan_initial_dry_run(policy, _limits())
    collect = evidence._collect_evidence

    def shuffled(*args, **kwargs):
        batch = collect(*args, **kwargs)
        return replace(batch, observations=batch.observations[::-1])

    monkeypatch.setattr(planning, "_collect_evidence", shuffled)
    reordered = planning._plan_initial_dry_run(policy, _limits())
    assert (
        _paths(reordered) == _paths(direct) == ("A.py", "pkg/Z.py", "pkg/a.py", "z.py")
    )
    assert reordered.snapshot_id == direct.snapshot_id


@_NATIVE
def test_order_and_snapshot_id_are_independent_of_hash_seed(tmp_path):
    for name in ("z.py", "A.py", "b.py"):
        (tmp_path / name).touch()
    code = """
import sys
from pathlib import Path
from monthasdevmind.knowledge.indexing import IndexingLimits
from monthasdevmind.knowledge.indexing._initial_planning import _plan_initial_dry_run
from monthasdevmind.knowledge.indexing._job import _MAXIMA
from monthasdevmind.knowledge.policy import FileAccessPolicy, PolicyConfig
p = _plan_initial_dry_run(
    FileAccessPolicy(PolicyConfig(Path(sys.argv[1]))),
    IndexingLimits(**_MAXIMA, max_elapsed_seconds=60),
)
print(p.snapshot_id, *(item.path for item in p._targets))
"""
    results = [
        subprocess.check_output(
            [sys.executable, "-c", code, str(tmp_path.resolve())],
            env=os.environ | {"PYTHONHASHSEED": seed},
            text=True,
        )
        for seed in ("1", "99")
    ]
    assert results[0] == results[1]
    assert results[0].split()[1:] == ["A.py", "b.py", "z.py"]


@_NATIVE
@pytest.mark.parametrize(
    ("defect", "category"),
    [
        ("duplicate", "invalid_plan"),
        ("case-alias", "conflict"),
        ("unicode-alias", "conflict"),
        ("repository", "invalid_plan"),
        ("policy", "policy_changed"),
        ("scope", "invalid_plan"),
        ("missing", "incomplete"),
        ("denied", "invalid_plan"),
        ("stale", "stale"),
        ("replay", "stale"),
    ],
)
def test_initial_plan_rejects_invalid_current_evidence(
    tmp_path, monkeypatch, defect, category
):
    (tmp_path / "caf\u00e9.py").touch()
    collect = evidence._collect_evidence

    def corrupted(*args, **kwargs):
        if defect == "replay":
            kwargs.pop("collection")
        batch = collect(*args, **kwargs)
        (item,) = batch.observations
        if defect == "duplicate":
            return replace(batch, observations=(item, item))
        if defect in ("case-alias", "unicode-alias"):
            alias = "CAF\u00c9.py" if defect == "case-alias" else "cafe\u0301.py"
            second = replace(
                item, fingerprint=replace(item.fingerprint, relative_path=alias)
            )
            return replace(batch, observations=(item, second))
        if defect == "missing":
            return replace(batch, observations=())
        if defect == "repository":
            object.__setattr__(batch.binding, "repository_id", "v1:" + "1" * 64)
        elif defect == "policy":
            object.__setattr__(batch.binding, "policy_fingerprint", "p1:" + "1" * 64)
        elif defect == "scope":
            object.__setattr__(batch.binding, "scope", object())
        elif defect == "stale":
            object.__setattr__(item, "freshness", None)
        elif defect == "denied":
            object.__setattr__(item, "kind", evidence._EvidenceKind.DENIED)
        return batch

    monkeypatch.setattr(planning, "_collect_evidence", corrupted)
    monkeypatch.setattr(planning, "_make_plan", _forbidden)
    with pytest.raises(IndexingError, match=rf"^F012 indexing failed: {category}\.$"):
        planning._plan_initial_dry_run(_policy(tmp_path), _limits())


@_NATIVE
def test_policy_exclusions_never_read_content_or_create_targets(tmp_path, monkeypatch):
    from monthasdevmind.knowledge._strict_windows import _Windows

    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "hidden.py").write_bytes(b"excluded")
    (tmp_path / ".env").write_bytes(b"excluded")
    (tmp_path / "large.py").write_bytes(b"excluded")
    (tmp_path / "empty.py").touch()
    monkeypatch.setattr(_Windows, "read", _forbidden)
    plan = planning._plan_initial_dry_run(
        _policy(tmp_path, max_file_size_bytes=1), _limits()
    )
    assert _paths(plan) == ("empty.py",)


@_NATIVE
def test_source_above_upstream_cap_is_not_silently_excluded(tmp_path, monkeypatch):
    from monthasdevmind.knowledge._strict_windows import _Windows

    with (tmp_path / "large.py").open("wb") as file:
        file.truncate(_MIB + 1)
    monkeypatch.setattr(_Windows, "read", _forbidden)
    with pytest.raises(IndexingError, match=": limit"):
        planning._plan_initial_dry_run(
            _policy(tmp_path, max_file_size_bytes=2 * _MIB), _limits()
        )


@_NATIVE
def test_detected_drift_during_later_source_prevents_partial_plan(
    tmp_path, monkeypatch
):
    from monthasdevmind.knowledge._strict_windows import _Windows

    (tmp_path / "a.py").write_bytes(b"first")
    (tmp_path / "b.py").write_bytes(b"second")
    read, metadata = _Windows.read, _Windows.metadata
    contents, changed = [], set()

    def observe_read(self, fd, size):
        data = read(self, fd, size)
        contents.append(data)
        if data == b"second":
            changed.add(fd)
        return data

    def observe_metadata(self, fd):
        info = metadata(self, fd)
        if fd in changed:
            return (*info[:5], info[5] + 1, info[6])
        return info

    monkeypatch.setattr(_Windows, "read", observe_read)
    monkeypatch.setattr(_Windows, "metadata", observe_metadata)
    monkeypatch.setattr(planning, "_make_plan", _forbidden)
    with pytest.raises(IndexingError, match=": source_changed"):
        planning._plan_initial_dry_run(_policy(tmp_path), _limits())
    assert contents == [b"first", b"second"]


@_NATIVE
def test_source_denial_redacts_native_and_active_caller_exceptions(
    tmp_path, monkeypatch
):
    from monthasdevmind.knowledge._strict_windows import _Windows

    path = tmp_path / "sensitive-relative.py"
    path.write_bytes(b"private source marker")
    child = _Windows.child

    def deny(self, parent, name, **options):
        if name == path.name and options.get("data"):
            raise PermissionError(f"native handle {parent}: {path}")
        return child(self, parent, name, **options)

    monkeypatch.setattr(_Windows, "child", deny)
    monkeypatch.setattr(_Windows, "read", _forbidden)
    policy, limits = _policy(tmp_path), _limits()
    try:
        raise RuntimeError("private caller marker")
    except RuntimeError:
        with pytest.raises(IndexingError) as raised:
            planning._plan_initial_dry_run(policy, limits)
    failure = raised.value
    assert str(failure) == "F012 indexing failed: source_denied."
    assert failure.report is failure.__cause__ is failure.__context__ is None
    rendered = "".join(traceback.format_exception(failure))
    frames = traceback.TracebackException.from_exception(failure, capture_locals=True)
    internal_locals = repr(frames.stack[-1].locals)
    for marker in (str(path), path.name, "private", "native handle"):
        assert marker not in rendered and marker not in internal_locals


@_NATIVE
@pytest.mark.parametrize(
    ("kind", "category"),
    [
        ("symlink", "incomplete"),
        ("hardlink", "source_denied"),
        ("junction", "incomplete"),
    ],
)
def test_links_and_reparse_points_fail_before_content(
    tmp_path, monkeypatch, kind, category
):
    from monthasdevmind.knowledge._strict_windows import _Windows

    repo = tmp_path / "repo"
    repo.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    source = outside / "one.py"
    source.write_bytes(b"not read")
    alias = repo / "alias.py"
    if kind == "symlink":
        alias.symlink_to(source)
    elif kind == "hardlink":
        alias.hardlink_to(source)
    else:
        subprocess.run(
            [
                os.environ["ComSpec"],
                "/d",
                "/c",
                "mklink",
                "/J",
                str(alias),
                str(outside),
            ],
            capture_output=True,
            check=True,
        )
    try:
        monkeypatch.setattr(_Windows, "read", _forbidden)
        with pytest.raises(IndexingError, match=rf": {category}\.$"):
            planning._plan_initial_dry_run(_policy(repo), _limits())
    finally:
        if kind == "junction":
            alias.rmdir()


@_NATIVE
def test_target_limits_are_concurrent_and_no_prefix_is_planned(tmp_path, monkeypatch):
    policy = _policy(tmp_path)
    for number in range(24):
        (tmp_path / f"{number:02d}.py").touch()
    assert len(_paths(planning._plan_initial_dry_run(policy, _limits()))) == 24
    monkeypatch.setattr(strict._StrictInventory, "_observe", _forbidden)
    monkeypatch.setattr(planning, "_make_plan", _forbidden)
    with pytest.raises(IndexingError, match=": limit"):
        planning._plan_initial_dry_run(policy, _limits(max_mutation_targets=23))
    (tmp_path / "24.py").touch()
    with pytest.raises(IndexingError, match=": limit"):
        planning._plan_initial_dry_run(policy, _limits())


@_NATIVE
def test_visited_budget_counts_exclusions_and_rejects_one_over(tmp_path, monkeypatch):
    from monthasdevmind.knowledge._strict_windows import _Windows

    count = 8192

    def names(self, fd):
        return (f".git-{index}" for index in range(count))

    policy = _policy(
        tmp_path, extra_rules=(ExclusionRule(".git-*", RuleScope.DIRECTORY),)
    )
    monkeypatch.setattr(_Windows, "names", names)
    monkeypatch.setattr(strict._StrictInventory, "_observe", _forbidden)
    assert _paths(planning._plan_initial_dry_run(policy, _limits())) == ()
    count += 1
    with pytest.raises(IndexingError, match=": limit"):
        planning._plan_initial_dry_run(policy, _limits())


@_NATIVE
def test_evidence_limits_are_inclusive_before_initial_target_cap(tmp_path, monkeypatch):
    policy = _policy(tmp_path)
    native = strict._strict_inventory(policy)
    count, one_over = 1024, False
    observed = []

    def inventory(*args, **kwargs):
        return replace(
            native,
            files=tuple(f"{i:04d}.py" for i in range(count)),
            visited_entries=count,
        )

    def observe(self, path, remaining):
        index = int(path[:4])
        size = _MIB if index < 64 else int(one_over and index == 64)
        observed.append((size, remaining))
        return (1, b"\x01" * 16), size, 1, "0" * 64

    monkeypatch.setattr(evidence, "_strict_inventory", inventory)
    monkeypatch.setattr(strict._StrictInventory, "_observe", observe)
    args = {"max_visited": 8192, "max_eligible": 1024, "max_source_bytes": 64 * _MIB}
    # These boundaries are tested at evidence collection: 1,024 sources and
    # 64 MiB cannot both be admitted by a 24-target plan with a 1 MiB file cap.
    accepted = evidence._collect_evidence(policy, **args)
    assert len(accepted.observations) == 1024
    assert observed[64] == (0, 0)
    assert sum(item.size_bytes for item in accepted.snapshot.files) == 64 * _MIB
    monkeypatch.setattr(snapshot.RepositorySnapshot, "build", _forbidden)
    one_over = True
    observed.clear()
    with pytest.raises(IndexingError, match=": limit"):
        evidence._collect_evidence(policy, **args)
    assert len(observed) == 65 and observed[-1] == (1, 0)
    count += 1
    observed.clear()
    with pytest.raises(IndexingError, match=": limit"):
        evidence._collect_evidence(policy, **args)
    assert not observed


@_NATIVE
def test_byte_budget_stops_before_read_and_never_issues_partial_plan(
    tmp_path, monkeypatch
):
    from monthasdevmind.knowledge._strict_windows import _Windows

    (tmp_path / "a.py").write_bytes(b"one")
    (tmp_path / "b.py").write_bytes(b"two")
    policy = _policy(tmp_path)
    assert _paths(
        planning._plan_initial_dry_run(policy, _limits(max_source_bytes=6))
    ) == (
        "a.py",
        "b.py",
    )
    read = _Windows.read
    requests = []

    def record(self, fd, size):
        requests.append(size)
        return read(self, fd, size)

    monkeypatch.setattr(_Windows, "read", record)
    monkeypatch.setattr(planning, "_make_plan", _forbidden)
    with pytest.raises(IndexingError, match=": limit"):
        planning._plan_initial_dry_run(policy, _limits(max_source_bytes=5))
    assert requests == [3]


@_NATIVE
@pytest.mark.parametrize("category", ["cancelled", "timeout"])
def test_cooperative_stop_during_walk_is_not_partial(tmp_path, monkeypatch, category):
    (tmp_path / "a.py").touch()
    ticks = iter((0, 0, 61))
    monkeypatch.setattr(planning, "monotonic", lambda: next(ticks))
    monkeypatch.setattr(strict._StrictInventory, "_observe", _forbidden)
    monkeypatch.setattr(planning, "_make_plan", _forbidden)
    checkpoints = iter((False, True))
    cancelled = (lambda: next(checkpoints)) if category == "cancelled" else None
    with pytest.raises(IndexingError, match=rf": {category}\.$"):
        planning._plan_initial_dry_run(
            _policy(tmp_path), _limits(), cancelled=cancelled
        )


def _collect_for_planning(tmp_path):
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    policy = _policy(tmp_path)
    collection = object()
    batch = evidence._collect_evidence(
        policy,
        max_visited=8192,
        max_eligible=1024,
        max_source_bytes=64 * _MIB,
        collection=collection,
    )
    return policy, collection, batch


@_NATIVE
def test_initial_targets_consume_captured_identity_without_filesystem_io(
    tmp_path, monkeypatch
):
    policy, collection, batch = _collect_for_planning(tmp_path)
    calls = []

    def recording(*args, **kwargs):
        calls.append(args)

    for owner, name in (
        (os, "stat"),
        (os, "lstat"),
        (os, "scandir"),
        (pathlib.Path, "resolve"),
        (pathlib.Path, "stat"),
        (evidence, "compute_repository_identity"),
        (evidence, "_canonical_identity"),
    ):
        monkeypatch.setattr(owner, name, recording)
    targets = planning._initial_targets(batch, policy, collection)
    assert calls == []
    assert [target.path for target in targets] == ["a.py"]


@_NATIVE
def test_initial_targets_reject_captured_identity_mismatch(tmp_path):
    policy, collection, batch = _collect_for_planning(tmp_path)
    tampered = replace(batch, _identity="v1:" + "0" * 64)
    with pytest.raises(IndexingError) as caught:
        planning._initial_targets(tampered, policy, collection)
    assert caught.value.category == "invalid_plan"


@_NATIVE
def test_identity_failure_in_planning_is_incomplete_and_yields_no_plan(
    tmp_path, monkeypatch
):
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")

    def failing(root):
        raise OSError("unclassified")

    monkeypatch.setattr(evidence, "compute_repository_identity", failing)
    monkeypatch.setattr(planning, "_make_plan", _forbidden)
    with pytest.raises(IndexingError) as caught:
        planning._plan_initial_dry_run(_policy(tmp_path), _limits())
    assert caught.value.category == "incomplete"


@_NATIVE
def test_initial_plan_issues_no_receipt_readiness_or_mutation(tmp_path, monkeypatch):
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    monkeypatch.setattr(SQLiteKnowledgeStore, "apply_batch", _forbidden)
    monkeypatch.setattr(ProviderRegistry, "resolve", _forbidden)
    plan = planning._plan_initial_dry_run(_policy(tmp_path), _limits())
    assert plan.dry_run is True
    assert plan.mode == "initial"
    with pytest.raises(IndexingError):
        PublicationReceipt()
    with pytest.raises(IndexingError):
        ReadinessPublication()
