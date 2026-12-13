"""Test-only principal isolation harness for a future disposable Windows VM.

MODE READ_ONLY_PRECHECK inspects the current process token with query-only
calls and classifies prerequisites. It never creates principals, services,
ACL entries, privileges or files.

MODE DISPOSABLE_VM_EXPERIMENT only classifies prerequisites. It has no
experiment body in this harness; it always reports BLOCKED until a separate,
explicitly approved experiment body exists.

Evidence is privacy-safe: raw SIDs stay in memory and are exported only as
stable redacted identifiers. Results are prerequisite evidence, never native
qualification.
"""

from __future__ import annotations

import ctypes as ct
import hashlib
import json
import sys
from collections.abc import Iterable
from ctypes import wintypes as wt
from dataclasses import dataclass, field
from enum import StrEnum

QUALIFICATION_SCOPE = "PREREQUISITE_ONLY_NOT_QUALIFICATION"
STRUCTURE_SCOPE = "DACL_STRUCTURE_ONLY_NOT_ENFORCEMENT"
_WRITE_LIKE = frozenset({"WRITE", "DELETE", "WRITE_DAC", "WRITE_OWNER"})
_ADMINISTRATORS = "S-1-5-32-544"
_INTEGRITY_RIDS = {4096: "Low", 8192: "Medium", 12288: "High", 16384: "System"}
_TOKEN_QUERY = 0x0008
_TOKEN_USER = 1
_TOKEN_GROUPS = 2
_TOKEN_PRIVILEGES = 3
_TOKEN_OWNER = 4
_TOKEN_ELEVATION = 20
_TOKEN_INTEGRITY = 25
_SE_PRIVILEGE_ENABLED = 0x2
_SE_GROUP_ENABLED = 0x4
_ERROR_NO_TOKEN = 1008


class Status(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"
    BLOCKED = "BLOCKED"


class Mode(StrEnum):
    READ_ONLY_PRECHECK = "READ_ONLY_PRECHECK"
    DISPOSABLE_VM_EXPERIMENT = "DISPOSABLE_VM_EXPERIMENT"


def redact_sid(sid: str) -> str:
    return "sid-" + hashlib.sha256(sid.encode("utf-8")).hexdigest()[:12]


@dataclass(frozen=True, slots=True)
class Evidence:
    check_id: str
    status: Status
    observed: str
    expected: str
    scope: str
    missing: str = ""

    def as_dict(self) -> dict[str, str]:
        return {
            "check_id": self.check_id,
            "status": self.status.value,
            "observed": self.observed,
            "expected": self.expected,
            "scope": self.scope,
            "missing": self.missing,
        }


@dataclass(frozen=True, slots=True)
class TokenSnapshot:
    user_sid: str = field(repr=False)
    owner_sid: str = field(repr=False)
    integrity: str
    elevated: bool
    administrators_enabled: bool
    impersonating: bool
    privileges: tuple[tuple[str, bool], ...]
    group_count: int

    @property
    def user_id(self) -> str:
        return redact_sid(self.user_sid)

    @property
    def owner_id(self) -> str:
        return redact_sid(self.owner_sid)

    def as_dict(self) -> dict[str, object]:
        return {
            "user_id": self.user_id,
            "owner_id": self.owner_id,
            "integrity": self.integrity,
            "elevated": self.elevated,
            "administrators_enabled": self.administrators_enabled,
            "impersonating": self.impersonating,
            "privileges": [
                {"name": name, "enabled": enabled} for name, enabled in self.privileges
            ],
            "group_count": self.group_count,
        }


@dataclass(frozen=True, slots=True)
class PrecheckReport:
    mode: Mode
    evidence: tuple[Evidence, ...]

    @property
    def overall(self) -> Status:
        statuses = {item.status for item in self.evidence}
        if Status.BLOCKED in statuses:
            return Status.BLOCKED
        if Status.FAIL in statuses:
            return Status.FAIL
        return Status.PASS

    def as_json(self) -> str:
        return json.dumps(
            {
                "mode": self.mode.value,
                "overall": self.overall.value,
                "evidence": [item.as_dict() for item in self.evidence],
            },
            sort_keys=True,
            indent=2,
        )


# --- Read-only token inspection (query APIs only) -------------------------


class _SidAndAttributes(ct.Structure):
    _fields_ = [("Sid", ct.c_void_p), ("Attributes", wt.DWORD)]


class _Luid(ct.Structure):
    _fields_ = [("LowPart", wt.DWORD), ("HighPart", wt.LONG)]


class _LuidAndAttributes(ct.Structure):
    _fields_ = [("Luid", _Luid), ("Attributes", wt.DWORD)]


class _Groups(ct.Structure):
    _fields_ = [("GroupCount", wt.DWORD), ("Groups", _SidAndAttributes * 1)]


class _Privileges(ct.Structure):
    _fields_ = [("PrivilegeCount", wt.DWORD), ("Privileges", _LuidAndAttributes * 1)]


def _windows_apis():
    advapi = ct.WinDLL("advapi32", use_last_error=True)
    kernel = ct.WinDLL("kernel32", use_last_error=True)
    advapi.OpenProcessToken.argtypes = [wt.HANDLE, wt.DWORD, ct.POINTER(wt.HANDLE)]
    advapi.OpenProcessToken.restype = wt.BOOL
    advapi.OpenThreadToken.argtypes = [
        wt.HANDLE,
        wt.DWORD,
        wt.BOOL,
        ct.POINTER(wt.HANDLE),
    ]
    advapi.OpenThreadToken.restype = wt.BOOL
    advapi.GetTokenInformation.argtypes = [
        wt.HANDLE,
        ct.c_int,
        ct.c_void_p,
        wt.DWORD,
        ct.POINTER(wt.DWORD),
    ]
    advapi.GetTokenInformation.restype = wt.BOOL
    advapi.ConvertSidToStringSidW.argtypes = [
        ct.c_void_p,
        ct.POINTER(wt.LPWSTR),
    ]
    advapi.ConvertSidToStringSidW.restype = wt.BOOL
    advapi.LookupPrivilegeNameW.argtypes = [
        wt.LPCWSTR,
        ct.POINTER(_Luid),
        wt.LPWSTR,
        ct.POINTER(wt.DWORD),
    ]
    advapi.LookupPrivilegeNameW.restype = wt.BOOL
    kernel.GetCurrentProcess.restype = wt.HANDLE
    kernel.GetCurrentThread.restype = wt.HANDLE
    kernel.CloseHandle.argtypes = [wt.HANDLE]
    kernel.CloseHandle.restype = wt.BOOL
    kernel.LocalFree.argtypes = [ct.c_void_p]
    kernel.LocalFree.restype = ct.c_void_p
    return advapi, kernel


def _query(advapi, handle, info_class: int) -> ct.Array:
    size = wt.DWORD()
    advapi.GetTokenInformation(handle, info_class, None, 0, ct.byref(size))
    if size.value == 0:
        raise OSError(ct.get_last_error(), "GetTokenInformation size")
    buffer = ct.create_string_buffer(size.value)
    if not advapi.GetTokenInformation(handle, info_class, buffer, size, ct.byref(size)):
        raise OSError(ct.get_last_error(), "GetTokenInformation")
    return buffer


def _sid_text(advapi, kernel, psid: int) -> str:
    output = wt.LPWSTR()
    if not advapi.ConvertSidToStringSidW(psid, ct.byref(output)):
        raise OSError(ct.get_last_error(), "ConvertSidToStringSidW")
    try:
        return output.value
    finally:
        kernel.LocalFree(output)


def _first_pointer(buffer) -> int:
    return ct.cast(buffer, ct.POINTER(ct.c_void_p)).contents.value


def inspect_current_process_token() -> TokenSnapshot:
    """Read the current process token with query-only Win32 calls."""
    if sys.platform != "win32":
        raise OSError("principal inspection requires Windows")
    advapi, kernel = _windows_apis()
    token = wt.HANDLE()
    if not advapi.OpenProcessToken(
        kernel.GetCurrentProcess(), _TOKEN_QUERY, ct.byref(token)
    ):
        raise OSError(ct.get_last_error(), "OpenProcessToken")
    try:
        user_buffer = _query(advapi, token, _TOKEN_USER)
        owner_buffer = _query(advapi, token, _TOKEN_OWNER)
        user_sid = _sid_text(advapi, kernel, _first_pointer(user_buffer))
        owner_sid = _sid_text(advapi, kernel, _first_pointer(owner_buffer))

        elevation = _query(advapi, token, _TOKEN_ELEVATION)
        elevated = bool(ct.c_uint32.from_buffer(elevation).value)

        label = _query(advapi, token, _TOKEN_INTEGRITY)
        label_sid = _sid_text(advapi, kernel, _first_pointer(label))
        rid = int(label_sid.rsplit("-", 1)[1])
        integrity = _INTEGRITY_RIDS.get(rid, "Unknown")

        groups = _query(advapi, token, _TOKEN_GROUPS)
        count = _Groups.from_buffer(groups).GroupCount
        group_items = (_SidAndAttributes * count).from_buffer(
            groups, _Groups.Groups.offset
        )
        administrators_enabled = False
        for item in group_items:
            text = _sid_text(advapi, kernel, item.Sid)
            if text == _ADMINISTRATORS and item.Attributes & _SE_GROUP_ENABLED:
                administrators_enabled = True

        privileges_buffer = _query(advapi, token, _TOKEN_PRIVILEGES)
        priv_count = _Privileges.from_buffer(privileges_buffer).PrivilegeCount
        priv_items = (_LuidAndAttributes * priv_count).from_buffer(
            privileges_buffer, _Privileges.Privileges.offset
        )
        privileges = []
        for item in priv_items:
            name = ct.create_unicode_buffer(256)
            size = wt.DWORD(len(name))
            if advapi.LookupPrivilegeNameW(
                None, ct.byref(item.Luid), name, ct.byref(size)
            ):
                privileges.append(
                    (name.value, bool(item.Attributes & _SE_PRIVILEGE_ENABLED))
                )

        impersonating = _thread_is_impersonating(advapi, kernel)
    finally:
        kernel.CloseHandle(token)
    return TokenSnapshot(
        user_sid=user_sid,
        owner_sid=owner_sid,
        integrity=integrity,
        elevated=elevated,
        administrators_enabled=administrators_enabled,
        impersonating=impersonating,
        privileges=tuple(sorted(privileges)),
        group_count=count,
    )


def _thread_is_impersonating(advapi, kernel) -> bool:
    thread_token = wt.HANDLE()
    if advapi.OpenThreadToken(
        kernel.GetCurrentThread(), _TOKEN_QUERY, True, ct.byref(thread_token)
    ):
        kernel.CloseHandle(thread_token)
        return True
    if ct.get_last_error() == _ERROR_NO_TOKEN:
        return False
    raise OSError(ct.get_last_error(), "OpenThreadToken")


# --- Pure classification -------------------------------------------------


def classify_principals(
    client: TokenSnapshot | None, broker: TokenSnapshot | None
) -> tuple[Evidence, ...]:
    """Classify client and broker principals. Missing tokens are BLOCKED."""
    scope = QUALIFICATION_SCOPE
    if client is None:
        return (
            Evidence(
                "principal.client_token",
                Status.BLOCKED,
                "absent",
                "ordinary client token snapshot",
                scope,
                "ordinary client token",
            ),
        )
    if broker is None:
        return (
            Evidence(
                "principal.broker_token",
                Status.BLOCKED,
                "absent",
                "trusted broker token snapshot",
                scope,
                "broker principal token (service not provisioned)",
            ),
        )
    evidence: list[Evidence] = []
    evidence.append(
        Evidence(
            "principal.client_not_elevated",
            Status.BLOCKED if client.elevated else Status.PASS,
            "elevated" if client.elevated else "not elevated",
            "not elevated",
            scope,
            "non-elevated client token" if client.elevated else "",
        )
    )
    distinct = client.user_sid != broker.user_sid
    evidence.append(
        Evidence(
            "principal.distinct_user_sid",
            Status.PASS if distinct else Status.FAIL,
            "distinct" if distinct else "same",
            "distinct from ordinary client",
            scope,
        )
    )
    evidence.append(
        Evidence(
            "principal.broker_owner_matches_user",
            Status.PASS if broker.owner_sid == broker.user_sid else Status.FAIL,
            "owner matches user"
            if broker.owner_sid == broker.user_sid
            else "owner differs from user",
            "TokenOwner equals TokenUser before F008 writes",
            scope,
        )
    )
    evidence.append(
        Evidence(
            "principal.broker_not_administrator",
            Status.FAIL if broker.administrators_enabled else Status.PASS,
            "administrators enabled"
            if broker.administrators_enabled
            else "administrators not enabled",
            "no enabled Administrators group",
            scope,
        )
    )
    evidence.append(
        Evidence(
            "principal.broker_not_impersonating",
            Status.FAIL if broker.impersonating else Status.PASS,
            "impersonating" if broker.impersonating else "not impersonating",
            "not impersonating for writes",
            scope,
        )
    )
    return tuple(evidence)


@dataclass(frozen=True, slots=True)
class DisposableVmPrerequisites:
    vm_id: str | None
    snapshot_id: str | None
    admin_approval_id: str | None
    standard_client_account: bool
    broker_principal_provisioned: bool
    dedicated_ntfs_volume: bool
    fresh_test_directory: bool
    production_data_excluded: bool


def classify_disposable_vm(
    prerequisites: DisposableVmPrerequisites,
) -> tuple[Evidence, ...]:
    scope = QUALIFICATION_SCOPE
    checks = (
        ("vm.identified", prerequisites.vm_id, "disposable VM identifier"),
        ("vm.snapshot_available", prerequisites.snapshot_id, "VM snapshot identifier"),
        (
            "vm.admin_approval",
            prerequisites.admin_approval_id,
            "administrator approval identifier",
        ),
    )
    evidence = [
        Evidence(
            check_id,
            Status.PASS if value else Status.BLOCKED,
            "present" if value else "missing",
            expected,
            scope,
            "" if value else expected,
        )
        for check_id, value, expected in checks
    ]
    flags = (
        ("vm.standard_client_account", prerequisites.standard_client_account),
        ("vm.broker_principal_provisioned", prerequisites.broker_principal_provisioned),
        ("vm.dedicated_ntfs_volume", prerequisites.dedicated_ntfs_volume),
        ("vm.fresh_test_directory", prerequisites.fresh_test_directory),
        ("vm.production_data_excluded", prerequisites.production_data_excluded),
    )
    evidence.extend(
        Evidence(
            check_id,
            Status.PASS if value else Status.BLOCKED,
            "present" if value else "missing",
            "required",
            scope,
            "" if value else check_id,
        )
        for check_id, value in flags
    )
    return tuple(evidence)


@dataclass(frozen=True, slots=True)
class AceObservation:
    sid: str = field(repr=False)
    allow: bool
    inherited: bool
    rights: frozenset[str]


@dataclass(frozen=True, slots=True)
class DaclObservation:
    artifact: str
    kind: str
    protected: bool
    owner_sid: str = field(repr=False)
    aces: tuple[AceObservation, ...]
    reparse: bool
    hard_link_count: int


@dataclass(frozen=True, slots=True)
class DaclExpectation:
    artifact: str
    expected_owner_sid: str = field(repr=False)
    allowed_sids: frozenset[str] = field(repr=False)
    denied_client_sids: frozenset[str] = field(repr=False)
    require_protected: bool = True


def classify_dacl(
    observation: DaclObservation, expectation: DaclExpectation
) -> tuple[Evidence, ...]:
    scope = STRUCTURE_SCOPE
    prefix = f"dacl.{expectation.artifact}"
    if (
        expectation.artifact != observation.artifact
        or not expectation.require_protected
        or not expectation.expected_owner_sid
        or expectation.expected_owner_sid in expectation.denied_client_sids
        or expectation.allowed_sids & expectation.denied_client_sids
    ):
        return (
            Evidence(
                f"{prefix}.expectation_valid",
                Status.FAIL,
                "invalid expectation",
                "protected, exact owner, no client principal allowed",
                scope,
                "corrected DACL expectation",
            ),
        )
    evidence = [
        Evidence(
            f"{prefix}.protected",
            Status.PASS if observation.protected else Status.FAIL,
            "protected" if observation.protected else "not protected",
            "protected DACL",
            scope,
        ),
        Evidence(
            f"{prefix}.owner_exact",
            Status.PASS
            if observation.owner_sid == expectation.expected_owner_sid
            else Status.FAIL,
            "owner matches"
            if observation.owner_sid == expectation.expected_owner_sid
            else "owner differs",
            "exact broker owner",
            scope,
        ),
    ]
    client_write = [
        ace
        for ace in observation.aces
        if ace.allow
        and ace.sid in expectation.denied_client_sids
        and ace.rights & _WRITE_LIKE
    ]
    inherited_client_write = [ace for ace in client_write if ace.inherited]
    evidence.append(
        Evidence(
            f"{prefix}.no_client_write_delete",
            Status.FAIL if client_write else Status.PASS,
            "client write/delete ACE present" if client_write else "absent",
            "no ordinary-client write, delete or ownership ACE",
            scope,
        )
    )
    evidence.append(
        Evidence(
            f"{prefix}.no_inherited_client_write",
            Status.FAIL if inherited_client_write else Status.PASS,
            "inherited client write ACE present"
            if inherited_client_write
            else "absent",
            "no inherited ordinary-client write ACE",
            scope,
        )
    )
    unauthorized_inherited = [
        ace
        for ace in observation.aces
        if ace.inherited and ace.sid not in expectation.allowed_sids
    ]
    evidence.append(
        Evidence(
            f"{prefix}.no_unauthorized_inherited_ace",
            Status.FAIL if unauthorized_inherited else Status.PASS,
            "unauthorized inherited ACE" if unauthorized_inherited else "absent",
            "only allowed principals inherited",
            scope,
        )
    )
    unauthorized_allow = [
        ace
        for ace in observation.aces
        if ace.allow and ace.sid not in expectation.allowed_sids
    ]
    evidence.append(
        Evidence(
            f"{prefix}.no_unauthorized_allow_ace",
            Status.FAIL if unauthorized_allow else Status.PASS,
            "unauthorized allow ACE present" if unauthorized_allow else "absent",
            "only allowed principals granted access",
            scope,
        )
    )
    evidence.append(
        Evidence(
            f"{prefix}.no_reparse_point",
            Status.FAIL if observation.reparse else Status.PASS,
            "reparse point" if observation.reparse else "absent",
            "not a reparse point",
            scope,
        )
    )
    if observation.kind == "file":
        evidence.append(
            Evidence(
                f"{prefix}.single_hard_link",
                Status.PASS if observation.hard_link_count == 1 else Status.FAIL,
                f"link count {observation.hard_link_count}",
                "link count 1",
                scope,
            )
        )
    return tuple(evidence)


def run_read_only_precheck(
    client: TokenSnapshot | None, broker: TokenSnapshot | None
) -> PrecheckReport:
    return PrecheckReport(Mode.READ_ONLY_PRECHECK, classify_principals(client, broker))


def run_disposable_vm_experiment(
    prerequisites: DisposableVmPrerequisites,
) -> PrecheckReport:
    """Classify prerequisites only. The experiment body is intentionally absent."""
    evidence: Iterable[Evidence] = classify_disposable_vm(prerequisites)
    body = Evidence(
        "vm.experiment_body",
        Status.BLOCKED,
        "not implemented in this harness",
        "separately authorized experiment body",
        QUALIFICATION_SCOPE,
        "separate operator authorization and experiment body",
    )
    return PrecheckReport(Mode.DISPOSABLE_VM_EXPERIMENT, (*evidence, body))
