"""Pure, synthetic tests for the experimental IPC V1 structural codec.

These tests establish structural shape only. They do not establish transport,
authentication, sessions, replay resistance, authority or native qualification.
"""

import builtins
import json
import pathlib
import socket
import sqlite3

import pytest

from monthasdevmind.knowledge import indexing
from monthasdevmind.knowledge.indexing import _ipc_contract as ipc
from monthasdevmind.knowledge.indexing._manifest_wire import _canonical

RID = "0f8fad5b-d9cb-469f-a165-8c2a2d1d1f2a"
OTHER_RID = "7c9e6679-7425-40de-944b-e07fc1f90ae7"
NIL_RID = "00000000-0000-0000-0000-000000000000"
CAPABILITIES = ["capabilities", "health"]


def _request(operation="health", request_id=RID):
    return _canonical(
        {
            "protocol_version": 1,
            "request_id": request_id,
            "operation": operation,
            "body": {},
        }
    )


def _response(operation="health", request_id=RID):
    body = (
        {"handler_status": "responding"}
        if operation == "health"
        else {"operations": CAPABILITIES}
    )
    return _canonical(
        {
            "protocol_version": 1,
            "request_id": request_id,
            "status": "ok",
            "body": body,
        }
    )


def _mutate(raw, old, new):
    assert raw.count(old) == 1, old
    return raw.replace(old, new)


def _reject(decode, raw, **kwargs):
    with pytest.raises(ipc._IpcStructuralReject) as info:
        decode(raw, **kwargs)
    return info.value


def _decode_req(raw):
    return ipc._decode_request(raw)


def _decode_resp(raw, operation="health", request_id=RID):
    return ipc._decode_response(
        raw, expected_request_id=request_id, expected_operation=operation
    )


@pytest.mark.parametrize("operation", ["health", "capabilities"])
def test_request_round_trip(operation):
    raw = ipc._encode_request(RID, operation)
    assert ipc._decode_request(raw) == ipc._Request(RID, operation)


@pytest.mark.parametrize("operation", ["health", "capabilities"])
def test_response_round_trip(operation):
    raw = ipc._encode_response(RID, operation)
    assert _decode_resp(raw, operation) == ipc._Response(RID, operation)


def test_canonical_bytes_are_deterministic():
    raw = ipc._encode_request(RID, "health")
    assert raw == ipc._encode_request(RID, "health")
    assert raw == (
        b'{"body":{},"operation":"health","protocol_version":1,"request_id":"'
        + RID.encode()
        + b'"}'
    )
    assert ipc._encode_response(RID, "capabilities") == _response("capabilities")


@pytest.mark.parametrize(
    "old, new",
    [
        (b'"operation":"health"', b'"operation":"health","operation":"health"'),
    ],
)
def test_duplicate_keys_rejected(old, new):
    _reject(_decode_req, _mutate(_request(), old, new))


def test_unknown_request_field_rejected():
    raw = _mutate(_request(), b'"body":{}', b'"body":{},"x":1')
    _reject(_decode_req, raw)


@pytest.mark.parametrize(
    "field", ["session_id", "authorization", "enrollment", "store_token"]
)
def test_authority_bearing_fields_rejected(field):
    raw = _mutate(_request(), b'"body":{}', f'"body":{{}},"{field}":"x"'.encode())
    _reject(_decode_req, raw)


def test_missing_request_field_rejected():
    raw = _canonical({"protocol_version": 1, "request_id": RID, "operation": "health"})
    _reject(_decode_req, raw)


@pytest.mark.parametrize(
    "raw",
    [
        _request().replace(b"{", b"{ ", 1),
        _mutate(_request(), b'"body":{}', b'"body": {}'),
        b'{"operation":"health","body":{},"protocol_version":1,"request_id":"'
        + RID.encode()
        + b'"}',
    ],
)
def test_noncanonical_json_rejected(raw):
    _reject(_decode_req, raw)


def test_utf8_bom_rejected():
    _reject(_decode_req, b"\xef\xbb\xbf" + _request())


def test_invalid_utf8_rejected():
    _reject(_decode_req, _mutate(_request(), b"health", b"hea\xffth"))


@pytest.mark.parametrize("token", [b"NaN", b"Infinity", b"-Infinity", b"1.0"])
def test_non_finite_and_float_numbers_rejected(token):
    _reject(
        _decode_req,
        _mutate(_request(), b'"protocol_version":1', b'"protocol_version":' + token),
    )


def test_bool_protocol_version_rejected():
    _reject(
        _decode_req,
        _mutate(_request(), b'"protocol_version":1', b'"protocol_version":true'),
    )


def test_unsupported_version_rejected():
    _reject(
        _decode_req,
        _mutate(_request(), b'"protocol_version":1', b'"protocol_version":2'),
    )


def test_nil_uuid_rejected():
    _reject(_decode_req, _request(request_id=NIL_RID))
    with pytest.raises(ipc._IpcStructuralReject):
        ipc._encode_request(NIL_RID, "health")


def test_noncanonical_uuid_rejected():
    upper = RID.upper()
    _reject(_decode_req, _mutate(_request(), RID.encode(), upper.encode()))


def test_unknown_operation_rejected():
    _reject(_decode_req, _mutate(_request(), b'"health"', b'"publish"'))


def test_nonempty_request_body_rejected():
    _reject(_decode_req, _mutate(_request(), b'"body":{}', b'"body":{"x":1}'))


@pytest.mark.parametrize(
    "raw",
    [
        _mutate(_response(), b"responding", b"available"),
        _mutate(_response(), b'"status":"ok"', b'"status":"error"'),
        _mutate(_response(), b'"handler_status"', b'"service_status"'),
        _mutate(_response(), b'"body":{', b'"body":{"extra":1,'),
        _mutate(_response(), b'"body":{"handler_status":"responding"}', b'"body":{}'),
    ],
)
def test_invalid_health_response_rejected(raw):
    _reject(_decode_resp, raw)


@pytest.mark.parametrize(
    "operations",
    [
        b'["health","capabilities"]',
        b'["capabilities"]',
        b'["capabilities","health","publish"]',
        b'["capabilities","capabilities"]',
        b'"capabilities,health"',
    ],
)
def test_invalid_capabilities_list_rejected(operations):
    raw = _mutate(
        _response("capabilities"),
        b'["capabilities","health"]',
        operations,
    )
    _reject(_decode_resp, raw, operation="capabilities")


def test_wrong_response_request_id_rejected():
    raw = _response(request_id=OTHER_RID)
    _reject(_decode_resp, raw)


def test_oversized_message_rejected_before_parsing(monkeypatch):
    def fail_parse(_raw):
        raise AssertionError("parse must not run for oversized input")

    monkeypatch.setattr(ipc, "_parse", fail_parse)
    _reject(_decode_req, b" " * (ipc._MAX_MESSAGE + 1))


def test_exact_size_boundary():
    ipc._check_size(b"x" * ipc._MAX_MESSAGE)
    with pytest.raises(ipc._IpcStructuralReject):
        ipc._check_size(b"x" * (ipc._MAX_MESSAGE + 1))


def test_excessive_nesting_rejected():
    depth = "[" * 17 + "]" * 17
    raw = _mutate(_request(), b'"body":{}', b'"body":{},"x":' + depth.encode())
    _reject(_decode_req, raw)


def test_private_rejection_carries_no_raw_input_or_category():
    sentinel = "C:\\secret\\SENTINEL-PATH"
    raw = _mutate(
        _request(), b'"body":{}', b'"body":{},"x":"' + sentinel.encode() + b'"'
    )
    error = _reject(_decode_req, raw)
    assert error.args == ()
    assert "SENTINEL" not in str(error)
    assert "SENTINEL" not in repr(error)
    assert "configuration" not in str(error)
    assert "limit" not in str(error)


def test_no_exception_context_leakage():
    error = _reject(_decode_req, b"\xef\xbb\xbf" + _request())
    assert error.__cause__ is None
    assert error.__context__ is None
    assert error.__suppress_context__ is True


def test_request_carries_exactly_four_keys():
    assert set(json.loads(ipc._encode_request(RID, "health"))) == {
        "protocol_version",
        "request_id",
        "operation",
        "body",
    }


def test_no_filesystem_or_sqlite_io(monkeypatch):
    def forbidden(*_args, **_kwargs):
        raise AssertionError("I/O is forbidden in the IPC codec")

    monkeypatch.setattr(builtins, "open", forbidden)
    monkeypatch.setattr(pathlib.Path, "open", forbidden)
    monkeypatch.setattr(sqlite3, "connect", forbidden)
    monkeypatch.setattr(socket, "socket", forbidden)
    raw = ipc._encode_request(RID, "health")
    assert ipc._decode_request(raw) == ipc._Request(RID, "health")
    assert _decode_resp(ipc._encode_response(RID, "health")) == ipc._Response(
        RID, "health"
    )


def test_no_public_export_added():
    assert not any("ipc" in name.lower() for name in indexing.__all__)


def test_same_bytes_decode_twice_without_session_or_replay_state():
    raw = _request()
    assert ipc._decode_request(raw) == ipc._decode_request(raw)


@pytest.mark.parametrize("body", [b"[]", b"null", b'""', b"0", b"false"])
def test_non_dict_request_body_rejected(body):
    _reject(_decode_req, _mutate(_request(), b'"body":{}', b'"body":' + body))


def test_unknown_operation_body_lookup_rejected():
    with pytest.raises(ValueError):
        ipc._body_for("publish")


def test_non_dict_response_body_rejected():
    raw = _mutate(
        _response("capabilities"),
        b'"body":{"operations":["capabilities","health"]}',
        b'"body":["capabilities","health"]',
    )
    _reject(_decode_resp, raw, operation="capabilities")


class _Interrupt(BaseException):
    """Stands in for a non-Exception signal."""


@pytest.mark.parametrize("failure", [RuntimeError("boom"), _Interrupt()])
def test_unexpected_failures_are_not_sanitized(monkeypatch, failure):
    def raise_failure(_raw):
        raise failure

    monkeypatch.setattr(ipc, "_parse", raise_failure)
    with pytest.raises(type(failure)) as info:
        ipc._decode_request(_request())
    assert info.value is failure
