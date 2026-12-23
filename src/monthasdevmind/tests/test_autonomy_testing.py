"""F034 — esecuzione dei test: esiti, timeout, comandi negati, cwd, troncamento, ambiente."""

import os
import sys
import time

import pytest

from monthasdevmind.autonomy.testing import (
    CommandStatus,
    TestExecutionError,
    TestExecutor,
    TestPlan,
    TestRunReport,
)

PY = (sys.executable, "-c")


@pytest.fixture
def workspace(tmp_path):
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / ".git").write_text("gitdir: altrove\n", encoding="utf-8")
    return ws


def executor(**kw):
    kw.setdefault("allowlist", (PY,))
    kw.setdefault("environ", {"PATH": os.environ["PATH"]})
    return TestExecutor(**kw)


def plan(*codes, **kw):
    return TestPlan(tuple((*PY, code) for code in codes), **kw)


def test_run_success_and_failure_are_results_not_errors(workspace):
    report = executor().run(
        workspace,
        plan("print('ok')", "import sys; sys.exit(3)", stop_on_failure=False),
        tree="t1",
    )
    ok, ko = report.results
    assert (ok.status, ok.exit_code, ok.stdout.strip()) == (
        CommandStatus.PASSED,
        0,
        "ok",
    )
    assert (ko.status, ko.exit_code) == (CommandStatus.FAILED, 3)
    assert ok.cwd == str(workspace) and ok.duration_seconds >= 0
    assert report.passed is False and report.workspace_tree == "t1"
    assert TestRunReport.from_json(report.to_json()).to_json() == report.to_json()


def test_run_all_passed_report_is_passed(workspace):
    assert executor().run(workspace, plan("pass", "pass"), tree="t").passed is True


def test_stop_on_failure_marks_following_commands_skipped(workspace):
    report = executor().run(
        workspace, plan("raise SystemExit(1)", "print(1)"), tree="t"
    )
    assert [r.status for r in report.results] == [
        CommandStatus.FAILED,
        CommandStatus.SKIPPED,
    ]
    assert report.results[1].reason == "stopped"


def test_timeout_kills_the_whole_process_tree_and_keeps_partial_output(
    workspace, tmp_path
):
    marker = workspace / "figlio-vivo"
    child = "import time; time.sleep(1.5); open('figlio-vivo', 'w').close()"
    code = (
        "import subprocess, sys, time; print('partito', flush=True); "
        f"subprocess.Popen([sys.executable, '-c', {child!r}]); time.sleep(30)"
    )
    started = time.monotonic()
    report = executor().run(workspace, plan(code, timeout_seconds=0.5), tree="t")
    (result,) = report.results
    assert time.monotonic() - started < 10
    assert (result.status, result.exit_code, result.reason) == (
        CommandStatus.TIMED_OUT,
        None,
        "timeout",
    )
    assert "partito" in result.stdout
    time.sleep(2)
    assert not marker.exists()  # anche il figlio è stato terminato


def test_command_not_allowlisted_is_denied_and_never_started(workspace):
    started = []

    def popen(*args, **kwargs):
        started.append(args)
        raise AssertionError("non deve partire")

    report = TestExecutor(popen=popen, environ={}).run(
        workspace,
        TestPlan((("rm", "-rf", "."), ("uv", "run", "python", "-c", "1"))),
        tree="t",
    )
    assert [r.status for r in report.results] == [
        CommandStatus.DENIED,
        CommandStatus.SKIPPED,
    ]
    assert report.results[0].reason == "command_not_allowlisted" and started == []


@pytest.mark.parametrize(
    "argv",
    [
        ("uv", "run", "pytest", "/etc"),
        ("uv", "run", "pytest", "--rootdir=/tmp"),
        ("uv", "run", "pytest", "../fuori"),
        ("uv", "run", "pytest", "a/../../b"),
        ("uv", "run", "pytest", "~/x"),
        ("uv", "run", "pytest", "C:\\x"),
        ("uv", "run", "pytest", "a\nb"),
    ],
)
def test_arguments_pointing_outside_the_workspace_are_denied(argv):
    assert TestExecutor().denial(argv) in (
        "argument_outside_workspace",
        "argument_not_allowed",
    )


def test_default_allowlist_accepts_the_documented_commands():
    ex = TestExecutor()
    assert ex.denial(("uv", "run", "pytest", "-q")) is None
    assert ex.denial(("uv", "run", "ruff", "check", "src", "tests")) is None
    assert ex.denial(("uv", "run", "ruff", "format", "--check", ".")) is None
    assert ex.denial(("uv", "run", "ruff", "format", ".")) == "command_not_allowlisted"
    assert ex.denial(("uv", "pip", "install", "x")) == "command_not_allowlisted"


def test_invalid_cwd_is_refused(tmp_path, workspace):
    plain = tmp_path / "plain"
    plain.mkdir()
    for bad in (plain, tmp_path / "manca", workspace / ".git"):
        with pytest.raises(TestExecutionError, match="invalid_workspace"):
            executor().run(bad, plan("pass"), tree="t")


def test_huge_output_is_truncated_without_blocking(workspace):
    code = "import sys; sys.stdout.write('x' * 500000); sys.stderr.write('e' * 300000)"
    (result,) = (
        executor().run(workspace, plan(code, max_output_bytes=1000), tree="t").results
    )
    assert result.status is CommandStatus.PASSED
    assert len(result.stdout) == 1000 and result.stdout_truncated
    assert len(result.stderr) == 1000 and result.stderr_truncated


def test_small_output_is_not_marked_truncated(workspace):
    (result,) = executor().run(workspace, plan("print('a')"), tree="t").results
    assert not result.stdout_truncated and not result.stderr_truncated


def test_environment_is_rebuilt_from_allowlist_without_secrets(workspace):
    environ = {
        "PATH": os.environ["PATH"],
        "HOME": "/home/x",
        "GITHUB_TOKEN": "segreto",
        "MY_API_KEY": "segreto",
        "ALTRO": "non in lista",
    }
    code = "import os, json; print(json.dumps(sorted(os.environ)))"
    ex = executor(environ=environ)
    leaky = plan(code, env_allowlist=("PATH", "HOME", "GITHUB_TOKEN", "MY_API_KEY"))
    (result,) = ex.run(workspace, leaky, tree="t").results
    assert "GITHUB_TOKEN" not in result.stdout and "MY_API_KEY" not in result.stdout
    assert "ALTRO" not in result.stdout and "segreto" not in result.stdout
    assert '"HOME"' in result.stdout and '"UV_OFFLINE"' in result.stdout
    assert "UV_OFFLINE" not in ex.environment(plan(code, offline=False))


def test_missing_executable_is_infrastructure_error(workspace):
    ex = TestExecutor(
        allowlist=(("non-esiste-davvero",),), environ={"PATH": "/nonexistent"}
    )
    (result,) = ex.run(
        workspace, TestPlan((("non-esiste-davvero",),)), tree="t"
    ).results
    assert result.status is CommandStatus.INFRASTRUCTURE_ERROR
    assert result.reason.startswith("executable_unavailable")


def test_plan_validation():
    with pytest.raises(TestExecutionError, match="empty_plan"):
        TestPlan(())
    with pytest.raises(TestExecutionError, match="empty_plan"):
        TestPlan(((),))
    with pytest.raises(TestExecutionError, match="invalid_limits"):
        TestPlan((("a",),), timeout_seconds=0)


def test_duration_uses_injected_clock(workspace):
    ticks = iter([10.0, 12.5])
    (result,) = (
        executor(clock=lambda: next(ticks))
        .run(workspace, plan("pass"), tree="t")
        .results
    )
    assert result.duration_seconds == 2.5


# ── difetti trovati in revisione ──

TOOL = ("uv", "run", "pytest")


@pytest.mark.parametrize(
    ("argument", "reason"),
    [
        ("--override-ini=cache_dir=/abs", "argument_outside_workspace"),
        ("-o/abs", "argument_outside_workspace"),
        ("--config=cache-dir='/abs'", "argument_outside_workspace"),
        ("-c/abs", "argument_outside_workspace"),
        ("--basetemp=a,~/b", "argument_outside_workspace"),
        ("--rootdir=a/../../b", "argument_outside_workspace"),
        ("@args.txt", "argument_not_allowed"),
        ("--collect-only", "argument_voids_result"),
        ("--co", "argument_voids_result"),
        ("--exit-zero", "argument_voids_result"),
        ("--fix", "argument_voids_result"),
        ("--version", "argument_voids_result"),
    ],
)
def test_arguments_that_leave_the_workspace_or_void_the_result_are_denied(
    argument, reason
):
    assert executor(allowlist=(TOOL,)).denial((*TOOL, argument)) == reason


@pytest.mark.parametrize(
    "argument",
    [
        "-q",
        "tests/test_mod.py::test_f",
        "-k",
        "a or b",
        "--tb=short",
        "-p",
        "no:cacheprovider",
    ],
)
def test_ordinary_arguments_still_pass(argument):
    assert executor(allowlist=(TOOL,)).denial((*TOOL, argument)) is None


def test_background_child_does_not_swallow_output_nor_survive(workspace):
    child = "import time; time.sleep(4); open('figlio-vivo', 'w').close()"
    code = (
        "import subprocess, sys; print('RIGA', flush=True); "
        f"subprocess.Popen([sys.executable, '-c', {child!r}])"
    )
    started = time.monotonic()
    (result,) = executor().run(workspace, plan(code), tree="t").results
    assert time.monotonic() - started < 4  # non aspetta il figlio
    assert result.status is CommandStatus.PASSED and "RIGA" in result.stdout
    time.sleep(4.5)
    assert not (workspace / "figlio-vivo").exists()  # il figlio è stato chiuso
