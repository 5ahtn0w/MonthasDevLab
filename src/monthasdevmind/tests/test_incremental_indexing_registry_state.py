"""Structural transition tests over existing manifest models.

Synthetic fixtures below are non-authoritative test data. They establish only
structural transitions of the private manifest state and never trusted
publication, recovery authority or readiness.
"""

import builtins
import dataclasses
import os
import pathlib
import sqlite3
from dataclasses import FrozenInstanceError, replace
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from uuid import UUID

import pytest

from monthasdevmind.knowledge import indexing
from monthasdevmind.knowledge.changes import FileFingerprint
from monthasdevmind.knowledge.embedding_contract import EmbeddingSpace
from monthasdevmind.knowledge.embeddings import ProviderRegistry
from monthasdevmind.knowledge.indexing import (
    IndexingError,
    PublicationReceipt,
    ReadinessPublication,
)
from monthasdevmind.knowledge.indexing._manifest_codec import (
    _decode_manifest,
    _encode_manifest,
)
from monthasdevmind.knowledge.indexing._manifest_commitments import _document_sha256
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
from monthasdevmind.knowledge.snapshot import RepositorySnapshot
from monthasdevmind.knowledge.store.models import DocumentRecord, StoreToken

_JOB = "01234567-abcd-4567-89ab-0123456789ab"
_TIME = "2026-12-12T08:00:00.000000Z"
_UTC = datetime.fromisoformat(_TIME)
_EMPTY = sha256(b"").hexdigest()


def _physical(suffix):
    return _PhysicalIdentity("ntfs_file_id_v1", "1" * 16, suffix * 32)


@pytest.fixture
def binding():
    return _ManifestBinding(
        UUID(int=1),
        "C:\\Private_fixture",
        _physical("2"),
        "v1:" + sha256(b"c:\\private_fixture").hexdigest(),
        "p1:" + "3" * 64,
        "full_repository",
        EmbeddingSpace(provider="test", model="fixture", version="v1", dimension=2),
        "4" * 64,
        _physical("5"),
        _physical("6"),
        UUID(int=2),
    )


def _token(binding, revision):
    return StoreToken(
        binding.store_epoch, binding.repository_id, binding.policy_fingerprint, revision
    )


def _observed(token, entries):
    snapshot = RepositorySnapshot.build(
        files=tuple(entry.fingerprint for entry in entries),
        policy_fingerprint=token.policy_fingerprint,
        collected_at=_UTC,
    )
    return _ConfirmedInventory(token, snapshot.snapshot_id, _TIME, entries)


def _empty_entry(binding, name="empty.py", generation=1):
    raw = b""
    document = DocumentRecord(
        1,
        binding.repository_id,
        Path(name),
        sha256(raw).hexdigest(),
        len(raw),
        binding.policy_fingerprint,
        binding.pipeline_fingerprint,
        generation,
        _UTC,
        _UTC,
        0,
        0,
        None,
        binding.space,
        {},
    )
    return _InventoryEntry(
        FileFingerprint(name, _EMPTY, 0, 5),
        generation,
        0,
        0,
        _document_sha256(document, (), ()),
    )


def _known_empty(binding):
    return _Manifest(
        binding,
        1,
        "known_empty",
        _ConfirmedInventory(_token(binding, 0), None, None, ()),
        None,
        None,
    )


def _intent_pending(binding):
    pre = _known_empty(binding).confirmed
    entry = _empty_entry(binding)
    post = _observed(_token(binding, 1), (entry,))
    targets = (
        _Target(
            entry.fingerprint.relative_path,
            "upsert",
            _CAS(None, 0),
            entry.document_sha256,
        ),
    )
    return _PendingIntent(
        _JOB,
        _TIME,
        pre.token,
        _inventory_sha256(pre),
        post,
        targets,
        _targets_sha256(pre.token, post.token, targets),
        0,
    )


@pytest.fixture
def known_empty(binding):
    return _known_empty(binding)


@pytest.fixture
def intent(binding):
    return _Manifest(
        binding,
        2,
        "recovery_required",
        _known_empty(binding).confirmed,
        _intent_pending(binding),
        None,
    )


def test_t1_valid_initial_structural_state(known_empty):
    assert known_empty.state == "known_empty"
    assert known_empty.confirmed.snapshot_id is None
    assert known_empty.confirmed.token.store_revision == 0


def test_t2_valid_confirmed_structural_state(binding, intent):
    confirmed = _Manifest(binding, 3, "confirmed", intent.pending.expected, None, None)
    assert confirmed.state == "confirmed"
    assert confirmed.confirmed.snapshot_id is not None
    assert confirmed.pending is None


def test_t3_valid_pending_intent(intent):
    assert intent.state == "recovery_required"
    assert intent.pending.recovery_attempts == 0
    assert intent.pending.expected.token.store_revision == 1


def test_t4_invalid_transitions_fail_closed(binding, known_empty, intent):
    cases = [
        (2, "known_empty", known_empty.confirmed, intent.pending, None),
        (3, "confirmed", intent.pending.expected, intent.pending, None),
        (2, "recovery_required", known_empty.confirmed, None, None),
        (3, "quarantined", known_empty.confirmed, None, None),
        (3, "confirmed", intent.pending.expected, None, "ownership"),
    ]
    for sequence, state, confirmed, pending, code in cases:
        with pytest.raises(IndexingError):
            _Manifest(binding, sequence, state, confirmed, pending, code)


def test_t5_duplicate_intent_over_applied_state_is_rejected(binding, intent):
    with pytest.raises(IndexingError):
        _Manifest(
            binding,
            3,
            "recovery_required",
            intent.pending.expected,
            intent.pending,
            None,
        )


def test_t6_stale_epoch_pending_is_rejected(binding, known_empty, intent):
    stale = replace(
        intent.pending,
        pre_token=StoreToken(
            UUID(int=99), binding.repository_id, binding.policy_fingerprint, 0
        ),
    )
    with pytest.raises(IndexingError):
        _Manifest(binding, 2, "recovery_required", known_empty.confirmed, stale, None)


def test_t7_unknown_commit_never_implies_success(binding, intent):
    assert intent.state == "recovery_required"
    with pytest.raises(IndexingError):
        _Manifest(
            binding, 3, "confirmed", intent.pending.expected, intent.pending, None
        )


def test_t8_recovery_budget_is_bounded_and_no_replay_method_exists(intent):
    for attempts in (0, 3):
        assert (
            replace(intent.pending, recovery_attempts=attempts).recovery_attempts
            == attempts
        )
    with pytest.raises(IndexingError):
        replace(intent.pending, recovery_attempts=4)
    for name in ("apply", "replay", "retry", "apply_batch"):
        assert not hasattr(_Manifest, name)
        assert not hasattr(_PendingIntent, name)


def test_t9_recovery_without_evidence_stays_unresolved(binding, known_empty, intent):
    assert intent.pending is not None
    assert intent.state != "confirmed"
    with pytest.raises(IndexingError):
        _Manifest(binding, 3, "quarantined", known_empty.confirmed, None, None)


def test_t10_invalid_inventory_digest_is_rejected(binding, known_empty, intent):
    with pytest.raises(IndexingError):
        _InventoryEntry(
            FileFingerprint("empty.py", _EMPTY, 0, 5), 1, 0, 0, "not-a-digest"
        )
    wrong = replace(intent.pending, pre_inventory_sha256="0" * 64)
    with pytest.raises(IndexingError):
        _Manifest(binding, 2, "recovery_required", known_empty.confirmed, wrong, None)


def test_t11_foreign_repository_claim_is_rejected(binding):
    foreign = StoreToken(
        binding.store_epoch, "v1:" + "0" * 64, binding.policy_fingerprint, 0
    )
    with pytest.raises(IndexingError):
        _Manifest(
            binding,
            1,
            "known_empty",
            _ConfirmedInventory(foreign, None, None, ()),
            None,
            None,
        )


def test_t12_transitions_are_deterministic(binding):
    first = _encode_manifest(
        _Manifest(
            binding,
            2,
            "recovery_required",
            _known_empty(binding).confirmed,
            _intent_pending(binding),
            None,
        )
    )
    second = _encode_manifest(
        _Manifest(
            binding,
            2,
            "recovery_required",
            _known_empty(binding).confirmed,
            _intent_pending(binding),
            None,
        )
    )
    assert first == second
    assert _encode_manifest(_decode_manifest(first)) == first


def test_t13_inputs_are_immutable(intent):
    with pytest.raises(FrozenInstanceError):
        intent.state = "confirmed"
    with pytest.raises(FrozenInstanceError):
        intent.pending.recovery_attempts = 1
    assert intent.pending.recovery_attempts == 0


def test_t14_to_t16_no_filesystem_sqlite_or_provider_io(binding, tmp_path, monkeypatch):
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
        (ProviderRegistry, "resolve"),
    ):
        monkeypatch.setattr(owner, name, forbidden(f"{owner.__name__}.{name}"))
    monkeypatch.chdir(tmp_path)
    manifest = _Manifest(
        binding,
        2,
        "recovery_required",
        _known_empty(binding).confirmed,
        _intent_pending(binding),
        None,
    )
    assert _decode_manifest(_encode_manifest(manifest)) == manifest
    monkeypatch.undo()
    assert sorted(tmp_path.iterdir()) == before


def test_t17_to_t19_no_receipt_authorization_or_readiness(intent):
    assert not hasattr(_Manifest, "authorize")
    assert not hasattr(intent, "receipt")
    with pytest.raises(IndexingError):
        PublicationReceipt()
    with pytest.raises(IndexingError):
        ReadinessPublication()


def test_t20_no_public_api_is_added():
    assert "_Manifest" not in indexing.__all__
    assert "_PendingIntent" not in indexing.__all__
    assert dataclasses.is_dataclass(_Manifest)
