"""Structural registry transition validation over synthetic, non-authoritative states.

These fixtures establish structural shape only. They never represent trusted
publication, recovery success, trusted enrollment, durability or rollback
protection.
"""

import builtins
import dataclasses
import os
import pathlib
import socket
import sqlite3
from dataclasses import replace
from datetime import UTC, datetime
from hashlib import sha256
from types import SimpleNamespace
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
from monthasdevmind.knowledge.indexing import _registry_transitions as transitions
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
from monthasdevmind.knowledge.store.models import StoreToken

_JOB = "01234567-abcd-4567-89ab-0123456789ab"
_TIME = "2026-12-12T08:00:00.000000Z"
_UTC = datetime.fromisoformat(_TIME).replace(tzinfo=UTC)
_EMPTY = sha256(b"").hexdigest()
_VALIDATE = transitions._registry_transition_matches


def _physical(suffix):
    return _PhysicalIdentity("ntfs_file_id_v1", "1" * 16, suffix * 32)


def _binding(enrollment=1):
    return _ManifestBinding(
        UUID(int=enrollment),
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


def _entry(name, generation, digest):
    return _InventoryEntry(
        FileFingerprint(name, _EMPTY, 0, 5), generation, 0, 0, digest
    )


def _confirmed(binding, revision, entries):
    if not entries:
        return _ConfirmedInventory(_token(binding, revision), None, None, ())
    snapshot = RepositorySnapshot.build(
        files=tuple(entry.fingerprint for entry in entries),
        policy_fingerprint=binding.policy_fingerprint,
        collected_at=_UTC,
    )
    return _ConfirmedInventory(
        _token(binding, revision), snapshot.snapshot_id, _TIME, entries
    )


def _intent(pre, post, targets):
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
def chain():
    """Synthetic consecutive states: K0 -> P1 -> C1 -> P2 -> C2."""
    binding = _binding()
    digest_empty = sha256(b"empty").hexdigest()
    digest_new = sha256(b"new").hexdigest()
    pre0 = _confirmed(binding, 0, ())
    post1 = _confirmed(binding, 1, (_entry("empty.py", 1, digest_empty),))
    post2 = _confirmed(
        binding,
        2,
        (
            _entry("empty.py", 1, digest_empty),
            _entry("new.py", 2, digest_new),
        ),
    )
    intent1 = _intent(
        pre0,
        post1,
        (_Target("empty.py", "upsert", _CAS(None, 0), digest_empty),),
    )
    intent2 = _intent(
        post1,
        post2,
        (_Target("new.py", "upsert", _CAS(None, 1), digest_new),),
    )
    return SimpleNamespace(
        binding=binding,
        pre0=pre0,
        post1=post1,
        post2=post2,
        intent1=intent1,
        intent2=intent2,
        k0=_Manifest(binding, 1, "known_empty", pre0, None, None),
        p1=_Manifest(binding, 2, "recovery_required", pre0, intent1, None),
        c1=_Manifest(binding, 3, "confirmed", post1, None, None),
        p2=_Manifest(binding, 4, "recovery_required", post1, intent2, None),
        c2=_Manifest(binding, 5, "confirmed", post2, None, None),
    )


def test_t1_known_empty_to_pending_is_accepted(chain):
    assert _VALIDATE(chain.k0, chain.p1) is True


def test_t2_confirmed_to_pending_is_accepted(chain):
    assert _VALIDATE(chain.c1, chain.p2) is True


def test_t3_pending_to_confirmed_is_accepted_as_shape_only(chain):
    assert _VALIDATE(chain.p1, chain.c1) is True
    assert _VALIDATE(chain.p2, chain.c2) is True


@pytest.mark.parametrize(
    ("previous", "sequence"),
    [("p1", 2), ("p1", 1), ("p1", 4), ("c1", 3), ("c1", 2), ("c1", 6)],
)
def test_t4_t5_t6_sequence_must_advance_by_exactly_one(chain, previous, sequence):
    candidate = replace(chain.c1 if previous == "p1" else chain.p2, sequence=sequence)
    assert _VALIDATE(getattr(chain, previous), candidate) is False


def test_t7_enrollment_binding_mismatch_is_rejected(chain):
    other = replace(chain.c1.binding, enrollment_id=UUID(int=7))
    candidate = replace(chain.c1, binding=other)
    assert _VALIDATE(chain.p1, candidate) is False


def test_t8_store_revision_regression_is_rejected(chain):
    regressed = _Manifest(
        chain.binding, 6, "quarantined", chain.post1, None, "state_unverifiable"
    )
    assert _VALIDATE(chain.c2, regressed) is False


def test_t9_pending_pre_token_mismatch_is_rejected_by_the_model(chain):
    with pytest.raises(IndexingError):
        _Manifest(
            chain.binding, 4, "recovery_required", chain.post1, chain.intent1, None
        )


def test_t10_confirmation_must_equal_the_pending_expected_state(chain):
    wrong = _Manifest(chain.binding, 3, "confirmed", chain.post2, None, None)
    assert _VALIDATE(chain.p1, wrong) is False


def test_t11_invalid_quarantine_code_is_rejected_by_the_model(chain):
    with pytest.raises(IndexingError):
        _Manifest(chain.binding, 3, "quarantined", chain.post1, None, "not-a-code")


def test_t12_quarantine_exit_is_rejected(chain):
    quarantined = _Manifest(
        chain.binding, 4, "quarantined", chain.post1, None, "ownership"
    )
    exits = [
        _Manifest(chain.binding, 5, "confirmed", chain.post1, None, None),
        _Manifest(
            chain.binding, 5, "recovery_required", chain.post1, chain.intent2, None
        ),
        _Manifest(chain.binding, 5, "quarantined", chain.post1, None, "budget"),
        _Manifest(chain.binding, 5, "known_empty", chain.pre0, None, None),
    ]
    for candidate in exits:
        assert _VALIDATE(quarantined, candidate) is False


def test_quarantine_entry_from_confirmed_and_recovery_is_accepted(chain):
    from_confirmed = _Manifest(
        chain.binding, 4, "quarantined", chain.post1, None, "budget"
    )
    kept = _Manifest(
        chain.binding, 5, "quarantined", chain.post1, chain.intent2, "budget"
    )
    diverged = _Manifest(chain.binding, 5, "quarantined", chain.post2, None, "budget")
    assert _VALIDATE(chain.c1, from_confirmed) is True
    assert _VALIDATE(chain.p2, kept) is True
    assert _VALIDATE(chain.p2, diverged) is False


def test_quarantine_from_known_empty_preserves_absent_pending(chain):
    quarantined = _Manifest(
        chain.binding, 2, "quarantined", chain.pre0, None, "ownership"
    )
    assert _VALIDATE(chain.k0, quarantined) is True


def test_quarantine_from_recovery_preserves_the_exact_pending_intent(chain):
    kept_pre = _Manifest(
        chain.binding, 3, "quarantined", chain.pre0, chain.intent1, "restore"
    )
    assert _VALIDATE(chain.p1, kept_pre) is True


def test_quarantine_from_confirmed_cannot_introduce_a_pending_intent(chain):
    introduced = _Manifest(
        chain.binding, 4, "quarantined", chain.post1, chain.intent2, "budget"
    )
    assert _VALIDATE(chain.c1, introduced) is False


def test_quarantine_from_recovery_cannot_silently_drop_the_pending_intent(chain):
    dropped = _Manifest(chain.binding, 5, "quarantined", chain.post1, None, "budget")
    assert _VALIDATE(chain.p2, dropped) is False


def test_quarantine_from_recovery_cannot_alter_the_pending_intent_value(chain):
    altered = replace(chain.intent2, job_id="11111111-2222-4333-8444-555555555555")
    candidate = _Manifest(
        chain.binding, 5, "quarantined", chain.post1, altered, "budget"
    )
    assert _VALIDATE(chain.p2, candidate) is False


def test_quarantine_from_known_empty_cannot_introduce_a_pending_intent(chain):
    introduced = _Manifest(
        chain.binding, 2, "quarantined", chain.pre0, chain.intent1, "budget"
    )
    assert _VALIDATE(chain.k0, introduced) is False


def test_quarantine_from_confirmed_cannot_alter_confirmed_inventory(chain):
    altered = _Manifest(chain.binding, 4, "quarantined", chain.post2, None, "budget")
    assert _VALIDATE(chain.c1, altered) is False


@pytest.mark.parametrize(
    "code", ["ownership", "restore", "state_unverifiable", "budget"]
)
def test_quarantine_accepts_every_approved_code(chain, code):
    candidate = _Manifest(chain.binding, 4, "quarantined", chain.post1, None, code)
    assert _VALIDATE(chain.c1, candidate) is True


def test_quarantine_cannot_promote_pending_expected_to_confirmed(chain):
    promoted = _Manifest(chain.binding, 5, "quarantined", chain.post2, None, "budget")
    assert _VALIDATE(chain.p2, promoted) is False


def test_quarantine_requires_an_unchanged_enrollment_binding(chain):
    other = replace(chain.c1.binding, enrollment_id=UUID(int=8))
    candidate = _Manifest(other, 4, "quarantined", chain.post1, None, "budget")
    assert _VALIDATE(chain.c1, candidate) is False


def test_quarantine_rejects_a_changed_store_epoch(chain):
    epoch_binding = _binding(enrollment=1)
    epoch_binding = replace(epoch_binding, store_epoch=UUID(int=9))
    confirmed = _confirmed(
        epoch_binding, 1, (_entry("empty.py", 1, sha256(b"e").hexdigest()),)
    )
    candidate = _Manifest(epoch_binding, 4, "quarantined", confirmed, None, "budget")
    assert _VALIDATE(chain.c1, candidate) is False


@pytest.mark.parametrize("sequence", [3, 5])
def test_quarantine_requires_exact_sequence_successor(chain, sequence):
    candidate = _Manifest(
        chain.binding, sequence, "quarantined", chain.post1, None, "budget"
    )
    assert _VALIDATE(chain.c1, candidate) is False


def test_t13_unsupported_transitions_are_rejected(chain):
    direct = _Manifest(chain.binding, 2, "confirmed", chain.post1, None, None)
    assert _VALIDATE(chain.k0, direct) is False
    same_confirmed = _Manifest(chain.binding, 4, "confirmed", chain.post2, None, None)
    assert _VALIDATE(chain.c1, same_confirmed) is False
    back_to_empty = _Manifest(chain.binding, 3, "known_empty", chain.pre0, None, None)
    assert _VALIDATE(chain.p1, back_to_empty) is False
    second_pending = _Manifest(
        chain.binding, 3, "recovery_required", chain.post1, chain.intent2, None
    )
    assert _VALIDATE(chain.p1, second_pending) is False
    assert _VALIDATE(chain.c1, chain.c1) is False


def test_t14_foreign_objects_are_rejected_in_both_positions(chain):
    foreign = [None, {}, object(), SimpleNamespace(**dataclasses.asdict(chain.c1))]
    for value in foreign:
        assert _VALIDATE(value, chain.c1) is False
        assert _VALIDATE(chain.p1, value) is False


def test_t15_subclasses_are_rejected(chain):
    class _Subclassed(_Manifest):
        __slots__ = ()

    sub = _Subclassed(chain.binding, 3, "confirmed", chain.post1, None, None)
    assert _VALIDATE(chain.p1, sub) is False
    assert _VALIDATE(sub, chain.p2) is False


def test_t16_custom_equality_cannot_bypass_the_validator(chain):
    class _AlwaysEqual:
        def __eq__(self, other):
            return True

    assert _VALIDATE(_AlwaysEqual(), chain.c1) is False
    assert _VALIDATE(chain.p1, _AlwaysEqual()) is False

    class _Lying(_Manifest):
        __slots__ = ()

        def __eq__(self, other):
            return True

    lying = _Lying(chain.binding, 3, "confirmed", chain.post1, None, None)
    assert _VALIDATE(chain.p1, lying) is False


def test_t17_repeated_comparisons_are_deterministic(chain):
    results = [_VALIDATE(chain.p1, chain.c1) for _ in range(3)]
    assert results == [True, True, True]
    assert [_VALIDATE(chain.c1, chain.c2) for _ in range(3)] == [False] * 3


def test_t18_inputs_are_not_mutated(chain):
    before = (dataclasses.astuple(chain.p1), dataclasses.astuple(chain.c1))
    _VALIDATE(chain.p1, chain.c1)
    assert before == (dataclasses.astuple(chain.p1), dataclasses.astuple(chain.c1))
    with pytest.raises(dataclasses.FrozenInstanceError):
        chain.c1.sequence = 9


def test_t19_t20_t21_no_filesystem_sqlite_provider_or_persistence_io(
    chain, tmp_path, monkeypatch
):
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
        (socket, "socket"),
        (ProviderRegistry, "resolve"),
    ):
        monkeypatch.setattr(owner, name, forbidden(f"{owner.__name__}.{name}"))
    monkeypatch.chdir(tmp_path)
    assert _VALIDATE(chain.p1, chain.c1) is True
    assert _VALIDATE(chain.k0, chain.p1) is True
    assert _VALIDATE(chain.c1, chain.c2) is False
    monkeypatch.undo()
    assert sorted(tmp_path.iterdir()) == before


def test_t22_t23_t24_no_receipt_authorization_or_readiness(chain):
    result = _VALIDATE(chain.p1, chain.c1)
    assert type(result) is bool
    assert not hasattr(transitions, "MutationAuthorization")
    assert not hasattr(transitions, "PublicationReceipt")
    with pytest.raises(IndexingError):
        PublicationReceipt()
    with pytest.raises(IndexingError):
        ReadinessPublication()


def test_t25_no_public_api_is_added():
    assert "_registry_transition_matches" not in indexing.__all__
    assert not hasattr(indexing, "_registry_transition_matches")
