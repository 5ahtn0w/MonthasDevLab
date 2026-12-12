"""Private protected observation, source reads and point-in-time absence."""

import ntpath
import re
import sys
import unicodedata
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from functools import wraps
from hashlib import sha256
from pathlib import Path, PurePosixPath
from types import MappingProxyType

from .changes import normalize_relative_path
from .policy import ConfigurationError, FileAccessPolicy, ReasonCode
from .policy_fingerprint import policy_fingerprint
from .scanner import RepositoryScanner

_MAX_VISITED = 8192
_MAX_ELIGIBLE = 1024
_MAX_DEPTH = 64
_MAX_FILE = 1024**2
_SHORT_ALIAS = re.compile(r"~[0-9]+$")

_MESSAGES = {
    "unsupported_platform": "Strict protected source access is unsupported on this platform.",
    "unqualified_platform": "Strict protected source access is not qualified on Linux.",
    "unavailable": "Strict native filesystem guarantees are unavailable.",
    "source_denied": "Strict protected source access was denied.",
    "source_changed": "The protected source observation is no longer current.",
    "policy_changed": "The protected source policy is no longer current.",
    "incomplete": "Strict protected source evidence is incomplete.",
    "limit": "A strict protected source limit was exceeded.",
    "configuration": "Strict protected source configuration is invalid.",
}


class _StrictSourceError(Exception):
    def __init__(self, category, *, uncertain=False):
        super().__init__(_MESSAGES[category])
        self.category = category
        self.uncertain = uncertain


def _boundary(operation):
    @wraps(operation)
    def call(*args, **kwargs):
        try:
            try:
                return operation(*args, **kwargs)
            except ConfigurationError:
                raise _StrictSourceError("configuration") from None
            except PermissionError:
                raise _StrictSourceError("source_denied") from None
            except (OSError, UnicodeError):
                raise _StrictSourceError("source_denied", uncertain=True) from None
        except _StrictSourceError as error:
            error.__cause__ = error.__context__ = None
            raise

    return call


@_boundary
def _require_linux_qualification():
    """Keep the Linux backend disabled until native qualification is approved."""
    raise _StrictSourceError("unqualified_platform")


@_boundary
def _backend():
    if sys.platform == "linux":
        _require_linux_qualification()
    if sys.platform != "win32":
        raise _StrictSourceError("unsupported_platform")
    from ._strict_windows import _Windows

    try:
        return _Windows()
    except (AttributeError, OSError):
        raise _StrictSourceError("unavailable") from None


def _name(name):
    if (
        not name
        or name in (".", "..")
        or ntpath.isreserved(name)
        or "/" in name
        or "\\" in name
        or _SHORT_ALIAS.search(name.partition(".")[0])
        or len(name.encode("utf-8")) > 255
    ):
        raise _StrictSourceError("incomplete")
    return name


def _parts(relative):
    if type(relative) is not str:
        raise _StrictSourceError("configuration")
    try:
        normalize_relative_path(relative)
    except ValueError:
        raise _StrictSourceError("configuration") from None
    if len(relative.encode("utf-8")) > 4096:
        raise _StrictSourceError("limit")
    parts = tuple(map(_name, relative.split("/")))
    if len(parts) > _MAX_DEPTH:
        raise _StrictSourceError("limit")
    return parts


def _key(name):
    return unicodedata.normalize("NFC", unicodedata.normalize("NFC", name).casefold())


def _policy_excludes(policy, parts, *, directory):
    return (
        directory and parts[-1] in RepositoryScanner.EXCLUDED_DIRS
    ) or policy._check_exclusions(parts, is_file=not directory) is not None


def _candidate(policy, parts):
    suffix = PurePosixPath(parts[-1]).suffix.casefold()
    return (
        suffix in RepositoryScanner.SUPPORTED_EXTENSIONS
        and suffix not in policy.config.binary_extensions
        and not _policy_excludes(policy, parts, directory=False)
    )


def _opened(backend, stack, parent, name, **options):
    fd = backend.child(parent, name, **options)
    stack.callback(backend.close, fd)
    return fd


def _same(backend, fd, expected):
    observed = backend.metadata(fd)
    if observed != expected:
        raise _StrictSourceError("source_changed")
    return observed


@contextmanager
def _root(backend, path):
    with ExitStack() as stack:
        try:
            fd = backend.anchor(path)
        except OSError:
            raise _StrictSourceError("unavailable") from None
        stack.callback(backend.close, fd)
        exact_root = getattr(backend, "exact_root", None)
        if exact_root is not None:
            components = tuple(_name(component) for component in path.parts[1:])
            yield exact_root(fd, components, stack, _MAX_VISITED)
            return
        volume = backend.metadata(fd)[0]
        for component in path.parts[1:]:
            fd = _opened(backend, stack, fd, _name(component), directory=True)
            if backend.metadata(fd)[0] != volume:
                raise _StrictSourceError("source_denied")
        yield fd


def _readable(backend, parent, name, expected):
    if expected[2] or expected[4] != 1:
        raise _StrictSourceError("source_denied")
    with ExitStack() as stack:
        fd = _opened(backend, stack, parent, name, directory=False, data=True)
        _same(backend, fd, expected)


def _walk(backend, fd, policy, parts, info, limits, entries, files, count, checkpoint):
    if len(parts) >= _MAX_DEPTH:
        raise _StrictSourceError("limit")
    aliases = set()
    names = []
    for name in backend.names(fd):
        if checkpoint is not None:
            checkpoint()
        count[0] += 1
        if count[0] > limits[0]:
            raise _StrictSourceError("limit")
        key = _key(_name(name))
        if key in aliases:
            raise _StrictSourceError("incomplete")
        aliases.add(key)
        names.append(name)
    entries[parts] = (info, frozenset(aliases))
    for name in sorted(names):
        if checkpoint is not None:
            checkpoint()
        relative = (*parts, name)
        wire = "/".join(relative)
        if len(wire.encode("utf-8")) > 4096:
            raise _StrictSourceError("limit")
        # If both kinds are excluded, no open is needed to classify this entry.
        if _policy_excludes(policy, relative, directory=True) and _policy_excludes(
            policy, relative, directory=False
        ):
            entries[relative] = (None, None)
            continue
        with ExitStack() as stack:
            node = _opened(backend, stack, fd, name)
            observed = backend.metadata(node)
            if observed[0] != info[0]:
                raise _StrictSourceError("source_denied")
            directory = observed[2]
            entries[relative] = (observed, None)
            if directory and not _policy_excludes(policy, relative, directory=True):
                child = _opened(backend, stack, fd, name, directory=True)
                _same(backend, child, observed)
                _walk(
                    backend,
                    child,
                    policy,
                    relative,
                    observed,
                    limits,
                    entries,
                    files,
                    count,
                    checkpoint,
                )
                _same(backend, node, observed)
            elif not directory and _candidate(policy, relative):
                if observed[3] > policy.config.max_file_size_bytes:
                    continue
                if observed[3] > _MAX_FILE:
                    raise _StrictSourceError("limit")
                if len(files) == limits[1]:
                    raise _StrictSourceError("limit")
                _readable(backend, fd, name, observed)
                files.append(wire)
    _same(backend, fd, info)


@dataclass(frozen=True, slots=True, repr=False)
class _StrictInventory:
    files: tuple[str, ...]
    visited_entries: int
    _path: Path
    _policy: FileAccessPolicy
    _fingerprint: str
    _entries: MappingProxyType

    def _current_policy(self):
        if policy_fingerprint(self._policy) != self._fingerprint:
            raise _StrictSourceError("policy_changed")

    @_boundary
    def _finish_observation(self):
        self._check_chain(_backend(), ())

    def _check_chain(self, backend, chain):
        with _root(backend, self._path) as root:
            _same(backend, root, self._entries[()][0])
            with ExitStack() as stack:
                for parts, retained in chain:
                    root = _opened(backend, stack, root, parts[-1], directory=True)
                    expected = self._entries[parts][0]
                    _same(backend, root, expected)
                    _same(backend, retained, expected)
        self._current_policy()

    def read(self, relative):
        return _StrictInventory._read(self, relative, remaining=None)

    def _observe(self, relative, remaining):
        return _StrictInventory._read(self, relative, remaining=remaining)

    @_boundary
    def _read(self, relative, *, remaining):
        backend = _backend()
        parts = _parts(relative)
        if relative not in self.files:
            raise _StrictSourceError("source_denied")
        self._current_policy()
        expected = self._entries[parts][0]
        with _root(backend, self._path) as root, ExitStack() as stack:
            _same(backend, root, self._entries[()][0])
            parent = root
            chain = []
            for index, name in enumerate(parts[:-1], 1):
                parent = _opened(backend, stack, parent, name, directory=True)
                prefix = parts[:index]
                _same(backend, parent, self._entries[prefix][0])
                chain.append((prefix, parent))
            fd = _opened(backend, stack, parent, parts[-1], directory=False, data=True)
            _same(backend, fd, expected)
            self._check_chain(backend, chain)
            original = _opened(backend, stack, parent, parts[-1])
            _same(backend, original, expected)
            verified = _same(backend, fd, expected)
            size = verified[3]
            if remaining is not None:
                volume, identity, directory, _, links, ticks, _ = verified
                if (
                    type(volume) is not int
                    or volume <= 0
                    or type(identity) is not bytes
                    or len(identity) != 16
                    or not any(identity)
                    or directory
                    or links != 1
                    or type(size) is not int
                    or size < 0
                    or type(ticks) is not int
                    or ticks < 116444736000000000
                ):
                    raise _StrictSourceError("source_changed")
                if size > remaining:
                    raise _StrictSourceError("limit")
                # FILE_BASIC_INFO.LastWriteTime uses 100 ns ticks since 1601.
                mtime_ns = (ticks - 116444736000000000) * 100
                digest = sha256()
            else:
                content = bytearray()
            read = 0
            # Evidence reads include the binary probe in the reserved bytes.
            # A write-denying handle and final metadata check establish size.
            while request := min(65536, size - read + (remaining is None)):
                block = backend.read(fd, request)
                if not block:
                    break
                read += len(block)
                if read > size or len(block) > request:
                    raise _StrictSourceError("source_changed")
                if b"\0" in block:
                    raise _StrictSourceError("source_denied")
                if remaining is None:
                    content.extend(block)
                else:
                    digest.update(block)
            self._check_chain(backend, chain)
            latest = _opened(backend, stack, parent, parts[-1])
            _same(backend, latest, expected)
            _same(backend, fd, expected)
            if read != size:
                raise _StrictSourceError("source_changed")
        if remaining is None:
            return bytes(content)
        return (volume, identity), size, mtime_ns, digest.hexdigest()

    @_boundary
    def _exclusion(self, relative):
        backend = _backend()
        parts = _parts(relative)
        self._current_policy()
        with _root(backend, self._path) as root, ExitStack() as stack:
            parent = root
            chain = []
            for index, name in enumerate(parts, 1):
                prefix = parts[: index - 1]
                parent_info, aliases = self._entries[prefix]
                _same(backend, parent, parent_info)
                visited = self._entries.get(parts[:index])
                if visited is None:
                    if _key(name) in aliases:
                        raise _StrictSourceError("incomplete")
                    return None
                expected, _ = visited
                final = index == len(parts)
                # An eligible leaf is not an exclusion; its read is separate.
                if final and relative in self.files:
                    return None
                node = _opened(backend, stack, parent, name)
                current = backend.metadata(node)
                if current[0] != parent_info[0]:
                    raise _StrictSourceError("source_denied")
                if expected is not None and current != expected:
                    raise _StrictSourceError("source_changed")
                directory = current[2]
                decision = self._policy._check_exclusions(
                    parts[:index], is_file=not directory
                )
                reason = None
                if decision is not None and (final or directory):
                    if decision.reason_code in (
                        ReasonCode.EXCLUDED_DIRECTORY,
                        ReasonCode.SENSITIVE_FILE,
                    ):
                        reason = ReasonCode(decision.reason_code)
                    else:
                        # A matched user rule is proven, not its free-form label.
                        reason = ReasonCode.USER_RULE
                elif final and not directory:
                    suffix = PurePosixPath(name).suffix.casefold()
                    if suffix in self._policy.config.binary_extensions:
                        reason = ReasonCode.BINARY_EXTENSION
                    elif current[3] > self._policy.config.max_file_size_bytes:
                        reason = ReasonCode.TOO_LARGE
                if reason is not None:
                    self._check_chain(backend, chain)
                    _same(backend, parent, parent_info)
                    _same(backend, node, current)
                    return reason
                if final or not directory:
                    return None
                if expected is None or visited[1] is None:
                    raise _StrictSourceError("incomplete")
                parent = _opened(backend, stack, parent, name, directory=True)
                chain.append((parts[:index], parent))

    @_boundary
    def verified_absent(self, relative):
        """Return point-in-time evidence only; call again before any future use."""
        backend = _backend()
        parts = _parts(relative)
        self._current_policy()
        if (
            not _candidate(self._policy, parts)
            or unicodedata.normalize("NFC", relative) != relative
        ):
            raise _StrictSourceError("incomplete")
        with _root(backend, self._path) as root, ExitStack() as stack:
            parent = root
            chain = []
            for index, name in enumerate(parts):
                prefix = parts[:index]
                expected, aliases = self._entries[prefix]
                _same(backend, parent, expected)
                visited = self._entries.get(parts[: index + 1])
                if _policy_excludes(self._policy, parts[: index + 1], directory=True):
                    raise _StrictSourceError("incomplete")
                if visited is None:
                    if _key(name) in aliases:
                        raise _StrictSourceError("incomplete")
                    for _ in range(2):
                        try:
                            _opened(backend, stack, parent, name)
                        except FileNotFoundError:
                            self._check_chain(backend, chain)
                            _same(backend, parent, expected)
                        else:
                            raise _StrictSourceError("source_changed")
                    return frozenset({relative})
                current, children = visited
                if current is None:
                    raise _StrictSourceError("incomplete")
                if index + 1 == len(parts):
                    raise _StrictSourceError("incomplete")
                if not current[2]:
                    if current[4] != 1 or _policy_excludes(
                        self._policy, parts[: index + 1], directory=False
                    ):
                        raise _StrictSourceError("incomplete")
                    _readable(backend, parent, name, current)
                    self._check_chain(backend, chain)
                    _readable(backend, parent, name, current)
                    return frozenset({relative})
                if children is None:
                    raise _StrictSourceError("incomplete")
                parent = _opened(backend, stack, parent, name, directory=True)
                chain.append((parts[: index + 1], parent))
        raise _StrictSourceError("incomplete")


@_boundary
def _strict_inventory(
    policy, *, max_visited=_MAX_VISITED, max_eligible=_MAX_ELIGIBLE, checkpoint=None
):
    backend = _backend()
    if type(policy) is not FileAccessPolicy:
        raise _StrictSourceError("configuration")
    for value, maximum in ((max_visited, _MAX_VISITED), (max_eligible, _MAX_ELIGIBLE)):
        if type(value) is not int or not 1 <= value <= maximum:
            raise _StrictSourceError("configuration")
    path = policy.config.root
    if (
        not path.is_absolute()
        or str(path) != str(policy._root_lexical)
        or str(path) != str(policy._root_resolved)
        or len(path.parts) > _MAX_DEPTH
    ):
        raise _StrictSourceError("configuration")
    fingerprint = policy_fingerprint(policy)
    entries, files, count = {}, [], [0]
    with _root(backend, path) as root:
        info = backend.metadata(root)
        _walk(
            backend,
            root,
            policy,
            (),
            info,
            (max_visited, max_eligible),
            entries,
            files,
            count,
            checkpoint,
        )
        with _root(backend, path) as same_root:
            _same(backend, same_root, info)
    if policy_fingerprint(policy) != fingerprint:
        raise _StrictSourceError("policy_changed")
    return _StrictInventory(
        tuple(sorted(files)),
        count[0],
        path,
        policy,
        fingerprint,
        MappingProxyType(entries),
    )
