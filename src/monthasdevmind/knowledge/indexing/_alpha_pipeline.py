"""Private Alpha dry-run integration over approved F012 seams.

The result is a structural dry-run classification labelled
ALPHA_DRY_RUN_NON_AUTHORITATIVE. It grants no publication, receipt, readiness,
mutation, enrollment or broker authority and performs no store, registry,
provider or network I/O. A caller-supplied previous snapshot is not verified as
published or bound to this repository.
"""

from collections.abc import Callable
from dataclasses import dataclass
from time import monotonic

from ..evidence import ChangeEvidence
from ..policy import ConfigurationError, FileAccessPolicy
from ..policy_fingerprint import policy_fingerprint
from ..snapshot import RepositorySnapshot
from ._errors import _failure, _redacted
from ._evidence import _collect_evidence, _EvidenceKind
from ._incremental_planning import _plan_incremental
from ._initial_planning import _plan_initial_dry_run
from ._job import IndexingLimits
from ._lifecycle import IndexingPlan

ALPHA_LABEL = "ALPHA_DRY_RUN_NON_AUTHORITATIVE"
_PREVIOUS_NOT_APPLICABLE = "not_applicable"
_PREVIOUS_UNVERIFIED = "caller_supplied_unverified"


@dataclass(frozen=True, slots=True, kw_only=True, repr=False)
class _AlphaDryRun:
    mode: str
    snapshot_id: str
    targets: tuple[tuple[str, str], ...]
    previous_binding: str
    label: str = ALPHA_LABEL

    def to_dict(self) -> dict[str, object]:
        return {
            "schema_version": 1,
            "label": self.label,
            "mode": self.mode,
            "dry_run": True,
            "snapshot_id": self.snapshot_id,
            "previous_binding": self.previous_binding,
            "targets": [
                {"path": path, "operation": operation}
                for path, operation in self.targets
            ],
        }


def _result(plan: IndexingPlan, previous_binding: str) -> _AlphaDryRun:
    return _AlphaDryRun(
        mode=plan.mode,
        snapshot_id=plan.snapshot_id,
        targets=tuple((target.path, target.operation) for target in plan._targets),
        previous_binding=previous_binding,
    )


def _require_identity(observed: str, expected: str | None) -> None:
    if expected is not None and observed != expected:
        raise _failure("invalid_input")


def _checkpoint(
    cancelled: Callable[[], bool] | None, started: float, limits: IndexingLimits
) -> Callable[[], None]:
    def check() -> None:
        if cancelled is not None:
            try:
                stop = cancelled()
            except Exception:  # noqa: BLE001 - caller callback errors may contain secrets
                raise _failure("invalid_input") from None
            if type(stop) is not bool:
                raise _failure("invalid_input")
            if stop:
                raise _failure("cancelled")
        if monotonic() - started >= limits.max_elapsed_seconds:
            raise _failure("timeout")

    return check


def _incremental(
    policy: FileAccessPolicy,
    limits: IndexingLimits,
    previous: RepositorySnapshot,
    expected_repository_id: str | None,
    cancelled: Callable[[], bool] | None,
) -> _AlphaDryRun:
    checkpoint = _checkpoint(cancelled, monotonic(), limits)
    try:
        fingerprint = policy_fingerprint(policy)
    except ConfigurationError:
        raise _failure("policy_changed") from None
    checkpoint()
    batch = _collect_evidence(
        policy,
        max_visited=limits.max_visited_entries,
        max_eligible=limits.max_eligible_files,
        max_source_bytes=limits.max_source_bytes,
        max_targets=min(limits.max_changed_files, limits.max_mutation_targets),
        checkpoint=checkpoint,
    )
    checkpoint()
    _require_identity(batch.binding.repository_id, expected_repository_id)

    current_paths = {item.relative_path for item in batch.snapshot.files}
    verified_absent: list[str] = []
    exclusions: dict[str, str] = {}
    for path in sorted(item.relative_path for item in previous.files):
        if path in current_paths:
            continue
        finding = batch.check_unobserved(path)
        if finding.kind is _EvidenceKind.ABSENT:
            verified_absent.append(path)
        elif finding.kind is _EvidenceKind.EXCLUDED:
            exclusions[path] = finding.reason.value
        elif finding.kind is _EvidenceKind.DENIED:
            raise _failure("source_denied")
        else:
            raise _failure("uncertain_absence")
    checkpoint()

    evidence = ChangeEvidence(
        verified_absent=frozenset(verified_absent), exclusions=exclusions
    )
    plan = _plan_incremental(
        previous,
        batch.snapshot,
        evidence,
        policy_fingerprint=fingerprint,
        limits=limits,
    )
    return _result(plan, _PREVIOUS_UNVERIFIED)


@_redacted
def _run_alpha_dry_run(
    policy: FileAccessPolicy,
    limits: IndexingLimits,
    *,
    previous: RepositorySnapshot | None = None,
    expected_repository_id: str | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> _AlphaDryRun:
    """Classify the repository against ``previous`` (incremental) or without it (initial)."""
    if (
        type(policy) is not FileAccessPolicy
        or type(limits) is not IndexingLimits
        or (previous is not None and type(previous) is not RepositorySnapshot)
        or (
            expected_repository_id is not None
            and type(expected_repository_id) is not str
        )
        or (cancelled is not None and not callable(cancelled))
    ):
        raise _failure("invalid_input")
    if previous is None:
        plan = _plan_initial_dry_run(policy, limits, cancelled=cancelled)
        _require_identity(plan._initial_source[0].repository_id, expected_repository_id)
        return _result(plan, _PREVIOUS_NOT_APPLICABLE)
    return _incremental(policy, limits, previous, expected_repository_id, cancelled)
