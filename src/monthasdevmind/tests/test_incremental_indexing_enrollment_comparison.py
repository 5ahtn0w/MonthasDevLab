import builtins
import dataclasses
import os
import pathlib
import sqlite3
from hashlib import sha256
from uuid import UUID

import pytest

from monthasdevmind.knowledge import indexing
from monthasdevmind.knowledge.embedding_contract import EmbeddingSpace
from monthasdevmind.knowledge.indexing import (
    IndexingError,
    PublicationReceipt,
    ReadinessPublication,
)
from monthasdevmind.knowledge.indexing._enrollment_comparison import (
    _enrollment_claims_match,
)
from monthasdevmind.knowledge.indexing._manifest_models import (
    _ManifestBinding,
    _PhysicalIdentity,
)

LOCAL_ROOT = "C:\\Private_fixture"
FOREIGN_ROOT = "D:\\Other_fixture"
LOCAL_REPOSITORY = "v1:" + sha256(b"c:\\private_fixture").hexdigest()
FOREIGN_REPOSITORY = "v1:" + sha256(b"d:\\other_fixture").hexdigest()


def _physical(suffix):
    return _PhysicalIdentity("ntfs_file_id_v1", "1" * 16, suffix * 32)


def _fields(**overrides):
    values = {
        "enrollment_id": UUID(int=1),
        "canonical_root": LOCAL_ROOT,
        "root_identity": _physical("2"),
        "repository_id": LOCAL_REPOSITORY,
        "policy_fingerprint": "p1:" + "3" * 64,
        "scope": "full_repository",
        "space": EmbeddingSpace(
            provider="test", model="fixture", version="v1", dimension=2
        ),
        "pipeline_fingerprint": "4" * 64,
        "store_identity": _physical("5"),
        "gate_identity": _physical("6"),
        "store_epoch": UUID(int=2),
    }
    values.update(overrides)
    return values


def _claim(**overrides):
    return _ManifestBinding(**_fields(**overrides))


class _AlwaysEqual:
    def __eq__(self, other):
        return True


class _Subclassed(_ManifestBinding):
    __slots__ = ()


def test_equal_structural_claims_match():
    assert _enrollment_claims_match(_claim(), _claim()) is True


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("enrollment_id", UUID(int=3)),
        ("root_identity", _physical("7")),
        ("policy_fingerprint", "p1:" + "5" * 64),
        (
            "space",
            EmbeddingSpace(provider="test", model="fixture", version="v1", dimension=3),
        ),
        ("pipeline_fingerprint", "5" * 64),
        ("store_identity", _physical("8")),
        ("gate_identity", _physical("9")),
        ("store_epoch", UUID(int=5)),
    ],
)
def test_changing_one_binding_field_causes_mismatch(field, value):
    assert _enrollment_claims_match(_claim(), _claim(**{field: value})) is False


def test_different_canonical_root_with_its_own_repository_id_mismatches():
    foreign = _claim(canonical_root=FOREIGN_ROOT, repository_id=FOREIGN_REPOSITORY)
    assert _enrollment_claims_match(_claim(), foreign) is False


def test_repository_id_alone_cannot_vary_without_root():
    with pytest.raises(IndexingError):
        _claim(repository_id=FOREIGN_REPOSITORY)


def test_scope_has_no_alternative_valid_value():
    with pytest.raises(IndexingError):
        _claim(scope="filtered")


@pytest.mark.parametrize(
    "invalid",
    [
        None,
        "claim",
        b"claim",
        _fields(),
        (_claim(),),
        _physical("2"),
        _AlwaysEqual(),
        _Subclassed(**_fields()),
    ],
    ids=[
        "none",
        "str",
        "bytes",
        "dict",
        "tuple",
        "physical_identity",
        "always_equal",
        "subclass",
    ],
)
def test_invalid_input_types_return_false_on_either_side(invalid):
    claim = _claim()
    assert _enrollment_claims_match(invalid, claim) is False
    assert _enrollment_claims_match(claim, invalid) is False


def test_missing_input_is_rejected_by_signature():
    with pytest.raises(TypeError):
        _enrollment_claims_match(_claim())


def test_repeated_comparison_is_deterministic():
    first, second = _claim(), _claim()
    results = [_enrollment_claims_match(first, second) for _ in range(3)]
    assert results == [True, True, True]
    assert _enrollment_claims_match(second, first) is True
    changed = _claim(policy_fingerprint="p1:" + "5" * 64)
    assert [_enrollment_claims_match(first, changed) for _ in range(3)] == [
        False,
        False,
        False,
    ]


def test_inputs_are_not_mutated_by_comparison():
    manifest_claim, enrollment_claim = _claim(), _claim(enrollment_id=UUID(int=3))
    before = (
        dataclasses.astuple(manifest_claim),
        dataclasses.astuple(enrollment_claim),
    )
    _enrollment_claims_match(manifest_claim, enrollment_claim)
    assert before == (
        dataclasses.astuple(manifest_claim),
        dataclasses.astuple(enrollment_claim),
    )
    with pytest.raises(dataclasses.FrozenInstanceError):
        manifest_claim.enrollment_id = UUID(int=9)


def test_comparison_performs_no_filesystem_store_or_persistence_io(
    tmp_path, monkeypatch
):
    manifest_claim, enrollment_claim = _claim(), _claim()
    before = sorted(tmp_path.iterdir())

    def forbidden(name):
        def recording(*args, **kwargs):
            raise AssertionError(name)

        return recording

    for owner, name in (
        (builtins, "open"),
        (os, "stat"),
        (os, "lstat"),
        (os, "scandir"),
        (os.path, "realpath"),
        (pathlib.Path, "resolve"),
        (pathlib.Path, "stat"),
        (sqlite3, "connect"),
    ):
        monkeypatch.setattr(owner, name, forbidden(f"{owner.__name__}.{name}"))
    monkeypatch.chdir(tmp_path)
    assert _enrollment_claims_match(manifest_claim, enrollment_claim) is True
    assert (
        _enrollment_claims_match(manifest_claim, _claim(gate_identity=_physical("9")))
        is False
    )
    monkeypatch.undo()
    assert sorted(tmp_path.iterdir()) == before


def test_foreign_always_equal_object_is_not_promoted_to_enrollment():
    claim = _claim()
    assert (claim == _AlwaysEqual()) is True
    assert _enrollment_claims_match(claim, _AlwaysEqual()) is False
    assert _enrollment_claims_match(_AlwaysEqual(), claim) is False


def test_comparison_returns_plain_bool_and_issues_no_authority():
    result = _enrollment_claims_match(_claim(), _claim())
    assert type(result) is bool
    assert not isinstance(result, (PublicationReceipt, ReadinessPublication))
    with pytest.raises(IndexingError):
        PublicationReceipt()
    with pytest.raises(IndexingError):
        ReadinessPublication()


def test_comparison_is_not_exported_publicly():
    assert "_enrollment_claims_match" not in indexing.__all__
    assert not hasattr(indexing, "_enrollment_claims_match")
