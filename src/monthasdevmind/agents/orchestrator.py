"""F020 — orchestratore: piano DAG ispezionabile, esecuzione coordinata, consolidamento.

- :meth:`AgentOrchestrator.plan` costruisce un :class:`ExecutionPlan` (dry-run) senza
  eseguire nulla: ogni step dice **perché** quell'agente è stato scelto, da cosa dipende e
  con quali capacità. Un ciclo è rifiutato (``plan_cycle``), un agente mancante rende il
  piano ``blocked``.
- :meth:`AgentOrchestrator.run` esegue gli step pronti in ordine deterministico (id),
  in parallelo fino a ``max_parallel`` solo se indipendenti, con timeout per step e
  scadenza globale e annullamento cooperativo. Un fallimento salta i dipendenti
  (``skipped: dependency_failed``).
- Prima di ogni step l'orchestratore chiede a F023 ogni capacità privilegiata dichiarata
  dall'agente: senza grant valido lo step resta ``blocked: approval_required`` (F036 non
  esiste ancora: nessuna mutazione è mai implicita).
- Le richieste e i risultati viaggiano sul bus F021 (``request`` → ``result`` con la
  stessa correlazione); il consolidamento conserva i disaccordi: stesso ``subject``,
  verdetti diversi → un :class:`Conflict` con entrambe le posizioni, niente maggioranza.
- Budget di step (``max_steps``) e di tempo/chiamate/processi (ledger F023); audit del
  piano, della selezione e delle decisioni (F043 ``AuditLog``).
"""

from __future__ import annotations

import asyncio
import graphlib
import re
import uuid
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from monthasdevmind.agents.base import (
    PRIVILEGED,
    AgentContext,
    AgentRequest,
    AgentResult,
    AgentStatus,
    CancellationToken,
    Deadline,
    run_agent,
)
from monthasdevmind.agents.messaging import (
    AgentMessage,
    InMemoryMessageBus,
    MessageType,
)
from monthasdevmind.agents.policy import (
    ActionGateway,
    Effect,
    PolicyEvaluator,
    ToolGateway,
    ToolRunner,
    ToolSpec,
)
from monthasdevmind.agents.registry import AgentNotFoundError, AgentRegistry
from monthasdevmind.observability import AuditEvent, AuditLog, redact

__all__ = [
    "AgentOrchestrator",
    "Conflict",
    "ExecutionPlan",
    "OrchestrationResult",
    "PlanError",
    "PlanStep",
    "StepOutcome",
]

SCHEMA_VERSION = 1
ORCHESTRATOR = "orchestrator"
_STEP_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,100}")

#: Selezione predefinita: agente → (motivo, dipendenze).
DEFAULT_SELECTION: dict[str, tuple[str, tuple[str, ...]]] = {
    "architect": ("struttura dei moduli e cicli dal grafo del codice", ()),
    "codereviewer": ("qualità del codice sui file ammessi", ()),
    "security": ("chiamate a rischio nel codice Python", ()),
    "documentation": ("copertura delle docstring pubbliche", ()),
    "testing": (
        "test collegati al bersaglio; dopo architect, che verifica il grafo",
        ("architect",),
    ),
}


class PlanError(ValueError):
    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code


@dataclass(frozen=True, slots=True)
class PlanStep:
    id: str
    agent: str
    objective: str
    reason: str
    depends_on: tuple[str, ...] = ()
    inputs: Mapping[str, Any] = field(default_factory=dict)

    def to_json(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "agent": self.agent,
            "objective": self.objective,
            "reason": self.reason,
            "depends_on": list(self.depends_on),
            "inputs": dict(self.inputs),
        }


@dataclass(frozen=True, slots=True)
class ExecutionPlan:
    plan_id: str
    objective: str
    steps: tuple[PlanStep, ...]
    order: tuple[tuple[str, ...], ...]  # livelli del DAG, ciascuno ordinato
    agents: Mapping[str, Mapping[str, Any]]  # step id → descrittore
    blocked: tuple[str, ...] = ()  # reason code che impediscono l'esecuzione

    def to_json(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "plan_id": self.plan_id,
            "objective": self.objective,
            "steps": [s.to_json() for s in self.steps],
            "order": [list(level) for level in self.order],
            "agents": {k: dict(v) for k, v in sorted(self.agents.items())},
            "blocked": list(self.blocked),
            "executable": not self.blocked,
        }


@dataclass(frozen=True, slots=True)
class StepOutcome:
    step_id: str
    status: str  # succeeded | failed | cancelled | timed_out | needs_input | skipped | blocked
    reason: str = ""
    result: AgentResult | None = None

    def to_json(self) -> dict[str, Any]:
        return {
            "step_id": self.step_id,
            "status": self.status,
            "reason": self.reason,
            "result": self.result.to_json() if self.result else None,
        }


@dataclass(frozen=True, slots=True)
class Conflict:
    subject: str
    positions: tuple[tuple[str, str], ...]  # (step id, verdetto)

    def to_json(self) -> dict[str, Any]:
        return {
            "subject": self.subject,
            "positions": [{"step": s, "verdict": v} for s, v in self.positions],
        }


@dataclass(frozen=True, slots=True)
class OrchestrationResult:
    plan: ExecutionPlan
    status: str  # succeeded | partial | failed | blocked | cancelled | timed_out
    steps: tuple[StepOutcome, ...]
    conflicts: tuple[Conflict, ...]
    budget: Mapping[str, Any]
    messages: Mapping[str, int]

    @property
    def complete(self) -> bool:
        return self.status == "succeeded" and all(
            o.result is not None and o.result.complete for o in self.steps
        )

    def to_json(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "status": self.status,
            "complete": self.complete,
            "plan": self.plan.to_json(),
            "steps": [o.to_json() for o in self.steps],
            "conflicts": [c.to_json() for c in self.conflicts],
            "budget": dict(self.budget),
            "messages": dict(self.messages),
        }


class AgentOrchestrator:
    def __init__(
        self,
        registry: AgentRegistry,
        evaluator: PolicyEvaluator,
        *,
        tools: Mapping[str, ToolSpec],
        runner: ToolRunner,
        bus: InMemoryMessageBus | None = None,
        max_parallel: int = 4,
        max_steps: int = 20,
        step_timeout: float | None = 120,
        global_timeout: float | None = None,
        audit: AuditLog | None = None,
        loop_clock: Callable[[], float] | None = None,
    ) -> None:
        if max_parallel < 1 or max_steps < 1:
            raise PlanError("invalid_limits")
        self.registry = registry
        self.evaluator = evaluator
        self.tools = dict(tools)
        self.runner = runner
        self.bus = bus or InMemoryMessageBus()
        self.max_parallel = max_parallel
        self.max_steps = max_steps
        self.step_timeout = step_timeout
        self.global_timeout = global_timeout
        self.audit = audit
        self._loop_clock = loop_clock

    # ── piano ──
    def plan(
        self,
        objective: str,
        *,
        agents: Sequence[str] | None = None,
        target: str | None = None,
        inputs: Mapping[str, Any] | None = None,
        steps: Iterable[PlanStep] | None = None,
    ) -> ExecutionPlan:
        """Piano dry-run. ``steps`` espliciti oppure selezione predefinita (filtrata da
        ``agents``); senza ``target`` l'agente testing chiede input invece di indovinare."""
        shared = dict(inputs or {})
        if target:
            shared["target"] = target
        if steps is None:
            # una lista vuota è «nessuno», non «tutti»: solo None vuol dire predefiniti
            names = list(agents) if agents is not None else list(DEFAULT_SELECTION)
            if not names:
                raise PlanError("no_agents_selected")
            chosen = []
            for name in names:
                reason, deps = DEFAULT_SELECTION.get(
                    name, ("richiesto esplicitamente", ())
                )
                deps = tuple(d for d in deps if d in names)
                chosen.append(PlanStep(name, name, objective, reason, deps, shared))
            steps = chosen
        steps = tuple(sorted(steps, key=lambda s: s.id))
        if len({s.id for s in steps}) != len(steps):
            raise PlanError("duplicate_step")
        for s in steps:
            # l'id diventa l'id della richiesta: se non è valido qui, il piano non può girare
            if not isinstance(s.id, str) or not _STEP_ID.fullmatch(s.id):
                raise PlanError("invalid_step_id", str(s.id)[:64])
        if len(steps) > self.max_steps:
            raise PlanError("too_many_steps", str(len(steps)))
        ids = {s.id for s in steps}
        for s in steps:
            missing = [d for d in s.depends_on if d not in ids]
            if missing:
                raise PlanError("unknown_dependency", f"{s.id} -> {missing[0]}")
        sorter = graphlib.TopologicalSorter({s.id: set(s.depends_on) for s in steps})
        try:
            sorter.prepare()
        except graphlib.CycleError as error:
            raise PlanError(
                "plan_cycle", " -> ".join(map(str, error.args[1]))
            ) from None
        order = []
        while sorter.is_active():
            ready = tuple(sorted(sorter.get_ready()))
            order.append(ready)
            sorter.done(*ready)
        agents_doc: dict[str, Mapping[str, Any]] = {}
        blocked: list[str] = []
        for s in steps:
            try:
                agents_doc[s.id] = self.registry.get(s.agent).to_json()
            except AgentNotFoundError:
                agents_doc[s.id] = {"id": None, "error": "agent_not_found"}
                blocked.append(f"agent_not_found:{s.agent}")
        plan = ExecutionPlan(
            uuid.uuid4().hex, objective, steps, tuple(order), agents_doc, tuple(blocked)
        )
        self._audit(
            "agents:plan", "planned" if not blocked else "blocked", plan.plan_id
        )
        return plan

    def _audit(self, action: str, decision: str, subject: str) -> None:
        if self.audit is not None:
            self.audit.record(
                AuditEvent(action, decision, decision, ORCHESTRATOR, subject)
            )

    # ── esecuzione ──
    async def run(
        self,
        plan: ExecutionPlan,
        *,
        cancellation: CancellationToken | None = None,
        correlation_id: str | None = None,
    ) -> OrchestrationResult:
        cancellation = cancellation or CancellationToken()
        cid = correlation_id or plan.plan_id
        if plan.blocked:
            outcomes = tuple(
                StepOutcome(s.id, "blocked", "plan_blocked") for s in plan.steps
            )
            return self._result(plan, "blocked", outcomes, ())
        # un piano può arrivare da fuori: i limiti di plan() valgono anche qui
        if len(plan.steps) > self.max_steps:
            raise PlanError("too_many_steps", str(len(plan.steps)))
        sorter = graphlib.TopologicalSorter(
            {s.id: set(s.depends_on) for s in plan.steps}
        )
        try:
            sorter.prepare()
        except graphlib.CycleError as error:
            raise PlanError(
                "plan_cycle", " -> ".join(map(str, error.args[1]))
            ) from None
        clock = self._loop_clock or (lambda: asyncio.get_running_loop().time())
        global_deadline = Deadline.after(self.global_timeout, clock)
        self.bus.register(ORCHESTRATOR)
        outcomes: dict[str, StepOutcome] = {}
        steps = {s.id: s for s in plan.steps}
        semaphore = asyncio.Semaphore(self.max_parallel)
        running: dict[asyncio.Task, str] = {}

        async def one(step: PlanStep) -> StepOutcome:
            async with semaphore:
                return await self._run_step(step, cid, cancellation, global_deadline)

        try:
            while sorter.is_active():
                for sid in sorted(sorter.get_ready()):
                    step = steps[sid]
                    failed_dep = next(
                        (
                            d
                            for d in step.depends_on
                            if outcomes[d].status != "succeeded"
                        ),
                        None,
                    )
                    if failed_dep is not None:
                        outcomes[sid] = StepOutcome(sid, "skipped", "dependency_failed")
                        sorter.done(sid)
                        continue
                    if cancellation.cancelled or global_deadline.expired():
                        status = "cancelled" if cancellation.cancelled else "timed_out"
                        outcomes[sid] = StepOutcome(sid, "skipped", status)
                        sorter.done(sid)
                        continue
                    running[asyncio.ensure_future(one(step))] = sid
                if not running:
                    continue
                done, _ = await asyncio.wait(
                    set(running), return_when=asyncio.FIRST_COMPLETED
                )
                for task in sorted(done, key=lambda t: running[t]):
                    sid = running.pop(task)
                    outcomes[sid] = task.result()
                    sorter.done(sid)
        except asyncio.CancelledError:
            for task in running:
                task.cancel()
            await asyncio.gather(*running, return_exceptions=True)
            raise
        ordered = tuple(outcomes[s.id] for s in plan.steps)
        return self._result(
            plan, self._status(ordered), ordered, self._conflicts(ordered)
        )

    async def _run_step(
        self,
        step: PlanStep,
        cid: str,
        cancellation: CancellationToken,
        global_deadline: Deadline,
    ) -> StepOutcome:
        """Uno step: un errore di preparazione (factory, registro) è uno step ``failed``,
        non un'eccezione che fa cadere l'orchestrazione e lascia orfani gli altri."""
        try:
            return await self._run_step_inner(step, cid, cancellation, global_deadline)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - convertito in esito tipizzato dello step
            return StepOutcome(step.id, "failed", "step_setup_failed")

    async def _run_step_inner(
        self,
        step: PlanStep,
        cid: str,
        cancellation: CancellationToken,
        global_deadline: Deadline,
    ) -> StepOutcome:
        descriptor = self.registry.get(step.agent)
        self._audit("agents:select", "selected", f"{step.id}:{descriptor.agent_id}")
        for cap in sorted(descriptor.capabilities & PRIVILEGED):
            decision = self.evaluator.evaluate(descriptor, cap, f"step.{step.id}")
            if decision.effect is not Effect.ALLOW:
                return StepOutcome(step.id, "blocked", decision.reason)
        remaining = [global_deadline.remaining(), self.step_timeout]
        known = [r for r in remaining if r is not None]
        deadline = Deadline.after(min(known) if known else None, global_deadline.clock)
        request = AgentRequest(
            f"{step.id}-{uuid.uuid4().hex[:8]}",
            step.objective,
            dict(step.inputs),
            {"require_evidence": True},
            cid,
        )
        recipient = f"agent.{step.id}"
        self.bus.register(recipient)
        message = AgentMessage(
            MessageType.REQUEST,
            ORCHESTRATOR,
            recipient,
            {"request_id": request.id, "objective": step.objective},
            cid,
        )
        receipt = self.bus.publish(message)
        if not receipt.delivered:
            return StepOutcome(
                step.id, "failed", f"bus_{receipt.reason or receipt.status}"
            )
        delivered = self.bus.receive_nowait(recipient)
        context = AgentContext(
            correlation_id=cid,
            deadline=deadline,
            cancellation=cancellation.child(),
            tools=ToolGateway(
                descriptor, self.evaluator, self.tools, self.runner, deadline
            ),
            actions=ActionGateway(descriptor, self.evaluator),
        )
        agent = self.registry.create(step.agent)
        result = await run_agent(agent, request, context)
        kind = {
            AgentStatus.SUCCEEDED: MessageType.RESULT,
            AgentStatus.NEEDS_INPUT: MessageType.NEEDS_INPUT,
        }.get(result.status, MessageType.ERROR)
        reply = (delivered or message).derive(
            kind,
            {
                "status": str(result.status),
                "summary": redact(result.summary, home="")[:200],
            },
            sender=recipient,
        )
        reply_receipt = self.bus.publish(reply)
        if reply_receipt.delivered:
            self.bus.receive_nowait(ORCHESTRATOR)
        reason = result.diagnostics[0].code if result.diagnostics else ""
        if not reply_receipt.delivered:
            reason = f"bus_reply_{reply_receipt.reason or reply_receipt.status}"
        return StepOutcome(step.id, str(result.status), reason, result)

    @staticmethod
    def _status(outcomes: Sequence[StepOutcome]) -> str:
        statuses = {o.status for o in outcomes}
        if statuses == {"succeeded"}:
            return "succeeded"
        if "succeeded" in statuses:
            return "partial"
        for name in ("cancelled", "timed_out", "blocked"):
            if name in statuses:
                return name
        return "failed"

    @staticmethod
    def _conflicts(outcomes: Sequence[StepOutcome]) -> tuple[Conflict, ...]:
        positions: dict[str, set[tuple[str, str]]] = {}
        for o in outcomes:
            if o.result is None or o.result.status is not AgentStatus.SUCCEEDED:
                continue
            for claim in o.result.claims:
                positions.setdefault(claim.subject, set()).add(
                    (o.step_id, claim.verdict)
                )
        return tuple(
            Conflict(subject, tuple(sorted(pos)))
            for subject, pos in sorted(positions.items())
            if len({v for _, v in pos}) > 1
        )

    def _result(self, plan, status, outcomes, conflicts) -> OrchestrationResult:
        ledger = self.evaluator.ledger
        self._audit("agents:run", status, plan.plan_id)
        return OrchestrationResult(
            plan,
            status,
            tuple(outcomes),
            tuple(conflicts),
            ledger.to_json() if ledger is not None else {},
            dict(self.bus.counters),
        )
