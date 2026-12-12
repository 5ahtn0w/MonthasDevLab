"""Bounded canonical JSON primitives for the private lifecycle format."""

import json
import re
from functools import wraps
from hashlib import sha256

from .._strict_source import _StrictSourceError
from ..embedding_contract import EmbeddingError
from ..store.errors import InvalidPublicationError, StoreLimitError
from ._errors import IndexingError, _failure

_MAX_BYTES = 32 * 1024**2
_MAX_DEPTH = 16
_MAX_INT = 2**63 - 1
_INTEGER = re.compile(r"0|[1-9][0-9]{0,18}")
_SYNTAX = re.compile(rb'["\\{}\[\]]')
_ESCAPE = re.compile('[\x00-\x1f"\\\\\ud800-\udfff]')
_ESCAPED = {
    '"': b'\\"',
    "\\": b"\\\\",
    "\b": b"\\b",
    "\t": b"\\t",
    "\n": b"\\n",
    "\f": b"\\f",
    "\r": b"\\r",
}


def _boundary(scenario):
    def decorate(operation):
        @wraps(operation)
        def call(*args, **kwargs):
            try:
                try:
                    return operation(*args, **kwargs)
                except (
                    ValueError,
                    TypeError,
                    OverflowError,
                    InvalidPublicationError,
                    EmbeddingError,
                ):
                    raise _failure(scenario) from None
                except StoreLimitError:
                    raise _failure("resource_limit") from None
                except _StrictSourceError as error:
                    raise _failure(
                        "resource_limit" if error.category == "limit" else scenario
                    ) from None
            except IndexingError as error:
                error.__traceback__ = error.__cause__ = error.__context__ = None
                del args, kwargs
                raise

        return call

    return decorate


def _integer(text):
    if not _INTEGER.fullmatch(text):
        raise ValueError
    value = int(text)
    if value > _MAX_INT:
        raise ValueError
    return value


def _invalid_number(_text):
    raise ValueError


def _pairs(pairs):
    if len({key for key, _ in pairs}) != len(pairs):
        raise ValueError
    return dict(pairs)


def _check_depth(raw):
    stack = []
    quoted = False
    escaped_position = -1
    for match in _SYNTAX.finditer(raw):
        token = match[0]
        if quoted:
            if match.start() == escaped_position:
                continue
            if token == b"\\":
                escaped_position = match.end()
            elif token == b'"':
                quoted = False
        elif token == b'"':
            quoted = True
        elif token in (b"{", b"["):
            if len(stack) == _MAX_DEPTH:
                raise _failure("resource_limit")
            stack.append(b"}" if token == b"{" else b"]")
        elif token in (b"}", b"]") and (not stack or token != stack.pop()):
            raise ValueError


def _parse(raw):
    if type(raw) is not bytes:
        raise ValueError
    if len(raw) > _MAX_BYTES:
        raise _failure("resource_limit")
    if raw.startswith(b"\xef\xbb\xbf"):
        raise ValueError
    _check_depth(raw)
    return json.loads(
        raw.decode("utf-8", "strict"),
        object_pairs_hook=_pairs,
        parse_int=_integer,
        parse_float=_invalid_number,
        parse_constant=_invalid_number,
    )


def _plain(text, start, end):
    for offset in range(start, end, 4096):
        yield text[offset : min(end, offset + 4096)].encode("utf-8", "strict")


def _quoted(text):
    yield b'"'
    start = 0
    for match in _ESCAPE.finditer(text):
        yield from _plain(text, start, match.start())
        char = match[0]
        if ord(char) >= 0xD800:
            raise ValueError
        yield _ESCAPED.get(char) or f"\\u{ord(char):04x}".encode("ascii")
        start = match.end()
    yield from _plain(text, start, len(text))
    yield b'"'


def _parts(value, depth=0):
    kind = type(value)
    if value is None:
        yield b"null"
    elif kind is str:
        yield from _quoted(value)
    elif kind is int and 0 <= value <= _MAX_INT:
        yield str(value).encode("ascii")
    elif kind in (tuple, list, dict):
        if depth == _MAX_DEPTH:
            raise _failure("resource_limit")
        mapping = kind is dict
        yield b"{" if mapping else b"["
        for index, item in enumerate(sorted(value) if mapping else value):
            if index:
                yield b","
            if mapping:
                yield from _quoted(item)
                yield b":"
                item = value[item]
            yield from _parts(item, depth + 1)
        yield b"}" if mapping else b"]"
    else:
        raise ValueError


def _canonical(value):
    result = bytearray()
    for part in _parts(value):
        if len(result) + len(part) > _MAX_BYTES:
            raise _failure("resource_limit")
        result.extend(part)
    return bytes(result)


def _hash(value, *, domain=None):
    digest = sha256()
    if domain is not None:
        digest.update(b"monthasdevmind.f012.lifecycle.v1/" + domain + b"\0")
    for part in _parts(value):
        digest.update(part)
    return digest.hexdigest()
