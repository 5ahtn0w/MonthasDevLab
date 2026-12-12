"""Disposable custody observations for the L3-E qualification. Test-only."""

import ctypes as ct
from ctypes import wintypes as wt
from dataclasses import dataclass

from monthasdevmind.knowledge._strict_windows import (
    _bind,
    _IoStatus,
    _ObjectAttributes,
    _UnicodeString,
)
from monthasdevmind.knowledge.store._windows_storage import _ACE, _ACL
from monthasdevmind.tests.support_manifest_persistence import _require

_SYSTEM_SID = "S-1-5-18"
_OBSERVE = 0x120080  # SYNCHRONIZE | READ_CONTROL | FILE_READ_ATTRIBUTES
_READ_WRITE = 0x12019F  # FILE_GENERIC_READ | FILE_GENERIC_WRITE
_OPEN_EXISTING = 1
_OPEN_OPTIONS = 0x00200020 | 0x40  # open reparse point, synchronous, non-directory
_SHARE_READ_WRITE = 3  # never FILE_SHARE_DELETE
DATABASE = "custody.sqlite"
JOURNAL = DATABASE + "-journal"
WAL = DATABASE + "-wal"
SHM = DATABASE + "-shm"


@dataclass(frozen=True, slots=True)
class Profile:
    """Labels only: no raw SIDs leave this module."""

    identity: tuple[int, bytes]
    size: int
    links: int
    owner: str
    protected: bool
    grants: tuple[tuple[str, int, int], ...]

    def contract_holds(self) -> bool:
        return (
            self.owner == "user"
            and self.protected
            and self.links == 1
            and all(label in ("user", "system") for label, _, _ in self.grants)
        )


def _label(native, sid: str) -> str:
    if sid == native.acl._user:
        return "user"
    if sid == _SYSTEM_SID:
        return "system"
    return "other"


def open_observer(native, parent, name: str, access: int = _OBSERVE):
    """Open a child by handle-relative name; never shares DELETE."""
    buffer = ct.create_unicode_buffer(name)
    length = len(name) * ct.sizeof(wt.WCHAR)
    string = _UnicodeString(length, length, ct.addressof(buffer))
    attributes = _ObjectAttributes(
        ct.sizeof(_ObjectAttributes), parent, ct.pointer(string), 0x1000, None, None
    )
    result = wt.HANDLE()
    status = (
        native.create(
            ct.byref(result),
            access,
            ct.byref(attributes),
            ct.byref(_IoStatus()),
            None,
            0x80,
            _SHARE_READ_WRITE,
            _OPEN_EXISTING,
            _OPEN_OPTIONS,
            None,
            0,
        )
        & 0xFFFFFFFF
    )
    if status == 0xC0000034:
        raise FileNotFoundError
    _require(status == 0 and result.value)
    return result.value


def profile(native, fd) -> Profile:
    volume, identity, is_dir, size, links, *_ = native.source.metadata(fd)
    _require(not is_dir and volume and any(identity))
    owner, dacl, descriptor = (ct.c_void_p() for _ in range(3))
    _require(
        native.security(
            fd, 1, 5, ct.byref(owner), None, ct.byref(dacl), None, ct.byref(descriptor)
        )
        == 0
    )
    try:
        control, revision = wt.WORD(), wt.DWORD()
        _require(
            owner.value
            and dacl.value
            and native.acl._control(descriptor, ct.byref(control), ct.byref(revision))
        )
        grants = []
        for index in range(ct.cast(dacl, ct.POINTER(_ACL)).contents.count):
            pointer = ct.c_void_p()
            _require(native.acl._ace(dacl, index, ct.byref(pointer)) and pointer.value)
            ace = ct.cast(pointer, ct.POINTER(_ACE)).contents
            label = _label(native, native.acl._sid(pointer.value + ct.sizeof(_ACE)))
            grants.append((label, ace.kind, ace.mask))
        return Profile(
            identity=(volume, identity),
            size=size,
            links=links,
            owner=_label(native, native.acl._sid(owner.value)),
            protected=bool(control.value & 0x1000),
            grants=tuple(sorted(grants)),
        )
    finally:
        native.acl._free(descriptor)


def observe(native, parent, name: str) -> Profile:
    fd = open_observer(native, parent, name)
    try:
        return profile(native, fd)
    finally:
        native.source.close(fd)


_TOKEN_ADJUST_DEFAULT = 0x0080
_TOKEN_QUERY = 0x0008
_TOKEN_OWNER_CLASS = 4


def set_process_default_owner(sid_text: str) -> None:
    """Change only this disposable child's primary token default owner."""
    advapi = ct.WinDLL("advapi32", use_last_error=True)
    kernel = ct.WinDLL("kernel32", use_last_error=True)
    handle = wt.HANDLE
    current = _bind(kernel, "GetCurrentProcess", handle)
    open_token = _bind(
        advapi, "OpenProcessToken", wt.BOOL, handle, wt.DWORD, ct.POINTER(handle)
    )
    to_sid = _bind(
        advapi, "ConvertStringSidToSidW", wt.BOOL, wt.LPCWSTR, ct.POINTER(ct.c_void_p)
    )
    set_info = _bind(
        advapi, "SetTokenInformation", wt.BOOL, handle, ct.c_int, ct.c_void_p, wt.DWORD
    )
    close = _bind(kernel, "CloseHandle", wt.BOOL, handle)
    local_free = _bind(kernel, "LocalFree", ct.c_void_p, ct.c_void_p)
    token, sid = handle(), ct.c_void_p()
    _require(
        open_token(current(), _TOKEN_ADJUST_DEFAULT | _TOKEN_QUERY, ct.byref(token))
    )
    try:
        _require(to_sid(sid_text, ct.byref(sid)))
        owner = ct.c_void_p(sid.value)  # TOKEN_OWNER is a single PSID.
        _require(set_info(token, _TOKEN_OWNER_CLASS, ct.byref(owner), ct.sizeof(owner)))
    finally:
        if sid.value:
            local_free(sid)
        close(token)
