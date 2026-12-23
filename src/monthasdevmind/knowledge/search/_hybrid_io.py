"""Private F011 read orchestration over public F008 and F010 contracts."""

from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from pathlib import Path

from monthasdevmind.knowledge.chunking.text import Chunk
from monthasdevmind.knowledge.embeddings import (
    EmbeddingConfigurationError,
    EmbeddingSpace,
    EmbeddingValidationError,
    EmbeddingVector,
)
from monthasdevmind.knowledge.store import (
    ChunkRecord,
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

from . import errors as semantic_errors
from ._lexical import (
    _MAX_CHUNKS,
    _MAX_TEXT_BYTES,
    _LexicalCandidate,
    _LexicalQuery,
    _score,
    _utf8_size,
)
from .hybrid_errors import (
    HybridAccessDeniedError,
    HybridCancelledError,
    HybridConfigurationError,
    HybridDependencyError,
    HybridIndexCorruptionError,
    HybridLimitError,
    HybridNotReadyError,
    HybridPolicyChangedError,
    HybridSearchError,
    HybridSourceChangedError,
    HybridTimeoutError,
    HybridUnavailableError,
    IncompatibleHybridSpaceError,
    IncompleteHybridCoverageError,
    InvalidHybridArgumentError,
    InvalidHybridQueryError,
    InvalidHybridQueryVectorError,
    StaleHybridReadinessError,
    StaleHybridSearchError,
    _raise_redacted,
)
from .semantic import SemanticHitMetadata

_PAGE_SIZE = 32
# Pagine ricavate dal tetto sui frammenti (+1 per l'ultima pagina vuota col cursore a None):
# 320 x 32 = 10_240 cadeva prima di _MAX_CHUNKS, con lo stesso errore.
_MAX_PAGES = -(-_MAX_CHUNKS // _PAGE_SIZE) + 1
_PATH_TYPE = type(Path())

_STORE_ERRORS = (
    (SourceDeniedError, HybridAccessDeniedError),
    (SourceChangedError, HybridSourceChangedError),
    (PolicyMismatchError, HybridPolicyChangedError),
    ((StaleCursorError, RevisionConflictError), StaleHybridSearchError),
    (StoreLimitError, HybridLimitError),
    ((InvalidPublicationError, StoreCorruptionError), HybridIndexCorruptionError),
    (UnsupportedStoreSchemaError, HybridConfigurationError),
    ((StoreBusyError, TimeoutError), HybridTimeoutError),
    (StoreCancelledError, HybridCancelledError),
    ((StoreIOError, OSError), HybridUnavailableError),
)

_SEMANTIC_ERRORS = (
    (semantic_errors.InvalidQueryError, InvalidHybridQueryError),
    (semantic_errors.InvalidSearchArgumentError, InvalidHybridArgumentError),
    (semantic_errors.SearchLimitError, HybridLimitError),
    (
        (semantic_errors.StaleReadinessError, semantic_errors.StaleSearchError),
        StaleHybridSearchError,
    ),
    (semantic_errors.IncompleteCoverageError, IncompleteHybridCoverageError),
    (semantic_errors.IndexNotReadyError, HybridNotReadyError),
    (semantic_errors.IncompatibleEmbeddingSpaceError, IncompatibleHybridSpaceError),
    (semantic_errors.InvalidQueryVectorError, InvalidHybridQueryVectorError),
    (semantic_errors.IndexCorruptionError, HybridIndexCorruptionError),
    (semantic_errors.SearchAccessDeniedError, HybridAccessDeniedError),
    (semantic_errors.SearchPolicyChangedError, HybridPolicyChangedError),
    (semantic_errors.SearchSourceChangedError, HybridSourceChangedError),
    (semantic_errors.SearchConfigurationError, HybridConfigurationError),
    (semantic_errors.SearchTimeoutError, HybridTimeoutError),
    (semantic_errors.SearchCancelledError, HybridCancelledError),
    (semantic_errors.SearchUnavailableError, HybridUnavailableError),
)

type _ErrorMappings = tuple[
    tuple[type[Exception] | tuple[type[Exception], ...], type[HybridSearchError]], ...
]


def _read[T, **P](
    mappings: _ErrorMappings, call: Callable[P, T], /, *args: P.args, **kwargs: P.kwargs
) -> T:
    try:
        return call(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001 - dependency diagnostics are private
        for kind, mapped in mappings:
            if isinstance(exc, kind):
                _raise_redacted(mapped())
        _raise_redacted(HybridDependencyError())


def _validate_token(token: StoreToken, error: type[HybridSearchError]) -> None:
    if type(token) is not StoreToken:
        _raise_redacted(error())
    try:
        replace(token)
    except (InvalidPublicationError, StoreLimitError, AttributeError):
        _raise_redacted(error())


def _check_token(
    store: KnowledgeStore, expected: StoreToken, *, initial: bool = False
) -> None:
    current = _read(_STORE_ERRORS, store.observe_store)
    _validate_token(current, HybridIndexCorruptionError)
    if current != expected:
        error = StaleHybridReadinessError if initial else StaleHybridSearchError
        _raise_redacted(error())


@dataclass(frozen=True, slots=True, repr=False)
class _SemanticIndex:
    """Implement public VectorIndex on the same caller-owned read-only handle."""

    store: KnowledgeStore

    def observe_store(self) -> StoreToken:
        return self.store.observe_store()

    def iterate_chunks(
        self,
        *,
        space: EmbeddingSpace,
        path: Path | None = None,
        limit: int = _PAGE_SIZE,
        cursor: Cursor | None = None,
    ) -> Page[ChunkRecord]:
        return self.store.iterate_chunks(
            path=path, space=space, include_embedding=True, limit=limit, cursor=cursor
        )

    def get_chunk(self, chunk_id: str, /) -> ChunkRecord | None:
        return self.store.get_chunk(chunk_id, include_embedding=True)


@dataclass(frozen=True, slots=True, repr=False)
class _Reference:
    path: Path
    metadata: SemanticHitMetadata
    digest: str
    excerpt: str


def _reference(record: ChunkRecord) -> _Reference:
    chunk, code = record.chunk, record.code
    return _Reference(
        record.relative_path,
        SemanticHitMetadata(
            generation=record.generation,
            start_offset=chunk.start_offset,
            end_offset=chunk.end_offset,
            start_line=None if code is None else code.start_line,
            end_line=None if code is None else code.end_line,
        ),
        chunk.content_hash,
        chunk.content[: min(240, len(chunk.content) - 1)],
    )


def _check_record(record: ChunkRecord, *, embedded: bool) -> None:
    if (
        type(record) is not ChunkRecord
        or type(getattr(record, "chunk", None)) is not Chunk
        or type(getattr(record, "relative_path", None)) is not _PATH_TYPE
        or type(getattr(record.chunk, "content", None)) is not str
    ):
        _raise_redacted(HybridIndexCorruptionError())
    try:
        vector = record.embedding
        if embedded:
            if (
                type(vector) is not EmbeddingVector
                or type(vector.space) is not EmbeddingSpace
            ):
                _raise_redacted(HybridIndexCorruptionError())
            replace(vector, space=replace(vector.space))
        elif vector is not None:
            _raise_redacted(HybridIndexCorruptionError())
        # Public constructors recheck F006 identity/digest and F008 record consistency.
        replace(record, chunk=replace(record.chunk))
    except (
        AttributeError,
        TypeError,
        ValueError,
        InvalidPublicationError,
        StoreLimitError,
        EmbeddingConfigurationError,
        EmbeddingValidationError,
    ):
        _raise_redacted(HybridIndexCorruptionError())


def _lexical_matches(
    store: KnowledgeStore,
    query: _LexicalQuery,
    *,
    token: StoreToken,
    expected_chunks: int,
    source_file: Path | None,
    file_suffix: str | None,
) -> Iterator[tuple[_LexicalCandidate, _Reference]]:
    cursor = None
    seen_cursors: set[str] = set()
    seen_ids: set[str] = set()
    matched = 0
    remaining = _MAX_TEXT_BYTES
    previous_key = None
    path = None if source_file is None else source_file.as_posix()
    for _ in range(_MAX_PAGES):
        page = _read(
            _STORE_ERRORS,
            store.iterate_chunks,
            path=source_file,
            space=None,
            include_embedding=False,
            limit=_PAGE_SIZE,
            cursor=cursor,
        )
        if (
            type(page) is not Page
            or type(page.items) is not tuple
            or len(page.items) > _PAGE_SIZE
        ):
            _raise_redacted(HybridIndexCorruptionError())
        cursor = page.next_cursor
        if cursor is not None:
            if (
                type(cursor) is not Cursor
                or type(getattr(cursor, "value", None)) is not str
                or not cursor.value
                or cursor.value in seen_cursors
            ):
                _raise_redacted(HybridIndexCorruptionError())
            seen_cursors.add(cursor.value)
        if len(seen_ids) + len(page.items) > _MAX_CHUNKS:
            _raise_redacted(HybridLimitError())
        eligible = []
        for record in page.items:
            _check_record(record, embedded=False)
            chunk = record.chunk
            remaining -= _utf8_size(
                chunk.content, remaining, HybridIndexCorruptionError
            )
            key = (record.relative_path.as_posix(), chunk.ordinal, chunk.chunk_id)
            if (
                record.repository_id != token.repository_id
                or (path is not None and key[0] != path)
                or (previous_key is not None and key <= previous_key)
                or chunk.chunk_id in seen_ids
            ):
                _raise_redacted(HybridIndexCorruptionError())
            seen_ids.add(chunk.chunk_id)
            previous_key = key
            if file_suffix is None or record.relative_path.suffix == file_suffix:
                eligible.append(record)
        matched += len(eligible)
        if matched > expected_chunks:
            _raise_redacted(HybridIndexCorruptionError())
        for record in eligible:
            score = _score(record.chunk.content, query.terms)
            if score:
                yield (
                    _LexicalCandidate(record.chunk.chunk_id, score),
                    _reference(record),
                )
        if cursor is None:
            if matched != expected_chunks:
                _raise_redacted(IncompleteHybridCoverageError())
            return
    _raise_redacted(HybridLimitError())


def _winner(
    store: KnowledgeStore,
    token: StoreToken,
    chunk_id: str,
    path: Path,
    metadata: SemanticHitMetadata,
    *,
    digest: str | None,
    space: EmbeddingSpace | None,
) -> _Reference:
    record = _read(
        _STORE_ERRORS, store.get_chunk, chunk_id, include_embedding=space is not None
    )
    if record is None:
        _raise_redacted(StaleHybridSearchError())
    _check_record(record, embedded=space is not None)
    reference = _reference(record)
    if (
        record.chunk.chunk_id != chunk_id
        or record.repository_id != token.repository_id
        or reference.path.as_posix() != path.as_posix()
        or reference.metadata != metadata
        or (digest is not None and reference.digest != digest)
        or (space is not None and record.embedding.space != space)
    ):
        _raise_redacted(StaleHybridSearchError())
    return reference
