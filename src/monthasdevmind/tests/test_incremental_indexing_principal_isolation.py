"""Pure classification and read-only prechecks for the principal isolation harness.

Synthetic principal data is labelled SYNTHETIC and is never qualification
evidence. The only native call is a query-only token read.
"""

import dataclasses
import json
import sys
import tempfile
from pathlib import Path

import pytest

from monthasdevmind.tests import support_principal_isolation as harness
from monthasdevmind.tests.support_principal_isolation import (
    QUALIFICATION_SCOPE,
    STRUCTURE_SCOPE,
    AceObservation,
    DaclExpectation,
    DaclObservation,
    DisposableVmPrerequisites,
    Mode,
    Status,
    TokenSnapshot,
    classify_dacl,
    classify_disposable_vm,
    classify_principals,
    run_disposable_vm_experiment,
    run_read_only_precheck,
)

CLIENT = "S-1-5-21-SYNTHETIC-1001"
BROKER = "S-1-5-80-SYNTHETIC-BROKER"
OTHER = "S-1-5-21-SYNTHETIC-OTHER"
SYSTEM = "S-1-5-18"
ALL_VM = DisposableVmPrerequisites(
    vm_id="vm-synthetic",
    snapshot_id="snap-synthetic",
    admin_approval_id="approval-synthetic",
    standard_client_account=True,
    broker_principal_provisioned=True,
    dedicated_ntfs_volume=True,
    fresh_test_directory=True,
    production_data_excluded=True,
)


def snapshot(
    user=CLIENT, owner=None, *, elevated=False, admin=False, impersonating=False
):
    return TokenSnapshot(
        user_sid=user,
        owner_sid=owner or user,
        integrity="Medium",
        elevated=elevated,
        administrators_enabled=admin,
        impersonating=impersonating,
        privileges=(),
        group_count=1,
    )


def by_id(evidence, check_id):
    matches = [item for item in evidence if item.check_id == check_id]
    assert len(matches) == 1, check_id
    return matches[0]


def test_missing_broker_token_is_blocked_and_never_substituted():
    evidence = classify_principals(snapshot(), None)
    broker = by_id(evidence, "principal.broker_token")
    assert broker.status is Status.BLOCKED
    assert all(item.check_id != "principal.distinct_user_sid" for item in evidence)
    assert run_read_only_precheck(snapshot(), None).overall is Status.BLOCKED


def test_same_client_and_broker_sid_fails():
    evidence = classify_principals(snapshot(), snapshot(user=CLIENT))
    assert by_id(evidence, "principal.distinct_user_sid").status is Status.FAIL


def test_distinct_sid_is_prerequisite_only_not_qualification():
    evidence = classify_principals(snapshot(), snapshot(user=BROKER))
    distinct = by_id(evidence, "principal.distinct_user_sid")
    assert distinct.status is Status.PASS
    assert all(item.scope == QUALIFICATION_SCOPE for item in evidence)
    assert "qualif" not in distinct.observed


def test_token_owner_mismatch_fails():
    broker = snapshot(user=BROKER, owner=SYSTEM)
    evidence = classify_principals(snapshot(), broker)
    assert by_id(evidence, "principal.broker_owner_matches_user").status is Status.FAIL


def test_elevated_client_is_blocked():
    evidence = classify_principals(snapshot(elevated=True), snapshot(user=BROKER))
    assert by_id(evidence, "principal.client_not_elevated").status is Status.BLOCKED


def test_missing_vm_snapshot_is_blocked():
    prerequisites = dataclasses.replace(ALL_VM, snapshot_id=None)
    evidence = classify_disposable_vm(prerequisites)
    assert by_id(evidence, "vm.snapshot_available").status is Status.BLOCKED


def test_missing_administrator_approval_is_blocked():
    prerequisites = dataclasses.replace(ALL_VM, admin_approval_id=None)
    evidence = classify_disposable_vm(prerequisites)
    assert by_id(evidence, "vm.admin_approval").status is Status.BLOCKED


def test_missing_ntfs_prerequisite_is_blocked():
    prerequisites = dataclasses.replace(ALL_VM, dedicated_ntfs_volume=False)
    evidence = classify_disposable_vm(prerequisites)
    assert by_id(evidence, "vm.dedicated_ntfs_volume").status is Status.BLOCKED


def _dacl(artifact="registry", owner=BROKER, aces=(), protected=True, reparse=False):
    return DaclObservation(
        artifact=artifact,
        kind="directory" if artifact == "registry" else "file",
        protected=protected,
        owner_sid=owner,
        aces=tuple(aces),
        reparse=reparse,
        hard_link_count=1,
    )


def _expectation(artifact="registry", **overrides):
    values = {
        "artifact": artifact,
        "expected_owner_sid": BROKER,
        "allowed_sids": frozenset({BROKER, SYSTEM}),
        "denied_client_sids": frozenset({CLIENT}),
        "require_protected": True,
    }
    values.update(overrides)
    return DaclExpectation(**values)


def test_invalid_dacl_expectation_fails():
    evidence = classify_dacl(_dacl(), _expectation(require_protected=False))
    assert len(evidence) == 1
    assert evidence[0].check_id.endswith(".expectation_valid")
    assert evidence[0].status is Status.FAIL
    overlapping = classify_dacl(
        _dacl(), _expectation(allowed_sids=frozenset({BROKER, CLIENT}))
    )
    assert overlapping[0].status is Status.FAIL


def test_inherited_client_write_ace_fails():
    inherited_write = AceObservation(
        sid=CLIENT, allow=True, inherited=True, rights=frozenset({"WRITE"})
    )
    evidence = classify_dacl(_dacl(aces=[inherited_write]), _expectation())
    assert by_id(evidence, "dacl.registry.no_inherited_client_write").status is (
        Status.FAIL
    )
    assert by_id(evidence, "dacl.registry.no_client_write_delete").status is Status.FAIL
    assert all(item.scope == STRUCTURE_SCOPE for item in evidence)


def test_clean_dacl_structure_passes_structure_only():
    broker_ace = AceObservation(
        sid=BROKER, allow=True, inherited=False, rights=frozenset({"FULL"})
    )
    evidence = classify_dacl(_dacl(aces=[broker_ace]), _expectation())
    assert all(item.status is Status.PASS for item in evidence)
    assert all(item.scope == STRUCTURE_SCOPE for item in evidence)


def test_unauthorized_explicit_allow_ace_fails():
    other = AceObservation(
        sid=OTHER, allow=True, inherited=False, rights=frozenset({"READ"})
    )
    evidence = classify_dacl(_dacl(aces=[other]), _expectation())
    assert by_id(evidence, "dacl.registry.no_unauthorized_allow_ace").status is (
        Status.FAIL
    )
    assert any(item.status is Status.FAIL for item in evidence)


def test_unauthorized_inherited_allow_ace_fails():
    inherited = AceObservation(
        sid=OTHER, allow=True, inherited=True, rights=frozenset({"READ"})
    )
    evidence = classify_dacl(_dacl(aces=[inherited]), _expectation())
    assert by_id(evidence, "dacl.registry.no_unauthorized_allow_ace").status is (
        Status.FAIL
    )
    assert by_id(evidence, "dacl.registry.no_unauthorized_inherited_ace").status is (
        Status.FAIL
    )


def test_authorized_broker_allow_ace_passes_allow_check():
    broker = AceObservation(
        sid=BROKER, allow=True, inherited=False, rights=frozenset({"FULL"})
    )
    evidence = classify_dacl(_dacl(aces=[broker]), _expectation())
    assert by_id(evidence, "dacl.registry.no_unauthorized_allow_ace").status is (
        Status.PASS
    )


def test_authorized_system_allow_ace_passes_allow_check():
    system = AceObservation(
        sid=SYSTEM, allow=True, inherited=True, rights=frozenset({"FULL"})
    )
    evidence = classify_dacl(_dacl(aces=[system]), _expectation())
    assert by_id(evidence, "dacl.registry.no_unauthorized_allow_ace").status is (
        Status.PASS
    )
    assert by_id(evidence, "dacl.registry.no_unauthorized_inherited_ace").status is (
        Status.PASS
    )


def test_dacl_evidence_is_privacy_safe():
    other = AceObservation(
        sid=OTHER, allow=True, inherited=False, rights=frozenset({"READ"})
    )
    evidence = classify_dacl(_dacl(owner=BROKER, aces=[other]), _expectation())
    exported = json.dumps([item.as_dict() for item in evidence], sort_keys=True)
    for raw in (BROKER, CLIENT, OTHER, SYSTEM):
        assert raw not in exported


def test_reparse_point_fails():
    evidence = classify_dacl(_dacl(reparse=True), _expectation())
    assert by_id(evidence, "dacl.registry.no_reparse_point").status is Status.FAIL


def test_disposable_vm_mode_never_passes_as_a_whole():
    report = run_disposable_vm_experiment(ALL_VM)
    assert report.mode is Mode.DISPOSABLE_VM_EXPERIMENT
    assert by_id(report.evidence, "vm.experiment_body").status is Status.BLOCKED
    assert report.overall is Status.BLOCKED


def test_evidence_is_privacy_safe_and_deterministic():
    client, broker = snapshot(), snapshot(user=BROKER)
    first = run_read_only_precheck(client, broker).as_json()
    second = run_read_only_precheck(client, broker).as_json()
    assert first == second
    for raw in (CLIENT, BROKER, SYSTEM):
        assert raw not in first


def test_read_only_precheck_leaves_filesystem_unchanged():
    with tempfile.TemporaryDirectory() as root:
        base = Path(root)
        before = sorted(str(p.relative_to(base)) for p in base.rglob("*"))
        run_read_only_precheck(snapshot(), None)
        run_disposable_vm_experiment(ALL_VM)
        after = sorted(str(p.relative_to(base)) for p in base.rglob("*"))
    assert before == after == []


FORBIDDEN_NATIVE_NAMES = (
    "SetTokenInformation",
    "AdjustTokenPrivileges",
    "LogonUser",
    "CreateProcessAsUser",
    "CreateService",
    "NetUserAdd",
    "LsaAddAccountRights",
    "SetNamedSecurityInfo",
    "SetSecurityInfo",
    "ImpersonateLoggedOnUser",
    "SetThreadToken",
    "ImpersonateNamedPipeClient",
)


@pytest.mark.parametrize("name", FORBIDDEN_NATIVE_NAMES)
def test_harness_source_does_not_reference_mutating_apis(name):
    source = Path(harness.__file__).read_text(encoding="utf-8")
    assert name not in source


def test_harness_does_not_import_production_store_or_broker_modules():
    source = Path(harness.__file__).read_text(encoding="utf-8")
    assert "knowledge.store" not in source
    assert "knowledge.indexing" not in source
    assert "PublicationReceipt" not in source


@pytest.mark.skipif(sys.platform != "win32", reason="Windows token query")
def test_current_process_token_inspection_is_read_only_and_redacted():
    current = harness.inspect_current_process_token()
    assert current.integrity in {"Low", "Medium", "High", "System", "Unknown"}
    assert current.user_id.startswith("sid-")
    assert current.owner_id.startswith("sid-")
    exported = repr(current.as_dict())
    assert current.user_sid not in exported
    assert current.owner_sid not in exported
    assert run_read_only_precheck(current, None).overall is Status.BLOCKED
