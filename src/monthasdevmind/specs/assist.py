"""Protocollo ``AssistProvider`` (decisione D1): l'unico punto da cui E09 può interrogare
un modello.

E09 non contiene nessun provider concreto e non importa SDK: un provider va costruito
altrove e iniettato. Senza provider ogni funzione lavora a regole. Il testo delle
specifiche viaggia solo in ``AssistRequest.data``, separato dalle istruzioni, che sono
costanti; la risposta è un dato non fidato e chi la riceve la valida prima di usarla.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from monthasdevmind.observability import redact
from monthasdevmind.specs.models import SpecificationError

__all__ = [
    "ASSIST_STATUSES",
    "AssistError",
    "AssistProvider",
    "AssistRequest",
    "AssistResponse",
    "prepare_data",
]

#: valori di ``assist_status``: non richiesto, usato, non disponibile, fallito
ASSIST_STATUSES = ("not_requested", "used", "unavailable", "failed")


class AssistError(SpecificationError):
    """Il provider non ha risposto o ha risposto in modo inutilizzabile."""

    def __init__(self, reason_code: str = "assist_failed") -> None:
        super().__init__(reason_code)


@dataclass(frozen=True, slots=True)
class AssistRequest:
    """Richiesta a un provider: nessun campo per chiavi o credenziali."""

    task: str
    instructions: str
    data: str
    max_output_tokens: int = 2048


@dataclass(frozen=True, slots=True)
class AssistResponse:
    text: str
    usage: Mapping[str, int] | None = None


@runtime_checkable
class AssistProvider(Protocol):
    name: str

    def complete(self, request: AssistRequest) -> AssistResponse: ...


def prepare_data(text: str) -> str:
    """Testo pronto per ``AssistRequest.data``: i segreti riconoscibili sono oscurati."""
    return redact(text)
