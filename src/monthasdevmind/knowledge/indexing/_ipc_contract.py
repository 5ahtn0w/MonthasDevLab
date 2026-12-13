"""Experimental, pure structural codec for IPC V1 informational messages.

Schemas are PROPOSED (F012 v1.31). Nothing here is a transport, a handler, a
session, an authority or a native qualification; the 65536-byte cap is an
experimental structural limit, not a named-pipe framing guarantee.
"""

from dataclasses import dataclass

from ._errors import IndexingError
from ._manifest_models import _int, _require, _uuid
from ._manifest_wire import _canonical, _parse

_MAX_MESSAGE = 65536
_PROTOCOL_VERSION = 1
_HANDLER_STATUS = "responding"
_OPERATIONS = ("capabilities", "health")
_REQUEST_KEYS = frozenset({"protocol_version", "request_id", "operation", "body"})
_RESPONSE_KEYS = frozenset({"protocol_version", "request_id", "status", "body"})


class _IpcStructuralReject(Exception):
    """Fixed, input-free rejection; carries no raw input, category or context."""


@dataclass(frozen=True, slots=True)
class _Request:
    request_id: str
    operation: str


@dataclass(frozen=True, slots=True)
class _Response:
    request_id: str
    operation: str


def _sanitized(operation):
    def call(*args, **kwargs):
        rejected = False
        try:
            return operation(*args, **kwargs)
        except (ValueError, TypeError, OverflowError, IndexingError):
            rejected = True
        if rejected:
            raise _IpcStructuralReject() from None

    call.__name__ = operation.__name__
    call.__doc__ = operation.__doc__
    return call


@_sanitized
def _check_size(raw):
    _require(type(raw) is bytes and len(raw) <= _MAX_MESSAGE)


def _operation(value):
    _require(type(value) is str and value in _OPERATIONS)
    return value


def _body_for(operation):
    if operation == "health":
        return {"handler_status": _HANDLER_STATUS}
    if operation == "capabilities":
        return {"operations": list(_OPERATIONS)}
    raise ValueError


def _load(raw, keys):
    _check_size(raw)
    envelope = _parse(raw)
    _require(type(envelope) is dict and envelope.keys() == keys)
    _require(_canonical(envelope) == raw)
    _require(_int(envelope["protocol_version"], 1, 1) == _PROTOCOL_VERSION)
    return envelope


@_sanitized
def _encode_request(request_id, operation):
    _uuid(request_id)
    _operation(operation)
    return _canonical(
        {
            "protocol_version": _PROTOCOL_VERSION,
            "request_id": request_id,
            "operation": operation,
            "body": {},
        }
    )


@_sanitized
def _decode_request(raw):
    envelope = _load(raw, _REQUEST_KEYS)
    request_id = envelope["request_id"]
    _uuid(request_id)
    operation = _operation(envelope["operation"])
    _require(type(envelope["body"]) is dict and envelope["body"] == {})
    return _Request(request_id=request_id, operation=operation)


@_sanitized
def _encode_response(request_id, operation):
    _uuid(request_id)
    _operation(operation)
    return _canonical(
        {
            "protocol_version": _PROTOCOL_VERSION,
            "request_id": request_id,
            "status": "ok",
            "body": _body_for(operation),
        }
    )


@_sanitized
def _decode_response(raw, *, expected_request_id, expected_operation):
    _uuid(expected_request_id)
    _operation(expected_operation)
    envelope = _load(raw, _RESPONSE_KEYS)
    _require(envelope["request_id"] == expected_request_id)
    _require(envelope["status"] == "ok")
    _require(
        type(envelope["body"]) is dict
        and envelope["body"] == _body_for(expected_operation)
    )
    return _Response(request_id=expected_request_id, operation=expected_operation)
