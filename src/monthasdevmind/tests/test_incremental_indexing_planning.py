"""Pure F012 incremental planning: classification, evidence, budgets and boundaries."""

import builtins
import os
import sqlite3
from datetime import UTC, datetime

import pytest

from monthasdevmind.knowledge.changes import FileFingerprint, IncompleteSnapshotError
from monthasdevmind.knowledge.comparison import compare_snapshots
from monthasdevmind.knowledge.evidence import ChangeEvidence
from monthasdevmind.knowledge.indexing import IndexingError, IndexingLimits
from monthasdevmind.knowledge.indexing._incremental_planning import _plan_incremental
from monthasdevmind.knowledge.indexing._job import _MAXIMA
from monthasdevmind.knowledge.policy import ReasonCode
from monthasdevmind.knowledge.snapshot import RepositorySnapshot
from monthasdevmind.knowledge.store import SQLiteKnowledgeStore

NOW = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)
POLICY = "p1:" + "0" * 64
OTHER_POLICY = "p1:" + "1" * 64
H1, H2 = "a" * 64, "b" * 64
USER_RULE = ReasonCode.USER_RULE.value


def _fp(path, content_hash=H1, size=1, mtime=1):
    return FileFingerprint(path, content_hash, size, mtime)


def _snap(*files, policy=POLICY):
    return RepositorySnapshot.build(
        files=files, policy_fingerprint=policy, collected_at=NOW
    )


def _limits(**overrides):
    return IndexingLimits(**(_MAXIMA | {"max_elapsed_seconds": 60} | overrides))


def _plan(previous, current, *, absent=(), exclusions=None, limits=None):
    evidence = ChangeEvidence(
        verified_absent=frozenset(absent), exclusions=exclusions or {}
    )
    return _plan_incremental(
        previous,
        current,
        evidence,
        policy_fingerprint=POLICY,
        limits=limits or _limits(),
    )


def _ops(plan):
    return tuple((target.path, target.operation) for target in plan._targets)


def _category(*args, **kwargs):
    with pytest.raises(IndexingError) as caught:
        _plan(*args, **kwargs)
    return caught.value.category


def test_empty_snapshots_produce_terminal_dry_run():
    plan = _plan(_snap(), _snap())
    assert _ops(plan) == ()
    assert plan.mode == "incremental"
    assert plan.dry_run is True
    assert plan.to_dict() == {
        "schema_version": 1,
        "mode": "incremental",
        "dry_run": True,
    }


def test_added_file_is_classified_and_existing_file_produces_no_target():
    plan = _plan(_snap(_fp("a.py")), _snap(_fp("a.py"), _fp("b.py")))
    assert _ops(plan) == (("b.py", "added"),)


def test_modified_file_is_classified_by_content_hash():
    plan = _plan(_snap(_fp("a.py", H1)), _snap(_fp("a.py", H2)))
    assert _ops(plan) == (("a.py", "modified"),)


def test_removed_file_requires_absence_proof():
    previous, current = _snap(_fp("a.py")), _snap()
    assert _category(previous, current) == "incomplete"
    plan = _plan(previous, current, absent={"a.py"})
    assert _ops(plan) == (("a.py", "deleted"),)
    assert plan._evidence.verified_absent == frozenset({"a.py"})


def test_mixed_changes_are_classified_in_path_order():
    previous = _snap(_fp("a.py"), _fp("b.py"), _fp("c.py"))
    current = _snap(_fp("a.py"), _fp("b.py", H2), _fp("d.py"))
    plan = _plan(previous, current, absent={"c.py"})
    assert _ops(plan) == (
        ("b.py", "modified"),
        ("c.py", "deleted"),
        ("d.py", "added"),
    )


def test_identical_snapshots_produce_no_targets_and_no_skip_claim():
    files = (_fp("a.py"), _fp("b.py"))
    plan = _plan(_snap(*files), _snap(*files))
    assert _ops(plan) == ()
    assert plan.mode == "incremental" and plan.dry_run is True


def test_output_is_deterministic_for_reordered_evidence():
    previous = _snap(_fp("a.py"), _fp("b.py"), _fp("c.py"))
    current = _snap(_fp("d.py"), _fp("a.py"))
    first = _plan_incremental(
        previous,
        current,
        ChangeEvidence(verified_absent={"c.py", "b.py"}, exclusions={}),
        policy_fingerprint=POLICY,
        limits=_limits(),
    )
    second = _plan_incremental(
        previous,
        current,
        ChangeEvidence(verified_absent=frozenset({"b.py", "c.py"}), exclusions={}),
        policy_fingerprint=POLICY,
        limits=_limits(),
    )
    assert _ops(first) == _ops(second)
    paths = [path for path, _ in _ops(first)]
    assert paths == sorted(paths)


@pytest.mark.parametrize("bad", ["a/../a.py", "/abs.py", "x\\y.py", "e\u0301.txt", ""])
def test_non_canonical_absence_evidence_is_invalid(bad):
    assert _category(_snap(_fp("a.py")), _snap(), absent={bad}) == "invalid_plan"


def test_non_string_absence_evidence_is_invalid_input():
    evidence = ChangeEvidence(verified_absent=frozenset({1}), exclusions={})
    with pytest.raises(IndexingError) as caught:
        _plan_incremental(
            _snap(_fp("a.py")),
            _snap(),
            evidence,
            policy_fingerprint=POLICY,
            limits=_limits(),
        )
    assert caught.value.category == "configuration"


def test_absence_evidence_for_unknown_path_is_rejected_as_f005_does():
    previous, current = _snap(_fp("a.py")), _snap(_fp("a.py"))
    with pytest.raises(ValueError):
        compare_snapshots(previous, current, verified_absent=frozenset({"ghost.py"}))
    assert _category(previous, current, absent={"ghost.py"}) == "invalid_plan"


def test_absence_evidence_for_present_path_is_contradictory():
    with pytest.raises(IndexingError) as caught:
        _plan(_snap(_fp("a.py")), _snap(_fp("a.py")), absent={"a.py"})
    assert caught.value.category == "incomplete"


def test_overlapping_absence_and_exclusion_cannot_be_constructed():
    with pytest.raises(ValueError):
        ChangeEvidence(verified_absent={"a.py"}, exclusions={"a.py": USER_RULE})


def test_excluded_published_source_blocks_the_job():
    previous = _snap(_fp("a.py"), _fp("b.py"))
    assert (
        _category(previous, _snap(_fp("b.py")), exclusions={"a.py": USER_RULE})
        == "policy_changed"
    )


def test_exclusion_of_a_source_still_present_is_contradictory():
    previous = _snap(_fp("a.py"))
    assert (
        _category(previous, _snap(_fp("a.py")), exclusions={"a.py": USER_RULE})
        == "incomplete"
    )


def test_exclusion_for_unknown_path_is_rejected_as_f005_does():
    previous, current = _snap(_fp("a.py")), _snap(_fp("a.py"))
    with pytest.raises(ValueError):
        compare_snapshots(previous, current, exclusions={"ghost.py": USER_RULE})
    assert (
        _category(previous, current, exclusions={"ghost.py": USER_RULE})
        == "invalid_plan"
    )


def test_current_only_path_with_contradictory_exclusion_fails_closed():
    previous = _snap(_fp("a.py"))
    current = _snap(_fp("a.py"), _fp("x.py"))
    exclusions = {"x.py": USER_RULE}
    with pytest.raises(IncompleteSnapshotError):
        compare_snapshots(previous, current, exclusions=exclusions)
    assert _category(previous, current, exclusions=exclusions) == "incomplete"


def test_current_only_path_without_evidence_is_still_added():
    previous = _snap(_fp("a.py"))
    current = _snap(_fp("a.py"), _fp("x.py"))
    assert compare_snapshots(previous, current).added == ("x.py",)
    assert _ops(_plan(previous, current)) == (("x.py", "added"),)


def test_legitimate_delete_add_rename_is_unaffected_by_evidence_validation():
    previous = _snap(_fp("a.py", H1, 1))
    current = _snap(_fp("b.py", H1, 1))
    assert compare_snapshots(previous, current, verified_absent={"a.py"}).deleted == (
        "a.py",
    )
    plan = _plan(previous, current, absent={"a.py"})
    assert _ops(plan) == (("a.py", "deleted"), ("b.py", "added"))


def test_previously_known_path_with_contradictory_exclusion_fails_closed():
    previous = _snap(_fp("a.py"))
    current = _snap(_fp("a.py"))
    with pytest.raises(IncompleteSnapshotError):
        compare_snapshots(previous, current, exclusions={"a.py": USER_RULE})
    assert _category(previous, current, exclusions={"a.py": USER_RULE}) == "incomplete"


def test_denied_path_is_never_verified_absence():
    previous = _snap(_fp("a.py"))
    denied = {"a.py": ReasonCode.PERMISSION_DENIED.value}
    with pytest.raises(IncompleteSnapshotError):
        compare_snapshots(previous, _snap(), exclusions=denied)
    assert _category(previous, _snap(), exclusions=denied) == "source_denied"


@pytest.mark.parametrize(
    ("previous", "current", "absent", "exclusions"),
    [
        (_snap(_fp("a.py")), _snap(_fp("a.py"), _fp("x.py")), (), {"x.py": USER_RULE}),
        (_snap(_fp("a.py")), _snap(_fp("a.py")), (), {"ghost.py": USER_RULE}),
        (_snap(_fp("a.py")), _snap(_fp("a.py")), ("ghost.py",), {}),
        (_snap(_fp("a.py")), _snap(_fp("a.py")), ("a.py",), {}),
        (_snap(_fp("a.py")), _snap(), (), {"a.py": ReasonCode.PERMISSION_DENIED.value}),
        (_snap(_fp("a.py")), _snap(), (), {"a.py": ReasonCode.IO_ERROR.value}),
        (_snap(_fp("a.py")), _snap(), (), {"a.py": ReasonCode.ALLOWED.value}),
        (_snap(_fp("a.py")), _snap(), (), {}),
        (_snap(_fp("a.py")), _snap(), ("a/../a.py",), {}),
    ],
)
def test_planner_rejects_every_input_rejected_by_f005(
    previous, current, absent, exclusions
):
    with pytest.raises((IncompleteSnapshotError, ValueError)):
        compare_snapshots(
            previous,
            current,
            exclusions=exclusions,
            verified_absent=frozenset(absent),
        )
    with pytest.raises(IndexingError):
        _plan(previous, current, absent=absent, exclusions=exclusions)


def test_denied_path_is_not_treated_as_deleted():
    previous = _snap(_fp("a.py"))
    assert (
        _category(
            previous, _snap(), exclusions={"a.py": ReasonCode.PERMISSION_DENIED.value}
        )
        == "source_denied"
    )


def test_denial_on_unknown_path_still_fails_closed():
    assert (
        _category(
            _snap(_fp("a.py")),
            _snap(_fp("a.py")),
            exclusions={"ghost.py": ReasonCode.PERMISSION_DENIED.value},
        )
        == "source_denied"
    )


@pytest.mark.parametrize(
    ("reason", "expected"),
    [
        (ReasonCode.IO_ERROR.value, "incomplete"),
        (ReasonCode.NOT_FOUND.value, "incomplete"),
        (ReasonCode.ALLOWED.value, "invalid_plan"),
    ],
)
def test_non_policy_failure_reasons_are_never_exclusions(reason, expected):
    previous = _snap(_fp("a.py"))
    assert _category(previous, _snap(), exclusions={"a.py": reason}) == expected


def test_rename_is_not_inferred_from_content():
    previous = _snap(_fp("a.py", H1, 1))
    current = _snap(_fp("b.py", H1, 1))
    plan = _plan(previous, current, absent={"a.py"})
    assert _ops(plan) == (("a.py", "deleted"), ("b.py", "added"))
    assert {operation for _, operation in _ops(plan)} <= {"added", "deleted"}


def test_rename_without_absence_proof_is_incomplete():
    assert _category(_snap(_fp("a.py")), _snap(_fp("b.py"))) == "incomplete"


def test_case_only_rename_is_rejected_as_alias_conflict():
    previous = _snap(_fp("Foo.py"))
    assert _category(previous, _snap(_fp("foo.py")), absent={"Foo.py"}) == "conflict"


def test_normalization_only_change_is_rejected_as_alias_conflict():
    previous = _snap(_fp("e\u0301.txt"))
    assert _category(previous, _snap(_fp("\u00e9.txt"))) == "conflict"


def test_coexisting_alias_pair_in_inventory_is_rejected():
    assert (
        _category(_snap(_fp("A.py"), _fp("a.py")), _snap(_fp("A.py"), _fp("a.py")))
        == "conflict"
    )


def test_budget_boundaries_for_changed_and_deleted_files():
    previous = _snap(_fp("old1.py"), _fp("old2.py"), _fp("keep.py"))
    current = _snap(_fp("keep.py"), _fp("new1.py"), _fp("new2.py"))
    absent = {"old1.py", "old2.py"}
    exact = _plan(
        previous,
        current,
        absent=absent,
        limits=_limits(max_changed_files=2, max_deleted_files=2),
    )
    assert len(exact._targets) == 4
    assert (
        _category(previous, current, absent=absent, limits=_limits(max_changed_files=1))
        == "limit"
    )
    assert (
        _category(previous, current, absent=absent, limits=_limits(max_deleted_files=1))
        == "limit"
    )


def test_total_mutation_budget_boundary_and_overflow():
    previous = _snap(_fp("a.py"), _fp("b.py"))
    current = _snap(_fp("c.py"), _fp("d.py"))
    absent = {"a.py", "b.py"}
    assert (
        _category(
            previous,
            current,
            absent=absent,
            limits=_limits(
                max_changed_files=2, max_deleted_files=2, max_mutation_targets=3
            ),
        )
        == "limit"
    )
    plan = _plan(
        _snap(_fp("a.py")),
        _snap(_fp("c.py")),
        absent={"a.py"},
        limits=_limits(
            max_changed_files=1, max_deleted_files=1, max_mutation_targets=2
        ),
    )
    assert _ops(plan) == (("a.py", "deleted"), ("c.py", "added"))


def test_eligible_file_budget_applies_to_both_snapshots():
    previous = _snap(_fp("a.py"), _fp("b.py"))
    current = _snap(_fp("a.py"), _fp("b.py"), _fp("c.py"))
    assert _category(previous, current, limits=_limits(max_eligible_files=2)) == "limit"
    assert (
        _plan(previous, previous, limits=_limits(max_eligible_files=2))._targets == ()
    )


def test_large_inputs_respect_the_default_eligible_limit():
    files = [_fp(f"f{index:04d}.py") for index in range(1025)]
    assert _category(_snap(*files), _snap(*files)) == "limit"


@pytest.mark.parametrize(
    "override",
    [
        {"max_changed_files": 0},
        {"max_deleted_files": True},
        {"max_mutation_targets": -1},
    ],
)
def test_invalid_budget_values_are_rejected(override):
    with pytest.raises(IndexingError) as caught:
        IndexingLimits(**(_MAXIMA | {"max_elapsed_seconds": 60} | override))
    assert caught.value.category == "configuration"


def test_budget_above_the_approved_maximum_is_rejected():
    with pytest.raises(IndexingError) as caught:
        IndexingLimits(
            **(_MAXIMA | {"max_changed_files": 25, "max_elapsed_seconds": 60})
        )
    assert caught.value.category == "limit"


def test_structurally_valid_snapshot_is_not_promoted_to_trust():
    plan = _plan(_snap(_fp("a.py")), _snap(_fp("a.py"), _fp("unobserved.py")))
    assert plan._initial_source is None
    assert plan.dry_run is True
    assert plan.to_dict() == {
        "schema_version": 1,
        "mode": "incremental",
        "dry_run": True,
    }


def test_deletion_target_carries_no_authorization():
    plan = _plan(_snap(_fp("a.py")), _snap(), absent={"a.py"})
    assert plan.dry_run is True
    assert set(plan.to_dict()) == {"schema_version", "mode", "dry_run"}
    assert _ops(plan) == (("a.py", "deleted"),)


def test_policy_mismatch_fails_closed():
    other = RepositorySnapshot.build(
        files=(_fp("a.py"),), policy_fingerprint=OTHER_POLICY, collected_at=NOW
    )
    assert _category(other, _snap(_fp("a.py"))) == "policy_changed"
    assert (
        _category(_snap(_fp("a.py")), _snap(_fp("a.py"), policy=OTHER_POLICY))
        == "policy_changed"
    )


@pytest.mark.parametrize(
    ("previous", "current", "evidence", "limits"),
    [
        (
            None,
            _snap(),
            ChangeEvidence(verified_absent=frozenset(), exclusions={}),
            _limits(),
        ),
        (
            _snap(),
            object(),
            ChangeEvidence(verified_absent=frozenset(), exclusions={}),
            _limits(),
        ),
        (_snap(), _snap(), object(), _limits()),
        (
            _snap(),
            _snap(),
            ChangeEvidence(verified_absent=frozenset(), exclusions={}),
            object(),
        ),
    ],
)
def test_wrong_argument_types_are_rejected(previous, current, evidence, limits):
    with pytest.raises(IndexingError) as caught:
        _plan_incremental(
            previous, current, evidence, policy_fingerprint=POLICY, limits=limits
        )
    assert caught.value.category == "configuration"


def test_planner_agrees_with_f005_comparison():
    previous = _snap(_fp("a.py"), _fp("b.py"), _fp("c.py"))
    current = _snap(_fp("b.py", H2), _fp("d.py"))
    absent = {"a.py", "c.py"}
    expected = compare_snapshots(previous, current, verified_absent=absent)
    plan = _plan(previous, current, absent=absent)
    by_operation = {}
    for path, operation in _ops(plan):
        by_operation.setdefault(operation, []).append(path)
    assert tuple(by_operation.get("added", [])) == expected.added
    assert tuple(by_operation.get("modified", [])) == expected.modified
    assert tuple(by_operation.get("deleted", [])) == expected.deleted
    assert "unchanged" not in by_operation


def test_planning_has_no_side_effects(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("planner must not touch the filesystem, store or provider")

    for target in (
        (builtins, "open"),
        (os, "remove"),
        (os, "unlink"),
        (os, "rename"),
        (os, "replace"),
        (os, "mkdir"),
        (sqlite3, "connect"),
        (SQLiteKnowledgeStore, "apply_batch"),
    ):
        monkeypatch.setattr(*target, forbidden)
    plan = _plan(
        _snap(_fp("a.py"), _fp("b.py"), _fp("c.py")),
        _snap(_fp("b.py", H2), _fp("d.py")),
        absent={"a.py", "c.py"},
    )
    assert plan.dry_run is True
    assert {operation for _, operation in _ops(plan)} == {
        "deleted",
        "modified",
        "added",
    }


def test_non_case_casefold_collision_is_rejected_as_alias_conflict():
    previous = _snap(_fp("Stra\u00dfe.txt"))
    current = _snap(_fp("Strasse.txt"))
    assert _category(previous, current, absent={"Stra\u00dfe.txt"}) == "conflict"


def test_alias_pair_present_only_in_previous_is_rejected_conservatively():
    previous = _snap(_fp("A.py"), _fp("a.py"), _fp("keep.py"))
    current = _snap(_fp("keep.py"))
    assert _category(previous, current, absent={"A.py", "a.py"}) == "conflict"


def test_equivalent_snapshots_in_different_input_order_plan_identically():
    previous_files = (_fp("a.py"), _fp("b.py"), _fp("c.py"))
    current_files = (_fp("b.py", H2), _fp("d.py"))
    first = _plan(
        _snap(*previous_files), _snap(*current_files), absent={"a.py", "c.py"}
    )
    second = _plan(
        _snap(*reversed(previous_files)),
        _snap(*reversed(current_files)),
        absent={"c.py", "a.py"},
    )
    assert (
        _snap(*previous_files).snapshot_id
        == _snap(*reversed(previous_files)).snapshot_id
    )
    assert (
        _ops(first)
        == _ops(second)
        == (
            ("a.py", "deleted"),
            ("b.py", "modified"),
            ("c.py", "deleted"),
            ("d.py", "added"),
        )
    )


@pytest.mark.parametrize("path", ["PROGRA~1.py", "docs/PROGRA~1.md"])
def test_short_alias_added_target_is_rejected_as_invalid_plan(path):
    previous = _snap(_fp("keep.py"))
    current = _snap(_fp("keep.py"), _fp(path))
    assert _category(previous, current) == "invalid_plan"


def test_short_alias_deleted_target_is_rejected_as_invalid_plan():
    previous = _snap(_fp("PROGRA~1.py"))
    assert _category(previous, _snap(), absent={"PROGRA~1.py"}) == "invalid_plan"


def test_content_unchanged_with_new_mtime_produces_no_executable_target():
    previous = _snap(_fp("a.py", H1, 1, 1))
    current = _snap(_fp("a.py", H1, 1, 2))
    assert _ops(_plan(previous, current)) == ()
