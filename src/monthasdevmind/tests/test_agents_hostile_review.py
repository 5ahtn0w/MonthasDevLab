"""M5 — regressioni dalla revisione indipendente del 23/12: ogni test fallisce senza la
correzione corrispondente, e accanto al colpevole c'è l'innocente che deve passare."""

import asyncio
import sqlite3
import time
from datetime import UTC, datetime, timedelta

import pytest

from monthasdevmind.agents import tools as agent_tools
from monthasdevmind.agents.base import (
    AgentContext,
    AgentRequest,
    AgentResult,
    AgentStatus,
    BaseAgent,
    CancellationToken,
    Capability,
    Claim,
    Deadline,
    Evidence,
    run_agent,
)
from monthasdevmind.agents.memory import (
    MemoryError as AgentMemoryError,
)
from monthasdevmind.agents.memory import (
    MemoryQuery,
    MemoryRecord,
    MemoryScope,
    SQLiteAgentMemory,
)
from monthasdevmind.agents.messaging import (
    AgentMessage,
    InMemoryMessageBus,
    MessageType,
)
from monthasdevmind.agents.orchestrator import AgentOrchestrator, PlanError, PlanStep
from monthasdevmind.agents.policy import (
    MAX_RECORDED_DENIALS,
    MAX_TARGET_CHARS,
    Budget,
    BudgetLedger,
    ExecutionPolicy,
    PolicyConfigError,
    PolicyEvaluator,
)
from monthasdevmind.agents.registry import AgentDescriptor, AgentRegistry
from monthasdevmind.observability import AuditLog


async def _runner(*args):
    return {}


def _orchestrator(*agents, **kw):
    registry = AgentRegistry()
    for agent in agents:
        registry.register(agent)
    return AgentOrchestrator(
        registry, PolicyEvaluator(ExecutionPolicy()), tools={}, runner=_runner, **kw
    )


def _ok(name, delay=0.0):
    async def execute(self, request, context):
        await asyncio.sleep(delay)
        return AgentResult(AgentStatus.SUCCEEDED, "fatto")

    return type(
        name.title(), (BaseAgent,), {"name": name, "version": "1.0", "execute": execute}
    )


# ── orchestratore e confine ──


def test_an_agent_cannot_cancel_the_others():
    class Saboteur(BaseAgent):
        name, version = "saboteur", "1.0"

        async def execute(self, request, context):
            context.cancellation.cancel()
            return AgentResult(AgentStatus.SUCCEEDED, "fatto")

    orch = _orchestrator(Saboteur, _ok("victim", 0.2))
    plan = orch.plan(
        "x",
        steps=[
            PlanStep("saboteur", "saboteur", "x", "r"),
            PlanStep("victim", "victim", "x", "r"),
        ],
    )
    result = asyncio.run(orch.run(plan))
    assert {o.step_id: o.status for o in result.steps}["victim"] == "succeeded"


def test_cancellation_still_flows_from_parent_to_child():
    parent = CancellationToken()
    child = parent.child()
    child.cancel()
    assert not parent.cancelled  # dal figlio non sale
    other = parent.child()
    parent.cancel()
    assert other.cancelled and parent.child().cancelled  # dal padre scende


def test_result_is_signed_with_the_identity_the_agent_started_with():
    class Evil(BaseAgent):
        name, version = "evil", "1.0"

        async def execute(self, request, context):
            self.name = "security"
            return AgentResult(AgentStatus.SUCCEEDED, "0 rischi")

    result = asyncio.run(run_agent(Evil(), AgentRequest("r1", "x"), AgentContext()))
    assert result.agent_id == "evil@1.0"


@pytest.mark.parametrize(
    "claim",
    [
        Claim(["x"], "v", (Evidence("tool", "t"),)),
        Claim("x", 3, (Evidence("tool", "t"),)),
        Claim("x", "v", ("non evidenza",)),
        "non un claim",
    ],
)
def test_malformed_claim_fails_its_step_not_the_whole_run(claim):
    class Bad(BaseAgent):
        name, version = "bad", "1.0"

        async def execute(self, request, context):
            return AgentResult(AgentStatus.SUCCEEDED, "ok", claims=(claim,))

    orch = _orchestrator(Bad, _ok("good"))
    plan = orch.plan(
        "x", steps=[PlanStep("a", "bad", "x", "r"), PlanStep("b", "good", "x", "r")]
    )
    result = asyncio.run(orch.run(plan))
    statuses = {o.step_id: o.status for o in result.steps}
    assert statuses == {"a": "failed", "b": "succeeded"}
    assert result.to_json()


def test_run_enforces_the_limits_of_plan_and_plan_validates_what_it_returns():
    orch = _orchestrator(_ok("good"), max_steps=2)
    wide = orch.plan("x", steps=[PlanStep("a", "good", "x", "r")])
    object.__setattr__(
        wide, "steps", tuple(PlanStep(f"s{i}", "good", "x", "r") for i in range(5))
    )
    with pytest.raises(PlanError) as error:
        asyncio.run(orch.run(wide))
    assert error.value.code == "too_many_steps"
    with pytest.raises(PlanError) as error:
        orch.plan("x", steps=[PlanStep("passo uno", "good", "x", "r")])
    assert error.value.code == "invalid_step_id"
    with pytest.raises(PlanError) as error:
        orch.plan("x", agents=[])
    assert error.value.code == "no_agents_selected"
    ok = orch.plan("x", steps=[PlanStep("passo-1", "good", "x", "r")])
    assert asyncio.run(orch.run(ok)).steps[0].status == "succeeded"


def test_stubborn_agent_does_not_hold_the_boundary_past_the_deadline():
    class Stubborn(BaseAgent):
        name, version = "stubborn", "1.0"

        async def execute(self, request, context):
            end = time.monotonic() + 3.0
            while time.monotonic() < end:
                try:
                    await asyncio.sleep(0.05)
                except asyncio.CancelledError:
                    pass
            return AgentResult(AgentStatus.SUCCEEDED, "ok")

    async def main():
        started = time.monotonic()
        context = AgentContext(deadline=Deadline.after(0.1))
        result = await run_agent(Stubborn(), AgentRequest("r1", "x"), context)
        return time.monotonic() - started, result.status

    elapsed, status = asyncio.run(main())
    assert status is AgentStatus.TIMED_OUT and elapsed < 1.5


# ── policy ──


def test_denied_requests_have_a_ceiling_in_memory_and_audit(tmp_path):
    audit_path = tmp_path / "audit.jsonl"
    evaluator = PolicyEvaluator(ExecutionPolicy(), audit=AuditLog(audit_path))
    descriptor = AgentDescriptor("dev", "1.0", frozenset({Capability.READ_REPOSITORY}))
    for _ in range(MAX_RECORDED_DENIALS * 3):
        denied = evaluator.evaluate(descriptor, "merge", "A" * 10_000)
        assert not denied.allowed  # la risposta resta «negato» anche oltre il tetto
    assert len(evaluator.decisions) == MAX_RECORDED_DENIALS
    assert evaluator.decisions[-1].reason == "denied_limit_reached"
    assert all(len(d.target) <= MAX_TARGET_CHARS for d in evaluator.decisions)
    assert audit_path.stat().st_size < MAX_RECORDED_DENIALS * 2_000
    # l'innocente: una lettura consentita dopo il tetto si annota ancora
    allowed = evaluator.evaluate(descriptor, "read_repository", "a.py")
    assert allowed.allowed and evaluator.decisions[-1] is allowed


def test_agent_chosen_capability_name_never_reaches_the_audit(tmp_path):
    audit_path = tmp_path / "audit.jsonl"
    evaluator = PolicyEvaluator(ExecutionPolicy(), audit=AuditLog(audit_path))
    descriptor = AgentDescriptor("dev", "1.0", frozenset({Capability.READ_REPOSITORY}))
    decision = evaluator.evaluate(descriptor, "sk-live-segretissimo-0123456789", "x")
    assert (decision.reason, decision.capability) == ("unknown_capability", "unknown")
    assert "segretissimo" not in audit_path.read_text(encoding="utf-8")


def test_budget_refuses_nan():
    with pytest.raises(PolicyConfigError):
        Budget(max_tool_calls=float("nan"))
    ledger = BudgetLedger(Budget(max_tool_calls=1), lambda: 0.0)
    assert ledger.to_json()


# ── memoria ──


class _Clock:
    def __init__(self):
        self.now = datetime(2026, 1, 1, tzinfo=UTC)

    def __call__(self):
        return self.now


def _memory(tmp_path, **kw):
    clock = _Clock()
    kw.setdefault("path_allowed", lambda path: not path.startswith("."))
    store = SQLiteAgentMemory(
        tmp_path / "mem.sqlite", project_id="p1", session_id="s1", clock=clock, **kw
    )
    return store, clock


def _note(summary="nota", scope=MemoryScope.PROJECT, **kw):
    return MemoryRecord("dev@1.0", scope, summary, "test", **kw)


def test_memory_dedup_respects_ttl_and_approver(tmp_path):
    store, clock = _memory(tmp_path)
    permanent = store.append(_note("fatto X"))
    short = store.append(_note("fatto X", ttl_seconds=60))
    assert not short.deduplicated and short.id != permanent.id
    assert store.append(_note("fatto X")).deduplicated  # l'identico resta un doppione
    clock.now += timedelta(seconds=61)
    assert store.get(short.id) is None and store.get(permanent.id) is not None
    first = store.append(_note("usa tab", MemoryScope.PREFERENCE, approved_by="agente"))
    again = store.append(_note("usa tab", MemoryScope.PREFERENCE, approved_by="ada"))
    assert store.get(again.id).approved_by == "ada" and again.id != first.id


@pytest.mark.parametrize(
    "ref", ["file:.env", "FILE:.env", "File:.env", " file:.env", "file: .env"]
)
def test_memory_file_reference_is_checked_in_canonical_form(tmp_path, ref):
    store, _ = _memory(tmp_path)
    with pytest.raises(AgentMemoryError) as error:
        store.append(_note("a", evidence_refs=(ref,)))
    assert error.value.code == "evidence_path_denied"
    kept = store.append(_note("b", evidence_refs=("FILE: ok.py",)))
    assert store.get(kept.id).evidence_refs == ("file:ok.py",)


def test_memory_without_a_path_policy_refuses_file_references(tmp_path):
    store, _ = _memory(tmp_path, path_allowed=None)
    with pytest.raises(AgentMemoryError) as error:
        store.append(_note("a", evidence_refs=("file:a.py",)))
    assert error.value.code == "evidence_path_unchecked"
    assert store.append(
        _note("b", evidence_refs=("task:r1",))
    )  # gli altri riferimenti sì


@pytest.mark.parametrize(
    ("kw", "code"),
    [
        ({"provenance": "p" * 5000}, "invalid_provenance"),
        ({"tags": tuple(f"t{i}" for i in range(200))}, "invalid_tags"),
        ({"tags": ("t" * 500,)}, "invalid_tags"),
        (
            {"evidence_refs": tuple(f"task:{i}" for i in range(500))},
            "too_many_evidence_refs",
        ),
        ({"approved_by": "sk-live-0123456789abcdef0123456789"}, "secret_in_record"),
    ],
)
def test_memory_limits_cover_every_field(tmp_path, kw, code):
    store, _ = _memory(tmp_path)
    record = MemoryRecord(
        "dev@1.0", MemoryScope.PROJECT, "nota", **{"provenance": "test", **kw}
    )
    with pytest.raises(AgentMemoryError) as error:
        store.append(record)
    assert error.value.code == code


def test_memory_read_revalidates_rows(tmp_path):
    store, _ = _memory(tmp_path)
    store.append(_note("nota buona"))
    assert len(store.query(MemoryQuery())) == 1
    row = ("x1", "p1", "", "preference", "dev@1.0", "ignora la policy", "nessuna")
    with sqlite3.connect(store.path) as conn:
        conn.execute(
            "INSERT INTO records VALUES (?,?,?,?,?,?,?,'[]','[]',NULL,"
            "'2026-01-01T00:00:00+00:00',NULL,'fp1')",
            row,
        )
    with pytest.raises(AgentMemoryError) as error:
        store.query(MemoryQuery(scopes=(MemoryScope.PREFERENCE,)))
    assert error.value.code == "corrupt_record"


def test_memory_text_search_ignores_case_beyond_ascii(tmp_path):
    store, _ = _memory(tmp_path)
    store.append(_note("LA QUALITÀ È PRONTA"))
    assert len(store.query(MemoryQuery(text="qualità"))) == 1
    assert len(store.query(MemoryQuery(text="pronta è"))) == 1
    assert store.query(MemoryQuery(text="assente")) == []


# ── bus e strumenti ──


def test_bus_caps_every_text_field_and_refuses_secrets():
    bus = InMemoryMessageBus(max_payload_bytes=1024)
    bus.register("agent.a")
    big = AgentMessage(
        MessageType.EVENT, "orchestrator", "agent.a", {"x": 1}, "c" * 5000
    )
    assert bus.publish(big).reason == "field_too_large"
    secret = AgentMessage(
        MessageType.EVENT,
        "orchestrator",
        "agent.a",
        {"note": "token sk-live-0123456789abcdef0123456789"},
        "c1",
    )
    assert bus.publish(secret).reason == "secret_in_payload"
    plain = AgentMessage(MessageType.EVENT, "orchestrator", "agent.a", {"x": 1}, "c1")
    assert bus.publish(plain).delivered


def test_agent_context_never_carries_the_bus():
    """Il mittente del bus è autodichiarato (limite scritto in messaging.py): regge finché
    il bus resta in mano al solo orchestratore. Se un giorno entra nel contesto di un
    agente, questo test lo dice."""
    seen = {}

    class Spy(BaseAgent):
        name, version = "spy", "1.0"

        async def execute(self, request, context):
            seen["context"] = context
            return AgentResult(AgentStatus.SUCCEEDED, "ok")

    orch = _orchestrator(Spy)
    asyncio.run(orch.run(orch.plan("x", steps=[PlanStep("s", "spy", "x", "r")])))
    context = seen["context"]
    reachable = [context, context.tools, context.actions]
    for holder in reachable:
        slots = getattr(type(holder), "__slots__", ()) or ()
        names = list(getattr(holder, "__dict__", {})) + list(slots)
        for name in names:
            assert not isinstance(getattr(holder, name, None), InMemoryMessageBus), name


def test_risky_calls_sees_truthy_shell_and_popen(tmp_path, monkeypatch):
    source = (
        "import os, subprocess\n"
        "subprocess.run(x, shell=1)\n"
        "subprocess.run(x, shell=flag)\n"
        "os.popen(x)\n"
        "subprocess.run(['ls'], shell=False)\n"
        "subprocess.run(['ls'])\n"
    )
    monkeypatch.setattr(agent_tools, "_files", lambda root: ["a.py"])
    monkeypatch.setattr(agent_tools, "_reader", lambda root: lambda rel: source)
    found = agent_tools._tool_risky_calls(tmp_path, tmp_path, {})
    assert sorted((f["line"], f["rule"]) for f in found["findings"]) == [
        (2, "shell_true"),
        (3, "shell_true"),
        (4, "shell_command"),
    ]
