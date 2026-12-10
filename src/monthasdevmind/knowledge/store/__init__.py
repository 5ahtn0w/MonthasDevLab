"""F008 domain contracts and lazily exposed SQLite storage."""

from typing import TYPE_CHECKING

from ._metadata import FrozenJSONObject
from ._protocol import (
    Cursor,
    Delete,
    KnowledgeStore,
    Mutation,
    MutationResult,
    Page,
    Replace,
    Upsert,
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
)
from .models import (
    AdmittedSource,
    ChunkRecord,
    CodeChunkMetadata,
    CodeDocumentMetadata,
    DocumentRecord,
    EmbeddingSet,
    MutationAuthorization,
    Publication,
    RevisionToken,
    StoreToken,
    SymbolRecord,
)

if TYPE_CHECKING:
    from ._sqlite import (
        MutationAction,
        MutationAuthorizer,
        OpenMode,
        SQLiteKnowledgeStore,
    )

__all__ = [
    "AdmittedSource",
    "ChunkRecord",
    "CodeChunkMetadata",
    "CodeDocumentMetadata",
    "CommitOutcomeUnknownError",
    "Cursor",
    "Delete",
    "DocumentRecord",
    "EmbeddingSet",
    "FrozenJSONObject",
    "InvalidPublicationError",
    "KnowledgeStore",
    "Mutation",
    "MutationAction",
    "MutationAuthorization",
    "MutationAuthorizer",
    "MutationDeniedError",
    "MutationResult",
    "OpenMode",
    "Page",
    "PathAliasConflictError",
    "PolicyMismatchError",
    "Publication",
    "Replace",
    "RevisionConflictError",
    "RevisionToken",
    "SQLiteKnowledgeStore",
    "SourceChangedError",
    "SourceDeniedError",
    "StaleCursorError",
    "StoreBusyError",
    "StoreCancelledError",
    "StoreCorruptionError",
    "StoreIOError",
    "StoreLimitError",
    "StoreToken",
    "SymbolRecord",
    "UnsupportedStoreSchemaError",
    "Upsert",
]


def __getattr__(name: str) -> object:
    if name in {
        "MutationAction",
        "MutationAuthorizer",
        "OpenMode",
        "SQLiteKnowledgeStore",
    }:
        from . import _sqlite

        return getattr(_sqlite, name)
    raise AttributeError("unknown knowledge store export")
