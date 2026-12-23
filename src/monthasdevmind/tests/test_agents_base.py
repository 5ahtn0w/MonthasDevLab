"""F018 — agente base: confine, stati, validazione, contesto read-only, evidenza."""

import asyncio
import json
from datetime import UTC, datetime

import pytest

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
    NoActions,
    NoTools,
    RequestValidationError,
    run_agent,
)

FIXED = datetime(2026, 12, 22, 10, 0, tzinfo=UTC)


def ctx(**kw) -> AgentContext:
    return AgentContext(clock=lambda: FIXED, **kw)


def req(**kw) -> AgentRequest:
    base = {"id": "r1", "objective": "analizza", "correlation_id": "c-1"}
    base.update(kw)
    return AgentRequest(**base)


class Echo(BaseAgent):
    name = "Echo"
    version = "1.2"
    capabilities = frozenset({"read_repository"})

    def __init__(self, behaviour="ok"):
        self.behaviour = behaviour
        self.calls = 0

    async def execute(self, request, context):
        self.calls += 1
        b = self.behaviour
        if b == "boom":
            raise RuntimeError("token=sk-abcdefghijklmnopqrstu rotto")
        if b == "own_timeout":
            raise TimeoutError("timeout interno dell'agente")
        if b == "sleep":
            await asyncio.sleep(10)
        if b == "cooperative":
            while True:
                context.cancellation.raise_if_cancelled()
                await asyncio.sleep(0.001)
        if b == "bad":
            return {"status": "succeeded"}
        claim_ev = () if b == "no_evidence" else (Evidence("file", "a.py", 3),)
        return AgentResult(
            AgentStatus.SUCCEEDED,
            "fatto",
            claims=(Claim("a.py", "ok", claim_ev),),
            evidence=(Evidence("file", "b.py"), Evidence("file", "a.py")),
        )


def run(agent, request=None, context=None):
    return asyncio.run(run_agent(agent, request or req(), context or ctx()))


def test_base_agent_success_is_stamped_and_sorted():
    result = run(Echo())
    assert result.status is AgentStatus.SUCCEEDED
    assert result.complete is True
    assert result.agent_id == "echo@1.2"
    assert result.started_at == FIXED and result.completed_at == FIXED
    assert [e.ref for e in result.evidence] == ["a.py", "b.py"]
    doc = result.to_json()
    assert doc["schema_version"] == 1
    assert doc["started_at"] == "2026-12-22T10:00:00.000Z"
    json.dumps(doc, allow_nan=False)


def test_base_agent_exception_becomes_typed_diagnostic_without_secret():
    result = run(Echo("boom"))
    assert result.status is AgentStatus.FAILED
    assert result.complete is False
    diag = result.diagnostics[0]
    assert diag.code == "agent_exception"
    assert diag.correlation_id == "c-1"
    assert "sk-abcdef" not in json.dumps(result.to_json())
    assert "RuntimeError" in diag.detail


def test_base_agent_timeout_raised_by_agent_is_failure_not_timed_out():
    result = run(Echo("own_timeout"))
    assert result.status is AgentStatus.FAILED
    assert result.diagnostics[0].code == "agent_exception"


def test_base_agent_deadline_gives_timed_out():
    async def scenario():
        context = ctx(deadline=Deadline.after(0.02))
        return await run_agent(Echo("sleep"), req(), context)

    result = asyncio.run(scenario())
    assert result.status is AgentStatus.TIMED_OUT
    assert result.diagnostics[0].code == "deadline_exceeded"
    assert result.complete is False


def test_base_agent_cooperative_cancel_is_cancelled_not_failed():
    async def scenario():
        token = CancellationToken()
        loop = asyncio.get_running_loop()
        loop.call_later(0.01, token.cancel)
        return await run_agent(Echo("cooperative"), req(), ctx(cancellation=token))

    result = asyncio.run(scenario())
    assert result.status is AgentStatus.CANCELLED


def test_base_agent_already_cancelled_token_never_executes():
    token = CancellationToken()
    token.cancel()
    agent = Echo()
    result = run(agent, context=ctx(cancellation=token))
    assert result.status is AgentStatus.CANCELLED
    assert agent.calls == 0


def test_base_agent_outer_cancellation_propagates():
    async def scenario():
        task = asyncio.ensure_future(run_agent(Echo("sleep"), req(), ctx()))
        await asyncio.sleep(0.01)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("kw", "code"),
    [
        ({"id": ""}, "invalid_request_id"),
        ({"id": "a b"}, "invalid_request_id"),
        ({"objective": "   "}, "invalid_objective"),
        ({"inputs": {"x": float("nan")}}, "invalid_inputs"),
        ({"inputs": {1: "chiave non stringa"}}, "invalid_inputs"),
        ({"inputs": {"x": object()}}, "invalid_inputs"),
        ({"inputs": {"x": "a" * 70_000}}, "too_large_inputs"),
        ({"correlation_id": "no spaces allowed"}, "invalid_correlation_id"),
    ],
)
def test_base_agent_invalid_request_is_rejected_before_execute(kw, code):
    agent = Echo()
    result = run(agent, req(**kw))
    assert result.status is AgentStatus.FAILED
    assert result.diagnostics[0].code == code
    assert agent.calls == 0


def test_base_agent_result_of_wrong_type_is_failure():
    result = run(Echo("bad"))
    assert result.status is AgentStatus.FAILED
    assert result.diagnostics[0].code == "invalid_result"


def test_base_agent_claim_without_evidence_is_rejected_when_required():
    result = run(Echo("no_evidence"))
    assert result.status is AgentStatus.FAILED
    assert result.diagnostics[0].code == "claim_without_evidence"


def test_base_agent_claim_without_evidence_allowed_when_not_required():
    result = run(Echo("no_evidence"), req(constraints={"require_evidence": False}))
    assert result.status is AgentStatus.SUCCEEDED


def test_base_agent_request_is_frozen_copy():
    inputs = {"files": ["a.py"]}
    request = req(inputs=inputs).validated()
    inputs["files"].append("b.py")
    assert request.inputs["files"] == ["a.py"]
    with pytest.raises(TypeError):
        request.inputs["x"] = 1  # type: ignore[index]


def test_base_agent_context_is_read_only_and_has_no_actions():
    context = ctx(settings={"top_k": 5})
    with pytest.raises(TypeError):
        context.settings["top_k"] = 9  # type: ignore[index]
    with pytest.raises(AttributeError):
        context.tools = None  # type: ignore[misc]
    assert isinstance(context.tools, NoTools) and context.tools.names() == ()
    assert isinstance(context.actions, NoActions)
    with pytest.raises(PermissionError):
        asyncio.run(context.actions.request("git_commit", "x"))
    with pytest.raises(LookupError):
        asyncio.run(context.tools.call("search", {}))


def test_base_agent_context_rejects_non_json_settings():
    with pytest.raises(RequestValidationError):
        AgentContext(settings={"k": object()})


def test_base_agent_partial_result_is_never_complete():
    class Partial(Echo):
        async def execute(self, request, context):
            return AgentResult(AgentStatus.NEEDS_INPUT, "serve un bersaglio")

    result = run(Partial())
    assert result.status is AgentStatus.NEEDS_INPUT
    assert result.complete is False


def test_base_agent_identity_validation_and_capability_types():
    assert Echo.capabilities == frozenset({Capability.READ_REPOSITORY})
    with pytest.raises(TypeError):

        class BadName(BaseAgent):
            name = "1bad"
            version = "1"

            async def execute(self, request, context): ...

    with pytest.raises(ValueError):

        class BadCap(BaseAgent):
            name = "x"
            version = "1"
            capabilities = frozenset({"root_shell"})

            async def execute(self, request, context): ...


def test_base_agent_evidence_requires_reference():
    with pytest.raises(RequestValidationError):
        Evidence("file", "")
