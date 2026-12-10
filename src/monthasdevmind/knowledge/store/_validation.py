"""Pure v1 validation shared by F008 records."""

import re
import unicodedata
from datetime import UTC, datetime
from pathlib import Path

from monthasdevmind.knowledge.changes import normalize_relative_path

from .errors import InvalidPublicationError, StoreLimitError

SCHEMA_VERSION = 1
MAX_I64 = (1 << 63) - 1
MAX_SOURCE = 1_048_576
MAX_CHUNKS = 10_000
MAX_SYMBOLS = 32_768
MAX_CHUNK_CHARS = 16_777_216
MAX_CHUNK_BYTES = MAX_VECTOR_BYTES = 64 * 1024**2

_DIGEST = re.compile(r"[0-9a-f]{64}")
_REPOSITORY_ID = re.compile(r"v1:[0-9a-f]{64}")
_POLICY_ID = re.compile(r"p1:[0-9a-f]{64}")
_SURROGATE = re.compile(r"[\ud800-\udfff]")
_UNSAFE_COMPONENT = re.compile(
    r'[<>:"|?*\x00-\x1f]|[. ]$',
)
_WINDOWS_DEVICE = re.compile(
    r"(?:con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³]|conin\$|conout\$)"
)
_SHORT_ALIAS = re.compile(r"~[0-9]+$")


def utf8(value: str) -> bytes:
    if type(value) is not str or _SURROGATE.search(value):
        raise InvalidPublicationError()
    return value.encode("utf-8")


def path_wire(value: Path) -> str:
    if not isinstance(value, Path):
        raise InvalidPublicationError()
    wire = value.as_posix()
    try:
        normalize_relative_path(wire)
    except ValueError:
        valid = False
    else:
        valid = True
    if not valid:
        raise InvalidPublicationError()
    if len(wire) > 4096 or len(utf8(wire)) > 4096:
        raise StoreLimitError()
    for part in wire.split("/"):
        if len(utf8(part)) > 255:
            raise StoreLimitError()
        stem = part.partition(".")[0]
        if (
            _UNSAFE_COMPONENT.search(part)
            or _WINDOWS_DEVICE.fullmatch(stem.rstrip(" ").casefold())
            or _SHORT_ALIAS.search(stem)
        ):
            raise InvalidPublicationError()
    return wire


def path_alias_key(path: Path) -> str:
    """Return the collision key, never the identity or the persisted spelling."""
    return unicodedata.normalize(
        "NFC", unicodedata.normalize("NFC", path_wire(path)).casefold()
    )


def integer(value: object, *, minimum: int = 0, maximum: int = MAX_I64) -> None:
    if type(value) is not int or value < minimum:
        raise InvalidPublicationError()
    if value > maximum:
        raise StoreLimitError()


def schema_version(value: int) -> None:
    if type(value) is not int or value != SCHEMA_VERSION:
        raise InvalidPublicationError()


def digest(value: str) -> None:
    if type(value) is not str or not _DIGEST.fullmatch(value):
        raise InvalidPublicationError()


def repository_policy(repository_id: str, policy_fingerprint: str) -> None:
    repository_identity(repository_id)
    if type(policy_fingerprint) is not str or not _POLICY_ID.fullmatch(
        policy_fingerprint
    ):
        raise InvalidPublicationError()


def repository_identity(repository_id: str) -> None:
    if type(repository_id) is not str or not _REPOSITORY_ID.fullmatch(repository_id):
        raise InvalidPublicationError()


def to_utc(value: datetime) -> datetime:
    if type(value) is not datetime or value.tzinfo is None:
        raise InvalidPublicationError()
    try:
        if value.utcoffset() is not None:
            return value.astimezone(UTC)
    except (ValueError, OverflowError, TypeError):
        pass
    raise InvalidPublicationError()


def timestamp_wire(value: datetime) -> str:
    return value.isoformat(timespec="microseconds").removesuffix("+00:00") + "Z"
