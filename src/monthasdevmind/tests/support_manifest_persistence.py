"""Disposable NTFS experiment. This module is not a lifecycle storage provider."""

import ctypes as ct
import sys
from contextlib import ExitStack, contextmanager
from ctypes import wintypes as wt
from dataclasses import dataclass
from functools import wraps
from hashlib import sha256
from pathlib import Path
from uuid import UUID

import pytest

from monthasdevmind.knowledge._strict_windows import (
    _bind,
    _IoStatus,
    _ObjectAttributes,
    _UnicodeString,
    _Windows,
)
from monthasdevmind.knowledge.indexing._errors import IndexingError, _failure
from monthasdevmind.knowledge.indexing._manifest_codec import (
    _decode_manifest,
    _encode_manifest,
)
from monthasdevmind.knowledge.indexing._manifest_wire import _MAX_BYTES
from monthasdevmind.knowledge.store._windows_storage import _ACE, _ACL, WindowsStorage
from monthasdevmind.knowledge.store.errors import StoreIOError

_STATES = (
    "TEMP_CREATED",
    "TEMP_WRITTEN",
    "FILE_SYNCED",
    "REPLACEMENT_ATTEMPTED",
    "REPLACEMENT_OBSERVED",
    "METADATA_SYNC_ATTEMPTED",
    "METADATA_SYNC_OBSERVED",
)
_DIRECTORY = "manifest-fixture"
_DEST = "manifest.json"
_TEMP = "candidate.tmp"
_CONTENDER = "contender.tmp"
_SYSTEM = "S-1-5-18"
_ACCESS_ALL = 0x001F01FF


def _safe(operation):
    @wraps(operation)
    def call(*args, **kwargs):
        try:
            try:
                return operation(*args, **kwargs)
            except (OSError, StoreIOError, ValueError, TypeError, AttributeError):
                raise _failure("store_unavailable") from None
        except IndexingError as error:
            error.__traceback__ = error.__cause__ = error.__context__ = None
            del args, kwargs
            raise

    return call


def _require(condition):
    if not condition:
        raise OSError


class _Rename(ct.Structure):
    _fields_ = [
        ("replace", wt.BOOLEAN),
        ("parent", wt.HANDLE),
        ("length", wt.ULONG),
        ("name", wt.WCHAR * (len(_DEST) + 1)),
    ]


class _Native:
    def __init__(self):
        if sys.platform != "win32":
            raise _failure("store_unavailable")
        self.source = _Windows()
        self.acl = WindowsStorage()
        # Reject impersonation. Unlike F008's inherited create, the fixture
        # supplies the token user as owner at creation and verifies it by handle.
        self.acl.check_principal(writing=False)
        kernel = ct.WinDLL("kernel32", use_last_error=True)
        security = ct.WinDLL("advapi32", use_last_error=True)
        nt = ct.WinDLL("ntdll")
        ptr = ct.c_void_p
        handle, ulong = wt.HANDLE, wt.ULONG
        self.create = _bind(
            nt,
            "NtCreateFile",
            ct.c_int32,
            ct.POINTER(handle),
            ulong,
            ct.POINTER(_ObjectAttributes),
            ct.POINTER(_IoStatus),
            ptr,
            ulong,
            ulong,
            ulong,
            ulong,
            ptr,
            ulong,
        )
        self.rename = _bind(
            nt,
            "NtSetInformationFile",
            ct.c_int32,
            handle,
            ct.POINTER(_IoStatus),
            ptr,
            ulong,
            ct.c_int,
        )
        self.flush = _bind(kernel, "FlushFileBuffers", wt.BOOL, handle)
        self.descriptor = _bind(
            security,
            "ConvertStringSecurityDescriptorToSecurityDescriptorW",
            wt.BOOL,
            wt.LPCWSTR,
            wt.DWORD,
            ct.POINTER(ptr),
            ptr,
        )
        self.security = _bind(
            security,
            "GetSecurityInfo",
            wt.DWORD,
            handle,
            ct.c_int,
            wt.DWORD,
            ct.POINTER(ptr),
            ptr,
            ct.POINTER(ptr),
            ptr,
            ct.POINTER(ptr),
        )
        self.seek = _bind(
            kernel, "SetFilePointerEx", wt.BOOL, handle, ct.c_longlong, ptr, wt.DWORD
        )
        self.write = _bind(
            kernel,
            "WriteFile",
            wt.BOOL,
            handle,
            ptr,
            wt.DWORD,
            ct.POINTER(wt.DWORD),
            ptr,
        )

    def _create(self, parent, name, *, directory):
        sid = self.acl._user
        inherit = "OICI" if directory else ""
        sddl = f"O:{sid}D:P(A;{inherit};FA;;;{sid})(A;{inherit};FA;;;SY)"
        descriptor = ct.c_void_p()
        _require(self.descriptor(sddl, 1, ct.byref(descriptor), None))
        try:
            return self._relative(
                parent, name, directory=directory, descriptor=descriptor
            )
        finally:
            self.acl._free(descriptor)

    def _relative(self, parent, name, *, directory=False, descriptor=None):
        _require(name in (_DEST, _TEMP, _CONTENDER, _DIRECTORY))
        encoded = name.encode("utf-16-le")
        buffer = ct.create_string_buffer(encoded)
        string = _UnicodeString(len(encoded), len(encoded), ct.addressof(buffer))
        attributes = _ObjectAttributes(
            ct.sizeof(_ObjectAttributes),
            parent,
            ct.pointer(string),
            0x1000,
            descriptor,
            None,  # OBJ_DONT_REPARSE, non-inheritable.
        )
        result = wt.HANDLE()
        creating = descriptor is not None
        # FILE_CREATE is exclusive; FILE_OPEN requests READ_CONTROL to verify the DACL.
        status = (
            self.create(
                ct.byref(result),
                _ACCESS_ALL if creating else 0x120081,
                ct.byref(attributes),
                ct.byref(_IoStatus()),
                None,
                0x80,
                # The read-only observer must share the pinned writer's DELETE
                # access; the writer still denies DELETE sharing to new opens.
                (3 if creating else 7) if directory else 1,
                2 if creating else 1,
                0x00200020 | (1 if directory else 0x00400040),
                None,
                0,
            )
            & 0xFFFFFFFF
        )
        if not creating and status == 0xC0000034:
            raise FileNotFoundError
        _require(status == 0 and result.value)
        return result.value

    def _check(self, fd, *, directory=False):
        volume, identity, is_dir, size, links, *_ = self.source.metadata(fd)
        _require(is_dir == directory and (directory or links == 1))
        owner, acl, descriptor = (ct.c_void_p() for _ in range(3))
        _require(
            self.security(
                fd,
                1,
                5,
                ct.byref(owner),
                None,
                ct.byref(acl),
                None,
                ct.byref(descriptor),
            )
            == 0
        )
        try:
            control, revision = wt.WORD(), wt.DWORD()
            _require(
                owner.value
                and acl.value
                and self.acl._sid(owner.value) == self.acl._user
                and self.acl._control(descriptor, ct.byref(control), ct.byref(revision))
                and control.value & 0x1000
            )
            count = ct.cast(acl, ct.POINTER(_ACL)).contents.count
            seen = set()
            for index in range(count):
                pointer = ct.c_void_p()
                _require(self.acl._ace(acl, index, ct.byref(pointer)))
                ace = ct.cast(pointer, ct.POINTER(_ACE)).contents
                _require(
                    ace.kind == 0
                    and ace.size > ct.sizeof(_ACE)
                    and ace.mask == _ACCESS_ALL
                    and ace.flags == (3 if directory else 0)
                )
                seen.add(self.acl._sid(pointer.value + ct.sizeof(_ACE)))
            _require(seen == {self.acl._user, _SYSTEM})
        finally:
            self.acl._free(descriptor)
        return (volume, identity), size

    @contextmanager
    def _open_destination(self, parent):
        fd = self._relative(parent, _DEST)
        try:
            yield fd
        finally:
            self.source.close(fd)

    def _read(self, fd, expected):
        identity, size = self._check(fd)
        _require(identity == expected)
        if size > _MAX_BYTES:
            raise _failure("resource_limit")
        _require(self.seek(fd, 0, None, 0))
        result = bytearray()
        # Check for short reads and growth without a byte beyond the approved cap.
        while len(result) < size:
            count = wt.DWORD()
            buffer = ct.create_string_buffer(min(65536, size - len(result)))
            _require(self.source._read(fd, buffer, len(buffer), ct.byref(count), None))
            _require(0 < count.value <= len(buffer))
            result.extend(buffer.raw[: count.value])
        _require(self._check(fd) == (expected, size))
        return bytes(result)

    def _write(self, fd, raw):
        # WriteFile is unbuffered at the Python layer, not at the OS/cache layer.
        for offset in range(0, len(raw), 65536):
            part = raw[offset : offset + 65536]
            count = wt.DWORD()
            _require(self.write(fd, part, len(part), ct.byref(count), None))
            _require(count.value == len(part))

    def _install(self, fd, directory, *, replace):
        info = _Rename(replace, directory, len(_DEST.encode("utf-16-le")), _DEST)
        _require(
            self.rename(fd, ct.byref(_IoStatus()), ct.byref(info), ct.sizeof(info), 10)
            == 0
        )


@dataclass(frozen=True, slots=True, repr=False)
class _Result:
    states: tuple[str, ...]
    outcome: str
    error: IndexingError | None = None


@dataclass(frozen=True, slots=True, repr=False, eq=False)
class _Capability:
    directory: tuple[int, bytes]
    expected: tuple[int, bytes] | None
    operation: str

    def __reduce_ex__(self, protocol):
        raise TypeError("Test capability is not serializable.")


class _Fixture:
    def __init__(self, native, fd, path):
        self._native, self._fd, self.path = native, fd, path
        self._identity = native._check(fd, directory=True)[0]
        self._expected = None
        self._digest = None
        self._issued = None
        self._blocked = False

    @_safe
    def capability(self, operation):
        _require(
            not self._blocked
            and self._issued is None
            and operation in ("write", "read")
            and (operation != "read" or self._expected is not None)
        )
        self._issued = _Capability(self._identity, self._expected, operation)
        return self._issued

    def _consume(self, capability, operation):
        _require(
            not self._blocked
            and self._issued is not None
            and capability is self._issued
        )
        self._issued = None
        _require(
            capability.operation == operation
            and capability.expected == self._expected
            and capability.directory == self._identity
        )
        self._verify_directory()

    def _verify_directory(self):
        _require(self._native._check(self._fd, directory=True)[0] == self._identity)

    def _checkpoint(self, stage):
        pass

    def _verify_destination(self, expected):
        try:
            with self._native._open_destination(self._fd) as fd:
                _require(expected is not None)
                raw = self._native._read(fd, expected)
                _decode_manifest(raw)
                _require(sha256(raw).digest() == self._digest)
        except FileNotFoundError:
            _require(expected is None)

    def _observed(self, expected):
        self._verify_directory()
        with self._native._open_destination(self._fd) as fd:
            raw = self._native._read(fd, expected)
        return _decode_manifest(raw), raw

    @_safe
    def read(self, capability):
        self._consume(capability, "read")
        manifest, raw = self._observed(capability.expected)
        if sha256(raw).digest() != self._digest:
            raise _failure("corruption")
        return manifest, raw

    @_safe
    def install(self, capability, manifest, *, fault=None):
        self._consume(capability, "write")
        raw = _encode_manifest(manifest)
        states = []

        def inject(stage):
            if fault == stage:
                raise OSError("Synthetic native failure.")

        try:
            self._verify_destination(capability.expected)
            self._checkpoint("before_create")
            inject("create")
            with ExitStack() as stack:
                temporary = self._native._create(self._fd, _TEMP, directory=False)
                stack.callback(self._native.source.close, temporary)
                identity, size = self._native._check(temporary)
                _require(identity[0] == self._identity[0] and size == 0)
                states.append(_STATES[0])
                self._checkpoint(_STATES[0])
                if fault == "partial":
                    self._native._write(temporary, raw[: len(raw) // 2])
                    raise OSError
                inject("write")
                self._native._write(temporary, raw)
                # There is no user-space file buffer with direct WriteFile.
                inject("buffer_flush")
                _require(self._native._read(temporary, identity) == raw)
                states.append(_STATES[1])
                self._checkpoint(_STATES[1])
                inject("file_sync")
                _require(self._native.flush(temporary))
                _require(self._native._read(temporary, identity) == raw)
                states.append(_STATES[2])
                self._checkpoint(_STATES[2])
                self._verify_directory()
                self._checkpoint("before_final_destination_check")
                self._verify_destination(capability.expected)
                inject("before_install")
                states.append(_STATES[3])
                inject("install")
                self._native._install(
                    temporary, self._fd, replace=capability.expected is not None
                )
                self._checkpoint("rename_returned")
                inject("interrupted")
            inject("reopen")
            believed = (identity[0], b"\0" * 16) if fault == "identity" else identity
            _require(self._observed(believed)[1] == raw)
            _require(_TEMP not in self._native.source.names(self._fd))
            states.append(_STATES[4])
            self._checkpoint(_STATES[4])
            inject("before_metadata")
            states.append(_STATES[5])
            inject("metadata")
            _require(self._native.flush(self._fd))
            self._checkpoint("flush_returned")
            inject("final_verify")
            _require(self._observed(identity)[1] == raw)
            states.append(_STATES[6])
            self._checkpoint(_STATES[6])
        except (OSError, StoreIOError, IndexingError):
            self._blocked = True
            uncertain = _STATES[3] in states
            error = _failure("recovery_required" if uncertain else "store_unavailable")
            return _Result(
                tuple(states), "uncertain" if uncertain else "stopped", error
            )
        self._expected = identity
        self._digest = sha256(raw).digest()
        return _Result(tuple(states), "observed")


def _local_temp():
    known_folder = _bind(
        ct.WinDLL("shell32"),
        "SHGetKnownFolderPath",
        ct.c_long,
        ct.c_void_p,
        wt.DWORD,
        wt.HANDLE,
        ct.POINTER(wt.LPWSTR),
    )
    free = _bind(ct.WinDLL("ole32"), "CoTaskMemFree", None, ct.c_void_p)
    local_appdata = ct.create_string_buffer(
        UUID("f1b32785-6fba-4fcf-9d55-7b8e7f157091").bytes_le
    )
    result = wt.LPWSTR()
    _require(known_folder(local_appdata, 0x4000, None, ct.byref(result)) == 0)
    try:
        return Path(result.value) / "Temp"
    finally:
        free(ct.cast(result, ct.c_void_p))


@contextmanager
def _fixture_root(native, test_parent):
    repository = Path(__file__).resolve().parents[3]
    temp = _local_temp()
    _require(
        test_parent.is_absolute()
        and test_parent.is_relative_to(temp)
        and not test_parent.is_relative_to(repository)
        and not repository.is_relative_to(test_parent)
    )
    parts = test_parent.relative_to(temp).parts
    _require(
        len(parts) == 3
        and parts[0].startswith("pytest-of-")
        and parts[1].startswith("pytest-")
        and parts[1].isascii()
        and parts[1].removeprefix("pytest-").isdigit()
    )
    native.acl.check_drive(test_parent)
    with ExitStack() as stack:
        fd = native.source.anchor(test_parent)
        stack.callback(native.source.close, fd)
        volume = native.source.metadata(fd)[0]
        for name in test_parent.parts[1:]:
            _require(name in native.source.names(fd))
            fd = native.source.child(fd, name, directory=True)
            stack.callback(native.source.close, fd)
            _require(native.source.metadata(fd)[0] == volume)
        yield fd, volume


@contextmanager
def _disposable(test_parent):
    """Create, never adopt, the storage directory under a fresh pytest fixture."""
    native = _Native()
    with _fixture_root(native, test_parent) as (fd, volume), ExitStack() as stack:
        _require(next(native.source.names(fd), None) is None)
        private = native._create(fd, _DIRECTORY, directory=True)
        stack.callback(native.source.close, private)
        fixture = _Fixture(native, private, test_parent / _DIRECTORY)
        _require(fixture._identity[0] == volume)
        try:
            yield fixture
        finally:
            fixture._issued = None
            fixture._blocked = True


@pytest.fixture(name="fixture")
def _storage_fixture(tmp_path):
    with _disposable(tmp_path.resolve(strict=True)) as storage:
        yield storage
