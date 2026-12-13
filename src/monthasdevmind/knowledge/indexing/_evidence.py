"""Private point-in-time evidence; no inventory ownership or mutation authority."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum, auto
from functools import wraps
from pathlib import Path

from .._strict_source import (
    _MAX_ELIGIBLE,
    _MAX_VISITED,
    _backend,
    _parts,
    _strict_inventory,
    _StrictInventory,
    _StrictSourceError,
)
from ..changes import FileFingerprint, VerificationMode
from ..policy import ReasonCode
from ..snapshot import RepositorySnapshot
from ..state_store import compute_repository_identity
from ._errors import IndexingError, _failure

_MAX_SOURCE_BYTES = 64 * 1024 * 1024


class _EvidenceKind(Enum):
    PRESENT = auto()
    ABSENT = auto()
    EXCLUDED = auto()
    DENIED = auto()
    UNCERTAIN = auto()
    INCOMPLETE_TRAVERSAL = auto()


class _Scope(Enum):
    FULL_REPOSITORY = auto()


class _Freshness(Enum):
    POINT_IN_TIME = auto()


@dataclass(frozen=True, slots=True, repr=False)
class _Binding:
    repository_id: str
    policy_fingerprint: str
    scope: _Scope = field(init=False, default=_Scope.FULL_REPOSITORY)


@dataclass(frozen=True, slots=True, repr=False)
class _Observation:
    binding: _Binding
    opened_identity: tuple[int, bytes]
    fingerprint: FileFingerprint
    freshness: _Freshness = field(init=False, default=_Freshness.POINT_IN_TIME)
    kind: _EvidenceKind = field(init=False, default=_EvidenceKind.PRESENT)

    @property
    def relative_path(self) -> str:
        return self.fingerprint.relative_path


@dataclass(frozen=True, slots=True, repr=False)
class _PathFinding:
    binding: _Binding
    relative_path: str
    kind: _EvidenceKind
    reason: ReasonCode | None = None


def _redact(operation):
    @wraps(operation)
    def call(*args, **kwargs):
        try:
            try:
                return operation(*args, **kwargs)
            except (IndexingError, _StrictSourceError) as error:
                del args, kwargs
                raise error.with_traceback(None) from None
        except (IndexingError, _StrictSourceError) as error:
            error.__cause__ = error.__context__ = None
            raise

    return call


def _failure_kind(error):
    if error.category == "source_denied" and not error.uncertain:
        return _EvidenceKind.DENIED
    return _EvidenceKind.UNCERTAIN


def _collect_failure(error, *, walking=False):
    scenario = {
        "configuration": "invalid_input",
        "limit": "resource_limit",
        "source_changed": "source_changed",
        "policy_changed": "policy_changed",
    }.get(error.category, "coverage_missing")
    cause = _failure_kind(error)
    if cause is _EvidenceKind.DENIED:
        scenario = "source_denied"
    failure = _failure(scenario)
    failure._evidence_kind = _EvidenceKind.INCOMPLETE_TRAVERSAL if walking else cause
    raise failure from None


@dataclass(frozen=True, slots=True, repr=False)
class _EvidenceBatch:
    binding: _Binding
    observations: tuple[_Observation, ...]
    snapshot: RepositorySnapshot
    _inventory: _StrictInventory
    _collection: object | None
    _identity: str

    @_redact
    def check_unobserved(self, relative):
        """Check a name now, without accepting or authenticating a previous inventory.

        A point-in-time absence is not eligible for comparison as trusted prior
        evidence until a future lifecycle validates the previous target, exact
        binding, complete prior scope, and ownership epoch. No adoption or
        issuance path exists here, including from an F005 snapshot or F008 rows.
        """
        _backend()
        try:
            _parts(relative)
        except UnicodeError:
            raise _failure("invalid_input") from None
        if relative in self._inventory.files:
            raise _failure("invalid_input")
        try:
            reason = self._inventory._exclusion(relative)
            if reason is not None:
                return _PathFinding(
                    self.binding, relative, _EvidenceKind.EXCLUDED, reason
                )
            if self._inventory.verified_absent(relative) == frozenset({relative}):
                return _PathFinding(self.binding, relative, _EvidenceKind.ABSENT)
        except _StrictSourceError as error:
            return _PathFinding(self.binding, relative, _failure_kind(error))
        raise _failure("uncertain_absence")


@_redact
def _canonical_identity(root: Path) -> str:
    if not isinstance(root, Path) or not root.is_absolute():
        raise _failure("invalid_input") from None
    try:
        str(root).encode("utf-8")
    except UnicodeEncodeError:
        raise _failure("invalid_input") from None
    try:
        return compute_repository_identity(root)
    except Exception:  # noqa: BLE001 - unclassified identity failure is terminal (F012 v1.26 D)
        raise _failure("coverage_missing") from None


@_redact
def _collect_evidence(
    policy,
    *,
    max_visited,
    max_eligible,
    max_source_bytes,
    max_targets=None,
    checkpoint=None,
    collection=None,
):
    _backend()
    for value, maximum in (
        (max_visited, _MAX_VISITED),
        (max_eligible, _MAX_ELIGIBLE),
        (max_source_bytes, _MAX_SOURCE_BYTES),
    ):
        if type(value) is not int or not 1 <= value <= maximum:
            raise _failure("invalid_input")
    try:
        inventory = _strict_inventory(
            policy,
            max_visited=max_visited,
            max_eligible=max_eligible,
            checkpoint=checkpoint,
        )
    except _StrictSourceError as error:
        _collect_failure(error, walking=True)

    if (
        inventory.visited_entries > max_visited
        or len(inventory.files) > max_eligible
        or (max_targets is not None and len(inventory.files) > max_targets)
    ):
        raise _failure("resource_limit")
    repository_identity = _canonical_identity(inventory._path)
    binding = _Binding(repository_identity, inventory._fingerprint)
    remaining = max_source_bytes
    observations = []
    for relative in inventory.files:
        if checkpoint is not None:
            checkpoint()
        try:
            identity, size, mtime_ns, digest = inventory._observe(relative, remaining)
            fingerprint = FileFingerprint(relative, digest, size, mtime_ns)
        except _StrictSourceError as error:
            _collect_failure(error)
        except (TypeError, ValueError):
            raise _failure("source_changed") from None
        if fingerprint.size_bytes > remaining:
            raise _failure("resource_limit")
        remaining -= fingerprint.size_bytes
        observations.append(_Observation(binding, identity, fingerprint))

    if checkpoint is not None:
        checkpoint()
    try:
        inventory._finish_observation()
    except _StrictSourceError as error:
        _collect_failure(error)
    snapshot = RepositorySnapshot.build(
        files=(item.fingerprint for item in observations),
        policy_fingerprint=binding.policy_fingerprint,
        verification=VerificationMode.VERIFY_ALL,
        collected_at=datetime.now(UTC),
    )
    return _EvidenceBatch(
        binding,
        tuple(observations),
        snapshot,
        inventory,
        collection,
        repository_identity,
    )
