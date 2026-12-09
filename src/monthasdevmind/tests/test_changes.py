import dataclasses
import json
from pathlib import PurePosixPath, PureWindowsPath

import pytest

from monthasdevmind.knowledge import changes
from monthasdevmind.knowledge.changes import (
    BaselineConflictError,
    ChangeDetectionError,
    ChangeSet,
    CorruptedStateStoreError,
    ExcludedFile,
    FileFingerprint,
    IncompleteSnapshotError,
    PolicyFingerprintMismatchError,
    RepositoryIdentityMismatchError,
    StateStoreError,
    UnsupportedSchemaError,
)

HASH = "a" * 64


def make_fp(path: object = "src/a.py", **overrides: object) -> FileFingerprint:
    values: dict[str, object] = {
        "relative_path": path,
        "content_hash": HASH,
        "size_bytes": 10,
        "mtime_ns": 5,
    }
    values.update(overrides)
    return FileFingerprint(**values)  # type: ignore[arg-type]


def make_cs(**overrides: object) -> ChangeSet:
    values: dict[str, object] = {
        "added": (),
        "modified": (),
        "deleted": (),
        "unchanged": (),
        "snapshot_id": "s2",
        "previous_snapshot_id": "s1",
    }
    values.update(overrides)
    return ChangeSet(**values)  # type: ignore[arg-type]


def test_valid_fingerprint_is_frozen_and_normalized() -> None:
    fp = make_fp(PureWindowsPath("src/a.py"))
    assert fp.relative_path == "src/a.py"
    with pytest.raises(dataclasses.FrozenInstanceError):
        fp.size_bytes = 1  # type: ignore[misc]


def test_fingerprint_accepts_purepath() -> None:
    assert make_fp(PurePosixPath("a/b.py")).relative_path == "a/b.py"


@pytest.mark.parametrize(
    "bad", ["", "A" * 64, "a" * 63, "a" * 65, "g" * 64, " " + "a" * 63]
)
def test_invalid_content_hash(bad: str) -> None:
    with pytest.raises(ValueError):
        make_fp(content_hash=bad)


def test_content_hash_type() -> None:
    with pytest.raises(TypeError):
        make_fp(content_hash=None)


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "/etc/passwd",
        "C:/x.py",
        "a\\b.py",
        "../x.py",
        "a/../x.py",
        "a//b.py",
        "./a.py",
        "a/./b.py",
        "a/",
        "a\x00b",
    ],
)
def test_invalid_relative_paths(bad: str) -> None:
    with pytest.raises(ValueError):
        make_fp(bad)


def test_relative_path_type() -> None:
    with pytest.raises(TypeError):
        make_fp(123)


@pytest.mark.parametrize("field,value", [("size_bytes", -1), ("mtime_ns", -1)])
def test_invalid_numbers(field: str, value: int) -> None:
    with pytest.raises(ValueError):
        make_fp(**{field: value})


@pytest.mark.parametrize("field", ["size_bytes", "mtime_ns"])
@pytest.mark.parametrize("value", [True, 1.5, "1"])
def test_numbers_type(field: str, value: object) -> None:
    with pytest.raises(TypeError):
        make_fp(**{field: value})


def test_fingerprint_serialization_deterministic_roundtrip() -> None:
    fp = make_fp()
    data = fp.to_dict()
    assert list(data) == ["relative_path", "content_hash", "size_bytes", "mtime_ns"]
    assert json.dumps(data) == json.dumps(make_fp().to_dict())
    assert FileFingerprint.from_dict(data) == fp


def test_empty_changeset_bootstrap() -> None:
    cs = make_cs(previous_snapshot_id=None)
    assert cs.is_bootstrap
    assert not cs.has_changes
    assert cs.newly_excluded == ()


def test_changeset_with_entries_sorted() -> None:
    cs = make_cs(
        added=["b.py", "a.py"],
        modified=[PurePosixPath("z.py")],
        deleted=("d.py",),
        unchanged=["u/2.py", "u/1.py"],
        newly_excluded=[ExcludedFile("x.py", "too_large"), ExcludedFile("e.py", "r")],
    )
    assert cs.added == ("a.py", "b.py")
    assert cs.modified == ("z.py",)
    assert cs.unchanged == ("u/1.py", "u/2.py")
    assert [e.relative_path for e in cs.newly_excluded] == ["e.py", "x.py"]
    assert not cs.is_bootstrap
    assert cs.has_changes


def test_changeset_serialization_deterministic() -> None:
    a = make_cs(added=["b.py", "a.py"], modified=["m.py"])
    b = make_cs(added=["a.py", "b.py"], modified=["m.py"])
    assert a == b
    assert json.dumps(a.to_dict()) == json.dumps(b.to_dict())
    assert a.to_dict()["schema_version"] == changes.SCHEMA_VERSION


def test_duplicate_paths_rejected() -> None:
    with pytest.raises(ValueError):
        make_cs(added=["a.py", "a.py"])
    with pytest.raises(ValueError):
        make_cs(newly_excluded=[ExcludedFile("a.py", "r"), ExcludedFile("a.py", "r")])


def test_overlapping_categories_rejected() -> None:
    with pytest.raises(ValueError):
        make_cs(added=["a.py"], deleted=["a.py"])
    with pytest.raises(ValueError):
        make_cs(modified=["a.py"], unchanged=["a.py"])
    with pytest.raises(ValueError):
        make_cs(deleted=["a.py"], newly_excluded=[ExcludedFile("a.py", "r")])


def test_bootstrap_requires_empty_collections() -> None:
    with pytest.raises(ValueError):
        make_cs(previous_snapshot_id=None, added=["a.py"])
    with pytest.raises(ValueError):
        make_cs(previous_snapshot_id=None, newly_excluded=[ExcludedFile("a.py", "r")])


def test_changeset_invalid_inputs() -> None:
    with pytest.raises(ValueError):
        make_cs(snapshot_id="")
    with pytest.raises(ValueError):
        make_cs(previous_snapshot_id=" ")
    with pytest.raises(TypeError):
        make_cs(added="a.py")
    with pytest.raises(TypeError):
        make_cs(newly_excluded=["a.py"])
    with pytest.raises(ValueError):
        make_cs(added=["../a.py"])


def test_changeset_is_frozen() -> None:
    with pytest.raises(dataclasses.FrozenInstanceError):
        make_cs().snapshot_id = "x"  # type: ignore[misc]


def test_excluded_file_validation() -> None:
    with pytest.raises(ValueError):
        ExcludedFile("a.py", "")
    with pytest.raises(ValueError):
        ExcludedFile("/a.py", "r")


def test_exception_hierarchy() -> None:
    direct = [
        IncompleteSnapshotError,
        PolicyFingerprintMismatchError,
        BaselineConflictError,
        RepositoryIdentityMismatchError,
        StateStoreError,
    ]
    for exc in direct:
        assert issubclass(exc, ChangeDetectionError)
    assert issubclass(ChangeDetectionError, Exception)
    assert issubclass(CorruptedStateStoreError, StateStoreError)
    assert issubclass(UnsupportedSchemaError, StateStoreError)
    assert not issubclass(IncompleteSnapshotError, StateStoreError)
