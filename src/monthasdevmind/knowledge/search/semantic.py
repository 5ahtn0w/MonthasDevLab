"""Immutable semantic search records and the read-only vector index contract."""

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from types import NotImplementedType
from typing import Protocol

from monthasdevmind.knowledge.embedding_contract import EmbeddingSpace
from monthasdevmind.knowledge.store import (
    ChunkRecord,
    Cursor,
    InvalidPublicationError,
    Page,
    StoreLimitError,
    StoreToken,
)
from monthasdevmind.knowledge.store._validation import MAX_I64, path_wire

from .errors import (
    IncompatibleEmbeddingSpaceError,
    IncompleteCoverageError,
    IndexCorruptionError,
    IndexNotReadyError,
    InvalidQueryError,
    InvalidQueryVectorError,
    InvalidSearchArgumentError,
    SearchAccessDeniedError,
    SearchCancelledError,
    SearchConfigurationError,
    SearchDependencyError,
    SearchLimitError,
    SearchPolicyChangedError,
    SearchSourceChangedError,
    SearchTimeoutError,
    SearchUnavailableError,
    SemanticSearchError,
    StaleReadinessError,
    StaleSearchError,
    _raise_search_error,
)

__all__ = [
    "IncompatibleEmbeddingSpaceError",
    "IncompleteCoverageError",
    "IndexCorruptionError",
    "IndexNotReadyError",
    "InvalidQueryError",
    "InvalidQueryVectorError",
    "InvalidSearchArgumentError",
    "ReadinessDescriptor",
    "SearchAccessDeniedError",
    "SearchCancelledError",
    "SearchConfigurationError",
    "SearchDependencyError",
    "SearchLimitError",
    "SearchPolicyChangedError",
    "SearchSourceChangedError",
    "SearchTimeoutError",
    "SearchUnavailableError",
    "SemanticHit",
    "SemanticHitMetadata",
    "SemanticSearchError",
    "StaleReadinessError",
    "StaleSearchError",
    "VectorIndex",
]

_CHUNK_ID = re.compile(r"c1:[0-9a-f]{64}")
_PATH_TYPE = type(Path())
_MAX_EXCERPT_CODE_POINTS = 240


def _validate_source_file(value: Path) -> None:
    if type(value) is not _PATH_TYPE:
        _raise_search_error(InvalidSearchArgumentError)
    try:
        path_wire(value)
    except (InvalidPublicationError, StoreLimitError):
        _raise_search_error(InvalidSearchArgumentError)


class VectorIndex(Protocol):
    """Trusted read-only source of authorized F008 pages and chunk records."""

    def observe_store(self) -> StoreToken: ...

    def iterate_chunks(
        self,
        *,
        space: EmbeddingSpace,
        path: Path | None = None,
        limit: int = 32,
        cursor: Cursor | None = None,
    ) -> Page[ChunkRecord]: ...

    def get_chunk(self, chunk_id: str, /) -> ChunkRecord | None: ...


@dataclass(frozen=True, slots=True, kw_only=True, repr=False)
class ReadinessDescriptor:
    """A coverage claim, not authorization or independent proof of completeness."""

    store_token: StoreToken
    space: EmbeddingSpace
    expected_chunks: int
    source_file: Path | None = None
    file_suffix: str | None = None

    def __post_init__(self) -> None:
        if (
            type(self.store_token) is not StoreToken
            or type(self.space) is not EmbeddingSpace
            or type(self.expected_chunks) is not int
            or self.expected_chunks < 0
        ):
            _raise_search_error(InvalidSearchArgumentError)
        if self.source_file is not None:
            _validate_source_file(self.source_file)
        suffix = self.file_suffix
        if suffix is not None and (
            type(suffix) is not str
            or len(suffix) < 2
            or not suffix.startswith(".")
            or any(
                char in "./\\"
                or char.isspace()
                or unicodedata.category(char) in {"Cc", "Cs"}
                for char in suffix[1:]
            )
        ):
            _raise_search_error(InvalidSearchArgumentError)

    def _identity(
        self,
    ) -> tuple[StoreToken, EmbeddingSpace, int, str | None, str | None]:
        # Windows Path equality folds case, but F008 coverage uses exact spelling.
        return (
            self.store_token,
            self.space,
            self.expected_chunks,
            self.source_file.as_posix() if self.source_file is not None else None,
            self.file_suffix,
        )

    def __eq__(self, other: object) -> bool | NotImplementedType:
        if type(other) is not ReadinessDescriptor:
            return NotImplemented
        return self._identity() == other._identity()

    def __hash__(self) -> int:
        return hash(self._identity())


@dataclass(frozen=True, slots=True, kw_only=True, repr=False)
class SemanticHitMetadata:
    """Allowlisted F008 generation and F006/F007 source coordinates."""

    generation: int
    start_offset: int
    end_offset: int
    start_line: int | None = None
    end_line: int | None = None

    def __post_init__(self) -> None:
        if (
            type(self.generation) is not int
            or not 1 <= self.generation <= MAX_I64
            or type(self.start_offset) is not int
            or type(self.end_offset) is not int
            or not 0 <= self.start_offset < self.end_offset
        ):
            _raise_search_error(InvalidSearchArgumentError)
        if (self.start_line is not None or self.end_line is not None) and (
            type(self.start_line) is not int
            or type(self.end_line) is not int
            or not 1 <= self.start_line <= self.end_line
        ):
            _raise_search_error(InvalidSearchArgumentError)


@dataclass(frozen=True, slots=True, kw_only=True, repr=False)
class SemanticHit:
    """A minimal hit projection. Export only to an authorized caller, not to logs."""

    chunk_id: str
    score: float
    rank: int
    source_file: Path
    excerpt: str
    metadata: SemanticHitMetadata

    def __post_init__(self) -> None:
        if (
            type(self.chunk_id) is not str
            or not _CHUNK_ID.fullmatch(self.chunk_id)
            or type(self.score) not in (int, float)
            or not -1.0 <= self.score <= 1.0
            or type(self.rank) is not int
            or self.rank < 1
            or type(self.metadata) is not SemanticHitMetadata
            or type(self.excerpt) is not str
            or len(self.excerpt) > _MAX_EXCERPT_CODE_POINTS
            or len(self.excerpt)
            >= self.metadata.end_offset - self.metadata.start_offset
        ):
            _raise_search_error(InvalidSearchArgumentError)
        _validate_source_file(self.source_file)
        try:
            self.excerpt.encode("utf-8")
        except UnicodeEncodeError:
            _raise_search_error(InvalidSearchArgumentError)
        object.__setattr__(self, "score", float(self.score) if self.score else 0.0)

    def to_dict(self) -> dict[str, object]:
        """Export the exact V1 JSON-compatible hit and metadata allowlist."""
        return {
            "schema_version": 1,
            "chunk_id": self.chunk_id,
            "score": self.score,
            "rank": self.rank,
            "source_file": self.source_file.as_posix(),
            "excerpt": self.excerpt,
            "metadata": {
                "generation": self.metadata.generation,
                "start_offset": self.metadata.start_offset,
                "end_offset": self.metadata.end_offset,
                "start_line": self.metadata.start_line,
                "end_line": self.metadata.end_line,
            },
        }
