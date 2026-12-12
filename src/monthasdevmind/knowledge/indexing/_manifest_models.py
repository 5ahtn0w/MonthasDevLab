"""Private structural records. None of these types is an ownership proof."""

import ntpath
import re
from dataclasses import dataclass, fields
from datetime import datetime
from hashlib import sha256
from pathlib import PureWindowsPath
from uuid import UUID

from .._strict_source import _MAX_DEPTH as _MAX_ROOT_DEPTH
from .._strict_source import _key, _name
from .._strict_source import _parts as _source_parts
from ..changes import FileFingerprint
from ..embedding_contract import EmbeddingSpace
from ..snapshot import RepositorySnapshot
from ..store._validation import MAX_CHUNKS, MAX_SOURCE, MAX_SYMBOLS
from ..store.models import StoreToken
from ._errors import _failure
from ._job import _MAXIMA
from ._manifest_wire import _MAX_BYTES, _MAX_INT, _boundary, _hash

_EMPTY = sha256(b"").hexdigest()
_TIMESTAMP = re.compile(r"[0-9]{4}(?:-[0-9]{2}){2}T[0-9]{2}(?::[0-9]{2}){2}\.[0-9]{6}Z")


def _require(condition):
    if not condition:
        raise ValueError


def _int(value, minimum=0, maximum=_MAX_INT):
    _require(type(value) is int and minimum <= value <= maximum)
    return value


def _text(value, pattern):
    _require(type(value) is str and re.fullmatch(pattern, value) is not None)
    return value


def _digest(value, prefix="", width=64):
    return _text(value, rf"{prefix}[0-9a-f]{{{width}}}")


def _uuid(value):
    _text(value, "[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
    parsed = UUID(value)
    _require(parsed.int != 0 and str(parsed) == value)
    return parsed


def _time(value):
    _text(value, _TIMESTAMP)
    return datetime.fromisoformat(value)


def _limit(value, maximum):
    if value > maximum:
        raise _failure("resource_limit")


def _ordered(paths):
    aliases = set()
    previous = None
    for path in paths:
        alias = _key(path)
        _require((previous is None or previous < path) and alias not in aliases)
        previous = path
        aliases.add(alias)


def _validate_token(token):
    _require(type(token) is StoreToken)
    _int(token.store_revision)


@dataclass(frozen=True, slots=True, repr=False)
class _PhysicalIdentity:
    kind: str
    volume_serial: str
    file_id: str

    @_boundary("invalid_plan")
    def __post_init__(self):
        _text(self.kind, "ntfs_file_id_v1")
        _require(int(_digest(self.volume_serial, width=16), 16) != 0)
        _require(int(_digest(self.file_id, width=32), 16) != 0)


@dataclass(frozen=True, slots=True, repr=False)
class _ManifestBinding:
    enrollment_id: UUID
    canonical_root: str
    root_identity: _PhysicalIdentity
    repository_id: str
    policy_fingerprint: str
    scope: str
    space: EmbeddingSpace
    pipeline_fingerprint: str
    store_identity: _PhysicalIdentity
    gate_identity: _PhysicalIdentity
    store_epoch: UUID

    @_boundary("invalid_plan")
    def __post_init__(self):
        _require(type(self.canonical_root) is str)
        _limit(len(self.canonical_root), _MAX_BYTES)
        path = PureWindowsPath(self.canonical_root)
        _text(path.anchor, r"[A-Za-z]:\\")
        _require(str(path) == self.canonical_root)
        _limit(len(path.parts), _MAX_ROOT_DEPTH)
        for component in path.parts[1:]:
            _name(component)
        # F005 identity is derived without resolving or opening the imported path.
        logical_root = ntpath.normcase(self.canonical_root).encode("utf-8", "strict")
        _digest(self.repository_id, "v1:")
        _require(self.repository_id == "v1:" + sha256(logical_root).hexdigest())
        _digest(self.policy_fingerprint, "p1:")
        _digest(self.pipeline_fingerprint)
        _text(self.scope, "full_repository")
        _require(type(self.space) is EmbeddingSpace)
        for identifier in (self.enrollment_id, self.store_epoch):
            _require(type(identifier) is UUID and identifier.int != 0)
        for identity in (self.root_identity, self.store_identity, self.gate_identity):
            _require(type(identity) is _PhysicalIdentity)

    def _bind(self, token):
        _require(
            (token.store_id, token.repository_id, token.policy_fingerprint)
            == (self.store_epoch, self.repository_id, self.policy_fingerprint)
        )


@dataclass(frozen=True, slots=True, repr=False)
class _InventoryEntry:
    fingerprint: FileFingerprint
    generation: int
    chunk_count: int
    symbol_count: int
    document_sha256: str

    @_boundary("invalid_plan")
    def __post_init__(self):
        fp = self.fingerprint
        _require(type(fp) is FileFingerprint)
        _source_parts(fp.relative_path)
        _int(fp.size_bytes, maximum=MAX_SOURCE)
        _int(fp.mtime_ns)
        _int(self.generation, minimum=1)
        _int(self.chunk_count, maximum=min(MAX_CHUNKS, fp.size_bytes))
        _int(self.symbol_count, maximum=min(MAX_SYMBOLS, self.chunk_count))
        _require(
            (fp.size_bytes == 0) == (self.chunk_count == 0)
            and (fp.size_bytes != 0 or fp.content_hash == _EMPTY)
        )
        _digest(self.document_sha256)

    @property
    def _path(self):
        return self.fingerprint.relative_path


@dataclass(frozen=True, slots=True, repr=False)
class _ConfirmedInventory:
    token: StoreToken
    snapshot_id: str | None
    collected_at: str | None
    inventory: tuple[_InventoryEntry, ...]

    @_boundary("invalid_plan")
    def __post_init__(self):
        _validate_token(self.token)
        _require(type(self.inventory) is tuple)
        _limit(len(self.inventory), _MAXIMA["max_eligible_files"])
        _require(all(type(entry) is _InventoryEntry for entry in self.inventory))
        _ordered(entry._path for entry in self.inventory)
        _require(all(e.generation <= self.token.store_revision for e in self.inventory))
        if self.snapshot_id is None:
            _require(
                self.collected_at is None
                and not self.inventory
                and self.token.store_revision == 0
            )
        else:
            _digest(self.snapshot_id, "s1:")
            snapshot = RepositorySnapshot.build(
                files=(entry.fingerprint for entry in self.inventory),
                policy_fingerprint=self.token.policy_fingerprint,
                collected_at=_time(self.collected_at),
            )
            _require(self.snapshot_id == snapshot.snapshot_id)


@dataclass(frozen=True, slots=True, repr=False)
class _CAS:
    generation: int | None
    store_revision: int | None

    @_boundary("invalid_plan")
    def __post_init__(self):
        if self.generation is None:
            _int(self.store_revision)
        else:
            _int(self.generation, minimum=1)
            _require(self.store_revision is None)


@dataclass(frozen=True, slots=True, repr=False)
class _Target:
    path: str
    action: str
    cas: _CAS
    post_document_sha256: str | None

    @_boundary("invalid_plan")
    def __post_init__(self):
        _source_parts(self.path)
        _text(self.action, "upsert|replace|delete")
        _require(type(self.cas) is _CAS)
        if self.action == "delete":
            _require(self.post_document_sha256 is None)
        else:
            _digest(self.post_document_sha256)


@dataclass(frozen=True, slots=True, repr=False)
class _PendingIntent:
    job_id: str
    started_at: str
    pre_token: StoreToken
    pre_inventory_sha256: str
    expected: _ConfirmedInventory
    targets: tuple[_Target, ...]
    publication_targets_sha256: str
    recovery_attempts: int

    @_boundary("invalid_plan")
    def __post_init__(self):
        _uuid(self.job_id)
        _time(self.started_at)
        _validate_token(self.pre_token)
        _digest(self.pre_inventory_sha256)
        _digest(self.publication_targets_sha256)
        _limit(_int(self.recovery_attempts), 3)
        _require(
            type(self.expected) is _ConfirmedInventory
            and self.expected.snapshot_id is not None
            and type(self.targets) is tuple
            and self.targets
        )
        _limit(len(self.targets), _MAXIMA["max_mutation_targets"])
        _require(all(type(target) is _Target for target in self.targets))
        _ordered(target.path for target in self.targets)
        deletes = sum(target.action == "delete" for target in self.targets)
        _limit(deletes, _MAXIMA["max_deleted_files"])
        _limit(len(self.targets) - deletes, _MAXIMA["max_changed_files"])


@dataclass(frozen=True, slots=True, repr=False)
class _Manifest:
    binding: _ManifestBinding
    sequence: int
    state: str
    confirmed: _ConfirmedInventory
    pending: _PendingIntent | None
    quarantine_code: str | None

    @_boundary("invalid_plan")
    def __post_init__(self):
        _int(self.sequence, minimum=1)
        _text(self.state, "known_empty|confirmed|recovery_required|quarantined")
        _require(type(self.binding) is _ManifestBinding)
        _require(type(self.confirmed) is _ConfirmedInventory)
        self.binding._bind(self.confirmed.token)
        if self.state == "quarantined":
            _text(self.quarantine_code, "ownership|restore|state_unverifiable|budget")
        else:
            _require(self.quarantine_code is None)
        if self.state in ("known_empty", "confirmed"):
            _require(
                self.pending is None
                and (self.state == "known_empty")
                == (self.confirmed.snapshot_id is None)
            )
        elif self.pending is not None or self.state == "recovery_required":
            _require(type(self.pending) is _PendingIntent)
            self._transition(self.pending)

    def _transition(self, pending):
        pre, post = self.confirmed, pending.expected
        self.binding._bind(post.token)
        _require(
            pending.pre_token == pre.token
            and post.token.store_revision == pre.token.store_revision + 1
            and pending.pre_inventory_sha256 == _inventory_sha256(pre)
            and pending.publication_targets_sha256
            == _targets_sha256(pre.token, post.token, pending.targets)
        )
        before = {entry._path: entry for entry in pre.inventory}
        after = {entry._path: entry for entry in post.inventory}
        touched = set()
        chunks = symbols = 0
        for target in pending.targets:
            path = target.path
            touched.add(path)
            old, new = before.get(path), after.get(path)
            if old is None:
                _require(target.cas.store_revision == pre.token.store_revision)
            else:
                _require(target.cas.generation == old.generation)
            if target.action == "delete":
                _require(old is not None and new is None)
                continue
            _require(new is not None)
            _require(
                new.generation == post.token.store_revision
                and new.document_sha256 == target.post_document_sha256
            )
            same_digest = old is not None and (
                old.fingerprint.content_hash == new.fingerprint.content_hash
            )
            _require(same_digest == (target.action == "replace"))
            if same_digest:
                _require(old.fingerprint.size_bytes == new.fingerprint.size_bytes)
            chunks += new.chunk_count
            symbols += new.symbol_count
        for path in (before.keys() | after.keys()) - touched:
            old, new = before.get(path), after.get(path)
            _require(old is not None and new is not None)
            _require(
                old.generation == new.generation
                and old.document_sha256 == new.document_sha256
                and old.chunk_count == new.chunk_count
                and old.symbol_count == new.symbol_count
                and old.fingerprint.size_bytes == new.fingerprint.size_bytes
                and old.fingerprint.content_hash == new.fingerprint.content_hash
            )
        # D07 publication limits apply to this batch, not the retained inventory.
        _limit(chunks, _MAXIMA["max_chunks"])
        _limit(symbols, _MAXIMA["max_symbols"])
        _limit(
            chunks * self.binding.space.dimension, _MAXIMA["max_embedding_coordinates"]
        )


_RECORDS = (
    _Manifest,
    _ManifestBinding,
    _PhysicalIdentity,
    _ConfirmedInventory,
    _InventoryEntry,
    _PendingIntent,
    _Target,
    _CAS,
)


def _wire(record):
    kind = type(record)
    if kind in _RECORDS:
        return {
            field.name: _wire(getattr(record, field.name)) for field in fields(record)
        }
    if kind is StoreToken:
        return {
            "store_id": str(record.store_id),
            "repository_id": record.repository_id,
            "policy_fingerprint": record.policy_fingerprint,
            "store_revision": record.store_revision,
        }
    if kind is EmbeddingSpace:
        return {
            "provider": record.provider,
            "model": record.model,
            "version": record.version,
            "dimension": record.dimension,
            "normalization": record.normalization,
        }
    if kind is FileFingerprint:
        return {
            "path": record.relative_path,
            "sha256": record.content_hash,
            "size_bytes": record.size_bytes,
            "mtime_ns": record.mtime_ns,
        }
    if kind is UUID:
        return str(record)
    if kind is tuple:
        return tuple(map(_wire, record))
    _require(record is None or kind in (int, str))
    return record


@_boundary("invalid_plan")
def _inventory_sha256(record: _ConfirmedInventory) -> str:
    _require(type(record) is _ConfirmedInventory)
    return _hash(
        [
            _wire(record.token),
            record.snapshot_id,
            record.collected_at,
            _wire(record.inventory),
        ],
        domain=b"inventory",
    )


@_boundary("invalid_plan")
def _targets_sha256(pre_token, post_token, targets):
    _validate_token(pre_token)
    _validate_token(post_token)
    _require(type(targets) is tuple)
    _limit(len(targets), _MAXIMA["max_mutation_targets"])
    _require(all(type(target) is _Target for target in targets))
    _ordered(target.path for target in targets)
    return _hash(
        [_wire(pre_token), _wire(post_token), _wire(targets)], domain=b"targets"
    )
