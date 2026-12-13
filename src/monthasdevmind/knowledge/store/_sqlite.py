"""SQLite lifecycle, atomic writes, and bounded reads for F008."""

from __future__ import annotations

import hashlib
import math
import os
import re
import sqlite3
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from functools import wraps
from itertools import islice
from pathlib import Path
from typing import Protocol, Self
from uuid import UUID, uuid4

from monthasdevmind.knowledge.chunking.code import (
    ChunkStrategy,
    CodeChunkingResult,
    FallbackReason,
    ParsedSymbol,
    SourceSpan,
    SymbolKind,
)
from monthasdevmind.knowledge.chunking.text import Chunk
from monthasdevmind.knowledge.embedding_contract import (
    EmbeddingError,
    EmbeddingSpace,
    EmbeddingVector,
)
from monthasdevmind.knowledge.policy import (
    AccessDeniedError,
    ConfigurationError,
    FileAccessPolicy,
)
from monthasdevmind.knowledge.policy_fingerprint import policy_fingerprint
from monthasdevmind.knowledge.protected_io import open_protected_binary
from monthasdevmind.knowledge.state_store import compute_repository_identity

from ._advanced import (
    MAX_BATCH_BYTES,
    MAX_BATCH_TARGETS,
    MAX_PAGE_BYTES,
    cursor_anchor,
    cursor_scope,
    json_size,
    make_cursor,
    page_limit,
)
from ._metadata import FrozenJSONObject
from ._protocol import Cursor, Delete, Mutation, MutationResult, Page, Replace, Upsert
from ._schema import APPLICATION_ID, DDL, EXPECTED_SCHEMA, MAX_DATABASE_BYTES
from ._storage import StoragePath
from ._validation import (
    MAX_I64,
    MAX_SOURCE,
    SCHEMA_VERSION,
    path_alias_key,
    path_wire,
    timestamp_wire,
)
from .errors import (
    CommitOutcomeUnknownError,
    InvalidPublicationError,
    MutationDeniedError,
    PathAliasConflictError,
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
    UnsupportedStoreSchemaError,
    _StoreError,
    _without_implicit_context,
)
from .models import (
    AdmittedSource,
    ChunkRecord,
    CodeChunkMetadata,
    CodeDocumentMetadata,
    DocumentRecord,
    MutationAuthorization,
    Publication,
    RevisionToken,
    StoreToken,
    SymbolRecord,
)

_CHUNK_ID = re.compile("c1:[0-9a-f]{64}")
_DOCUMENT = """SELECT path, content_hash, size_bytes, pipeline_fingerprint, generation,
    created_at, updated_at, language, strategy, fallback_reason, chunk_count, symbol_count,
    space_id, metadata FROM documents WHERE path = ?"""
_SPACE = """SELECT provider, model, version, dimension, normalization
    FROM embedding_spaces WHERE space_id = ?"""
_CHUNK_COLUMNS = """chunk_id, ordinal, start_offset, end_offset, content, content_hash,
    start_line, end_line, symbol_index"""
_SYMBOL_COLUMNS = """symbol_index, parent_index, symbol_name, symbol_kind, start_offset,
    end_offset, start_line, end_line, header_end_offset, doc_start_offset, doc_end_offset,
    doc_start_line, doc_end_line"""


class OpenMode(StrEnum):
    READ_ONLY = "read_only"
    READ_WRITE_EXISTING = "read_write_existing"


class MutationAction(StrEnum):
    CREATE = "create"
    MIGRATE = "migrate"
    UPSERT = "upsert"
    REPLACE = "replace"
    DELETE = "delete"
    INVALIDATE = "invalidate"


class MutationAuthorizer(Protocol):
    """Check explicit evidence for this action, repository, target, and policy scope."""

    def authorize(
        self,
        authorization: MutationAuthorization,
        /,
        *,
        action: MutationAction,
        repository_id: str,
        target: Path,
        policy_fingerprint: str,
    ) -> bool: ...


def _sqlite_error(error: sqlite3.Error) -> _StoreError:
    code = (getattr(error, "sqlite_errorcode", None) or 0) & 0xFF
    if code in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
        return StoreBusyError()
    if code == sqlite3.SQLITE_INTERRUPT:
        return StoreCancelledError()
    if code in (
        sqlite3.SQLITE_CORRUPT,
        sqlite3.SQLITE_NOTADB,
        sqlite3.SQLITE_CONSTRAINT,
    ):
        return StoreCorruptionError()
    if code in (sqlite3.SQLITE_FULL, sqlite3.SQLITE_TOOBIG):
        return StoreLimitError()
    return StoreIOError()


def _safe_io[**P, T](operation: Callable[P, T]) -> Callable[P, T]:
    @wraps(operation)
    @_without_implicit_context
    def call(*args: P.args, **kwargs: P.kwargs) -> T:
        try:
            return operation(*args, **kwargs)
        except sqlite3.Error as error:
            failure = _sqlite_error(error)
        except (OSError, ConfigurationError, UnicodeError, OverflowError, RuntimeError):
            failure = StoreIOError()
        raise failure

    return call


def _connect(
    storage: StoragePath,
    *,
    writable: bool,
    timeout: float,
    reject_journal: bool = False,
) -> sqlite3.Connection:
    mode = "rw" if writable else "ro"
    conn = sqlite3.connect(
        f"{storage.path.as_uri()}?mode={mode}",
        uri=True,
        timeout=timeout,
        autocommit=True,
    )
    try:
        storage.check(writing=writable, reject_journal=reject_journal)
        conn.setconfig(sqlite3.SQLITE_DBCONFIG_DEFENSIVE, True)
        conn.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 4 * 1024**2)
        conn.execute("PRAGMA trusted_schema = OFF")
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA temp_store = MEMORY")
        conn.execute("PRAGMA synchronous = FULL")
        conn.execute("PRAGMA secure_delete = ON")
        conn.execute("PRAGMA cache_spill = OFF")
        if not writable:
            conn.execute("PRAGMA query_only = ON")
        for setting, expected in (
            ("foreign_keys", 1),
            ("trusted_schema", 0),
            ("temp_store", 2),
            ("synchronous", 2),
            ("secure_delete", 1),
            ("cache_spill", 0),
            ("query_only", int(not writable)),
        ):
            if _pragma(conn, setting) != expected:
                raise StoreIOError()
    except BaseException:
        conn.close()
        raise
    return conn


def _pragma(conn: sqlite3.Connection, fixed: str):
    return conn.execute(f"PRAGMA {fixed}").fetchone()[0]


@contextmanager
def _transaction(
    conn: sqlite3.Connection, *, write: bool = False, timeout: float = 2.0
) -> Iterator[None]:
    deadline = time.monotonic() + timeout
    conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
    try:
        if write:
            pages = MAX_DATABASE_BYTES // _pragma(conn, "page_size")
            if _pragma(conn, f"max_page_count = {pages}") != pages:
                raise StoreLimitError()
        yield
    except BaseException:
        _rollback(conn)
        raise
    try:
        if write:
            remaining_ms = max(0, math.floor((deadline - time.monotonic()) * 1000))
            conn.execute(f"PRAGMA busy_timeout = {remaining_ms}")
        conn.execute("COMMIT")
    except BaseException:
        if not write or conn.in_transaction:
            _rollback(conn)
            raise
        unknown = True
    else:
        unknown = False
    if unknown:
        raise CommitOutcomeUnknownError()


def _rollback(conn: sqlite3.Connection) -> None:
    if conn.in_transaction:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            conn.close()
        else:
            return
        raise StoreIOError()


def _check_schema(conn: sqlite3.Connection, *, full: bool = False) -> None:
    if (
        _pragma(conn, "application_id") != APPLICATION_ID
        or _pragma(conn, "user_version") != SCHEMA_VERSION
    ):
        raise UnsupportedStoreSchemaError()
    if (
        _pragma(conn, "journal_mode") != "delete"
        or _pragma(conn, "encoding") != "UTF-8"
    ):
        raise UnsupportedStoreSchemaError()
    rows = conn.execute(
        "SELECT name, type, sql FROM sqlite_schema WHERE sql IS NOT NULL LIMIT ?",
        (len(DDL) + 1,),
    ).fetchall()
    if (
        len(rows) != len(DDL)
        or {name: sql for name, kind, sql in rows if kind == "table"} != EXPECTED_SCHEMA
    ):
        raise UnsupportedStoreSchemaError()
    if full and (
        _pragma(conn, "quick_check(1)") != "ok"
        or conn.execute("PRAGMA foreign_key_check").fetchone() is not None
    ):
        raise StoreCorruptionError()


@contextmanager
def _database(
    storage: StoragePath,
    *,
    writable: bool,
    timeout: float,
    reject_journal: bool = False,
) -> Iterator[sqlite3.Connection]:
    with storage.pin_database():
        storage.check(writing=writable, reject_journal=reject_journal)
        with closing(
            _connect(
                storage,
                writable=writable,
                timeout=timeout,
                reject_journal=reject_journal,
            )
        ) as conn:
            yield conn


def _bootstrap(
    conn: sqlite3.Connection, repository: str, fingerprint: str, store_id: UUID
) -> None:
    if (
        _pragma(conn, "application_id") != 0
        or _pragma(conn, "user_version") != 0
        or conn.execute("SELECT 1 FROM sqlite_schema LIMIT 1").fetchone()
        or _pragma(conn, "journal_mode") != "delete"
        or _pragma(conn, "encoding") != "UTF-8"
    ):
        raise UnsupportedStoreSchemaError()
    for statement in DDL:
        conn.execute(statement)
    conn.execute(
        "INSERT INTO store_meta (singleton, repository_id, store_id, revision, "
        "policy_fingerprint, alias_schema) VALUES (1, ?, ?, 0, ?, 1)",
        (repository, str(store_id), fingerprint),
    )
    conn.execute(f"PRAGMA application_id = {APPLICATION_ID}")
    conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


def _scope(policy: FileAccessPolicy) -> tuple[str, str]:
    if not isinstance(policy, FileAccessPolicy):
        raise InvalidPublicationError()
    return compute_repository_identity(policy.config.root), policy_fingerprint(policy)


def _meta(conn: sqlite3.Connection, repository: str, policy: str) -> StoreToken:
    row = conn.execute(
        "SELECT repository_id, store_id, revision, policy_fingerprint "
        "FROM store_meta WHERE singleton = 1"
    ).fetchone()
    if row is None:
        raise StoreCorruptionError()
    if row[0] != repository:
        raise RevisionConflictError()
    if row[3] != policy:
        raise PolicyMismatchError()
    try:
        token = StoreToken(UUID(row[1]), row[0], row[3], row[2])
        if str(token.store_id) == row[1]:
            return token
    except (ValueError, TypeError, InvalidPublicationError, StoreLimitError):
        pass
    raise StoreCorruptionError()


def _authorize(
    authorizer: MutationAuthorizer,
    grant: MutationAuthorization,
    action: MutationAction,
    repository: str,
    policy: str,
    target: Path,
) -> None:
    if type(grant) is not MutationAuthorization:
        raise MutationDeniedError()
    try:
        allowed = authorizer.authorize(
            grant,
            action=action,
            repository_id=repository,
            target=target,
            policy_fingerprint=policy,
        )
    except Exception:  # noqa: BLE001 - injected boundary can fail with private causes
        allowed = False
    if allowed is not True:
        raise MutationDeniedError()


def _source(
    policy: FileAccessPolicy, repository: str, fingerprint: str, path: Path
) -> AdmittedSource:
    wire = path_wire(path)
    root = policy.config.root
    if not policy.evaluate_path(root / path).allowed:
        raise SourceDeniedError()
    # Exact spelling is required even on case-insensitive volumes. Walk only
    # permitted directories; the protected handle still rechecks the final file.
    current = root
    try:
        for index, part in enumerate(wire.split("/")):
            if index and not policy.evaluate_directory(current).allowed:
                raise SourceDeniedError()
            with os.scandir(current) as entries:
                if not any(entry.name == part for entry in entries):
                    raise SourceDeniedError()
            current = current / part
        with open_protected_binary(current, policy) as handle:
            cap = min(policy.config.max_file_size_bytes, MAX_SOURCE)
            if handle.info.size_bytes > cap:
                raise StoreLimitError()
            raw = bytearray()
            for block in handle.iter_chunks():
                if len(raw) + len(block) > cap:
                    raise StoreLimitError()
                raw.extend(block)
            if len(raw) != handle.info.size_bytes or not handle.is_unchanged():
                raise SourceChangedError()
        text = raw.decode("utf-8")
    except (AccessDeniedError, UnicodeError, OSError):
        denied = True
    else:
        denied = False
    if denied:
        raise SourceDeniedError()
    return AdmittedSource(
        repository, path, fingerprint, hashlib.sha256(raw).hexdigest(), len(raw), text
    )


class SQLiteKnowledgeStore:
    """Explicit SQLite v1 lifecycle and single-document atomic publication."""

    def __init__(self) -> None:
        raise TypeError("use SQLiteKnowledgeStore.open() or create()")

    @classmethod
    def _bind(
        cls,
        storage: StoragePath,
        policy: FileAccessPolicy,
        authorizer: MutationAuthorizer,
        mode: OpenMode,
        timeout: float,
        repository: str,
        fingerprint: str,
        store_id: UUID,
    ) -> Self:
        result = cls.__new__(cls)
        result._storage = storage
        result._policy = policy
        result._authorizer = authorizer
        result._mode = mode
        result._timeout = timeout
        result._repository = repository
        result._fingerprint = fingerprint
        result._id = store_id
        result._closed = False
        return result

    @classmethod
    @_safe_io
    def open(
        cls,
        db_path: Path,
        policy: FileAccessPolicy,
        /,
        *,
        mode: OpenMode,
        authorizer: MutationAuthorizer,
        busy_timeout_seconds: float = 2.0,
    ) -> Self:
        if (
            type(mode) is not OpenMode
            or type(busy_timeout_seconds) not in (int, float)
            or not 0.001 <= busy_timeout_seconds <= 5.0
            or not math.isfinite(busy_timeout_seconds)
        ):
            raise InvalidPublicationError()
        repository, fingerprint = _scope(policy)
        storage = StoragePath(db_path, policy.config.root)
        # Prove the database belongs to this store before opening a writer.
        with (
            storage.pin_parents(),
            _database(storage, writable=False, timeout=busy_timeout_seconds) as conn,
            _transaction(conn),
        ):
            _check_schema(conn, full=True)
            token = _meta(conn, repository, fingerprint)
        return cls._bind(
            storage,
            policy,
            authorizer,
            mode,
            busy_timeout_seconds,
            repository,
            fingerprint,
            token.store_id,
        )

    @classmethod
    @_safe_io
    def create(
        cls,
        db_path: Path,
        policy: FileAccessPolicy,
        /,
        *,
        authorizer: MutationAuthorizer,
        authorization: MutationAuthorization,
    ) -> Self:
        repository, fingerprint = _scope(policy)
        storage = StoragePath(db_path, policy.config.root)
        _authorize(
            authorizer,
            authorization,
            MutationAction.CREATE,
            repository,
            fingerprint,
            storage.path,
        )
        store_id = uuid4()
        with storage.pin_parents():
            storage.create_empty(reject_journal=True)
            try:
                with (
                    _database(
                        storage, writable=True, timeout=2.0, reject_journal=True
                    ) as conn,
                    _transaction(conn, write=True),
                ):
                    _bootstrap(conn, repository, fingerprint, store_id)
            except CommitOutcomeUnknownError:
                raise
            except BaseException:
                storage.remove_if_empty()
                raise
        return cls._bind(
            storage,
            policy,
            authorizer,
            OpenMode.READ_WRITE_EXISTING,
            2.0,
            repository,
            fingerprint,
            store_id,
        )

    @classmethod
    @_safe_io
    def migrate(
        cls,
        db_path: Path,
        policy: FileAccessPolicy,
        /,
        *,
        authorizer: MutationAuthorizer,
        authorization: MutationAuthorization,
    ) -> None:
        """No v1 migration steps exist. Verify an authorized current-schema no-op."""
        repository, fingerprint = _scope(policy)
        storage = StoragePath(db_path, policy.config.root)
        _authorize(
            authorizer,
            authorization,
            MutationAction.MIGRATE,
            repository,
            fingerprint,
            storage.path,
        )
        cls.open(
            storage.path, policy, mode=OpenMode.READ_ONLY, authorizer=authorizer
        ).close()

    def close(self) -> None:
        self._closed = True

    @contextmanager
    def _operation(
        self, *, write: bool = False
    ) -> Iterator[tuple[sqlite3.Connection, StoreToken]]:
        if self._closed:
            raise StoreIOError()
        if write and self._mode is OpenMode.READ_ONLY:
            raise MutationDeniedError()
        if _scope(self._policy) != (self._repository, self._fingerprint):
            raise PolicyMismatchError()
        with (
            self._storage.pin_parents(),
            _database(self._storage, writable=write, timeout=self._timeout) as conn,
            _transaction(conn, write=write, timeout=self._timeout),
        ):
            _check_schema(conn)
            token = _meta(conn, self._repository, self._fingerprint)
            if token.store_id != self._id:
                raise RevisionConflictError()
            yield conn, token

    @_safe_io
    def observe_store(self) -> StoreToken:
        with self._operation() as (_, token):
            return token

    @_safe_io
    def observe(self, path: Path, /) -> RevisionToken:
        wire = path_wire(path)
        with self._operation() as (conn, token):
            return _observe(conn, token, path, wire)

    @_safe_io
    def admit_source(self, path: Path, /) -> AdmittedSource:
        self.observe_store()
        source = self._read_source(path)
        self.observe_store()
        return source

    def _read_source(self, path: Path) -> AdmittedSource:
        return _source(self._policy, self._repository, self._fingerprint, path)

    def _require_write(self) -> None:
        if self._closed:
            raise StoreIOError()
        if self._mode is OpenMode.READ_ONLY:
            raise MutationDeniedError()

    def _grant(
        self, grant: MutationAuthorization, action: MutationAction, path: Path
    ) -> None:
        _authorize(
            self._authorizer, grant, action, self._repository, self._fingerprint, path
        )

    @_safe_io
    def upsert_document(
        self,
        publication: Publication,
        /,
        *,
        expected: RevisionToken,
        authorization: MutationAuthorization,
    ) -> DocumentRecord:
        result = self._apply((Upsert(publication, expected),), authorization)[0]
        assert isinstance(result, DocumentRecord)
        return result

    @_safe_io
    def replace_chunks(
        self,
        publication: Publication,
        /,
        *,
        expected: RevisionToken,
        authorization: MutationAuthorization,
    ) -> DocumentRecord:
        result = self._apply((Replace(publication, expected),), authorization)[0]
        assert isinstance(result, DocumentRecord)
        return result

    @_safe_io
    def delete_document(
        self,
        path: Path,
        /,
        *,
        expected: RevisionToken,
        authorization: MutationAuthorization,
    ) -> bool:
        result = self._apply((Delete(path, expected),), authorization)[0]
        assert isinstance(result, bool)
        return result

    @_safe_io
    def apply_batch(
        self, changes: Sequence[Mutation], /, *, authorization: MutationAuthorization
    ) -> tuple[MutationResult, ...]:
        """Apply all changes against one pre-write snapshot or commit none."""
        return self._apply(changes, authorization, bounded=True)

    def _apply(
        self,
        changes: Sequence[Mutation],
        grant: MutationAuthorization,
        *,
        bounded: bool = False,
    ) -> tuple[MutationResult, ...]:
        self._require_write()
        if type(grant) is not MutationAuthorization:
            raise MutationDeniedError()
        drafts = _batch_targets(changes)
        if not drafts:
            self.observe_store()
            return ()
        for draft in drafts:
            self._grant(grant, draft.action, draft.path)
        prepared = _prepare_batch(drafts, bounded=bounded)
        for draft in drafts:
            if draft.publication is None:
                continue
            source = draft.publication.source
            if (source.repository_id, source.policy_fingerprint) != (
                self._repository,
                self._fingerprint,
            ):
                raise PolicyMismatchError()
            if self._read_source(draft.path) != source:
                raise SourceChangedError()
        with self._operation(write=True) as (conn, token):
            return _write_batch(conn, token, prepared)

    @_safe_io
    def invalidate(
        self,
        new_policy: FileAccessPolicy,
        /,
        *,
        expected: StoreToken,
        authorization: MutationAuthorization,
    ) -> StoreToken:
        """Revoke the previous store epoch and purge all live data atomically."""
        self._require_write()
        if type(expected) is not StoreToken:
            raise InvalidPublicationError()
        repository, fingerprint = _scope(new_policy)
        if repository != self._repository:
            raise PolicyMismatchError()
        _authorize(
            self._authorizer,
            authorization,
            MutationAction.INVALIDATE,
            repository,
            fingerprint,
            self._storage.path,
        )
        if _scope(new_policy) != (repository, fingerprint):
            raise PolicyMismatchError()
        with self._operation(write=True) as (conn, token):
            if expected != token:
                raise RevisionConflictError()
            revision = _advance(conn, token)
            conn.execute("DELETE FROM documents")
            _prune_spaces(conn)
            # Rotating the epoch also revokes old handles after an A -> B -> A policy change.
            store_id = uuid4()
            conn.execute(
                "UPDATE store_meta SET store_id = ?, policy_fingerprint = ? WHERE singleton = 1",
                (str(store_id), fingerprint),
            )
            return StoreToken(store_id, repository, fingerprint, revision)

    def _verify_source(self, path: Path, content_hash: str) -> AdmittedSource:
        source = self._read_source(path)
        if source.content_hash != content_hash:
            raise SourceChangedError()
        return source

    @contextmanager
    def _page_operation(
        self, cursor: Cursor | None
    ) -> Iterator[tuple[sqlite3.Connection, StoreToken]]:
        try:
            with self._operation() as state:
                yield state
        except (PolicyMismatchError, RevisionConflictError):
            if cursor is None:
                raise
        else:
            return
        raise StaleCursorError()

    @_safe_io
    def iterate_chunks(
        self,
        *,
        path: Path | None = None,
        space: EmbeddingSpace | None = None,
        include_embedding: bool = False,
        limit: int = 50,
        cursor: Cursor | None = None,
    ) -> Page[ChunkRecord]:
        """Return a bounded chunk page in exact path, ordinal, and chunk-ID order."""
        page_limit(limit)
        if type(include_embedding) is not bool or (
            space is not None and type(space) is not EmbeddingSpace
        ):
            raise InvalidPublicationError()
        wire = path_wire(path) if path is not None else None
        with self._page_operation(cursor) as (conn, token):
            scope = cursor_scope(
                token,
                "chunks",
                wire,
                space.identity if space is not None else None,
                include_embedding,
            )
            anchor = cursor_anchor(cursor, scope, symbols=False)
            rows = _chunk_page_rows(conn, wire, space, anchor, limit)
            page, hashes = _chunk_page(
                conn, token, rows, include_embedding, limit, scope
            )
        current_path = None
        for record in page.items:
            if record.relative_path.as_posix() != current_path:
                current_path = record.relative_path.as_posix()
                source = self._verify_source(record.relative_path, hashes[current_path])
            _check_chunk_slice(source, record.chunk)
        self._check_page_epoch(cursor)
        return page

    @_safe_io
    def iterate_symbols(
        self,
        path: Path,
        /,
        *,
        limit: int = 50,
        cursor: Cursor | None = None,
    ) -> Page[SymbolRecord]:
        """Return a bounded page of F007 symbols in source order."""
        page_limit(limit)
        wire = path_wire(path)
        with self._page_operation(cursor) as (conn, token):
            scope = cursor_scope(token, "symbols", wire)
            anchor = cursor_anchor(cursor, scope, symbols=True)
            document = conn.execute(_DOCUMENT, (wire,)).fetchone()
            page = _symbol_page(conn, token, path, wire, document, anchor, limit, scope)
        if page.items:
            source = self._verify_source(path, document[1])
            if any(
                item.symbol.span.end_offset > len(source.text) for item in page.items
            ):
                raise StoreCorruptionError()
        self._check_page_epoch(cursor)
        return page

    def _check_page_epoch(self, cursor: Cursor | None) -> None:
        # Recheck revocation after filesystem I/O without keeping a read lock.
        with self._page_operation(cursor):
            pass

    @_safe_io
    def get_document(self, path: Path, /) -> DocumentRecord | None:
        wire = path_wire(path)
        with self._operation() as (conn, token):
            row = conn.execute(_DOCUMENT, (wire,)).fetchone()
            if row is None:
                return None
            result = _document_record(conn, token, row)
        self._verify_source(path, result.content_hash)
        self.observe_store()
        return result

    @_safe_io
    def get_chunk(
        self, chunk_id: str, /, *, include_embedding: bool = False
    ) -> ChunkRecord | None:
        if (
            type(chunk_id) is not str
            or not _CHUNK_ID.fullmatch(chunk_id)
            or type(include_embedding) is not bool
        ):
            raise InvalidPublicationError()
        with self._operation() as (conn, token):
            chunks = conn.execute(
                f"SELECT path, generation, {_CHUNK_COLUMNS} FROM chunks WHERE chunk_id = ?",
                (chunk_id,),
            ).fetchone()
            if chunks is None:
                return None
            document = conn.execute(_DOCUMENT, (chunks[0],)).fetchone()
            if document is None:
                raise StoreCorruptionError()
            result = _chunk_record(
                conn,
                token,
                (document[4], document[6], document[12]),
                chunks,
                include_embedding,
            )
        source = self._verify_source(result.relative_path, document[1])
        _check_chunk_slice(source, result.chunk)
        self.observe_store()
        return result


def _observe(
    conn: sqlite3.Connection, token: StoreToken, path: Path, wire: str
) -> RevisionToken:
    row = conn.execute(
        "SELECT generation FROM documents WHERE path = ?", (wire,)
    ).fetchone()
    return RevisionToken(
        token.store_id,
        token.repository_id,
        token.policy_fingerprint,
        path,
        row[0] if row is not None else None,
        token.store_revision if row is None else None,
    )


def _advance(conn: sqlite3.Connection, token: StoreToken) -> int:
    if token.store_revision >= MAX_I64:
        raise StoreLimitError()
    revision = token.store_revision + 1
    conn.execute("UPDATE store_meta SET revision = ? WHERE singleton = 1", (revision,))
    return revision


@dataclass(frozen=True, slots=True, repr=False)
class _Draft:
    action: MutationAction
    path: Path
    wire: str
    expected: RevisionToken
    publication: Publication | None


@dataclass(frozen=True, slots=True, repr=False)
class _Prepared:
    draft: _Draft
    rows: _Rows | None
    alias: str | None


def _batch_targets(changes: Sequence[Mutation]) -> tuple[_Draft, ...]:
    if not isinstance(changes, Sequence) or isinstance(changes, (str, bytes)):
        raise InvalidPublicationError()
    if len(changes) > MAX_BATCH_TARGETS:
        raise StoreLimitError()
    drafts = []
    seen = set()
    for change in islice(changes, MAX_BATCH_TARGETS + 1):
        if len(drafts) == MAX_BATCH_TARGETS:
            raise StoreLimitError()
        publication = None
        if type(change) is Delete:
            action, path = MutationAction.DELETE, change.path
        elif (
            type(change) in (Upsert, Replace)
            and type(change.publication) is Publication
        ):
            publication = change.publication
            action = (
                MutationAction.UPSERT
                if type(change) is Upsert
                else MutationAction.REPLACE
            )
            path = publication.source.relative_path
        else:
            raise InvalidPublicationError()
        wire = path_wire(path)
        if wire in seen or type(change.expected) is not RevisionToken:
            raise InvalidPublicationError()
        seen.add(wire)
        drafts.append(_Draft(action, path, wire, change.expected, publication))
    return tuple(drafts)


def _prepare_batch(
    drafts: tuple[_Draft, ...], *, bounded: bool
) -> tuple[_Prepared, ...]:
    # The byte limit applies to a compact canonical JSON array, including its
    # envelope, exact admitted text/chunk text, and Base64 vector payloads.
    remaining = MAX_BATCH_BYTES - (len(drafts) + 1)
    result = []
    for draft in drafts:
        publication = draft.publication
        rows = _publication_rows(publication) if publication is not None else None
        alias = path_alias_key(draft.path) if publication is not None else None
        result.append(_Prepared(draft, rows, alias))
        if not bounded:
            continue
        token = draft.expected
        payload = {
            "action": draft.action.value,
            "target": draft.wire,
            "expected": (
                str(token.store_id),
                token.repository_id,
                token.policy_fingerprint,
                path_wire(token.relative_path),
                token.generation,
                token.store_revision,
            ),
        }
        if publication is not None:
            source = publication.source
            payload["publication"] = {
                "source": (
                    source.repository_id,
                    source.policy_fingerprint,
                    source.content_hash,
                    source.size_bytes,
                    source.text,
                ),
                "pipeline_fingerprint": publication.pipeline_fingerprint,
                "metadata": publication.metadata.to_dict(),
                "rows": rows,
                "space": publication.embeddings.space.to_dict()
                if publication.embeddings is not None
                else None,
            }
        remaining -= json_size(payload, remaining)
        if remaining < 0:
            raise StoreLimitError()
    return tuple(result)


def _write_batch(
    conn: sqlite3.Connection, token: StoreToken, prepared: tuple[_Prepared, ...]
) -> tuple[MutationResult, ...]:
    results: list[MutationResult | None] = []
    pending: list[tuple[int, _Prepared, tuple | None]] = []
    for index, item in enumerate(prepared):
        draft = item.draft
        observed = _observe(conn, token, draft.path, draft.wire)
        if draft.expected != observed:
            raise RevisionConflictError()
        if draft.action is MutationAction.DELETE:
            exists = observed.generation is not None
            results.append(exists)
            if exists:
                pending.append((index, item, None))
            continue
        assert draft.publication is not None and item.rows is not None
        existing = conn.execute(_DOCUMENT, (draft.wire,)).fetchone()
        source = draft.publication.source
        if draft.action is MutationAction.REPLACE and (
            existing is None or existing[1] != source.content_hash
        ):
            raise InvalidPublicationError()
        if existing is not None and _identical(
            conn, existing, source, draft.publication, item.rows
        ):
            results.append(_document_record(conn, token, existing))
        else:
            results.append(None)
            pending.append((index, item, existing))
    if pending:
        _apply_pending(conn, token, pending, results)
    assert all(result is not None for result in results)
    return tuple(result for result in results if result is not None)


def _apply_pending(
    conn: sqlite3.Connection,
    token: StoreToken,
    pending: list[tuple[int, _Prepared, tuple | None]],
    results: list[MutationResult | None],
) -> None:
    removed = {item.draft.wire for _, item, _ in pending}
    aliases = set()
    for _, item, _ in pending:
        if item.alias is None:
            continue
        owner = conn.execute(
            "SELECT path FROM documents WHERE alias_key = ?", (item.alias,)
        ).fetchone()
        if item.alias in aliases or (owner is not None and owner[0] not in removed):
            raise PathAliasConflictError()
        aliases.add(item.alias)

    generation = _advance(conn, token)
    conn.executemany(
        "DELETE FROM documents WHERE path = ?",
        ((item.draft.wire,) for _, item, _ in pending),
    )
    now = timestamp_wire(datetime.now(UTC))
    for index, item, existing in pending:
        draft = item.draft
        if draft.publication is None:
            continue
        assert item.alias is not None and item.rows is not None
        created = existing[5] if existing is not None else now
        updated = max(now, existing[6]) if existing is not None else now
        _insert(
            conn,
            draft.wire,
            item.alias,
            generation,
            created,
            updated,
            draft.publication,
            item.rows,
        )
        results[index] = _document_record(
            conn, token, conn.execute(_DOCUMENT, (draft.wire,)).fetchone()
        )
    _prune_spaces(conn)


def _chunk_page_rows(
    conn: sqlite3.Connection,
    wire: str | None,
    space: EmbeddingSpace | None,
    anchor: str | int | None,
    limit: int,
) -> sqlite3.Cursor:
    filters = []
    params = []
    if wire is not None:
        filters.append("c.path = ?")
        params.append(wire)
    if space is not None:
        filters.append("""d.space_id = (SELECT space_id FROM embedding_spaces
            WHERE provider = ? AND model = ? AND version = ? AND dimension = ? AND normalization = ?)""")
        params.extend(space.identity)
    if anchor is not None:
        key = conn.execute(
            "SELECT c.path, c.ordinal FROM chunks c JOIN documents d ON d.path = c.path WHERE "
            + " AND ".join(["c.chunk_id = ?", *filters]),
            (anchor, *params),
        ).fetchone()
        if key is None:
            raise StaleCursorError()
        filters.append(
            "(c.path COLLATE BINARY, c.ordinal, c.chunk_id COLLATE BINARY) > (?, ?, ?)"
        )
        params.extend((*key, anchor))
    where = " WHERE " + " AND ".join(filters) if filters else ""
    columns = ", ".join(f"c.{column.strip()}" for column in _CHUNK_COLUMNS.split(","))
    return conn.execute(
        f"""SELECT d.content_hash, d.generation, d.updated_at, d.space_id,
            c.path, c.generation, {columns}
            FROM chunks c JOIN documents d ON d.path = c.path {where}
            ORDER BY c.path COLLATE BINARY, c.ordinal, c.chunk_id COLLATE BINARY LIMIT ?""",
        (*params, limit + 1),
    )


def _read_page[T](
    rows: Iterator[tuple],
    build: Callable[[tuple], T],
    project: Callable[[T], object],
    key: Callable[[T], str | int],
    limit: int,
    scope: str,
) -> Page[T]:
    items = []
    used = 2  # JSON array brackets
    for row in rows:
        if len(items) == limit:
            return Page(tuple(items), make_cursor(scope, key(items[-1])))
        item = build(row)
        size = json_size(project(item), MAX_PAGE_BYTES - 2)
        if size + 2 > MAX_PAGE_BYTES:
            raise StoreLimitError()
        if used + size + bool(items) > MAX_PAGE_BYTES:
            return Page(tuple(items), make_cursor(scope, key(items[-1])))
        used += size + bool(items)
        items.append(item)
    return Page(tuple(items), None)


def _chunk_page(
    conn: sqlite3.Connection,
    token: StoreToken,
    rows: sqlite3.Cursor,
    include_embedding: bool,
    limit: int,
    scope: str,
) -> tuple[Page[ChunkRecord], dict[str, str]]:
    digests: dict[str, str] = {}

    def build(row: tuple) -> ChunkRecord:
        digests[row[4]] = row[0]
        return _chunk_record(conn, token, row[1:4], row[4:], include_embedding)

    return _read_page(
        rows,
        build,
        lambda item: item.to_dict(include_payload=True),
        lambda item: item.chunk.chunk_id,
        limit,
        scope,
    ), digests


def _symbol_page(
    conn: sqlite3.Connection,
    token: StoreToken,
    path: Path,
    wire: str,
    document: tuple | None,
    anchor: str | int | None,
    limit: int,
    scope: str,
) -> Page[SymbolRecord]:
    if document is None:
        if anchor is not None:
            raise StaleCursorError()
        return Page((), None)
    generation = document[4]
    if (
        anchor is not None
        and conn.execute(
            "SELECT 1 FROM symbols WHERE path = ? AND generation = ? AND symbol_index = ?",
            (wire, generation, anchor),
        ).fetchone()
        is None
    ):
        raise StaleCursorError()
    rows = conn.execute(
        f"SELECT {_SYMBOL_COLUMNS} FROM symbols WHERE path = ? AND generation = ? "
        "AND symbol_index > ? ORDER BY symbol_index LIMIT ?",
        (wire, generation, -1 if anchor is None else anchor, limit + 1),
    )
    return _read_page(
        rows,
        lambda row: _symbol_record(token, path, generation, row),
        SymbolRecord.to_dict,
        lambda item: item.symbol_index,
        limit,
        scope,
    )


def _symbol_record(
    token: StoreToken, path: Path, generation: int, row: tuple
) -> SymbolRecord:
    index, parent, name, kind, start, end, line, last, header, *doc = row
    try:
        symbol = ParsedSymbol(
            name,
            SymbolKind(kind),
            parent,
            SourceSpan(start, end, line, last),
            header,
            None if doc == [None, None, None, None] else SourceSpan(*doc),
        )
        return SymbolRecord(
            SCHEMA_VERSION, token.repository_id, path, generation, index, symbol
        )
    except (TypeError, ValueError, InvalidPublicationError, StoreLimitError):
        pass
    raise StoreCorruptionError()


def _check_chunk_slice(source: AdmittedSource, chunk: Chunk) -> None:
    if source.text[chunk.start_offset : chunk.end_offset] != chunk.content:
        raise StoreCorruptionError()


def _space(conn: sqlite3.Connection, space_id: int | None) -> EmbeddingSpace | None:
    if space_id is None:
        return None
    row = conn.execute(_SPACE, (space_id,)).fetchone()
    if row is not None:
        try:
            return EmbeddingSpace(
                provider=row[0],
                model=row[1],
                version=row[2],
                dimension=row[3],
                normalization=row[4],
            )
        except EmbeddingError:
            pass
    raise StoreCorruptionError()


def _timestamp(value: str) -> datetime:
    if not value.endswith("Z"):
        raise ValueError
    result = datetime.fromisoformat(value)
    if timestamp_wire(result) != value:
        raise ValueError
    return result


def _document_record(
    conn: sqlite3.Connection, token: StoreToken, row: tuple
) -> DocumentRecord:
    (
        wire,
        digest,
        size,
        pipeline,
        generation,
        created,
        updated,
        language,
        strategy,
        fallback,
        chunks,
        symbols,
        space_id,
        metadata,
    ) = row
    try:
        path = Path(wire)
        if path_wire(path) != wire or (
            strategy is None and (language is not None or fallback is not None)
        ):
            raise ValueError
        code = (
            None
            if strategy is None
            else CodeDocumentMetadata(
                language,
                ChunkStrategy(strategy),
                FallbackReason(fallback) if fallback is not None else None,
            )
        )
        return DocumentRecord(
            SCHEMA_VERSION,
            token.repository_id,
            path,
            digest,
            size,
            token.policy_fingerprint,
            pipeline,
            generation,
            _timestamp(created),
            _timestamp(updated),
            chunks,
            symbols,
            code,
            _space(conn, space_id),
            FrozenJSONObject.from_json(metadata),
        )
    except (ValueError, TypeError, InvalidPublicationError, StoreLimitError):
        pass
    raise StoreCorruptionError()


def _chunk_record(
    conn: sqlite3.Connection,
    token: StoreToken,
    document: tuple[int, str, int | None],
    row: tuple,
    with_embedding: bool,
) -> ChunkRecord:
    (
        wire,
        generation,
        identifier,
        ordinal,
        start,
        end,
        text,
        digest,
        start_line,
        end_line,
        symbol,
    ) = row
    if document[0] != generation:
        raise StoreCorruptionError()
    try:
        path = Path(wire)
        if path_wire(path) != wire or (
            start_line is None and (end_line is not None or symbol is not None)
        ):
            raise ValueError
        vector = None
        if with_embedding and (space := _space(conn, document[2])) is not None:
            raw = conn.execute(
                "SELECT content_hash, payload FROM vectors WHERE chunk_id = ?",
                (identifier,),
            ).fetchone()
            if raw is None or raw[0] != digest:
                raise ValueError
            vector = EmbeddingVector.from_blob(
                space=space, content_hash=digest, blob=raw[1]
            )
        return ChunkRecord(
            SCHEMA_VERSION,
            token.repository_id,
            path,
            generation,
            Chunk(identifier, wire, ordinal, start, end, text, digest),
            _timestamp(document[1]),
            None
            if start_line is None
            else CodeChunkMetadata(start_line, end_line, symbol),
            vector,
        )
    except (
        ValueError,
        TypeError,
        InvalidPublicationError,
        StoreLimitError,
        EmbeddingError,
    ):
        pass
    raise StoreCorruptionError()


type _Rows = tuple[tuple, tuple[tuple, ...], tuple[tuple, ...], tuple[tuple, ...]]


def _publication_rows(publication: Publication) -> _Rows:
    result = publication.result
    if isinstance(result, CodeChunkingResult):
        code = (result.language, result.strategy.value, result.fallback_reason)
        chunks = (
            (item.chunk, item.start_line, item.end_line, item.symbol_index)
            for item in result.chunks
        )
        symbols = tuple(
            (
                index,
                symbol.parent_index,
                symbol.symbol_name,
                symbol.symbol_kind.value,
                symbol.span.start_offset,
                symbol.span.end_offset,
                symbol.span.start_line,
                symbol.span.end_line,
                symbol.header_end_offset,
                *(
                    (None, None, None, None)
                    if (doc := symbol.docstring_span) is None
                    else (
                        doc.start_offset,
                        doc.end_offset,
                        doc.start_line,
                        doc.end_line,
                    )
                ),
            )
            for index, symbol in enumerate(result.symbols)
        )
    else:
        code, symbols = (None, None, None), ()
        chunks = ((chunk, None, None, None) for chunk in result)
    chunk_rows = tuple(
        (
            chunk.chunk_id,
            chunk.ordinal,
            chunk.start_offset,
            chunk.end_offset,
            chunk.content,
            chunk.content_hash,
            start_line,
            end_line,
            symbol_index,
        )
        for chunk, start_line, end_line, symbol_index in chunks
    )
    vectors = (
        ()
        if publication.embeddings is None
        else tuple(
            (chunk[0], vector.content_hash, vector.to_blob())
            for chunk, vector in zip(
                chunk_rows, publication.embeddings.vectors, strict=True
            )
        )
    )
    return code, chunk_rows, symbols, vectors


def _identical(
    conn: sqlite3.Connection,
    existing: tuple,
    source: AdmittedSource,
    publication: Publication,
    rows: _Rows,
) -> bool:
    code, chunks, symbols, vectors = rows
    if (
        existing[1:4]
        != (source.content_hash, source.size_bytes, publication.pipeline_fingerprint)
        or existing[7:12] != (*code, len(chunks), len(symbols))
        or existing[13] != publication.metadata.to_json()
        or _space(conn, existing[12])
        != (
            publication.embeddings.space if publication.embeddings is not None else None
        )
    ):
        return False
    where = "WHERE path = ? AND generation = ?"
    keys = (existing[0], existing[4])
    for statement, expected in (
        (f"SELECT {_CHUNK_COLUMNS} FROM chunks {where} ORDER BY ordinal", chunks),
        (
            f"SELECT {_SYMBOL_COLUMNS} FROM symbols {where} ORDER BY symbol_index",
            symbols,
        ),
        (
            """SELECT v.chunk_id, v.content_hash, v.payload FROM vectors v
            JOIN chunks c ON c.chunk_id = v.chunk_id
            WHERE v.path = ? AND v.generation = ? ORDER BY c.ordinal""",
            vectors,
        ),
    ):
        actual = conn.execute(
            statement + " LIMIT ?", (*keys, len(expected) + 1)
        ).fetchall()
        if tuple(actual) != expected:
            return False
    return True


def _insert(
    conn: sqlite3.Connection,
    wire: str,
    alias: str,
    generation: int,
    created: str,
    updated: str,
    publication: Publication,
    rows: _Rows,
) -> None:
    code, chunks, symbols, vectors = rows
    space_id = None
    if publication.embeddings is not None:
        identity = publication.embeddings.space.identity
        conn.execute(
            """INSERT INTO embedding_spaces (provider, model, version, dimension, normalization)
            VALUES (?, ?, ?, ?, ?) ON CONFLICT(provider, model, version, dimension, normalization)
            DO NOTHING""",
            identity,
        )
        space_id = conn.execute(
            "SELECT space_id FROM embedding_spaces WHERE provider = ? AND model = ? "
            "AND version = ? AND dimension = ? AND normalization = ?",
            identity,
        ).fetchone()[0]
    conn.execute(
        """INSERT INTO documents (path, alias_key, content_hash, size_bytes, pipeline_fingerprint,
            generation, created_at, updated_at, language, strategy, fallback_reason,
            chunk_count, symbol_count, space_id, metadata)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            wire,
            alias,
            publication.source.content_hash,
            publication.source.size_bytes,
            publication.pipeline_fingerprint,
            generation,
            created,
            updated,
            *code,
            len(chunks),
            len(symbols),
            space_id,
            publication.metadata.to_json(),
        ),
    )
    conn.executemany(
        f"INSERT INTO symbols (path, generation, {_SYMBOL_COLUMNS}) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ((wire, generation, *symbol) for symbol in symbols),
    )
    conn.executemany(
        f"INSERT INTO chunks (path, generation, {_CHUNK_COLUMNS}) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ((wire, generation, *chunk) for chunk in chunks),
    )
    if vectors:
        conn.executemany(
            """INSERT INTO vectors (chunk_id, path, generation, content_hash, space_id,
                dimension, codec_version, payload) VALUES (?, ?, ?, ?, ?, ?, 1, ?)""",
            (
                (
                    chunk,
                    wire,
                    generation,
                    digest,
                    space_id,
                    publication.embeddings.space.dimension,
                    payload,
                )
                for chunk, digest, payload in vectors
            ),
        )


def _prune_spaces(conn: sqlite3.Connection) -> None:
    conn.execute(
        "DELETE FROM embedding_spaces WHERE NOT EXISTS "
        "(SELECT 1 FROM documents WHERE documents.space_id = embedding_spaces.space_id)"
    )
