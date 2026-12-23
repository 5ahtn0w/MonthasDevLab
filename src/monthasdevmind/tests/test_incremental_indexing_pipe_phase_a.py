"""Disposable Phase A named-pipe endpoint harness (test-only, not executed in I1-A).

Native bindings are declared lazily by ``_declare_bindings`` and are never
invoked at import or by the static tests. Pure helpers validate the candidate
descriptor and read-back values. Nothing here grants authority.
"""

# ct.WinDLL compare nelle annotazioni: senza questa riga il modulo non si carica fuori da Windows.
from __future__ import annotations

import ast
import ctypes as ct
import multiprocessing
import re
import secrets
import struct
import sys
import time
from collections.abc import Callable
from ctypes import wintypes as wt
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, NoReturn

import pytest

_TEST_PREFIX = "monthasdevmind-test-n6-phasea-"
_PIPE_PATH = "\\\\.\\pipe\\"
_NAME_RANDOM_BYTES = 16
_NAME_PATTERN = re.compile(re.escape(_PIPE_PATH + _TEST_PREFIX) + r"[0-9a-f]{32}")
_NORMAL_EXECUTION_SECONDS = 17.0
_TERMINATION_RESERVE_SECONDS = 3.0
_PROCESS_TIMEOUT_SECONDS = 20.0

_FILE_READ_DATA = 0x00000001
_FILE_WRITE_DATA = 0x00000002
_FILE_CREATE_PIPE_INSTANCE = 0x00000004
_SYNCHRONIZE = 0x00100000
_SERVER_MASK = (
    _FILE_READ_DATA | _FILE_WRITE_DATA | _FILE_CREATE_PIPE_INSTANCE | _SYNCHRONIZE
)
_CLIENT_MASK = _FILE_READ_DATA | _FILE_WRITE_DATA | _SYNCHRONIZE
_C3_MASK = _SERVER_MASK & ~_FILE_CREATE_PIPE_INSTANCE
_TEST_ACE_MASKS = frozenset({_SERVER_MASK, _C3_MASK})
_FORBIDDEN_RIGHTS = (
    0x10000000,  # GENERIC_ALL
    0x80000000,  # GENERIC_READ
    0x40000000,  # GENERIC_WRITE
    0x00040000,  # WRITE_DAC
    0x00080000,  # WRITE_OWNER
    0x00010000,  # DELETE
    0x00020000,  # READ_CONTROL
)

_PIPE_ACCESS_DUPLEX = 0x00000003
# Same bit as WRITE_OWNER in dwOpenMode; effective handle rights are NOT VERIFIED.
_FILE_FLAG_FIRST_PIPE_INSTANCE = 0x00080000
_PIPE_TYPE_BYTE = 0x00000000
_PIPE_READMODE_BYTE = 0x00000000
_PIPE_WAIT = 0x00000000
_PIPE_REJECT_REMOTE_CLIENTS = 0x00000008
_MAX_INSTANCES = 2
_BUFFER_SIZE = 4096

_SDDL_REVISION_1 = 1
_SE_KERNEL_OBJECT = 6
_OWNER_SECURITY_INFORMATION = 0x00000001
_DACL_SECURITY_INFORMATION = 0x00000004
_SE_DACL_PROTECTED = 0x1000
_ACL_SIZE_INFORMATION_CLASS = 2
_ACCESS_ALLOWED_ACE_TYPE = 0
_TOKEN_QUERY = 0x0008
_TOKEN_USER = 1
_INVALID_HANDLE = ct.c_void_p(-1).value
# Impaginazione binaria delle strutture ACL di Windows: wintypes.ULONG/DWORD sono c_ulong,
# 4 byte su Windows (LLP64) e 8 su Linux/macOS (LP64); fuori da Windows gli offset non sono quelli veri.

_SID_PATTERN = re.compile(r"S-1-[0-9]+(?:-[0-9]+){1,14}")
_BROAD_SIDS = frozenset({"S-1-1-0", "S-1-5-7", "S-1-5-11", "S-1-5-18", "S-1-5-32-544"})

_MESSAGES = {
    "sid": "Trustee SID rejected.",
    "broad_sid": "Broad trustee rejected.",
    "mask": "Access mask rejected.",
    "descriptor": "Security descriptor rejected.",
    "dacl_null": "NULL DACL rejected.",
    "owner": "Unexpected owner rejected.",
    "ace": "Unexpected ACE rejected.",
    "native": "Native call failed.",
    "timeout": "Process timeout.",
    "cleanup": "Cleanup uncertain.",
    "readback_access": "Readback access requires a contract decision.",
    "process_state": "Unexpected process state.",
}


class _PhaseAReject(Exception):
    """Fixed, privacy-safe rejection carrying no input or native detail."""


def _reject(code: str) -> NoReturn:
    raise _PhaseAReject(_MESSAGES[code]) from None


@dataclass(frozen=True, slots=True)
class _CollisionScenario:
    name: str
    ace_mask: int
    first_instance_flag: bool
    expect_success: bool


_COLLISION_SCENARIOS = (
    _CollisionScenario("C1", _SERVER_MASK, False, True),
    _CollisionScenario("C2", _SERVER_MASK, True, False),
    _CollisionScenario("C3", _C3_MASK, False, False),
)


@dataclass(frozen=True, slots=True)
class _Readback:
    dacl_null: bool
    protected: bool
    owner_sid: str | None
    owner_defaulted: bool
    aces: tuple[tuple[int, int, str], ...]


@dataclass(frozen=True, slots=True)
class _Observation:
    owner_defaulted: bool
    owner_matches_trustee: bool


def _new_pipe_name() -> str:
    return _PIPE_PATH + _TEST_PREFIX + secrets.token_hex(_NAME_RANDOM_BYTES)


def _is_test_only_name(name: str) -> bool:
    return _NAME_PATTERN.fullmatch(name) is not None


def _candidate_descriptor(mask: int, trustee_sid: str) -> str:
    if mask not in _TEST_ACE_MASKS:
        _reject("mask")
    if _SID_PATTERN.fullmatch(trustee_sid) is None:
        _reject("sid")
    if trustee_sid in _BROAD_SIDS:
        _reject("broad_sid")
    return f"D:P(A;;0x{mask:x};;;{trustee_sid})"


def _validate_readback(
    readback: _Readback,
    *,
    trustee_sid: str,
    allowed_owner_sids: frozenset[str],
) -> _Observation:
    if readback.dacl_null:
        _reject("dacl_null")
    if not readback.protected:
        _reject("descriptor")
    if readback.owner_sid is None or readback.owner_sid not in allowed_owner_sids:
        _reject("owner")
    if len(readback.aces) != 1:
        _reject("ace")
    ace_type, mask, sid = readback.aces[0]
    if ace_type != _ACCESS_ALLOWED_ACE_TYPE or sid != trustee_sid:
        _reject("ace")
    if mask != _SERVER_MASK:
        _reject("mask")
    return _Observation(
        owner_defaulted=readback.owner_defaulted,
        owner_matches_trustee=readback.owner_sid == trustee_sid,
    )


class _SecurityAttributes(ct.Structure):
    _fields_ = [
        ("nLength", wt.DWORD),
        ("lpSecurityDescriptor", ct.c_void_p),
        ("bInheritHandle", wt.BOOL),
    ]


class _AceHeader(ct.Structure):
    _fields_ = [
        ("AceType", ct.c_ubyte),
        ("AceFlags", ct.c_ubyte),
        ("AceSize", ct.c_ushort),
    ]


class _AccessAllowedAce(ct.Structure):
    _fields_ = [
        ("Header", _AceHeader),
        ("Mask", wt.DWORD),
        ("SidStart", wt.DWORD),
    ]


class _AclHeader(ct.Structure):
    _fields_ = [
        ("AclRevision", ct.c_ubyte),
        ("Sbz1", ct.c_ubyte),
        ("AclSize", ct.c_ushort),
        ("AceCount", ct.c_ushort),
        ("Sbz2", ct.c_ushort),
    ]


class _AclSizeInformation(ct.Structure):
    _fields_ = [
        ("AceCount", wt.DWORD),
        ("AclBytesInUse", wt.DWORD),
        ("AclBytesFree", wt.DWORD),
    ]


_ERROR_ACCESS_DENIED = 5
_SID_OFFSET = _AccessAllowedAce.SidStart.offset
_MIN_SID_LENGTH = 8
_MAX_SUBAUTHORITIES = 15


def _as_void(obj: object) -> ct.c_void_p:
    return ct.cast(ct.pointer(obj), ct.c_void_p)


def _local_free(kernel: ct.WinDLL, pointer: ct.c_void_p) -> None:
    if kernel.LocalFree(pointer):
        _reject("cleanup")


def _close_handle(kernel: ct.WinDLL, handle: int) -> None:
    if not kernel.CloseHandle(handle):
        _reject("cleanup")


def _is_pipe_handle(handle: object) -> bool:
    return handle not in (None, 0, _INVALID_HANDLE)


def _release_creation_resources(
    kernel: ct.WinDLL, handle: int | None, descriptor: ct.c_void_p
) -> None:
    """Free the descriptor once; if that fails, close the pipe handle once."""
    try:
        _local_free(kernel, descriptor)
    except _PhaseAReject:
        if handle is not None:
            _close_handle(kernel, handle)
        raise


def _validate_acl_header(acl: bytes, ace_count: int, bytes_in_use: int) -> None:
    """Check the copied ACL header against GetAclInformation; no revision assumed."""
    if len(acl) < ct.sizeof(_AclHeader) or len(acl) != bytes_in_use:
        _reject("ace")
    header = _AclHeader.from_buffer_copy(acl)
    if header.AceCount != ace_count or header.AclSize < bytes_in_use:
        _reject("ace")


def _split_aces(acl: bytes, ace_count: int) -> tuple[bytes, ...]:
    """Split a copied ACL into ACE slices, never past the ACL byte length."""
    if len(acl) < ct.sizeof(_AclHeader):
        _reject("ace")
    offset = ct.sizeof(_AclHeader)
    slices = []
    for _ in range(ace_count):
        if offset + ct.sizeof(_AceHeader) > len(acl):
            _reject("ace")
        size = _AceHeader.from_buffer_copy(acl, offset).AceSize
        if size < ct.sizeof(_AceHeader) or offset + size > len(acl):
            _reject("ace")
        slices.append(acl[offset : offset + size])
        offset += size
    if offset != len(acl):
        _reject("ace")
    return tuple(slices)


def _parse_ace(raw: bytes) -> tuple[int, int, bytes]:
    """Parse one copied ACE; the SID is read only inside the declared AceSize."""
    if len(raw) < ct.sizeof(_AceHeader):
        _reject("ace")
    header = _AceHeader.from_buffer_copy(raw)
    if header.AceType != _ACCESS_ALLOWED_ACE_TYPE:
        return header.AceType, 0, b""
    if header.AceSize != len(raw) or len(raw) < _SID_OFFSET + _MIN_SID_LENGTH:
        _reject("ace")
    access = _AccessAllowedAce.from_buffer_copy(raw)
    revision = raw[_SID_OFFSET]
    subauthorities = raw[_SID_OFFSET + 1]
    if revision != 1 or subauthorities > _MAX_SUBAUTHORITIES:
        _reject("ace")
    sid_length = _MIN_SID_LENGTH + 4 * subauthorities
    if _SID_OFFSET + sid_length > len(raw):
        _reject("ace")
    return header.AceType, access.Mask, raw[_SID_OFFSET : _SID_OFFSET + sid_length]


def _declare_bindings() -> tuple[ct.WinDLL, ct.WinDLL]:
    """Declare prototypes only; this function is never invoked in I1-A."""
    advapi = ct.WinDLL("advapi32", use_last_error=True)
    kernel = ct.WinDLL("kernel32", use_last_error=True)
    declarations = (
        (
            kernel,
            "CreateNamedPipeW",
            wt.HANDLE,
            [
                wt.LPCWSTR,
                wt.DWORD,
                wt.DWORD,
                wt.DWORD,
                wt.DWORD,
                wt.DWORD,
                wt.DWORD,
                ct.c_void_p,
            ],
        ),
        (
            kernel,
            "CreateFileW",
            wt.HANDLE,
            [
                wt.LPCWSTR,
                wt.DWORD,
                wt.DWORD,
                ct.c_void_p,
                wt.DWORD,
                wt.DWORD,
                wt.HANDLE,
            ],
        ),
        (kernel, "ConnectNamedPipe", wt.BOOL, [wt.HANDLE, ct.c_void_p]),
        (
            kernel,
            "ReadFile",
            wt.BOOL,
            [
                wt.HANDLE,
                ct.c_void_p,
                wt.DWORD,
                ct.POINTER(wt.DWORD),
                ct.c_void_p,
            ],
        ),
        (
            kernel,
            "WriteFile",
            wt.BOOL,
            [
                wt.HANDLE,
                ct.c_void_p,
                wt.DWORD,
                ct.POINTER(wt.DWORD),
                ct.c_void_p,
            ],
        ),
        (kernel, "CloseHandle", wt.BOOL, [wt.HANDLE]),
        (kernel, "LocalFree", ct.c_void_p, [ct.c_void_p]),
        (kernel, "GetCurrentProcess", wt.HANDLE, []),
        (
            advapi,
            "ConvertStringSecurityDescriptorToSecurityDescriptorW",
            wt.BOOL,
            [
                wt.LPCWSTR,
                wt.DWORD,
                ct.POINTER(ct.c_void_p),
                ct.POINTER(wt.ULONG),
            ],
        ),
        (
            advapi,
            "GetSecurityInfo",
            wt.DWORD,
            [
                wt.HANDLE,
                wt.DWORD,
                wt.DWORD,
                ct.POINTER(ct.c_void_p),
                ct.POINTER(ct.c_void_p),
                ct.POINTER(ct.c_void_p),
                ct.POINTER(ct.c_void_p),
                ct.POINTER(ct.c_void_p),
            ],
        ),
        (
            advapi,
            "GetSecurityDescriptorControl",
            wt.BOOL,
            [
                ct.c_void_p,
                ct.POINTER(wt.WORD),
                ct.POINTER(wt.DWORD),
            ],
        ),
        (
            advapi,
            "GetSecurityDescriptorDacl",
            wt.BOOL,
            [
                ct.c_void_p,
                ct.POINTER(wt.BOOL),
                ct.POINTER(ct.c_void_p),
                ct.POINTER(wt.BOOL),
            ],
        ),
        (
            advapi,
            "GetSecurityDescriptorOwner",
            wt.BOOL,
            [
                ct.c_void_p,
                ct.POINTER(ct.c_void_p),
                ct.POINTER(wt.BOOL),
            ],
        ),
        (
            advapi,
            "GetAclInformation",
            wt.BOOL,
            [
                ct.c_void_p,
                ct.c_void_p,
                wt.DWORD,
                ct.c_int,
            ],
        ),
        (
            advapi,
            "ConvertSidToStringSidW",
            wt.BOOL,
            [
                ct.c_void_p,
                ct.POINTER(wt.LPWSTR),
            ],
        ),
        (
            advapi,
            "OpenProcessToken",
            wt.BOOL,
            [
                wt.HANDLE,
                wt.DWORD,
                ct.POINTER(wt.HANDLE),
            ],
        ),
        (
            advapi,
            "GetTokenInformation",
            wt.BOOL,
            [
                wt.HANDLE,
                ct.c_int,
                ct.c_void_p,
                wt.DWORD,
                ct.POINTER(wt.DWORD),
            ],
        ),
    )
    for library, name, restype, argtypes in declarations:
        function = getattr(library, name)
        function.restype = restype
        function.argtypes = argtypes
    return advapi, kernel


def _sid_text(advapi: ct.WinDLL, kernel: ct.WinDLL, sid_address: int) -> str:
    output = wt.LPWSTR()
    if not advapi.ConvertSidToStringSidW(ct.c_void_p(sid_address), ct.byref(output)):
        _reject("native")
    try:
        return output.value
    finally:
        _local_free(kernel, ct.cast(output, ct.c_void_p))


def _sid_bytes_text(advapi: ct.WinDLL, kernel: ct.WinDLL, sid: bytes) -> str:
    buffer = ct.create_string_buffer(sid, len(sid))
    return _sid_text(advapi, kernel, ct.addressof(buffer))


def _own_user_sid_text() -> str:
    advapi, kernel = _declare_bindings()
    token = wt.HANDLE()
    if not advapi.OpenProcessToken(
        kernel.GetCurrentProcess(), _TOKEN_QUERY, ct.byref(token)
    ):
        _reject("native")
    try:
        size = wt.DWORD()
        advapi.GetTokenInformation(token, _TOKEN_USER, None, 0, ct.byref(size))
        buffer = ct.create_string_buffer(size.value)
        if not advapi.GetTokenInformation(
            token, _TOKEN_USER, ct.cast(buffer, ct.c_void_p), size, ct.byref(size)
        ):
            _reject("native")
        sid_address = ct.cast(buffer, ct.POINTER(ct.c_void_p)).contents.value
        return _sid_text(advapi, kernel, sid_address)
    finally:
        _close_handle(kernel, token)


def _read_descriptor(handle: int) -> _Readback:
    advapi, kernel = _declare_bindings()
    owner_ptr = ct.c_void_p()
    group_ptr = ct.c_void_p()
    dacl_ptr = ct.c_void_p()
    sacl_ptr = ct.c_void_p()
    security_descriptor = ct.c_void_p()
    status = advapi.GetSecurityInfo(
        handle,
        _SE_KERNEL_OBJECT,
        _OWNER_SECURITY_INFORMATION | _DACL_SECURITY_INFORMATION,
        ct.byref(owner_ptr),
        ct.byref(group_ptr),
        ct.byref(dacl_ptr),
        ct.byref(sacl_ptr),
        ct.byref(security_descriptor),
    )
    if status == _ERROR_ACCESS_DENIED:
        _reject("readback_access")
    if status != 0:
        _reject("native")
    try:
        control = wt.WORD()
        revision = wt.DWORD()
        if not advapi.GetSecurityDescriptorControl(
            security_descriptor, ct.byref(control), ct.byref(revision)
        ):
            _reject("native")
        protected = bool(control.value & _SE_DACL_PROTECTED)

        owner = ct.c_void_p()
        owner_defaulted = wt.BOOL()
        if not advapi.GetSecurityDescriptorOwner(
            security_descriptor, ct.byref(owner), ct.byref(owner_defaulted)
        ):
            _reject("native")
        owner_sid = _sid_text(advapi, kernel, owner.value) if owner.value else None

        present = wt.BOOL()
        dacl = ct.c_void_p()
        dacl_defaulted = wt.BOOL()
        if not advapi.GetSecurityDescriptorDacl(
            security_descriptor,
            ct.byref(present),
            ct.byref(dacl),
            ct.byref(dacl_defaulted),
        ):
            _reject("native")
        if not present.value or not dacl.value:
            return _Readback(
                True, protected, owner_sid, bool(owner_defaulted.value), ()
            )

        info = _AclSizeInformation()
        if not advapi.GetAclInformation(
            dacl, _as_void(info), ct.sizeof(info), _ACL_SIZE_INFORMATION_CLASS
        ):
            _reject("native")
        acl_bytes = ct.string_at(dacl.value, info.AclBytesInUse)
        _validate_acl_header(acl_bytes, info.AceCount, info.AclBytesInUse)
        aces = []
        for raw in _split_aces(acl_bytes, info.AceCount):
            ace_type, mask, sid_bytes = _parse_ace(raw)
            sid = (
                _sid_bytes_text(advapi, kernel, sid_bytes)
                if ace_type == _ACCESS_ALLOWED_ACE_TYPE
                else ""
            )
            aces.append((ace_type, mask, sid))
        return _Readback(
            False,
            protected,
            owner_sid,
            bool(owner_defaulted.value),
            tuple(aces),
        )
    finally:
        if security_descriptor.value:
            _local_free(kernel, security_descriptor)


def _create_first_instance(
    name: str,
    descriptor: str,
    bindings: tuple[Any, Any] | None = None,
) -> int:
    advapi, kernel = _declare_bindings() if bindings is None else bindings
    security_descriptor = ct.c_void_p()
    size = wt.ULONG()
    if not advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW(
        descriptor, _SDDL_REVISION_1, ct.byref(security_descriptor), ct.byref(size)
    ):
        _reject("native")
    handle = None
    try:
        attributes = _SecurityAttributes(
            ct.sizeof(_SecurityAttributes), security_descriptor, False
        )
        handle = kernel.CreateNamedPipeW(
            name,
            _PIPE_ACCESS_DUPLEX | _FILE_FLAG_FIRST_PIPE_INSTANCE,
            _PIPE_TYPE_BYTE
            | _PIPE_READMODE_BYTE
            | _PIPE_WAIT
            | _PIPE_REJECT_REMOTE_CLIENTS,
            _MAX_INSTANCES,
            _BUFFER_SIZE,
            _BUFFER_SIZE,
            0,
            _as_void(attributes),
        )
    finally:
        _release_creation_resources(
            kernel,
            handle if _is_pipe_handle(handle) else None,
            security_descriptor,
        )
    if not _is_pipe_handle(handle):
        _reject("native")
    return handle


_ORDINARY_ERRORS = (OSError, ValueError, AssertionError)


def _probe_alive(child: Any) -> bool | None:
    """Return the liveness state, or None when it cannot be determined."""
    try:
        return bool(child.is_alive())
    except _ORDINARY_ERRORS:
        return None


def _best_effort_terminate(child: Any) -> None:
    """Request termination without waiting; the caller always rejects as cleanup."""
    try:
        child.terminate()
    except _ORDINARY_ERRORS:
        return


def _alive_or_fail(child: Any) -> bool:
    state = _probe_alive(child)
    if state is None:
        _best_effort_terminate(child)
        _reject("cleanup")
    return state


def _primary_join(child: Any, timeout: float) -> None:
    try:
        child.join(timeout)
    except _ORDINARY_ERRORS:
        _best_effort_terminate(child)
        _reject("cleanup")


def _join(child: Any, timeout: float) -> None:
    try:
        child.join(timeout)
    except _ORDINARY_ERRORS:
        _reject("cleanup")


def _exitcode(child: Any) -> int | None:
    try:
        return child.exitcode
    except _ORDINARY_ERRORS:
        _reject("cleanup")


def _terminate(child: Any) -> None:
    try:
        child.terminate()
    except _ORDINARY_ERRORS:
        _reject("cleanup")


def _close_if_dead(child: Any) -> None:
    state = _probe_alive(child)
    if state is None:
        _reject("cleanup")
    if state:
        return
    try:
        child.close()
    except _ORDINARY_ERRORS:
        _reject("cleanup")


def _contain_partial_start(
    child: Any, deadline: float, clock: Callable[[], float]
) -> NoReturn:
    """A child whose start raised may be unregistered: never claim no orphan."""
    state = _probe_alive(child)
    if state is None:
        _best_effort_terminate(child)
    elif state:
        _terminate(child)
        _join(child, min(_TERMINATION_RESERVE_SECONDS, max(0.0, deadline - clock())))
    _reject("cleanup")


class _ChildGuard:
    """Forwards to one child; termination and close each happen at most once."""

    def __init__(self, child: Any) -> None:
        self._child = child
        self._terminate_requested = False
        self._closed = False

    def start(self) -> None:
        self._child.start()

    def join(self, timeout: float | None = None) -> None:
        self._child.join(timeout)

    def is_alive(self) -> bool:
        return self._child.is_alive()

    @property
    def exitcode(self) -> int | None:
        return self._child.exitcode

    def terminate(self) -> None:
        if self._terminate_requested:
            return
        self._terminate_requested = True
        self._child.terminate()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._child.close()


def _best_effort_join(child: Any, timeout: float) -> None:
    try:
        child.join(timeout)
    except _ORDINARY_ERRORS:
        return


def _best_effort_close(child: Any) -> None:
    try:
        child.close()
    except _ORDINARY_ERRORS:
        return


def _interrupt_cleanup(child: Any, deadline: float, clock: Callable[[], float]) -> None:
    """Best-effort containment after a BaseException; the caller re-raises it.

    Terminates a child that may exist, joins within the termination reserve and
    closes only on confirmed exit. Cleanup never raises, so the original
    interruption is never replaced; a nested interruption is swallowed here.
    """
    try:
        state = _probe_alive(child)
        if state is not False:
            _best_effort_terminate(child)
            if state:
                _best_effort_join(
                    child,
                    min(_TERMINATION_RESERVE_SECONDS, max(0.0, deadline - clock())),
                )
            state = _probe_alive(child)
        if state is False:
            _best_effort_close(child)
    except BaseException:  # noqa: BLE001 - nested interrupt must not replace the original
        return


def _run_bounded(
    target: Callable[..., None],
    *args: object,
    clock: Callable[[], float] = time.monotonic,
    context: Any = None,
) -> None:
    """Run one disposable child under one 20 s monotonic deadline.

    The first 17 s bound normal execution; the final 3 s are the termination
    and cleanup reserve, inside the same 20 s total. Uncertain cleanup fails
    closed, and no success is reported after a timeout.
    """
    if context is None:
        context = multiprocessing.get_context("spawn")
    started_at = clock()
    normal_deadline = started_at + _NORMAL_EXECUTION_SECONDS
    deadline = started_at + _PROCESS_TIMEOUT_SECONDS
    try:
        child = _ChildGuard(context.Process(target=target, args=args, daemon=True))
    except _ORDINARY_ERRORS:
        _reject("process_state")
    try:
        child.start()
    except _ORDINARY_ERRORS:
        _contain_partial_start(child, deadline, clock)
    except BaseException:
        _interrupt_cleanup(child, deadline, clock)
        raise
    try:
        _supervise(child, clock, normal_deadline, deadline)
    except _PhaseAReject:
        _close_if_dead(child)
        raise
    except BaseException:
        _interrupt_cleanup(child, deadline, clock)
        raise
    _close_if_dead(child)


def _supervise(
    child: Any, clock: Callable[[], float], normal_deadline: float, deadline: float
) -> None:
    _primary_join(child, max(0.0, normal_deadline - clock()))
    if _alive_or_fail(child):
        _terminate(child)
        _join(child, max(0.0, deadline - clock()))
        if _probe_alive(child) is not False:
            _reject("cleanup")
        _reject("timeout")
    if _exitcode(child) != 0:
        _reject("process_state")


_FORBIDDEN_IDENTIFIERS = frozenset(
    {
        "ImpersonateNamedPipeClient",
        "RevertToSelf",
        "ImpersonateSelf",
        "ImpersonateLoggedOnUser",
        "SetThreadToken",
        "OpenThreadToken",
        "DuplicateToken",
        "OpenSCManagerW",
        "CreateServiceW",
        "StartServiceW",
        "OpenServiceW",
        "DeleteService",
        "SetNamedSecurityInfoW",
        "SetSecurityInfo",
        "SetNamedSecurityInfo",
    }
)
_FORBIDDEN_IMPORT_ROOTS = frozenset(
    {
        "win32pipe",
        "win32security",
        "win32service",
        "win32api",
        "pywintypes",
        "sqlite3",
        "monthasdevmind",
    }
)
_FORBIDDEN_CALLS = frozenset({"open", "write_text", "write_bytes", "mkdir", "unlink"})
_TOP_LEVEL_CALLS = frozenset({"frozenset", "_CollisionScenario", "_Readback"})
_TOP_LEVEL_ATTRIBUTE_CALLS = frozenset(
    {("re", "compile"), ("re", "escape"), ("ct", "c_void_p")}
)


def _module_tree() -> ast.Module:
    return ast.parse(Path(__file__).read_text(encoding="utf-8"))


def _identifiers(tree: ast.AST) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            names.add(node.id)
        elif isinstance(node, ast.Attribute):
            names.add(node.attr)
        elif isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.alias):
            names.add(node.name.split(".")[0])
    return names


def _is_allowed_top_level_call(call: ast.Call) -> bool:
    func = call.func
    if isinstance(func, ast.Name):
        return func.id in _TOP_LEVEL_CALLS
    if not (isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name)):
        return False
    return (func.value.id, func.attr) in _TOP_LEVEL_ATTRIBUTE_CALLS


def test_masks_are_exact_individual_rights():
    assert _SERVER_MASK == 0x00100007
    assert _CLIENT_MASK == 0x00100003
    assert _C3_MASK == 0x00100003


def test_candidate_masks_exclude_forbidden_rights():
    for mask in (_SERVER_MASK, _CLIENT_MASK, _C3_MASK):
        assert all(mask & bit == 0 for bit in _FORBIDDEN_RIGHTS)


def test_pipe_flags_match_documented_values():
    assert _FILE_FLAG_FIRST_PIPE_INSTANCE == 0x00080000
    assert _PIPE_REJECT_REMOTE_CLIENTS == 0x00000008
    assert _PIPE_ACCESS_DUPLEX == 0x00000003


def test_pipe_names_are_random_and_test_only():
    first, second = _new_pipe_name(), _new_pipe_name()
    assert first != second
    assert _is_test_only_name(first)
    assert _is_test_only_name(second)
    assert not _is_test_only_name(_PIPE_PATH + "production-endpoint")


def test_candidate_descriptor_is_exact_single_ace():
    sid = "S-1-5-21-1-2-3-1001"
    assert _candidate_descriptor(_SERVER_MASK, sid) == f"D:P(A;;0x100007;;;{sid})"
    assert _candidate_descriptor(_SERVER_MASK, sid) == _candidate_descriptor(
        _SERVER_MASK, sid
    )


@pytest.mark.parametrize(
    "sid",
    [
        "",
        "not-a-sid",
        "S-1-5-21-x",
        "S-1-1-0",
        "S-1-5-7",
        "S-1-5-11",
        "S-1-5-18",
        "S-1-5-32-544",
    ],
)
def test_descriptor_rejects_invalid_and_broad_sids(sid):
    with pytest.raises(_PhaseAReject) as caught:
        _candidate_descriptor(_SERVER_MASK, sid)
    assert str(caught.value) in _MESSAGES.values()
    assert sid == "" or sid not in str(caught.value)


def test_descriptor_rejects_unexpected_mask():
    with pytest.raises(_PhaseAReject):
        _candidate_descriptor(0x10000000, "S-1-5-21-1-2-3-1001")


_GOOD_SID = "S-1-5-21-1-2-3-1001"
_GOOD_READBACK = _Readback(
    dacl_null=False,
    protected=True,
    owner_sid=_GOOD_SID,
    owner_defaulted=True,
    aces=((_ACCESS_ALLOWED_ACE_TYPE, _SERVER_MASK, _GOOD_SID),),
)


def test_readback_accepts_exact_single_ace():
    observation = _validate_readback(
        _GOOD_READBACK,
        trustee_sid=_GOOD_SID,
        allowed_owner_sids=frozenset({_GOOD_SID}),
    )
    assert observation == _Observation(owner_defaulted=True, owner_matches_trustee=True)


@pytest.mark.parametrize(
    "change",
    [
        {"dacl_null": True},
        {"protected": False},
        {"owner_sid": None},
        {"owner_sid": "S-1-5-21-9-9-9-9"},
        {"aces": ()},
        {"aces": ((_ACCESS_ALLOWED_ACE_TYPE, _SERVER_MASK, _GOOD_SID),) * 2},
        {"aces": ((1, _SERVER_MASK, _GOOD_SID),)},
        {"aces": ((_ACCESS_ALLOWED_ACE_TYPE, _SERVER_MASK, "S-1-5-21-9-9-9-9"),)},
        {"aces": ((_ACCESS_ALLOWED_ACE_TYPE, _C3_MASK, _GOOD_SID),)},
        {"aces": ((_ACCESS_ALLOWED_ACE_TYPE, 0x10000000, _GOOD_SID),)},
    ],
)
def test_readback_rejects_fail_closed_cases(change):
    readback = replace(_GOOD_READBACK, **change)
    with pytest.raises(_PhaseAReject) as caught:
        _validate_readback(
            readback,
            trustee_sid=_GOOD_SID,
            allowed_owner_sids=frozenset({_GOOD_SID}),
        )
    assert str(caught.value) in _MESSAGES.values()
    assert _GOOD_SID not in str(caught.value)


def test_rejections_are_privacy_safe_and_chainless():
    with pytest.raises(_PhaseAReject) as caught:
        _candidate_descriptor(_SERVER_MASK, "S-1-5-21-SECRET-1001")
    assert str(caught.value) == _MESSAGES["sid"]
    assert caught.value.__cause__ is None
    assert caught.value.__suppress_context__ is True


def test_collision_scenarios_differ_by_single_controlled_factor():
    scenarios = {scenario.name: scenario for scenario in _COLLISION_SCENARIOS}
    c1, c2, c3 = scenarios["C1"], scenarios["C2"], scenarios["C3"]
    assert c1 == _CollisionScenario("C1", _SERVER_MASK, False, True)
    assert replace(c2, name="C1", first_instance_flag=False, expect_success=True) == c1
    assert c3.ace_mask == _C3_MASK
    assert not c3.first_instance_flag
    assert not c3.expect_success


def test_timeout_is_twenty_seconds():
    assert _PROCESS_TIMEOUT_SECONDS == 20.0


def test_module_defines_no_public_exports():
    module = sys.modules[__name__]
    assert "__all__" not in vars(module)
    tree = _module_tree()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            name = node.name
        elif isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
        else:
            continue
        assert name.startswith(("_", "test_")), name


def test_module_source_has_no_forbidden_identifiers_or_imports():
    tree = _module_tree()
    assert _identifiers(tree).isdisjoint(_FORBIDDEN_IDENTIFIERS)
    imported = {
        alias.name.split(".")[0]
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    imported |= {
        node.module.split(".")[0]
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module
    }
    assert imported.isdisjoint(_FORBIDDEN_IMPORT_ROOTS)


def test_module_has_no_persistent_io_calls():
    for node in ast.walk(_module_tree()):
        if isinstance(node, ast.Call):
            func = node.func
            name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", "")
            assert name not in _FORBIDDEN_CALLS


class _FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


class _FakeProcess:
    """Records joins; never starts a real process."""

    def __init__(
        self,
        clock: _FakeClock,
        *,
        exits_during_join: bool,
        dies_on_terminate: bool,
        exitcode: int,
        start_error: bool = False,
        alive_after_start: bool = False,
        alive_error: bool = False,
        start_exception: type[BaseException] = OSError,
        fail_joins: tuple[int, ...] = (),
        join_exception: type[BaseException] = OSError,
        exit_on_failed_join: bool = False,
        error_type: type[BaseException] = OSError,
        exitcode_error: bool = False,
        close_error: bool = False,
        terminate_error: bool = False,
    ) -> None:
        self.clock = clock
        self.exits_during_join = exits_during_join
        self.dies_on_terminate = dies_on_terminate
        self.exitcode_value = exitcode
        self.start_error = start_error
        self.alive_after_start = alive_after_start
        self.alive_error = alive_error
        self.start_exception = start_exception
        self.fail_joins = fail_joins
        self.join_exception = join_exception
        self.exit_on_failed_join = exit_on_failed_join
        self.error_type = error_type
        self.exitcode_error = exitcode_error
        self.close_error = close_error
        self.terminate_error = terminate_error
        self.alive = False
        self.joins: list[float] = []
        self.terminated = False
        self.terminate_calls = 0
        self.closed = False
        self.close_calls = 0

    def start(self) -> None:
        if self.start_error:
            self.alive = self.alive_after_start
            raise self.start_exception("fake start failure")
        self.alive = True

    def join(self, timeout: float | None = None) -> None:
        index = len(self.joins)
        self.joins.append(timeout)
        if index in self.fail_joins:
            if self.exit_on_failed_join:
                self.alive = False
            raise self.join_exception("fake join failure")
        if self.alive and self.exits_during_join:
            self.alive = False
        elif self.alive and timeout is not None:
            self.clock.now += timeout

    def is_alive(self) -> bool:
        if self.alive_error:
            raise self.error_type("fake liveness failure")
        return self.alive

    def terminate(self) -> None:
        self.terminated = True
        self.terminate_calls += 1
        if self.terminate_error:
            raise self.error_type("fake terminate failure")
        if self.dies_on_terminate:
            self.alive = False

    @property
    def exitcode(self) -> int | None:
        if self.exitcode_error:
            raise self.error_type("fake exitcode failure")
        return None if self.alive else self.exitcode_value

    def close(self) -> None:
        self.close_calls += 1
        if self.alive:
            raise AssertionError("close on a live process")
        if self.close_error:
            raise self.error_type("fake close failure")
        self.closed = True


class _FakeContext:
    def __init__(self, process: _FakeProcess, *, construct_error: bool = False) -> None:
        self.process = process
        self.construct_error = construct_error

    def Process(self, target: object, args: tuple, daemon: bool) -> _FakeProcess:
        if self.construct_error:
            raise OSError("fake construction failure")
        return self.process


def _run_fake(
    process: _FakeProcess, clock: _FakeClock, *, construct_error: bool = False
) -> None:
    _run_bounded(
        lambda: None,
        clock=clock,
        context=_FakeContext(process, construct_error=construct_error),
    )


def test_bounded_runner_shares_one_monotonic_deadline():
    clock = _FakeClock()
    process = _FakeProcess(
        clock, exits_during_join=False, dies_on_terminate=True, exitcode=0
    )
    with pytest.raises(_PhaseAReject) as caught:
        _run_fake(process, clock)
    assert str(caught.value) == _MESSAGES["timeout"]
    assert process.joins == [17.0, 3.0]
    assert sum(process.joins) <= _PROCESS_TIMEOUT_SECONDS
    assert process.terminated and process.closed


def test_bounded_runner_fails_closed_when_cleanup_uncertain():
    clock = _FakeClock()
    process = _FakeProcess(
        clock, exits_during_join=False, dies_on_terminate=False, exitcode=0
    )
    with pytest.raises(_PhaseAReject) as caught:
        _run_fake(process, clock)
    assert str(caught.value) == _MESSAGES["cleanup"]
    assert not process.closed


def test_bounded_runner_accepts_clean_exit_within_one_join():
    clock = _FakeClock()
    process = _FakeProcess(
        clock, exits_during_join=True, dies_on_terminate=False, exitcode=0
    )
    _run_fake(process, clock)
    assert process.joins == [17.0]
    assert process.closed


def test_bounded_runner_rejects_nonzero_exit():
    clock = _FakeClock()
    process = _FakeProcess(
        clock, exits_during_join=True, dies_on_terminate=False, exitcode=3
    )
    with pytest.raises(_PhaseAReject) as caught:
        _run_fake(process, clock)
    assert str(caught.value) == _MESSAGES["process_state"]


class _FakeKernel:
    def __init__(self, *, close_ok: bool, free_result: int) -> None:
        self.close_ok = close_ok
        self.free_result = free_result

    def CloseHandle(self, handle: int) -> bool:
        return self.close_ok

    def LocalFree(self, pointer: object) -> int:
        return self.free_result


def test_cleanup_failures_are_explicit_and_privacy_safe():
    with pytest.raises(_PhaseAReject) as caught:
        _close_handle(_FakeKernel(close_ok=False, free_result=0), 1)
    assert str(caught.value) == _MESSAGES["cleanup"]
    with pytest.raises(_PhaseAReject) as caught:
        _local_free(_FakeKernel(close_ok=True, free_result=7), None)
    assert str(caught.value) == _MESSAGES["cleanup"]
    _close_handle(_FakeKernel(close_ok=True, free_result=0), 1)
    _local_free(_FakeKernel(close_ok=True, free_result=0), None)


def _sid_bytes(revision: int = 1, subauthorities: tuple[int, ...] = (0,)) -> bytes:
    body = b"".join(struct.pack("<I", value) for value in subauthorities)
    return bytes([revision, len(subauthorities)]) + (1).to_bytes(6, "big") + body


def _ace_bytes(
    *,
    ace_type: int = 0,
    mask: int = _SERVER_MASK,
    sid: bytes | None = None,
    declared_size: int | None = None,
) -> bytes:
    sid = _sid_bytes() if sid is None else sid
    size = _SID_OFFSET + len(sid) if declared_size is None else declared_size
    return struct.pack("<BBH", ace_type, 0, size) + struct.pack("<I", mask) + sid


@pytest.mark.skipif(
    sys.platform != "win32", reason="layout ABI Windows (ULONG a 4 byte)"
)
def test_access_allowed_ace_sid_start_offset_is_structural():
    assert _SID_OFFSET == 8
    assert _AccessAllowedAce.Mask.offset == 4
    assert _AccessAllowedAce.SidStart.offset == 8
    assert ct.sizeof(_AccessAllowedAce) == 12


@pytest.mark.skipif(
    sys.platform != "win32", reason="layout ABI Windows (ULONG a 4 byte)"
)
def test_valid_ace_yields_mask_and_bounded_sid():
    raw = _ace_bytes()
    ace_type, mask, sid = _parse_ace(raw)
    assert (ace_type, mask) == (_ACCESS_ALLOWED_ACE_TYPE, _SERVER_MASK)
    assert sid == _sid_bytes()


def test_non_allow_ace_is_recorded_without_sid():
    assert _parse_ace(_ace_bytes(ace_type=1)) == (1, 0, b"")


@pytest.mark.parametrize(
    "raw",
    [
        _ace_bytes(declared_size=16),
        _ace_bytes(declared_size=24),
        _ace_bytes()[:10],
        struct.pack("<BBH", 0, 0, 8) + b"\x00\x00\x00\x00",
        _ace_bytes(sid=_sid_bytes(subauthorities=(0, 0, 0))[:12]),
        _ace_bytes(sid=_sid_bytes(revision=2)),
        _ace_bytes(sid=bytes([1, 16]) + bytes(6 + 64)),
    ],
)
def test_malformed_ace_size_and_sid_bounds_are_rejected(raw):
    with pytest.raises(_PhaseAReject) as caught:
        _parse_ace(raw)
    assert str(caught.value) == _MESSAGES["ace"]


def _acl(*aces: bytes, count: int | None = None) -> bytes:
    total = ct.sizeof(_AclHeader) + sum(len(ace) for ace in aces)
    header = struct.pack(
        "<BBHHH", 2, 0, total, len(aces) if count is None else count, 0
    )
    return header + b"".join(aces)


@pytest.mark.skipif(
    sys.platform != "win32", reason="layout ABI Windows (ULONG a 4 byte)"
)
def test_acl_split_is_bounded_by_bytes_in_use():
    acl = _acl(_ace_bytes(), _ace_bytes(ace_type=1))
    slices = _split_aces(acl, 2)
    assert [len(item) for item in slices] == [20, 20]
    for count in (1, 3):
        with pytest.raises(_PhaseAReject) as caught:
            _split_aces(acl, count)
        assert str(caught.value) == _MESSAGES["ace"]
    overflow = _acl(struct.pack("<BBH", 0, 0, 0xFFFF) + b"\x00" * 16)
    with pytest.raises(_PhaseAReject):
        _split_aces(overflow, 1)


def test_timeout_split_is_17_plus_3_inside_twenty_seconds():
    assert _NORMAL_EXECUTION_SECONDS == 17.0
    assert _TERMINATION_RESERVE_SECONDS == 3.0
    assert _PROCESS_TIMEOUT_SECONDS == 20.0
    assert (
        _NORMAL_EXECUTION_SECONDS + _TERMINATION_RESERVE_SECONDS
        == _PROCESS_TIMEOUT_SECONDS
    )


def test_successful_child_completion_reports_no_error():
    clock = _FakeClock()
    process = _FakeProcess(
        clock, exits_during_join=True, dies_on_terminate=False, exitcode=0
    )
    _run_fake(process, clock)
    assert process.joins == [17.0]
    assert not process.terminated
    assert process.closed


def test_child_start_failure_reports_cleanup_uncertainty_without_close():
    clock = _FakeClock()
    process = _FakeProcess(
        clock,
        exits_during_join=False,
        dies_on_terminate=True,
        exitcode=0,
        start_error=True,
    )
    with pytest.raises(_PhaseAReject) as caught:
        _run_fake(process, clock)
    assert str(caught.value) == _MESSAGES["cleanup"]
    assert caught.value.__cause__ is None
    assert not process.terminated
    assert process.joins == []
    assert not process.closed


def test_partial_start_with_live_child_is_terminated_within_reserve():
    clock = _FakeClock()
    process = _FakeProcess(
        clock,
        exits_during_join=False,
        dies_on_terminate=True,
        exitcode=0,
        start_error=True,
        alive_after_start=True,
    )
    with pytest.raises(_PhaseAReject) as caught:
        _run_fake(process, clock)
    assert str(caught.value) == _MESSAGES["cleanup"]
    assert process.terminated
    assert process.joins == [3.0]
    assert not process.closed


def test_partial_start_with_uncertain_cleanup_fails_closed():
    clock = _FakeClock()
    process = _FakeProcess(
        clock,
        exits_during_join=False,
        dies_on_terminate=False,
        exitcode=0,
        start_error=True,
        alive_after_start=True,
    )
    with pytest.raises(_PhaseAReject) as caught:
        _run_fake(process, clock)
    assert str(caught.value) == _MESSAGES["cleanup"]
    assert process.joins == [3.0]
    assert not process.closed


def test_liveness_query_failure_is_cleanup_uncertain():
    clock = _FakeClock()
    process = _FakeProcess(
        clock,
        exits_during_join=False,
        dies_on_terminate=True,
        exitcode=0,
        alive_error=True,
    )
    with pytest.raises(_PhaseAReject) as caught:
        _run_fake(process, clock)
    assert str(caught.value) == _MESSAGES["cleanup"]
    assert process.terminated
    assert not process.closed


class _FakeNative:
    """Records calls; stands in for Windows bindings without invoking them."""

    def __init__(
        self, *, handle: int = 1234, local_free_result: int = 0, close_ok: bool = True
    ) -> None:
        self.handle = handle
        self.local_free_result = local_free_result
        self.close_ok = close_ok
        self.calls: list[tuple[str, tuple]] = []

    def ConvertStringSecurityDescriptorToSecurityDescriptorW(self, *args):
        self.calls.append(("convert", args))
        return 1

    def CreateNamedPipeW(self, *args):
        self.calls.append(("create", args))
        return self.handle

    def LocalFree(self, pointer):
        self.calls.append(("local_free", ()))
        return self.local_free_result

    def CloseHandle(self, handle):
        self.calls.append(("close", (handle,)))
        return 1 if self.close_ok else 0

    def count(self, name: str) -> int:
        return sum(1 for kind, _ in self.calls if kind == name)


_TEST_DESCRIPTOR = "D:P(A;;0x100007;;;S-1-5-21-1-2-3-1001)"


def test_local_free_failure_closes_acquired_pipe_handle_once():
    native = _FakeNative(local_free_result=7)
    with pytest.raises(_PhaseAReject) as caught:
        _create_first_instance(
            _new_pipe_name(), _TEST_DESCRIPTOR, bindings=(native, native)
        )
    assert str(caught.value) == _MESSAGES["cleanup"]
    assert native.count("local_free") == 1
    assert native.count("close") == 1
    assert native.calls[-1] == ("close", (1234,))


def test_close_failure_after_local_free_failure_is_cleanup():
    native = _FakeNative(local_free_result=7, close_ok=False)
    with pytest.raises(_PhaseAReject) as caught:
        _create_first_instance(
            _new_pipe_name(), _TEST_DESCRIPTOR, bindings=(native, native)
        )
    assert str(caught.value) == _MESSAGES["cleanup"]
    assert native.count("local_free") == 1
    assert native.count("close") == 1


def test_successful_creation_keeps_handle_and_frees_descriptor_once():
    native = _FakeNative()
    handle = _create_first_instance(
        _new_pipe_name(), _TEST_DESCRIPTOR, bindings=(native, native)
    )
    assert handle == 1234
    assert native.count("local_free") == 1
    assert native.count("close") == 0


def test_invalid_pipe_handle_is_rejected_without_close():
    native = _FakeNative(handle=_INVALID_HANDLE)
    with pytest.raises(_PhaseAReject) as caught:
        _create_first_instance(
            _new_pipe_name(), _TEST_DESCRIPTOR, bindings=(native, native)
        )
    assert str(caught.value) == _MESSAGES["native"]
    assert native.count("close") == 0
    assert native.count("local_free") == 1


def test_first_instance_flag_is_preserved_in_open_mode():
    native = _FakeNative()
    _create_first_instance(
        _new_pipe_name(), _TEST_DESCRIPTOR, bindings=(native, native)
    )
    create_args = next(args for kind, args in native.calls if kind == "create")
    assert create_args[1] == 0x00080003
    assert create_args[1] & _FILE_FLAG_FIRST_PIPE_INSTANCE
    assert create_args[3] == _MAX_INSTANCES


def test_acl_header_ace_count_mismatch_is_rejected():
    acl = _acl(_ace_bytes(), _ace_bytes(ace_type=1), count=1)
    with pytest.raises(_PhaseAReject) as caught:
        _validate_acl_header(acl, 2, len(acl))
    assert str(caught.value) == _MESSAGES["ace"]
    with pytest.raises(_PhaseAReject):
        _validate_acl_header(_acl(_ace_bytes()), 2, len(_acl(_ace_bytes())))


def test_acl_header_size_below_bytes_in_use_is_rejected():
    acl = _acl(_ace_bytes())
    shrunk = struct.pack("<BBHHH", 2, 0, len(acl) - 1, 1, 0) + acl[8:]
    with pytest.raises(_PhaseAReject) as caught:
        _validate_acl_header(shrunk, 1, len(shrunk))
    assert str(caught.value) == _MESSAGES["ace"]


def test_consistent_acl_header_is_accepted():
    acl = _acl(_ace_bytes())
    _validate_acl_header(acl, 1, len(acl))


def test_ace_size_below_header_is_rejected_by_acl_split():
    acl = _acl(struct.pack("<BBH", 0, 0, 2) + b"\x00\x00")
    with pytest.raises(_PhaseAReject) as caught:
        _split_aces(acl, 1)
    assert str(caught.value) == _MESSAGES["ace"]


def test_windll_is_called_only_inside_declare_bindings():
    for node in _module_tree().body:
        if isinstance(node, ast.FunctionDef) and node.name == "_declare_bindings":
            continue
        for sub in ast.walk(node):
            if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Attribute):
                assert sub.func.attr != "WinDLL"


def test_run_bounded_with_injected_context_never_requests_real_spawn(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("real spawn requested")

    monkeypatch.setattr(multiprocessing, "get_context", forbidden)
    clock = _FakeClock()
    process = _FakeProcess(
        clock, exits_during_join=True, dies_on_terminate=False, exitcode=0
    )
    _run_fake(process, clock)
    assert process.closed


def test_get_context_is_called_only_inside_run_bounded():
    owners = set()
    for node in _module_tree().body:
        if isinstance(node, ast.FunctionDef):
            for sub in ast.walk(node):
                if isinstance(sub, ast.Attribute) and sub.attr == "get_context":
                    owners.add(node.name)
    assert owners == {"_run_bounded"}


def test_module_names_carry_no_authority_surface():
    tree = _module_tree()
    forbidden_words = (
        "broker",
        "enroll",
        "receipt",
        "publication",
        "readiness",
        "f008",
        "sqlite",
    )
    for identifier in _identifiers(tree):
        lowered = identifier.lower()
        assert not any(word in lowered for word in forbidden_words), identifier
    assert "-test-" in _TEST_PREFIX
    assert _is_test_only_name(_new_pipe_name())


_JOIN_FAILURE_TYPES = (OSError, ValueError, AssertionError)


@pytest.mark.parametrize("error", _JOIN_FAILURE_TYPES)
def test_primary_join_failure_with_live_child_attempts_termination(error):
    clock = _FakeClock()
    process = _FakeProcess(
        clock,
        exits_during_join=False,
        dies_on_terminate=False,
        exitcode=0,
        fail_joins=(0,),
        join_exception=error,
    )
    with pytest.raises(_PhaseAReject) as caught:
        _run_fake(process, clock)
    assert str(caught.value) == _MESSAGES["cleanup"]
    assert process.joins == [17.0]
    assert process.terminated
    assert not process.closed


def test_primary_join_failure_with_confirmed_exit_closes_and_fails_closed():
    clock = _FakeClock()
    process = _FakeProcess(
        clock,
        exits_during_join=False,
        dies_on_terminate=True,
        exitcode=0,
        fail_joins=(0,),
        exit_on_failed_join=True,
    )
    with pytest.raises(_PhaseAReject) as caught:
        _run_fake(process, clock)
    assert str(caught.value) == _MESSAGES["cleanup"]
    assert process.joins == [17.0]
    assert process.terminated
    assert process.closed


@pytest.mark.parametrize("error", _JOIN_FAILURE_TYPES)
def test_termination_join_failure_with_live_child_is_cleanup(error):
    clock = _FakeClock()
    process = _FakeProcess(
        clock,
        exits_during_join=False,
        dies_on_terminate=False,
        exitcode=0,
        fail_joins=(1,),
        join_exception=error,
    )
    with pytest.raises(_PhaseAReject) as caught:
        _run_fake(process, clock)
    assert str(caught.value) == _MESSAGES["cleanup"]
    assert process.joins == [17.0, 3.0]
    assert process.terminated
    assert not process.closed


def test_termination_join_failure_with_confirmed_exit_closes_and_fails_closed():
    clock = _FakeClock()
    process = _FakeProcess(
        clock,
        exits_during_join=False,
        dies_on_terminate=True,
        exitcode=0,
        fail_joins=(1,),
        exit_on_failed_join=True,
    )
    with pytest.raises(_PhaseAReject) as caught:
        _run_fake(process, clock)
    assert str(caught.value) == _MESSAGES["cleanup"]
    assert process.joins == [17.0, 3.0]
    assert process.closed


@pytest.mark.parametrize("error", _JOIN_FAILURE_TYPES)
def test_partial_start_join_failure_is_cleanup(error):
    clock = _FakeClock()
    process = _FakeProcess(
        clock,
        exits_during_join=False,
        dies_on_terminate=True,
        exitcode=0,
        start_error=True,
        alive_after_start=True,
        fail_joins=(0,),
        join_exception=error,
    )
    with pytest.raises(_PhaseAReject) as caught:
        _run_fake(process, clock)
    assert str(caught.value) == _MESSAGES["cleanup"]
    assert process.terminated
    assert process.joins == [3.0]
    assert not process.closed


def test_partial_start_join_failure_with_live_child_is_not_closed():
    clock = _FakeClock()
    process = _FakeProcess(
        clock,
        exits_during_join=False,
        dies_on_terminate=False,
        exitcode=0,
        start_error=True,
        alive_after_start=True,
        fail_joins=(0,),
    )
    with pytest.raises(_PhaseAReject) as caught:
        _run_fake(process, clock)
    assert str(caught.value) == _MESSAGES["cleanup"]
    assert process.joins == [3.0]
    assert not process.closed


@pytest.mark.parametrize("error", _JOIN_FAILURE_TYPES)
def test_child_start_failure_contains_each_ordinary_error(error):
    clock = _FakeClock()
    process = _FakeProcess(
        clock,
        exits_during_join=False,
        dies_on_terminate=True,
        exitcode=0,
        start_error=True,
        start_exception=error,
    )
    with pytest.raises(_PhaseAReject) as caught:
        _run_fake(process, clock)
    assert str(caught.value) == _MESSAGES["cleanup"]
    assert process.joins == []
    assert not process.terminated
    assert not process.closed


def test_process_construction_failure_is_process_state_without_start():
    clock = _FakeClock()
    process = _FakeProcess(
        clock, exits_during_join=False, dies_on_terminate=True, exitcode=0
    )
    with pytest.raises(_PhaseAReject) as caught:
        _run_fake(process, clock, construct_error=True)
    assert str(caught.value) == _MESSAGES["process_state"]
    assert process.joins == []
    assert not process.alive


@pytest.mark.parametrize("error", _JOIN_FAILURE_TYPES)
def test_liveness_error_types_are_cleanup_uncertain(error):
    clock = _FakeClock()
    process = _FakeProcess(
        clock,
        exits_during_join=False,
        dies_on_terminate=True,
        exitcode=0,
        alive_error=True,
        error_type=error,
    )
    with pytest.raises(_PhaseAReject) as caught:
        _run_fake(process, clock)
    assert str(caught.value) == _MESSAGES["cleanup"]
    assert process.terminated
    assert not process.closed


def test_primary_join_failure_with_uncertain_liveness_attempts_termination():
    clock = _FakeClock()
    process = _FakeProcess(
        clock,
        exits_during_join=False,
        dies_on_terminate=False,
        exitcode=0,
        fail_joins=(0,),
        alive_error=True,
    )
    with pytest.raises(_PhaseAReject) as caught:
        _run_fake(process, clock)
    assert str(caught.value) == _MESSAGES["cleanup"]
    assert process.joins == [17.0]
    assert process.terminated
    assert not process.closed


def test_terminate_failure_on_main_path_is_cleanup_and_keeps_child_open():
    clock = _FakeClock()
    process = _FakeProcess(
        clock,
        exits_during_join=False,
        dies_on_terminate=False,
        exitcode=0,
        terminate_error=True,
    )
    with pytest.raises(_PhaseAReject) as caught:
        _run_fake(process, clock)
    assert str(caught.value) == _MESSAGES["cleanup"]
    assert process.terminated
    assert process.joins == [17.0]
    assert not process.closed


def test_terminate_failure_during_join_containment_is_contained():
    clock = _FakeClock()
    process = _FakeProcess(
        clock,
        exits_during_join=False,
        dies_on_terminate=False,
        exitcode=0,
        fail_joins=(0,),
        terminate_error=True,
    )
    with pytest.raises(_PhaseAReject) as caught:
        _run_fake(process, clock)
    assert str(caught.value) == _MESSAGES["cleanup"]
    assert "fake terminate failure" not in str(caught.value)
    assert caught.value.__cause__ is None
    assert not process.closed


def test_no_success_is_reported_when_exit_is_confirmed_but_join_failed():
    clock = _FakeClock()
    process = _FakeProcess(
        clock,
        exits_during_join=False,
        dies_on_terminate=True,
        exitcode=0,
        fail_joins=(0,),
        exit_on_failed_join=True,
    )
    with pytest.raises(_PhaseAReject) as caught:
        _run_fake(process, clock)
    assert str(caught.value) == _MESSAGES["cleanup"]
    assert process.closed


def test_partial_start_never_closes_unregistered_child_state():
    clock = _FakeClock()
    process = _FakeProcess(
        clock,
        exits_during_join=False,
        dies_on_terminate=True,
        exitcode=0,
        start_error=True,
        alive_error=True,
    )
    with pytest.raises(_PhaseAReject) as caught:
        _run_fake(process, clock)
    assert str(caught.value) == _MESSAGES["cleanup"]
    assert process.terminated
    assert not process.closed


@pytest.mark.parametrize("error", _JOIN_FAILURE_TYPES)
def test_exitcode_read_failure_with_confirmed_exit_is_cleanup(error):
    clock = _FakeClock()
    process = _FakeProcess(
        clock,
        exits_during_join=True,
        dies_on_terminate=False,
        exitcode=0,
        exitcode_error=True,
        error_type=error,
    )
    with pytest.raises(_PhaseAReject) as caught:
        _run_fake(process, clock)
    assert str(caught.value) == _MESSAGES["cleanup"]
    assert process.closed


def test_close_failure_after_clean_exit_is_cleanup_not_success():
    clock = _FakeClock()
    process = _FakeProcess(
        clock,
        exits_during_join=True,
        dies_on_terminate=False,
        exitcode=0,
        close_error=True,
    )
    with pytest.raises(_PhaseAReject) as caught:
        _run_fake(process, clock)
    assert str(caught.value) == _MESSAGES["cleanup"]
    assert not process.closed


def test_join_failure_is_privacy_safe_and_chainless():
    clock = _FakeClock()
    process = _FakeProcess(
        clock,
        exits_during_join=False,
        dies_on_terminate=True,
        exitcode=0,
        fail_joins=(0,),
    )
    with pytest.raises(_PhaseAReject) as caught:
        _run_fake(process, clock)
    assert str(caught.value) == _MESSAGES["cleanup"]
    assert "fake join failure" not in str(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__suppress_context__ is True


_INTERRUPT_TYPES = (KeyboardInterrupt, SystemExit)


@pytest.mark.parametrize("interrupt", _INTERRUPT_TYPES)
def test_interrupt_during_primary_join_terminates_live_child_and_reraises(interrupt):
    clock = _FakeClock()
    process = _FakeProcess(
        clock,
        exits_during_join=False,
        dies_on_terminate=False,
        exitcode=0,
        fail_joins=(0,),
        join_exception=interrupt,
    )
    with pytest.raises(interrupt) as caught:
        _run_fake(process, clock)
    assert str(caught.value) == "fake join failure"
    assert process.joins == [17.0, 3.0]
    assert process.terminate_calls == 1
    assert process.close_calls == 0
    assert clock.now <= _PROCESS_TIMEOUT_SECONDS


@pytest.mark.parametrize("interrupt", _INTERRUPT_TYPES)
def test_interrupt_during_primary_join_closes_only_after_confirmed_exit(interrupt):
    clock = _FakeClock()
    process = _FakeProcess(
        clock,
        exits_during_join=False,
        dies_on_terminate=True,
        exitcode=0,
        fail_joins=(0,),
        exit_on_failed_join=True,
        join_exception=interrupt,
    )
    with pytest.raises(interrupt):
        _run_fake(process, clock)
    assert process.terminate_calls == 0
    assert process.close_calls == 1
    assert process.closed


@pytest.mark.parametrize("interrupt", _INTERRUPT_TYPES)
def test_interrupt_during_termination_join_does_not_terminate_twice(interrupt):
    clock = _FakeClock()
    process = _FakeProcess(
        clock,
        exits_during_join=False,
        dies_on_terminate=False,
        exitcode=0,
        fail_joins=(1,),
        join_exception=interrupt,
    )
    with pytest.raises(interrupt):
        _run_fake(process, clock)
    assert process.terminate_calls == 1
    assert process.close_calls == 0
    assert not process.closed
    assert clock.now <= _PROCESS_TIMEOUT_SECONDS


@pytest.mark.parametrize("interrupt", _INTERRUPT_TYPES)
def test_interrupt_during_termination_join_closes_after_confirmed_exit(interrupt):
    clock = _FakeClock()
    process = _FakeProcess(
        clock,
        exits_during_join=False,
        dies_on_terminate=True,
        exitcode=0,
        fail_joins=(1,),
        exit_on_failed_join=True,
        join_exception=interrupt,
    )
    with pytest.raises(interrupt):
        _run_fake(process, clock)
    assert process.terminate_calls == 1
    assert process.close_calls == 1
    assert process.closed


@pytest.mark.parametrize("interrupt", _INTERRUPT_TYPES)
def test_interrupt_during_partial_start_terminates_and_closes_after_exit(interrupt):
    clock = _FakeClock()
    process = _FakeProcess(
        clock,
        exits_during_join=True,
        dies_on_terminate=False,
        exitcode=0,
        start_error=True,
        alive_after_start=True,
        start_exception=interrupt,
    )
    with pytest.raises(interrupt):
        _run_fake(process, clock)
    assert process.joins == [3.0]
    assert process.terminate_calls == 1
    assert process.close_calls == 1
    assert process.closed


@pytest.mark.parametrize("interrupt", _INTERRUPT_TYPES)
def test_interrupt_during_partial_start_with_uncertain_liveness_never_closes(
    interrupt,
):
    clock = _FakeClock()
    process = _FakeProcess(
        clock,
        exits_during_join=True,
        dies_on_terminate=True,
        exitcode=0,
        start_error=True,
        start_exception=interrupt,
        alive_error=True,
    )
    with pytest.raises(interrupt):
        _run_fake(process, clock)
    assert process.terminate_calls == 1
    assert process.close_calls == 0
    assert not process.closed


def test_cleanup_failure_during_interrupt_preserves_original_interrupt():
    clock = _FakeClock()
    process = _FakeProcess(
        clock,
        exits_during_join=False,
        dies_on_terminate=False,
        exitcode=0,
        fail_joins=(0,),
        join_exception=KeyboardInterrupt,
        terminate_error=True,
    )
    with pytest.raises(KeyboardInterrupt) as caught:
        _run_fake(process, clock)
    assert str(caught.value) == "fake join failure"
    assert process.terminate_calls == 1
    assert process.close_calls == 0


def test_nested_interrupt_during_cleanup_join_keeps_original_interrupt():
    clock = _FakeClock()
    process = _FakeProcess(
        clock,
        exits_during_join=False,
        dies_on_terminate=False,
        exitcode=0,
        fail_joins=(0, 1),
        join_exception=KeyboardInterrupt,
    )
    with pytest.raises(KeyboardInterrupt) as caught:
        _run_fake(process, clock)
    assert str(caught.value) == "fake join failure"
    assert process.joins == [17.0, 3.0]
    assert process.terminate_calls == 1
    assert process.close_calls == 0


def test_interrupt_is_not_converted_into_ordinary_reject():
    clock = _FakeClock()
    process = _FakeProcess(
        clock,
        exits_during_join=False,
        dies_on_terminate=True,
        exitcode=0,
        fail_joins=(0,),
        join_exception=SystemExit,
        exit_on_failed_join=True,
    )
    with pytest.raises(SystemExit) as caught:
        _run_fake(process, clock)
    assert not isinstance(caught.value, _PhaseAReject)
    assert process.close_calls == 1


def test_process_creation_and_start_are_confined_to_run_bounded():
    owners = set()
    for node in _module_tree().body:
        if isinstance(node, ast.FunctionDef):
            for sub in ast.walk(node):
                if isinstance(sub, ast.Attribute) and sub.attr in {"Process", "start"}:
                    owners.add(node.name)
    assert owners == {"_run_bounded"}


def test_module_import_binds_no_native_library():
    module = sys.modules[__name__]
    assert not any(isinstance(value, ct.CDLL) for value in vars(module).values())

    for node in _module_tree().body:
        is_docstring = (
            isinstance(node, ast.Expr)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
        )
        if isinstance(node, ast.Expr) and not is_docstring:
            pytest.fail("top-level expression statement")
        if isinstance(node, ast.Assign):
            for call in (n for n in ast.walk(node.value) if isinstance(n, ast.Call)):
                assert _is_allowed_top_level_call(call)
        if isinstance(node, ast.If):
            pytest.fail("top-level conditional execution")
