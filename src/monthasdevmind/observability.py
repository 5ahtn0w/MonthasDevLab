"""F043 — log strutturati, correlazione, metriche e audit, tutto locale e su libreria standard.

- Logger ``monthasdevmind`` (mai il root, ``propagate=False``); uscita **stderr** per
  impostazione: stdout resta del ``--json`` della CLI e del protocollo MCP.
- Campi comuni: timestamp UTC ISO-8601, level, logger, event, correlation_id, component,
  duration_ms, status; formato ``text`` o ``json`` (una riga JSON per evento).
- Correlazione con ``contextvars``: ogni operazione ha un ID che segue anche i task async.
- Redazione centrale sulla **stringa finale** (traceback compresi): token e chiavi noti,
  ``Authorization``, ``password=…``, percorsi assoluti della home; i campi con nome da
  contenuto (``content``, ``text``, ``prompt``…) non vengono mai scritti.
- File con rotazione (``RotatingFileHandler``); file non scrivibile → ripiego su stderr con
  un avviso redatto, non un crash.
- Metriche in memoria con tetto di serie (cardinalità limitata, eccedenza contata).
- Audit separato dai log diagnostici: JSONL 0600 con decisione e motivo.
- Configurazione idempotente: riconfigurare sostituisce i propri handler, non li duplica.
"""

from __future__ import annotations

import contextlib
import json
import logging
import logging.handlers
import os
import re
import sys
import time
import uuid
from collections.abc import Iterator, Mapping
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TextIO

from monthasdevmind.private_fs import make_private, open_private

__all__ = [
    "AuditEvent",
    "AuditLog",
    "CorrelationContext",
    "LoggingConfigurator",
    "MetricRecorder",
    "get_logger",
    "log_event",
    "operation",
    "redact",
]

ROOT_LOGGER = "monthasdevmind"
_FORMATS = ("text", "json")
_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")
_CONTENT_FIELDS = frozenset(
    {"content", "text", "body", "prompt", "source", "chunk", "document"}
)
_COMMON = ("event", "component", "duration_ms", "status")

_SECRET_PATTERNS = [
    re.compile(r"(?i)\b(authorization\s*[:=]\s*)(?:bearer\s+|basic\s+)?[^\s,;\"']+"),
    re.compile(r"(?i)\b(bearer\s+)[A-Za-z0-9._~+/=-]{8,}"),
    re.compile(
        r"(?i)\b((?:password|passwd|secret|token|api[_-]?key|access[_-]?key)\s*[=:]\s*)[^\s,;\"']+"
    ),
    re.compile(r"()\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})"),
    re.compile(r"()\b(?:sk-[A-Za-z0-9_-]{16,}|sk-ant-[A-Za-z0-9_-]{16,})"),
    re.compile(r"()\bxox[abprs]-[A-Za-z0-9-]{10,}"),
    re.compile(r"()\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"()\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{5,}"),
]


def redact(text: str, *, home: str | None = None) -> str:
    """Toglie segreti noti e la home assoluta da una stringa già formattata."""
    for pattern in _SECRET_PATTERNS:
        text = pattern.sub(lambda m: m.group(1) + "<redacted>", text)
    home = home if home is not None else os.path.expanduser("~")
    if home and home != "/" and len(home) > 1:
        text = text.replace(home, "~")
    return text


# ── correlazione ─────────────────────────────────────────────────────────────────────

_CORRELATION: ContextVar[str | None] = ContextVar(
    "monthasdevmind_correlation", default=None
)


class CorrelationContext:
    @staticmethod
    def current() -> str | None:
        return _CORRELATION.get()

    @staticmethod
    @contextlib.contextmanager
    def start(correlation_id: str | None = None) -> Iterator[str]:
        """Nuovo ID (o quello dato) per la durata del blocco; i task async creati dentro lo ereditano."""
        value = correlation_id or uuid.uuid4().hex[:16]
        token = _CORRELATION.set(value)
        try:
            yield value
        finally:
            _CORRELATION.reset(token)


# ── formattazione ────────────────────────────────────────────────────────────────────


def _utc(created: float) -> str:
    return (
        datetime.fromtimestamp(created, UTC)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def _safe_fields(fields: Mapping[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key in sorted(fields):
        if key.lower() in _CONTENT_FIELDS:
            out[key] = "<omitted>"
            continue
        value = fields[key]
        if isinstance(value, bool | int | float) or value is None:
            out[key] = value
        else:
            out[key] = str(value)[:500]
    return out


class StructuredFormatter(logging.Formatter):
    def __init__(self, fmt: str = "text") -> None:
        if fmt not in _FORMATS:
            raise ValueError("log_format_invalid")
        super().__init__()
        self.fmt = fmt

    def format(self, record: logging.LogRecord) -> str:
        data: dict[str, Any] = {
            "timestamp": _utc(record.created),
            "level": record.levelname,
            "logger": record.name,
            "event": getattr(record, "event", None) or record.getMessage(),
            "correlation_id": getattr(record, "correlation_id", None)
            or CorrelationContext.current(),
            "component": getattr(record, "component", None),
            "duration_ms": getattr(record, "duration_ms", None),
            "status": getattr(record, "status", None),
        }
        data.update(_safe_fields(getattr(record, "fields", {}) or {}))
        if record.exc_info:
            data["exception"] = self.formatException(record.exc_info)
        # Redazione per valore PRIMA di serializzare: sulla stringa JSON un pattern potrebbe
        # mangiare un escape e rompere la riga; il testo libero si ripulisce anche alla fine.
        data = {k: redact(v) if isinstance(v, str) else v for k, v in data.items()}
        if self.fmt == "json":
            return json.dumps(data, ensure_ascii=False, sort_keys=False)
        else:
            extra = " ".join(
                f"{k}={v}"
                for k, v in data.items()
                if k not in ("timestamp", "level", "logger", "event") and v is not None
            )
            line = (
                f"{data['timestamp']} {data['level']} {data['logger']} {data['event']}"
                + (f" {extra}" if extra else "")
            )
        return redact(line)


# ── configurazione ───────────────────────────────────────────────────────────────────


class _PrivateRotatingFileHandler(logging.handlers.RotatingFileHandler):
    """Ogni file di log (anche quelli ricreati dalla rotazione) nasce 0600."""

    def _open(self):
        return open(
            self.baseFilename,
            self.mode,
            encoding=self.encoding,
            errors=self.errors,
            opener=lambda path, flags: open_private(path, flags),
        )


class LoggingConfigurator:
    """Installa i propri handler sul logger ``monthasdevmind``; ripetere non li duplica."""

    _MARK = "_monthasdevmind_handler"

    def __init__(
        self,
        *,
        level: str = "WARNING",
        fmt: str = "text",
        file: Path | None = None,
        max_bytes: int = 5_000_000,
        backups: int = 3,
        stream: TextIO | None = None,
    ) -> None:
        if fmt not in _FORMATS:
            raise ValueError("log_format_invalid")
        if level.upper() not in _LEVELS:
            raise ValueError("log_level_invalid")
        self.level, self.fmt, self.file = level.upper(), fmt, file
        self.max_bytes, self.backups = max_bytes, backups
        self.stream = stream

    @classmethod
    def from_config(
        cls, config, *, stream: TextIO | None = None
    ) -> LoggingConfigurator:
        return cls(
            level=config.level,
            fmt=config.format,
            file=config.file,
            max_bytes=config.max_bytes,
            backups=config.backups,
            stream=stream,
        )

    def configure(self) -> logging.Logger:
        logger = logging.getLogger(ROOT_LOGGER)
        for handler in list(logger.handlers):
            if getattr(handler, self._MARK, False):
                logger.removeHandler(handler)
                handler.close()
        logger.setLevel(self.level)
        logger.propagate = False
        formatter = StructuredFormatter(self.fmt)
        handler: logging.Handler
        fallback = False
        if self.file is not None:
            try:
                self.file.parent.mkdir(parents=True, exist_ok=True)
                handler = _PrivateRotatingFileHandler(
                    self.file,
                    maxBytes=self.max_bytes,
                    backupCount=self.backups,
                    encoding="utf-8",
                    delay=False,
                )
                with contextlib.suppress(OSError):
                    make_private(self.file)
            except OSError:
                handler = logging.StreamHandler(self.stream or sys.stderr)
                fallback = True
        else:
            handler = logging.StreamHandler(self.stream or sys.stderr)
        setattr(handler, self._MARK, True)
        handler.setFormatter(formatter)
        logger.addHandler(handler)
        if fallback:
            log_event(
                logger,
                "log_file_unavailable",
                level=logging.WARNING,
                component="observability",
                status="fallback_stderr",
                path=str(self.file),
            )
        return logger


def get_logger(component: str) -> logging.Logger:
    return logging.getLogger(f"{ROOT_LOGGER}.{component}")


def log_event(
    logger: logging.Logger,
    event: str,
    *,
    level: int = logging.INFO,
    component: str | None = None,
    status: str | None = None,
    duration_ms: float | None = None,
    exc_info=None,
    **fields: Any,
) -> None:
    logger.log(
        level,
        event,
        exc_info=exc_info,
        extra={
            "event": event,
            "component": component,
            "status": status,
            "duration_ms": None if duration_ms is None else round(duration_ms, 1),
            "correlation_id": CorrelationContext.current(),
            "fields": fields,
        },
    )


@contextlib.contextmanager
def operation(
    name: str,
    *,
    component: str,
    logger: logging.Logger | None = None,
    metrics: MetricRecorder | None = None,
    correlation_id: str | None = None,
) -> Iterator[dict[str, Any]]:
    """Inizio e fine di un'operazione con durata e stato, sotto un ID di correlazione."""
    logger = logger or get_logger(component)
    with CorrelationContext.start(correlation_id):
        started = time.monotonic()
        fields: dict[str, Any] = {}
        log_event(
            logger,
            f"{name}_started",
            level=logging.DEBUG,
            component=component,
            status="started",
        )
        try:
            yield fields
        except BaseException as error:
            elapsed = (time.monotonic() - started) * 1000
            log_event(
                logger,
                f"{name}_failed",
                level=logging.ERROR,
                component=component,
                status="error",
                duration_ms=elapsed,
                error=type(error).__name__,
            )
            if metrics is not None:
                metrics.increment("operations_failed", operation=name)
                metrics.observe("operation_duration_ms", elapsed, operation=name)
            raise
        elapsed = (time.monotonic() - started) * 1000
        log_event(
            logger,
            f"{name}_completed",
            component=component,
            status=fields.pop("status", "ok"),
            duration_ms=elapsed,
            **fields,
        )
        if metrics is not None:
            metrics.increment("operations_completed", operation=name)
            metrics.observe("operation_duration_ms", elapsed, operation=name)


# ── metriche ─────────────────────────────────────────────────────────────────────────


@dataclass(slots=True)
class _Series:
    count: int = 0
    total: float = 0.0
    minimum: float | None = None
    maximum: float | None = None
    value: float | None = None  # gauge


class MetricRecorder:
    """Contatori, misure e gauge in memoria con un tetto di serie (nome + etichette)."""

    def __init__(self, *, max_series: int = 200, max_label_length: int = 64) -> None:
        self.max_series = max_series
        self.max_label_length = max_label_length
        self._series: dict[tuple, _Series] = {}
        self.dropped = 0

    def _get(self, name: str, labels: Mapping[str, Any]) -> _Series | None:
        key = (
            name,
            tuple(
                sorted((k, str(v)[: self.max_label_length]) for k, v in labels.items())
            ),
        )
        series = self._series.get(key)
        if series is None:
            if len(self._series) >= self.max_series:
                self.dropped += 1
                return None
            series = self._series[key] = _Series()
        return series

    def increment(self, name: str, amount: int = 1, **labels: Any) -> None:
        series = self._get(name, labels)
        if series is not None:
            series.count += amount

    def observe(self, name: str, value: float, **labels: Any) -> None:
        series = self._get(name, labels)
        if series is not None:
            series.count += 1
            series.total += value
            series.minimum = (
                value if series.minimum is None else min(series.minimum, value)
            )
            series.maximum = (
                value if series.maximum is None else max(series.maximum, value)
            )

    def gauge(self, name: str, value: float, **labels: Any) -> None:
        series = self._get(name, labels)
        if series is not None:
            series.value = value

    def snapshot(self) -> dict[str, Any]:
        rows = []
        for (name, labels), s in sorted(self._series.items()):
            row: dict[str, Any] = {
                "name": name,
                "labels": dict(labels),
                "count": s.count,
            }
            if s.minimum is not None:
                row.update(total=round(s.total, 3), min=s.minimum, max=s.maximum)
            if s.value is not None:
                row["value"] = s.value
            rows.append(row)
        return {
            "series": rows,
            "dropped_series_updates": self.dropped,
            "max_series": self.max_series,
        }


# ── audit ────────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True, slots=True)
class AuditEvent:
    """Decisione di policy o approvazione: separata dai log diagnostici."""

    action: str
    decision: str  # allowed | denied | approved | rejected
    reason: str
    actor: str = "local"
    subject: str = ""
    correlation_id: str | None = None
    timestamp: str = field(default_factory=lambda: _utc(time.time()))

    def to_json(self) -> dict[str, Any]:
        return {
            "timestamp": self.timestamp,
            "action": self.action,
            "decision": self.decision,
            "reason": self.reason,
            "actor": self.actor,
            "subject": redact(self.subject),
            "correlation_id": self.correlation_id or CorrelationContext.current(),
        }


class AuditLog:
    """Registro di audit JSONL, file 0600, solo in aggiunta."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    def record(self, event: AuditEvent) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd = open_private(self.path, os.O_WRONLY | os.O_CREAT | os.O_APPEND)
        with os.fdopen(fd, "a", encoding="utf-8") as handle:
            handle.write(
                json.dumps(event.to_json(), ensure_ascii=False, sort_keys=True) + "\n"
            )

    def read(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        return [
            json.loads(line)
            for line in self.path.read_text(encoding="utf-8").splitlines()
            if line
        ]
