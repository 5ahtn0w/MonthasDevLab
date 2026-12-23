"""Exact semantic search over an explicitly attested, authorized local index."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from hashlib import sha256
from pathlib import Path
from types import NotImplementedType
from typing import TYPE_CHECKING, Protocol

from monthasdevmind.knowledge.chunking.text import Chunk
from monthasdevmind.knowledge.embedding_contract import (
    EmbeddingConfigurationError,
    EmbeddingSpace,
    EmbeddingValidationError,
    EmbeddingVector,
)
from monthasdevmind.knowledge.store import (
    ChunkRecord,
    CodeChunkMetadata,
    Cursor,
    InvalidPublicationError,
    KnowledgeStore,
    Page,
    PolicyMismatchError,
    RevisionConflictError,
    SourceChangedError,
    SourceDeniedError,
    StaleCursorError,
    StoreBusyError,
    StoreCancelledError,
    StoreCorruptionError,
    StoreIOError,
    StoreLimitError,
    StoreToken,
    UnsupportedStoreSchemaError,
)
from monthasdevmind.knowledge.store._validation import MAX_I64, path_wire

from ._ranking import (
    _MAX_TOP_K,
    _Candidate,
    _CosineScorer,
    _select_top_k,
    _validated_norm,
)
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

if TYPE_CHECKING:
    from monthasdevmind.knowledge.embeddings import ProviderRegistry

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
    "SemanticSearch",
    "SemanticSearchError",
    "StaleReadinessError",
    "StaleSearchError",
    "VectorIndex",
]

_CHUNK_ID = re.compile(r"c1:[0-9a-f]{64}")
_PATH_TYPE = type(Path())
_MAX_EXCERPT_CODE_POINTS = 240
_MAX_QUERY_BYTES = 8_192
_PAGE_SIZE = 32
_MAX_RECORDS = 100_000  # 22/12: allineato al canale lessicale (era 10_000)
_MAX_PAGES = -(-_MAX_RECORDS // _PAGE_SIZE) + 1  # ricavato, non un secondo tetto
_MAX_TEXT_BYTES = 64 * 1024 * 1024
_MAX_COORDINATES = (
    _MAX_RECORDS * 768
)  # budget di calcolo: tutti i record a 768 dimensioni

_STORE_ERRORS = (
    (SourceDeniedError, SearchAccessDeniedError),
    (PolicyMismatchError, SearchPolicyChangedError),
    (SourceChangedError, SearchSourceChangedError),
    ((StaleCursorError, RevisionConflictError), StaleSearchError),
    (StoreLimitError, SearchLimitError),
    ((StoreCorruptionError, InvalidPublicationError), IndexCorruptionError),
    (UnsupportedStoreSchemaError, SearchConfigurationError),
    ((StoreBusyError, TimeoutError), SearchTimeoutError),
    (StoreCancelledError, SearchCancelledError),
    ((StoreIOError, OSError), SearchUnavailableError),
)


def _validate_source_file(value: Path) -> None:
    if type(value) is not _PATH_TYPE:
        _raise_search_error(InvalidSearchArgumentError)
    try:
        path_wire(value)
    except (InvalidPublicationError, StoreLimitError):
        _raise_search_error(InvalidSearchArgumentError)


def _validate_filters(source_file: Path | None, suffix: str | None) -> None:
    if source_file is not None:
        _validate_source_file(source_file)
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


def _path_key(path: Path | None) -> str | None:
    return None if path is None else path.as_posix()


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


@dataclass(frozen=True, slots=True, repr=False)
class _F008VectorIndex:
    """Adapt a caller-owned F008 handle already opened in READ_ONLY mode."""

    _store: KnowledgeStore

    def observe_store(self) -> StoreToken:
        return self._store.observe_store()

    def iterate_chunks(
        self,
        *,
        space: EmbeddingSpace,
        path: Path | None = None,
        limit: int = 32,
        cursor: Cursor | None = None,
    ) -> Page[ChunkRecord]:
        return self._store.iterate_chunks(
            space=space, path=path, limit=limit, cursor=cursor, include_embedding=True
        )

    def get_chunk(self, chunk_id: str, /) -> ChunkRecord | None:
        return self._store.get_chunk(chunk_id, include_embedding=True)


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
        _validate_filters(self.source_file, self.file_suffix)

    def _identity(
        self,
    ) -> tuple[StoreToken, EmbeddingSpace, int, str | None, str | None]:
        # Windows Path equality folds case, but F008 coverage uses exact spelling.
        return (
            self.store_token,
            self.space,
            self.expected_chunks,
            _path_key(self.source_file),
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


def _store_read[T, **P](
    read: Callable[P, T], /, *args: P.args, **kwargs: P.kwargs
) -> T:
    try:
        return read(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001 - never expose dependency exceptions
        for kind, mapped in _STORE_ERRORS:
            if isinstance(exc, kind):
                _raise_search_error(mapped)
        _raise_search_error(SearchDependencyError)


def _validate_space(space: EmbeddingSpace, error: type[SemanticSearchError]) -> None:
    if type(space) is not EmbeddingSpace:
        _raise_search_error(error)
    try:
        replace(space)
    except (EmbeddingConfigurationError, AttributeError):
        _raise_search_error(error)


def _validate_token(token: StoreToken, error: type[SemanticSearchError]) -> None:
    if type(token) is not StoreToken:
        _raise_search_error(error)
    try:
        replace(token)
    except (InvalidPublicationError, StoreLimitError, AttributeError):
        _raise_search_error(error)


def _encode_query(query: str) -> bytes:
    if type(query) is not str or not query or query.isspace():
        _raise_search_error(InvalidQueryError)
    if len(query) > _MAX_QUERY_BYTES:
        _raise_search_error(SearchLimitError)
    try:
        encoded = query.encode("utf-8")
    except UnicodeEncodeError:
        _raise_search_error(InvalidQueryError)
    if len(encoded) > _MAX_QUERY_BYTES:
        _raise_search_error(SearchLimitError)
    return encoded


def _query_scorer(
    providers: ProviderRegistry,
    space: EmbeddingSpace,
    query: str,
    encoded: bytes,
) -> _CosineScorer:
    from monthasdevmind.knowledge.embeddings import (
        EmbeddingCancelledError,
        EmbeddingInputError,
        EmbeddingTimeoutError,
        EmbeddingUnavailableError,
    )

    try:
        vectors = providers.resolve(space).embed_texts([query])
    except EmbeddingConfigurationError:
        _raise_search_error(SearchConfigurationError)
    except (EmbeddingValidationError, EmbeddingInputError):
        _raise_search_error(InvalidQueryVectorError)
    except (EmbeddingTimeoutError, TimeoutError):
        _raise_search_error(SearchTimeoutError)
    except EmbeddingCancelledError:
        _raise_search_error(SearchCancelledError)
    except (EmbeddingUnavailableError, OSError):
        _raise_search_error(SearchUnavailableError)
    except Exception:  # noqa: BLE001 - never expose provider exceptions
        _raise_search_error(SearchDependencyError)
    if type(vectors) is not list or len(vectors) != 1:
        _raise_search_error(InvalidQueryVectorError)
    vector = vectors[0]
    scorer = _CosineScorer(vector)
    if (
        vector.space != space
        or type(vector.content_hash) is not str
        or vector.content_hash != sha256(encoded).hexdigest()
    ):
        _raise_search_error(InvalidQueryVectorError)
    return scorer


def _check_record(record: ChunkRecord) -> int:
    """Validate the projection and return the UTF-8 bytes charged to this page."""
    if (
        type(record) is not ChunkRecord
        or type(record.schema_version) is not int
        or record.schema_version != 1
        or type(record.repository_id) is not str
        or type(record.relative_path) is not _PATH_TYPE
        or type(record.chunk) is not Chunk
        or type(record.embedding) is not EmbeddingVector
        or type(record.embedding.space) is not EmbeddingSpace
        or type(record.generation) is not int
        or not 1 <= record.generation <= MAX_I64
    ):
        _raise_search_error(IndexCorruptionError)
    chunk = record.chunk
    try:
        wire = path_wire(record.relative_path)
        if type(chunk.content) is not str:
            _raise_search_error(IndexCorruptionError)
        payload = chunk.content.encode("utf-8")
    except (InvalidPublicationError, StoreLimitError, UnicodeEncodeError):
        _raise_search_error(IndexCorruptionError)
    if (
        type(chunk.chunk_id) is not str
        or not _CHUNK_ID.fullmatch(chunk.chunk_id)
        or type(chunk.source_file) is not str
        or chunk.source_file != wire
        or type(chunk.ordinal) is not int
        or chunk.ordinal < 0
        or type(chunk.start_offset) is not int
        or type(chunk.end_offset) is not int
        or not 0 <= chunk.start_offset < chunk.end_offset
        or len(chunk.content) != chunk.end_offset - chunk.start_offset
        or type(chunk.content_hash) is not str
        or chunk.content_hash != sha256(payload).hexdigest()
        or type(record.embedding.content_hash) is not str
        or record.embedding.content_hash != chunk.content_hash
        or (record.code is not None and type(record.code) is not CodeChunkMetadata)
    ):
        _raise_search_error(IndexCorruptionError)
    return len(payload)


def _candidates(
    index: VectorIndex,
    ready: ReadinessDescriptor,
    scorer: _CosineScorer,
) -> Iterator[_Candidate]:
    cursor = None
    seen_cursors: set[str] = set()
    seen_ids: set[str] = set()
    visited = text_bytes = coordinates = matched = 0
    previous_key = None
    path_key = _path_key(ready.source_file)
    for _ in range(_MAX_PAGES):
        page = _store_read(
            index.iterate_chunks,
            space=ready.space,
            path=ready.source_file,
            limit=_PAGE_SIZE,
            cursor=cursor,
        )
        if (
            type(page) is not Page
            or type(page.items) is not tuple
            or len(page.items) > _PAGE_SIZE
        ):
            _raise_search_error(IndexCorruptionError)
        cursor = page.next_cursor
        if cursor is not None:
            if (
                type(cursor) is not Cursor
                or type(cursor.value) is not str
                or not cursor.value
                or cursor.value in seen_cursors
            ):
                _raise_search_error(IndexCorruptionError)
            seen_cursors.add(cursor.value)
        visited += len(page.items)
        if visited > _MAX_RECORDS:
            _raise_search_error(SearchLimitError)
        eligible = []
        for record in page.items:
            text_bytes += _check_record(record)
            if text_bytes > _MAX_TEXT_BYTES:
                _raise_search_error(SearchLimitError)
            chunk = record.chunk
            key = (record.relative_path.as_posix(), chunk.ordinal, chunk.chunk_id)
            if (
                (previous_key is not None and key <= previous_key)
                or chunk.chunk_id in seen_ids
                or record.repository_id != ready.store_token.repository_id
                or (path_key is not None and key[0] != path_key)
                or record.embedding.space != ready.space
            ):
                _raise_search_error(IndexCorruptionError)
            previous_key = key
            seen_ids.add(chunk.chunk_id)
            if (
                ready.file_suffix is None
                or record.relative_path.suffix == ready.file_suffix
            ):
                eligible.append(record)
            else:
                _validated_norm(record.embedding, IndexCorruptionError)
        coordinates += len(eligible) * ready.space.dimension
        if coordinates > _MAX_COORDINATES:
            _raise_search_error(SearchLimitError)
        matched += len(eligible)
        if matched > ready.expected_chunks:
            _raise_search_error(IndexCorruptionError)
        for record in eligible:
            yield _Candidate(
                chunk_id=record.chunk.chunk_id,
                score=scorer.score(record.embedding),
                relative_path=record.relative_path,
                generation=record.generation,
                content_hash=record.chunk.content_hash,
            )
        if cursor is None:
            if matched != ready.expected_chunks:
                _raise_search_error(IncompleteCoverageError)
            return
    _raise_search_error(SearchLimitError)


def _winner_hit(
    index: VectorIndex, ready: ReadinessDescriptor, winner: _Candidate, rank: int
) -> SemanticHit:
    record = _store_read(index.get_chunk, winner.chunk_id)
    if record is None:
        _raise_search_error(StaleSearchError)
    _check_record(record)
    chunk = record.chunk
    if (
        chunk.chunk_id != winner.chunk_id
        or record.repository_id != ready.store_token.repository_id
        or record.relative_path.as_posix() != winner.relative_path.as_posix()
        or record.generation != winner.generation
        or chunk.content_hash != winner.content_hash
        or record.embedding.space != ready.space
    ):
        _raise_search_error(StaleSearchError)
    _validated_norm(record.embedding, IndexCorruptionError)
    code = record.code
    try:
        return SemanticHit(
            chunk_id=winner.chunk_id,
            score=winner.score,
            rank=rank,
            source_file=record.relative_path,
            excerpt=chunk.content[
                : min(_MAX_EXCERPT_CODE_POINTS, len(chunk.content) - 1)
            ],
            metadata=SemanticHitMetadata(
                generation=record.generation,
                start_offset=chunk.start_offset,
                end_offset=chunk.end_offset,
                start_line=code.start_line if code is not None else None,
                end_line=code.end_line if code is not None else None,
            ),
        )
    except InvalidSearchArgumentError:
        _raise_search_error(IndexCorruptionError)


class SemanticSearch:
    """Search a trusted read-only index with a trusted registry of local providers.

    Readiness is an explicit coverage claim, never authorization. The caller owns
    both dependencies and the readiness producer; this class does not open stores.
    """

    __slots__ = ("_index", "_providers", "_readiness")

    def __init__(
        self,
        *,
        index: VectorIndex,
        providers: ProviderRegistry,
        readiness: ReadinessDescriptor | None = None,
    ) -> None:
        self._index = index
        self._providers = providers
        self._readiness = readiness

    def search(
        self,
        query: str,
        /,
        *,
        space: EmbeddingSpace,
        top_k: int = 10,
        source_file: Path | None = None,
        file_suffix: str | None = None,
    ) -> list[SemanticHit]:
        """Return ranked hits only after the complete scan and winner revalidation."""
        encoded = _encode_query(query)
        if type(top_k) is not int or not 1 <= top_k <= _MAX_TOP_K:
            _raise_search_error(InvalidSearchArgumentError)
        _validate_space(space, InvalidSearchArgumentError)
        _validate_filters(source_file, file_suffix)
        ready = self._readiness
        if type(ready) is not ReadinessDescriptor:
            _raise_search_error(IndexNotReadyError)
        _validate_token(ready.store_token, IndexNotReadyError)
        _validate_space(ready.space, IndexNotReadyError)
        try:
            replace(ready)
        except InvalidSearchArgumentError:
            _raise_search_error(IndexNotReadyError)
        initial = _store_read(self._index.observe_store)
        _validate_token(initial, IndexCorruptionError)
        if ready.store_token != initial:
            _raise_search_error(StaleReadinessError)
        if (
            _path_key(ready.source_file) != _path_key(source_file)
            or ready.file_suffix != file_suffix
        ):
            _raise_search_error(IncompleteCoverageError)
        if ready.space != space:
            _raise_search_error(IncompatibleEmbeddingSpaceError)

        scorer = _query_scorer(self._providers, space, query, encoded)
        winners = _select_top_k(_candidates(self._index, ready, scorer), top_k=top_k)
        hits = [
            _winner_hit(self._index, ready, winner, rank)
            for rank, winner in enumerate(winners, 1)
        ]
        final = _store_read(self._index.observe_store)
        _validate_token(final, IndexCorruptionError)
        if final != initial:
            _raise_search_error(StaleSearchError)
        return hits
