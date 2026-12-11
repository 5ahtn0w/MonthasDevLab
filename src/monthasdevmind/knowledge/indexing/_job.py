"""Immutable limits and job input, with no implicit authority."""

from dataclasses import dataclass
from types import MappingProxyType

from monthasdevmind.knowledge.embedding_contract import EmbeddingSpace

from ._errors import _failure, _redacted

_MAXIMA = MappingProxyType(
    {
        "max_eligible_files": 1024,
        "max_visited_entries": 8192,
        "max_changed_files": 24,
        "max_deleted_files": 8,
        "max_mutation_targets": 32,
        "max_source_bytes": 64 * 1024**2,
        "max_chunks": 4096,
        "max_symbols": 8192,
        "max_chunk_utf8_bytes": 8 * 1024**2,
        "max_embedding_inputs": 2048,
        "max_provider_batches": 64,
        "max_embedding_input_bytes": 8 * 1024**2,
        "max_embedding_coordinates": 2097152,
        "max_verification_pages": 256,
    }
)
_MAX_ELAPSED_SECONDS = 60.0
_MAX_PROVIDER_BATCH_INPUTS = 32
_MAX_CANONICAL_PAYLOAD = 128 * 1024**2


@dataclass(frozen=True, slots=True, kw_only=True, repr=False)
class IndexingLimits:
    max_eligible_files: int
    max_visited_entries: int
    max_changed_files: int
    max_deleted_files: int
    max_mutation_targets: int
    max_source_bytes: int
    max_chunks: int
    max_symbols: int
    max_chunk_utf8_bytes: int
    max_embedding_inputs: int
    max_provider_batches: int
    max_embedding_input_bytes: int
    max_embedding_coordinates: int
    max_verification_pages: int
    max_elapsed_seconds: float

    @_redacted
    def __post_init__(self) -> None:
        for field, maximum in _MAXIMA.items():
            value = getattr(self, field)
            if type(value) is not int or value <= 0:
                raise _failure("invalid_input")
            if value > maximum:
                raise _failure("resource_limit")
        elapsed = self.max_elapsed_seconds
        if (
            type(elapsed) not in (int, float)
            or not elapsed > 0
            or elapsed == float("inf")
        ):
            raise _failure("invalid_input")
        if elapsed > _MAX_ELAPSED_SECONDS:
            raise _failure("resource_limit")


@dataclass(frozen=True, slots=True, kw_only=True, repr=False)
class IndexingJob:
    space: EmbeddingSpace
    limits: IndexingLimits
    dry_run: bool = False

    @_redacted
    def __post_init__(self) -> None:
        if (
            type(self.space) is not EmbeddingSpace
            or type(self.limits) is not IndexingLimits
            or type(self.dry_run) is not bool
        ):
            raise _failure("invalid_input")
