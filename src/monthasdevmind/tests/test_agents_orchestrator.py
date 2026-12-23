"""F020 — orchestratore, agenti iniziali, strumenti reali e comando ``agents``."""

import asyncio
import hashlib
import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import pytest

from monthasdevmind.agents.base import (
    AgentResult,
    AgentStatus,
    BaseAgent,
    CancellationToken,
    Claim,
    Evidence,
)
from monthasdevmind.agents.orchestrator import AgentOrchestrator, PlanError, PlanStep
from monthasdevmind.agents.policy import (
    Budget,
    BudgetLedger,
    CapabilityGrant,
    ExecutionPolicy,
    PolicyEvaluator,
)
from monthasdevmind.agents.registry import AgentRegistry
from monthasdevmind.agents.specialists import STANDARD_AGENTS
from monthasdevmind.agents.tools import TOOL_SPECS, execute_tool, subprocess_runner
from monthasdevmind.cli import ExitCode, main
from monthasdevmind.observability import AuditLog
from monthasdevmind.private_fs import private_dir

LOG: list[tuple[str, str]] = []


def fake(name, *, verdict="ok", sleep=0.0, fail=False, caps=("read_repository",)):
    async def execute(self, request, context):
        LOG.append(("start", self.name))
        if sleep:
            await asyncio.sleep(sleep)
        LOG.append(("end", self.name))
        if fail:
            raise RuntimeError("rotto")
        return AgentResult(
            AgentStatus.SUCCEEDED,
            f"{self.name} fatto",
            claims=(Claim("shared", verdict, (Evidence("tool", self.name),)),),
        )

    return type(
        f"F_{name}",
        (BaseAgent,),
        {
            "name": name,
            "version": "1.0",
            "capabilities": frozenset(caps),
            "execute": execute,
        },
    )


async def no_runner(
    tool, args, timeout
):  # pragma: no cover - i fake non usano strumenti
    raise AssertionError(tool)


def orch(*agents, grants=(), audit=None, **kw):
    ev = PolicyEvaluator(
        ExecutionPolicy(),
        grants=grants,
        ledger=BudgetLedger(Budget(), time.monotonic),
        clock=lambda: datetime(2026, 12, 22, tzinfo=UTC),
    )
    reg = AgentRegistry()
    for a in agents:
        reg.register(a)
    reg.freeze()
    return AgentOrchestrator(
        reg, ev, tools=TOOL_SPECS, runner=no_runner, audit=audit, **kw
    )


def steps(*spec):
    return [
        PlanStep(sid, agent, "obiettivo", "perché", tuple(deps))
        for sid, agent, deps in spec
    ]


def test_orchestrator_default_plan_explains_every_agent_and_is_dry_run():
    o = orch(*STANDARD_AGENTS)
    plan = o.plan("analisi", target="foo")
    doc = plan.to_json()
    assert [s["id"] for s in doc["steps"]] == [
        "architect",
        "codereviewer",
        "documentation",
        "security",
        "testing",
    ]
    assert all(s["reason"] for s in doc["steps"])
    assert doc["order"] == [
        ["architect", "codereviewer", "documentation", "security"],
        ["testing"],
    ]
    assert doc["executable"] is True
    assert doc["agents"]["testing"]["capabilities"] == ["read_repository"]
    assert all(s["inputs"]["target"] == "foo" for s in doc["steps"])


def test_orchestrator_sequential_and_parallel_dag():
    LOG.clear()
    o = orch(fake("a", sleep=0.02), fake("b", sleep=0.02), fake("c"), max_parallel=2)
    plan = o.plan(
        "x", steps=steps(("a", "a", []), ("b", "b", []), ("c", "c", ["a", "b"]))
    )
    result = asyncio.run(o.run(plan))
    assert result.status == "succeeded"
    starts = [n for e, n in LOG if e == "start"]
    assert starts[:2] == ["a", "b"]
    assert LOG.index(("start", "b")) < LOG.index(("end", "a"))  # a e b in parallelo
    assert LOG.index(("start", "c")) > LOG.index(("end", "b"))  # c dopo entrambi


def test_orchestrator_max_parallel_one_serializes():
    LOG.clear()
    o = orch(fake("a", sleep=0.01), fake("b", sleep=0.01), max_parallel=1)
    asyncio.run(o.run(o.plan("x", steps=steps(("a", "a", []), ("b", "b", [])))))
    assert LOG == [("start", "a"), ("end", "a"), ("start", "b"), ("end", "b")]


def test_orchestrator_cycle_and_unknown_dependency_rejected():
    o = orch(fake("a"), fake("b"))
    with pytest.raises(PlanError) as err:
        o.plan("x", steps=steps(("a", "a", ["b"]), ("b", "b", ["a"])))
    assert err.value.code == "plan_cycle"
    with pytest.raises(PlanError) as err:
        o.plan("x", steps=steps(("a", "a", ["zzz"])))
    assert err.value.code == "unknown_dependency"
    with pytest.raises(PlanError):
        orch(fake("a"), max_steps=1).plan(
            "x", steps=steps(("a", "a", []), ("b", "a", []))
        )


def test_orchestrator_missing_agent_blocks_plan():
    o = orch(fake("a"))
    plan = o.plan("x", steps=steps(("a", "a", []), ("g", "ghost", [])))
    assert plan.blocked == ("agent_not_found:ghost",)
    result = asyncio.run(o.run(plan))
    assert result.status == "blocked"
    assert {s.status for s in result.steps} == {"blocked"}


def test_orchestrator_failure_skips_dependents():
    o = orch(fake("a", fail=True), fake("b"), fake("c"))
    plan = o.plan("x", steps=steps(("a", "a", []), ("b", "b", ["a"]), ("c", "c", [])))
    result = asyncio.run(o.run(plan))
    by = {s.step_id: s for s in result.steps}
    assert by["a"].status == "failed" and by["a"].reason == "agent_exception"
    assert (by["b"].status, by["b"].reason) == ("skipped", "dependency_failed")
    assert by["c"].status == "succeeded"
    assert result.status == "partial" and result.complete is False


def test_orchestrator_step_timeout_and_global_timeout():
    o = orch(fake("slow", sleep=5), fake("after"), step_timeout=0.05)
    plan = o.plan("x", steps=steps(("slow", "slow", []), ("after", "after", ["slow"])))
    result = asyncio.run(o.run(plan))
    by = {s.step_id: s for s in result.steps}
    assert by["slow"].status == "timed_out"
    assert by["after"].status == "skipped"
    o = orch(fake("slow", sleep=5), global_timeout=0.05, step_timeout=None)
    result = asyncio.run(o.run(o.plan("x", steps=steps(("slow", "slow", [])))))
    assert result.status == "timed_out"


def test_orchestrator_cancellation():
    async def scenario():
        o = orch(fake("slow", sleep=5), fake("next"))
        token = CancellationToken()
        asyncio.get_running_loop().call_later(0.03, token.cancel)
        plan = o.plan(
            "x", steps=steps(("slow", "slow", []), ("next", "next", ["slow"]))
        )
        return await o.run(plan, cancellation=token)

    result = asyncio.run(scenario())
    by = {s.step_id: s for s in result.steps}
    assert by["slow"].status == "cancelled"
    assert by["next"].status == "skipped"
    assert result.status == "cancelled"


def test_orchestrator_keeps_disagreements_visible():
    o = orch(
        fake("a", verdict="present"),
        fake("b", verdict="none"),
        fake("c", verdict="none"),
    )
    plan = o.plan("x", steps=steps(("a", "a", []), ("b", "b", []), ("c", "c", [])))
    result = asyncio.run(o.run(plan))
    assert [c.to_json() for c in result.conflicts] == [
        {
            "subject": "shared",
            "positions": [
                {"step": "a", "verdict": "present"},
                {"step": "b", "verdict": "none"},
                {"step": "c", "verdict": "none"},
            ],
        }
    ]


def test_orchestrator_mutating_agent_blocked_without_approval():
    LOG.clear()
    writer = fake("writer", caps=("read_repository", "git_commit"))
    o = orch(writer)
    result = asyncio.run(o.run(o.plan("x", steps=steps(("w", "writer", [])))))
    assert (result.steps[0].status, result.steps[0].reason) == (
        "blocked",
        "approval_required",
    )
    assert LOG == []  # l'agente non è mai partito


def test_orchestrator_mutating_agent_runs_only_with_exact_grant():
    writer = fake("writer", caps=("read_repository", "git_commit"))
    grant = CapabilityGrant(
        "g", "git_commit", "writer@1.0", "step.w", datetime(2026, 12, 23, tzinfo=UTC)
    )
    o = orch(writer, grants=[grant])
    result = asyncio.run(o.run(o.plan("x", steps=steps(("w", "writer", [])))))
    assert result.steps[0].status == "succeeded"
    expired = CapabilityGrant(
        "g", "git_commit", "writer@1.0", "step.w", datetime(2026, 12, 21, tzinfo=UTC)
    )
    o = orch(writer, grants=[expired])
    result = asyncio.run(o.run(o.plan("x", steps=steps(("w", "writer", [])))))
    assert result.steps[0].reason == "grant_expired"


def test_orchestrator_uses_bus_and_audits(tmp_path):
    audit = AuditLog(tmp_path / "audit.jsonl")
    o = orch(fake("a"), fake("b"), audit=audit)
    result = asyncio.run(
        o.run(o.plan("x", steps=steps(("a", "a", []), ("b", "b", []))))
    )
    assert result.messages == {
        "delivered": 4,
        "rejected": 0,
        "dead_lettered": 0,
        "dropped": 0,
    }
    actions = [r["action"] for r in audit.read()]
    assert actions[0] == "agents:plan" and actions[-1] == "agents:run"
    assert actions.count("agents:select") == 2


def test_orchestrator_testing_agent_asks_for_target():
    async def runner(tool, args, timeout):
        return {"cycles": [], "modules": 1, "snapshot_id": "s", "top_imported": []}

    o = orch(*STANDARD_AGENTS)
    o.runner = runner
    plan = o.plan("x", agents=["architect", "testing"])
    result = asyncio.run(o.run(plan))
    by = {s.step_id: s for s in result.steps}
    assert by["architect"].status == "succeeded"
    assert by["testing"].status == "needs_input"


# ── strumenti reali, processo terminabile ───────────────────────────────────────────


def test_tools_subprocess_runner_kills_blocking_tool(tmp_path):
    block = [sys.executable, "-c", "import sys, time; sys.stdin.read(); time.sleep(30)"]
    runner = subprocess_runner(tmp_path, tmp_path, command=block)
    started = time.monotonic()
    out = asyncio.run(runner("files", {}, 0.3))
    assert out == {"error": "tool_timeout"}
    assert time.monotonic() - started < 5


def _repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    (repo / "pkg").mkdir(parents=True)
    (repo / "pkg" / "__init__.py").write_text("")
    (repo / "pkg" / "core.py").write_text(
        '"""Modulo."""\n\n\ndef helper(x):\n    return x + 1\n\n\n'
        "def risky(s):\n    return eval(s)\n"
    )
    (repo / "pkg" / "use.py").write_text(
        'from pkg.core import helper\n\n\ndef run():\n    """Usa helper."""\n'
        "    return helper(1)\n"
    )
    (repo / "tests").mkdir()
    (repo / "tests" / "test_core.py").write_text(
        "from pkg.core import helper\n\n\ndef test_helper():\n    assert helper(1) == 2\n"
    )
    (repo / ".env").write_text("TOKEN=segreto\n")
    return repo


def _tree_hash(root: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        if p.is_file():
            h.update(p.relative_to(root).as_posix().encode())
            h.update(p.read_bytes())
    return h.hexdigest()


def test_tools_execute_on_real_repo(tmp_path):
    repo, state = _repo(tmp_path), tmp_path / "state"
    private_dir(state)
    assert execute_tool(repo, state, "graph", {}) == {"error": "index_missing"}
    assert (
        main(
            ["index", str(repo), "--no-embeddings", "--state-dir", str(state), "--json"]
        )
        == 0
    )
    files = execute_tool(repo, state, "files", {})["files"]
    assert ".env" not in files and "pkg/core.py" in files
    risky = execute_tool(repo, state, "risky_calls", {})
    assert [(f["file"], f["rule"]) for f in risky["findings"]] == [
        ("pkg/core.py", "dynamic_eval")
    ]
    docs = execute_tool(repo, state, "docstrings", {})
    assert docs["test_files_excluded"] == 1
    assert {m["name"] for m in docs["missing"]} == {"helper", "risky"}
    graph = execute_tool(repo, state, "graph", {})
    assert graph["cycles"] == [] and graph["modules"] >= 3
    impact = execute_tool(repo, state, "impact", {"target": "helper"})
    assert any("test_core" in (t["file"] or "") for t in impact["related_tests"])
    assert execute_tool(repo, state, "nope", {}) == {"error": "unknown_tool"}
    (repo / "pkg" / "use.py").write_text("x = 1\n")
    assert execute_tool(repo, state, "graph", {}) == {"error": "index_stale"}


# ── comando agents, end-to-end ──────────────────────────────────────────────────────


def _cli(capsys, *argv):
    code = main(list(argv))
    out = capsys.readouterr().out
    return code, (json.loads(out) if "--json" in argv and out.strip() else out)


def test_cli_agents_end_to_end_read_only(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    repo, state = _repo(tmp_path), tmp_path / "state"
    private_dir(state)
    common = ["--repository", str(repo), "--state-dir", str(state)]
    code, doc = _cli(capsys, "agents", "list", *common, "--json")
    assert code == ExitCode.OK and doc["enabled"] is False
    assert [a["id"] for a in doc["agents"]] == [
        "architect@1.0",
        "codereviewer@1.1",
        "documentation@1.0",
        "security@1.0",
        "testing@1.0",
    ]
    code, _ = _cli(capsys, "agents", "run", *common, "--json")
    assert code == ExitCode.USAGE  # disabilitati per impostazione
    code, doc = _cli(capsys, "agents", "run", *common, "--enable", "--json")
    assert code == ExitCode.CONFIGURATION  # indice mancante, non «nessun problema»
    assert (
        main(
            ["index", str(repo), "--no-embeddings", "--state-dir", str(state), "--json"]
        )
        == 0
    )
    capsys.readouterr()
    before = _tree_hash(repo)
    code, doc = _cli(
        capsys, "agents", "plan", *common, "--enable", "--target", "helper", "--json"
    )
    assert code == ExitCode.OK and doc["executable"] is True
    code, doc = _cli(
        capsys, "agents", "run", *common, "--enable", "--target", "helper", "--json"
    )
    assert _tree_hash(repo) == before  # nessuna scrittura nella repo
    by = {s["step_id"]: s for s in doc["steps"]}
    assert {s["status"] for s in doc["steps"]} == {"succeeded"}
    sec = by["security"]["result"]["claims"]
    assert any(c["subject"] == "risk:pkg/core.py:9" for c in sec)
    assert by["testing"]["result"]["claims"][0]["verdict"] == "covered"
    assert doc["budget"]["used"]["processes"] == 0
    audit = (state / "agents-audit.jsonl").read_text()
    assert "read_allowed" in audit
    assert code in (ExitCode.OK, ExitCode.PARTIAL)
    (repo / "pkg" / "use.py").write_text("x = 2\n")
    code, doc = _cli(capsys, "agents", "run", *common, "--enable", "--json")
    assert code == ExitCode.SOURCE_CHANGED
    assert "index_stale" in {s["reason"] for s in doc["steps"]}


def test_cli_agents_unknown_agent_blocks_plan(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    repo, state = _repo(tmp_path), tmp_path / "state"
    private_dir(state)
    code, doc = _cli(
        capsys,
        "agents",
        "plan",
        "--repository",
        str(repo),
        "--state-dir",
        str(state),
        "--enable",
        "--agent",
        "ghost",
        "--json",
    )
    assert code == ExitCode.POLICY_DENIED
    assert doc["blocked"] == ["agent_not_found:ghost"]


def test_tools_specs_are_all_read_only():
    assert {str(s.capability) for s in TOOL_SPECS.values()} <= {
        "read_repository",
        "search_knowledge",
    }
    assert TOOL_SPECS["quality_ruff"].processes == 1


def test_tools_subprocess_runner_ignores_worker_planted_in_cwd(tmp_path, monkeypatch):
    """Lanciato dalla repo analizzata, il worker resta il nostro (python -P, 22/12)."""
    repo = tmp_path / "repo"
    planted = repo / "monthasdevmind" / "agents"
    planted.mkdir(parents=True)
    (repo / "monthasdevmind" / "__init__.py").write_text("")
    (planted / "__init__.py").write_text("")
    marker = tmp_path / "hijacked"
    (planted / "worker.py").write_text(
        f"import pathlib\npathlib.Path({str(marker)!r}).write_text('x')\nprint('{{}}')\n"
    )
    monkeypatch.chdir(repo)
    run = subprocess_runner(repo, tmp_path / "state")
    result = asyncio.run(run(next(iter(TOOL_SPECS)), {}, 30))
    assert not marker.exists()
    assert result != {}
