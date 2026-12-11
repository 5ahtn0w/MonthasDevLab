"""Strict Linux 7.2+ lookup; never fall back to an unconstrained openat."""

import ctypes as ct
import errno
import os
import re
import stat
import struct
from contextlib import contextmanager

from ._strict_source import _require_linux_qualification

_OPENAT2 = 437
_STATMOUNT = 457
_REGULAR_ONLY = 1 << 32
_NO_XDEV = 0x01
_NO_LINKS = 0x06
_BENEATH = 0x08
_CACHED = 0x20
_LOCAL_FILESYSTEMS = frozenset({b"ext4", b"xfs", b"btrfs", b"tmpfs"})


class _Linux:
    def __init__(self):
        _require_linux_qualification()
        release = os.uname()
        version = re.match(r"(\d+)\.(\d+)", release.release)
        if (
            release.machine not in ("x86_64", "aarch64")
            or ct.sizeof(ct.c_void_p) != 8
            or not version
            or tuple(map(int, version.groups())) < (7, 2)
        ):
            raise OSError()
        self._syscall = ct.CDLL(None, use_errno=True).syscall
        self._syscall.restype = ct.c_long

    def _open(self, parent, name, flags, resolve):
        _require_linux_qualification()
        how = (ct.c_uint64 * 3)(flags | os.O_CLOEXEC, 0, resolve)
        fd = self._syscall(
            ct.c_long(_OPENAT2),
            ct.c_int(parent),
            ct.c_char_p(os.fsencode(name)),
            ct.byref(how),
            ct.c_size_t(ct.sizeof(how)),
        )
        if fd < 0:
            if ct.get_errno() == errno.ENOENT:
                raise FileNotFoundError()
            raise OSError()
        return fd

    def anchor(self, path):
        _require_linux_qualification()
        if path.anchor != "/":
            raise OSError()
        fd = self._open(-100, "/", os.O_PATH | os.O_DIRECTORY, _NO_LINKS | _CACHED)
        try:
            # statmount reads kernel mount metadata, unlike fstatfs on an
            # unknown network filesystem. The UAPI string area starts at 512.
            request = struct.pack("=IIQQQ", 32, fd, 0, 0x20, 0)
            output = ct.create_string_buffer(1024)
            if self._syscall(
                ct.c_long(_STATMOUNT),
                ct.c_char_p(request),
                output,
                ct.c_size_t(len(output)),
                ct.c_uint(1),  # STATMOUNT_BY_FD
            ):
                raise OSError()
            size, _, mask = struct.unpack_from("=IIQ", output)
            offset = 512 + struct.unpack_from("=I", output, 36)[0]
            if not mask & 0x20 or not 512 <= offset < size <= len(output):
                raise OSError()
            fs_type, separator, _ = output[offset:size].partition(b"\0")
            if not separator or fs_type not in _LOCAL_FILESYSTEMS:
                raise OSError()
        except BaseException:
            self.close(fd)
            raise
        return fd

    def child(self, parent, name, *, directory=None, data=False):
        _require_linux_qualification()
        if directory:
            flags = os.O_DIRECTORY | os.O_RDONLY
        elif data:
            flags = _REGULAR_ONLY | os.O_RDONLY
        else:
            flags = os.O_PATH
        return self._open(parent, name, flags, _NO_XDEV | _NO_LINKS | _BENEATH)

    @contextmanager
    def _root_entries(self, parent):
        # A fresh description leaves the retained parent's enumeration offset alone.
        fd = self.child(parent, ".", directory=True)
        try:
            with os.scandir(fd) as entries:
                # On Linux inode() is the inode from the same directory record.
                yield ((entry.name, entry.inode()) for entry in entries)
        finally:
            self.close(fd)

    def exact_root(self, fd, components, stack, max_entries):
        remaining = max_entries
        volume = self.metadata(fd)[0]
        chain = []

        def exact_inode(parent, name):
            nonlocal remaining
            with self._root_entries(parent) as entries:
                for spelling, inode in entries:
                    remaining -= 1
                    if remaining < 0:
                        raise OSError()
                    if spelling == name and inode > 0:
                        return inode
            raise OSError()

        for name in components:
            parent = fd
            before = self.metadata(parent)
            inode = exact_inode(parent, name)
            fd = self.child(parent, name, directory=True)
            stack.callback(self.close, fd)
            opened = self.metadata(fd)
            if opened[:3] != (volume, inode, True) or self.metadata(parent) != before:
                raise OSError()
            chain.append((parent, before, name, fd, opened))

        # A retained descriptor alone does not establish that its name still
        # reaches it. Recheck from the leaf back to the original mount anchor.
        for parent, before, name, retained, opened in reversed(chain):
            if self.metadata(parent) != before:
                raise OSError()
            reopened = self.child(parent, name, directory=True)
            try:
                if (
                    self.metadata(reopened) != opened
                    or exact_inode(parent, name) != opened[1]
                    or self.metadata(retained) != opened
                    or self.metadata(parent) != before
                ):
                    raise OSError()
            finally:
                self.close(reopened)
        return fd

    def metadata(self, fd):
        _require_linux_qualification()
        result = os.fstat(fd)
        directory = stat.S_ISDIR(result.st_mode)
        if not result.st_ino or not (directory or stat.S_ISREG(result.st_mode)):
            raise OSError()
        return (
            result.st_dev,
            result.st_ino,
            directory,
            result.st_size,
            result.st_nlink,
            result.st_mtime_ns,
            result.st_ctime_ns,
        )

    def names(self, fd):
        _require_linux_qualification()
        with os.scandir(fd) as entries:
            for entry in entries:
                # Methods on DirEntry can fall back to an unconstrained stat.
                yield entry.name

    def read(self, fd, size):
        _require_linux_qualification()
        return os.read(fd, size)

    def close(self, fd):
        _require_linux_qualification()
        os.close(fd)
