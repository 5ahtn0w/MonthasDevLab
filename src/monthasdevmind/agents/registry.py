"""F019 — registro degli agenti: registrazione esplicita, risoluzione deterministica.

- Nessun import dinamico né discovery di plugin: si registrano solo classi o factory
  passate dal codice chiamante (la discovery da entry point resta una fase futura).
- Il descrittore si **congela alla registrazione** (nome, versione, capacità, priorità):
  le politiche F023 leggono quello, mai l'attributo ``capabilities`` a runtime.
- Nome confrontato in minuscolo, preservato per la visualizzazione; ``nome+versione``
  duplicato rifiutato salvo ``replace=True``.
- Versioni confrontate come tuple numeriche (``1.10`` > ``1.9``).
- Risoluzione per capacità: priorità decrescente, poi versione decrescente, poi nome
  crescente (tie-break documentato). Con ``strict=True`` un pari merito in testa è un
  errore che elenca i candidati.
- ``freeze()`` dopo il bootstrap: ogni modifica successiva è rifiutata.
- Un controllo di registrazione (``RegistrationCheck``, fornito da F023) può rifiutare
  agenti con capacità non consentite.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

from monthasdevmind.agents.base import BaseAgent, Capability

__all__ = [
    "AgentDescriptor",
    "AgentNotFoundError",
    "AgentRegistry",
    "AmbiguousCapabilityError",
    "RegistrationCheck",
    "RegistrationRefusedError",
    "RegistryError",
]

SCHEMA_VERSION = 1


class RegistryError(Exception):
    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code


class AgentNotFoundError(RegistryError, LookupError):
    pass


class AmbiguousCapabilityError(RegistryError):
    def __init__(self, capability: str, candidates: list[str]) -> None:
        super().__init__("ambiguous_capability", ", ".join(candidates))
        self.capability = capability
        self.candidates = candidates


class RegistrationRefusedError(RegistryError):
    pass


def parse_version(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in text.split("."))


@dataclass(frozen=True, slots=True)
class AgentDescriptor:
    """Identità serializzabile di un agente registrato: niente istanza, niente segreti."""

    name: str
    version: str
    capabilities: frozenset[Capability]
    priority: int = 0
    description: str = ""

    @property
    def key(self) -> str:
        return self.name.lower()

    @property
    def agent_id(self) -> str:
        return f"{self.key}@{self.version}"

    @property
    def version_tuple(self) -> tuple[int, ...]:
        return parse_version(self.version)

    def to_json(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "id": self.agent_id,
            "name": self.name,
            "version": self.version,
            "capabilities": sorted(str(c) for c in self.capabilities),
            "priority": self.priority,
            "description": self.description,
        }


class RegistrationCheck(Protocol):
    """Restituisce un reason code se la registrazione va rifiutata, altrimenti ``None``."""

    def check_registration(self, descriptor: AgentDescriptor) -> str | None: ...


AgentFactory = Callable[[], BaseAgent]


@dataclass(frozen=True, slots=True)
class _Entry:
    descriptor: AgentDescriptor
    factory: AgentFactory


class AgentRegistry:
    def __init__(self, check: RegistrationCheck | None = None) -> None:
        self._entries: dict[tuple[str, tuple[int, ...]], _Entry] = {}
        self._frozen = False
        self._check = check

    @property
    def frozen(self) -> bool:
        return self._frozen

    def freeze(self) -> None:
        self._frozen = True

    def _mutable(self) -> None:
        if self._frozen:
            raise RegistryError("registry_frozen")

    def register(
        self,
        agent: type[BaseAgent],
        *,
        factory: AgentFactory | None = None,
        priority: int = 0,
        replace: bool = False,
    ) -> AgentDescriptor:
        """Registra una classe di agente (istanziata da ``factory`` o senza argomenti)."""
        self._mutable()
        if not (isinstance(agent, type) and issubclass(agent, BaseAgent)):
            raise RegistryError("not_an_agent_class")
        descriptor = AgentDescriptor(
            name=agent.name,
            version=agent.version,
            capabilities=frozenset(agent.capabilities),
            priority=int(priority),
            description=agent.description,
        )
        if self._check is not None:
            reason = self._check.check_registration(descriptor)
            if reason is not None:
                raise RegistrationRefusedError(reason, descriptor.agent_id)
        key = (descriptor.key, descriptor.version_tuple)
        if key in self._entries and not replace:
            raise RegistryError("duplicate_agent", descriptor.agent_id)
        self._entries[key] = _Entry(descriptor, factory or agent)
        return descriptor

    def unregister(self, name: str, version: str | None = None) -> None:
        self._mutable()
        key = self._key(name, version)
        del self._entries[key]

    def _key(self, name: str, version: str | None) -> tuple[str, tuple[int, ...]]:
        wanted = name.lower()
        keys = [k for k in self._entries if k[0] == wanted]
        if version is not None:
            keys = [k for k in keys if k[1] == parse_version(version)]
        if not keys:
            raise AgentNotFoundError("agent_not_found", f"{name}@{version or '*'}")
        return max(keys, key=lambda k: k[1])

    def get(self, name: str, version: str | None = None) -> AgentDescriptor:
        """Descrittore di ``name`` (la versione più alta se ``version`` è omessa)."""
        return self._entries[self._key(name, version)].descriptor

    def create(self, name: str, version: str | None = None) -> BaseAgent:
        """Istanza nuova dell'agente; il descrittore resta quello congelato."""
        entry = self._entries[self._key(name, version)]
        instance = entry.factory()
        if not isinstance(instance, BaseAgent) or instance.agent_id != (
            entry.descriptor.agent_id
        ):
            raise RegistryError("factory_mismatch", entry.descriptor.agent_id)
        return instance

    def list_descriptors(self) -> list[AgentDescriptor]:
        return [
            self._entries[k].descriptor
            for k in sorted(self._entries, key=lambda k: (k[0], k[1]))
        ]

    def find_by_capability(self, capability: Capability | str) -> list[AgentDescriptor]:
        """Candidati in ordine di risoluzione: priorità ↓, versione ↓, nome ↑."""
        cap = Capability(capability)
        found = [
            e.descriptor
            for e in self._entries.values()
            if cap in e.descriptor.capabilities
        ]
        return sorted(found, key=_resolution_order)

    def resolve(self, capability: Capability | str, *, strict: bool = False):
        candidates = self.find_by_capability(capability)
        if not candidates:
            raise AgentNotFoundError("no_agent_for_capability", str(capability))
        if strict and len(candidates) > 1:
            first, second = candidates[0], candidates[1]
            if first.priority == second.priority:
                tied = [c.agent_id for c in candidates if c.priority == first.priority]
                raise AmbiguousCapabilityError(str(capability), tied)
        return candidates[0]


def _resolution_order(d: AgentDescriptor):
    return (-d.priority, tuple(-p for p in d.version_tuple), d.key)
