"""Verify Windows storage ACLs without changing them."""

import ctypes as ct
from collections.abc import Iterator
from contextlib import contextmanager
from ctypes import wintypes as wt
from pathlib import Path

from .errors import StoreIOError

_SYSTEM = "S-1-5-18"
_READ_CONTROL = 0x00020000
_FILE_ALL_ACCESS = 0x001F01FF
_OWNER_DACL = 0x00000005
_PROTECTED = 0x1000
_INHERITABLE = 0x03
_INHERIT_ONLY = 0x08


def _bind(dll, name: str, result, *parameters):
    function = getattr(dll, name)
    function.restype = result
    function.argtypes = parameters
    return function


class _ACL(ct.Structure):
    _fields_ = [
        ("revision", wt.BYTE),
        ("reserved", wt.BYTE),
        ("size", wt.WORD),
        ("count", wt.WORD),
        ("reserved2", wt.WORD),
    ]


class _ACE(ct.Structure):
    _fields_ = [
        ("kind", wt.BYTE),
        ("flags", wt.BYTE),
        ("size", wt.WORD),
        ("mask", wt.DWORD),
    ]


class WindowsStorage:
    """Check only local fixed drives and a restricted user/SYSTEM ACL."""

    def __init__(self) -> None:
        kernel = ct.WinDLL("kernel32", use_last_error=True)
        security = ct.WinDLL("advapi32", use_last_error=True)
        pointer = ct.c_void_p
        dword_ptr = ct.POINTER(wt.DWORD)
        self._drive_type = _bind(kernel, "GetDriveTypeW", wt.UINT, wt.LPCWSTR)
        self._open_file = _bind(
            kernel,
            "CreateFileW",
            wt.HANDLE,
            wt.LPCWSTR,
            wt.DWORD,
            wt.DWORD,
            pointer,
            wt.DWORD,
            wt.DWORD,
            wt.HANDLE,
        )
        self._process = _bind(kernel, "GetCurrentProcess", wt.HANDLE)
        self._thread = _bind(kernel, "GetCurrentThread", wt.HANDLE)
        self._close = _bind(kernel, "CloseHandle", wt.BOOL, wt.HANDLE)
        self._free = _bind(kernel, "LocalFree", wt.HLOCAL, wt.HLOCAL)
        self._open_token = _bind(
            security,
            "OpenProcessToken",
            wt.BOOL,
            wt.HANDLE,
            wt.DWORD,
            ct.POINTER(wt.HANDLE),
        )
        self._open_thread_token = _bind(
            security,
            "OpenThreadToken",
            wt.BOOL,
            wt.HANDLE,
            wt.DWORD,
            wt.BOOL,
            ct.POINTER(wt.HANDLE),
        )
        self._token_info = _bind(
            security,
            "GetTokenInformation",
            wt.BOOL,
            wt.HANDLE,
            ct.c_int,
            pointer,
            wt.DWORD,
            dword_ptr,
        )
        self._security = _bind(
            security,
            "GetFileSecurityW",
            wt.BOOL,
            wt.LPCWSTR,
            wt.DWORD,
            pointer,
            wt.DWORD,
            dword_ptr,
        )
        self._control = _bind(
            security,
            "GetSecurityDescriptorControl",
            wt.BOOL,
            pointer,
            ct.POINTER(wt.WORD),
            dword_ptr,
        )
        self._owner = _bind(
            security,
            "GetSecurityDescriptorOwner",
            wt.BOOL,
            pointer,
            ct.POINTER(pointer),
            ct.POINTER(wt.BOOL),
        )
        self._dacl = _bind(
            security,
            "GetSecurityDescriptorDacl",
            wt.BOOL,
            pointer,
            ct.POINTER(wt.BOOL),
            ct.POINTER(pointer),
            ct.POINTER(wt.BOOL),
        )
        self._ace = _bind(
            security, "GetAce", wt.BOOL, pointer, wt.DWORD, ct.POINTER(pointer)
        )
        self._sid_text = _bind(
            security, "ConvertSidToStringSidW", wt.BOOL, pointer, ct.POINTER(wt.LPWSTR)
        )
        self._user = self._process_sid(1)  # TokenUser

    def _sid(self, sid: int) -> str:
        output = wt.LPWSTR()
        if not self._sid_text(sid, ct.byref(output)):
            raise StoreIOError()
        try:
            return output.value
        finally:
            self._free(ct.cast(output, ct.c_void_p))

    def _process_sid(self, information_class: int) -> str:
        token = wt.HANDLE()
        if not self._open_token(self._process(), 8, ct.byref(token)):  # TOKEN_QUERY
            raise StoreIOError()
        try:
            size = wt.DWORD()
            self._token_info(token, information_class, None, 0, ct.byref(size))
            if not size.value:
                raise StoreIOError()
            data = ct.create_string_buffer(size.value)
            if not self._token_info(
                token, information_class, data, size, ct.byref(size)
            ):
                raise StoreIOError()
            return self._sid(ct.cast(data, ct.POINTER(ct.c_void_p)).contents.value)
        finally:
            self._close(token)

    def check_principal(self, *, writing: bool) -> None:
        token = wt.HANDLE()
        if self._open_thread_token(self._thread(), 8, True, ct.byref(token)):
            self._close(token)
            raise StoreIOError()
        if ct.get_last_error() != 1008:  # ERROR_NO_TOKEN
            raise StoreIOError()
        if writing and self._process_sid(4) != self._user:  # TokenOwner
            raise StoreIOError()

    def check_drive(self, path: Path) -> None:
        if path.anchor.startswith("\\\\") or self._drive_type(path.anchor) != 3:
            raise StoreIOError()

    @contextmanager
    def pin(self, path: Path) -> Iterator[None]:
        # Do not share DELETE: pin the entry while SQLite opens it by name.
        handle = self._open_file(str(path), 1, 3, None, 3, 0x02200000, None)
        if handle == ct.c_void_p(-1).value:
            raise StoreIOError()
        try:
            yield
        finally:
            self._close(handle)

    def check(self, path: Path, *, directory: bool) -> None:
        size = wt.DWORD()
        self._security(str(path), _OWNER_DACL, None, 0, ct.byref(size))
        if not size.value:
            if ct.get_last_error() in (2, 3):
                raise FileNotFoundError()
            raise StoreIOError()
        descriptor = ct.create_string_buffer(size.value)
        control, revision = wt.WORD(), wt.DWORD()
        owner, acl = ct.c_void_p(), ct.c_void_p()
        present, defaulted = wt.BOOL(), wt.BOOL()
        if not self._security(str(path), _OWNER_DACL, descriptor, size, ct.byref(size)):
            if ct.get_last_error() in (2, 3):
                raise FileNotFoundError()
            raise StoreIOError()
        if (
            not self._control(descriptor, ct.byref(control), ct.byref(revision))
            or not self._owner(descriptor, ct.byref(owner), ct.byref(defaulted))
            or not owner.value
            or self._sid(owner.value) != self._user
            or not self._dacl(
                descriptor, ct.byref(present), ct.byref(acl), ct.byref(defaulted)
            )
            or not present.value
            or not acl.value
            or (directory and not control.value & _PROTECTED)
        ):
            raise StoreIOError()
        effective = inheritable = 0
        for index in range(ct.cast(acl, ct.POINTER(_ACL)).contents.count):
            pointer = ct.c_void_p()
            if not self._ace(acl, index, ct.byref(pointer)) or not pointer.value:
                raise StoreIOError()
            ace = ct.cast(pointer, ct.POINTER(_ACE)).contents
            if ace.kind != 0 or ace.size <= ct.sizeof(_ACE):
                raise StoreIOError()
            sid = self._sid(pointer.value + ct.sizeof(_ACE))
            if sid not in (self._user, _SYSTEM):
                raise StoreIOError()
            if sid == self._user:
                if not ace.flags & _INHERIT_ONLY:
                    effective |= ace.mask
                if ace.flags & (_INHERITABLE | 0x04) == _INHERITABLE:
                    inheritable |= ace.mask
        required = _FILE_ALL_ACCESS if directory else _READ_CONTROL
        if effective & required != required or (
            directory and inheritable & _FILE_ALL_ACCESS != _FILE_ALL_ACCESS
        ):
            raise StoreIOError()
