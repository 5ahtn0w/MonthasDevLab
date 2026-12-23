"""F035 — validazione: tutto verde, fallimenti, ignoti, file vietati, base, legame SHA."""

from datetime import UTC, datetime

import pytest

from monthasdevmind.autonomy.testing import (
    CommandResult,
    CommandStatus,
    TestPlan,
    TestRunReport,
)
from monthasdevmind.autonomy.validation import (
    ChangeValidator,
    CheckStatus,
    ValidationError,
    ValidationPolicy,
)
from monthasdevmind.tests.test_autonomy_proposals import (
    BASE,
    CREATE,
    DELETE,
    UPDATE,
    make,
)

NOW = datetime(2026, 12, 22, 10, 0, tzinfo=UTC)
PYTEST = ("uv", "run", "pytest", "-q")
RUFF = ("uv", "run", "ruff", "check", ".")
TREE = "t" * 40
CHANGED = (("pkg/mod.py", "update"), ("tests/test_mod.py", "create"))


def report(
    pytest_status=CommandStatus.PASSED, ruff_status=CommandStatus.PASSED, tree=TREE
):
    def result(argv, status):
        code = {CommandStatus.PASSED: 0, CommandStatus.FAILED: 1}.get(status)
        return CommandResult(argv, "/ws", status, code, 0.1)

    results = []
    if pytest_status is not None:
        results.append(result(PYTEST, pytest_status))
    if ruff_status is not None:
        results.append(result(RUFF, ruff_status))
    return TestRunReport(tree, TestPlan((PYTEST, RUFF)), tuple(results))


def validate(proposal=None, validator=None, **kw):
    proposal = proposal or make(diff=UPDATE + CREATE).proposal
    kw.setdefault("base_sha", BASE)
    kw.setdefault("head_tree", TREE)
    kw.setdefault("changed_files", CHANGED)
    kw.setdefault("test_report", report())
    kw.setdefault("tree_after_tests", TREE)
    kw.setdefault("dependents", {"pkg/mod.py": 2})
    return (validator or ChangeValidator(clock=lambda: NOW)).validate(proposal, **kw)


def by_id(result):
    return {c.id: c for c in result.checks}


def test_all_pass_is_ready_for_review_never_approved_and_every_pass_has_evidence():
    result = validate()
    assert result.recommendation == "ready_for_review"
    assert result.blockers == () and result.unknown == ()
    assert all(c.status is CheckStatus.PASS and c.evidence for c in result.checks)
    assert "approv" not in str(result.to_json()).lower()
    assert (result.proposal_id, result.base_sha, result.head_tree) == (
        make(diff=UPDATE + CREATE).proposal.id,
        BASE,
        TREE,
    )
    with pytest.raises(AttributeError):
        result.head_tree = "x"


def test_failed_tests_and_failed_ruff_block():
    result = validate(test_report=report(CommandStatus.FAILED, CommandStatus.FAILED))
    checks = by_id(result)
    assert checks["tests"].status is CheckStatus.FAIL and checks["tests"].blocker
    assert checks["ruff"].status is CheckStatus.FAIL and checks["ruff"].blocker
    assert result.recommendation == "blocked"
    assert set(result.blockers) == {"tests", "ruff"}


@pytest.mark.parametrize(
    "status",
    [
        CommandStatus.INFRASTRUCTURE_ERROR,
        CommandStatus.TIMED_OUT,
        CommandStatus.DENIED,
        CommandStatus.SKIPPED,
        None,
    ],
)
def test_missing_tool_is_unknown_never_pass(status):
    result = validate(test_report=report(status, status))
    checks = by_id(result)
    assert checks["tests"].status is CheckStatus.UNKNOWN
    assert checks["ruff"].status is CheckStatus.UNKNOWN
    # i test ignoti bloccano per policy; ruff ignoto resta visibile ma non blocca
    assert checks["tests"].blocker and not checks["ruff"].blocker
    assert result.unknown == ("tests", "ruff")
    assert result.recommendation == "blocked"
    assert any(r.startswith("ruff: non verificato") for r in result.residual_risks)


def test_unknown_ruff_alone_stays_visible_without_blocking():
    result = validate(test_report=report(ruff_status=None))
    assert result.recommendation == "ready_for_review"
    assert result.unknown == ("ruff",)


def test_forbidden_file_blocks():
    validator = ChangeValidator(
        is_forbidden=lambda p: p.endswith("mod.py"), clock=lambda: NOW
    )
    check = by_id(validate(validator=validator))["forbidden_files"]
    assert check.status is CheckStatus.FAIL and check.blocker
    assert check.evidence == ("pkg/mod.py", "tests/test_mod.py")


def test_baseline_distinguishes_regression_from_preexisting_failure():
    failing = report(CommandStatus.FAILED)
    regression = by_id(validate(test_report=failing, baseline_report=report()))["tests"]
    assert regression.status is CheckStatus.FAIL and "regressione" in regression.summary
    preexisting = by_id(
        validate(test_report=failing, baseline_report=report(CommandStatus.FAILED))
    )["tests"]
    assert preexisting.status is CheckStatus.UNKNOWN and preexisting.blocker
    assert "anche sulla base" in preexisting.summary
    no_baseline = by_id(validate(test_report=failing))["tests"]
    assert (
        no_baseline.status is CheckStatus.FAIL
        and "base non eseguita" in no_baseline.summary
    )


def test_sha_or_tree_mismatch_blocks():
    other_base = by_id(validate(base_sha="b" * 40))["binding"]
    assert other_base.status is CheckStatus.FAIL and other_base.blocker
    stale_report = validate(test_report=report(tree="x" * 40))
    assert by_id(stale_report)["binding"].status is CheckStatus.FAIL
    assert stale_report.recommendation == "blocked"


def test_scope_mismatch_blocks_in_both_directions():
    extra = by_id(validate(changed_files=(*CHANGED, ("altro.py", "update"))))["scope"]
    assert (
        extra.status is CheckStatus.FAIL
        and "imprevisto update:altro.py" in extra.evidence
    )
    missing = by_id(validate(changed_files=CHANGED[:1]))["scope"]
    assert "mancante create:tests/test_mod.py" in missing.evidence
    wrong_kind = by_id(validate(changed_files=(("pkg/mod.py", "delete"), CHANGED[1])))
    assert wrong_kind["scope"].status is CheckStatus.FAIL


def test_tests_changing_the_workspace_is_drift():
    drift = by_id(validate(tree_after_tests="z" * 40))["workspace_drift"]
    assert drift.status is CheckStatus.FAIL and drift.blocker
    assert by_id(validate(tree_after_tests=None))["workspace_drift"].status is (
        CheckStatus.UNKNOWN
    )


def test_source_change_without_tests_warns():
    proposal = make(diff=UPDATE).proposal
    result = validate(proposal, changed_files=CHANGED[:1])
    check = by_id(result)["new_tests"]
    assert check.status is CheckStatus.WARN and not check.blocker
    assert result.recommendation == "ready_for_review"
    assert any(r.startswith("new_tests:") for r in result.residual_risks)


def test_delete_and_supply_chain_files_warn():
    proposal = make(diff=DELETE).proposal
    check = by_id(validate(proposal, changed_files=(("old.py", "delete"),)))
    assert check["security_policy"].status is CheckStatus.WARN
    assert check["security_policy"].evidence == ("eliminazione:old.py",)


def test_impact_unknown_without_graph_and_warn_on_many_dependents():
    assert (
        by_id(validate(dependents=None))["impact_review"].status is CheckStatus.UNKNOWN
    )
    high = by_id(validate(dependents={"pkg/mod.py": 40}))["impact_review"]
    assert (
        high.status is CheckStatus.WARN and "pkg/mod.py: 40 dipendenti" in high.evidence
    )


def test_policy_decides_blockers_but_unknown_never_becomes_pass():
    lenient = ChangeValidator(
        policy=ValidationPolicy(fail_blocks=frozenset(), unknown_blocks=frozenset()),
        clock=lambda: NOW,
    )
    result = validate(validator=lenient, test_report=report(CommandStatus.TIMED_OUT))
    assert result.blockers == () and result.unknown == ("tests",)
    assert by_id(result)["tests"].status is CheckStatus.UNKNOWN


def test_malformed_inputs_are_infrastructure_errors():
    with pytest.raises(ValidationError, match="malformed_report"):
        validate(test_report={"results": []})
    with pytest.raises(ValidationError, match="malformed_report"):
        validate(baseline_report="x")
    with pytest.raises(ValidationError, match="malformed_changed_files"):
        validate(changed_files=(("a.py", "rename"),))


# ── difetti trovati in revisione ──


def _results(*pairs):
    results = tuple(
        CommandResult(
            argv, "/ws", status, {"passed": 0, "failed": 1}.get(str(status)), 0.1
        )
        for argv, status in pairs
    )
    return TestRunReport(TREE, TestPlan(tuple(a for a, _ in pairs)), results)


FORMAT = ("uv", "run", "ruff", "format", "--check", ".")


def test_a_certain_failure_wins_over_a_skipped_command():
    run = _results(
        (PYTEST, CommandStatus.PASSED),
        (RUFF, CommandStatus.FAILED),
        (FORMAT, CommandStatus.SKIPPED),
    )
    result = validate(test_report=run)
    assert by_id(result)["ruff"].status == "fail"
    assert "ruff" in result.blockers and result.recommendation == "blocked"


def test_tool_is_recognised_by_position_not_by_any_argument():
    # «pytest» come argomento di ruff non è aver eseguito i test
    run = _results(((*RUFF, "pytest"), CommandStatus.PASSED))
    checks = by_id(validate(test_report=run))
    assert checks["tests"].status == "unknown" and checks["ruff"].status == "pass"
    module = _results((("/x/python3", "-B", "-m", "pytest"), CommandStatus.PASSED))
    assert by_id(validate(test_report=module))["tests"].status == "pass"


def test_ruff_format_alone_does_not_prove_the_lint():
    run = _results((PYTEST, CommandStatus.PASSED), (FORMAT, CommandStatus.PASSED))
    assert by_id(validate(test_report=run))["ruff"].status == "unknown"
    both = _results(
        (PYTEST, CommandStatus.PASSED),
        (RUFF, CommandStatus.PASSED),
        (FORMAT, CommandStatus.PASSED),
    )
    assert by_id(validate(test_report=both))["ruff"].status == "pass"
