"""Fail-closed filesystem boundary for persistent SQLite files."""

import os
import re
import stat
import sys
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path

from ._schema import MAX_DATABASE_BYTES
from .errors import StoreIOError, StoreLimitError

_LOCAL_LINUX = {
    b"btrfs",
    b"ext2",
    b"ext3",
    b"ext4",
    b"f2fs",
    b"overlay",
    b"ramfs",
    b"tmpfs",
    b"xfs",
    b"zfs",
}


def _local_posix(path: Path) -> bool:
    if sys.platform == "linux":
        # The kernel escapes whitespace and backslashes in mountinfo paths.
        parent = os.fsencode(path)
        best = -1
        local = False
        for line in Path("/proc/self/mountinfo").read_bytes().splitlines():
            left, right = line.split(b" - ", 1)
            mount = re.sub(
                rb"\\([0-7]{3})",
                lambda match: bytes([int(match[1], 8)]),
                left.split()[4],
            )
            if len(mount) >= best and (
                parent == mount or parent.startswith(mount.rstrip(b"/") + b"/")
            ):
                best = len(mount)
                local = right.split()[0] in _LOCAL_LINUX
        return local
    if sys.platform == "darwin":
        import ctypes

        # Darwin statfs64: f_flags follows 64 bytes of fixed-width fields.
        libc = ctypes.CDLL(None)
        statfs = getattr(libc, "statfs$INODE64", libc.statfs)
        statfs.argtypes = (ctypes.c_char_p, ctypes.c_void_p)
        statfs.restype = ctypes.c_int
        result = (ctypes.c_uint64 * 512)()
        return statfs(os.fsencode(path), result) == 0 and bool(
            ctypes.cast(result, ctypes.POINTER(ctypes.c_uint32))[16] & 0x1000
        )  # MNT_LOCAL
    return False


def _plain(path: Path, directory: bool) -> os.stat_result:
    info = path.lstat()
    kind = stat.S_ISDIR if directory else stat.S_ISREG
    if not kind(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
        raise StoreIOError()
    if not directory and info.st_nlink != 1:
        raise StoreIOError()
    return info


class StoragePath:
    def __init__(self, path: Path, repository_root: Path) -> None:
        if (
            not isinstance(path, Path)
            or not path.is_absolute()
            or ".." in path.parts
            or not path.name
            or (
                os.name == "nt"
                and any(
                    part.endswith((".", " ")) or ":" in part or "~" in part
                    for part in path.parts[1:]
                )
            )
        ):
            raise StoreIOError()
        self.path = path
        self._repository_root = repository_root
        self._windows = None
        if os.name == "nt":
            from ._windows_storage import WindowsStorage

            self._windows = WindowsStorage()
            self._windows.check_drive(path)
        self._check_ancestors()
        parent = path.parent.resolve(strict=True)
        if self._windows is None and not _local_posix(parent):
            raise StoreIOError()
        self.path = parent / path.name
        info = self._private(parent, directory=True)
        self._parent_identity = self._identity(info)
        self._file_identity: tuple[int, int] | None = None

    @staticmethod
    def _identity(info: os.stat_result) -> tuple[int, int]:
        if not info.st_ino:
            raise StoreIOError()
        return info.st_dev, info.st_ino

    def _private(self, path: Path, *, directory: bool) -> os.stat_result:
        info = _plain(path, directory)
        if self._windows is not None:
            self._windows.check(path, directory=directory)
        elif info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != (
            0o700 if directory else 0o600
        ):
            raise StoreIOError()
        return info

    def _check_ancestors(self) -> None:
        root_identity = self._identity(self._repository_root.stat())
        for parent in reversed(self.path.parents):
            info = _plain(parent, True)
            if self._identity(info) == root_identity or (
                self._windows is None
                and (
                    info.st_uid not in (0, os.geteuid())
                    or (info.st_mode & 0o022 and not info.st_mode & stat.S_ISVTX)
                )
            ):
                raise StoreIOError()

    @contextmanager
    def pin_parents(self) -> Iterator[None]:
        with ExitStack() as handles:
            if self._windows is not None:
                for parent in reversed(self.path.parents):
                    handles.enter_context(self._windows.pin(parent))
                    _plain(parent, True)
            yield

    @contextmanager
    def pin_database(self) -> Iterator[None]:
        with ExitStack() as handle:
            if self._windows is not None:
                handle.enter_context(self._windows.pin(self.path))
            yield

    def check(
        self,
        *,
        missing_ok: bool = False,
        writing: bool = False,
        reject_journal: bool = False,
    ) -> bool:
        if self._windows is not None:
            self._windows.check_principal(writing=writing)
        self._check_ancestors()
        if (
            self._identity(self._private(self.path.parent, directory=True))
            != self._parent_identity
        ):
            raise StoreIOError()
        for suffix in ("-journal", "-wal", "-shm"):
            try:
                self._private(
                    self.path.with_name(self.path.name + suffix), directory=False
                )
            except FileNotFoundError:
                continue
            if suffix != "-journal" or reject_journal:
                raise StoreIOError()
        try:
            current = self._private(self.path, directory=False)
        except FileNotFoundError:
            if missing_ok and self._file_identity is None:
                return False
            raise StoreIOError() from None
        if current.st_size > MAX_DATABASE_BYTES:
            raise StoreLimitError()
        identity = self._identity(current)
        if self._file_identity is not None and identity != self._file_identity:
            raise StoreIOError()
        self._file_identity = identity
        return True

    def create_empty(self, *, reject_journal: bool = False) -> None:
        if self.check(missing_ok=True, writing=True, reject_journal=reject_journal):
            raise StoreIOError()
        fd = os.open(
            self.path,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
            0o600,
        )
        try:
            self._file_identity = self._identity(os.fstat(fd))
            if os.name != "nt":
                os.fchmod(fd, 0o600)
        finally:
            os.close(fd)
        self.check(reject_journal=reject_journal)

    def remove_if_empty(self) -> None:
        """Remove only the newly reserved inode after a failed bootstrap."""
        try:
            self.check()
            if self.path.stat().st_size == 0:
                self.path.unlink()
        except (StoreIOError, StoreLimitError, OSError):
            # Keep uncertain files untouched; the original failure is reported.
            return
