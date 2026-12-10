"""Immutable F008 data, admission snapshots, and optimistic concurrency tokens."""

from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Literal
from uuid import UUID

from monthasdevmind.knowledge.chunking.code import (
    ChunkStrategy,
    CodeChunk,
    CodeChunkingResult,
    FallbackReason,
    ParsedSymbol,
)
from monthasdevmind.knowledge.chunking.text import Chunk, ChunkingError

from ._metadata import FrozenJSONObject, JSONValue, freeze_metadata
from ._validation import (
    MAX_CHUNK_BYTES,
    MAX_CHUNK_CHARS,
    MAX_CHUNKS,
    MAX_SOURCE,
    MAX_SYMBOLS,
    MAX_VECTOR_BYTES,
    digest,
    integer,
    path_wire,
    repository_identity,
    repository_policy,
    schema_version,
    timestamp_wire,
    to_utc,
    utf8,
)
from .errors import InvalidPublicationError, StoreLimitError, _without_implicit_context

if TYPE_CHECKING:
    from monthasdevmind.knowledge.embedding_contract import (
        EmbeddingSpace,
        EmbeddingVector,
    )

_EMPTY_DIGEST = hashlib.sha256(b"").hexdigest()


def _embedding_types() -> tuple[type[EmbeddingSpace], type[EmbeddingVector]]:
    # Non-embedding clients can import and use the store before F009 supplies this module.
    try:
        from monthasdevmind.knowledge.embedding_contract import (
            EmbeddingSpace,
            EmbeddingVector,
        )
    except ModuleNotFoundError as error:
        if error.name != "monthasdevmind.knowledge.embedding_contract":
            raise
    else:
        return EmbeddingSpace, EmbeddingVector
    raise InvalidPublicationError()


@dataclass(frozen=True, slots=True, repr=False)
class _DocumentPathRecord:
    # Path equality case-folds on Windows. Record equality must preserve spelling.
    _path_wire: str = field(init=False)

    def _bind_path(self, relative_path: Path) -> str:
        wire = path_wire(relative_path)
        object.__setattr__(self, "_path_wire", wire)
        return wire


@dataclass(frozen=True, slots=True, repr=False)
class CodeDocumentMetadata:
    language: Literal["python"] | None
    strategy: ChunkStrategy
    fallback_reason: FallbackReason | None

    @_without_implicit_context
    def __post_init__(self) -> None:
        if self.language is not None and (
            type(self.language) is not str or self.language != "python"
        ):
            raise InvalidPublicationError()
        if self.strategy is ChunkStrategy.PYTHON_AST:
            if self.language != "python" or self.fallback_reason is not None:
                raise InvalidPublicationError()
        elif (
            self.strategy is not ChunkStrategy.TEXT_FALLBACK
            or not isinstance(self.fallback_reason, FallbackReason)
            or (self.language is None)
            != (self.fallback_reason is FallbackReason.UNSUPPORTED_LANGUAGE)
        ):
            raise InvalidPublicationError()

    def to_dict(self) -> dict[str, JSONValue]:
        return {
            "language": self.language,
            "strategy": self.strategy.value,
            "fallback_reason": (
                self.fallback_reason.value if self.fallback_reason is not None else None
            ),
        }


@dataclass(frozen=True, slots=True, repr=False)
class CodeChunkMetadata:
    start_line: int
    end_line: int
    symbol_index: int | None

    @_without_implicit_context
    def __post_init__(self) -> None:
        integer(self.start_line, minimum=1, maximum=MAX_SOURCE)
        integer(self.end_line, minimum=self.start_line, maximum=MAX_SOURCE)
        if self.symbol_index is not None:
            integer(self.symbol_index, maximum=MAX_SYMBOLS - 1)

    def to_dict(self) -> dict[str, JSONValue]:
        return {
            "start_line": self.start_line,
            "end_line": self.end_line,
            "symbol_index": self.symbol_index,
        }


@dataclass(frozen=True, slots=True, repr=False)
class DocumentRecord(_DocumentPathRecord):
    schema_version: int
    repository_id: str
    relative_path: Path
    content_hash: str
    size_bytes: int
    policy_fingerprint: str
    pipeline_fingerprint: str
    generation: int
    created_at: datetime
    updated_at: datetime
    chunk_count: int
    symbol_count: int
    code: CodeDocumentMetadata | None
    embedding_space: EmbeddingSpace | None
    metadata: FrozenJSONObject

    @_without_implicit_context
    def __post_init__(self) -> None:
        schema_version(self.schema_version)
        repository_policy(self.repository_id, self.policy_fingerprint)
        self._bind_path(self.relative_path)
        digest(self.content_hash)
        digest(self.pipeline_fingerprint)
        integer(self.size_bytes, maximum=MAX_SOURCE)
        integer(self.generation, minimum=1)
        integer(self.chunk_count, maximum=MAX_CHUNKS)
        integer(self.symbol_count, maximum=MAX_SYMBOLS)
        created, updated = to_utc(self.created_at), to_utc(self.updated_at)
        if (
            updated < created
            or (self.size_bytes == 0) != (self.chunk_count == 0)
            or (self.size_bytes == 0 and self.content_hash != _EMPTY_DIGEST)
            or self.chunk_count > self.size_bytes
            or self.symbol_count > self.chunk_count
        ):
            raise InvalidPublicationError()
        if self.code is not None and type(self.code) is not CodeDocumentMetadata:
            raise InvalidPublicationError()
        if self.symbol_count and (
            self.code is None or self.code.strategy is not ChunkStrategy.PYTHON_AST
        ):
            raise InvalidPublicationError()
        if self.embedding_space is not None:
            space_type, _ = _embedding_types()
            if type(self.embedding_space) is not space_type:
                raise InvalidPublicationError()
        object.__setattr__(self, "created_at", created)
        object.__setattr__(self, "updated_at", updated)
        object.__setattr__(self, "metadata", freeze_metadata(self.metadata))

    def to_dict(self) -> dict[str, JSONValue]:
        """Return the protected JSON-compatible record, not a log payload."""
        return {
            "schema_version": self.schema_version,
            "repository_id": self.repository_id,
            "relative_path": self._path_wire,
            "content_hash": self.content_hash,
            "size_bytes": self.size_bytes,
            "policy_fingerprint": self.policy_fingerprint,
            "pipeline_fingerprint": self.pipeline_fingerprint,
            "generation": self.generation,
            "created_at": timestamp_wire(self.created_at),
            "updated_at": timestamp_wire(self.updated_at),
            "chunk_count": self.chunk_count,
            "symbol_count": self.symbol_count,
            "code": self.code.to_dict() if self.code is not None else None,
            "embedding_space": (
                self.embedding_space.to_dict()
                if self.embedding_space is not None
                else None
            ),
            "metadata": self.metadata.to_dict(),
        }


@dataclass(frozen=True, slots=True, repr=False)
class ChunkRecord(_DocumentPathRecord):
    schema_version: int
    repository_id: str
    relative_path: Path
    generation: int
    chunk: Chunk
    published_at: datetime
    code: CodeChunkMetadata | None
    embedding: EmbeddingVector | None

    @_without_implicit_context
    def __post_init__(self) -> None:
        schema_version(self.schema_version)
        repository_identity(self.repository_id)
        integer(self.generation, minimum=1)
        _validate_chunk(self.chunk, self._bind_path(self.relative_path))
        if self.code is not None:
            if type(self.code) is not CodeChunkMetadata:
                raise InvalidPublicationError()
            try:
                CodeChunk(
                    self.chunk,
                    self.code.symbol_index,
                    self.code.start_line,
                    self.code.end_line,
                )
            except (ValueError, TypeError, ChunkingError):
                valid = False
            else:
                valid = True
            if not valid:
                raise InvalidPublicationError()
        if self.embedding is not None:
            _, vector_type = _embedding_types()
            if (
                type(self.embedding) is not vector_type
                or self.embedding.content_hash != self.chunk.content_hash
            ):
                raise InvalidPublicationError()
        object.__setattr__(self, "published_at", to_utc(self.published_at))

    @_without_implicit_context
    def to_dict(self, *, include_payload: bool = False) -> dict[str, JSONValue]:
        """Return record data; exporting exact text or vector bytes requires opt-in."""
        if type(include_payload) is not bool:
            raise InvalidPublicationError()
        chunk = self.chunk.to_dict()
        if not include_payload:
            del chunk["content"]
        return {
            "schema_version": self.schema_version,
            "repository_id": self.repository_id,
            "relative_path": self._path_wire,
            "generation": self.generation,
            "chunk": chunk,
            "published_at": timestamp_wire(self.published_at),
            "code": self.code.to_dict() if self.code is not None else None,
            "embedding": (
                self.embedding.to_dict()
                if include_payload and self.embedding is not None
                else None
            ),
        }


@dataclass(frozen=True, slots=True, repr=False)
class SymbolRecord(_DocumentPathRecord):
    schema_version: int
    repository_id: str
    relative_path: Path
    generation: int
    symbol_index: int
    symbol: ParsedSymbol

    @_without_implicit_context
    def __post_init__(self) -> None:
        schema_version(self.schema_version)
        repository_identity(self.repository_id)
        self._bind_path(self.relative_path)
        integer(self.generation, minimum=1)
        integer(self.symbol_index, maximum=MAX_SYMBOLS - 1)
        if type(self.symbol) is not ParsedSymbol or (
            self.symbol.parent_index is not None
            and self.symbol.parent_index >= self.symbol_index
        ):
            raise InvalidPublicationError()
        integer(self.symbol.span.end_offset, maximum=MAX_SOURCE)

    def to_dict(self) -> dict[str, JSONValue]:
        return {
            "schema_version": self.schema_version,
            "repository_id": self.repository_id,
            "relative_path": self._path_wire,
            "generation": self.generation,
            "symbol_index": self.symbol_index,
            "symbol": {
                **asdict(self.symbol),
                "symbol_kind": self.symbol.symbol_kind.value,
            },
        }


@dataclass(frozen=True, slots=True, repr=False)
class RevisionToken(_DocumentPathRecord):
    """Present: bind a generation. Absent: bind the observed store revision."""

    store_id: UUID
    repository_id: str
    policy_fingerprint: str
    relative_path: Path
    generation: int | None
    store_revision: int | None

    @_without_implicit_context
    def __post_init__(self) -> None:
        _store_scope(self.store_id, self.repository_id, self.policy_fingerprint)
        self._bind_path(self.relative_path)
        if (self.generation is None) == (self.store_revision is None):
            raise InvalidPublicationError()
        if self.generation is not None:
            integer(self.generation, minimum=1)
        else:
            integer(self.store_revision)


@dataclass(frozen=True, slots=True, repr=False)
class StoreToken:
    store_id: UUID
    repository_id: str
    policy_fingerprint: str
    store_revision: int

    @_without_implicit_context
    def __post_init__(self) -> None:
        _store_scope(self.store_id, self.repository_id, self.policy_fingerprint)
        integer(self.store_revision)


def _store_scope(store_id: UUID, repository_id: str, policy_fingerprint: str) -> None:
    if type(store_id) is not UUID or store_id.int == 0:
        raise InvalidPublicationError()
    repository_policy(repository_id, policy_fingerprint)


@dataclass(frozen=True, slots=True, repr=False)
class MutationAuthorization:
    """Opaque evidence to be validated by an authorizer; not a grant by itself."""

    evidence: bytes

    @_without_implicit_context
    def __post_init__(self) -> None:
        if type(self.evidence) is not bytes or not self.evidence:
            raise InvalidPublicationError()


@dataclass(frozen=True, slots=True, repr=False)
class AdmittedSource(_DocumentPathRecord):
    """Ephemeral snapshot; only a store can admit and revalidate actual file access."""

    repository_id: str
    relative_path: Path
    policy_fingerprint: str
    content_hash: str
    size_bytes: int
    text: str

    @_without_implicit_context
    def __post_init__(self) -> None:
        repository_policy(self.repository_id, self.policy_fingerprint)
        self._bind_path(self.relative_path)
        digest(self.content_hash)
        integer(self.size_bytes, maximum=MAX_SOURCE)
        if type(self.text) is not str or "\x00" in self.text:
            raise InvalidPublicationError()
        if len(self.text) > MAX_SOURCE:
            raise StoreLimitError()
        raw = utf8(self.text)
        if len(raw) > MAX_SOURCE:
            raise StoreLimitError()
        if (
            len(raw) != self.size_bytes
            or hashlib.sha256(raw).hexdigest() != self.content_hash
        ):
            raise InvalidPublicationError()


@dataclass(frozen=True, slots=True, repr=False)
class EmbeddingSet:
    """Passive vectors in chunk ordinal order, including an explicitly empty space."""

    space: EmbeddingSpace
    vectors: tuple[EmbeddingVector, ...]

    @_without_implicit_context
    def __post_init__(self) -> None:
        if type(self.vectors) is not tuple:
            raise InvalidPublicationError()
        integer(len(self.vectors), maximum=MAX_CHUNKS)
        space_type, vector_type = _embedding_types()
        if type(self.space) is not space_type:
            raise InvalidPublicationError()
        if len(self.vectors) * self.space.dimension * 8 > MAX_VECTOR_BYTES:
            raise StoreLimitError()
        if any(
            type(vector) is not vector_type or vector.space != self.space
            for vector in self.vectors
        ):
            raise InvalidPublicationError()


@dataclass(frozen=True, slots=True, repr=False)
class Publication:
    """A complete candidate generation; neither an admission check nor an authorization."""

    source: AdmittedSource
    pipeline_fingerprint: str
    result: tuple[Chunk, ...] | CodeChunkingResult
    metadata: FrozenJSONObject
    embeddings: EmbeddingSet | None

    @_without_implicit_context
    def __post_init__(self) -> None:
        if type(self.source) is not AdmittedSource:
            raise InvalidPublicationError()
        digest(self.pipeline_fingerprint)
        object.__setattr__(self, "metadata", freeze_metadata(self.metadata))
        wire = self.source._path_wire
        if type(self.result) is CodeChunkingResult:
            if self.result.source_file != wire:
                raise InvalidPublicationError()
            integer(len(self.result.symbols), maximum=MAX_SYMBOLS)
            chunks = tuple(item.chunk for item in self.result.chunks)
        elif type(self.result) is tuple:
            chunks = self.result
        else:
            raise InvalidPublicationError()
        _validate_coverage(chunks, wire, self.source.text)
        if self.embeddings is not None:
            if type(self.embeddings) is not EmbeddingSet or len(
                self.embeddings.vectors
            ) != len(chunks):
                raise InvalidPublicationError()
            if any(
                vector.content_hash != chunk.content_hash
                for vector, chunk in zip(self.embeddings.vectors, chunks, strict=True)
            ):
                raise InvalidPublicationError()


def _validate_chunk(chunk: Chunk, wire: str) -> int:
    # F006 validates the digest and c1 ID in the immutable Chunk constructor.
    if type(chunk) is not Chunk or chunk.source_file != wire:
        raise InvalidPublicationError()
    integer(chunk.ordinal, maximum=MAX_CHUNKS - 1)
    integer(chunk.end_offset, maximum=MAX_SOURCE)
    size = len(chunk.content.encode("utf-8"))
    integer(size, maximum=MAX_SOURCE)
    return size


def _validate_coverage(chunks: tuple[Chunk, ...], wire: str, text: str) -> None:
    integer(len(chunks), maximum=MAX_CHUNKS)
    if not chunks:
        if text:
            raise InvalidPublicationError()
        return
    previous_start, previous_end = -1, 0
    overlap = None
    chars = size = 0
    seen: set[str] = set()
    for ordinal, chunk in enumerate(chunks):
        size += _validate_chunk(chunk, wire)
        start, end = chunk.start_offset, chunk.end_offset
        if (
            chunk.ordinal != ordinal
            or chunk.chunk_id in seen
            or not previous_start < start <= previous_end < end <= len(text)
            or (overlap is not None and previous_end - start != overlap)
            or any(text[point - 1 : point + 1] == "\r\n" for point in (start, end))
            or chunk.content != text[start:end]
        ):
            raise InvalidPublicationError()
        chars += end - start
        if chars > MAX_CHUNK_CHARS or size > MAX_CHUNK_BYTES:
            raise StoreLimitError()
        if ordinal:
            overlap = previous_end - start
        previous_start, previous_end = start, end
        seen.add(chunk.chunk_id)
    if previous_end != len(text):
        raise InvalidPublicationError()
