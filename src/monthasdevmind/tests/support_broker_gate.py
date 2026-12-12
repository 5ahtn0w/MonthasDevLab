"""Disposable native gate experiment. Not a broker or an authority boundary."""

import ctypes as ct
import os
from contextlib import contextmanager
from ctypes import wintypes as wt
from dataclasses import dataclass
from threading import get_ident

from monthasdevmind.knowledge._strict_windows import (
    _bind,
    _IoStatus,
    _ObjectAttributes,
    _UnicodeString,
)
from monthasdevmind.knowledge.indexing._errors import _failure
from monthasdevmind.knowledge.store._windows_storage import _ACE, _ACL
from monthasdevmind.tests.support_manifest_persistence import (
    _ACCESS_ALL,
    _DEST,
    _SYSTEM,
    _Native,
    _require,
    _safe,
)

_GATE = "l3-gate.lock"
_DB = "l3-fixture.sqlite"
_JOURNAL = _DB + "-journal"
_GATE_ACCESS = 0x12019F  # FILE_GENERIC_READ | FILE_GENERIC_WRITE
_READ_SECURITY = 0x120080  # SYNCHRONIZE | READ_CONTROL | FILE_READ_ATTRIBUTES
_WRITE_DATA = 0x100002
_DELETE = 0x110000  # SYNCHRONIZE | DELETE
_LOCKFILE_FAIL_IMMEDIATELY = 0x1
_LOCKFILE_EXCLUSIVE_LOCK = 0x2


class _Overlapped(ct.Structure):
    _fields_ = [
        ("internal", ct.c_size_t),
        ("internal_high", ct.c_size_t),
        ("offset", wt.DWORD),
        ("offset_high", wt.DWORD),
        ("event", wt.HANDLE),
    ]


class _GateNative(_Native):
    def __init__(self):
        super().__init__()
        kernel = ct.WinDLL("kernel32", use_last_error=True)
        tail = (wt.DWORD, wt.DWORD, ct.POINTER(_Overlapped))
        self.lock = _bind(
            kernel, "LockFileEx", wt.BOOL, wt.HANDLE, wt.DWORD, wt.DWORD, *tail
        )
        self.unlock = _bind(kernel, "UnlockFileEx", wt.BOOL, wt.HANDLE, wt.DWORD, *tail)

    def _relative(self, parent, name, *, directory=False, descriptor=None):
        _require(not directory and name in (_GATE, _DB))
        return self._file(parent, name, _GATE_ACCESS, descriptor=descriptor)

    def _file(self, parent, name, access, *, descriptor=None):
        _require(name in (_GATE, _DEST, _DB, _JOURNAL))
        _require(descriptor is None or name in (_GATE, _DB))
        buffer = ct.create_unicode_buffer(name)
        length = len(name) * ct.sizeof(wt.WCHAR)
        string = _UnicodeString(length, length, ct.addressof(buffer))
        attributes = _ObjectAttributes(
            ct.sizeof(_ObjectAttributes),
            parent,
            ct.pointer(string),
            0x1000,
            descriptor,
            None,
        )
        result = wt.HANDLE()
        status = (
            self.create(
                ct.byref(result),
                access,
                ct.byref(attributes),
                ct.byref(_IoStatus()),
                None,
                0x80,
                3 if name == _GATE else 7,
                2 if descriptor is not None else 1,
                0x00600060,
                None,
                0,
            )
            & 0xFFFFFFFF
        )
        if status == 0xC0000022:
            raise PermissionError
        _require(status == 0 and result.value)
        return result.value

    @contextmanager
    def opened(self, parent, name, access):
        fd = self._file(parent, name, access)
        try:
            yield fd
        finally:
            self.source.close(fd)

    def security_profile(self, fd):
        owner, dacl, descriptor = (ct.c_void_p() for _ in range(3))
        _require(
            self.security(
                fd,
                1,
                5,
                ct.byref(owner),
                None,
                ct.byref(dacl),
                None,
                ct.byref(descriptor),
            )
            == 0
        )
        try:
            control, revision = wt.WORD(), wt.DWORD()
            _require(
                owner.value
                and dacl.value
                and self.acl._control(descriptor, ct.byref(control), ct.byref(revision))
            )
            matching, principals = True, set()
            for index in range(ct.cast(dacl, ct.POINTER(_ACL)).contents.count):
                pointer = ct.c_void_p()
                _require(
                    self.acl._ace(dacl, index, ct.byref(pointer)) and pointer.value
                )
                ace = ct.cast(pointer, ct.POINTER(_ACE)).contents
                if (
                    ace.kind != 0
                    or ace.mask != _ACCESS_ALL
                    or ace.flags not in (0, 0x10)
                ):
                    matching = False
                    continue
                principals.add(self.acl._sid(pointer.value + ct.sizeof(_ACE)))
            return (
                self.acl._sid(owner.value) == self.acl._user,
                bool(control.value & 0x1000),
                matching and principals == {self.acl._user, _SYSTEM},
            )
        finally:
            self.acl._free(descriptor)


@dataclass(frozen=True, slots=True, repr=False)
class _Enrollment:
    directory: tuple[int, bytes]
    gate: tuple[int, bytes]


def _enroll(fixture):
    native = _GateNative()
    directory = native._check(fixture._fd, directory=True)[0]
    _require(directory == fixture._identity)
    fd = native._create(fixture._fd, _GATE, directory=False)
    try:
        identity, size = native._check(fd)
        _require(identity[0] == directory[0] and size == 0)
        return _Enrollment(directory, identity)
    finally:
        native.source.close(fd)


class _Gate:
    def __init__(self, native, parent, fd, enrollment):
        self.native, self.parent, self.fd = native, parent, fd
        self.enrollment = enrollment
        self._process = os.getpid()
        self._thread = get_ident()
        self._epoch = None

    def _verify(self):
        _require(os.getpid() == self._process and get_ident() == self._thread)
        _require(
            self.native._check(self.parent, directory=True)[0]
            == self.enrollment.directory
        )
        _require(self.native._check(self.fd)[0] == self.enrollment.gate)
        _require(self.enrollment.directory[0] == self.enrollment.gate[0])

    @_safe
    def acquire(self):
        self._verify()
        _require(self._epoch is None)
        if not self.native.lock(
            self.fd,
            _LOCKFILE_EXCLUSIVE_LOCK | _LOCKFILE_FAIL_IMMEDIATELY,
            0,
            1,
            0,
            ct.byref(_Overlapped()),
        ):
            if ct.get_last_error() == 33:  # ERROR_LOCK_VIOLATION
                raise _failure("gate_contended")
            raise OSError
        self._epoch = object()

    @_safe
    def release(self):
        self._verify()
        _require(self._epoch is not None)
        self._epoch = None
        _require(self.native.unlock(self.fd, 0, 1, 0, ct.byref(_Overlapped())))

    @_safe
    def held(self):
        self._verify()
        _require(self._epoch is not None)
        return self._epoch


@contextmanager
def _open_gate(parent, enrollment):
    native = _GateNative()
    _require(native._check(parent, directory=True)[0] == enrollment.directory)
    with native.opened(parent, _GATE, _GATE_ACCESS) as fd:
        gate = _Gate(native, parent, fd, enrollment)
        try:
            yield gate
        finally:
            if gate._epoch is not None:
                gate.release()


@dataclass(frozen=True, slots=True, repr=False, eq=False)
class _Handoff:
    epoch: object
    directory: tuple[int, bytes]
    destination: tuple[int, bytes] | None
    policy: str
    operation: str

    def __reduce_ex__(self, protocol):
        raise TypeError("Test handoff is not serializable.")


class _FixtureOperation:
    def __init__(self, fixture, gate, policy):
        self.fixture, self.gate, self.policy = fixture, gate, policy
        self._issued = None

    @_safe
    def prepare(self, operation):
        epoch = self.gate.held()
        _require(self._issued is None and operation in ("create", "replace"))
        _require(self.fixture._identity == self.gate.enrollment.directory)
        self.fixture._verify_directory()
        expected = self.fixture._expected
        _require((expected is None) == (operation == "create"))
        self.fixture._verify_destination(expected)
        self._issued = _Handoff(
            epoch, self.fixture._identity, expected, self.policy, operation
        )
        return self._issued

    @_safe
    def install(self, handoff, manifest, operation):
        _require(self._issued is not None and handoff is self._issued)
        self._issued = None
        _require(
            handoff.epoch is self.gate.held()
            and handoff.directory == self.fixture._identity
            and handoff.destination == self.fixture._expected
            and handoff.policy == self.policy
            and handoff.policy == manifest.binding.policy_fingerprint
            and handoff.operation == operation
        )
        self.fixture._verify_directory()
        self.fixture._verify_destination(handoff.destination)
        return self.fixture.install(self.fixture.capability("write"), manifest)
