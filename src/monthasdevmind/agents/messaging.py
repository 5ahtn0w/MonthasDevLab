"""F021 — messaggi tipizzati e tracciabili fra orchestratore e agenti.

Baseline in memoria, consegna **at-most-once**, FIFO per destinatario. Ogni
``publish`` restituisce una :class:`Receipt`: nessun messaggio sparisce in silenzio.

- Tipi: ``request``, ``result``, ``event``, ``error``, ``needs_input``.
- ``correlation_id`` sempre obbligatorio; ``causation_id`` obbligatorio per i messaggi
  derivati (``result``, ``error``, ``needs_input``): :meth:`AgentMessage.derive` lo
  imposta all'ID del messaggio che li ha causati.
- Payload JSON-compatibile (chiavi stringa, niente NaN), copiato alla pubblicazione e
  limitato in byte UTF-8; versione di schema verificata. Un payload che contiene un
  segreto riconoscibile è rifiutato (``secret_in_payload``); gli altri campi di testo
  hanno un tetto di ``MAX_FIELD_CHARS``.
- Coda piena → ricevuta ``rejected queue_full`` (backpressure esplicita, il mittente
  decide). Destinatario sconosciuto → dead-letter in memoria con tetto; dead-letter piena
  → ricevuta ``dropped`` e contatore, mai uno scarto muto.
- Destinatari ``system.*`` riservati: solo i mittenti autorizzati (l'orchestratore).
- Il log riporta ID, tipo, mittente, destinatario e dimensione: mai il payload.
- Nessuna persistenza (arriverà con F022/F027).

Limiti dichiarati (revisione del 23/12):
- **il mittente è autodichiarato.** Il bus è un componente interno fidato: lo tiene solo
  l'orchestratore, che pubblica anche a nome degli agenti. Chi ha il bus in mano può
  dichiararsi chiunque, rispondere a nome di un altro e leggerne la coda; il controllo
  sui destinatari ``system.*`` protegge da un errore, non da un avversario. Per questo il
  bus NON va mai messo nel contesto di un agente (lo verifica un test); il giorno in cui
  serve, vanno prima introdotti punti di accesso legati all'identità;
- **un solo ricevente in attesa per destinatario**: due ``receive`` contemporanei sulla
  stessa coda condividono lo stesso segnale e il secondo può tornare ``None`` prima del
  suo timeout.
"""

from __future__ import annotations

import asyncio
import json
import uuid
from collections import deque
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any, Protocol

from monthasdevmind.agents.base import RequestValidationError, json_payload, utc_now
from monthasdevmind.observability import get_logger, log_event, redact

__all__ = [
    "AgentMessage",
    "InMemoryMessageBus",
    "MessageBus",
    "MessageType",
    "Receipt",
]

SCHEMA_VERSION = 1
RESERVED_PREFIX = "system."
MAX_FIELD_CHARS = 256
_DERIVED = frozenset({"result", "error", "needs_input"})
_LOG = get_logger("agents.messaging")


class MessageType(StrEnum):
    REQUEST = "request"
    RESULT = "result"
    EVENT = "event"
    ERROR = "error"
    NEEDS_INPUT = "needs_input"


@dataclass(frozen=True, slots=True)
class AgentMessage:
    type: MessageType
    sender: str
    recipient: str
    payload: Mapping[str, Any]
    correlation_id: str
    causation_id: str | None = None
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    schema_version: int = SCHEMA_VERSION
    created_at: datetime = field(default_factory=utc_now)

    def derive(
        self, type: MessageType | str, payload: Mapping[str, Any], *, sender: str
    ) -> AgentMessage:
        """Risposta o evento causato da questo messaggio, con la stessa correlazione."""
        return AgentMessage(
            MessageType(type),
            sender,
            self.sender,
            payload,
            self.correlation_id,
            self.id,
        )

    def to_json(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "id": self.id,
            "type": str(self.type),
            "sender": self.sender,
            "recipient": self.recipient,
            "correlation_id": self.correlation_id,
            "causation_id": self.causation_id,
            "created_at": self.created_at.isoformat(),
            "payload": dict(self.payload),
        }


@dataclass(frozen=True, slots=True)
class Receipt:
    message_id: str
    status: str  # delivered | rejected | dead_lettered | dropped
    reason: str = ""

    @property
    def delivered(self) -> bool:
        return self.status == "delivered"


class MessageBus(Protocol):
    def register(self, recipient: str) -> None: ...

    def publish(self, message: AgentMessage) -> Receipt: ...

    async def receive(
        self, recipient: str, timeout: float | None = None
    ) -> AgentMessage | None: ...


class InMemoryMessageBus:
    def __init__(
        self,
        *,
        max_queue: int = 100,
        max_dead_letters: int = 100,
        max_payload_bytes: int = 64 * 1024,
        privileged_senders: Iterable[str] = ("orchestrator",),
    ) -> None:
        if max_queue < 1 or max_dead_letters < 0 or max_payload_bytes < 2:
            raise ValueError("invalid_bus_limits")
        self.max_queue = max_queue
        self.max_dead_letters = max_dead_letters
        self.max_payload_bytes = max_payload_bytes
        self._privileged = frozenset(privileged_senders)
        self._queues: dict[str, deque[AgentMessage]] = {}
        self._signals: dict[str, asyncio.Event] = {}
        self.dead_letters: deque[AgentMessage] = deque()
        self.counters = {
            "delivered": 0,
            "rejected": 0,
            "dead_lettered": 0,
            "dropped": 0,
        }

    def register(self, recipient: str) -> None:
        if not recipient or not isinstance(recipient, str):
            raise ValueError("invalid_recipient")
        self._queues.setdefault(recipient, deque())

    def _receipt(self, message_id: str, status: str, reason: str = "") -> Receipt:
        self.counters[status] += 1
        return Receipt(message_id, status, reason)

    def _validate(self, message: AgentMessage) -> AgentMessage:
        if message.schema_version != SCHEMA_VERSION:
            raise RequestValidationError("unsupported_schema_version")
        mtype = MessageType(message.type)
        if not message.sender or not message.recipient:
            raise RequestValidationError("invalid_address")
        if not message.correlation_id:
            raise RequestValidationError("missing_correlation_id")
        # il tetto in byte vale per tutto il messaggio, non solo per il payload
        for value in (
            message.sender,
            message.recipient,
            message.correlation_id,
            message.causation_id or "",
            message.id or "",
        ):
            if not isinstance(value, str) or len(value) > MAX_FIELD_CHARS:
                raise RequestValidationError("field_too_large")
        if str(mtype) in _DERIVED and not message.causation_id:
            raise RequestValidationError("missing_causation_id")
        payload = json_payload(
            dict(message.payload),
            limit=self.max_payload_bytes,
            code="invalid_payload",
        )
        text = json.dumps(payload, ensure_ascii=False, default=str)
        if redact(text, home="") != text:
            raise RequestValidationError("secret_in_payload")
        return AgentMessage(
            mtype,
            message.sender,
            message.recipient,
            payload,
            message.correlation_id,
            message.causation_id,
            message.id,
            message.schema_version,
            message.created_at,
        )

    def publish(self, message: AgentMessage) -> Receipt:
        """Sincrono (nessun ``await``): verifica e accodamento sono un passo atomico."""
        mid = getattr(message, "id", "") or "unknown"
        try:
            message = self._validate(message)
        except (RequestValidationError, ValueError, TypeError) as error:
            code = getattr(error, "code", "invalid_message")
            return self._logged(message, self._receipt(mid, "rejected", code))
        if message.recipient.startswith(RESERVED_PREFIX) and (
            message.sender not in self._privileged
        ):
            return self._logged(
                message, self._receipt(mid, "rejected", "reserved_recipient")
            )
        queue = self._queues.get(message.recipient)
        if queue is None:
            if len(self.dead_letters) >= self.max_dead_letters:
                receipt = self._receipt(mid, "dropped", "dead_letter_full")
            else:
                self.dead_letters.append(message)
                receipt = self._receipt(mid, "dead_lettered", "unknown_recipient")
            return self._logged(message, receipt)
        if len(queue) >= self.max_queue:
            return self._logged(message, self._receipt(mid, "rejected", "queue_full"))
        queue.append(message)
        signal = self._signals.get(message.recipient)
        if signal is not None:
            signal.set()
        return self._logged(message, self._receipt(mid, "delivered"))

    def _logged(self, message: Any, receipt: Receipt) -> Receipt:
        try:
            size = len(json.dumps(dict(message.payload), default=str).encode("utf-8"))
        except (TypeError, ValueError, AttributeError):
            size = -1
        log_event(
            _LOG,
            "message_" + receipt.status,
            component="agents",
            status=receipt.reason or receipt.status,
            message_id=receipt.message_id,
            message_type=str(getattr(message, "type", "")),
            sender=str(getattr(message, "sender", "")),
            recipient=str(getattr(message, "recipient", "")),
            payload_bytes=size,
        )
        return receipt

    def pending(self, recipient: str) -> int:
        return len(self._queues.get(recipient, ()))

    def receive_nowait(self, recipient: str) -> AgentMessage | None:
        queue = self._queues.get(recipient)
        if queue is None:
            raise LookupError("unknown_recipient")
        return queue.popleft() if queue else None

    async def receive(
        self, recipient: str, timeout: float | None = None
    ) -> AgentMessage | None:
        """Prossimo messaggio FIFO; ``None`` se ``timeout`` scade senza messaggi."""
        item = self.receive_nowait(recipient)
        if item is not None:
            return item
        signal = self._signals.setdefault(recipient, asyncio.Event())
        signal.clear()
        try:
            await asyncio.wait_for(signal.wait(), timeout)
        except TimeoutError:
            return None
        return self.receive_nowait(recipient)
