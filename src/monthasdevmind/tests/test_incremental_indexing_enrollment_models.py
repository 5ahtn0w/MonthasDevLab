import builtins
import os
import pathlib
import sqlite3
from dataclasses import FrozenInstanceError
from hashlib import sha256
from types import SimpleNamespace
from uuid import UUID

import pytest

from monthasdevmind.knowledge.embedding_contract import EmbeddingSpace
from monthasdevmind.knowledge.indexing import (
    IndexingError,
    PublicationReceipt,
    ReadinessPublication,
)
from monthasdevmind.knowledge.indexing._identity_claims import _identity_claim_matches
from monthasdevmind.knowledge.indexing._manifest_models import (
    _ManifestBinding,
    _PhysicalIdentity,
)

FOREIGN_ROOT = "D:\\Other_fixture"


def _fields(**overrides):
    values = {
        "enrollment_id": UUID(int=1),
        "canonical_root": "C:\\Private_fixture",
        "root_identity": _PhysicalIdentity("ntfs_file_id_v1", "1" * 16, "2" * 32),
        "repository_id": "v1:" + sha256(b"c:\\private_fixture").hexdigest(),
        "policy_fingerprint": "p1:" + "3" * 64,
        "scope": "full_repository",
        "space": EmbeddingSpace(
            provider="test", model="fixture", version="v1", dimension=2
        ),
        "pipeline_fingerprint": "4" * 64,
        "store_identity": _PhysicalIdentity("ntfs_file_id_v1", "1" * 16, "5" * 32),
        "gate_identity": _PhysicalIdentity("ntfs_file_id_v1", "1" * 16, "6" * 32),
        "store_epoch": UUID(int=2),
    }
    values.update(overrides)
    return values


def _claim(**overrides):
    return _ManifestBinding(**_fields(**overrides))


def test_valid_structural_claim_is_constructed():
    claim = _claim()
    assert isinstance(claim, _ManifestBinding)
    assert claim.scope == "full_repository"


def test_missing_required_field_is_rejected():
    values = _fields()
    del values["scope"]
    with pytest.raises(TypeError):
        _ManifestBinding(**values)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("enrollment_id", "00000000-0000-0000-0000-000000000001"),
        ("canonical_root", 1),
        ("root_identity", "ntfs_file_id_v1"),
        ("repository_id", None),
        ("policy_fingerprint", b"p1:" + b"3" * 64),
        ("scope", None),
        ("space", SimpleNamespace(provider="test")),
        ("pipeline_fingerprint", 4),
        ("store_identity", None),
        ("gate_identity", "gate"),
        ("store_epoch", "00000000-0000-0000-0000-000000000002"),
    ],
)
def test_incorrect_field_type_is_rejected(field, value):
    with pytest.raises(IndexingError) as caught:
        _claim(**{field: value})
    assert "C:\\Private_fixture" not in str(caught.value)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("repository_id", "v1:ABC"),
        ("repository_id", "v1:" + "0" * 63),
        ("policy_fingerprint", "p1:" + "3" * 63),
        ("policy_fingerprint", "P1:" + "3" * 64),
        ("pipeline_fingerprint", "not-a-digest"),
        ("pipeline_fingerprint", "4" * 65),
    ],
)
def test_malformed_identifier_or_fingerprint_is_rejected(field, value):
    with pytest.raises(IndexingError):
        _claim(**{field: value})


@pytest.mark.parametrize(
    "field", ["enrollment_id", "store_epoch"], ids=["enrollment", "store_epoch"]
)
def test_zero_uuid_is_rejected(field):
    with pytest.raises(IndexingError):
        _claim(**{field: UUID(int=0)})


@pytest.mark.parametrize(
    "space",
    [
        {},
        SimpleNamespace(provider="test", model="fixture", version="v1", dimension=2),
    ],
    ids=["mapping", "namespace_with_same_fields"],
)
def test_invalid_embedding_space_is_rejected(space):
    with pytest.raises(IndexingError):
        _claim(space=space)


@pytest.mark.parametrize("scope", ["filtered", "", "full_repository "])
def test_invalid_scope_is_rejected(scope):
    with pytest.raises(IndexingError):
        _claim(scope=scope)


def test_claim_is_frozen_and_has_no_dynamic_attributes():
    claim = _claim()
    with pytest.raises(FrozenInstanceError):
        claim.enrollment_id = UUID(int=9)
    # Attributo non dichiarato su frozen+slots: FrozenInstanceError o TypeError secondo la patch di CPython.
    with pytest.raises((FrozenInstanceError, TypeError)):
        claim.extra = 1
    assert not hasattr(claim, "__dict__")


def test_equal_fields_produce_equal_claims():
    first, second = _claim(), _claim()
    assert first == second
    assert hash(first) == hash(second)
    assert first != _claim(enrollment_id=UUID(int=7))


def test_identity_claim_comparison_uses_pure_helper():
    claim = _claim()
    assert _identity_claim_matches(claim.repository_id, claim.repository_id) is True
    assert _identity_claim_matches(claim.repository_id, "v1:" + "b" * 64) is False


def test_foreign_identity_claim_is_structurally_valid_but_unequal():
    local = _claim()
    foreign = _claim(
        canonical_root=FOREIGN_ROOT,
        repository_id="v1:" + sha256(b"d:\\other_fixture").hexdigest(),
    )
    assert foreign.repository_id != local.repository_id
    assert _identity_claim_matches(foreign.repository_id, local.repository_id) is False


def test_claim_construction_performs_no_filesystem_store_or_persistence_io(
    tmp_path, monkeypatch
):
    before = sorted(tmp_path.iterdir())

    def record(name):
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
        monkeypatch.setattr(owner, name, record(f"{owner.__name__}.{name}"))
    monkeypatch.chdir(tmp_path)
    _claim()
    monkeypatch.undo()
    assert sorted(tmp_path.iterdir()) == before


def test_claim_exposes_no_trust_or_authority_capability():
    claim = _claim()
    for name in ("issue", "verify", "persist", "authorize", "trusted", "receipt"):
        assert not hasattr(_ManifestBinding, name)
        assert not hasattr(claim, name)
    assert not isinstance(claim, (PublicationReceipt, ReadinessPublication))


def test_receipt_and_readiness_cannot_be_created_from_claims():
    with pytest.raises(IndexingError):
        PublicationReceipt()
    with pytest.raises(IndexingError):
        ReadinessPublication()
