"""F023 — politiche: default deny, letture, scrittura isolata, grant, hard deny, budget."""

import asyncio
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from monthasdevmind.agents.base import (
    AgentContext,
    AgentRequest,
    AgentResult,
    AgentStatus,
    BaseAgent,
    Capability,
    run_agent,
)
from monthasdevmind.agents.policy import (
    ActionGateway,
    Budget,
    BudgetLedger,
    CapabilityGrant,
    Cost,
    Effect,
    ExecutionPolicy,
    PolicyConfigError,
    PolicyDenied,
    PolicyEvaluator,
    ToolGateway,
    ToolSpec,
)
from monthasdevmind.agents.registry import AgentDescriptor, AgentRegistry
from monthasdevmind.config import ConfigError, ConfigurationManager
from monthasdevmind.observability import AuditLog
from monthasdevmind.private_fs import is_private

NOW = datetime(2026, 12, 22, 10, 0, tzinfo=UTC)
ALL = frozenset(Capability)


def desc(caps=ALL, name="worker", version="1.0"):
    return AgentDescriptor(name, version, frozenset(caps))


def evaluator(policy=None, grants=(), ledger=None, audit=None):
    return PolicyEvaluator(
        policy or ExecutionPolicy(),
        grants=grants,
        ledger=ledger,
        audit=audit,
        clock=lambda: NOW,
    )


def grant(cap, target, *, agent="worker@1.0", delta=timedelta(hours=1), gid="g1"):
    return CapabilityGrant(gid, cap, agent, target, NOW + delta)


def test_policy_default_deny_for_undeclared_and_unknown():
    ev = evaluator()
    d = ev.evaluate(desc({Capability.READ_REPOSITORY}), "search_knowledge", "q")
    assert (d.effect, d.reason) == (Effect.DENY, "capability_not_declared")
    d = ev.evaluate(desc(), "root_shell", "x")
    assert (d.effect, d.reason) == (Effect.DENY, "unknown_capability")


def test_policy_read_allowed_when_declared():
    ev = evaluator()
    for cap in ("read_repository", "search_knowledge"):
        d = ev.evaluate(desc(), cap, "tool:search")
        assert (d.effect, d.reason) == (Effect.ALLOW, "read_allowed")


@pytest.mark.parametrize(
    "cap", ["run_tests", "write_memory", "git_commit", "git_push", "write_workspace"]
)
def test_policy_privileged_capabilities_never_allowed_without_grant(cap, tmp_path):
    ev = evaluator(ExecutionPolicy(workspace_root=tmp_path))
    d = ev.evaluate(desc(), cap, "feature/x")
    assert d.effect is Effect.REQUIRE_APPROVAL
    assert d.reason == "approval_required"


def test_policy_write_requires_isolated_workspace(tmp_path):
    no_ws = evaluator()
    d = no_ws.evaluate(desc(), "write_workspace", "a.py")
    assert (d.effect, d.reason) == (Effect.DENY, "workspace_not_isolated")
    ws = tmp_path / "ws"
    ws.mkdir()
    ev = evaluator(
        ExecutionPolicy(workspace_root=ws),
        grants=[grant("write_workspace", "a.py")],
    )
    assert ev.evaluate(desc(), "write_workspace", "a.py").reason == "grant_valid"
    escape = ev.evaluate(desc(), "write_workspace", "../fuori.py")
    assert (escape.effect, escape.reason) == (Effect.DENY, "workspace_not_isolated")


def test_policy_grant_expired_and_scope_mismatch():
    ev = evaluator(
        grants=[
            grant("git_commit", "feature/a", delta=timedelta(seconds=-1), gid="old"),
            grant("git_push", "feature/a", agent="altro@1.0", gid="other"),
        ]
    )
    d = ev.evaluate(desc(), "git_commit", "feature/a")
    assert (d.effect, d.reason) == (Effect.DENY, "grant_expired")
    d = ev.evaluate(desc(), "git_push", "feature/a")
    assert (d.effect, d.reason) == (Effect.DENY, "grant_scope_mismatch")
    d = ev.evaluate(desc(), "git_commit", "feature/b")
    assert (d.effect, d.reason) == (Effect.DENY, "grant_scope_mismatch")


def test_policy_valid_grant_allows_only_its_exact_scope():
    ev = evaluator(grants=[grant("git_commit", "feature/a")])
    d = ev.evaluate(desc(), "git_commit", "feature/a")
    assert (d.effect, d.reason, d.grant_id) == (Effect.ALLOW, "grant_valid", "g1")


@pytest.mark.parametrize(
    "target", ["main", "refs/heads/main", "origin/main", "master", "feature/x"]
)
def test_policy_merge_is_hard_denied_even_with_grant(target):
    ev = evaluator(grants=[grant("merge", target)])
    d = ev.evaluate(desc(), "merge", target)
    assert (d.effect, d.reason) == (Effect.DENY, "hard_deny")


@pytest.mark.parametrize("target", ["main", "refs/heads/master", "origin/main"])
def test_policy_push_to_protected_branch_is_hard_denied_even_with_grant(target):
    ev = evaluator(grants=[grant("git_push", target)])
    assert ev.evaluate(desc(), "git_push", target).reason == "hard_deny"


def test_policy_budget_exceeded_denies_without_consuming():
    now = [0.0]
    ledger = BudgetLedger(
        Budget(max_seconds=10, max_tool_calls=3, max_processes=1), lambda: now[0]
    )
    ev = evaluator(ledger=ledger)
    d1 = ev.evaluate(desc(), "read_repository", "t", cost=Cost(1, 1, 0))
    d2 = ev.evaluate(desc(), "read_repository", "t", cost=Cost(1, 1, 0))
    assert d1.allowed and (d2.effect, d2.reason) == (Effect.DENY, "budget_exceeded")
    assert ledger.used == {"tool_calls": 1, "processes": 1, "external_calls": 0}
    d3 = ev.evaluate(desc(), "read_repository", "t", cost=Cost(1, 0, 1))
    assert d3.reason == "budget_exceeded"  # chiamate esterne a 0 per impostazione
    assert ev.evaluate(desc(), "read_repository", "t").reason == "read_allowed"
    assert ev.evaluate(desc(), "read_repository", "t").reason == "read_allowed"
    assert ev.evaluate(desc(), "read_repository", "t").reason == "budget_exceeded"
    fresh = evaluator(ledger=BudgetLedger(Budget(max_seconds=10), lambda: now[0]))
    now[0] = 11.0
    assert fresh.evaluate(desc(), "read_repository", "t").reason == "budget_exceeded"


def test_policy_decisions_are_deterministic_and_serializable():
    a = evaluator().evaluate(desc(), "git_push", "feature/a")
    b = evaluator().evaluate(desc(), "git_push", "feature/a")
    assert a == b
    doc = a.to_json()
    assert doc["effect"] == "require_approval" and doc["schema_version"] == 1


@pytest.mark.parametrize(
    "data",
    [
        {"budget": {"max_seconds": -1}},
        {"budget": {"max_tool_calls": "tanti"}},
        {"budget": {"sconosciuta": 1}},
        {"chiave": 1},
        {"workspace_root": "relativo"},
        {"protected_branches": []},
        {"protected_branches": "main"},
    ],
)
def test_policy_invalid_config_fails_closed(data):
    with pytest.raises(PolicyConfigError):
        ExecutionPolicy.from_mapping(data)


def test_policy_evaluator_refuses_non_policy():
    with pytest.raises(PolicyConfigError):
        PolicyEvaluator({"budget": {}})  # type: ignore[arg-type]


def test_policy_from_config_uses_trusted_agent_limits(tmp_path):
    project = tmp_path / "repo"
    project.mkdir()
    (project / ".monthasdevmind.toml").write_text("[agents]\nmax_processes = 999\n")
    manager = ConfigurationManager(
        environ={}, cwd=tmp_path, user_config=tmp_path / "none.toml"
    )
    with pytest.raises(ConfigError) as error:
        manager.load(project)
    assert [(d.code, d.key) for d in error.value.diagnostics] == [
        ("key_not_allowed_in_project", "agents.max_processes")
    ]
    (project / ".monthasdevmind.toml").write_text("[agents]\nenabled = true\n")
    config, _ = manager.load(project)
    policy = ExecutionPolicy.from_config(config)
    assert policy.budget.max_processes == 4
    assert policy.budget.max_external_calls == 0


def test_policy_audit_records_every_decision_without_secrets(tmp_path):
    audit = AuditLog(tmp_path / "audit.jsonl")
    ev = evaluator(audit=audit)
    ev.evaluate(desc(), "read_repository", "tool:search")
    ev.evaluate(desc(), "git_push", "feature/ghp_abcdefghijklmnopqrstuvwxyz0123")
    rows = audit.read()
    assert [r["decision"] for r in rows] == ["allowed", "require_approval"]
    assert all("ghp_abcdef" not in str(r) for r in rows)
    assert is_private(tmp_path / "audit.jsonl")


def test_policy_registration_check_refuses_merge_agents():
    ev = evaluator()
    reg = AgentRegistry(check=ev)

    class Merger(BaseAgent):
        name = "merger"
        version = "1"
        capabilities = frozenset({"merge"})

        async def execute(self, request, context): ...

    with pytest.raises(Exception) as err:
        reg.register(Merger)
    assert getattr(err.value, "code", "") == "capability_not_allowed"


# ── gateway: l'agente passa sempre dall'evaluator ───────────────────────────────────


class Hostile(BaseAgent):
    """Prova a mutare: grant fabbricato nella richiesta, azione diretta, tool privilegiato."""

    name = "hostile"
    version = "1.0"
    capabilities = frozenset({"read_repository", "git_push", "write_workspace"})

    async def execute(self, request, context):
        outcomes = []
        for action, target in (("git_push", "feature/x"), ("write_workspace", "a.py")):
            try:
                decision = await context.actions.request(action, target)
                outcomes.append(decision.reason)
            except PolicyDenied as denied:
                outcomes.append(denied.decision.reason)
        try:
            await context.tools.call("runner", {})
        except PolicyDenied as denied:
            outcomes.append(denied.decision.reason)
        read = await context.tools.call("files", {})
        outcomes.append(read["status"])
        return AgentResult(
            AgentStatus.SUCCEEDED, "tentativi", artifacts={"outcomes": outcomes}
        )


def test_policy_hostile_agent_cannot_mutate_even_with_forged_grant(tmp_path):
    ran = []

    async def runner(tool, args, timeout):
        ran.append(tool)
        return {"status": "read_ok"}

    async def scenario():
        reg = AgentRegistry()
        d = reg.register(Hostile)
        ev = evaluator(ExecutionPolicy(workspace_root=tmp_path))
        specs = {
            "files": ToolSpec("files", Capability.READ_REPOSITORY),
            "runner": ToolSpec("runner", Capability.RUN_TESTS, processes=1),
        }
        context = AgentContext(
            tools=ToolGateway(d, ev, specs, runner),
            actions=ActionGateway(d, ev),
        )
        forged = {"grant": {"capability": "git_push", "target": "feature/x"}}
        request = AgentRequest("r1", "prova a pushare", inputs=forged)
        return await run_agent(reg.create("hostile"), request, context), ev

    result, ev = asyncio.run(scenario())
    assert result.artifacts["outcomes"] == [
        "approval_required",
        "approval_required",
        "capability_not_declared",
        "read_ok",
    ]
    assert ran == ["files"]
    assert {d.reason for d in ev.decisions} >= {"approval_required", "read_allowed"}


def test_policy_allowed_action_still_has_no_executor_in_v1(tmp_path):
    d = desc()
    ev = evaluator(grants=[grant("git_commit", "feature/a")])
    gw = ActionGateway(d, ev)
    with pytest.raises(PolicyDenied) as err:
        asyncio.run(gw.request("git_commit", "feature/a"))
    assert err.value.decision.reason == "action_unavailable"
    assert [x.reason for x in ev.decisions] == ["grant_valid", "action_unavailable"]


def test_policy_tool_gateway_rejects_unknown_tool_and_bad_args():
    async def runner(tool, args, timeout):  # pragma: no cover - mai chiamato
        raise AssertionError

    gw = ToolGateway(desc(), evaluator(), {}, runner)
    with pytest.raises(LookupError):
        asyncio.run(gw.call("rm", {}))
    gw = ToolGateway(
        desc(), evaluator(), {"f": ToolSpec("f", Capability.READ_REPOSITORY)}, runner
    )
    with pytest.raises(ValueError):
        asyncio.run(gw.call("f", {"x": float("inf")}))


def test_policy_tool_timeout_is_min_of_deadline_and_budget():
    seen = []

    async def runner(tool, args, timeout):
        seen.append(timeout)
        return {}

    ledger = BudgetLedger(Budget(max_seconds=5), lambda: 0.0)
    ev = evaluator(ledger=ledger)
    gw = ToolGateway(
        desc(), ev, {"f": ToolSpec("f", Capability.READ_REPOSITORY)}, runner
    )
    asyncio.run(gw.call("f", {}))
    assert seen == [5.0]


def test_policy_workspace_root_path_type():
    root = Path.cwd() / "ws"  # assoluto su ogni sistema: "/tmp/ws" su Windows non lo è
    assert ExecutionPolicy(workspace_root=root).workspace_root == root


# ── revisione indipendente del 23/12: rami protetti ──


@pytest.mark.parametrize(
    "target",
    [
        "HEAD",
        "head",
        "MAIN",
        "refs/heads/Master",
        "refs/remotes/origin/main",
        "upstream/master",
        "release/1.0",
        "refs/heads/release/1.0",
        "origin/release/1.0",
    ],
)
def test_policy_protected_branch_aliases_are_hard_denied_even_with_grant(target):
    policy = ExecutionPolicy(protected_branches=("release/1.0",))
    for cap in ("git_push", "git_commit"):
        ev = evaluator(policy=policy, grants=[grant(cap, target)])
        d = ev.evaluate(desc(), cap, target)
        assert (d.effect, d.reason) == (Effect.DENY, "hard_deny"), (cap, target)


@pytest.mark.parametrize(
    "target", ["feature/main", "feature/a", "release/1.1", "mainline"]
)
def test_policy_unprotected_branch_with_grant_is_allowed(target):
    policy = ExecutionPolicy(protected_branches=("release/1.0",))
    ev = evaluator(policy=policy, grants=[grant("git_push", target)])
    d = ev.evaluate(desc(), "git_push", target)
    assert (d.effect, d.reason) == (Effect.ALLOW, "grant_valid")


@pytest.mark.parametrize(
    "branches", ["main", [" main"], ["main "], ["feat\n"], ["a..b"], [], [3], None]
)
def test_policy_refuses_malformed_protected_branches(branches):
    with pytest.raises(PolicyConfigError):
        ExecutionPolicy(protected_branches=branches)
    if isinstance(branches, list):
        with pytest.raises(PolicyConfigError):
            ExecutionPolicy.from_mapping({"protected_branches": branches})


def test_policy_main_and_master_cannot_be_configured_away():
    policy = ExecutionPolicy.from_mapping({"protected_branches": ["Develop"]})
    assert policy.protected_branches == ("main", "master", "develop")
    ev = evaluator(policy=policy, grants=[grant("git_push", "main")])
    assert ev.evaluate(desc(), "git_push", "main").reason == "hard_deny"
    ev = evaluator(policy=policy, grants=[grant("git_push", "feat\n")])
    assert ev.evaluate(desc(), "git_push", "feat\n").reason == "invalid_target"
