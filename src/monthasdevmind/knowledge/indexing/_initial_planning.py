"""Private source-only planning. A candidate plan is never a bootstrap grant."""

from collections.abc import Callable
from time import monotonic

from .._strict_source import _backend, _key, _StrictSourceError
from ..changes import VerificationMode
from ..evidence import ChangeEvidence
from ..policy import ConfigurationError, FileAccessPolicy
from ..policy_fingerprint import policy_fingerprint
from ..snapshot import RepositorySnapshot
from ._errors import _failure
from ._evidence import (
    _collect_evidence,
    _EvidenceBatch,
    _EvidenceKind,
    _Freshness,
    _Observation,
    _redact,
    _repository_identity,
    _Scope,
)
from ._job import IndexingLimits
from ._lifecycle import IndexingPlan, _make_plan, _PlanTarget


def _initial_targets(
    batch: _EvidenceBatch, policy: FileAccessPolicy, collection: object
) -> tuple[_PlanTarget, ...]:
    if type(batch) is not _EvidenceBatch or batch._collection is not collection:
        raise _failure("observation_stale")
    binding, inventory, snapshot = batch.binding, batch._inventory, batch.snapshot
    if (
        inventory._policy is not policy
        or binding.repository_id != _repository_identity(inventory._path)
        or binding.scope is not _Scope.FULL_REPOSITORY
        or type(snapshot) is not RepositorySnapshot
        or snapshot.verification is not VerificationMode.VERIFY_ALL
    ):
        raise _failure("invalid_plan")
    try:
        current_policy = policy_fingerprint(policy)
    except ConfigurationError:
        raise _failure("policy_changed") from None
    if not (
        binding.policy_fingerprint
        == snapshot.policy_fingerprint
        == inventory._fingerprint
        == current_policy
    ):
        raise _failure("policy_changed")

    observations = {}
    aliases = set()
    for item in batch.observations:
        if type(item) is not _Observation or item.binding is not binding:
            raise _failure("invalid_plan")
        if item.freshness is not _Freshness.POINT_IN_TIME:
            raise _failure("observation_stale")
        if item.kind is not _EvidenceKind.PRESENT or item.relative_path in observations:
            raise _failure("invalid_plan")
        alias = _key(item.relative_path)
        if alias in aliases:
            raise _failure("path_alias")
        aliases.add(alias)
        observations[item.relative_path] = item.fingerprint

    paths = sorted(observations)
    if tuple(paths) != inventory.files or (
        tuple(observations[path] for path in paths) != snapshot.files
    ):
        raise _failure("coverage_missing")
    return tuple(_PlanTarget(path=path, operation="added") for path in paths)


@_redact
def _plan_initial_dry_run(
    policy: FileAccessPolicy,
    limits: IndexingLimits,
    *,
    cancelled: Callable[[], bool] | None = None,
) -> IndexingPlan:
    """Observe the full corpus once and classify candidates, not store state."""
    started = monotonic()
    try:
        _backend()
    except _StrictSourceError as error:
        scenario = (
            "invalid_input"
            if error.category in {"unsupported_platform", "unqualified_platform"}
            else "coverage_missing"
        )
        raise _failure(scenario) from None
    if (
        type(policy) is not FileAccessPolicy
        or type(limits) is not IndexingLimits
        or (cancelled is not None and not callable(cancelled))
    ):
        raise _failure("invalid_input")

    def checkpoint():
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

    checkpoint()
    collection = object()
    batch = _collect_evidence(
        policy,
        max_visited=limits.max_visited_entries,
        max_eligible=limits.max_eligible_files,
        max_source_bytes=limits.max_source_bytes,
        max_targets=min(limits.max_changed_files, limits.max_mutation_targets),
        checkpoint=checkpoint,
        collection=collection,
    )
    checkpoint()
    targets = _initial_targets(batch, policy, collection)
    return _make_plan(
        mode="initial",
        dry_run=True,
        snapshot_id=batch.snapshot.snapshot_id,
        targets=targets,
        evidence=ChangeEvidence(verified_absent=frozenset(), exclusions={}),
        initial_source=(batch.binding, batch.snapshot),
    )
