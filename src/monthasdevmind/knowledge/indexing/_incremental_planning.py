"""Pure incremental planning over F005 evidence. Informational dry-run only.

The caller supplies a previous inventory, the current snapshot and absence or
exclusion evidence already collected by F005. The planner never observes a
filesystem, a store or a provider, and its result is not an authorization.
"""

import unicodedata

from monthasdevmind.knowledge.changes import (
    IncompleteSnapshotError,
    PolicyFingerprintMismatchError,
    normalize_relative_path,
)
from monthasdevmind.knowledge.comparison import _FAILURE_REASONS, compare_snapshots
from monthasdevmind.knowledge.evidence import ChangeEvidence
from monthasdevmind.knowledge.policy import ReasonCode
from monthasdevmind.knowledge.snapshot import RepositorySnapshot

from ._errors import _failure, _redacted
from ._job import IndexingLimits
from ._lifecycle import IndexingPlan, _make_plan, _PlanTarget

_PERMISSION_DENIED = ReasonCode.PERMISSION_DENIED.value
_ALLOWED = ReasonCode.ALLOWED.value


def _alias(path: str) -> str:
    return unicodedata.normalize("NFC", unicodedata.normalize("NFC", path).casefold())


def _canonical(path: object) -> str:
    if type(path) is not str:
        raise _failure("invalid_input")
    try:
        if normalize_relative_path(path) != path:
            raise _failure("invalid_plan")
    except ValueError:
        raise _failure("invalid_plan") from None
    if unicodedata.normalize("NFC", path) != path:
        raise _failure("invalid_plan")
    return path


def _validate_evidence(evidence: ChangeEvidence) -> None:
    for path in evidence.verified_absent:
        _canonical(path)
    for path, reason in evidence.exclusions.items():
        _canonical(path)
        if type(reason) is not str:
            raise _failure("invalid_input")
        if reason == _ALLOWED:
            raise _failure("invalid_plan")
        if reason == _PERMISSION_DENIED:
            raise _failure("source_denied")
        if reason in _FAILURE_REASONS:
            raise _failure("uncertain_absence")


def _reject_alias_groups(previous_paths: set[str], current_paths: set[str]) -> None:
    spellings: dict[str, str] = {}
    for path in sorted(previous_paths | current_paths):
        key = _alias(path)
        if spellings.setdefault(key, path) != path:
            raise _failure("path_alias")


def _check_budget(
    previous: RepositorySnapshot,
    current: RepositorySnapshot,
    added: tuple[str, ...],
    modified: tuple[str, ...],
    deleted: tuple[str, ...],
    limits: IndexingLimits,
) -> None:
    if (
        len(previous.files) > limits.max_eligible_files
        or len(current.files) > limits.max_eligible_files
    ):
        raise _failure("resource_limit")
    changed = len(added) + len(modified)
    if (
        changed > limits.max_changed_files
        or len(deleted) > limits.max_deleted_files
        or changed + len(deleted) > limits.max_mutation_targets
    ):
        raise _failure("resource_limit")


@_redacted
def _plan_incremental(
    previous: RepositorySnapshot,
    current: RepositorySnapshot,
    evidence: ChangeEvidence,
    *,
    policy_fingerprint: str,
    limits: IndexingLimits,
) -> IndexingPlan:
    """Classify differences between two structurally valid snapshots.

    Only mutation-candidate targets are emitted: ``added``, ``modified`` and
    ``deleted``. Paths that F005 reports as content-unchanged produce no target.
    That is not a publication skip: a skip also requires the pipeline, policy,
    space and publication-coverage checks, which this planner does not perform.

    Provenance: ``previous`` is a caller-supplied structural snapshot. This
    planner does not require or verify a PublicationReceipt, does not verify
    that the snapshot was published, and gives structural validity no authority.
    Production composition must supply trusted provenance before any plan is used.

    Policy and repository: ``policy_fingerprint`` is compared only with the two
    snapshots, not with a live FileAccessPolicy. Repository identity is not bound
    because snapshots carry no repository identifier. Both bindings belong to
    the production composition boundary.

    Completeness: the result is a terminal, non-executable dry-run. It does not
    attest readiness, publication completeness, trusted ownership, trusted
    provenance, or mutation or deletion authorization. ``dry_run`` is not a
    security authorization mechanism.
    """
    if (
        type(previous) is not RepositorySnapshot
        or type(current) is not RepositorySnapshot
        or type(evidence) is not ChangeEvidence
        or type(limits) is not IndexingLimits
        or type(policy_fingerprint) is not str
    ):
        raise _failure("invalid_input")
    if previous.policy_fingerprint != policy_fingerprint or (
        current.policy_fingerprint != policy_fingerprint
    ):
        raise _failure("policy_changed")

    _validate_evidence(evidence)
    previous_paths = {item.relative_path for item in previous.files}
    current_paths = {item.relative_path for item in current.files}
    if any(path in current_paths for path in evidence.verified_absent):
        raise _failure("uncertain_absence")
    _reject_alias_groups(previous_paths, current_paths)

    try:
        changes = compare_snapshots(
            previous,
            current,
            exclusions=evidence.exclusions,
            verified_absent=evidence.verified_absent,
        )
    except IncompleteSnapshotError:
        raise _failure("uncertain_absence") from None
    except PolicyFingerprintMismatchError:
        raise _failure("policy_changed") from None
    except TypeError:
        raise _failure("invalid_input") from None
    except ValueError:
        raise _failure("invalid_plan") from None

    if changes.newly_excluded:
        raise _failure("policy_changed")

    _check_budget(
        previous, current, changes.added, changes.modified, changes.deleted, limits
    )
    targets = tuple(
        _PlanTarget(path=path, operation=operation)
        for operation, paths in (
            ("added", changes.added),
            ("modified", changes.modified),
            ("deleted", changes.deleted),
        )
        for path in paths
    )
    return _make_plan(
        mode="incremental",
        dry_run=True,
        snapshot_id=current.snapshot_id,
        targets=targets,
        evidence=ChangeEvidence(
            verified_absent=frozenset(changes.deleted), exclusions={}
        ),
    )
