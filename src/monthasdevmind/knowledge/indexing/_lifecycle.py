"""Passive plans and the unavailable trusted issuance boundaries."""

import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Literal, Never

from monthasdevmind.knowledge.changes import normalize_relative_path
from monthasdevmind.knowledge.evidence import ChangeEvidence
from monthasdevmind.knowledge.policy import ReasonCode
from monthasdevmind.knowledge.search.hybrid import HybridReadinessDescriptor
from monthasdevmind.knowledge.store._validation import path_wire
from monthasdevmind.knowledge.store.errors import (
    InvalidPublicationError,
    StoreLimitError,
)

from ._errors import _failure, _redacted

if TYPE_CHECKING:
    from ..snapshot import RepositorySnapshot
    from ._evidence import _Binding

_PlanMode = Literal["initial", "incremental", "no_op", "undetermined"]
type _Operation = Literal[
    "added", "modified", "replaced", "deleted", "unchanged", "excluded", "uncertain"
]
_MODES = frozenset({"initial", "incremental", "no_op", "undetermined"})
_MUTATIONS = frozenset({"added", "modified", "replaced", "deleted"})
_OPERATIONS = _MUTATIONS | {"unchanged", "excluded", "uncertain"}
_SNAPSHOT = re.compile(r"s1:[0-9a-f]{64}")
_EXCLUSION_REASONS = frozenset(reason.value for reason in ReasonCode) - {
    "allowed",
    "invalid_path",
    "not_found",
    "not_a_directory",
    "invalid_metadata",
    "permission_denied",
    "io_error",
}


def _valid_snapshot(value: object) -> bool:
    return type(value) is str and _SNAPSHOT.fullmatch(value) is not None


class _InternalOnly:
    __slots__ = ()

    @_redacted
    def __new__(cls) -> Never:
        raise _failure("invalid_input")

    @_redacted
    def __reduce_ex__(self, protocol: int) -> Never:
        raise _failure("invalid_input")


@dataclass(frozen=True, slots=True, kw_only=True, repr=False)
class _PlanTarget:
    path: str
    operation: _Operation


@dataclass(frozen=True, slots=True, init=False, repr=False)
class IndexingPlan(_InternalOnly):
    """Opaque plan view; its diagnostic export cannot recreate a plan."""

    mode: _PlanMode
    dry_run: bool
    snapshot_id: str
    _targets: tuple[_PlanTarget, ...]
    _evidence: ChangeEvidence
    _initial_source: tuple["_Binding", "RepositorySnapshot"] | None

    def to_dict(self) -> dict[str, object]:
        return {"schema_version": 1, "mode": self.mode, "dry_run": self.dry_run}


@_redacted
def _make_plan(
    *,
    mode: _PlanMode,
    dry_run: bool,
    snapshot_id: str,
    targets: tuple[_PlanTarget, ...],
    evidence: ChangeEvidence,
    initial_source: tuple["_Binding", "RepositorySnapshot"] | None = None,
) -> IndexingPlan:
    """Validate supplied private evidence structurally, without observing any source."""
    if (
        type(mode) is not str
        or mode not in _MODES
        or type(dry_run) is not bool
        or not _valid_snapshot(snapshot_id)
        or type(targets) is not tuple
        or type(evidence) is not ChangeEvidence
    ):
        raise _failure("invalid_plan")

    seen: set[str] = set()
    aliases: set[str] = set()
    for target in targets:
        if type(target) is not _PlanTarget:
            raise _failure("invalid_plan")
        path, operation = target.path, target.operation
        if (
            type(path) is not str
            or type(operation) is not str
            or operation not in _OPERATIONS
        ):
            raise _failure("invalid_plan")
        try:
            if normalize_relative_path(path) != path or path_wire(Path(path)) != path:
                raise _failure("invalid_plan")
        except (ValueError, InvalidPublicationError):
            raise _failure("invalid_plan") from None
        except StoreLimitError:
            raise _failure("resource_limit") from None

        if path in seen:
            raise _failure("invalid_plan")
        seen.add(path)
        if (operation == "deleted") != (path in evidence.verified_absent) or (
            operation == "excluded"
        ) != (path in evidence.exclusions):
            raise _failure("invalid_plan")
        if operation == "excluded":
            reason = evidence.exclusions[path]
            if type(reason) is not str or reason not in _EXCLUSION_REASONS:
                raise _failure("invalid_plan")
        if operation == "deleted" and unicodedata.normalize("NFC", path) != path:
            raise _failure("invalid_plan")
        if operation == "uncertain" and mode != "undetermined":
            raise _failure("invalid_plan")
        if operation in _MUTATIONS:
            alias = unicodedata.normalize(
                "NFC", unicodedata.normalize("NFC", path).casefold()
            )
            if mode == "no_op" or alias in aliases:
                raise _failure("invalid_plan")
            aliases.add(alias)

    plan = object.__new__(IndexingPlan)
    object.__setattr__(plan, "mode", mode)
    object.__setattr__(plan, "dry_run", dry_run)
    object.__setattr__(plan, "snapshot_id", snapshot_id)
    object.__setattr__(
        plan, "_targets", tuple(sorted(targets, key=lambda target: target.path))
    )
    object.__setattr__(plan, "_evidence", evidence)
    object.__setattr__(plan, "_initial_source", initial_source)
    return plan


class PublicationReceipt(_InternalOnly):
    """An opaque verified-publication boundary; issuance is unavailable."""

    __slots__ = ()


@dataclass(frozen=True, slots=True, init=False, repr=False)
class ReadinessPublication(_InternalOnly):
    """An observed-snapshot publication boundary; issuance is unavailable."""

    state: Literal["ready_empty", "ready_populated"]
    freshness: Literal["observed_snapshot"]
    observed_at: datetime
    hybrid: HybridReadinessDescriptor
