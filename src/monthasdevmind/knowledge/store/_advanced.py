"""Bounded canonical payload accounting and opaque v1 pagination cursors."""

import base64
import hashlib
import json
import re

from ._protocol import Cursor
from ._validation import SCHEMA_VERSION
from .errors import InvalidPublicationError, StaleCursorError
from .models import StoreToken

MAX_BATCH_TARGETS = 32
MAX_BATCH_BYTES = 128 * 1024**2
MAX_PAGE_ROWS = 100
MAX_PAGE_BYTES = 8 * 1024**2

_CHUNK_ID = re.compile("c1:[0-9a-f]{64}")
_TOKEN = re.compile("[A-Za-z0-9_-]{1,384}")


def _json_binary(value: object) -> str:
    if type(value) is not bytes:
        raise TypeError
    return base64.b64encode(value).decode("ascii")


_ENCODER = json.JSONEncoder(
    ensure_ascii=False,
    allow_nan=False,
    sort_keys=True,
    separators=(",", ":"),
    default=_json_binary,
)


def json_size(value: object, stop_after: int) -> int:
    """Count compact UTF-8 JSON without joining a potentially large batch."""
    total = 0
    for part in _ENCODER.iterencode(value):
        total += len(part.encode("utf-8"))
        if total > stop_after:
            break
    return total


def page_limit(limit: int) -> None:
    if type(limit) is not int or not 1 <= limit <= MAX_PAGE_ROWS:
        raise InvalidPublicationError()


def cursor_scope(
    token: StoreToken,
    kind: str,
    path: str | None,
    space: tuple | None = None,
    include_embedding: bool = False,
) -> str:
    return hashlib.sha256(
        _ENCODER.encode(
            (
                SCHEMA_VERSION,
                str(token.store_id),
                token.repository_id,
                token.policy_fingerprint,
                token.store_revision,
                kind,
                path,
                space,
                include_embedding,
            )
        ).encode("utf-8")
    ).hexdigest()


def _cursor_wire(scope: str, anchor: str | int) -> str:
    payload = _ENCODER.encode((scope, anchor)).encode("ascii")
    checksum = hashlib.sha256(payload).digest()[:16]
    return base64.urlsafe_b64encode(checksum + payload).decode("ascii").rstrip("=")


def make_cursor(scope: str, anchor: str | int) -> Cursor:
    # A chunk ID resolves to its exact path and ordinal in this revision; the
    # wire token need not contain any path or projected content.
    return Cursor(_cursor_wire(scope, anchor))


def cursor_anchor(
    cursor: Cursor | None, scope: str, *, symbols: bool
) -> str | int | None:
    if cursor is None:
        return None
    if type(cursor) is not Cursor or not _TOKEN.fullmatch(cursor.value):
        raise StaleCursorError()
    try:
        raw = cursor.value.encode("ascii")
        bound, anchor = json.loads(
            base64.b64decode(
                raw + b"=" * (-len(raw) % 4), altchars=b"-_", validate=True
            )[16:]
        )
        valid_anchor = (
            type(anchor) is int and 0 <= anchor < 32768
            if symbols
            else type(anchor) is str and _CHUNK_ID.fullmatch(anchor)
        )
        if (
            bound == scope
            and valid_anchor
            and _cursor_wire(scope, anchor) == cursor.value
        ):
            return anchor
    except (ValueError, UnicodeError, TypeError):
        pass
    raise StaleCursorError()
