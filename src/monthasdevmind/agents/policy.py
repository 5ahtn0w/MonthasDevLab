"""F023 — politiche di esecuzione: least privilege, budget, approvazioni.

Ogni azione di un agente, **anche una lettura**, passa da :class:`PolicyEvaluator`; gli
agenti la raggiungono solo attraverso :class:`ToolGateway` (strumenti in sola lettura) e
:class:`ActionGateway` (azioni mutanti), che il contesto F018 espone al posto dei servizi
grezzi. Evaluator, grant e ledger del budget restano all'host: un "grant" che l'agente
mettesse nella richiesta non viene mai letto.

Ordine di decisione (deterministico, il primo che si applica vince):

1. capacità sconosciuta → ``deny unknown_capability``;
2. capacità non dichiarata nel descrittore congelato (F019) → ``deny capability_not_declared``;
3. ``git_commit``/``git_push`` verso un bersaglio che non è un nome di ramo semplice
   (refspec ``a:b``, ``+``, opzioni, spazi, ``..``) → ``deny invalid_target``;
   **hard deny**: ``merge`` sempre (v1: qualsiasi bersaglio, così nessun alias di
   ``main`` passa), commit/push verso un ramo protetto in qualsiasi forma
   (``main``, ``refs/heads/main``, ``origin/main``) → ``deny hard_deny``;
4. ``write_workspace`` fuori da un workspace isolato (F033) → ``deny workspace_not_isolated``;
5. budget esaurito (tempo, chiamate, processi, chiamate esterne) → ``deny budget_exceeded``;
6. capacità privilegiata (tutto tranne lettura e ricerca; ``run_tests`` compreso, perché
   esegue codice della repo): grant valido per capacità+agente+bersaglio e non scaduto →
   ``allow grant_valid``; grant scaduto → ``deny grant_expired``; grant per altro
   bersaglio/agente → ``deny grant_scope_mismatch``; nessun grant → ``require_approval``;
7. lettura/ricerca dichiarata → ``allow read_allowed``;
8. tutto il resto → ``deny default_deny``.

Precedenza quindi: hard deny > approvazione > allow. Una policy o una configurazione
non valida non produce mai un evaluator (``PolicyConfigError``: fail closed).

In M5 l':class:`ActionGateway` **non ha esecutori**: anche un ``allow`` con grant valido
non muta nulla (``action_unavailable``) finché F033/F036 non esistono. L'audit (F043,
``AuditLog``) registra ogni decisione con reason code fisso, senza segreti.

Limite dichiarato: la policy protegge il confine del contesto, non è una sandbox. Un
agente Python che importa ``os`` da sé non passa dall'evaluator; per questo gli agenti
si registrano solo esplicitamente (F019) e il codice degli agenti è codice nostro.
"""

from __future__ import annotations

import asyncio
import math
import re
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

from monthasdevmind.agents.base import (
    PRIVILEGED,
    READ_ONLY,
    Capability,
    Deadline,
    json_payload,
    utc_now,
)
from monthasdevmind.agents.registry import AgentDescriptor
from monthasdevmind.observability import AuditEvent, AuditLog

__all__ = [
    "ActionGateway",
    "Budget",
    "BudgetLedger",
    "CapabilityGrant",
    "Effect",
    "ExecutionPolicy",
    "PolicyConfigError",
    "PolicyDecision",
    "PolicyDenied",
    "PolicyEvaluator",
    "ToolGateway",
    "ToolSpec",
]

SCHEMA_VERSION = 1
PROTECTED_BRANCHES = ("main", "master")
MAX_RECORDED_DENIALS = 200
MAX_TARGET_CHARS = 512


class Effect(StrEnum):
    ALLOW = "allow"
    DENY = "deny"
    REQUIRE_APPROVAL = "require_approval"


class PolicyConfigError(ValueError):
    """Policy non valida: nessun evaluator viene costruito (fail closed)."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True, slots=True)
class Budget:
    max_seconds: float = 600
    max_tool_calls: int = 50
    max_processes: int = 4
    max_external_calls: int = 0

    def __post_init__(self) -> None:
        for name in (
            "max_seconds",
            "max_tool_calls",
            "max_processes",
            "max_external_calls",
        ):
            value = getattr(self, name)
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or math.isnan(value)  # ogni confronto col limite sarebbe falso
                or value < 0
            ):
                raise PolicyConfigError(f"invalid_budget_{name}")

    def to_json(self) -> dict[str, Any]:
        return {
            "max_seconds": self.max_seconds,
            "max_tool_calls": self.max_tool_calls,
            "max_processes": self.max_processes,
            "max_external_calls": self.max_external_calls,
        }


@dataclass(frozen=True, slots=True)
class Cost:
    tool_calls: int = 1
    processes: int = 0
    external_calls: int = 0


class BudgetLedger:
    """Consumo del budget di un'orchestrazione. Verifica e consumo sono un passo solo
    (nessun ``await`` in mezzo): fra step paralleli nello stesso loop è atomico."""

    def __init__(self, budget: Budget, clock: Callable[[], float]) -> None:
        self.budget = budget
        self._clock = clock
        self._start = clock()
        self.used = {"tool_calls": 0, "processes": 0, "external_calls": 0}

    def elapsed(self) -> float:
        return self._clock() - self._start

    def remaining_seconds(self) -> float:
        return max(0.0, self.budget.max_seconds - self.elapsed())

    def try_consume(self, cost: Cost) -> str | None:
        """``None`` se consumato, altrimenti il nome del limite superato (niente consumo)."""
        if self.elapsed() >= self.budget.max_seconds:
            return "seconds"
        limits = {
            "tool_calls": (cost.tool_calls, self.budget.max_tool_calls),
            "processes": (cost.processes, self.budget.max_processes),
            "external_calls": (cost.external_calls, self.budget.max_external_calls),
        }
        for name, (amount, limit) in limits.items():
            if self.used[name] + amount > limit:
                return name
        for name, (amount, _) in limits.items():
            self.used[name] += amount
        return None

    def to_json(self) -> dict[str, Any]:
        return {
            "budget": self.budget.to_json(),
            "used": dict(self.used),
            "elapsed_s": round(self.elapsed(), 3),
        }


@dataclass(frozen=True, slots=True)
class CapabilityGrant:
    """Permesso concesso dall'host (in futuro da F036) per una capacità, un agente, un
    bersaglio esatto e fino a una scadenza UTC. Fuori da quello scope non vale."""

    grant_id: str
    capability: Capability
    agent_id: str
    target: str
    expires_at: datetime

    def __post_init__(self) -> None:
        if self.expires_at.tzinfo is None:
            raise PolicyConfigError("grant_expiry_not_utc")
        object.__setattr__(self, "capability", Capability(self.capability))


@dataclass(frozen=True, slots=True)
class PolicyDecision:
    effect: Effect
    reason: str
    capability: str
    agent_id: str
    target: str
    grant_id: str | None = None
    limits: Mapping[str, Any] = field(default_factory=dict)
    decided_at: datetime | None = None

    @property
    def allowed(self) -> bool:
        return self.effect is Effect.ALLOW

    def to_json(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "effect": str(self.effect),
            "reason": self.reason,
            "capability": self.capability,
            "agent_id": self.agent_id,
            "target": self.target,
            "grant_id": self.grant_id,
            "limits": dict(self.limits),
            "decided_at": self.decided_at.astimezone(UTC).isoformat()
            if self.decided_at
            else None,
        }


class PolicyDenied(PermissionError):
    """Sollevata dai gateway: la decisione completa resta in ``decision``."""

    def __init__(self, decision: PolicyDecision) -> None:
        super().__init__(f"{decision.effect}: {decision.reason}")
        self.decision = decision


@dataclass(frozen=True, slots=True)
class ExecutionPolicy:
    """Regole statiche. ``workspace_root`` = workspace isolato F033 (``None`` = nessuno)."""

    budget: Budget = field(default_factory=Budget)
    workspace_root: Path | None = None
    protected_branches: tuple[str, ...] = PROTECTED_BRANCHES

    def __post_init__(self) -> None:
        if not isinstance(self.budget, Budget):
            raise PolicyConfigError("invalid_budget")
        if self.workspace_root is not None:
            root = Path(self.workspace_root)
            if not root.is_absolute():
                raise PolicyConfigError("workspace_root_not_absolute")
        branches = self.protected_branches
        # una stringa è iterabile: "main" diventerebbe ("m", "a", "i", "n") e non proteggerebbe
        if (
            not isinstance(branches, (tuple, list))
            or not branches
            or not all(isinstance(b, str) and _plain_ref(b) for b in branches)
        ):
            raise PolicyConfigError("invalid_protected_branches")
        # main e master non si tolgono dalla configurazione; confronto senza maiuscole
        object.__setattr__(
            self,
            "protected_branches",
            tuple(
                dict.fromkeys(b.casefold() for b in (*PROTECTED_BRANCHES, *branches))
            ),
        )

    @classmethod
    def from_mapping(cls, data: Mapping[str, Any]) -> ExecutionPolicy:
        """Da un dizionario (es. file fidato); chiave sconosciuta o valore errato → errore."""
        try:
            data = json_payload(dict(data), code="invalid_policy")
        except ValueError as error:
            raise PolicyConfigError("invalid_policy") from error
        known = {"budget", "workspace_root", "protected_branches"}
        if set(data) - known:
            raise PolicyConfigError("unknown_policy_key")
        try:
            budget = Budget(**data.get("budget", {}))
        except TypeError as error:
            raise PolicyConfigError("unknown_budget_key") from error
        root = data.get("workspace_root")
        branches = data.get("protected_branches", list(PROTECTED_BRANCHES))
        if not isinstance(branches, list):
            raise PolicyConfigError("invalid_protected_branches")
        return cls(budget, Path(root) if root else None, tuple(branches))

    @classmethod
    def from_config(cls, config: Any) -> ExecutionPolicy:
        """Da ``AppConfig`` (F042): i limiti ``agents.*`` sono chiavi fidate."""
        a = config.agents
        return cls(
            Budget(
                max_seconds=a.max_seconds,
                max_tool_calls=a.max_tool_calls,
                max_processes=a.max_processes,
                max_external_calls=a.max_external_calls,
            )
        )


_PLAIN_REF = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._/-]{0,199}")
_REMOTE_REF = re.compile(r"(?:refs/)?remotes/[^/]+/")
_SYMBOLIC = frozenset({"head", "fetch_head", "orig_head", "merge_head"})


def _plain_ref(target: str) -> bool:
    """Solo nomi di ramo semplici: niente refspec (``a:b``), ``+``, opzioni, spazi o a-capo."""
    return bool(_PLAIN_REF.fullmatch(target)) and ".." not in target


def _branch_names(target: str) -> frozenset[str]:
    """I nomi con cui un bersaglio può indicare un ramo, senza maiuscole.

    ``refs/heads/release/1.0`` → ``release/1.0`` (il nome intero: un ramo può contenere «/»);
    ``refs/remotes/origin/main`` e ``origin/main`` → anche ``main``. Un prefisso che non è
    un remoto noto resta parte del nome: ``feature/main`` non è ``main``.
    """
    name = target.casefold().removeprefix("refs/heads/")
    names = {name}
    remote = _REMOTE_REF.match(name)
    if remote:
        names.add(name[remote.end() :])
    for prefix in ("origin/", "upstream/"):
        if name.startswith(prefix):
            names.add(name.removeprefix(prefix))
    return frozenset(names)


def _protected(target: str, protected: tuple[str, ...]) -> bool:
    """Vero se il bersaglio è, o può essere, un ramo protetto. ``HEAD`` e gli altri nomi
    simbolici valgono come protetti: su ``main`` sono ``main``, e da qui non si vede."""
    names = _branch_names(target)
    return bool(names & _SYMBOLIC) or bool(names & set(protected))


class PolicyEvaluator:
    def __init__(
        self,
        policy: ExecutionPolicy,
        *,
        grants: Sequence[CapabilityGrant] = (),
        ledger: BudgetLedger | None = None,
        audit: AuditLog | None = None,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        if not isinstance(policy, ExecutionPolicy):
            raise PolicyConfigError("invalid_policy")
        self.policy = policy
        self._grants = tuple(grants)
        self.ledger = ledger
        self._audit = audit
        self._clock = clock
        self.decisions: list[PolicyDecision] = []
        self._denied = 0

    # F019: RegistrationCheck
    def check_registration(self, descriptor: AgentDescriptor) -> str | None:
        if Capability.MERGE in descriptor.capabilities:
            return "capability_not_allowed"
        return None

    def evaluate(
        self,
        descriptor: AgentDescriptor,
        capability: Capability | str,
        target: str,
        *,
        cost: Cost | None = None,
    ) -> PolicyDecision:
        return self.record(self._decide(descriptor, capability, target, cost or Cost()))

    def record(self, decision: PolicyDecision) -> PolicyDecision:
        """Annota (e manda all'audit) una decisione; usato anche dai gateway.

        I rifiuti hanno un tetto (``MAX_RECORDED_DENIALS``): un agente in ciclo su una
        richiesta negata non gonfia memoria e audit. Oltre il tetto la risposta resta
        «negato», ma si annota una volta sola che il tetto è stato raggiunto."""
        if decision.effect is Effect.DENY:
            self._denied += 1
            if self._denied > MAX_RECORDED_DENIALS:
                return decision
            if self._denied == MAX_RECORDED_DENIALS:
                decision = replace(decision, reason="denied_limit_reached")
        self.decisions.append(decision)
        if self._audit is not None:
            label = {"allow": "allowed", "deny": "denied"}.get(
                str(decision.effect), str(decision.effect)
            )
            self._audit.record(
                AuditEvent(
                    action=f"agent:{decision.capability}",
                    decision=label,
                    reason=decision.reason,
                    actor=decision.agent_id,
                    subject=decision.target,
                )
            )
        return decision

    def _decide(self, descriptor, capability, target, cost) -> PolicyDecision:
        now = self._clock()
        agent = descriptor.agent_id

        def out(
            effect: Effect, reason: str, grant: str | None = None
        ) -> PolicyDecision:
            limits = self.ledger.to_json() if self.ledger is not None else {}
            # nome e bersaglio li sceglie l'agente: nel registro entrano solo un nome
            # noto e un bersaglio di lunghezza limitata
            shown = str(target)
            if len(shown) > MAX_TARGET_CHARS:
                shown = shown[: MAX_TARGET_CHARS - 1] + "…"
            return PolicyDecision(
                effect, reason, label, agent, shown, grant, limits, now
            )

        label = "unknown"
        try:
            cap = Capability(capability)
        except ValueError:
            return out(Effect.DENY, "unknown_capability")
        label = str(cap)
        if cap not in descriptor.capabilities:
            return out(Effect.DENY, "capability_not_declared")
        if cap is Capability.MERGE:
            return out(Effect.DENY, "hard_deny")
        if cap in (Capability.GIT_PUSH, Capability.GIT_COMMIT):
            if not _plain_ref(target):
                return out(Effect.DENY, "invalid_target")
            if _protected(target, self.policy.protected_branches):
                return out(Effect.DENY, "hard_deny")
        if cap is Capability.WRITE_WORKSPACE and not self._inside_workspace(target):
            return out(Effect.DENY, "workspace_not_isolated")
        if cap in PRIVILEGED:
            matching = [g for g in self._grants if g.capability is cap]
            exact = [g for g in matching if g.agent_id == agent and g.target == target]
            valid = [g for g in exact if g.expires_at > now]
            if valid:
                grant = min(valid, key=lambda g: g.grant_id)
                return self._with_budget(
                    out, cost, Effect.ALLOW, "grant_valid", grant.grant_id
                )
            if exact:
                return out(Effect.DENY, "grant_expired")
            if matching:
                return out(Effect.DENY, "grant_scope_mismatch")
            return out(Effect.REQUIRE_APPROVAL, "approval_required")
        if cap in READ_ONLY:
            return self._with_budget(out, cost, Effect.ALLOW, "read_allowed")
        return out(Effect.DENY, "default_deny")  # pragma: no cover - insiemi esaustivi

    def _with_budget(self, out, cost, effect, reason, grant=None):
        if self.ledger is not None:
            exceeded = self.ledger.try_consume(cost)
            if exceeded is not None:
                return out(Effect.DENY, "budget_exceeded")
        return out(effect, reason, grant)

    def _inside_workspace(self, target: str) -> bool:
        root = self.policy.workspace_root
        if root is None:
            return False
        try:
            resolved = (root / target).resolve()
            return resolved.is_relative_to(root.resolve())
        except (OSError, ValueError):
            return False


# ── gateway ─────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True, slots=True)
class ToolSpec:
    """Strumento in sola lettura: capacità richiesta e costo dichiarato sul budget."""

    name: str
    capability: Capability
    processes: int = 0
    external_calls: int = 0
    description: str = ""


ToolRunner = Callable[
    [str, Mapping[str, Any], float | None], Awaitable[Mapping[str, Any]]
]


class ToolGateway:
    """Superficie ``context.tools`` di un agente: valuta, consuma il budget, esegue.

    ``runner`` esegue davvero (in produzione: processo terminabile, vedi
    ``agents.tools``); il timeout è il minimo fra scadenza dello step e budget residuo.
    """

    def __init__(
        self,
        descriptor: AgentDescriptor,
        evaluator: PolicyEvaluator,
        specs: Mapping[str, ToolSpec],
        runner: ToolRunner,
        deadline: Deadline | None = None,
    ) -> None:
        self._descriptor = descriptor
        self._evaluator = evaluator
        self._specs = dict(specs)
        self._runner = runner
        self._deadline = deadline or Deadline(None)

    def names(self) -> tuple[str, ...]:
        return tuple(sorted(self._specs))

    async def call(self, tool: str, args: Mapping[str, Any]) -> Mapping[str, Any]:
        spec = self._specs.get(tool)
        if spec is None:
            raise LookupError("tool_unavailable")
        args = json_payload(dict(args), code="invalid_tool_args")
        cost = Cost(1, spec.processes, spec.external_calls)
        decision = self._evaluator.evaluate(
            self._descriptor, spec.capability, f"tool:{tool}", cost=cost
        )
        if not decision.allowed:
            raise PolicyDenied(decision)
        timeouts = [self._deadline.remaining()]
        if self._evaluator.ledger is not None:
            timeouts.append(self._evaluator.ledger.remaining_seconds())
        known = [t for t in timeouts if t is not None]
        return await self._runner(tool, args, min(known) if known else None)


class ActionGateway:
    """Superficie ``context.actions``: in M5 nessun esecutore mutante è registrato.

    Restituisce sempre la decisione; ``allow`` non basta a mutare (``action_unavailable``)
    finché workspace isolato (F033) e approvazione umana (F036) non esistono.
    """

    def __init__(self, descriptor: AgentDescriptor, evaluator: PolicyEvaluator) -> None:
        self._descriptor = descriptor
        self._evaluator = evaluator

    async def request(self, action: str, target: str) -> PolicyDecision:
        await asyncio.sleep(0)
        decision = self._evaluator.evaluate(self._descriptor, action, target)
        if decision.allowed:
            raise PolicyDenied(
                self._evaluator.record(
                    PolicyDecision(
                        Effect.DENY,
                        "action_unavailable",
                        decision.capability,
                        decision.agent_id,
                        decision.target,
                        decision.grant_id,
                        decision.limits,
                        decision.decided_at,
                    )
                )
            )
        return decision
