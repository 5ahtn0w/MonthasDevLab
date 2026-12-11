import inspect
import json
import pickle
import traceback
from dataclasses import FrozenInstanceError, fields
from pathlib import Path

import pytest

from monthasdevmind.knowledge.embedding_contract import EmbeddingSpace
from monthasdevmind.knowledge.evidence import ChangeEvidence
from monthasdevmind.knowledge.indexing import (
    IndexingError,
    IndexingItemResult,
    IndexingJob,
    IndexingLimits,
    IndexingPlan,
    IndexingReport,
    PublicationReceipt,
    ReadinessPublication,
)
from monthasdevmind.knowledge.indexing._errors import _failure, _redacted
from monthasdevmind.knowledge.indexing._lifecycle import _make_plan, _PlanTarget
from monthasdevmind.knowledge.indexing._report import _make_item_result, _make_report

_LIMITS = {
    "max_eligible_files": 1024,
    "max_visited_entries": 8192,
    "max_changed_files": 24,
    "max_deleted_files": 8,
    "max_mutation_targets": 32,
    "max_source_bytes": 64 * 1024**2,
    "max_chunks": 4096,
    "max_symbols": 8192,
    "max_chunk_utf8_bytes": 8 * 1024**2,
    "max_embedding_inputs": 2048,
    "max_provider_batches": 64,
    "max_embedding_input_bytes": 8 * 1024**2,
    "max_embedding_coordinates": 2097152,
    "max_verification_pages": 256,
    "max_elapsed_seconds": 60.0,
}
_SNAPSHOT = "s1:" + "a" * 64
_MARKER = "synthetic-private-source-path-and-vector"


def test_indexing_limits_require_explicit_keyword_arguments_and_accept_maxima():
    parameters = inspect.signature(IndexingLimits).parameters
    assert tuple(parameters) == tuple(_LIMITS)
    assert all(
        p.default is inspect.Parameter.empty
        and p.kind is inspect.Parameter.KEYWORD_ONLY
        for p in parameters.values()
    )
    with pytest.raises(TypeError):
        IndexingLimits()
    limits = IndexingLimits(**_LIMITS)
    assert {name: getattr(limits, name) for name in parameters} == _LIMITS
    with pytest.raises(FrozenInstanceError):
        limits.max_chunks = 1
    assert not hasattr(limits, "__dict__")


@pytest.mark.parametrize("name", _LIMITS)
@pytest.mark.parametrize("value", [0, -1, True, "bad"])
def test_indexing_limits_reject_invalid_values(name, value):
    with pytest.raises(IndexingError) as caught:
        IndexingLimits(**(_LIMITS | {name: value}))
    assert caught.value.category == "configuration"


@pytest.mark.parametrize("name", _LIMITS)
def test_indexing_limits_reject_one_above_each_maximum(name):
    with pytest.raises(IndexingError) as caught:
        IndexingLimits(**(_LIMITS | {name: _LIMITS[name] + 1}))
    assert caught.value.category == "limit"


@pytest.mark.parametrize("value", [float("inf"), float("nan"), -float("inf")])
def test_indexing_limits_reject_nonfinite_time(value):
    with pytest.raises(IndexingError, match="configuration"):
        IndexingLimits(**(_LIMITS | {"max_elapsed_seconds": value}))


@pytest.fixture
def job_args():
    return {
        "space": EmbeddingSpace(
            provider="local", model="sha256-expand", version="v1", dimension=8
        ),
        "limits": IndexingLimits(
            **(_LIMITS | {"max_changed_files": 1, "max_elapsed_seconds": 0.5})
        ),
    }


def test_indexing_job_is_exactly_three_fields_without_authority(job_args):
    params = inspect.signature(IndexingJob).parameters
    assert (
        tuple(params)
        == tuple(field.name for field in fields(IndexingJob))
        == ("space", "limits", "dry_run")
    )
    assert all(p.kind is inspect.Parameter.KEYWORD_ONLY for p in params.values())
    assert (
        params["space"].default is params["limits"].default is inspect.Parameter.empty
    )
    assert params["dry_run"].default is False
    job = IndexingJob(**job_args, dry_run=True)
    assert job.space is job_args["space"] and job.limits is job_args["limits"]
    assert job.dry_run is True and IndexingJob(**job_args).dry_run is False
    assert not hasattr(job, "__dict__")
    for field in (
        "job_id",
        "repository_id",
        "repository_root",
        "lifecycle_mode",
        "mutation_authorization",
        "readiness_authorization",
    ):
        assert not hasattr(job, field)
    with pytest.raises(FrozenInstanceError):
        job.dry_run = False


@pytest.mark.parametrize("bad", [{"space": object()}, {"limits": {}}, {"dry_run": 1}])
def test_indexing_job_rejects_nonexact_inputs(job_args, bad):
    with pytest.raises(IndexingError, match="configuration"):
        IndexingJob(**(job_args | bad))


def _plan(*operations, mode="incremental", absent=(), excluded=None, dry_run=True):
    return _make_plan(
        mode=mode,
        dry_run=dry_run,
        snapshot_id=_SNAPSHOT,
        targets=tuple(_PlanTarget(path=p, operation=op) for p, op in operations),
        evidence=ChangeEvidence(
            verified_absent=frozenset(absent), exclusions=excluded or {}
        ),
    )


def test_plan_orders_targets_without_accessing_sources_and_only_exports_its_view(
    monkeypatch,
):
    def forbidden(*args, **kwargs):
        pytest.fail("passive planning touched the filesystem")

    with monkeypatch.context() as patch:
        for name in ("open", "stat", "resolve", "unlink"):
            patch.setattr(Path, name, forbidden)
        plan = _plan(
            ("z.py", "added"),
            ("a.py", "deleted"),
            ("m.py", "modified"),
            ("k.py", "excluded"),
            absent=("a.py",),
            excluded={"k.py": "user_rule"},
        )
    assert [(t.path, t.operation) for t in plan._targets] == [
        ("a.py", "deleted"),
        ("k.py", "excluded"),
        ("m.py", "modified"),
        ("z.py", "added"),
    ]
    assert plan.snapshot_id == _SNAPSHOT
    assert plan.to_dict() == {
        "schema_version": 1,
        "mode": "incremental",
        "dry_run": True,
    }
    assert _SNAPSHOT not in repr(plan) and "a.py" not in repr(plan)
    with pytest.raises(FrozenInstanceError):
        plan.mode = "initial"
    with pytest.raises(IndexingError):
        IndexingPlan()


@pytest.mark.parametrize(
    ("operations", "kwargs"),
    [
        ((("a.py", "added"), ("a.py", "modified")), {}),
        ((("A.py", "added"), ("a.py", "deleted")), {"absent": ("a.py",)}),
        ((("é.py", "modified"), ("e\u0301.py", "added")), {}),
        ((("../a.py", "added"),), {}),
        ((("a//b.py", "added"),), {}),
        ((("a.py", "purge"),), {}),
        ((("a.py", "deleted"),), {}),
        ((("a.py", "deleted"),), {"excluded": {"a.py": "user_rule"}}),
        ((("a.py", "excluded"),), {"excluded": {"a.py": "permission_denied"}}),
        ((("a.py", "excluded"),), {"excluded": {"a.py": _MARKER}}),
        ((("a.py", "uncertain"),), {}),
        ((("a.py", "added"),), {"mode": "no_op"}),
    ],
)
def test_plan_rejects_conflicts_and_unproven_operations(operations, kwargs):
    with pytest.raises(IndexingError, match="invalid_plan"):
        _plan(*operations, **kwargs)


def test_undetermined_plan_retains_uncertainty_without_a_delete():
    plan = _plan(("a.py", "uncertain"), mode="undetermined")
    assert plan._targets[0].operation == "uncertain"
    assert plan._evidence.verified_absent == frozenset()


_MAPPING = {
    "invalid_input": "configuration",
    "invalid_plan": "invalid_plan",
    "resource_limit": "limit",
    "source_denied": "source_denied",
    "source_changed": "source_changed",
    "uncertain_absence": "incomplete",
    "mutation_denied": "mutation_denied",
    "policy_changed": "policy_changed",
    "cas_conflict": "conflict",
    "path_alias": "conflict",
    "provider_failure": "provider_failure",
    "store_unavailable": "store_unavailable",
    "timeout": "timeout",
    "cancelled": "cancelled",
    "ambiguous_commit": "commit_unknown",
    "recovery_required": "not_ready",
    "gate_contended": "not_ready",
    "ownership_unproven": "not_ready",
    "ownership_mismatch": "corrupt",
    "corruption": "corrupt",
    "coverage_missing": "incomplete",
    "observation_stale": "stale",
    "pipeline_or_space_mismatch": "incompatible",
}


def _item(outcome, reason, number=1):
    return _make_item_result(item_number=number, outcome=outcome, reason=reason)


@pytest.mark.parametrize(
    ("outcome", "reason"),
    [
        ("processed", "added"),
        ("processed", "modified"),
        ("processed", "replaced"),
        ("skipped", "unchanged"),
        ("skipped", "excluded"),
        ("deleted", "verified_absence"),
        ("not_applied", "batch_not_applied"),
        ("not_applied", "outcome_unknown"),
        ("not_applied", "verification_pending"),
        *(
            ("failed", category)
            for category in sorted(set(_MAPPING.values()) - {"commit_unknown"})
        ),
    ],
)
def test_item_serializes_the_approved_vocabulary(outcome, reason):
    item = _item(outcome, reason)
    assert type(item) is IndexingItemResult
    assert item.to_dict() == {
        "schema_version": 1,
        "item_number": 1,
        "outcome": outcome,
        "reason": reason,
    }
    assert repr(item) == object.__repr__(item)


@pytest.mark.parametrize(
    ("outcome", "reason", "number"),
    [
        ("processed", _MARKER, 1),
        ("deleted", "excluded", 1),
        ("deleted", "source_denied", 1),
        ("deleted", "outcome_unknown", 1),
        ("failed", "commit_unknown", 1),
        ("deleted", "verified_absence", True),
        ("skipped", "unchanged", 0),
        ("unknown", "unchanged", 1),
    ],
)
def test_item_rejects_contradictory_outcomes_and_unapproved_reason_strings(
    outcome, reason, number
):
    with pytest.raises(IndexingError, match="configuration") as caught:
        _item(outcome, reason, number)
    assert _MARKER not in str(caught.value)


def _report(outcome, items=(), **overrides):
    counters = {
        name: sum(item.outcome == name for item in items)
        for name in ("processed", "skipped", "deleted", "failed")
    }
    return _make_report(
        **(
            dict(
                outcome=outcome,
                duration=0.25,
                snapshot_id=_SNAPSHOT,
                items=items,
                **counters,
            )
            | overrides
        )
    )


@pytest.mark.parametrize(
    ("outcome", "item_outcome", "reason", "counts"),
    [
        ("applied", "processed", "added", (1, 0, 0, 0)),
        ("applied", "deleted", "verified_absence", (0, 0, 1, 0)),
        ("no_op", "skipped", "unchanged", (0, 1, 0, 0)),
        ("not_applied", "failed", "cancelled", (0, 0, 0, 1)),
        ("not_applied", "not_applied", "batch_not_applied", (0, 0, 0, 0)),
        ("commit_unknown", "not_applied", "outcome_unknown", (0, 0, 0, 0)),
        ("committed_unverified", "not_applied", "verification_pending", (0, 0, 0, 0)),
    ],
)
def test_report_preserves_evidence_state_and_serializes_only_safe_fields(
    outcome, item_outcome, reason, counts
):
    item = _item(item_outcome, reason, 4)
    report = _report(outcome, (item,))
    assert type(report) is IndexingReport
    assert report.snapshot_id == _SNAPSHOT and report.items == (item,)
    data = report.to_dict()
    assert data == dict(
        schema_version=1,
        outcome=outcome,
        duration=0.25,
        items=[item.to_dict()],
        **dict(zip(("processed", "skipped", "deleted", "failed"), counts, strict=True)),
    )
    assert _SNAPSHOT not in json.dumps(data) and _SNAPSHOT not in repr(report)


@pytest.mark.parametrize(
    ("outcome", "items", "overrides"),
    [
        ("applied", (), {}),
        ("applied", (_item("failed", "limit"),), {}),
        (
            "applied",
            (_item("processed", "added"), _item("not_applied", "batch_not_applied", 2)),
            {},
        ),
        ("no_op", (_item("not_applied", "batch_not_applied"),), {}),
        ("no_op", (_item("skipped", "unchanged"), _item("skipped", "excluded")), {}),
        (
            "no_op",
            (_item("skipped", "unchanged", 2), _item("skipped", "excluded", 1)),
            {},
        ),
        ("not_applied", (_item("deleted", "verified_absence"),), {}),
        ("commit_unknown", (_item("processed", "added"),), {}),
        ("committed_unverified", (_item("not_applied", "outcome_unknown"),), {}),
        ("not_applied", (), {"processed": True}),
        ("not_applied", (), {"failed": -1}),
        ("not_applied", (), {"skipped": 1}),
        ("no_op", (), {"duration": float("nan")}),
        ("no_op", (), {"duration": -0.5}),
        ("no_op", (), {"snapshot_id": _MARKER}),
        ("dry_run", (), {}),
        ("recovery_required", (), {}),
    ],
)
def test_report_rejects_invalid_counts_and_false_success(outcome, items, overrides):
    with pytest.raises(IndexingError, match="configuration"):
        _report(outcome, items, **overrides)


def test_error_report_retains_commit_uncertainty_and_recovery_has_no_report():
    assert _report("no_op").items == ()
    cancelled = _failure("cancelled", report=_report("not_applied"))
    assert (
        cancelled.category == "cancelled" and cancelled.report.outcome == "not_applied"
    )
    interrupted = _failure("cancelled", report=_report("commit_unknown"))
    assert interrupted.category == "commit_unknown"
    assert interrupted.report.outcome == "commit_unknown"
    timed_out = _failure("timeout", report=_report("committed_unverified"))
    assert (
        timed_out.category == "timeout"
        and timed_out.report.outcome == "committed_unverified"
    )
    recovery = _failure("recovery_required")
    assert recovery.category == "not_ready" and recovery.report is None
    with pytest.raises(ValueError):
        _failure("recovery_required", report=cancelled.report)
    with pytest.raises(ValueError):
        _failure("provider_failure", report=_report("no_op"))


@pytest.mark.parametrize("model", [PublicationReceipt, ReadinessPublication])
def test_trust_boundaries_cannot_issue_or_export_a_public_value(model):
    with pytest.raises(IndexingError, match="configuration"):
        model()
    assert not hasattr(model, "to_dict") and not hasattr(model, "from_dict")
    inert = object.__new__(model)
    assert repr(inert) == object.__repr__(inert)
    assert not hasattr(inert, "authorization")
    with pytest.raises(IndexingError):
        pickle.dumps(inert)


@pytest.mark.parametrize(("scenario", "category"), _MAPPING.items())
def test_failure_mapping_uses_only_fixed_public_errors(scenario, category):
    error = _failure(scenario)
    assert type(error) is IndexingError
    assert error.category == category and error.report is None
    assert str(error) == f"F012 indexing failed: {category}."


def test_errors_drop_active_sensitive_context_without_hiding_programming_errors():
    @_redacted
    def translate():
        raise _failure("provider_failure") from RuntimeError(_MARKER)

    try:
        raise RuntimeError(_MARKER)
    except RuntimeError:
        with pytest.raises(IndexingError) as translated:
            translate()
        with pytest.raises(IndexingError) as validation:
            IndexingLimits(**(_LIMITS | {"max_chunks": _MARKER}))

    for captured in (translated, validation):
        error = captured.value
        assert error.__cause__ is error.__context__ is None
        assert _MARKER not in "".join(traceback.format_exception(error))
    with pytest.raises(KeyError):
        _failure("unclassified_programming_error")
