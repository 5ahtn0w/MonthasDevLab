"""Pure structural tests for the Windows broker lifecycle safety model.

The model grants no authority. These tests use synthetic markers only and do
not establish native verification, service behaviour or production readiness.
"""

import builtins
import dataclasses
import inspect
import pathlib
import sqlite3

import pytest

from monthasdevmind.knowledge import indexing
from monthasdevmind.knowledge.indexing import _lifecycle_state as lc

PROTECTED = frozenset(
    {"repository_state", "durable_registry", "manifests", "recovery_evidence"}
)
SNAPSHOT_FIELDS = {
    "state",
    "gate",
    "session_claims",
    "receipt_claims",
    "handoff_claims",
    "preserved",
}
ALL_RESOURCES = (
    "service_registration",
    "service_binaries",
    "broker_identity",
    "client_authorization",
    "pipe_configuration",
    "repository_state",
    "durable_registry",
    "manifests",
    "recovery_evidence",
    "audit_evidence",
    "unknown_resource",
)


def _running():
    snapshot = lc.initial_snapshot()
    snapshot = lc.transition(snapshot, "install_begin")
    snapshot = lc.transition(snapshot, "install_complete")
    return lc.transition(snapshot, "start")


def _stopped():
    snapshot = lc.transition(_running(), "stop_request")
    return lc.transition(snapshot, "stopped")


def _installed_incomplete():
    return lc.transition(lc.initial_snapshot(), "install_begin")


def _assert_rejected(callable_, *args, **kwargs):
    with pytest.raises(lc._LifecycleReject) as caught:
        callable_(*args, **kwargs)
    assert caught.value.args == ()
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


def test_snapshots_are_immutable_with_exact_structural_fields():
    snapshot = lc.initial_snapshot()
    assert {field.name for field in dataclasses.fields(snapshot)} == SNAPSHOT_FIELDS
    with pytest.raises(dataclasses.FrozenInstanceError):
        snapshot.state = lc.RUNNING_UNVERIFIED
    assert snapshot.preserved == PROTECTED


def test_valid_structural_transitions_follow_the_lifecycle_path():
    snapshot = lc.initial_snapshot()
    assert snapshot.state == lc.NOT_INSTALLED
    snapshot = lc.transition(snapshot, "install_begin")
    assert snapshot.state == lc.INSTALLED_INCOMPLETE
    snapshot = lc.transition(snapshot, "install_complete")
    assert snapshot.state == lc.INSTALLED_UNVERIFIED
    snapshot = lc.transition(snapshot, "start")
    assert snapshot.state == lc.RUNNING_UNVERIFIED
    snapshot = lc.transition(snapshot, "acquire_gate")
    assert snapshot.gate == lc.GATE_HELD
    snapshot = lc.transition(snapshot, "release_gate")
    assert snapshot.gate == lc.NO_GATE
    snapshot = lc.transition(snapshot, "stop_request")
    assert snapshot.state == lc.STOPPING
    snapshot = lc.transition(snapshot, "stopped")
    assert snapshot.state == lc.STOPPED


def test_upgrade_and_uninstall_paths_are_structural_only():
    upgraded = lc.transition(_stopped(), "upgrade_begin")
    assert upgraded.state == lc.UPGRADING
    assert lc.transition(upgraded, "upgrade_complete").state == (
        lc.INSTALLED_UNVERIFIED
    )
    uninstalling = lc.transition(_stopped(), "uninstall_begin", decision=True)
    assert uninstalling.state == lc.UNINSTALLING
    assert lc.transition(uninstalling, "uninstall_complete").state == (lc.NOT_INSTALLED)


@pytest.mark.parametrize(
    "state",
    ["RUNNING_VERIFIED", "INSTALLED_VERIFIED", "READY", "", None, 7],
)
def test_unknown_or_implied_verified_states_are_rejected(state):
    _assert_rejected(
        lc._LifecycleSnapshot,
        state=state,
        gate=lc.NO_GATE,
        session_claims=frozenset(),
        receipt_claims=frozenset(),
        handoff_claims=frozenset(),
        preserved=PROTECTED,
    )


@pytest.mark.parametrize("event", ["publish", "promote_verified", "", 5, None])
def test_unknown_transitions_are_rejected(event):
    _assert_rejected(lc.transition, lc.initial_snapshot(), event)


@pytest.mark.parametrize(
    ("snapshot_factory", "event"),
    [
        (lc.initial_snapshot, "start"),
        (_stopped, "crash"),
        (_installed_incomplete, "acquire_gate"),
        (_running, "install_begin"),
        (lambda: lc.transition(_running(), "crash"), "start"),
        (lambda: lc.transition(_running(), "crash"), "stop_request"),
        (
            lambda: lc.transition(lc.transition(_running(), "crash"), "restart"),
            "start",
        ),
    ],
)
def test_invalid_transitions_are_rejected(snapshot_factory, event):
    _assert_rejected(lc.transition, snapshot_factory(), event)


def test_incomplete_setup_stays_untrusted():
    incomplete = _installed_incomplete()
    _assert_rejected(lc.transition, incomplete, "start")
    _assert_rejected(lc.transition, incomplete, "upgrade_begin")
    _assert_rejected(lc.attach_claims, incomplete, session="sess-1")
    assert incomplete.state == lc.INSTALLED_INCOMPLETE
    assert incomplete.gate == lc.NO_GATE


def test_startup_cannot_grant_readiness():
    started = _running()
    assert started.state == lc.RUNNING_UNVERIFIED
    assert started.session_claims == frozenset()
    assert started.receipt_claims == frozenset()
    assert started.handoff_claims == frozenset()
    assert {field.name for field in dataclasses.fields(started)} == SNAPSHOT_FIELDS
    installed = lc.transition(lc.initial_snapshot(), "install_begin")
    installed = lc.transition(installed, "install_complete")
    _assert_rejected(lc.attach_claims, installed, session="sess-1")


def test_crash_invalidates_session_claims():
    running = lc.attach_claims(_running(), session="sess-1")
    crashed = lc.transition(running, "crash")
    assert crashed.state == lc.CRASHED
    assert crashed.session_claims == frozenset()


def test_restart_invalidates_receipt_claims_and_never_restores_running():
    running = lc.attach_claims(_running(), receipt="rcpt-1")
    restarted = lc.transition(lc.transition(running, "crash"), "restart")
    assert restarted.receipt_claims == frozenset()
    assert restarted.state == lc.QUARANTINED
    assert restarted.state != lc.RUNNING_UNVERIFIED


def test_handoff_claims_are_invalidated_on_controlled_stop_and_crash():
    running = lc.attach_claims(_running(), handoff="hand-1")
    stopping = lc.transition(running, "stop_request")
    assert stopping.handoff_claims == frozenset()
    crashed = lc.transition(lc.attach_claims(_running(), handoff="hand-2"), "crash")
    assert crashed.handoff_claims == frozenset()


def test_no_automatic_recovery_from_crashed_or_quarantined():
    crashed = lc.transition(_running(), "crash")
    for event in lc._EVENTS - {"restart"}:
        with pytest.raises(lc._LifecycleReject):
            lc.transition(crashed, event, decision=True)
    quarantined = lc.transition(crashed, "restart")
    for event in lc._EVENTS:
        with pytest.raises(lc._LifecycleReject):
            lc.transition(quarantined, event, decision=True)


def test_no_implicit_rollback_on_failed_upgrade():
    upgrading = lc.transition(_stopped(), "upgrade_begin")
    failed = lc.transition(upgrading, "upgrade_failed")
    assert failed.state == lc.QUARANTINED
    assert failed.state not in (lc.STOPPED, lc.INSTALLED_UNVERIFIED)
    _assert_rejected(lc.transition, upgrading, "start")


def test_gate_cannot_be_stolen_or_acquired_twice():
    held = lc.transition(_running(), "acquire_gate")
    _assert_rejected(lc.transition, held, "acquire_gate")
    _assert_rejected(lc.transition, held, "stop_request")
    _assert_rejected(lc.transition, _running(), "release_gate")
    released = lc.transition(held, "release_gate")
    assert lc.transition(released, "acquire_gate").gate == lc.GATE_HELD


def test_crash_with_held_gate_is_not_treated_as_released():
    held = lc.transition(_running(), "acquire_gate")
    crashed = lc.transition(held, "crash")
    assert crashed.gate == lc.GATE_RELEASE_UNCONFIRMED
    _assert_rejected(lc.transition, crashed, "start")
    assert lc.transition(crashed, "restart").gate == lc.GATE_RELEASE_UNCONFIRMED


def test_protected_state_is_preserved_through_every_transition():
    snapshot = lc.initial_snapshot()
    for event in (
        "install_begin",
        "install_complete",
        "start",
        "stop_request",
        "stopped",
        "upgrade_begin",
        "upgrade_complete",
        "uninstall_begin",
        "uninstall_complete",
    ):
        snapshot = lc.transition(snapshot, event, decision=True)
        assert snapshot.preserved == PROTECTED


@pytest.mark.parametrize("resource", sorted(PROTECTED))
def test_protected_resources_are_preserved_by_default(resource):
    assert lc.uninstall_decision(resource) == lc.PRESERVE
    assert lc.removal_permitted(resource) is False


def test_unknown_resource_is_never_deleted_automatically():
    assert lc.uninstall_decision("unknown_resource") == (lc.NEVER_DELETE_AUTOMATICALLY)
    assert lc.removal_permitted("unknown_resource") is False
    _assert_rejected(lc.uninstall_decision, "not-a-resource")
    _assert_rejected(lc.removal_permitted, "not-a-resource")


def test_broker_identity_removal_requires_explicit_decision():
    assert lc.uninstall_decision("broker_identity") == (lc.REQUIRES_EXPLICIT_DECISION)
    assert lc.removal_permitted("broker_identity") is False
    _assert_rejected(lc.transition, _stopped(), "uninstall_begin")
    _assert_rejected(lc.transition, _stopped(), "uninstall_begin", decision="yes")


def test_no_resource_grants_mutation_or_removal_authority():
    assert all(lc.removal_permitted(name) is False for name in ALL_RESOURCES[:-1])
    assert lc.uninstall_decision("service_registration") == (
        lc.REMOVE_ONLY_AFTER_VERIFICATION
    )
    assert lc.uninstall_decision("audit_evidence") == lc.OPEN
    running = lc.attach_claims(_running(), session="sess-1", receipt="rcpt-1")
    assert running.session_claims == frozenset({"sess-1"})
    _assert_rejected(lc.attach_claims, running, session="Bad Marker")


def test_public_indexing_exports_are_unchanged():
    assert sorted(indexing.__all__) == [
        "IndexingError",
        "IndexingItemResult",
        "IndexingJob",
        "IndexingLimits",
        "IndexingPlan",
        "IndexingReport",
        "PublicationReceipt",
        "ReadinessPublication",
    ]


def test_model_performs_no_filesystem_io(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("I/O di file non consentito nel modello")

    monkeypatch.setattr(builtins, "open", forbidden)
    monkeypatch.setattr(pathlib.Path, "open", forbidden)
    monkeypatch.setattr(pathlib.Path, "write_bytes", forbidden)
    monkeypatch.setattr(pathlib.Path, "unlink", forbidden)
    assert lc.transition(_running(), "crash").state == lc.CRASHED


def test_model_performs_no_sqlite_access(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("accesso SQLite non consentito nel modello")

    monkeypatch.setattr(sqlite3, "connect", forbidden)
    assert lc.transition(_running(), "crash").state == lc.CRASHED


def test_model_source_uses_no_service_pipe_or_socket_apis():
    source = inspect.getsource(lc)
    for forbidden in (
        "ctypes",
        "win32",
        "OpenSCManager",
        "CreateService",
        "StartService",
        "ServiceMain",
        "CreateNamedPipe",
        "NamedPipe",
        "\\\\.\\pipe",
        "socket",
        "subprocess",
        "BaseException",
        "except:",
    ):
        assert forbidden not in source


def test_rejections_are_privacy_safe():
    sensitive = "SEGRETO-LIFECYCLE-42 C:\\Users\\utente\\S-1-5-21-1"
    with pytest.raises(lc._LifecycleReject) as caught:
        lc.transition(lc.initial_snapshot(), sensitive)
    text = str(caught.value) + repr(caught.value)
    assert "SEGRETO" not in text
    assert "S-1-5" not in text
    assert str(caught.value) == ""
    with pytest.raises(lc._LifecycleReject) as caught:
        lc.attach_claims(_running(), session=sensitive)
    assert "SEGRETO" not in str(caught.value) + repr(caught.value)


def test_repeated_transitions_are_deterministic():
    def sequence():
        snapshot = lc.attach_claims(_running(), session="sess-1", handoff="hand-1")
        snapshot = lc.transition(snapshot, "crash")
        return lc.transition(snapshot, "restart")

    first, second = sequence(), sequence()
    assert first == second
    assert first.to_dict() == second.to_dict()
    assert first.to_dict()["preserved"] == sorted(PROTECTED)
