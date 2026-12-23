"""F018 — contratto comune, asincrono e testabile degli agenti.

Un agente è una sottoclasse di :class:`BaseAgent` con ``name``, ``version`` e
``capabilities`` dichiarati in classe e un ``async execute(request, context)``. Non si
chiama mai ``execute`` direttamente: lo si esegue con :func:`run_agent`, il confine che

- valida la richiesta prima di eseguire;
- esegue l'agente in un task figlio sotto la scadenza del contesto;
- distingue ``timed_out`` (scadenza del confine), ``cancelled`` (annullamento cooperativo)
  e ``failed`` (eccezione dell'agente, anche un ``TimeoutError`` sollevato da lui);
- converte ogni eccezione in diagnostica tipizzata con l'ID di correlazione, senza il
  messaggio grezzo (che potrebbe contenere segreti): solo la classe e un testo redatto;
- rifiuta un risultato che afferma qualcosa senza evidenza (``Claim`` senza ``Evidence``)
  quando la richiesta lo esige (predefinito).

Il contesto separa due superfici: ``tools`` (servizi in sola lettura: ricerca, simboli,
impatto, qualità) e ``actions`` (il gateway delle azioni mutanti). Entrambe passano dalle
politiche F023; il contesto non espone servizi grezzi, l'evaluator né i grant.

Serializzazione: ``to_json()`` con ``schema_version``; datetime UTC ISO-8601; collezioni
ordinate in modo deterministico.
"""

from __future__ import annotations

import abc
import asyncio
import json
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from types import MappingProxyType
from typing import Any, ClassVar, Protocol

from monthasdevmind.observability import operation, redact

__all__ = [
    "AgentCancelled",
    "AgentContext",
    "AgentRequest",
    "AgentResult",
    "AgentStatus",
    "BaseAgent",
    "CancellationToken",
    "Capability",
    "Claim",
    "Deadline",
    "Diagnostic",
    "Evidence",
    "NoActions",
    "NoTools",
    "RequestValidationError",
    "run_agent",
]

SCHEMA_VERSION = 1
_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,63}$")
_VERSION = re.compile(r"^\d+(\.\d+){0,3}$")
MAX_OBJECTIVE = 2000
MAX_PAYLOAD_BYTES = 64 * 1024


class Capability(StrEnum):
    """Capacità che un agente può dichiarare; le politiche F023 decidono sul loro uso."""

    READ_REPOSITORY = "read_repository"
    SEARCH_KNOWLEDGE = "search_knowledge"
    RUN_TESTS = "run_tests"
    WRITE_WORKSPACE = "write_workspace"
    WRITE_MEMORY = "write_memory"
    GIT_COMMIT = "git_commit"
    GIT_PUSH = "git_push"
    MERGE = "merge"


#: Sola lettura: le uniche ammesse senza grant (se dichiarate dall'agente).
READ_ONLY = frozenset({Capability.READ_REPOSITORY, Capability.SEARCH_KNOWLEDGE})
#: Tutto il resto muta qualcosa o esegue codice della repo (``run_tests``).
PRIVILEGED = frozenset(set(Capability) - READ_ONLY)


class AgentStatus(StrEnum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"
    TIMED_OUT = "timed_out"
    NEEDS_INPUT = "needs_input"


class RequestValidationError(ValueError):
    """Richiesta o risultato fuori contratto; ``code`` è un reason code stabile."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class AgentCancelled(Exception):
    """Sollevata da :meth:`CancellationToken.raise_if_cancelled`: diventa ``cancelled``."""


def utc_now() -> datetime:
    return datetime.now(UTC)


def _iso(moment: datetime) -> str:
    return (
        moment.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    )


def json_payload(value: Any, *, limit: int = MAX_PAYLOAD_BYTES, code: str) -> Any:
    """Copia profonda JSON-compatibile (chiavi stringa, niente NaN) entro ``limit`` byte."""

    def check_keys(item: Any) -> None:
        if isinstance(item, Mapping):
            for key, sub in item.items():
                if not isinstance(key, str):
                    raise RequestValidationError(code)
                check_keys(sub)
        elif isinstance(item, (list, tuple)):
            for sub in item:
                check_keys(sub)

    try:
        check_keys(value)
        text = json.dumps(value, allow_nan=False, ensure_ascii=False, sort_keys=True)
    except (TypeError, ValueError, RecursionError) as error:
        raise RequestValidationError(code) from error
    if len(text.encode("utf-8")) > limit:
        raise RequestValidationError(code.replace("invalid", "too_large", 1))
    return json.loads(text)


# ── evidenza e affermazioni ─────────────────────────────────────────────────────────


@dataclass(frozen=True, slots=True)
class Evidence:
    """Riferimento verificabile (file, simbolo, risultato di uno strumento), mai contenuto."""

    kind: str  # file | symbol | search | tool | finding
    ref: str
    line: int | None = None
    detail: str = ""

    def __post_init__(self) -> None:
        if not self.kind or not self.ref or len(self.ref) > 512:
            raise RequestValidationError("invalid_evidence")
        if self.line is not None and self.line < 0:
            raise RequestValidationError("invalid_evidence")

    def sort_key(self) -> tuple[str, str, int, str]:
        """Ordine deterministico anche fra riferimenti con e senza riga."""
        return (
            self.kind,
            self.ref,
            -1 if self.line is None else self.line,
            self.detail,
        )

    def to_json(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "ref": self.ref,
            "line": self.line,
            "detail": self.detail,
        }


@dataclass(frozen=True, slots=True)
class Claim:
    """Affermazione su un soggetto: due agenti in disaccordo = stesso subject, verdetto diverso."""

    subject: str
    verdict: str
    evidence: tuple[Evidence, ...] = ()
    detail: str = ""

    def to_json(self) -> dict[str, Any]:
        return {
            "subject": self.subject,
            "verdict": self.verdict,
            "detail": self.detail,
            "evidence": [
                e.to_json() for e in sorted(self.evidence, key=Evidence.sort_key)
            ],
        }


@dataclass(frozen=True, slots=True)
class Diagnostic:
    code: str
    severity: str = "error"  # error | warning | info
    detail: str = ""
    correlation_id: str | None = None

    def to_json(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "severity": self.severity,
            "detail": redact(self.detail),
            "correlation_id": self.correlation_id,
        }


# ── richiesta, risultato ────────────────────────────────────────────────────────────


@dataclass(frozen=True, slots=True)
class AgentRequest:
    id: str
    objective: str
    inputs: Mapping[str, Any] = field(default_factory=dict)
    constraints: Mapping[str, Any] = field(default_factory=dict)
    correlation_id: str | None = None

    def validated(self) -> AgentRequest:
        """Copia immutabile e validata; ``RequestValidationError`` con reason code."""
        if not isinstance(self.id, str) or not _ID.match(self.id):
            raise RequestValidationError("invalid_request_id")
        objective = self.objective.strip() if isinstance(self.objective, str) else ""
        if not objective or len(objective) > MAX_OBJECTIVE:
            raise RequestValidationError("invalid_objective")
        if self.correlation_id is not None and not _ID.match(str(self.correlation_id)):
            raise RequestValidationError("invalid_correlation_id")
        if not isinstance(self.inputs, Mapping):
            raise RequestValidationError("invalid_inputs")
        if not isinstance(self.constraints, Mapping):
            raise RequestValidationError("invalid_constraints")
        inputs = json_payload(dict(self.inputs), code="invalid_inputs")
        constraints = json_payload(dict(self.constraints), code="invalid_constraints")
        return AgentRequest(
            self.id,
            objective,
            MappingProxyType(inputs),
            MappingProxyType(constraints),
            self.correlation_id,
        )

    @property
    def requires_evidence(self) -> bool:
        return bool(self.constraints.get("require_evidence", True))

    def to_json(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "id": self.id,
            "objective": self.objective,
            "inputs": dict(self.inputs),
            "constraints": dict(self.constraints),
            "correlation_id": self.correlation_id,
        }


@dataclass(frozen=True, slots=True)
class AgentResult:
    """Esito strutturato. ``complete`` è vero solo se l'agente ha guardato tutto ciò che doveva."""

    status: AgentStatus
    summary: str
    claims: tuple[Claim, ...] = ()
    artifacts: Mapping[str, Any] = field(default_factory=dict)
    evidence: tuple[Evidence, ...] = ()
    diagnostics: tuple[Diagnostic, ...] = ()
    complete: bool = True
    agent_id: str = ""
    started_at: datetime | None = None
    completed_at: datetime | None = None

    def to_json(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "agent_id": self.agent_id,
            "status": str(self.status),
            "complete": self.complete,
            "summary": redact(self.summary),
            "claims": [c.to_json() for c in self.claims],
            "artifacts": dict(self.artifacts),
            "evidence": [
                e.to_json() for e in sorted(self.evidence, key=Evidence.sort_key)
            ],
            "diagnostics": [d.to_json() for d in self.diagnostics],
            "started_at": _iso(self.started_at) if self.started_at else None,
            "completed_at": _iso(self.completed_at) if self.completed_at else None,
        }


# ── contesto ────────────────────────────────────────────────────────────────────────


class CancellationToken:
    """Annullamento cooperativo: l'agente controlla, il confine aspetta anche l'evento."""

    def __init__(self) -> None:
        self._cancelled = False
        self._waiters: list[asyncio.Event] = []
        self._children: list[CancellationToken] = []

    def child(self) -> CancellationToken:
        """Token figlio: l'annullamento scende dal padre al figlio, mai il contrario.
        Ogni agente riceve il suo, così non può annullare il lavoro degli altri."""
        token = CancellationToken()
        if self._cancelled:
            token._cancelled = True
        else:
            self._children.append(token)
        return token

    @property
    def cancelled(self) -> bool:
        return self._cancelled

    def cancel(self) -> None:
        self._cancelled = True
        for event in self._waiters:
            event.set()
        for token in self._children:
            token.cancel()

    def raise_if_cancelled(self) -> None:
        if self._cancelled:
            raise AgentCancelled()

    async def wait(self) -> None:
        event = asyncio.Event()
        if self._cancelled:
            return
        self._waiters.append(event)
        try:
            await event.wait()
        finally:
            self._waiters.remove(event)


@dataclass(frozen=True, slots=True)
class Deadline:
    """Scadenza su orologio monotono iniettabile; ``None`` = nessuna scadenza."""

    at: float | None
    clock: Callable[[], float] = field(
        default=lambda: asyncio.get_running_loop().time()
    )

    @classmethod
    def after(cls, seconds: float | None, clock: Callable[[], float] | None = None):
        clock = clock or (lambda: asyncio.get_running_loop().time())
        return cls(None if seconds is None else clock() + seconds, clock)

    def remaining(self) -> float | None:
        if self.at is None:
            return None
        return max(0.0, self.at - self.clock())

    def expired(self) -> bool:
        remaining = self.remaining()
        return remaining is not None and remaining <= 0


class ToolAccess(Protocol):
    """Servizi in sola lettura legati a un agente (implementazione: F023 ``ToolGateway``)."""

    async def call(self, tool: str, args: Mapping[str, Any]) -> Mapping[str, Any]: ...

    def names(self) -> tuple[str, ...]: ...


class ActionAccess(Protocol):
    """Gateway delle azioni mutanti (F023): ogni richiesta passa dall'evaluator."""

    async def request(self, action: str, target: str) -> Any: ...


class NoTools:
    """Nessuno strumento disponibile: ogni chiamata è un errore esplicito, non un vuoto."""

    async def call(self, tool: str, args: Mapping[str, Any]) -> Mapping[str, Any]:
        raise LookupError("tool_unavailable")

    def names(self) -> tuple[str, ...]:
        return ()


class NoActions:
    """Nessuna azione mutante possibile: il default di un contesto."""

    async def request(self, action: str, target: str) -> Any:
        raise PermissionError("action_gateway_unavailable")


@dataclass(frozen=True, slots=True)
class AgentContext:
    """Contesto read-only senza segreti. Non è una sandbox: l'agente gira nello stesso
    processo, e chi vuole può risalire dai gateway al valutatore (``context.actions``) o
    al lanciatore degli strumenti (``context.tools``). La policy ferma un agente che
    sbaglia, non uno scritto per aggirarla: il codice di un agente va trattato come
    codice fidato, e un agente non fidato va eseguito in un processo separato."""

    correlation_id: str | None = None
    deadline: Deadline = field(default_factory=lambda: Deadline(None))
    cancellation: CancellationToken = field(default_factory=CancellationToken)
    tools: ToolAccess = field(default_factory=NoTools)
    actions: ActionAccess = field(default_factory=NoActions)
    settings: Mapping[str, Any] = field(default_factory=dict)
    clock: Callable[[], datetime] = utc_now

    def __post_init__(self) -> None:
        settings = json_payload(dict(self.settings), code="invalid_settings")
        object.__setattr__(self, "settings", MappingProxyType(settings))


# ── agente e confine ────────────────────────────────────────────────────────────────


class BaseAgent(abc.ABC):
    """Base di ogni agente: identità stabile (``name@version``) e capacità dichiarate."""

    name: ClassVar[str]
    version: ClassVar[str]
    capabilities: ClassVar[frozenset[Capability]] = frozenset()
    description: ClassVar[str] = ""

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        if "name" not in cls.__dict__ and "version" not in cls.__dict__:
            return  # base intermedia senza identità propria
        if not _NAME.match(getattr(cls, "name", "") or ""):
            raise TypeError(f"{cls.__name__}: nome agente non valido")
        if not _VERSION.match(getattr(cls, "version", "") or ""):
            raise TypeError(f"{cls.__name__}: versione agente non valida")
        caps = frozenset(Capability(c) for c in cls.capabilities)
        cls.capabilities = caps

    @property
    def agent_id(self) -> str:
        return f"{self.name.lower()}@{self.version}"

    @abc.abstractmethod
    async def execute(
        self, request: AgentRequest, context: AgentContext
    ) -> AgentResult:
        """Lavoro dell'agente. Può sollevare: il confine lo converte in diagnostica."""


def _stamp(result: AgentResult, agent_id: str, started: datetime, ended: datetime):
    complete = result.complete and result.status is AgentStatus.SUCCEEDED
    return AgentResult(
        status=result.status,
        summary=result.summary,
        claims=tuple(result.claims),
        artifacts=MappingProxyType(dict(result.artifacts)),
        evidence=tuple(sorted(result.evidence, key=Evidence.sort_key)),
        diagnostics=tuple(result.diagnostics),
        complete=complete,
        agent_id=agent_id,
        started_at=started,
        completed_at=ended,
    )


def _failure(status: AgentStatus, code: str, detail: str, cid: str | None):
    return AgentResult(
        status=status,
        summary=code,
        diagnostics=(Diagnostic(code, "error", detail, cid),),
        complete=False,
    )


def _check_result(result: Any, request: AgentRequest) -> AgentResult:
    if not isinstance(result, AgentResult) or not isinstance(
        result.status, AgentStatus
    ):
        raise RequestValidationError("invalid_result")
    if not isinstance(result.summary, str) or not result.summary.strip():
        raise RequestValidationError("invalid_result")
    json_payload(dict(result.artifacts), code="invalid_artifacts")
    # i tipi si controllano al confine: un claim malformato non arriva all'orchestratore
    for claim in result.claims:
        if (
            not isinstance(claim, Claim)
            or not isinstance(claim.subject, str)
            or not isinstance(claim.verdict, str)
            or not isinstance(claim.detail, str)
            or not all(isinstance(e, Evidence) for e in claim.evidence)
        ):
            raise RequestValidationError("invalid_result")
    if not all(isinstance(e, Evidence) for e in result.evidence) or not all(
        isinstance(d, Diagnostic) for d in result.diagnostics
    ):
        raise RequestValidationError("invalid_result")
    if request.requires_evidence and any(not c.evidence for c in result.claims):
        raise RequestValidationError("claim_without_evidence")
    return result


async def run_agent(
    agent: BaseAgent, request: AgentRequest, context: AgentContext
) -> AgentResult:
    """Esegue ``agent`` al confine: il risultato è sempre un :class:`AgentResult`.

    L'annullamento del task chiamante si propaga (dopo aver annullato il figlio); quello
    del token cooperativo diventa ``cancelled``.
    """
    started = context.clock()
    cid = request.correlation_id or context.correlation_id
    # la firma si legge PRIMA di eseguire: un agente non si rinomina mentre lavora
    agent_id = agent.agent_id
    try:
        request = request.validated()
    except RequestValidationError as error:
        result = _failure(AgentStatus.FAILED, error.code, "", cid)
        return _stamp(result, agent_id, started, context.clock())

    with operation("agent_execute", component="agents", correlation_id=cid) as info:
        info["agent"] = agent_id
        if context.cancellation.cancelled:
            result = _failure(AgentStatus.CANCELLED, "cancelled", "", cid)
        else:
            result = await _supervise(agent, request, context, cid)
        info["status"] = str(result.status)
    return _stamp(result, agent_id, started, context.clock())


async def _supervise(agent, request, context, cid) -> AgentResult:
    child = asyncio.ensure_future(agent.execute(request, context))
    cancel_wait = asyncio.ensure_future(context.cancellation.wait())
    try:
        done, _ = await asyncio.wait(
            {child, cancel_wait},
            timeout=context.deadline.remaining(),
            return_when=asyncio.FIRST_COMPLETED,
        )
    except asyncio.CancelledError:
        await _stop(child)
        raise
    finally:
        cancel_wait.cancel()
    if child not in done:
        await _stop(child)
        if context.cancellation.cancelled:
            return _failure(AgentStatus.CANCELLED, "cancelled", "", cid)
        return _failure(AgentStatus.TIMED_OUT, "deadline_exceeded", "", cid)
    try:
        return _check_result(child.result(), request)
    except AgentCancelled:
        return _failure(AgentStatus.CANCELLED, "cancelled", "", cid)
    except asyncio.CancelledError:
        return _failure(AgentStatus.CANCELLED, "cancelled", "", cid)
    except RequestValidationError as error:
        return _failure(AgentStatus.FAILED, error.code, "", cid)
    except Exception as error:  # noqa: BLE001 - il confine converte, non sopprime
        detail = f"{type(error).__name__}: {redact(str(error), home='')[:200]}"
        return _failure(AgentStatus.FAILED, "agent_exception", detail, cid)


STOP_GRACE_SECONDS = 0.5


async def _stop(task: asyncio.Future) -> None:
    """Annulla il figlio e lo aspetta per un tempo limitato: un agente che ingoia
    l'annullamento non tiene fermo il confine oltre la scadenza. Il suo esito si scarta,
    quello vero (timed_out/cancelled) lo scrive il chiamante. Limite: un agente che non
    cede mai il controllo al ciclo degli eventi non si può fermare da qui."""
    task.cancel()
    await asyncio.wait({task}, timeout=STOP_GRACE_SECONDS)
    if task.done() and not task.cancelled():
        task.exception()  # esito scartato apposta: niente «exception never retrieved»
