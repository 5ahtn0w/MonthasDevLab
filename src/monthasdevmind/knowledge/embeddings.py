"""Local V1 providers and exact-space registration, with no import-time I/O."""

import hashlib
import math
import struct
from abc import ABC, abstractmethod
from collections.abc import Sequence
from itertools import islice
from typing import final

from monthasdevmind.knowledge.embedding_contract import (
    EmbeddingConfigurationError,
    EmbeddingError,
    EmbeddingSpace,
    EmbeddingValidationError,
    EmbeddingVector,
    _raise_embedding_error,
)

__all__ = [
    "DeterministicHashProvider",
    "EmbeddingCancelledError",
    "EmbeddingConfigurationError",
    "EmbeddingError",
    "EmbeddingInputError",
    "EmbeddingLimitError",
    "EmbeddingProvider",
    "EmbeddingProviderError",
    "EmbeddingSpace",
    "EmbeddingTimeoutError",
    "EmbeddingUnavailableError",
    "EmbeddingValidationError",
    "EmbeddingVector",
    "ProviderRegistry",
]

_MAX_BATCH_SIZE = 64
_MAX_ITEMS = 256
_MAX_ITEM_BYTES = 4 * 1024**2
_MAX_INPUT_BYTES = 8 * 1024**2
_MAX_OUTPUT_COORDINATES = 262_144  # 2 MiB of binary64 coordinates
_MAX_BATCH_TIMEOUT_SECONDS = 30.0
_HASH_DOMAIN = b"monthasdevmind.embedding.sha256-expand\x00\x01"
_QUANTIZATION = 2**52

type _BatchResult = tuple[tuple[int, tuple[float, ...]], ...]


class EmbeddingInputError(EmbeddingError):
    """An embedding request is not a valid sequence of UTF-8 texts."""


class EmbeddingLimitError(EmbeddingInputError):
    """An embedding request exceeds an approved V1 resource ceiling."""


class EmbeddingProviderError(EmbeddingError):
    """A provider hook failed to execute."""


class EmbeddingTimeoutError(EmbeddingProviderError):
    """A provider reported a deadline expiry."""


class EmbeddingCancelledError(EmbeddingProviderError):
    """A provider reported cancellation."""


class EmbeddingUnavailableError(EmbeddingProviderError):
    """A provider is temporarily unavailable."""


def _prepare_request(
    texts: Sequence[str], dimension: int
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    if not isinstance(texts, Sequence) or isinstance(
        texts, (str, bytes, bytearray, memoryview)
    ):
        _raise_embedding_error(EmbeddingInputError("expected a sequence of texts"))
    try:
        items = tuple(islice(texts, _MAX_ITEMS + 1))
    except Exception:  # noqa: BLE001 - do not expose caller-defined sequence errors
        items = None
    if items is None:
        _raise_embedding_error(EmbeddingInputError("could not read the text sequence"))
    if len(items) > _MAX_ITEMS:
        _raise_embedding_error(EmbeddingLimitError("too many embedding input items"))
    if len(items) * dimension > _MAX_OUTPUT_COORDINATES:
        _raise_embedding_error(EmbeddingLimitError("embedding output limit exceeded"))

    hashes: list[str] = []
    total_bytes = 0
    for text in items:
        if type(text) is not str:
            _raise_embedding_error(
                EmbeddingInputError("embedding input items must be strings")
            )
        if len(text) > _MAX_ITEM_BYTES:
            _raise_embedding_error(
                EmbeddingLimitError("embedding input item limit exceeded")
            )
        try:
            encoded = text.encode("utf-8", errors="strict")
        except UnicodeEncodeError:
            encoded = None
        if encoded is None:
            _raise_embedding_error(
                EmbeddingInputError("embedding input is not valid UTF-8")
            )
        if len(encoded) > _MAX_ITEM_BYTES:
            _raise_embedding_error(
                EmbeddingLimitError("embedding input item limit exceeded")
            )
        total_bytes += len(encoded)
        if total_bytes > _MAX_INPUT_BYTES:
            _raise_embedding_error(
                EmbeddingLimitError("embedding input byte limit exceeded")
            )
        hashes.append(hashlib.sha256(encoded).hexdigest())
    return items, tuple(hashes)


class EmbeddingProvider(ABC):
    """Base provider with one validated, all-or-error execution path."""

    def __init__(
        self,
        *,
        space: EmbeddingSpace,
        batch_size: int = 32,
        batch_timeout_seconds: float | None = None,
    ) -> None:
        if type(space) is not EmbeddingSpace:
            _raise_embedding_error(
                EmbeddingConfigurationError("invalid provider space")
            )
        if type(batch_size) is not int or not 1 <= batch_size <= _MAX_BATCH_SIZE:
            _raise_embedding_error(
                EmbeddingConfigurationError("invalid embedding batch size")
            )
        if batch_timeout_seconds is not None:
            if (
                type(batch_timeout_seconds) not in (float, int)
                or not 0 < batch_timeout_seconds <= _MAX_BATCH_TIMEOUT_SECONDS
            ):
                _raise_embedding_error(
                    EmbeddingConfigurationError("invalid embedding batch timeout")
                )
            batch_timeout_seconds = float(batch_timeout_seconds)
        self._space = space
        self._batch_size = batch_size
        self._batch_timeout_seconds = batch_timeout_seconds

    @property
    def space(self) -> EmbeddingSpace:
        """Return the configured space used by every result."""
        return self._space

    @final
    def embed_texts(self, texts: Sequence[str], /) -> list[EmbeddingVector]:
        """Validate the whole request, then embed contiguous batches in order."""
        space = self.space
        items, hashes = _prepare_request(texts, space.dimension)
        vectors: list[EmbeddingVector] = []
        for start in range(0, len(items), self._batch_size):
            end = start + self._batch_size
            batch = items[start:end]
            batch_hashes = hashes[start:end]
            response = self._call_batch(batch, batch_hashes)
            if type(response) is not tuple or len(response) != len(batch):
                _raise_embedding_error(
                    EmbeddingValidationError("invalid embedding batch response count")
                )
            for position, item in enumerate(response):
                if type(item) is not tuple or len(item) != 2:
                    _raise_embedding_error(
                        EmbeddingValidationError(
                            "invalid embedding batch response item"
                        )
                    )
                index, values = item
                if type(index) is not int or index != position:
                    _raise_embedding_error(
                        EmbeddingValidationError(
                            "invalid embedding batch response index"
                        )
                    )
                vectors.append(
                    EmbeddingVector(
                        space=space, content_hash=batch_hashes[position], values=values
                    )
                )
        return vectors

    def _call_batch(
        self, texts: tuple[str, ...], content_hashes: tuple[str, ...]
    ) -> _BatchResult:
        try:
            return self._embed_batch(
                texts,
                content_hashes=content_hashes,
                timeout_seconds=self._batch_timeout_seconds,
            )
        except (EmbeddingTimeoutError, TimeoutError):
            error = EmbeddingTimeoutError("embedding provider timed out")
        except EmbeddingCancelledError:
            error = EmbeddingCancelledError("embedding provider was cancelled")
        except EmbeddingUnavailableError:
            error = EmbeddingUnavailableError("embedding provider is unavailable")
        except Exception:  # noqa: BLE001 - redact arbitrary failures at the hook boundary
            error = EmbeddingProviderError("embedding provider failed")
        _raise_embedding_error(error)

    @abstractmethod
    def _embed_batch(
        self,
        texts: tuple[str, ...],
        /,
        *,
        content_hashes: tuple[str, ...],
        timeout_seconds: float | None,
    ) -> _BatchResult:
        """Return coordinates at the exact relative indices 0 through n-1."""
        ...


def _quantize(coordinate: int, squared_norm: int) -> float:
    scaled_square = (abs(coordinate) * _QUANTIZATION) ** 2
    quantized = math.isqrt(scaled_square // squared_norm)
    midpoint = (2 * quantized + 1) ** 2 * squared_norm
    four_scaled = 4 * scaled_square
    if four_scaled > midpoint or (four_scaled == midpoint and quantized % 2):
        quantized += 1
    value = quantized / _QUANTIZATION
    return -value if coordinate < 0 and quantized else value


def _expand_hash(prefix: bytes, dimension: int, content_hash: str) -> tuple[float, ...]:
    seed = prefix + bytes.fromhex(content_hash)
    coordinates: list[int] = []
    for counter in range((dimension + 7) // 8):
        block = hashlib.sha256(seed + struct.pack(">I", counter)).digest()
        coordinates.extend(
            2 * value + 1 - 2**32 for value in struct.unpack(">8I", block)
        )
    del coordinates[dimension:]
    squared_norm = sum(value * value for value in coordinates)
    return tuple(_quantize(value, squared_norm) for value in coordinates)


class DeterministicHashProvider(EmbeddingProvider):
    """Reproducible offline vectors for pipeline tests, not semantic similarity."""

    def __init__(self, *, dimension: int = 256, batch_size: int = 32) -> None:
        super().__init__(
            space=EmbeddingSpace(
                provider="local",
                model="sha256-expand",
                version="v1",
                dimension=dimension,
            ),
            batch_size=batch_size,
        )

    def _embed_batch(
        self,
        texts: tuple[str, ...],
        /,
        *,
        content_hashes: tuple[str, ...],
        timeout_seconds: float | None,
    ) -> _BatchResult:
        dimension = self.space.dimension
        prefix = _HASH_DOMAIN + struct.pack(">I", dimension)
        return tuple(
            (index, _expand_hash(prefix, dimension, digest))
            for index, digest in enumerate(content_hashes)
        )


class ProviderRegistry:
    """In-memory registry of explicitly registered, trusted providers."""

    def __init__(self) -> None:
        self._providers: dict[EmbeddingSpace, EmbeddingProvider] = {}

    def register(self, provider: EmbeddingProvider, /) -> None:
        """Register one provider per exact embedding space."""
        if not isinstance(provider, EmbeddingProvider):
            _raise_embedding_error(
                EmbeddingConfigurationError("invalid embedding provider")
            )
        space = provider.space
        if type(space) is not EmbeddingSpace:
            _raise_embedding_error(
                EmbeddingConfigurationError("invalid provider space")
            )
        if space in self._providers:
            _raise_embedding_error(
                EmbeddingConfigurationError("embedding space already registered")
            )
        self._providers[space] = provider

    def resolve(self, space: EmbeddingSpace, /) -> EmbeddingProvider:
        """Resolve an exact space or raise a configuration error; never fall back."""
        if type(space) is not EmbeddingSpace:
            _raise_embedding_error(
                EmbeddingConfigurationError("invalid provider space")
            )
        provider = self._providers.get(space)
        if provider is None:
            _raise_embedding_error(
                EmbeddingConfigurationError("embedding space is not registered")
            )
        return provider
