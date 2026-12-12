import hashlib
import os
import sys
import traceback
from dataclasses import FrozenInstanceError
from types import SimpleNamespace

import pytest

from monthasdevmind.knowledge import _strict_source as strict
from monthasdevmind.knowledge import snapshot, state_store
from monthasdevmind.knowledge.changes import FileFingerprint, IncompleteSnapshotError
from monthasdevmind.knowledge.comparison import compare_snapshots
from monthasdevmind.knowledge.embeddings import ProviderRegistry
from monthasdevmind.knowledge.indexing import _evidence as evidence
from monthasdevmind.knowledge.policy import FileAccessPolicy, PolicyConfig, ReasonCode
from monthasdevmind.knowledge.store import SQLiteKnowledgeStore

_NS = 1_750_000_000_123_456_700
_NATIVE = pytest.mark.skipif(sys.platform != "win32", reason="Native Windows NTFS")


def _policy(root, **options):
    return FileAccessPolicy(PolicyConfig(root.resolve(strict=True), **options))


def _collect(policy, *, visits=8192, files=1024, size=64 * 1024 * 1024):
    return evidence._collect_evidence(
        policy, max_visited=visits, max_eligible=files, max_source_bytes=size
    )


def _forbidden(*args, **kwargs):
    pytest.fail("Unexpected I/O")


@pytest.mark.parametrize("platform", ["linux", "darwin"])
def test_platform_gate_is_first(monkeypatch, platform):
    monkeypatch.setattr(strict, "sys", SimpleNamespace(platform=platform))
    monkeypatch.setattr(evidence, "_strict_inventory", _forbidden)
    monkeypatch.setattr(strict, "_root", _forbidden)
    with pytest.raises(strict._StrictSourceError) as raised:
        _collect(object(), size=-1)
    assert raised.value.category == (
        "unqualified_platform" if platform == "linux" else "unsupported_platform"
    )
    with pytest.raises(strict._StrictSourceError):
        strict._StrictInventory._observe(object(), "not-read.py", 1)


@_NATIVE
def test_projection_matches_native_f005_metadata_and_pure_comparison(
    tmp_path, monkeypatch
):
    path = tmp_path / "cafe\u0301.py"
    payload = b'\xef\xbb\xbfprint("ok")\r\n'
    path.write_bytes(payload)
    os.utime(path, ns=(_NS, _NS))
    policy = _policy(tmp_path)
    identity = state_store.compute_repository_identity(tmp_path)
    with path.open("rb") as handle:
        mtime = os.fstat(handle.fileno()).st_mtime_ns
    assert mtime == _NS
    monkeypatch.setattr(snapshot, "collect_snapshot", _forbidden)
    monkeypatch.setattr(state_store.RepositoryStateStore, "load_baseline", _forbidden)
    monkeypatch.setattr(state_store.RepositoryStateStore, "commit_baseline", _forbidden)
    monkeypatch.setattr(SQLiteKnowledgeStore, "open", _forbidden)
    monkeypatch.setattr(SQLiteKnowledgeStore, "create", _forbidden)
    monkeypatch.setattr(ProviderRegistry, "resolve", _forbidden)
    before = _collect(policy)
    (item,) = before.observations
    expected = FileFingerprint(
        path.name, hashlib.sha256(payload).hexdigest(), len(payload), mtime
    )
    assert item.kind is evidence._EvidenceKind.PRESENT
    assert item.freshness is evidence._Freshness.POINT_IN_TIME
    assert item.binding is before.binding
    assert before.binding.repository_id == identity
    assert before.binding.scope is evidence._Scope.FULL_REPOSITORY
    assert item.relative_path == path.name
    assert item.fingerprint == expected
    assert before.snapshot == snapshot.RepositorySnapshot.build(
        files=[expected],
        policy_fingerprint=before.binding.policy_fingerprint,
        collected_at=before.snapshot.collected_at,
    )
    backend = strict._backend()
    with strict._root(backend, tmp_path.resolve(strict=True)) as parent:
        fd = backend.child(parent, path.name, directory=False)
        try:
            assert item.opened_identity == backend.metadata(fd)[:2]
        finally:
            backend.close(fd)
    with pytest.raises(FrozenInstanceError):
        item.fingerprint = None
    os.utime(path, ns=(_NS, _NS + 100))
    after = _collect(policy)
    assert before.snapshot.snapshot_id != after.snapshot.snapshot_id
    delta = compare_snapshots(before.snapshot, after.snapshot)
    assert delta.unchanged == (path.name,)
    assert not delta.deleted and not delta.modified
    assert list(tmp_path.iterdir()) == [path]


@_NATIVE
@pytest.mark.parametrize(("index", "value"), [(1, bytes(16)), (5, 1)])
def test_unverified_metadata_is_rejected_before_content(
    tmp_path, monkeypatch, index, value
):
    from monthasdevmind.knowledge._strict_windows import _Windows

    (tmp_path / "data.py").write_bytes(b"secret")
    original = _Windows.metadata

    def metadata(self, fd):
        info = list(original(self, fd))
        if not info[2]:
            info[index] = value
        return tuple(info)

    monkeypatch.setattr(_Windows, "metadata", metadata)
    monkeypatch.setattr(_Windows, "read", _forbidden)
    with pytest.raises(evidence.IndexingError, match="source_changed"):
        _collect(_policy(tmp_path))


@_NATIVE
def test_exclusion_absence_denial_and_alias_are_distinct(tmp_path, monkeypatch):
    from monthasdevmind.knowledge._strict_windows import _Windows

    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "excluded.py").write_bytes(b"secret")
    (tmp_path / ".env").write_bytes(b"secret")
    (tmp_path / "Alias.txt").write_bytes(b"ignored")
    monkeypatch.setattr(_Windows, "read", _forbidden)
    batch = _collect(_policy(tmp_path))
    original = _Windows.child

    def child(self, parent, name, **options):
        if name == "denied.py":
            raise PermissionError("native-secret-marker")
        assert name != "excluded.py"
        return original(self, parent, name, **options)

    monkeypatch.setattr(_Windows, "child", child)
    kind = evidence._EvidenceKind
    for name, expected in (
        (".git/excluded.py", kind.EXCLUDED),
        (".env", kind.EXCLUDED),
        ("gone.py", kind.ABSENT),
        ("denied.py", kind.DENIED),
        ("alias.txt", kind.UNCERTAIN),
        (".git/missing.py", kind.EXCLUDED),
        ("missing.txt", kind.UNCERTAIN),
    ):
        item = batch.check_unobserved(name)
        assert item.kind is expected
        assert item.relative_path == name
        assert item.binding is batch.binding
    excluded = batch.check_unobserved(".git/excluded.py")
    assert excluded.reason is ReasonCode.EXCLUDED_DIRECTORY
    (tmp_path / "gone.py").write_bytes(b"now present")
    assert batch.check_unobserved("gone.py").kind is kind.UNCERTAIN


@_NATIVE
def test_exclusion_never_deletes_and_untrusted_snapshot_is_not_adopted(tmp_path):
    (tmp_path / ".env").write_bytes(b"excluded")
    batch = _collect(_policy(tmp_path))
    finding = batch.check_unobserved(".env")
    fabricated = snapshot.RepositorySnapshot.build(
        files=[FileFingerprint(".env", "1" * 64, 0, 0)],
        policy_fingerprint=batch.binding.policy_fingerprint,
        collected_at=batch.snapshot.collected_at,
    )
    with pytest.raises(IncompleteSnapshotError):
        compare_snapshots(fabricated, batch.snapshot)
    delta = compare_snapshots(
        fabricated, batch.snapshot, exclusions={finding.relative_path: finding.reason}
    )
    assert not delta.deleted
    assert tuple(item.relative_path for item in delta.newly_excluded) == (".env",)
    with pytest.raises(evidence.IndexingError, match="configuration"):
        _collect(fabricated)


@_NATIVE
def test_byte_budget_is_inclusive_and_checked_before_each_read(tmp_path, monkeypatch):
    from monthasdevmind.knowledge._strict_windows import _Windows

    (tmp_path / "a.py").write_bytes(b"a" * 5)
    (tmp_path / "b.py").write_bytes(b"b" * 4)
    (tmp_path / "empty.py").touch()
    policy = _policy(tmp_path)
    original = _Windows.read
    requests = []

    def read(self, fd, size):
        requests.append(size)
        return original(self, fd, size)

    monkeypatch.setattr(_Windows, "read", read)
    accepted = _collect(policy, size=9)
    assert requests == [5, 4]
    assert len(accepted.observations) == 3
    requests.clear()
    monkeypatch.setattr(snapshot.RepositorySnapshot, "build", _forbidden)
    with pytest.raises(evidence.IndexingError, match="limit"):
        _collect(policy, size=8)
    assert requests == [5]


@_NATIVE
def test_incomplete_traversal_cannot_return_a_batch(tmp_path, monkeypatch):
    (tmp_path / "a.py").touch()
    (tmp_path / "b.py").touch()
    policy = _policy(tmp_path)
    assert len(_collect(policy, visits=2, files=2).observations) == 2
    monkeypatch.setattr(strict._StrictInventory, "_observe", _forbidden)
    for limits in ({"files": 1}, {"visits": 1}):
        with pytest.raises(evidence.IndexingError, match="limit") as raised:
            _collect(policy, **limits)
        assert (
            raised.value._evidence_kind is evidence._EvidenceKind.INCOMPLETE_TRAVERSAL
        )


@_NATIVE
def test_hardlink_fails_the_entire_collection_before_content(tmp_path, monkeypatch):
    from monthasdevmind.knowledge._strict_windows import _Windows

    path = tmp_path / "one.py"
    path.write_bytes(b"sample")
    os.link(path, tmp_path / "two.py")
    monkeypatch.setattr(_Windows, "read", _forbidden)
    with pytest.raises(evidence.IndexingError, match="source_denied") as raised:
        _collect(_policy(tmp_path))
    assert raised.value._evidence_kind is evidence._EvidenceKind.INCOMPLETE_TRAVERSAL


@_NATIVE
def test_drift_after_content_read_never_yields_fingerprint(tmp_path, monkeypatch):
    from monthasdevmind.knowledge._strict_windows import _Windows

    (tmp_path / "data.py").write_bytes(b"sample")
    original_read, original_metadata = _Windows.read, _Windows.metadata
    read_handles = set()

    def read(self, fd, size):
        data = original_read(self, fd, size)
        read_handles.add(fd)
        return data

    def metadata(self, fd):
        info = original_metadata(self, fd)
        if fd in read_handles:
            info = (*info[:5], info[5] + 1, info[6])
        return info

    monkeypatch.setattr(_Windows, "read", read)
    monkeypatch.setattr(_Windows, "metadata", metadata)
    monkeypatch.setattr(snapshot.RepositorySnapshot, "build", _forbidden)
    with pytest.raises(evidence.IndexingError, match="source_changed"):
        _collect(_policy(tmp_path))
    assert len(read_handles) == 1


@_NATIVE
def test_replacement_discards_batch_and_clears_exception_chain(tmp_path, monkeypatch):
    from monthasdevmind.knowledge._strict_windows import _Windows

    path = tmp_path / "sensitive-relative.py"
    path.write_bytes(b"source-secret-marker")
    policy = _policy(tmp_path)
    original = strict._StrictInventory._observe

    def replace(self, relative, remaining):
        path.rename(tmp_path / "moved.py")
        path.write_bytes(b"replacement")
        return original(self, relative, remaining)

    monkeypatch.setattr(strict._StrictInventory, "_observe", replace)
    monkeypatch.setattr(_Windows, "read", _forbidden)
    try:
        raise RuntimeError("active-caller-secret-marker")
    except RuntimeError:
        with pytest.raises(evidence.IndexingError, match="source_changed") as raised:
            _collect(policy)
    assert raised.value.__cause__ is raised.value.__context__ is None
    rendered = "".join(traceback.format_exception(raised.value))
    assert not any(
        marker in rendered
        for marker in ("sensitive-relative.py", "secret-marker", str(tmp_path))
    )
