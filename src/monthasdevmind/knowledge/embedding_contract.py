"""Passive V1 embedding records and their shared binary64 codec."""

import base64
import binascii
import math
import re
import struct
from dataclasses import dataclass, field
from typing import Any, Never

_SCHEMA_VERSION = 1
_MAX_DIMENSION = 2048
_NORMALIZATION = "l2-unit-v1"
_UNIT_TOLERANCE = 1e-12
_IDENTIFIER = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}")
_CONTENT_HASH = re.compile(r"[0-9a-f]{64}")
_SPACE_FIELDS = frozenset(
    {"schema_version", "provider", "model", "version", "dimension", "normalization"}
)
_VECTOR_FIELDS = frozenset({"schema_version", "space", "content_hash", "values_b64"})


class EmbeddingError(Exception):
    """Base error for embedding contracts and operations."""


class EmbeddingConfigurationError(EmbeddingError):
    """An embedding space cannot be configured as specified."""


class EmbeddingValidationError(EmbeddingError):
    """An embedding record or wire payload violates the shared contract."""


def _raise_embedding_error(
    error: EmbeddingError, *, safe_cause: EmbeddingError | None = None
) -> Never:
    try:
        raise error from safe_cause
    except EmbeddingError:
        # Python attaches the active exception at raise time, even with from None.
        error.__context__ = None
        raise


def _record(data: object, fields: frozenset[str]) -> dict[str, Any]:
    if (
        type(data) is not dict
        or len(data) != len(fields)
        or any(type(key) is not str for key in data)
        or data.keys() != fields
    ):
        _raise_embedding_error(EmbeddingValidationError("invalid record fields"))
    version = data["schema_version"]
    if type(version) is not int or version != _SCHEMA_VERSION:
        _raise_embedding_error(
            EmbeddingValidationError("unsupported record schema version")
        )
    return data


def _require_space(space: object) -> None:
    if type(space) is not EmbeddingSpace:
        _raise_embedding_error(EmbeddingValidationError("invalid embedding space"))


def _is_negative_zero(value: float) -> bool:
    return value == 0.0 and math.copysign(1.0, value) < 0.0


@dataclass(frozen=True, slots=True, kw_only=True)
class EmbeddingSpace:
    """Five-field V1 identity shared by providers, storage, and search."""

    provider: str = field(repr=False)
    model: str = field(repr=False)
    version: str = field(repr=False)
    dimension: int = field(repr=False)
    normalization: str = field(default=_NORMALIZATION, repr=False)

    def __post_init__(self) -> None:
        for name in ("provider", "model", "version"):
            value = getattr(self, name)
            if type(value) is not str or not _IDENTIFIER.fullmatch(value):
                _raise_embedding_error(
                    EmbeddingConfigurationError(f"invalid {name} identifier")
                )
        if type(self.dimension) is not int or not 1 <= self.dimension <= _MAX_DIMENSION:
            _raise_embedding_error(
                EmbeddingConfigurationError("invalid embedding dimension")
            )
        if type(self.normalization) is not str or self.normalization != _NORMALIZATION:
            _raise_embedding_error(
                EmbeddingConfigurationError("unsupported embedding normalization")
            )

    @property
    def identity(self) -> tuple[str, str, str, int, str]:
        """Return the exact identity, independent of the record/codec version."""
        return (
            self.provider,
            self.model,
            self.version,
            self.dimension,
            self.normalization,
        )

    def to_dict(self) -> dict[str, str | int]:
        """Return the exact V1 JSON-compatible space record."""
        return {
            "schema_version": _SCHEMA_VERSION,
            "provider": self.provider,
            "model": self.model,
            "version": self.version,
            "dimension": self.dimension,
            "normalization": self.normalization,
        }

    @classmethod
    def from_dict(cls, data: object) -> "EmbeddingSpace":
        """Read a complete V1 space record without defaulting missing fields."""
        record = _record(data, _SPACE_FIELDS)
        try:
            return cls(
                provider=record["provider"],
                model=record["model"],
                version=record["version"],
                dimension=record["dimension"],
                normalization=record["normalization"],
            )
        except EmbeddingConfigurationError as exc:
            _raise_embedding_error(
                EmbeddingValidationError("invalid embedding space"),
                safe_cause=exc if cls is EmbeddingSpace else None,
            )


@dataclass(frozen=True, slots=True, kw_only=True)
class EmbeddingVector:
    """Validated unit vector and SHA-256 digest of the exact UTF-8 input."""

    space: EmbeddingSpace = field(repr=False)
    content_hash: str = field(repr=False)
    values: tuple[float, ...] = field(repr=False)

    def __post_init__(self) -> None:
        _require_space(self.space)
        if type(self.content_hash) is not str or not _CONTENT_HASH.fullmatch(
            self.content_hash
        ):
            _raise_embedding_error(EmbeddingValidationError("invalid content hash"))
        if type(self.values) is not tuple or len(self.values) != self.space.dimension:
            _raise_embedding_error(EmbeddingValidationError("invalid vector dimension"))
        if any(
            type(value) is not float
            or not math.isfinite(value)
            or not -1.0 <= value <= 1.0
            for value in self.values
        ):
            _raise_embedding_error(
                EmbeddingValidationError("invalid binary64 coordinate")
            )
        if (
            abs(math.fsum(value * value for value in self.values) - 1.0)
            > _UNIT_TOLERANCE
        ):
            _raise_embedding_error(
                EmbeddingValidationError("vector is not unit length")
            )
        if any(_is_negative_zero(value) for value in self.values):
            object.__setattr__(
                self,
                "values",
                tuple(0.0 if value == 0.0 else value for value in self.values),
            )

    @property
    def cache_key(self) -> tuple[EmbeddingSpace, str]:
        """Return the complete embedding space and input digest."""
        return self.space, self.content_hash

    def to_blob(self) -> bytes:
        """Encode canonical little-endian binary64 coordinates without a header."""
        return struct.pack(f"<{self.space.dimension}d", *self.values)

    @classmethod
    def from_blob(
        cls, *, space: EmbeddingSpace, content_hash: str, blob: bytes
    ) -> "EmbeddingVector":
        """Decode an exact V1 BLOB; reject noncanonical signed zeros on the wire."""
        _require_space(space)
        if type(blob) is not bytes or len(blob) != 8 * space.dimension:
            _raise_embedding_error(
                EmbeddingValidationError("invalid binary64 payload length or type")
            )
        values = struct.unpack(f"<{space.dimension}d", blob)
        if any(_is_negative_zero(value) for value in values):
            _raise_embedding_error(EmbeddingValidationError("noncanonical signed zero"))
        return cls(space=space, content_hash=content_hash, values=values)

    def to_dict(self) -> dict[str, object]:
        """Export the complete V1 record, including sensitive derived data."""
        return {
            "schema_version": _SCHEMA_VERSION,
            "space": self.space.to_dict(),
            "content_hash": self.content_hash,
            "values_b64": base64.b64encode(self.to_blob()).decode("ascii"),
        }

    @classmethod
    def from_dict(cls, data: object) -> "EmbeddingVector":
        """Decode strict, padded Base64 over the same bytes as the V1 BLOB."""
        record = _record(data, _VECTOR_FIELDS)
        space = EmbeddingSpace.from_dict(record["space"])
        encoded = record["values_b64"]
        expected_length = 4 * ((8 * space.dimension + 2) // 3)
        if (
            type(encoded) is not str
            or len(encoded) != expected_length
            or not encoded.isascii()
        ):
            _raise_embedding_error(EmbeddingValidationError("invalid Base64 payload"))
        try:
            blob = base64.b64decode(encoded, validate=True)
        except binascii.Error:
            blob = None
        if blob is None or base64.b64encode(blob).decode("ascii") != encoded:
            _raise_embedding_error(EmbeddingValidationError("invalid Base64 payload"))
        return cls.from_blob(
            space=space, content_hash=record["content_hash"], blob=blob
        )
