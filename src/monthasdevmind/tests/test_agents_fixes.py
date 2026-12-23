"""M5 — regressioni trovate in revisione: dati indisponibili, eccezioni al confine,
dedup su scaduti, rami protetti, tipi e ricevute del bus."""

import asyncio
import time
from datetime import UTC, datetime, timedelta

import pytest

from monthasdevmind.agents.base import (
    AgentContext,
    AgentRequest,
    AgentResult,
    AgentStatus,
    BaseAgent,
    Claim,
    Evidence,
    run_agent,
)
from monthasdevmind.agents.memory import (
    MemoryQuery,
    MemoryRecord,
    MemoryScope,
    SQLiteAgentMemory,
)
from monthasdevmind.agents.orchestrator import AgentOrchestrator, PlanStep
from monthasdevmind.agents.policy import (
    Budget,
    BudgetLedger,
    CapabilityGrant,
    Effect,
    ExecutionPolicy,
    PolicyEvaluator,
)
from monthasdevmind.agents.registry import AgentDescriptor, AgentRegistry
from monthasdevmind.agents.specialists import (
    CodeReviewerAgent,
    DocumentationAgent,
    SecurityAgent,
    TestingAgent,
)
from monthasdevmind.agents.tools import TOOL_SPECS

NOW = datetime(2026, 12, 22, tzinfo=UTC)


def _ctx(data_by_tool):
    class Tools:
        async def call(self, tool, args):
            return data_by_tool[tool]

        def names(self):
            return tuple(data_by_tool)

    return AgentContext(tools=Tools())


def _run(agent, inputs=None, tools=None):
    req = AgentRequest("r1", "analizza", inputs or {})
    return asyncio.run(run_agent(agent, req, _ctx(tools)))


IMPACT_UNAVAILABLE = {
    "related_tests": [],
    "documentation": [],
    "confirmed_impacts": [],
    "potential_impacts": [],
    "truncated": True,
    "unavailable": ["documentation", "related_tests_search"],
}


def test_fix_documentation_no_none_verdict_when_impact_unavailable():
    docs = {
        "public_definitions": 2,
        "missing": [],
        "missing_total": 0,
        "unreadable": [],
    }
    r = _run(
        DocumentationAgent(),
        {"target": "x"},
        {"docstrings": docs, "impact": IMPACT_UNAVAILABLE},
    )
    assert all(c.subject != "docs_for:x" or c.verdict == "unknown" for c in r.claims)
    assert not r.complete
    assert any(d.code == "impact_unavailable_documentation" for d in r.diagnostics)


def test_fix_testing_unknown_not_not_covered_when_search_unavailable():
    r = _run(TestingAgent(), {"target": "x"}, {"impact": IMPACT_UNAVAILABLE})
    assert r.claims[0].verdict == "unknown"
    assert not r.complete


def test_fix_security_reports_unreadable_files_as_incomplete():
    data = {
        "python_files_scanned": 1,
        "findings": [],
        "total": 0,
        "unreadable": ["broken.py"],
        "not_covered": ["non_python"],
    }
    r = _run(SecurityAgent(), tools={"risky_calls": data})
    assert not r.complete
    assert any(d.code == "unreadable_file" for d in r.diagnostics)


def test_fix_codereviewer_truncated_is_incomplete_without_cycle_claim():
    data = {
        "findings": [],
        "findings_truncated": True,
        "tools": [{"name": "graph", "status": "ok"}, {"name": "ast", "status": "ok"}],
        "counts": {"total": 900},
        "complete": True,
    }
    r = _run(CodeReviewerAgent(), tools={"quality": data})
    assert not r.complete
    assert all(c.subject != "module_cycles" for c in r.claims)


def test_fix_evidence_with_and_without_line_sorts_without_error():
    class A(BaseAgent):
        name = "a"
        version = "1"

        async def execute(self, request, context):
            ev = (Evidence("file", "x.py", None), Evidence("file", "x.py", 3))
            return AgentResult(
                AgentStatus.SUCCEEDED, "ok", claims=(Claim("s", "v", ev),), evidence=ev
            )

    r = asyncio.run(run_agent(A(), AgentRequest("r1", "o"), AgentContext()))
    assert r.status is AgentStatus.SUCCEEDED
    r.to_json()


def test_fix_request_with_none_inputs_is_validation_failure():
    class A(BaseAgent):
        name = "a"
        version = "1"

        async def execute(self, request, context):  # pragma: no cover
            raise AssertionError

    r = asyncio.run(run_agent(A(), AgentRequest("r1", "o", None), AgentContext()))  # type: ignore[arg-type]
    assert r.status is AgentStatus.FAILED and r.diagnostics[0].code == "invalid_inputs"


def test_fix_factory_failure_is_a_failed_step_not_a_crash():
    class Ok(BaseAgent):
        name = "ok"
        version = "1"

        async def execute(self, request, context):
            return AgentResult(AgentStatus.SUCCEEDED, "ok")

    class Broken(BaseAgent):
        name = "broken"
        version = "1"

        async def execute(self, request, context):  # pragma: no cover
            raise AssertionError

    def boom():
        raise RuntimeError("factory rotta")

    reg = AgentRegistry()
    reg.register(Ok)
    reg.register(Broken, factory=boom)
    ev = PolicyEvaluator(
        ExecutionPolicy(), ledger=BudgetLedger(Budget(), time.monotonic)
    )

    async def runner(*a):  # pragma: no cover
        raise AssertionError

    o = AgentOrchestrator(reg, ev, tools=TOOL_SPECS, runner=runner)
    steps = [
        PlanStep("b", "broken", "o", "r"),
        PlanStep("c", "ok", "o", "r", ("b",)),
        PlanStep("d", "ok", "o", "r"),
    ]
    result = asyncio.run(o.run(o.plan("x", steps=steps)))
    by = {s.step_id: s for s in result.steps}
    assert (by["b"].status, by["b"].reason) == ("failed", "step_setup_failed")
    assert by["c"].status == "skipped" and by["d"].status == "succeeded"


def test_fix_dedup_does_not_swallow_expired_copy(tmp_path):
    clock = [NOW]
    mem = SQLiteAgentMemory(
        tmp_path / "m.sqlite", project_id="p", session_id="s", clock=lambda: clock[0]
    )
    rec = MemoryRecord("a@1", MemoryScope.PROJECT, "nota", "task:1", ttl_seconds=60)
    mem.append(rec)
    clock[0] += timedelta(seconds=61)
    again = mem.append(rec)
    assert again.deduplicated is False
    assert mem.get(again.id) is not None
    assert len(mem.query(MemoryQuery())) == 1


@pytest.mark.parametrize(
    "target", ["HEAD:main", "feature/x:main", "+main", "-f", "a b", ""]
)
def test_fix_push_target_must_be_a_plain_branch_name(target):
    d = AgentDescriptor("w", "1.0", frozenset({"git_push", "git_commit"}))
    grants = [
        CapabilityGrant("g", cap, "w@1.0", target, NOW + timedelta(hours=1))
        for cap in ("git_push", "git_commit")
    ]
    ev = PolicyEvaluator(ExecutionPolicy(), grants=grants, clock=lambda: NOW)
    for cap in ("git_push", "git_commit"):
        decision = ev.evaluate(d, cap, target)
        assert decision.effect is Effect.DENY
        assert decision.reason in ("invalid_target", "hard_deny")


def test_fix_needs_input_travels_as_needs_input_message():
    o_reg = AgentRegistry()
    o_reg.register(TestingAgent)
    ev = PolicyEvaluator(
        ExecutionPolicy(), ledger=BudgetLedger(Budget(), time.monotonic)
    )

    async def runner(*a):  # pragma: no cover
        raise AssertionError

    o = AgentOrchestrator(o_reg, ev, tools=TOOL_SPECS, runner=runner)
    seen = []
    publish = o.bus.publish

    def spy(message):
        seen.append(str(message.type))
        return publish(message)

    o.bus.publish = spy  # type: ignore[method-assign]
    asyncio.run(o.run(o.plan("x", agents=["testing"])))
    assert seen == ["request", "needs_input"]


def test_fix_undelivered_request_fails_the_step():
    class Ok(BaseAgent):
        name = "ok"
        version = "1"

        async def execute(self, request, context):  # pragma: no cover
            raise AssertionError

    reg = AgentRegistry()
    reg.register(Ok)
    ev = PolicyEvaluator(
        ExecutionPolicy(), ledger=BudgetLedger(Budget(), time.monotonic)
    )

    async def runner(*a):  # pragma: no cover
        raise AssertionError

    from monthasdevmind.agents.messaging import InMemoryMessageBus

    o = AgentOrchestrator(
        reg,
        ev,
        tools=TOOL_SPECS,
        runner=runner,
        bus=InMemoryMessageBus(max_payload_bytes=10),
    )
    result = asyncio.run(
        o.run(o.plan("x", steps=[PlanStep("s", "ok", "obiettivo lungo", "r")]))
    )
    assert result.steps[0].status == "failed"
    assert result.steps[0].reason.startswith("bus_")
